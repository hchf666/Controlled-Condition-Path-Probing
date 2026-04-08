from __future__ import annotations

import glob
import os
from pathlib import Path
from typing import Any

import torch
from diffusers import (
    StableDiffusion3Img2ImgPipeline,
    StableDiffusion3Pipeline,
    StableDiffusionImg2ImgPipeline,
    StableDiffusionPipeline,
    StableDiffusionXLImg2ImgPipeline,
    StableDiffusionXLPipeline,
    UNet2DConditionModel,
)
from diffusers.models import SD3Transformer2DModel
from safetensors.torch import load_file


def _resolve_dtype(dtype_name: str) -> torch.dtype:
    mapping = {
        "float16": torch.float16,
        "float32": torch.float32,
        "bfloat16": torch.bfloat16,
    }
    return mapping.get(dtype_name, torch.float16)


def _load_state_dict(weights_path: str) -> dict[str, torch.Tensor]:
    path = Path(weights_path)
    if path.is_file():
        if path.suffix == ".safetensors":
            return load_file(str(path))
        return torch.load(str(path), map_location="cpu")

    safetensors_files = sorted(glob.glob(os.path.join(weights_path, "*.safetensors")))
    bin_files = sorted(glob.glob(os.path.join(weights_path, "*.bin")))
    if safetensors_files:
        return load_file(safetensors_files[0])
    if bin_files:
        return torch.load(bin_files[0], map_location="cpu")
    raise FileNotFoundError(f"No weight file found in: {weights_path}")


def build_pipelines(profile: Any) -> dict[str, Any]:
    model_cfg = profile.model
    device = model_cfg.device if torch.cuda.is_available() else "cpu"
    torch_dtype = _resolve_dtype(model_cfg.dtype)
    if device == "cpu" and torch_dtype == torch.float16:
        torch_dtype = torch.float32
    use_fp16_variant = torch_dtype == torch.float16

    if model_cfg.model_type == "sd14":
        state_dict = _load_state_dict(model_cfg.suspicious_model_path)
        unet = UNet2DConditionModel.from_pretrained(
            model_cfg.base_model_path, subfolder="unet", torch_dtype=torch_dtype
        )
        unet.load_state_dict(state_dict, strict=False)
        unet.to(device)

        t2i = StableDiffusionPipeline.from_pretrained(
            model_cfg.base_model_path,
            unet=unet,
            safety_checker=None,
            torch_dtype=torch_dtype,
        ).to(device)
        t2i.set_progress_bar_config(disable=True)
        i2i = StableDiffusionImg2ImgPipeline(**t2i.components).to(device)
        i2i.set_progress_bar_config(disable=True)
        return {"t2i": t2i, "i2i": i2i, "device": device}

    if model_cfg.model_type == "sdxl":
        state_dict = _load_state_dict(model_cfg.suspicious_model_path)
        unet = UNet2DConditionModel.from_pretrained(
            model_cfg.base_model_path, subfolder="unet", torch_dtype=torch_dtype
        )
        unet.load_state_dict(state_dict, strict=False)
        unet.to(device)

        t2i_kwargs = dict(
            pretrained_model_name_or_path=model_cfg.base_model_path,
            unet=unet,
            safety_checker=None,
            torch_dtype=torch_dtype,
            use_safetensors=True,
            add_watermarker=False,
        )
        if use_fp16_variant:
            t2i_kwargs["variant"] = "fp16"
        t2i = StableDiffusionXLPipeline.from_pretrained(
            **t2i_kwargs,
        ).to(device)
        t2i.set_progress_bar_config(disable=True)
        i2i = StableDiffusionXLImg2ImgPipeline(**t2i.components).to(device)
        i2i.set_progress_bar_config(disable=True)
        return {"t2i": t2i, "i2i": i2i, "device": device}

    if model_cfg.model_type == "sd3":
        state_dict = _load_state_dict(model_cfg.suspicious_model_path)
        transformer = SD3Transformer2DModel.from_pretrained(
            model_cfg.base_model_path, subfolder="transformer", torch_dtype=torch_dtype
        )
        transformer.load_state_dict(state_dict, strict=False)
        transformer.to(device)

        t2i_kwargs = dict(
            pretrained_model_name_or_path=model_cfg.base_model_path,
            transformer=transformer,
            torch_dtype=torch_dtype,
            use_safetensors=True,
        )
        if use_fp16_variant:
            t2i_kwargs["variant"] = "fp16"
        t2i = StableDiffusion3Pipeline.from_pretrained(**t2i_kwargs).to(device)
        t2i.set_progress_bar_config(disable=True)
        i2i = StableDiffusion3Img2ImgPipeline(**t2i.components).to(device)
        i2i.set_progress_bar_config(disable=True)
        return {"t2i": t2i, "i2i": i2i, "device": device}

    raise ValueError(f"Unsupported model type: {model_cfg.model_type}")
