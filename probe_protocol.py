from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml
import torch
from PIL import Image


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


@dataclass
class Profile:
    name: str
    attack: str
    model: ModelConfig
    protocol: ProtocolConfig
    benchmark: BenchmarkConfig
    deploy: DeployConfig | None = None
    notes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _partition_from_dict(data: dict[str, Any]) -> PartitionConfig:
    return PartitionConfig(
        prompt_file=data["prompt_file"],
        start=int(data.get("start", 0)),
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

    return Profile(
        name=raw["name"],
        attack=raw["attack"],
        model=model,
        protocol=protocol,
        benchmark=benchmark,
        deploy=deploy,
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


class ControlledProbeRunner:
    def __init__(self, profile: Profile, pipelines: dict[str, Any], metric_suite: Any):
        self.profile = profile
        self.pipelines = pipelines
        self.metric_suite = metric_suite
        self.device = pipelines["device"]

    def process_single_sample_raw(self, prompt: str, seed: int, layers: list[int] | None = None) -> dict[str, dict[int, float]]:
        cfg = self.profile.protocol
        layers = cfg.selected_layers if layers is None else layers

        generator_ref = torch.Generator(device=self.device).manual_seed(seed)
        with torch.no_grad():
            ref_img = self.pipelines["t2i"](
                prompt,
                num_inference_steps=cfg.steps,
                generator=generator_ref,
                clip_skip=cfg.baseline_layer,
                height=cfg.height,
                width=cfg.width,
            ).images[0]

        low_res = ref_img.resize((cfg.low_res_size, cfg.low_res_size), Image.BILINEAR)
        anchor = low_res.resize((cfg.width, cfg.height), Image.NEAREST)

        generator_ctl = torch.Generator(device=self.device).manual_seed(seed + 100)
        with torch.no_grad():
            ctl_img = self.pipelines["i2i"](
                prompt=prompt,
                image=anchor,
                strength=cfg.sde_strength,
                num_inference_steps=cfg.steps,
                generator=generator_ctl,
                clip_skip=cfg.baseline_layer,
            ).images[0]

        results: dict[str, dict[int, float]] = {}
        for layer in layers:
            generator_probe = torch.Generator(device=self.device).manual_seed(seed + 100)
            with torch.no_grad():
                probe_img = self.pipelines["i2i"](
                    prompt=prompt,
                    image=anchor,
                    strength=cfg.sde_strength,
                    num_inference_steps=cfg.steps,
                    generator=generator_probe,
                    clip_skip=layer,
                ).images[0]

            int_scores = self.metric_suite.compute_pair_metrics(
                ctl_img, probe_img, enabled_metrics=cfg.metrics_enabled, grid_size=cfg.grid_size
            )
            ext_scores = self.metric_suite.compute_pair_metrics(
                ref_img, probe_img, enabled_metrics=cfg.metrics_enabled, grid_size=cfg.grid_size
            )

            for metric_name, value in int_scores.items():
                results.setdefault(f"Int_{metric_name}", {})[layer] = value
            for metric_name, value in ext_scores.items():
                results.setdefault(f"Ext_{metric_name}", {})[layer] = value

        return results

