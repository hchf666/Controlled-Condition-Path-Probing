from __future__ import annotations

from pathlib import Path
from typing import Any


def get_results_root(entry_script_path: str | Path) -> Path:
    return Path(entry_script_path).resolve().parent / "results"


def ensure_run_dir(path: str | Path) -> Path:
    output_dir = Path(path)
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def resolve_output_dir(
    *,
    entry_script_path: str | Path,
    task_type: str,
    explicit_out_dir: str | None,
    auto_name: str,
) -> Path:
    if explicit_out_dir:
        return ensure_run_dir(explicit_out_dir)
    return ensure_run_dir(get_results_root(entry_script_path) / task_type / auto_name)


def format_detect_run_name(
    *,
    profile: Any,
    mode: str,
    selected_probe_values: list[int | float],
    sigma_factor: float,
) -> str:
    cfg = profile.protocol
    probe_suffix = _format_probe_suffix(cfg.probe_mode, selected_probe_values, cfg.baseline_guidance)
    return (
        f"{profile.name}__{mode}"
        f"__lr{cfg.low_res_size}"
        f"__str{_format_float(cfg.sde_strength)}"
        f"__res{cfg.width}x{cfg.height}"
        f"__steps{cfg.steps}"
        f"__sigma{_format_float(sigma_factor)}"
        f"{probe_suffix}"
    )


def format_analysis_run_name(*, profile: Any, selected_probe_values: list[int | float]) -> str:
    cfg = profile.protocol
    probe_suffix = _format_probe_suffix(cfg.probe_mode, selected_probe_values, cfg.baseline_guidance)
    return (
        f"{profile.name}__analysis"
        f"__lr{cfg.low_res_size}"
        f"__str{_format_float(cfg.sde_strength)}"
        f"__res{cfg.width}x{cfg.height}"
        f"__steps{cfg.steps}"
        f"{probe_suffix}"
    )


def format_ablation_run_name(
    *,
    profile: Any,
    lowres_values: list[int],
    probe_values: list[int | float],
) -> str:
    cfg = profile.protocol
    return (
        f"{profile.name}__ablation"
        f"__pm{cfg.probe_mode}"
        f"__lr{format_probe_tag(lowres_values)}"
        f"__P{format_probe_tag(probe_values)}"
    )


def format_probe_tag(values: list[int | float]) -> str:
    if not values:
        return "none"
    normalized_values = [float(value) if isinstance(value, float) else int(value) for value in values]
    sorted_values = sorted(normalized_values)
    if all(float(value).is_integer() for value in sorted_values):
        integer_values = [int(value) for value in sorted_values]
        if len(integer_values) > 1 and integer_values == list(range(integer_values[0], integer_values[-1] + 1)):
            return f"{integer_values[0]}-{integer_values[-1]}"
        return "_".join(str(value) for value in integer_values)

    return "_".join(_format_float(float(value)) for value in sorted_values)


def _format_probe_suffix(probe_mode: str, selected_probe_values: list[int | float], baseline_guidance: float) -> str:
    if probe_mode == "guidance":
        return f"__pmguidance__refg{_format_float(baseline_guidance)}__G{format_probe_tag(selected_probe_values)}"

    return f"__L{format_probe_tag(selected_probe_values)}"


def format_layer_tag(layers: list[int]) -> str:
    if not layers:
        return "none"
    return format_probe_tag(layers)


def _format_float(value: float) -> str:
    text = f"{float(value):.4f}".rstrip("0").rstrip(".")
    return text.replace("-", "m").replace(".", "p")
