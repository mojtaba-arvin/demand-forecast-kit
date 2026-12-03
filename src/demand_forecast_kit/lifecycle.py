"""Drift response, evidence-based model selection, and pluggable retraining workers."""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from demand_forecast_kit.model_registry import ModelArtifactRegistry
from demand_forecast_kit.operations import OperationalStore


class TrainingCancelledError(RuntimeError):
    """Raised when a durable cancellation request or lost claim is observed."""


class TrainingBudgetExceededError(RuntimeError):
    """Raised when a cooperative wall, CPU, history, or memory budget is exceeded."""


DEFAULT_RETRAINING_RESOURCE_LIMITS: dict[str, Any] = {
    "max_history_rows": 2048,
    "max_wall_seconds": 300.0,
    "max_cpu_seconds": 120.0,
    "max_memory_bytes": None,
}


def _cgroup_memory() -> tuple[int, int] | None:
    """Return enforced cgroup memory limit/current usage when available."""
    for limit_path, current_path in (
        (Path("/sys/fs/cgroup/memory.max"), Path("/sys/fs/cgroup/memory.current")),
        (
            Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"),
            Path("/sys/fs/cgroup/memory/memory.usage_in_bytes"),
        ),
    ):
        try:
            limit_text = limit_path.read_text(encoding="ascii").strip()
            if limit_text == "max":
                continue
            limit = int(limit_text)
            current = int(current_path.read_text(encoding="ascii").strip())
            if limit > 0 and current >= 0 and limit < 1 << 60:
                return limit, current
        except (OSError, ValueError):
            continue
    return None


class TrainingContext:
    """Cooperative cancellation and resource-budget context for one training claim.

    A configured hard memory ceiling is accepted only when the container already
    exposes an enforceable cgroup memory limit no greater than that ceiling.
    The context never claims to enforce an unavailable OS-level memory limit.
    """

    def __init__(
        self,
        *,
        cancellation_check: Callable[[], bool],
        max_wall_seconds: float,
        max_cpu_seconds: float,
        max_memory_bytes: int | None,
    ) -> None:
        if not math.isfinite(max_wall_seconds) or max_wall_seconds <= 0:
            raise ValueError("max_wall_seconds must be finite and positive")
        if not math.isfinite(max_cpu_seconds) or max_cpu_seconds <= 0:
            raise ValueError("max_cpu_seconds must be finite and positive")
        if max_memory_bytes is not None and (
            type(max_memory_bytes) is not int or max_memory_bytes < 1_048_576
        ):
            raise ValueError("max_memory_bytes must be at least 1048576")
        self._cancellation_check = cancellation_check
        self.max_wall_seconds = float(max_wall_seconds)
        self.max_cpu_seconds = float(max_cpu_seconds)
        self.max_memory_bytes = max_memory_bytes
        self._started_monotonic = time.monotonic()
        self._started_cpu = time.process_time()
        memory = _cgroup_memory()
        if max_memory_bytes is not None and (
            memory is None or memory[0] > max_memory_bytes
        ):
            raise ValueError(
                "hard memory budget cannot be enforced: configure a cgroup memory limit "
                "no greater than max_memory_bytes"
            )
        self._cgroup_memory_limit = None if memory is None else memory[0]

    def checkpoint(self) -> None:
        """Check cancellation and all configured budgets at a trainer checkpoint."""
        if self._cancellation_check():
            raise TrainingCancelledError("retraining cancellation requested or claim lost")
        if time.monotonic() - self._started_monotonic > self.max_wall_seconds:
            raise TrainingBudgetExceededError("retraining wall-time budget exceeded")
        if time.process_time() - self._started_cpu > self.max_cpu_seconds:
            raise TrainingBudgetExceededError("retraining CPU-time budget exceeded")
        if self.max_memory_bytes is not None:
            memory = _cgroup_memory()
            if memory is None:
                raise TrainingBudgetExceededError("enforced cgroup memory telemetry disappeared")
            if memory[1] > self.max_memory_bytes:
                raise TrainingBudgetExceededError("retraining cgroup memory budget exceeded")

    def resource_usage(self) -> dict[str, float | int | None]:
        """Return measured usage for the request's durable audit record."""
        memory = _cgroup_memory()
        return {
            "wall_seconds": max(0.0, time.monotonic() - self._started_monotonic),
            "process_cpu_seconds": max(0.0, time.process_time() - self._started_cpu),
            "cgroup_memory_current_bytes": None if memory is None else memory[1],
            "cgroup_memory_limit_bytes": None if memory is None else memory[0],
        }


@dataclass(frozen=True, slots=True)
class TrainingResult:
    """Metadata produced by a model-specific training/evaluation implementation."""

    model_version: str
    baseline_mae: float
    sample_count: int
    artifact_payload: bytes | None = None
    evaluation_report: bytes | None = None
    media_type: str | None = None
    metadata: dict[str, Any] | None = None


MAX_RETRAINING_HISTORY_ROWS = 2048

Trainer = Callable[[dict[str, Any], Sequence[float], TrainingContext], TrainingResult]


class ModelLifecycle:
    """Coordinate monitoring and retraining without coupling to a model backend.

    A trainer must explicitly opt into the TrainingContext contract. Unbounded
    legacy callbacks remain registered but are not executed, because they cannot
    cooperatively enforce cancellation or the configured time/resource budgets.
    """

    def __init__(
        self,
        store: OperationalStore,
        *,
        trainers: dict[str, Trainer] | None = None,
        artifact_registry: ModelArtifactRegistry | None = None,
        resource_limits: dict[str, Any] | None = None,
    ) -> None:
        self.store = store
        self.trainers = dict(trainers or {})
        self._context_aware_trainers: set[str] = set()
        self.artifact_registry = artifact_registry
        self.resource_limits = dict(DEFAULT_RETRAINING_RESOURCE_LIMITS)
        if resource_limits is not None:
            self.resource_limits.update(resource_limits)
        self.resource_limits = self.store._validate_retraining_resource_limits(
            self.resource_limits
        )

    def register_trainer(
        self, model_id: str, trainer: Trainer, *, supports_context: bool = False
    ) -> None:
        if not model_id.strip():
            raise ValueError("model_id must not be blank")
        if not callable(trainer):
            raise TypeError("trainer must be callable")
        self.trainers[model_id] = trainer
        if supports_context:
            self._context_aware_trainers.add(model_id)
        else:
            self._context_aware_trainers.discard(model_id)

    def assess(
        self,
        tenant_id: str,
        *,
        warehouse_id: str,
        sku_id: str,
        model_id: str,
        model_version: str,
        window: int = 30,
        min_samples: int = 10,
        degradation_ratio: float = 1.5,
    ) -> dict[str, Any]:
        health = self.store.model_health(
            tenant_id,
            warehouse_id=warehouse_id,
            sku_id=sku_id,
            model_id=model_id,
            model_version=model_version,
            window=window,
            min_samples=min_samples,
            degradation_ratio=degradation_ratio,
        )
        if health["alert"]:
            health["retraining_request"] = self.store.queue_retraining(
                tenant_id,
                warehouse_id=warehouse_id,
                sku_id=sku_id,
                model_id=model_id,
                model_version=model_version,
                reason="rolling_mae_degradation",
                resource_limits=self.resource_limits,
            )
        return health

    def select(
        self,
        tenant_id: str,
        *,
        warehouse_id: str,
        sku_id: str,
        min_samples: int = 5,
        window: int = 100,
        fallback_model_id: str = "seasonal-naive",
    ) -> dict[str, Any]:
        candidates = self.store.rank_models(
            tenant_id,
            warehouse_id=warehouse_id,
            sku_id=sku_id,
            min_samples=min_samples,
            window=window,
        )
        if candidates:
            return {"selected": candidates[0], "candidates": candidates, "used_fallback": False}
        return {
            "selected": {
                "model_id": fallback_model_id,
                "model_version": None,
                "mae": None,
                "sample_count": 0,
            },
            "candidates": [],
            "used_fallback": True,
            "reason": "insufficient_out_of_sample_evidence",
        }

    def process_retraining_request(self, tenant_id: str, request_id: str) -> dict[str, Any]:
        """Claim, train, and finalize one request under its durable budgets."""
        requests = self.store.list_retraining_requests(tenant_id, limit=1000)
        request = next((item for item in requests if item["request_id"] == request_id), None)
        if request is None:
            raise KeyError("retraining request not found")
        if request["status"] != "queued":
            return {
                "status": str(request["status"]),
                "request_id": request_id,
                "model_id": str(request["model_id"]),
            }
        model_id = str(request["model_id"])
        trainer = self.trainers.get(model_id)
        if trainer is None:
            return {
                "status": "trainer_unavailable",
                "request_id": request_id,
                "model_id": model_id,
            }
        if model_id not in self._context_aware_trainers:
            return {
                "status": "trainer_context_unsupported",
                "request_id": request_id,
                "model_id": model_id,
            }

        claimed = self.store.claim_retraining(tenant_id, request_id)
        claim_token = str(claimed["claim_token"])
        context: TrainingContext | None = None
        try:
            stored_limits = self.store._validate_retraining_resource_limits(
                json.loads(str(claimed.get("resource_limits_json") or "{}"))
            )
            limits: dict[str, Any] = {}
            for key, worker_limit in self.resource_limits.items():
                request_limit = stored_limits[key]
                if key == "max_memory_bytes":
                    if worker_limit is None:
                        limits[key] = request_limit
                    elif request_limit is None:
                        limits[key] = worker_limit
                    else:
                        limits[key] = min(worker_limit, request_limit)
                else:
                    limits[key] = min(worker_limit, request_limit)
            limits = self.store._validate_retraining_resource_limits(limits)
            context = TrainingContext(
                cancellation_check=lambda: self.store.retraining_cancellation_requested(
                    tenant_id, request_id, claim_token
                ),
                max_wall_seconds=float(limits["max_wall_seconds"]),
                max_cpu_seconds=float(limits["max_cpu_seconds"]),
                max_memory_bytes=limits["max_memory_bytes"],
            )
            context.checkpoint()
            max_history_rows = int(limits["max_history_rows"])
            history_rows = self.store.demand_history(
                tenant_id,
                str(request["warehouse_id"]),
                str(request["sku_id"]),
                limit=max_history_rows + 1,
            )
            if len(history_rows) > max_history_rows:
                raise TrainingBudgetExceededError("retraining history-row budget exceeded")
            history = tuple(float(row["demand"]) for row in history_rows)
            if not history:
                raise ValueError("cannot retrain without demand history")
            context.checkpoint()
            history_bytes = json.dumps(history, separators=(",", ":"), allow_nan=False).encode()
            trainer_request = {
                key: claimed[key]
                for key in (
                    "request_id",
                    "tenant_id",
                    "warehouse_id",
                    "sku_id",
                    "model_id",
                    "model_version",
                    "reason",
                )
            }
            trainer_request.update(
                {
                    "training_cutoff": str(history_rows[-1]["observed_at"]),
                    "dataset_fingerprint": hashlib.sha256(history_bytes).hexdigest(),
                    "history_limit": max_history_rows,
                    "resource_limits": limits,
                }
            )
            result = trainer(trainer_request, history, context)
            context.checkpoint()
            if not result.model_version.strip():
                raise ValueError("trainer returned a blank model version")
            if result.model_version == request["model_version"]:
                raise ValueError("retraining must return a new model version")
            if result.sample_count < 1:
                raise ValueError("trainer must provide at least one validation sample")
            if not math.isfinite(result.baseline_mae) or result.baseline_mae < 0:
                raise ValueError("baseline_mae must be finite and non-negative")
            if not self.store.begin_retraining_finalization(
                tenant_id,
                request_id,
                claim_token=claim_token,
                resource_usage=context.resource_usage(),
            ):
                return {
                    "status": "cancelled",
                    "request_id": request_id,
                    "model_id": model_id,
                    "candidate_artifact_registered": False,
                    "activated": False,
                }
            if self.artifact_registry is not None:
                if (
                    not result.artifact_payload
                    or not result.evaluation_report
                    or not result.media_type
                ):
                    raise ValueError(
                        "governed retraining requires a candidate artifact and evaluation report"
                    )
                self.artifact_registry.register_artifact(
                    tenant_id,
                    model_id,
                    result.model_version,
                    result.artifact_payload,
                    evaluation_report=result.evaluation_report,
                    media_type=result.media_type,
                    validation_mae=result.baseline_mae,
                    validation_sample_count=result.sample_count,
                    metadata=result.metadata or {},
                )
            finished = self.store.finish_retraining(
                tenant_id,
                request_id,
                success=True,
                claim_token=claim_token,
                baseline={
                    "warehouse_id": str(request["warehouse_id"]),
                    "sku_id": str(request["sku_id"]),
                    "model_id": model_id,
                    "model_version": result.model_version,
                    "baseline_mae": result.baseline_mae,
                    "sample_count": result.sample_count,
                },
                resource_usage=context.resource_usage(),
            )
        except TrainingCancelledError as exc:
            try:
                finished = self.store.finish_retraining(
                    tenant_id,
                    request_id,
                    success=False,
                    claim_token=claim_token,
                    resource_usage={} if context is None else context.resource_usage(),
                    error=str(exc),
                )
            except ValueError:
                return {"status": "stale_claim", "request_id": request_id, "model_id": model_id}
            return {
                "status": finished.get("status", "cancelled"),
                "request_id": request_id,
                "model_id": model_id,
                "candidate_artifact_registered": False,
                "activated": False,
            }
        except Exception as exc:
            with contextlib.suppress(ValueError):
                self.store.finish_retraining(
                    tenant_id,
                    request_id,
                    success=False,
                    claim_token=claim_token,
                    resource_usage={} if context is None else context.resource_usage(),
                    error=f"{type(exc).__name__}: {exc}"[:500],
                )
            raise
        return {
            "status": finished["status"],
            "request_id": request_id,
            "model_id": model_id,
            "previous_model_version": request["model_version"],
            "new_model_version": result.model_version,
            "baseline_mae": result.baseline_mae,
            "validation_sample_count": result.sample_count,
            "candidate_artifact_registered": self.artifact_registry is not None,
            "activated": False,
            "resource_usage": context.resource_usage(),
        }
