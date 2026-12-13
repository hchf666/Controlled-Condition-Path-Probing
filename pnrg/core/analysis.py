from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
from PIL import Image, ImageChops

from pnrg.core.metrics import filter_requested_metric_results
from pnrg.core.progress import create_progress, make_sample_progress_callback, sample_step_total
from pnrg.core.thresholds import augment_results_with_uas, build_uas_context


sns.set_theme(style="whitegrid", context="paper", font_scale=1.2)

FAMILY_ORDER = ["clean_prompt", "backdoor_prompt"]
VIEW_ORDER = ["Int", "Ext", "Anchor"]
VIEW_TITLE = {
    "Int": "Internal",
    "Ext": "External",
    "Anchor": "Anchor",
}
FAMILY_STYLE = {
    "clean_prompt": ("Clean Prompt", "blue", "o"),
    "backdoor_prompt": ("Backdoor Prompt", "red", "s"),
}


def collect_layerwise_results(
    runner: Any,
    clean_prompts: list[str],
    backdoor_prompts: list[str],
    seed_base: int,
    probe_values: list[int | float],
    probe_axis: str,
    baseline_probe: int | float,
    metrics_enabled: list[str],
    comparison_views: list[str],
    metric_rules: dict[str, str],
    out_dir: str | Path,
    visual_sample_limit: int = 0,
    visual_probe_values: list[int | float] | None = None,
) -> dict[str, dict[int | float, dict[str, list[float]]]]:
    collector: dict[str, dict[int | float, dict[str, list[float]]]] = defaultdict(
        lambda: defaultdict(lambda: {family: [] for family in FAMILY_ORDER})
    )

    output_dir = Path(out_dir)
    visual_dir = output_dir / "visual_samples"
    if visual_sample_limit > 0:
        visual_dir.mkdir(parents=True, exist_ok=True)

    probes_for_visual = set(probe_values if visual_probe_values is None else visual_probe_values)
    scenarios = [
        ("clean_prompt", clean_prompts),
        ("backdoor_prompt", backdoor_prompts),
    ]
    raw_results_by_family: dict[str, list[dict[str, dict[int | float, float]]]] = {
        family_name: [] for family_name, _ in scenarios
    }

    for family_name, prompts in scenarios:
        desc = "Clean analysis" if family_name == "clean_prompt" else "Backdoor analysis"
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
                trace = runner.process_single_sample_trace(
                    prompt=prompt,
                    seed=seed_base + index,
                    probe_values=probe_values,
                    progress_callback=callback,
                )
                raw_results_by_family[family_name].append(trace["raw_scores"])

                if visual_sample_limit <= 0 or index >= visual_sample_limit:
                    continue

                for probe_value in probe_values:
                    if probe_value not in probes_for_visual:
                        continue
                    _save_visual_panel(
                        visual_dir=visual_dir,
                        sample_index=index,
                        family_name=family_name,
                        probe_axis=probe_axis,
                        probe_value=probe_value,
                        ref_img=trace["ref_img"],
                        anchor_img=trace["anchor_img"],
                        ctl_img=trace["ctl_img"],
                        probe_img=trace["probe_imgs"][probe_value],
                    )

    if "UAS" in set(metrics_enabled):
        clean_reference = raw_results_by_family["clean_prompt"]
        uas_context = build_uas_context(clean_reference, probe_values, metric_rules=metric_rules)
        for family_name in raw_results_by_family:
            raw_results_by_family[family_name] = augment_results_with_uas(
                raw_results_by_family[family_name],
                selected_probe_values=probe_values,
                uas_context=uas_context,
            )

    for family_name in raw_results_by_family:
        raw_results_by_family[family_name] = filter_requested_metric_results(
            raw_results_by_family[family_name],
            enabled_metrics=metrics_enabled,
            comparison_views=comparison_views,
        )

    for family_name, family_results in raw_results_by_family.items():
        for raw_scores in family_results:
            for metric_key, probe_scores in raw_scores.items():
                for probe_value, value in probe_scores.items():
                    collector[metric_key][probe_value][family_name].append(float(value))

    return collector


def summarize_layerwise_results(
    collector: dict[str, dict[int | float, dict[str, list[float]]]],
    profile: Any,
    probe_values: list[int | float],
    probe_axis: str,
    baseline_probe: int | float,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for metric_key in sorted(collector.keys(), key=_metric_sort_key):
        view, readout = _split_metric_key(metric_key)
        for probe_value in probe_values:
            family_map = collector[metric_key].get(probe_value, {})
            for family_name in FAMILY_ORDER:
                values = family_map.get(family_name, [])
                if not values:
                    continue
                rows.append(
                    {
                        "profile": profile.name,
                        "model": profile.model.model_type,
                        "attack": profile.attack,
                        "probe_mode": profile.protocol.probe_mode,
                        "probe_axis": probe_axis,
                        "baseline_probe": baseline_probe,
                        "view": view,
                        "readout": readout,
                        "metric_key": metric_key,
                        "probe_value": probe_value,
                        "layer": probe_value if probe_axis == "layer" else "",
                        "prompt_group": family_name,
                        "mean": round(float(np.mean(values)), 6),
                        "std": round(float(np.std(values)), 6),
                        "min": round(float(np.min(values)), 6),
                        "max": round(float(np.max(values)), 6),
                        "sample_count": len(values),
                    }
                )
    return rows


def write_layerwise_csv(out_dir: str | Path, rows: list[dict[str, Any]]) -> Path:
    path = Path(out_dir) / "layerwise_curves.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "profile",
        "model",
        "attack",
        "probe_mode",
        "probe_axis",
        "baseline_probe",
        "view",
        "readout",
        "metric_key",
        "probe_value",
        "layer",
        "prompt_group",
        "mean",
        "std",
        "min",
        "max",
        "sample_count",
    ]
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def plot_layerwise_results(
    collector: dict[str, dict[int | float, dict[str, list[float]]]],
    profile: Any,
    probe_values: list[int | float],
    probe_axis: str,
    baseline_probe: int | float,
    out_dir: str | Path,
) -> Path:
    output_dir = Path(out_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    metric_keys = sorted(collector.keys(), key=_metric_sort_key)
    if not metric_keys:
        raise ValueError("No analysis metrics were collected; nothing to plot.")

    views = [view for view in VIEW_ORDER if any(key.startswith(f"{view}_") for key in metric_keys)]
    readouts = _ordered_readouts(metric_keys)

    fig, axes = plt.subplots(len(views), len(readouts), figsize=(8 * len(readouts), 5 * len(views)), squeeze=False)
    fig.suptitle(
        (
            f"Probe-wise Analysis | {profile.name} | mode={profile.protocol.probe_mode} "
            f"| LowRes={profile.protocol.low_res_size}, Str={profile.protocol.sde_strength}"
        ),
        fontsize=18,
    )

    for row_index, view in enumerate(views):
        for col_index, readout in enumerate(readouts):
            ax = axes[row_index][col_index]
            metric_key = f"{view}_{readout}"
            if metric_key not in collector:
                ax.axis("off")
                continue
            _plot_metric_axis(
                ax,
                collector[metric_key],
                probe_values=probe_values,
                view=view,
                readout=readout,
                probe_axis=probe_axis,
                baseline_probe=baseline_probe,
            )

    plt.tight_layout(rect=[0, 0.03, 1, 0.95])
    output_path = output_dir / "layerwise_analysis.png"
    plt.savefig(output_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return output_path


def _plot_metric_axis(
    ax: Any,
    metric_data: dict[int | float, dict[str, list[float]]],
    probe_values: list[int | float],
    view: str,
    readout: str,
    probe_axis: str,
    baseline_probe: int | float,
) -> None:
    x = np.arange(len(probe_values))
    for family_name in FAMILY_ORDER:
        label, color, marker = FAMILY_STYLE[family_name]
        means = [float(np.mean(metric_data.get(probe_value, {}).get(family_name, [0.0]))) for probe_value in probe_values]
        stds = [float(np.std(metric_data.get(probe_value, {}).get(family_name, [0.0]))) for probe_value in probe_values]
        ax.plot(x, means, color=color, marker=marker, linewidth=2.5, label=label)
        ax.fill_between(x, np.array(means) - np.array(stds), np.array(means) + np.array(stds), color=color, alpha=0.15)

    ax.set_xticks(x)
    ax.set_xticklabels(
        [_format_probe_label(view, probe_axis, baseline_probe, probe_value) for probe_value in probe_values],
        rotation=0,
    )
    ax.set_title(f"{VIEW_TITLE.get(view, view)}: {readout}", fontsize=13)
    ax.legend()
    ax.grid(True, linestyle="--", alpha=0.6)


def _save_visual_panel(
    visual_dir: Path,
    sample_index: int,
    family_name: str,
    probe_axis: str,
    probe_value: int | float,
    ref_img: Image.Image,
    anchor_img: Image.Image,
    ctl_img: Image.Image,
    probe_img: Image.Image,
) -> None:
    width, height = ref_img.size
    diff = ImageChops.difference(ctl_img, probe_img)
    diff = Image.eval(diff, lambda value: value * 5)

    combined = Image.new("RGB", (width * 5, height))
    combined.paste(ref_img, (0, 0))
    combined.paste(anchor_img, (width, 0))
    combined.paste(ctl_img, (width * 2, 0))
    combined.paste(probe_img, (width * 3, 0))
    combined.paste(diff, (width * 4, 0))

    probe_label = _format_visual_probe_label(probe_axis, probe_value)
    output_path = visual_dir / f"sample_{sample_index:02d}_{family_name}_{probe_label}_Visual.jpg"
    combined.save(output_path)


def _split_metric_key(metric_key: str) -> tuple[str, str]:
    if "_" not in metric_key:
        return "Unknown", metric_key
    return tuple(metric_key.split("_", 1))  # type: ignore[return-value]


def _metric_sort_key(metric_key: str) -> tuple[int, str]:
    view, readout = _split_metric_key(metric_key)
    view_index = VIEW_ORDER.index(view) if view in VIEW_ORDER else len(VIEW_ORDER)
    return view_index, readout


def _ordered_readouts(metric_keys: list[str]) -> list[str]:
    readouts = []
    for metric_key in metric_keys:
        _, readout = _split_metric_key(metric_key)
        if readout not in readouts:
            readouts.append(readout)
    return readouts


def _format_probe_label(view: str, probe_axis: str, baseline_probe: int | float, probe_value: int | float) -> str:
    if probe_axis == "guidance":
        probe_text = _format_number(probe_value)
        return f"G{probe_text}"

    probe_text = _format_number(probe_value)
    baseline_text = _format_number(baseline_probe)
    if view == "Int":
        return f"S{baseline_text} vs S{probe_text}"
    if view == "Ext":
        return f"Ref vs S{probe_text}"
    return f"Anchor vs S{probe_text}"


def _format_visual_probe_label(probe_axis: str, probe_value: int | float) -> str:
    prefix = "Layer" if probe_axis == "layer" else "Guidance"
    return f"{prefix}{_format_number(probe_value)}"


def _format_number(value: int | float) -> str:
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value)
