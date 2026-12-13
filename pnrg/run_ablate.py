from __future__ import annotations

import argparse
import itertools
import sys
from pathlib import Path

if __package__ is None or __package__ == "":
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from pnrg.core.ablation import (
    PLOT_METRIC_KEY,
    ablation_total_steps,
    benchmark_combo_rows,
    filter_best_metric_rows,
    filter_metric_rows,
    plot_ablation_figures,
    rank_metrics,
    select_best_metric,
    write_ablation_all_metrics_csv,
    write_ablation_best_metric_csv,
    write_ablation_metric_ranking_csv,
    write_ablation_plot_metric_csv,
    write_ablation_report_json,
)
from pnrg.core.metrics import MetricSuite
from pnrg.core.model_factory import build_pipelines
from pnrg.core.pathing import format_ablation_run_name, resolve_output_dir
from pnrg.core.progress import create_progress
from pnrg.core.probe_protocol import (
    load_partition_prompts,
    load_profile,
    resolve_probe_axis,
    resolve_probe_mode,
)
from pnrg.core.probe_protocol import ControlledProbeRunner


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PNRG ablation experiments")
    parser.add_argument("--profile", required=True, help="Path to a runtime YAML profile")
    parser.add_argument("--lowres-values", required=True, help="Comma separated low_res_size values")
    parser.add_argument("--probe-values", required=True, help="Comma separated probe values")
    parser.add_argument("--device", default=None, help="Override device (e.g. cuda:2 or cpu)")
    parser.add_argument("--probe-mode", choices=["clip_skip", "guidance"], default=None, help="Override probe mode")
    parser.add_argument("--out_dir", default=None, help="Optional directory for outputs")
    parser.add_argument("--limit-calib", type=int, default=None)
    parser.add_argument("--limit-clean-test", type=int, default=None)
    parser.add_argument("--limit-backdoor-test", type=int, default=None)
    return parser.parse_args()


def _parse_lowres_values(text: str) -> list[int]:
    values = [int(token.strip()) for token in text.split(",") if token.strip()]
    if not values:
        raise ValueError("`--lowres-values` must contain at least one integer.")
    return values


def _parse_probe_values(text: str, probe_mode: str) -> list[int | float]:
    if probe_mode == "guidance":
        values: list[int | float] = [float(token.strip()) for token in text.split(",") if token.strip()]
    else:
        values = [int(token.strip()) for token in text.split(",") if token.strip()]
    if not values:
        raise ValueError("`--probe-values` must contain at least one value.")
    return values


def main() -> None:
    args = parse_args()
    profile = load_profile(args.profile)
    if args.device is not None:
        profile.model.device = args.device
    if args.probe_mode is not None:
        profile.protocol.probe_mode = args.probe_mode

    probe_mode = resolve_probe_mode(profile.protocol)
    probe_axis = resolve_probe_axis(profile.protocol)
    lowres_values = _parse_lowres_values(args.lowres_values)
    probe_values = _parse_probe_values(args.probe_values, probe_mode)

    output_dir = resolve_output_dir(
        entry_script_path=__file__,
        task_type="ablation",
        explicit_out_dir=args.out_dir,
        auto_name=format_ablation_run_name(
            profile=profile,
            lowres_values=lowres_values,
            probe_values=probe_values,
        ),
    )
    root_dir = str(Path(__file__).resolve().parent.parent)

    pipelines = build_pipelines(profile)
    metric_suite = MetricSuite(
        device=pipelines["device"],
        enabled_metrics=profile.protocol.metrics_enabled,
        root_dir=root_dir,
    )
    runner = ControlledProbeRunner(profile=profile, pipelines=pipelines, metric_suite=metric_suite)

    calib_prompts = load_partition_prompts(profile.benchmark.calib, limit_override=args.limit_calib)
    clean_prompts = load_partition_prompts(profile.benchmark.clean_test, limit_override=args.limit_clean_test)
    backdoor_prompts = load_partition_prompts(
        profile.benchmark.backdoor_test,
        limit_override=args.limit_backdoor_test,
    )

    combos = list(itertools.product(lowres_values, probe_values))
    total_steps = ablation_total_steps(
        calib_count=len(calib_prompts),
        clean_count=len(clean_prompts),
        backdoor_count=len(backdoor_prompts),
        combo_count=len(combos),
    )

    all_rows = []
    with create_progress(total=total_steps, desc="Ablation") as progress:
        for low_res_size, probe_value in combos:
            all_rows.extend(
                benchmark_combo_rows(
                    runner=runner,
                    profile=profile,
                    calib_prompts=calib_prompts,
                    clean_prompts=clean_prompts,
                    backdoor_prompts=backdoor_prompts,
                    low_res_size=low_res_size,
                    probe_value=probe_value,
                    progress=progress,
                )
            )

    ranking_rows = rank_metrics(all_rows)
    best_metric_key = select_best_metric(all_rows)
    best_rows = filter_best_metric_rows(all_rows, best_metric_key)
    plot_metric_key = PLOT_METRIC_KEY
    plot_rows = filter_metric_rows(all_rows, plot_metric_key)

    all_metrics_csv = write_ablation_all_metrics_csv(output_dir, all_rows)
    ranking_csv = write_ablation_metric_ranking_csv(output_dir, ranking_rows)
    best_metric_csv = write_ablation_best_metric_csv(output_dir, best_rows)
    plot_metric_csv = write_ablation_plot_metric_csv(output_dir, plot_rows)
    plot_paths = plot_ablation_figures(
        out_dir=output_dir,
        plot_rows=plot_rows,
        probe_mode=probe_mode,
        probe_axis=probe_axis,
        plot_metric_key=plot_metric_key,
    )

    report = {
        "profile_path": str(Path(args.profile).resolve()),
        "profile_name": profile.name,
        "model": profile.model.model_type,
        "attack": profile.attack,
        "probe_mode": probe_mode,
        "probe_mode_override": args.probe_mode,
        "probe_axis": probe_axis,
        "low_res_values": lowres_values,
        "probe_values": probe_values,
        "best_metric_key": best_metric_key,
        "plot_metric_key": plot_metric_key,
        "combo_count": len(combos),
        "sample_counts": {
            "calib": len(calib_prompts),
            "clean_test": len(clean_prompts),
            "backdoor_test": len(backdoor_prompts),
        },
        "output_dir": str(output_dir),
        "outputs": {
            "ablation_all_metrics_csv": str(all_metrics_csv),
            "ablation_metric_ranking_csv": str(ranking_csv),
            "ablation_best_metric_csv": str(best_metric_csv),
            "ablation_plot_metric_csv": str(plot_metric_csv),
            "plot_count": len(plot_paths),
            "plots": [str(path) for path in plot_paths],
        },
    }
    write_ablation_report_json(output_dir, report)


if __name__ == "__main__":
    main()
