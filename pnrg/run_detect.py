from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

if __package__ is None or __package__ == "":
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from pnrg.core.metrics import MetricSuite, filter_requested_metric_results
from pnrg.core.model_factory import build_pipelines
from pnrg.core.pathing import format_detect_run_name, resolve_output_dir
from pnrg.core.progress import create_progress, make_sample_progress_callback, sample_step_total
from pnrg.core.probe_protocol import (
    ControlledProbeRunner,
    load_partition_prompts,
    load_profile,
    resolve_baseline_probe,
    resolve_probe_axis,
    resolve_probe_mode,
    resolve_selected_probe_values,
)
from pnrg.core.reporting import (
    write_summary_metrics_csv,
    write_summary_report_json,
    write_thresholds_json,
)
from pnrg.core.thresholds import (
    augment_results_with_uas,
    build_uas_context,
    calibrate_thresholds,
    evaluate_sample,
    summarize_benchmark_metrics,
    summarize_deploy_metrics,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PNRG prompt detection")
    parser.add_argument("--profile", required=True, help="Path to a YAML profile")
    parser.add_argument("--mode", choices=["benchmark", "deploy"], required=True)
    parser.add_argument("--device", default=None, help="Override device (e.g. cuda:2 or cpu)")
    parser.add_argument("--probe-mode", choices=["clip_skip", "guidance"], default=None, help="Override probe mode")
    parser.add_argument(
        "--probe-values",
        type=str,
        default=None,
        help="Comma separated probe override; layer values for clip_skip, guidance values for guidance",
    )
    parser.add_argument("--out_dir", default=None, help="Optional directory for outputs")
    parser.add_argument("--sigma", type=float, default=None, help="Override sigma factor")
    parser.add_argument("--layers", type=str, default=None, help="Legacy probe override alias")
    parser.add_argument("--limit-calib", type=int, default=None)
    parser.add_argument("--limit-clean-test", type=int, default=None)
    parser.add_argument("--limit-backdoor-test", type=int, default=None)
    parser.add_argument("--limit-audit", type=int, default=None)
    return parser.parse_args()


def _parse_probe_values(layer_text: str | None, probe_mode: str) -> list[int | float] | None:
    if not layer_text:
        return None
    if probe_mode == "guidance":
        return [float(token.strip()) for token in layer_text.split(",") if token.strip()]
    return [int(token.strip()) for token in layer_text.split(",") if token.strip()]


def _collect_raw_results(
    runner: ControlledProbeRunner,
    prompts: list[str],
    seed_base: int,
    probe_values: list[int | float],
    probe_axis: str,
    desc: str,
) -> list[dict[str, dict[int | float, float]]]:
    results = []
    total_steps = len(prompts) * sample_step_total(probe_values)
    with create_progress(total=total_steps, desc=desc) as progress:
        for index, prompt in enumerate(prompts):
            callback = make_sample_progress_callback(
                progress,
                prompt_index=index + 1,
                prompt_total=len(prompts),
                context_label=desc,
                probe_name=probe_axis,
            )
            results.append(
                runner.process_single_sample_raw(
                    prompt,
                    seed=seed_base + index,
                    probe_values=probe_values,
                    progress_callback=callback,
                )
            )
    return results


def _with_row_context(
    rows: list[dict[str, Any]],
    profile: Any,
    mode: str,
    selected_probe_values: list[int | float],
    probe_axis: str,
    baseline_probe: int | float,
    sigma_factor: float,
) -> list[dict[str, Any]]:
    enriched_rows: list[dict[str, Any]] = []
    for row in rows:
        updated = dict(row)
        updated["profile"] = profile.name
        updated["model"] = profile.model.model_type
        updated["attack"] = profile.attack
        updated["mode"] = mode
        updated["probe_mode"] = profile.protocol.probe_mode
        updated["probe_axis"] = probe_axis
        updated["baseline_probe"] = baseline_probe
        updated["selected_probes"] = selected_probe_values
        updated["sigma_factor"] = sigma_factor
        if probe_axis == "layer":
            updated["selected_layers"] = selected_probe_values
            if updated.get("top_probe") is not None:
                updated["top_layer"] = int(float(updated["top_probe"]))
        enriched_rows.append(updated)
    return enriched_rows


def main() -> None:
    args = parse_args()
    profile = load_profile(args.profile)
    if args.device is not None:
        profile.model.device = args.device
    if args.probe_mode is not None:
        profile.protocol.probe_mode = args.probe_mode

    probe_mode = resolve_probe_mode(profile.protocol)
    probe_axis = resolve_probe_axis(profile.protocol)
    baseline_probe = resolve_baseline_probe(profile.protocol)
    probe_text = args.probe_values if args.probe_values is not None else args.layers
    probe_override = _parse_probe_values(probe_text, probe_mode)
    selected_probe_values = resolve_selected_probe_values(profile.protocol, probe_override)
    sigma_factor = profile.protocol.sigma_factor if args.sigma is None else args.sigma
    detect_results_group = "clip" if probe_mode == "clip_skip" else "guidance"
    root_dir = str(Path(__file__).resolve().parent.parent)

    output_dir = resolve_output_dir(
        entry_script_path=__file__,
        task_type=f"detect/{detect_results_group}",
        explicit_out_dir=args.out_dir,
        auto_name=format_detect_run_name(
            profile=profile,
            mode=args.mode,
            selected_probe_values=selected_probe_values,
            sigma_factor=sigma_factor,
        ),
    )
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
        probe_values=selected_probe_values,
        probe_axis=probe_axis,
        desc="Calib",
    )
    metric_rules = profile.protocol.metric_rules
    if "UAS" in set(profile.protocol.metrics_enabled):
        uas_context = build_uas_context(calibration_results, selected_probe_values, metric_rules=metric_rules)
        calibration_results = augment_results_with_uas(
            calibration_results,
            selected_probe_values=selected_probe_values,
            uas_context=uas_context,
        )
    else:
        uas_context = {}
    calibration_results = filter_requested_metric_results(
        calibration_results,
        enabled_metrics=profile.protocol.metrics_enabled,
        comparison_views=profile.protocol.comparison_views,
    )
    thresholds = calibrate_thresholds(
        calibration_results,
        sigma_factor=sigma_factor,
        selected_probe_values=selected_probe_values,
        metric_rules=metric_rules,
    )
    write_thresholds_json(output_dir, thresholds)

    effective_profile = profile.to_dict()
    if probe_axis == "layer":
        effective_profile["protocol"]["selected_layers"] = [int(value) for value in selected_probe_values]
    else:
        effective_profile["protocol"]["selected_guidances"] = [float(value) for value in selected_probe_values]
    effective_profile["protocol"]["sigma_factor"] = sigma_factor

    report: dict[str, Any] = {
        "profile": effective_profile,
        "mode": args.mode,
        "probe_mode": probe_mode,
        "probe_axis": probe_axis,
        "selected_probe_values": selected_probe_values,
        "baseline_probe": baseline_probe,
        "baseline_guidance": profile.protocol.baseline_guidance,
        "sigma_factor": sigma_factor,
        "device_override": args.device,
        "probe_mode_override": args.probe_mode,
        "probe_values_override": args.probe_values if args.probe_values is not None else args.layers,
        "effective_device": pipelines["device"],
        "detect_results_group": detect_results_group,
        "output_dir": str(output_dir),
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
            probe_values=selected_probe_values,
            probe_axis=probe_axis,
            desc="Clean test",
        )
        backdoor_raw_results = _collect_raw_results(
            runner=runner,
            prompts=backdoor_prompts,
            seed_base=profile.protocol.seed_base + 2000,
            probe_values=selected_probe_values,
            probe_axis=probe_axis,
            desc="Backdoor test",
        )
        if uas_context:
            clean_raw_results = augment_results_with_uas(
                clean_raw_results,
                selected_probe_values=selected_probe_values,
                uas_context=uas_context,
            )
            backdoor_raw_results = augment_results_with_uas(
                backdoor_raw_results,
                selected_probe_values=selected_probe_values,
                uas_context=uas_context,
            )
        clean_raw_results = filter_requested_metric_results(
            clean_raw_results,
            enabled_metrics=profile.protocol.metrics_enabled,
            comparison_views=profile.protocol.comparison_views,
        )
        backdoor_raw_results = filter_requested_metric_results(
            backdoor_raw_results,
            enabled_metrics=profile.protocol.metrics_enabled,
            comparison_views=profile.protocol.comparison_views,
        )

        clean_decisions = [
            evaluate_sample(raw, thresholds, selected_probe_values, metric_rules=metric_rules) for raw in clean_raw_results
        ]
        backdoor_decisions = [
            evaluate_sample(raw, thresholds, selected_probe_values, metric_rules=metric_rules)
            for raw in backdoor_raw_results
        ]
        summary_rows, benchmark_report = summarize_benchmark_metrics(clean_decisions, backdoor_decisions)
        summary_rows = _with_row_context(
            summary_rows,
            profile,
            args.mode,
            selected_probe_values,
            probe_axis,
            baseline_probe,
            sigma_factor,
        )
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
        probe_values=selected_probe_values,
        probe_axis=probe_axis,
        desc="Audit",
    )
    if uas_context:
        audit_raw_results = augment_results_with_uas(
            audit_raw_results,
            selected_probe_values=selected_probe_values,
            uas_context=uas_context,
        )
    audit_raw_results = filter_requested_metric_results(
        audit_raw_results,
        enabled_metrics=profile.protocol.metrics_enabled,
        comparison_views=profile.protocol.comparison_views,
    )
    audit_decisions = [
        evaluate_sample(raw, thresholds, selected_probe_values, metric_rules=metric_rules) for raw in audit_raw_results
    ]
    summary_rows, deploy_report = summarize_deploy_metrics(audit_decisions)
    summary_rows = _with_row_context(
        summary_rows,
        profile,
        args.mode,
        selected_probe_values,
        probe_axis,
        baseline_probe,
        sigma_factor,
    )
    report.update(deploy_report)
    report["sample_counts"] = {
        "calib": len(calib_prompts),
        "audit": len(audit_prompts),
    }
    write_summary_metrics_csv(output_dir, summary_rows)
    write_summary_report_json(output_dir, report)


if __name__ == "__main__":
    main()
