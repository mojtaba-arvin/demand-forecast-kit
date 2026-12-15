# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Evidence-gated intention-to-treat estimates for randomized promotions."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, isfinite


@dataclass(frozen=True, slots=True)
class PromotionExperimentUnit:
    """One independently randomized unit with one predeclared outcome."""

    unit_id: str
    assigned_treatment: bool
    outcome: float
    exposed: bool


@dataclass(frozen=True, slots=True)
class RandomizedPromotionDesign:
    """Minimum design evidence required before a causal estimate is returned."""

    experiment_id: str
    assignment_method: str
    randomized: bool
    assignment_seed: int
    treatment_probability: float
    outcome_name: str
    outcome_unit: str
    outcome_window_start: str
    outcome_window_end: str
    analysis_unit: str


@dataclass(frozen=True, slots=True)
class RandomizedPromotionEffect:
    """Intention-to-treat effect with unit-level bootstrap and randomization inference."""

    experiment_id: str
    estimand: str
    assignment_method: str
    assignment_seed: int
    analysis_seed: int
    treatment_probability: float
    outcome_name: str
    outcome_unit: str
    outcome_window_start: str
    outcome_window_end: str
    analysis_unit: str
    treatment_units: int
    control_units: int
    treatment_mean: float
    control_mean: float
    absolute_effect: float
    relative_lift: float | None
    confidence_level: float
    confidence_interval: tuple[float, float]
    randomization_p_value: float
    contaminated_treatment_units: int
    exposed_control_units: int
    bootstrap_samples: int
    permutation_samples: int


def estimate_randomized_promotion_effect(
    units: Sequence[PromotionExperimentUnit],
    design: RandomizedPromotionDesign,
    *,
    confidence_level: float = 0.95,
    bootstrap_samples: int = 2000,
    permutation_samples: int = 5000,
    analysis_seed: int = 0,
) -> RandomizedPromotionEffect:
    """Estimate ITT for a caller-declared complete-randomization design.

    The assignment seed is recorded as provenance but is not used to audit the
    assignment process. Assignment, not actual exposure, defines treatment. This preserves the
    intention-to-treat estimand when non-compliance or contamination occurs.
    Each row must represent one independent randomization unit; aggregate
    repeated observations to that unit before calling this function.
    """
    if not design.experiment_id.strip():
        raise ValueError("experiment_id must be non-blank")
    if design.randomized is not True or design.assignment_method != "complete_randomization":
        raise ValueError(
            "fixed-count randomization inference requires verified complete_randomization"
        )
    if type(design.assignment_seed) is not int or design.assignment_seed < 0:
        raise ValueError("assignment_seed must be a non-negative integer")
    if type(analysis_seed) is not int or analysis_seed < 0:
        raise ValueError("analysis_seed must be a non-negative integer")
    if not isfinite(design.treatment_probability) or not 0.0 < design.treatment_probability < 1.0:
        raise ValueError("treatment_probability must be finite and strictly between 0 and 1")
    for name, value in (
        ("outcome_name", design.outcome_name),
        ("outcome_unit", design.outcome_unit),
        ("outcome_window_start", design.outcome_window_start),
        ("outcome_window_end", design.outcome_window_end),
        ("analysis_unit", design.analysis_unit),
    ):
        if not value.strip():
            raise ValueError(f"{name} must be non-blank")
    if not units:
        raise ValueError("at least one randomized unit is required")
    if not isfinite(confidence_level) or not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be finite and strictly between 0 and 1")
    if type(bootstrap_samples) is not int or bootstrap_samples < 100:
        raise ValueError("bootstrap_samples must be an integer >= 100")
    if type(permutation_samples) is not int or permutation_samples < 100:
        raise ValueError("permutation_samples must be an integer >= 100")

    seen: set[str] = set()
    treatment: list[float] = []
    control: list[float] = []
    contaminated_treatment = 0
    exposed_control = 0
    for unit in units:
        if not unit.unit_id.strip() or unit.unit_id in seen:
            raise ValueError("randomization unit IDs must be non-blank and unique")
        seen.add(unit.unit_id)
        if type(unit.assigned_treatment) is not bool or type(unit.exposed) is not bool:
            raise ValueError("assignment and exposure indicators must be boolean")
        outcome = float(unit.outcome)
        if not isfinite(outcome):
            raise ValueError("outcomes must be finite and complete")
        if unit.assigned_treatment:
            treatment.append(outcome)
            contaminated_treatment += int(not unit.exposed)
        else:
            control.append(outcome)
            exposed_control += int(unit.exposed)

    if len(treatment) < 2 or len(control) < 2:
        raise ValueError("at least two independent randomization units per arm are required")

    treatment_mean = fsum(treatment) / len(treatment)
    control_mean = fsum(control) / len(control)
    observed = treatment_mean - control_mean
    rng = random.Random(analysis_seed)

    bootstrap_differences: list[float] = []
    for _ in range(bootstrap_samples):
        treatment_sample = rng.choices(treatment, k=len(treatment))
        control_sample = rng.choices(control, k=len(control))
        bootstrap_differences.append(
            fsum(treatment_sample) / len(treatment_sample)
            - fsum(control_sample) / len(control_sample)
        )
    bootstrap_differences.sort()
    alpha = 1.0 - confidence_level

    def percentile(probability: float) -> float:
        position = probability * (len(bootstrap_differences) - 1)
        lower = int(position)
        upper = min(lower + 1, len(bootstrap_differences) - 1)
        fraction = position - lower
        return bootstrap_differences[lower] + fraction * (
            bootstrap_differences[upper] - bootstrap_differences[lower]
        )

    pooled = treatment + control
    treatment_count = len(treatment)
    extreme = 0
    for _ in range(permutation_samples):
        permuted = rng.sample(pooled, k=len(pooled))
        permuted_treatment = permuted[:treatment_count]
        permuted_control = permuted[treatment_count:]
        difference = fsum(permuted_treatment) / len(permuted_treatment) - fsum(
            permuted_control
        ) / len(permuted_control)
        if abs(difference) >= abs(observed):
            extreme += 1
    p_value = (extreme + 1) / (permutation_samples + 1)

    return RandomizedPromotionEffect(
        experiment_id=design.experiment_id,
        estimand="intention-to-treat",
        assignment_method=design.assignment_method,
        assignment_seed=design.assignment_seed,
        analysis_seed=analysis_seed,
        treatment_probability=design.treatment_probability,
        outcome_name=design.outcome_name,
        outcome_unit=design.outcome_unit,
        outcome_window_start=design.outcome_window_start,
        outcome_window_end=design.outcome_window_end,
        analysis_unit=design.analysis_unit,
        treatment_units=len(treatment),
        control_units=len(control),
        treatment_mean=treatment_mean,
        control_mean=control_mean,
        absolute_effect=observed,
        relative_lift=None if control_mean <= 0.0 else observed / control_mean,
        confidence_level=confidence_level,
        confidence_interval=(percentile(alpha / 2.0), percentile(1.0 - alpha / 2.0)),
        randomization_p_value=p_value,
        contaminated_treatment_units=contaminated_treatment,
        exposed_control_units=exposed_control,
        bootstrap_samples=bootstrap_samples,
        permutation_samples=permutation_samples,
    )
