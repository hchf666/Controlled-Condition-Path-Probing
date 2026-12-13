from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ is None or __package__ == "":
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from pnrg.core.analysis import (
    collect_layerwise_results,
    plot_layerwise_results,
    summarize_layerwise_results,
    write_layerwise_csv,
)
from pnrg.core.metrics import MetricSuite
from pnrg.core.model_factory import build_pipelines
from pnrg.core.pathing import format_analysis_run_name, resolve_output_dir
from pnrg.core.probe_protocol import (
    ControlledProbeRunner,
    load_partition_prompts,
    load_profile,
    resolve_baseline_probe,
    resolve_probe_axis,
    resolve_probe_mode,
    resolve_selected_probe_values,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PNRG probe analysis and visualization")
    parser.add_argument("--profile", required=True, help="Path to a YAML profile")
    parser.add_argument("--out_dir", default=None, help="Optional directory for outputs")
    parser.add_argument("--probe-mode", choices=["clip_skip", "guidance"], default=None, help="Override probe mode")
    parser.add_argument(
        "--probe-values",
        type=str,
        default=None,
        help="Comma separated probe override; layer values for clip_skip, guidance values for guidance",
    )
    parser.add_argument("--layers", type=str, default=None, help="Legacy probe override alias")
    parser.add_argument("--limit-clean", type=int, default=None)
    parser.add_argument("--limit-backdoor", type=int, default=None)
    parser.add_argument("--visual-samples", type=int, default=10)
    parser.add_argument(
        "--visual-probe-values",
        type=str,
        default=None,
        help="Comma separated visual probe override; layer values for clip_skip, guidance values for guidance",
    )
    parser.add_argument("--visual-layers", type=str, default=None, help="Legacy visual probe override alias")
    return parser.parse_args()


def _parse_probe_values(layer_text: str | None, probe_mode: str) -> list[int | float] | None:
    if not layer_text:
        return None
    if probe_mode == "guidance":
        return [float(token.strip()) for token in layer_text.split(",") if token.strip()]
    return [int(token.strip()) for token in layer_text.split(",") if token.strip()]


def main() -> None:
    args = parse_args()
    profile = load_profile(args.profile)
    if args.probe_mode is not None:
        profile.protocol.probe_mode = args.probe_mode
    probe_mode = resolve_probe_mode(profile.protocol)
    probe_axis = resolve_probe_axis(profile.protocol)
    baseline_probe = resolve_baseline_probe(profile.protocol)
    probe_text = args.probe_values if args.probe_values is not None else args.layers
    visual_probe_text = args.visual_probe_values if args.visual_probe_values is not None else args.visual_layers
    selected_probe_values = resolve_selected_probe_values(profile.protocol, _parse_probe_values(probe_text, probe_mode))
    visual_probe_values = _parse_probe_values(visual_probe_text, probe_mode)
    analysis_results_group = "clip" if probe_mode == "clip_skip" else "guidance"
    root_dir = str(Path(__file__).resolve().parent.parent)

    output_dir = resolve_output_dir(
        entry_script_path=__file__,
        task_type=f"analysis/{analysis_results_group}",
        explicit_out_dir=args.out_dir,
        auto_name=format_analysis_run_name(profile=profile, selected_probe_values=selected_probe_values),
    )
    pipelines = build_pipelines(profile)
    metric_suite = MetricSuite(
        device=pipelines["device"],
        enabled_metrics=profile.protocol.metrics_enabled,
        root_dir=root_dir,
    )
    runner = ControlledProbeRunner(profile=profile, pipelines=pipelines, metric_suite=metric_suite)

    analysis_clean = profile.analysis.clean if profile.analysis is not None else profile.benchmark.clean_test
    analysis_backdoor = profile.analysis.backdoor if profile.analysis is not None else profile.benchmark.backdoor_test

    clean_prompts = load_partition_prompts(analysis_clean, limit_override=args.limit_clean)
    backdoor_prompts = load_partition_prompts(analysis_backdoor, limit_override=args.limit_backdoor)

    collector = collect_layerwise_results(
        runner=runner,
        clean_prompts=clean_prompts,
        backdoor_prompts=backdoor_prompts,
        seed_base=profile.protocol.seed_base,
        probe_values=selected_probe_values,
        probe_axis=probe_axis,
        baseline_probe=baseline_probe,
        metrics_enabled=profile.protocol.metrics_enabled,
        comparison_views=profile.protocol.comparison_views,
        metric_rules=profile.protocol.metric_rules,
        out_dir=output_dir,
        visual_sample_limit=args.visual_samples,
        visual_probe_values=visual_probe_values,
    )

    rows = summarize_layerwise_results(
        collector,
        profile=profile,
        probe_values=selected_probe_values,
        probe_axis=probe_axis,
        baseline_probe=baseline_probe,
    )
    csv_path = write_layerwise_csv(output_dir, rows)
    figure_path = plot_layerwise_results(
        collector,
        profile=profile,
        probe_values=selected_probe_values,
        probe_axis=probe_axis,
        baseline_probe=baseline_probe,
        out_dir=output_dir,
    )

    effective_profile = profile.to_dict()
    if probe_axis == "layer":
        effective_profile["protocol"]["selected_layers"] = [int(value) for value in selected_probe_values]
    else:
        effective_profile["protocol"]["selected_guidances"] = [float(value) for value in selected_probe_values]

    report = {
        "profile": effective_profile,
        "probe_mode": probe_mode,
        "probe_axis": probe_axis,
        "baseline_probe": baseline_probe,
        "baseline_guidance": profile.protocol.baseline_guidance,
        "analysis_results_group": analysis_results_group,
        "selected_probe_values": selected_probe_values,
        "probe_mode_override": args.probe_mode,
        "probe_values_override": probe_text,
        "visual_probe_values_override": visual_probe_text,
        "visual_probe_values": visual_probe_values if visual_probe_values is not None else selected_probe_values,
        "visual_samples": args.visual_samples,
        "comparison_views": profile.protocol.comparison_views,
        "metrics_enabled": profile.protocol.metrics_enabled,
        "analysis_source": "analysis" if profile.analysis is not None else "benchmark_fallback",
        "analysis_partitions": {
            "clean": analysis_clean.__dict__,
            "backdoor": analysis_backdoor.__dict__,
        },
        "clean_prompt_count": len(clean_prompts),
        "backdoor_prompt_count": len(backdoor_prompts),
        "output_dir": str(output_dir),
        "outputs": {
            "layerwise_csv": str(csv_path),
            "figure": str(figure_path),
            "visual_dir": str(Path(output_dir) / "visual_samples"),
        },
    }

    with open(Path(output_dir) / "analysis_report.json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
