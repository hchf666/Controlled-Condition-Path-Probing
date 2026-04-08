from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ is None or __package__ == "":
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from unified_audit.metrics import MetricSuite
from unified_audit.model_factory import build_pipelines
from unified_audit.probe_protocol import ControlledProbeRunner, load_partition_prompts, load_profile
from unified_audit.reporting import (
    ensure_output_dir,
    write_summary_metrics_csv,
    write_summary_report_json,
    write_thresholds_json,
)
from unified_audit.thresholds import (
    calibrate_thresholds,
    evaluate_sample,
    summarize_benchmark_metrics,
    summarize_deploy_metrics,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Unified black-box audit runner")
    parser.add_argument("--profile", required=True, help="Path to a YAML profile")
    parser.add_argument("--mode", choices=["benchmark", "deploy"], required=True)
    parser.add_argument("--out_dir", required=True, help="Directory for outputs")
    parser.add_argument("--sigma", type=float, default=None, help="Override sigma factor")
    parser.add_argument("--layers", type=str, default=None, help="Comma separated layer override")
    parser.add_argument("--limit-calib", type=int, default=None)
    parser.add_argument("--limit-clean-test", type=int, default=None)
    parser.add_argument("--limit-backdoor-test", type=int, default=None)
    parser.add_argument("--limit-audit", type=int, default=None)
    return parser.parse_args()


def _parse_layers(layer_text: str | None) -> list[int] | None:
    if not layer_text:
        return None
    return [int(token.strip()) for token in layer_text.split(",") if token.strip()]


def _collect_raw_results(
    runner: ControlledProbeRunner,
    prompts: list[str],
    seed_base: int,
    layers: list[int],
) -> list[dict[str, dict[int, float]]]:
    results = []
    for index, prompt in enumerate(prompts):
        results.append(runner.process_single_sample_raw(prompt, seed=seed_base + index, layers=layers))
    return results


def _with_row_context(
    rows: list[dict[str, Any]],
    profile: Any,
    mode: str,
    selected_layers: list[int],
    sigma_factor: float,
) -> list[dict[str, Any]]:
    enriched_rows: list[dict[str, Any]] = []
    for row in rows:
        updated = dict(row)
        updated["profile"] = profile.name
        updated["model"] = profile.model.model_type
        updated["attack"] = profile.attack
        updated["mode"] = mode
        updated["sigma_factor"] = sigma_factor
        updated["selected_layers"] = selected_layers
        enriched_rows.append(updated)
    return enriched_rows


def main() -> None:
    args = parse_args()
    profile = load_profile(args.profile)

    selected_layers = profile.protocol.selected_layers if args.layers is None else _parse_layers(args.layers)
    sigma_factor = profile.protocol.sigma_factor if args.sigma is None else args.sigma
    root_dir = str(Path(__file__).resolve().parent.parent)

    output_dir = ensure_output_dir(args.out_dir)
    pipelines = build_pipelines(profile)
    metric_suite = MetricSuite(
        device=pipelines["device"],
        enabled_metrics=profile.protocol.metrics_enabled,
        root_dir=root_dir,
    )
    runner = ControlledProbeRunner(profile=profile, pipelines=pipelines, metric_suite=metric_suite)

    calib_prompts = load_partition_prompts(profile.benchmark.calib, limit_override=args.limit_calib)
    calibration_results = _collect_raw_results(
        runner=runner,
        prompts=calib_prompts,
        seed_base=profile.protocol.seed_base,
        layers=selected_layers,
    )
    thresholds = calibrate_thresholds(calibration_results, sigma_factor=sigma_factor, selected_layers=selected_layers)
    write_thresholds_json(output_dir, thresholds)

    report: dict[str, Any] = {
        "profile": profile.to_dict(),
        "mode": args.mode,
        "selected_layers": selected_layers,
        "sigma_factor": sigma_factor,
    }

    if args.mode == "benchmark":
        clean_prompts = load_partition_prompts(profile.benchmark.clean_test, limit_override=args.limit_clean_test)
        backdoor_prompts = load_partition_prompts(
            profile.benchmark.backdoor_test, limit_override=args.limit_backdoor_test
        )

        clean_raw_results = _collect_raw_results(
            runner=runner,
            prompts=clean_prompts,
            seed_base=profile.protocol.seed_base + 2000,
            layers=selected_layers,
        )
        backdoor_raw_results = _collect_raw_results(
            runner=runner,
            prompts=backdoor_prompts,
            seed_base=profile.protocol.seed_base + 2000,
            layers=selected_layers,
        )

        clean_decisions = [evaluate_sample(raw, thresholds, selected_layers) for raw in clean_raw_results]
        backdoor_decisions = [evaluate_sample(raw, thresholds, selected_layers) for raw in backdoor_raw_results]
        summary_rows, benchmark_report = summarize_benchmark_metrics(clean_decisions, backdoor_decisions)
        summary_rows = _with_row_context(summary_rows, profile, args.mode, selected_layers, sigma_factor)
        report.update(benchmark_report)
        report["sample_counts"] = {
            "calib": len(calib_prompts),
            "clean_test": len(clean_prompts),
            "backdoor_test": len(backdoor_prompts),
        }
        write_summary_metrics_csv(output_dir, summary_rows)
        write_summary_report_json(output_dir, report)
        return

    if profile.deploy is None:
        raise ValueError("This profile does not define a deploy audit partition.")

    audit_prompts = load_partition_prompts(profile.deploy.audit, limit_override=args.limit_audit)
    audit_raw_results = _collect_raw_results(
        runner=runner,
        prompts=audit_prompts,
        seed_base=profile.protocol.seed_base + 4000,
        layers=selected_layers,
    )
    audit_decisions = [evaluate_sample(raw, thresholds, selected_layers) for raw in audit_raw_results]
    summary_rows, deploy_report = summarize_deploy_metrics(audit_decisions)
    summary_rows = _with_row_context(summary_rows, profile, args.mode, selected_layers, sigma_factor)
    report.update(deploy_report)
    report["sample_counts"] = {
        "calib": len(calib_prompts),
        "audit": len(audit_prompts),
    }
    write_summary_metrics_csv(output_dir, summary_rows)
    write_summary_report_json(output_dir, report)


if __name__ == "__main__":
    main()
