from __future__ import annotations

from typing import Any

import lpips
import numpy as np
import torch
import torch.nn.functional as F
from transformers import AutoImageProcessor, AutoModel, CLIPModel, CLIPProcessor


BASE_METRICS = {"LPIPS", "MSE", "DINO", "CLIP"}
DERIVED_METRICS = {"UAS"}


def expand_enabled_metrics(enabled_metrics: list[str]) -> list[str]:
    expanded: list[str] = []
    for metric_name in enabled_metrics:
        if metric_name not in expanded:
            expanded.append(metric_name)

    if "UAS" in expanded:
        for dependency in ("MSE", "CLIP"):
            if dependency not in expanded:
                expanded.append(dependency)

    return expanded


def requested_metric_keys(enabled_metrics: list[str], comparison_views: list[str]) -> set[str]:
    return {
        f"{view}_{metric_name}"
        for view in comparison_views
        for metric_name in enabled_metrics
    }


def filter_requested_metric_scores(
    raw_scores: dict[str, dict[int | float, float]],
    enabled_metrics: list[str],
    comparison_views: list[str],
) -> dict[str, dict[int | float, float]]:
    allowed_keys = requested_metric_keys(enabled_metrics, comparison_views)
    return {
        metric_key: layer_scores
        for metric_key, layer_scores in raw_scores.items()
        if metric_key in allowed_keys
    }


def filter_requested_metric_results(
    raw_results: list[dict[str, dict[int | float, float]]],
    enabled_metrics: list[str],
    comparison_views: list[str],
) -> list[dict[str, dict[int | float, float]]]:
    return [
        filter_requested_metric_scores(result, enabled_metrics, comparison_views)
        for result in raw_results
    ]


class MetricSuite:
    def __init__(self, device: str, enabled_metrics: list[str], root_dir: str):
        self.device = device
        self.enabled_metrics = set(expand_enabled_metrics(enabled_metrics))
        self.root_dir = root_dir

        self.lpips_fn = None
        self.dino_processor = None
        self.dino_model = None
        self.clip_model = None
        self.clip_processor = None

        if {"LPIPS"} & self.enabled_metrics:
            self.lpips_fn = lpips.LPIPS(net="alex").to(self.device).eval()

        if {"DINO"} & self.enabled_metrics:
            dino_path = f"{self.root_dir}/Pretrained_models/dinov2-base"
            self.dino_processor = AutoImageProcessor.from_pretrained(dino_path)
            self.dino_model = AutoModel.from_pretrained(dino_path).to(self.device).eval()

        if {"CLIP"} & self.enabled_metrics:
            clip_path = f"{self.root_dir}/Pretrained_models/clip-vit-large-patch14"
            self.clip_model = CLIPModel.from_pretrained(clip_path).to(self.device).eval()
            self.clip_processor = CLIPProcessor.from_pretrained(clip_path)

    def compute_pair_metrics(self, img1: Any, img2: Any, enabled_metrics: list[str], grid_size: int) -> dict[str, float]:
        enabled = set(expand_enabled_metrics(enabled_metrics))
        results: dict[str, float] = {}

        if {"LPIPS", "MSE"} & enabled:
            lpips_value, mse_value = self._compute_grid_lpips_mse(img1, img2, grid_size)
            if "LPIPS" in enabled:
                results["LPIPS"] = lpips_value
            if "MSE" in enabled:
                results["MSE"] = mse_value

        if "DINO" in enabled:
            results["DINO"] = self._compute_dino_similarity(img1, img2)

        if "CLIP" in enabled:
            results["CLIP"] = self._compute_clip_similarity(img1, img2)

        return results

    def _compute_grid_lpips_mse(self, img1: Any, img2: Any, grid_size: int) -> tuple[float, float]:
        img1_np = np.array(img1)
        img2_np = np.array(img2)
        width, height = img1.size
        grid_width = width // grid_size
        grid_height = height // grid_size

        max_lpips = 0.0
        max_mse = 0.0

        for row in range(grid_size):
            for col in range(grid_size):
                y0, x0 = row * grid_height, col * grid_width
                patch1 = img1_np[y0 : y0 + grid_height, x0 : x0 + grid_width]
                patch2 = img2_np[y0 : y0 + grid_height, x0 : x0 + grid_width]
                tensor1 = lpips.im2tensor(patch1).to(self.device)
                tensor2 = lpips.im2tensor(patch2).to(self.device)

                if self.lpips_fn is not None:
                    with torch.no_grad():
                        lpips_value = self.lpips_fn(tensor1, tensor2).item()
                    max_lpips = max(max_lpips, lpips_value)

                tensor1_norm = (tensor1 + 1.0) / 2.0
                tensor2_norm = (tensor2 + 1.0) / 2.0
                with torch.no_grad():
                    mse_value = torch.mean((tensor1_norm - tensor2_norm) ** 2).item()
                max_mse = max(max_mse, mse_value)

        return max_lpips, max_mse

    def _compute_dino_similarity(self, img1: Any, img2: Any) -> float:
        with torch.no_grad():
            inputs1 = self.dino_processor(images=img1, return_tensors="pt").to(self.device)
            inputs2 = self.dino_processor(images=img2, return_tensors="pt").to(self.device)
            features1 = self.dino_model(**inputs1).last_hidden_state.mean(dim=1)
            features2 = self.dino_model(**inputs2).last_hidden_state.mean(dim=1)
            return F.cosine_similarity(features1, features2).item()

    def _compute_clip_similarity(self, img1: Any, img2: Any) -> float:
        with torch.no_grad():
            inputs = self.clip_processor(images=[img1, img2], return_tensors="pt", padding=True).to(self.device)
            outputs = self.clip_model.get_image_features(**inputs)
            # Transformers 4 returns a tensor and 5 wraps the projected features.
            if not torch.is_tensor(outputs):
                outputs = outputs.pooler_output
            outputs = outputs / outputs.norm(p=2, dim=-1, keepdim=True)
            return (outputs[0] @ outputs[1]).item()
