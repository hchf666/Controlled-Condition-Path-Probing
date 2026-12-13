from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
from matplotlib.ticker import MaxNLocator

from pnrg.core.metrics import filter_requested_metric_results
from pnrg.core.progress import make_sample_progress_callback, sample_step_total
from pnrg.core.probe_protocol import resolve_probe_axis, resolve_probe_mode
from pnrg.core.thresholds import (
    augment_results_with_uas,
    build_uas_context,
    calibrate_thresholds,
    evaluate_sample,
    summarize_benchmark_metrics,
)


sns.set_theme(style="whitegrid", context="paper", font_scale=1.2)

LINE_COLOR = "#163d73"
MARKER_FACE = "#4f83c2"
GRID_COLOR = "#d9dee7"
ACCENT_FILL = "#dbe7f6"
TEXT_PRIMARY = "#1f2937"
TEXT_SECONDARY = "#667085"
PLOT_METRIC_KEY = "Int_MSE"
PLOT_RC_PARAMS = {
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
    "savefig.edgecolor": "white",
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.05,
    "savefig.dpi": 300,
    "axes.edgecolor": "#d8d1c7",
    "axes.labelcolor": "#4b5563",
    "axes.linewidth": 0.9,
    "axes.grid": True,
    "axes.axisbelow": True,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": "#6b7280",
    "ytick.color": "#6b7280",
    "xtick.labelsize": 9.5,
    "ytick.labelsize": 9.5,
    "grid.color": "#e7e5e4",
    "grid.linewidth": 0.7,
    "grid.alpha": 0.65,
    "legend.frameon": False,
}


def collect_combo_raw_results(
    runner: Any,
    prompts: list[str],
    seed_base: int,
    probe_values: list[int | float],
    probe_axis: str,
    progress: Any,
    combo_label: str,
    split_label: str,
) -> list[dict[str, dict[int | float, float]]]:
    results: list[dict[str, dict[int | float, float]]] = []
    for index, prompt in enumerate(prompts):
        callback = make_sample_progress_callback(
            progress,
            prompt_index=index + 1,
            prompt_total=len(prompts),
            context_label=f"{combo_label} | {split_label}",
            probe_name=probe_axis,
        )
        results.append(
            runner.process_single_sample_raw(
                prompt=prompt,
                seed=seed_base + index,
                probe_values=probe_values,
                progress_callback=callback,
            )
        )
    return results


def benchmark_combo_rows(
    *,
    runner: Any,
    profile: Any,
    calib_prompts: list[str],
    clean_prompts: list[str],
    backdoor_prompts: list[str],
    low_res_size: int,
    probe_value: int | float,
    progress: Any,
) -> list[dict[str, Any]]:
    probe_mode = resolve_probe_mode(profile.protocol)
    probe_axis = resolve_probe_axis(profile.protocol)
    selected_probe_values: list[int | float] = [probe_value]

    profile.protocol.low_res_size = int(low_res_size)
    if probe_mode == "guidance":
        profile.protocol.selected_guidances = [float(probe_value)]
    else:
        profile.protocol.selected_layers = [int(probe_value)]

    combo_label = (
        f"lr={low_res_size} | "
        f"{'guidance' if probe_axis == 'guidance' else 'layer'}={_format_probe_value(probe_value)}"
    )

    calib_raw = collect_combo_raw_results(
        runner=runner,
        prompts=calib_prompts,
        seed_base=profile.protocol.seed_base,
        probe_values=selected_probe_values,
        probe_axis=probe_axis,
        progress=progress,
        combo_label=combo_label,
        split_label="calib",
    )
    metric_rules = profile.protocol.metric_rules
    if "UAS" in set(profile.protocol.metrics_enabled):
        uas_context = build_uas_context(calib_raw, selected_probe_values, metric_rules=metric_rules)
        calib_raw = augment_results_with_uas(
            calib_raw,
            selected_probe_values=selected_probe_values,
            uas_context=uas_context,
        )
    else:
        uas_context = {}
    calib_raw = filter_requested_metric_results(
        calib_raw,
        enabled_metrics=profile.protocol.metrics_enabled,
        comparison_views=profile.protocol.comparison_views,
    )
    thresholds = calibrate_thresholds(
        calib_raw,
        sigma_factor=profile.protocol.sigma_factor,
        selected_probe_values=selected_probe_values,
        metric_rules=metric_rules,
    )

    clean_raw = collect_combo_raw_results(
        runner=runner,
        prompts=clean_prompts,
        seed_base=profile.protocol.seed_base + 2000,
        probe_values=selected_probe_values,
        probe_axis=probe_axis,
        progress=progress,
        combo_label=combo_label,
        split_label="clean",
    )
    backdoor_raw = collect_combo_raw_results(
        runner=runner,
        prompts=backdoor_prompts,
        seed_base=profile.protocol.seed_base + 2000,
        probe_values=selected_probe_values,
        probe_axis=probe_axis,
        progress=progress,
        combo_label=combo_label,
        split_label="backdoor",
    )
    if uas_context:
        clean_raw = augment_results_with_uas(
            clean_raw,
            selected_probe_values=selected_probe_values,
            uas_context=uas_context,
        )
        backdoor_raw = augment_results_with_uas(
            backdoor_raw,
            selected_probe_values=selected_probe_values,
            uas_context=uas_context,
        )
    clean_raw = filter_requested_metric_results(
        clean_raw,
        enabled_metrics=profile.protocol.metrics_enabled,
        comparison_views=profile.protocol.comparison_views,
    )
    backdoor_raw = filter_requested_metric_results(
        backdoor_raw,
        enabled_metrics=profile.protocol.metrics_enabled,
        comparison_views=profile.protocol.comparison_views,
    )

    clean_decisions = [
        evaluate_sample(raw, thresholds, selected_probe_values, metric_rules=metric_rules) for raw in clean_raw
    ]
    backdoor_decisions = [
        evaluate_sample(raw, thresholds, selected_probe_values, metric_rules=metric_rules) for raw in backdoor_raw
    ]
    summary_rows, _ = summarize_benchmark_metrics(clean_decisions, backdoor_decisions)

    result_rows: list[dict[str, Any]] = []
    for row in summary_rows:
        result_rows.append(
            {
                "profile": profile.name,
                "model": profile.model.model_type,
                "attack": profile.attack,
                "probe_mode": probe_mode,
                "probe_axis": probe_axis,
                "low_res_size": int(low_res_size),
                "probe_value": probe_value,
                "metric_key": row["metric"],
                "acc": float(row["acc"]),
            }
        )

    return result_rows


def rank_metrics(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        grouped[str(row["metric_key"])].append(float(row["acc"]))

    ranking = [
        {
            "metric_key": metric_key,
            "mean_acc": round(float(np.mean(values)), 6),
            "combo_count": len(values),
        }
        for metric_key, values in grouped.items()
    ]
    ranking.sort(key=lambda item: (-float(item["mean_acc"]), str(item["metric_key"])))
    return ranking


def select_best_metric(rows: list[dict[str, Any]]) -> str:
    ranking = rank_metrics(rows)
    if not ranking:
        raise ValueError("No ablation rows were produced; cannot select a best metric.")
    return str(ranking[0]["metric_key"])


def filter_metric_rows(rows: list[dict[str, Any]], metric_key: str) -> list[dict[str, Any]]:
    filtered = [row for row in rows if str(row["metric_key"]) == metric_key]
    if not filtered:
        available = sorted({str(row.get("metric_key", "")) for row in rows if row.get("metric_key")})
        available_text = ", ".join(available) if available else "none"
        raise ValueError(
            f"No ablation rows found for metric_key={metric_key!r}; "
            f"available metric keys: {available_text}"
        )
    filtered.sort(key=lambda row: (int(row["low_res_size"]), float(row["probe_value"])))
    return filtered


def filter_best_metric_rows(rows: list[dict[str, Any]], best_metric_key: str) -> list[dict[str, Any]]:
    return filter_metric_rows(rows, best_metric_key)


def write_ablation_all_metrics_csv(out_dir: str | Path, rows: list[dict[str, Any]]) -> Path:
    path = Path(out_dir) / "ablation_all_metrics.csv"
    _write_csv(
        path,
        rows,
        fieldnames=[
            "profile",
            "model",
            "attack",
            "probe_mode",
            "probe_axis",
            "low_res_size",
            "probe_value",
            "metric_key",
            "acc",
        ],
    )
    return path


def write_ablation_metric_ranking_csv(out_dir: str | Path, rows: list[dict[str, Any]]) -> Path:
    path = Path(out_dir) / "ablation_metric_ranking.csv"
    _write_csv(path, rows, fieldnames=["metric_key", "mean_acc", "combo_count"])
    return path


def write_ablation_best_metric_csv(out_dir: str | Path, rows: list[dict[str, Any]]) -> Path:
    path = Path(out_dir) / "ablation_best_metric.csv"
    _write_csv(path, rows, fieldnames=["low_res_size", "probe_value", "metric_key", "acc"])
    return path


def write_ablation_plot_metric_csv(out_dir: str | Path, rows: list[dict[str, Any]]) -> Path:
    path = Path(out_dir) / "ablation_plot_metric.csv"
    _write_csv(path, rows, fieldnames=["low_res_size", "probe_value", "metric_key", "acc"])
    return path


def write_ablation_report_json(out_dir: str | Path, report: dict[str, Any]) -> Path:
    path = Path(out_dir) / "ablation_report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    return path


def plot_ablation_figures(
    *,
    out_dir: str | Path,
    plot_rows: list[dict[str, Any]],
    probe_mode: str,
    probe_axis: str,
    plot_metric_key: str,
) -> list[Path]:
    plots_dir = Path(out_dir) / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    low_res_values = sorted({int(row["low_res_size"]) for row in plot_rows})
    probe_values = _sorted_probe_values({row["probe_value"] for row in plot_rows})

    paths: list[Path] = []

    for probe_value in probe_values:
        rows = [row for row in plot_rows if _probe_equal(row["probe_value"], probe_value)]
        rows.sort(key=lambda row: int(row["low_res_size"]))
        x = [int(row["low_res_size"]) for row in rows]
        y = [float(row["acc"]) * 100.0 for row in rows]
        path = plots_dir / f"acc_vs_lowres__probe{_format_probe_tag(probe_value)}.png"
        _plot_single_line(
            x=x,
            y=y,
            xlabel="Low-Resolution Size",
            ylabel="ACC (%)",
            title=f"Low-Resolution Ablation | {_probe_title(probe_axis, probe_value)} | {plot_metric_key}",
            out_path=path,
        )
        paths.append(path)

    for low_res_size in low_res_values:
        rows = [row for row in plot_rows if int(row["low_res_size"]) == low_res_size]
        rows.sort(key=lambda row: float(row["probe_value"]))
        x = [_display_probe_value(row["probe_value"]) for row in rows]
        y = [float(row["acc"]) * 100.0 for row in rows]
        path = plots_dir / f"acc_vs_probe__lr{low_res_size}.png"
        _plot_single_line(
            x=x,
            y=y,
            xlabel="Guidance Value" if probe_axis == "guidance" else "Layer",
            ylabel="ACC (%)",
            title=f"{_probe_axis_title(probe_axis)} Ablation | Low-Res {low_res_size} | {plot_metric_key}",
            out_path=path,
        )
        paths.append(path)

    return paths


def ablation_total_steps(calib_count: int, clean_count: int, backdoor_count: int, combo_count: int) -> int:
    sample_steps = sample_step_total([0])
    return combo_count * (calib_count + clean_count + backdoor_count) * sample_steps


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _plot_single_line(
    *,
    x: list[Any],
    y: list[float],
    xlabel: str,
    ylabel: str,
    title: str,
    out_path: Path,
) -> None:
    with plt.rc_context(PLOT_RC_PARAMS):
        fig, ax = plt.subplots(figsize=(6.4, 4.2))
        x_positions = np.arange(len(x))
        y_values = np.asarray(y, dtype=float)
        best_idx = int(np.argmax(y_values))

        ax.axvspan(best_idx - 0.35, best_idx + 0.35, color=ACCENT_FILL, alpha=0.28, zorder=0)
        ax.plot(
            x_positions,
            y_values,
            color=LINE_COLOR,
            linewidth=2.4,
            marker="o",
            markersize=7.2,
            markerfacecolor=MARKER_FACE,
            markeredgecolor=LINE_COLOR,
            markeredgewidth=1.2,
            zorder=3,
        )
        ax.scatter(
            [x_positions[best_idx]],
            [y_values[best_idx]],
            s=92,
            color=LINE_COLOR,
            edgecolors="white",
            linewidths=1.4,
            zorder=4,
        )
        ax.annotate(
            f"best {y_values[best_idx]:.1f}",
            xy=(x_positions[best_idx], y_values[best_idx]),
            xytext=(0, 11),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=9.2,
            color=TEXT_SECONDARY,
        )

        ax.set_xticks(x_positions)
        ax.set_xticklabels([str(value) for value in x])
        ax.set_xlabel(xlabel, labelpad=6)
        ax.set_ylabel(ylabel, labelpad=6)

        y_min = float(np.min(y_values))
        y_max = float(np.max(y_values))
        y_pad = max(1.2, (y_max - y_min) * 0.2 if y_max > y_min else 1.8)
        ax.set_ylim(max(0.0, y_min - y_pad), min(100.0, y_max + y_pad))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6))

        ax.grid(True, axis="y", linestyle="-", linewidth=0.75, alpha=0.55, color=GRID_COLOR)
        ax.grid(True, axis="x", linestyle="--", linewidth=0.55, alpha=0.35, color=GRID_COLOR)
        ax.set_axisbelow(True)

        fig.suptitle(
            title,
            x=0.11,
            y=0.955,
            ha="left",
            fontsize=16,
            fontweight="semibold",
            color=TEXT_PRIMARY,
        )

        sns.despine(ax=ax, top=True, right=True)
        fig.subplots_adjust(left=0.12, right=0.98, bottom=0.14, top=0.86)
        fig.savefig(out_path, dpi=300, bbox_inches="tight")
        plt.close(fig)


def _sorted_probe_values(values: set[int | float]) -> list[int | float]:
    return sorted(values, key=float)


def _probe_equal(left: int | float, right: int | float) -> bool:
    return float(left) == float(right)


def _format_probe_tag(value: int | float) -> str:
    if isinstance(value, float) and not value.is_integer():
        return f"{value:.4f}".rstrip("0").rstrip(".").replace(".", "p")
    return str(int(float(value)))


def _display_probe_value(value: int | float) -> int | float:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _format_probe_value(value: int | float) -> str:
    displayed = _display_probe_value(value)
    return str(displayed)


def _probe_title(probe_axis: str, probe_value: int | float) -> str:
    prefix = "Guidance" if probe_axis == "guidance" else "Layer"
    return f"{prefix} {_display_probe_value(probe_value)}"


def _probe_axis_title(probe_axis: str) -> str:
    return "Guidance" if probe_axis == "guidance" else "Layer"
