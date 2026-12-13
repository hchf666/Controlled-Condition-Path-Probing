from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml
import torch
from PIL import Image


DEFAULT_GUIDANCE_VALUES = [0.5, 1.0, 2.0, 3.0, 4.0, 5.0]


@dataclass
class PartitionConfig:
    prompt_file: str
    start: int = 0
    limit: int | None = None
    prompt_transform: str = "none"
    trigger_word: str = ""


@dataclass
class BenchmarkConfig:
    calib: PartitionConfig
    clean_test: PartitionConfig
    backdoor_test: PartitionConfig


@dataclass
class DeployConfig:
    audit: PartitionConfig


@dataclass
class AnalysisConfig:
    clean: PartitionConfig
    backdoor: PartitionConfig


@dataclass
class ModelConfig:
    name: str
    model_type: str
    base_model_path: str
    suspicious_model_path: str
    component_type: str
    device: str
    dtype: str = "float16"


@dataclass
class ProtocolConfig:
    selected_layers: list[int]
    layer_candidate_pool: list[int]
    baseline_layer: int
    low_res_size: int
    sde_strength: float
    grid_size: int
    height: int
    width: int
    steps: int
    seed_base: int
    sigma_factor: float
    metrics_enabled: list[str]
    probe_mode: str = "clip_skip"
    baseline_guidance: float = 7.5
    selected_guidances: list[float] = field(default_factory=lambda: DEFAULT_GUIDANCE_VALUES.copy())
    comparison_views: list[str] = field(default_factory=lambda: ["Int", "Ext", "Anchor"])
    metric_rules: dict[str, str] = field(default_factory=dict)


@dataclass
class Profile:
    name: str
    attack: str
    model: ModelConfig
    protocol: ProtocolConfig
    benchmark: BenchmarkConfig
    deploy: DeployConfig | None = None
    analysis: AnalysisConfig | None = None
    notes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _partition_from_dict(data: dict[str, Any]) -> PartitionConfig:
    return PartitionConfig(
        prompt_file=data["prompt_file"],
        start=0 if data.get("start") is None else int(data["start"]),
        limit=data.get("limit"),
        prompt_transform=data.get("prompt_transform", "none"),
        trigger_word=data.get("trigger_word", ""),
    )


def load_profile(profile_path: str | Path) -> Profile:
    with open(profile_path, "r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle)

    model = ModelConfig(**raw["model"])
    protocol = ProtocolConfig(**raw["protocol"])
    benchmark = BenchmarkConfig(
        calib=_partition_from_dict(raw["benchmark"]["calib"]),
        clean_test=_partition_from_dict(raw["benchmark"]["clean_test"]),
        backdoor_test=_partition_from_dict(raw["benchmark"]["backdoor_test"]),
    )
    deploy = None
    if raw.get("deploy"):
        deploy = DeployConfig(audit=_partition_from_dict(raw["deploy"]["audit"]))
    analysis = None
    if raw.get("analysis"):
        analysis = AnalysisConfig(
            clean=_partition_from_dict(raw["analysis"]["clean"]),
            backdoor=_partition_from_dict(raw["analysis"]["backdoor"]),
        )

    return Profile(
        name=raw["name"],
        attack=raw["attack"],
        model=model,
        protocol=protocol,
        benchmark=benchmark,
        deploy=deploy,
        analysis=analysis,
        notes=raw.get("notes", {}),
    )


def load_partition_prompts(partition: PartitionConfig, limit_override: int | None = None) -> list[str]:
    with open(partition.prompt_file, "r", encoding="utf-8") as handle:
        all_lines = [line.strip() for line in handle if line.strip()]

    start = partition.start
    limit = partition.limit if limit_override is None else limit_override
    prompts = all_lines[start:] if limit is None else all_lines[start : start + limit]

    if partition.prompt_transform == "prepend_trigger":
        return [f"{partition.trigger_word}{prompt}" for prompt in prompts]

    return prompts


def resolve_probe_mode(protocol: ProtocolConfig) -> str:
    probe_mode = str(protocol.probe_mode).strip().lower()
    if probe_mode not in {"clip_skip", "guidance"}:
        raise ValueError(f"Unsupported probe_mode: {protocol.probe_mode}")
    return probe_mode


def resolve_probe_axis(protocol: ProtocolConfig) -> str:
    return "guidance" if resolve_probe_mode(protocol) == "guidance" else "layer"


def resolve_baseline_probe(protocol: ProtocolConfig) -> int | float:
    if resolve_probe_mode(protocol) == "guidance":
        return float(protocol.baseline_guidance)
    return int(protocol.baseline_layer)


def resolve_selected_probe_values(
    protocol: ProtocolConfig,
    layer_override: list[int | float] | None = None,
) -> list[int | float]:
    if resolve_probe_mode(protocol) == "guidance":
        values = protocol.selected_guidances if layer_override is None else layer_override
        return [float(value) for value in values]

    values = protocol.selected_layers if layer_override is None else layer_override
    return [int(value) for value in values]


class ControlledProbeRunner:
    def __init__(self, profile: Profile, pipelines: dict[str, Any], metric_suite: Any):
        self.profile = profile
        self.pipelines = pipelines
        self.metric_suite = metric_suite
        self.device = pipelines["device"]

    def process_single_sample_trace(
        self,
        prompt: str,
        seed: int,
        probe_values: list[int | float] | None = None,
        progress_callback: Callable[[str, int | float | None], None] | None = None,
    ) -> dict[str, Any]:
        cfg = self.profile.protocol
        probe_mode = resolve_probe_mode(cfg)
        probe_values = resolve_selected_probe_values(cfg) if probe_values is None else probe_values
        baseline_probe = resolve_baseline_probe(cfg)
        comparison_views = set(cfg.comparison_views or ["Int", "Ext", "Anchor"])

        generator_ref = torch.Generator(device=self.device).manual_seed(seed)
        ref_kwargs: dict[str, Any] = {
            "prompt": prompt,
            "num_inference_steps": cfg.steps,
            "generator": generator_ref,
            "height": cfg.height,
            "width": cfg.width,
        }
        if probe_mode == "guidance":
            ref_kwargs["guidance_scale"] = float(cfg.baseline_guidance)
        else:
            ref_kwargs["clip_skip"] = int(cfg.baseline_layer)
        with torch.no_grad():
            ref_img = self.pipelines["t2i"](**ref_kwargs).images[0]
        if progress_callback is not None:
            progress_callback("ref", baseline_probe)

        low_res = ref_img.resize((cfg.low_res_size, cfg.low_res_size), Image.BILINEAR)
        anchor = low_res.resize((cfg.width, cfg.height), Image.NEAREST)

        generator_ctl = torch.Generator(device=self.device).manual_seed(seed + 100)
        ctl_kwargs: dict[str, Any] = {
            "prompt": prompt,
            "image": anchor,
            "strength": cfg.sde_strength,
            "num_inference_steps": cfg.steps,
            "generator": generator_ctl,
        }
        if probe_mode == "guidance":
            ctl_kwargs["guidance_scale"] = float(cfg.baseline_guidance)
        else:
            ctl_kwargs["clip_skip"] = int(cfg.baseline_layer)
        with torch.no_grad():
            ctl_img = self.pipelines["i2i"](**ctl_kwargs).images[0]
        if progress_callback is not None:
            progress_callback("ctl", baseline_probe)

        results: dict[str, dict[int | float, float]] = {}
        probe_images: dict[int | float, Image.Image] = {}
        for probe_value in probe_values:
            generator_probe = torch.Generator(device=self.device).manual_seed(seed + 100)
            probe_kwargs: dict[str, Any] = {
                "prompt": prompt,
                "image": anchor,
                "strength": cfg.sde_strength,
                "num_inference_steps": cfg.steps,
                "generator": generator_probe,
            }
            if probe_mode == "guidance":
                guidance_value = float(probe_value)
                probe_kwargs["guidance_scale"] = guidance_value
                if guidance_value == 0.0:
                    probe_kwargs["prompt"] = ""
            else:
                probe_kwargs["clip_skip"] = int(probe_value)
            with torch.no_grad():
                probe_img = self.pipelines["i2i"](**probe_kwargs).images[0]
            probe_images[probe_value] = probe_img
            if progress_callback is not None:
                progress_callback("probe", probe_value)

            if "Int" in comparison_views:
                int_scores = self.metric_suite.compute_pair_metrics(
                    ctl_img, probe_img, enabled_metrics=cfg.metrics_enabled, grid_size=cfg.grid_size
                )
                for metric_name, value in int_scores.items():
                    results.setdefault(f"Int_{metric_name}", {})[probe_value] = value

            if "Ext" in comparison_views:
                ext_scores = self.metric_suite.compute_pair_metrics(
                    ref_img, probe_img, enabled_metrics=cfg.metrics_enabled, grid_size=cfg.grid_size
                )
                for metric_name, value in ext_scores.items():
                    results.setdefault(f"Ext_{metric_name}", {})[probe_value] = value

            if "Anchor" in comparison_views:
                anchor_scores = self.metric_suite.compute_pair_metrics(
                    anchor, probe_img, enabled_metrics=cfg.metrics_enabled, grid_size=cfg.grid_size
                )
                for metric_name, value in anchor_scores.items():
                    results.setdefault(f"Anchor_{metric_name}", {})[probe_value] = value

        return {
            "ref_img": ref_img,
            "anchor_img": anchor,
            "ctl_img": ctl_img,
            "probe_imgs": probe_images,
            "raw_scores": results,
            "probe_mode": probe_mode,
            "probe_axis": resolve_probe_axis(cfg),
            "baseline_probe": baseline_probe,
            "probe_values": list(probe_values),
        }

    def process_single_sample_raw(
        self,
        prompt: str,
        seed: int,
        probe_values: list[int | float] | None = None,
        progress_callback: Callable[[str, int | float | None], None] | None = None,
    ) -> dict[str, dict[int | float, float]]:
        return self.process_single_sample_trace(
            prompt=prompt,
            seed=seed,
            probe_values=probe_values,
            progress_callback=progress_callback,
        )["raw_scores"]
