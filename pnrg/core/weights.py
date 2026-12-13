"""Weight selection shared by the lightweight launcher and inference."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
import re
import warnings


def resolve_component_file(path: str | Path) -> Path:
    """Resolve one standalone U-Net or transformer file, never a single shard."""
    path = Path(path)
    if path.is_dir():
        files = [p for p in path.iterdir() if p.is_file() and p.suffix in {".safetensors", ".bin"}]
        if not files:
            raise ValueError(f"No .safetensors or .bin component weights in {path}")
        if len(files) != 1:
            raise ValueError(
                f"Multiple component weight files in {path}. Set suspicious_model_path "
                "to one complete file. Sharded components must be consolidated first."
            )
        path = files[0]
    if not path.is_file():
        raise ValueError(f"Suspicious weights do not exist: {path}")
    if path.suffix not in {".safetensors", ".bin", ".pt", ".pth"}:
        raise ValueError(f"Unsupported suspicious weight suffix: {path}")
    if re.search(r"-\d+-of-\d+$", path.stem):
        raise ValueError(f"Expected complete component weights, got a single shard: {path}")
    return path


def load_component_weights(component, state_dict: Mapping) -> None:
    """Allow partial fine-tunes, but fail if no parameter would be replaced."""
    if not isinstance(state_dict, Mapping) or not any(
        name in state_dict for name, _ in component.named_parameters()
    ):
        raise ValueError(
            "No matching parameter names in the supplied weights. Check the model "
            "family and provide a flat state dict for the selected component."
        )
    missing, unexpected = component.load_state_dict(state_dict, strict=False)
    if missing or unexpected:
        warnings.warn(
            f"Partial component load: {len(missing)} missing and {len(unexpected)} "
            "unexpected keys. Check that this is the intended fine-tune.",
            UserWarning,
            stacklevel=2,
        )
