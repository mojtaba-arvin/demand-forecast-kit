# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Run a pinned published FreshRetailNet recovery baseline and observed-sales control."""

from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

DATASET_REVISION = "01a4be637d72261d180f14a96c3c1aec8c0c1e1e"
DATASET_BASE_URL = (
    "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K/"
    f"resolve/{DATASET_REVISION}/data"
)
EXPECTED_FILES = {
    "train.parquet": {
        "sha256": "6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d",
        "md5": "501f47af53495f01592ea8caf1c83978",
    },
    "eval.parquet": {
        "sha256": "1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e",
        "md5": "14878135c5b048d4e0dac44ae0282879",
    },
}
BASELINE_REPOSITORY = "josephazar/FreshRetailnet-50k-Analysis"
BASELINE_COMMIT = "afe27dcee49a0167d293e1bf01234b8cf5db4a08"
MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024
USER_AGENT = "demand-forecast-kit/1.0 (licensed public dataset benchmark)"


def _download(url: str, target: Path) -> dict[str, Any]:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    sha256 = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    total = 0
    target.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(request, timeout=300) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_DOWNLOAD_BYTES:
                raise ValueError(f"Dataset file exceeds the download limit: {target.name}")
            sha256.update(chunk)
            md5.update(chunk)
            output.write(chunk)

    result = {"bytes": total, "sha256": sha256.hexdigest(), "md5": md5.hexdigest()}
    expected = EXPECTED_FILES[target.name]
    if result["sha256"] != expected["sha256"] or result["md5"] != expected["md5"]:
        raise ValueError(f"FreshRetailNet checksum mismatch for {target.name}: {result}")
    return result


def _patch_headline_run(baseline_dir: Path) -> dict[str, Any]:
    path = baseline_dir / "scripts" / "headline_run.py"
    original = path.read_text(encoding="utf-8")
    patched = original
    replacements = [
        (
            "                              members: tuple, seed: int):",
            "                              members: tuple, seed: int, recovery: str):",
        ),
        (
            "raw_train[raw_train['dt'] <= train_end].copy(), 'heuristic_imr')",
            "raw_train[raw_train['dt'] <= train_end].copy(), recovery)",
        ),
        (
            "    ap.add_argument('--seed', type=int, default=42)",
            (
                "    ap.add_argument('--seed', type=int, default=42)\n"
                "    ap.add_argument('--recovery', "
                "choices=['none', 'heuristic_imr', 'tobit_mle'], "
                "default='heuristic_imr')"
            ),
        ),
        (
            "raw_train, fam['objectives'], members, args.seed)",
            "raw_train, fam['objectives'], members, args.seed, args.recovery)",
        ),
        (
            "train = apply_recovery(raw_train.copy(), 'heuristic_imr')",
            "train = apply_recovery(raw_train.copy(), args.recovery)",
        ),
    ]
    for old, new in replacements:
        if patched.count(old) != 1:
            raise ValueError(f"Published baseline patch anchor mismatch: {old}")
        patched = patched.replace(old, new)

    diff = "\n".join(
        difflib.unified_diff(
            original.splitlines(),
            patched.splitlines(),
            fromfile="headline_run.py (pinned source)",
            tofile="headline_run.py (recovery switch)",
            lineterm="",
        )
    )
    path.write_text(patched, encoding="utf-8")
    return {
        "sha256": hashlib.sha256(diff.encode("utf-8")).hexdigest(),
        "patched_file_sha256": hashlib.sha256(patched.encode("utf-8")).hexdigest(),
        "description": (
            "Adds a recovery switch to the published fold-causal pipeline. "
            "The default remains heuristic_imr; the control uses none."
        ),
    }


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _run(command: list[str], cwd: Path, env: dict[str, str], timeout: int) -> None:
    print("$ " + " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, env=env, check=True, timeout=timeout)


def _selected_profit(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    selected = [row for row in rows if row.get("selected") in {"1", "True", "true"}]
    if len(selected) != 1:
        raise ValueError(f"Expected one selected inventory policy in {path}")
    row = selected[0]
    return {
        "policy": row["Policy"],
        "avg_profit": float(row["avg_profit"]),
        "ci95_lo": float(row["ci95_lo"]),
        "ci95_hi": float(row["ci95_hi"]),
    }


def _summarize_variant(run_dir: Path, recovery: str) -> dict[str, Any]:
    forecast = _read_json(run_dir / "forecast_metrics.json")
    selection = _read_json(run_dir / "inventory_selection.json")
    metadata = _read_json(run_dir / "run_metadata.json")
    headline = _read_json(run_dir / "headline_run_metadata.json")
    profit = _selected_profit(run_dir / "profit_inference.csv")

    return {
        "recovery": recovery,
        "forecast_metrics": forecast,
        "eligible_rows": forecast.get("_n_rows", {}),
        "inventory_selection": selection,
        "selected_policy_profit_ci": profit,
        "run_metadata": metadata,
        "headline_metadata": headline,
    }



def _training_recovery_diagnostics(
    baseline_dir: Path, n_sp: int, bootstrap_b: int, seed: int
) -> dict[str, Any]:
    import importlib

    np = importlib.import_module("numpy")
    sys.path.insert(0, str(baseline_dir))
    pipeline = importlib.import_module("pipeline_leakfree")
    recovery_module = importlib.import_module("src.recovery")
    raw_train, _ = pipeline.load_data(n_sp=n_sp)
    raw_train = raw_train.copy()
    raw_train["store_id"] = raw_train["sp"].astype("int64") // 10_000
    results = {}

    for method, offset in (("none", 0), ("heuristic_imr", 1)):
        if method == "none":
            recovered = raw_train.copy()
            recovered["cens"] = (
                recovered["stock_hour6_22_cnt"] > 0
            ).astype("int8")
            recovered["dem_rec"] = recovered["sale_amount"].astype("float32")
        elif method == "heuristic_imr":
            recovered = recovery_module.heuristic_imr(raw_train.copy())
        else:
            raise ValueError(f"Unsupported recovery diagnostic method: {method}")
        stockout_hours = recovered["stock_hour6_22_cnt"].astype("int64")
        censored = stockout_hours > 0
        eligible = recovered["dem_rec"].notna()
        uplift = recovered["dem_rec"] - recovered["sale_amount"]
        censored_frame = recovered.loc[censored & eligible].copy()
        censored_frame["uplift"] = uplift.loc[censored & eligible]
        censored_frame["store_id"] = censored_frame["sp"].astype("int64") // 10_000

        grouped = censored_frame.groupby("store_id").agg(
            uplift_sum=("uplift", "sum"),
            row_count=("uplift", "size"),
        )
        ci = None
        if len(grouped) >= 2 and bootstrap_b > 0:
            uplift_sums = grouped["uplift_sum"].to_numpy(dtype=float)
            row_counts = grouped["row_count"].to_numpy(dtype=float)
            rng = np.random.default_rng(seed + offset)
            draws = rng.integers(0, len(grouped), size=(bootstrap_b, len(grouped)))
            denominators = row_counts[draws].sum(axis=1)
            means = uplift_sums[draws].sum(axis=1) / denominators
            ci = [
                float(np.percentile(means, 2.5)),
                float(np.percentile(means, 97.5)),
            ]

        censored_uplift = censored_frame["uplift"].to_numpy(dtype=float)
        results[method] = {
            "eligible_train_rows": int(eligible.sum()),
            "train_series": int(recovered["sp"].nunique()),
            "train_stores": int(recovered["store_id"].nunique()),
            "censored_rows": int(censored.sum()),
            "full_stockout_rows": int((stockout_hours >= 16).sum()),
            "partial_stockout_rows": int(((stockout_hours > 0) & (stockout_hours < 16)).sum()),
            "eligible_censored_rows": int(len(censored_frame)),
            "observed_sales_on_censored_rows": float(censored_frame["sale_amount"].sum()),
            "estimated_demand_on_censored_rows": float(censored_frame["dem_rec"].sum()),
            "estimated_incremental_demand": float(censored_frame["uplift"].sum()),
            "mean_uplift_per_censored_row": (
                float(censored_frame["uplift"].mean()) if len(censored_frame) else 0.0
            ),
            "uplift_p05_p50_p95": (
                [float(value) for value in np.percentile(censored_uplift, [5, 50, 95])]
                if len(censored_uplift)
                else [0.0, 0.0, 0.0]
            ),
            "mean_uplift_95ci_store_cluster": ci,
            "uncertainty_note": (
                "Store-cluster bootstrap interval for mean estimated uplift; "
                "not a confidence interval for unobserved true latent demand."
            ),
        }
    return results


def _write_markdown(summary: dict[str, Any], path: Path) -> None:
    variants = summary["variants"]
    lines = [
        "# FreshRetailNet published baseline comparison",
        "",
        f"- Dataset revision: {summary['dataset']['revision']}",
        f"- Published baseline commit: {summary['published_baseline']['commit']}",
        "- Recovery patch SHA-256: "
        f"{summary['published_baseline']['recovery_switch_patch']['sha256']}",
        f"- Sample: {summary['published_baseline']['sample']['series_requested']:,} "
        f"series; seed {summary['published_baseline']['sample']['seed']}",
        "- Training/evaluation horizon: 90 days / 7 days",
        "- Evaluation target: observed daily sales, which are censored during stockouts",
        "",
        "| Variant | WAPE | WPE | Uncensored WAPE | Censored WAPE | Eval rows |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name in ("none", "heuristic_imr"):
        metrics = variants[name]["forecast_metrics"]
        counts = variants[name]["eligible_rows"]
        lines.append(
            f"| {name} | {metrics['ensemble']['WAPE']:.2f}% "
            f"| {metrics['ensemble']['WPE']:.2f}% "
            f"| {metrics['ensemble_uncensored_subset']['WAPE']:.2f}% "
            f"| {metrics['ensemble_censored_subset']['WAPE']:.2f}% "
            f"| {counts.get('total', 'unknown')} |"
        )

    lines.extend(["", "## Training reconstruction diagnostics", ""])
    for name in ("none", "heuristic_imr"):
        diagnostic = summary["training_recovery_diagnostics"][name]
        ci = diagnostic["mean_uplift_95ci_store_cluster"]
        lines.append(
            f"- {name}: {diagnostic['eligible_train_rows']:,} eligible rows; "
            f"{diagnostic['censored_rows']:,} censored "
            f"({diagnostic['partial_stockout_rows']:,} partial, "
            f"{diagnostic['full_stockout_rows']:,} full); "
            f"estimated incremental demand {diagnostic['estimated_incremental_demand']:.2f} "
            f"units; mean uplift {diagnostic['mean_uplift_per_censored_row']:.4f} "
            f"per censored row; store-cluster 95% CI {ci}"
        )
    lines.extend(["", "## Inventory policy uncertainty", ""])
    for name in ("none", "heuristic_imr"):
        variant = variants[name]
        selection = variant["inventory_selection"]
        profit = variant["selected_policy_profit_ci"]
        test = selection["test_metrics_reported"]
        lines.append(
            f"- {name}: selected {selection['preselected_policy']}; "
            f"observed-sales proxy profit {profit['avg_profit']:.4f} "
            f"(95% CI {profit['ci95_lo']:.4f}–{profit['ci95_hi']:.4f}); "
            f"fill rate {test['Fill Rate']:.4f}; waste {test['Waste%']:.4f}; "
            f"stockout rate {test['SO Rate']:.4f}"
        )

    lines.extend(
        [
            "",
            "## Interpretation limits",
            "",
            (
                "- Both variants use the same pinned fold-causal pipeline, sample, model family, "
                "and evaluation rows; only recovery differs."
            ),
            "- Censored-subset metrics still target observed sales, not unobserved latent demand.",
            (
                "- Inventory profit is an observed-sales proxy under censoring, "
                "not latent-demand profit."
            ),
            (
                "- This 1,500-series sample and 90-day history do not establish "
                "full-population or 180-day readiness."
            ),
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(args: argparse.Namespace) -> dict[str, Any]:
    baseline_dir = args.baseline_dir.resolve()
    data_dir = args.data_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    baseline_sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=baseline_dir,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if baseline_sha != BASELINE_COMMIT:
        raise ValueError(f"Unexpected published baseline commit: {baseline_sha}")

    dataset_hashes = {}
    for filename in ("train.parquet", "eval.parquet"):
        dataset_hashes[filename] = _download(
            f"{DATASET_BASE_URL}/{filename}",
            data_dir / filename,
        )

    patch = _patch_headline_run(baseline_dir)
    env = os.environ.copy()
    env.update(
        {
            "OMP_NUM_THREADS": "2",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
        }
    )

    variants = {}
    run_dirs = []
    try:
        for recovery in ("none", "heuristic_imr"):
            relative_output = f"output/issue136-{recovery}"
            run_dir = baseline_dir / relative_output
            if run_dir.exists():
                shutil.rmtree(run_dir)
            run_dirs.append(run_dir)
            command = [
                sys.executable,
                str(baseline_dir / "scripts" / "headline_run.py"),
                "--n_sp",
                str(args.n_sp),
                "--out",
                relative_output,
                "--seed",
                str(args.seed),
                "--recovery",
                recovery,
            ]
            _run(command, baseline_dir, env, timeout=5_400)
            inference_command = [
                sys.executable,
                str(baseline_dir / "scripts" / "profit_inference.py"),
                "--run_dir",
                relative_output,
                "--B",
                str(args.bootstrap_b),
                "--seed",
                str(args.seed),
            ]
            _run(inference_command, baseline_dir, env, timeout=900)
            variants[recovery] = _summarize_variant(run_dir, recovery)

        for recovery in ("none", "heuristic_imr"):
            metadata = variants[recovery]["run_metadata"]
            if metadata.get("train_md5") != EXPECTED_FILES["train.parquet"]["md5"]:
                raise ValueError(f"{recovery}: baseline recorded an unexpected train MD5")
            if metadata.get("eval_md5") != EXPECTED_FILES["eval.parquet"]["md5"]:
                raise ValueError(f"{recovery}: baseline recorded an unexpected eval MD5")

        none_counts = variants["none"]["eligible_rows"]
        imr_counts = variants["heuristic_imr"]["eligible_rows"]
        if none_counts != imr_counts:
            raise ValueError("Recovery variants did not evaluate identical eligible cohorts")

        train_recovery_diagnostics = _training_recovery_diagnostics(
            baseline_dir, args.n_sp, args.bootstrap_b, args.seed
        )
        summary = {
            "schema_version": 1,
            "status": "published_fold_causal_baseline_completed",
            "dataset": {
                "repository": "Dingdong-Inc/FreshRetailNet-50K",
                "revision": DATASET_REVISION,
                "files": dataset_hashes,
                "published_md5_verified": True,
                "train_days": 90,
                "evaluation_days": 7,
            },
            "published_baseline": {
                "repository": BASELINE_REPOSITORY,
                "commit": BASELINE_COMMIT,
                "license": "MIT",
                "entrypoint": "scripts/headline_run.py",
                "arm": "A3_recursive_recentered",
                "sample": {
                    "series_requested": args.n_sp,
                    "seed": args.seed,
                    "sampling": (
                        "deterministic stockout-rate-stratified sample from pinned source code"
                    ),
                },
                "recovery_switch_patch": patch,
            },
            "protocol": {
                "variants": {
                    "none": "observed-sales-only training target",
                    "heuristic_imr": "published inverse-Mills-ratio heuristic recovery",
                },
                "calibration": "fold-causal CV scale calibration",
                "cv": (
                    "four expanding chronological folds; recovery and feature builder "
                    "refit through each fold origin"
                ),
                "evaluation": (
                    "recursive 7-day forecast; stockout-history features held at forecast origin"
                ),
                "uncensored_cohort": "stock_hour6_22_cnt == 0",
                "censored_cohort": "stock_hour6_22_cnt > 0",
                "profit_uncertainty": (
                    f"{args.bootstrap_b}-replicate store-cluster bootstrap "
                    "from the published profit_inference.py"
                ),
            },
            "variants": variants,
            "training_recovery_diagnostics": train_recovery_diagnostics,
            "limitations": [
                (
                    "This is a deterministic 1,500-series stratified sample, "
                    "not a full 50,000-series run."
                ),
                "The evaluation target is observed sale_amount; rows with stockouts are censored.",
                (
                    "No true latent demand is observed during stockouts, so forecast metrics "
                    "do not validate latent-demand truth."
                ),
                (
                    "The reported inventory profit is an observed-sales proxy under censoring, "
                    "not latent-demand profit."
                ),
                (
                    "The dataset has 90 training days and 7 evaluation days; it cannot satisfy "
                    "a 180-day daily-history gate."
                ),
                (
                    "The original Dingdong deep-imputation model is not reproduced; "
                    "the published comparator is the pinned fold-causal IMR pipeline."
                ),
            ],
        }
    finally:
        for run_dir in run_dirs:
            if run_dir.exists():
                shutil.rmtree(run_dir)
        if data_dir.exists():
            shutil.rmtree(data_dir)

    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    _write_markdown(summary, output_dir / "summary.md")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-dir", type=Path, default=Path(".baseline"))
    parser.add_argument("--data-dir", type=Path, default=Path("data/freshretailnet/raw/data"))
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/freshretailnet-published-baseline"),
    )
    parser.add_argument("--n-sp", type=int, default=1500)
    parser.add_argument("--bootstrap-b", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    summary = run(args)
    print(
        json.dumps(
            {
                "status": summary["status"],
                "eval_rows": summary["variants"]["none"]["eligible_rows"].get("total"),
                "wape_none": summary["variants"]["none"]["forecast_metrics"]["ensemble"]["WAPE"],
                "wape_heuristic_imr": summary["variants"]["heuristic_imr"]["forecast_metrics"][
                    "ensemble"
                ]["WAPE"],
                "artifact": str(args.output_dir),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
