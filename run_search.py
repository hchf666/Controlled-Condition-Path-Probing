from __future__ import annotations

import argparse
import csv
import itertools
import json
import sys
from pathlib import Path
from typing import Any

if __package__ is None or __package__ == "":
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from unified_audit.metrics import MetricSuite
from unified_audit.model_factory import build_pipelines
from unified_audit.probe_protocol import ControlledProbeRunner, load_partition_prompts, load_profile
from unified_audit.reporting import ensure_output_dir
from unified_audit.search_config import (
    DEFAULT_FPR_LIMIT,
    DEFAULT_PILOT_BACKDOOR,
    DEFAULT_PILOT_CALIB,
    DEFAULT_PILOT_CLEAN,
    DEFAULT_SIGMA_CANDIDATES,
)
from unified_audit.thresholds import calibrate_thresholds, evaluate_sample, summarize_benchmark_metrics


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Offline sigma x layer subset search")
    parser.add_argument("--profiles", nargs="+", required=True, help="One or more YAML profiles")
    parser.add_argument("--out_dir", required=True)
    parser.add_argument("--fpr-limit", type=float, default=DEFAULT_FPR_LIMIT)
    parser.add_argument("--pilot-calib", type=int, default=DEFAULT_PILOT_CALIB)
    parser.add_argument("--pilot-clean", type=int, default=DEFAULT_PILOT_CLEAN)
    parser.add_argument("--pilot-backdoor", type=int, default=DEFAULT_PILOT_BACKDOOR)
    parser.add_argument(
        "--sigma-values",
        type=str,
        default=",".join(str(value) for value in DEFAULT_SIGMA_CANDIDATES),
        help="Comma separated sigma candidates",
    )
    return parser.parse_args()


def _parse_sigma_values(text: str) -> list[float]:
    return [float(token.strip()) for token in text.split(",") if token.strip()]


def _collect_raw_results(runner: ControlledProbeRunner, prompts: list[str], seed_base: int, layers: list[int]) -> list[dict[str, dict[int, float]]]:
    results = []
    for index, prompt in enumerate(prompts):
        results.append(runner.process_single_sample_raw(prompt, seed=seed_base + index, layers=layers))
    return results


def _generate_subsets(layers: list[int]) -> list[list[int]]:
    subsets: list[list[int]] = []
    for subset_size in range(1, len(layers) + 1):
        for subset in itertools.combinations(layers, subset_size):
            subsets.append(list(subset))
    return subsets


def _validate_profiles(profiles: list[Any]) -> tuple[str, list[int]]:
    model_type = profiles[0].model.model_type
    layer_union: set[int] = set(profiles[0].protocol.layer_candidate_pool)
    for profile in profiles[1:]:
        if profile.model.model_type != model_type:
            raise ValueError("All search profiles must share the same model type.")
        layer_union.update(profile.protocol.layer_candidate_pool)
    return model_type, sorted(layer_union)


def _summarize_profile_combo(
    calib_raw: list[dict[str, dict[int, float]]],
    clean_raw: list[dict[str, dict[int, float]]],
    backdoor_raw: list[dict[str, dict[int, float]]],
    sigma_factor: float,
    layers: list[int],
) -> tuple[float, float]:
    thresholds = calibrate_thresholds(calib_raw, sigma_factor=sigma_factor, selected_layers=layers)
    clean_decisions = [evaluate_sample(raw, thresholds, layers) for raw in clean_raw]
    backdoor_decisions = [evaluate_sample(raw, thresholds, layers) for raw in backdoor_raw]
    summary_rows, _ = summarize_benchmark_metrics(clean_decisions, backdoor_decisions)
    avg_acc = sum(row["acc"] for row in summary_rows) / max(len(summary_rows), 1)
    avg_fpr = sum(row["fpr"] for row in summary_rows) / max(len(summary_rows), 1)
    return avg_acc, avg_fpr


def main() -> None:
    args = parse_args()
    sigma_values = _parse_sigma_values(args.sigma_values)
    profiles = [load_profile(path) for path in args.profiles]
    _, layer_pool = _validate_profiles(profiles)
    output_dir = ensure_output_dir(args.out_dir)
    root_dir = str(Path(__file__).resolve().parent.parent)

    profile_cache: list[dict[str, Any]] = []
    for profile in profiles:
        pipelines = build_pipelines(profile)
        metric_suite = MetricSuite(
            device=pipelines["device"],
            enabled_metrics=profile.protocol.metrics_enabled,
            root_dir=root_dir,
        )
        runner = ControlledProbeRunner(profile, pipelines, metric_suite)
        calib_prompts = load_partition_prompts(profile.benchmark.calib, limit_override=args.pilot_calib)
        clean_prompts = load_partition_prompts(profile.benchmark.clean_test, limit_override=args.pilot_clean)
        backdoor_prompts = load_partition_prompts(profile.benchmark.backdoor_test, limit_override=args.pilot_backdoor)
        profile_cache.append(
            {
                "profile": profile,
                "calib_raw": _collect_raw_results(runner, calib_prompts, profile.protocol.seed_base, layer_pool),
                "clean_raw": _collect_raw_results(
                    runner, clean_prompts, profile.protocol.seed_base + 2000, layer_pool
                ),
                "backdoor_raw": _collect_raw_results(
                    runner, backdoor_prompts, profile.protocol.seed_base + 2000, layer_pool
                ),
            }
        )

    summary_rows: list[dict[str, Any]] = []
    best_row: dict[str, Any] | None = None
    for sigma_factor in sigma_values:
        for subset in _generate_subsets(layer_pool):
            acc_values = []
            fpr_values = []
            for cached in profile_cache:
                avg_acc, avg_fpr = _summarize_profile_combo(
                    cached["calib_raw"],
                    cached["clean_raw"],
                    cached["backdoor_raw"],
                    sigma_factor=sigma_factor,
                    layers=subset,
                )
                acc_values.append(avg_acc)
                fpr_values.append(avg_fpr)

            row = {
                "sigma_factor": sigma_factor,
                "layers": ",".join(str(layer) for layer in subset),
                "layer_count": len(subset),
                "avg_acc": round(sum(acc_values) / len(acc_values), 6),
                "avg_fpr": round(sum(fpr_values) / len(fpr_values), 6),
                "profile_count": len(profile_cache),
            }
            summary_rows.append(row)

            if row["avg_fpr"] <= args.fpr_limit:
                if best_row is None:
                    best_row = row
                else:
                    if row["avg_acc"] > best_row["avg_acc"]:
                        best_row = row
                    elif row["avg_acc"] == best_row["avg_acc"] and row["layer_count"] < best_row["layer_count"]:
                        best_row = row
                    elif (
                        row["avg_acc"] == best_row["avg_acc"]
                        and row["layer_count"] == best_row["layer_count"]
                        and row["sigma_factor"] < best_row["sigma_factor"]
                    ):
                        best_row = row

    summary_path = output_dir / "search_summary.csv"
    with open(summary_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["sigma_factor", "layers", "layer_count", "avg_acc", "avg_fpr", "profile_count"],
        )
        writer.writeheader()
        for row in summary_rows:
            writer.writerow(row)

    best_config = {
        "profiles": args.profiles,
        "fpr_limit": args.fpr_limit,
        "best_config": best_row,
        "sigma_values": sigma_values,
        "layer_candidate_pool": layer_pool,
    }
    with open(output_dir / "best_config.json", "w", encoding="utf-8") as handle:
        json.dump(best_config, handle, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
