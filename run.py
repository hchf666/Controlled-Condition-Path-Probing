#!/usr/bin/env python3
"""Validate inputs, then launch a PNRG experiment.

This module deliberately imports neither torch nor the inference modules.
All relative paths, including paths inside YAML, are relative to this repository.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone

import yaml

from pnrg.core.weights import resolve_component_file


ROOT = Path(__file__).resolve().parent
ENTRIES = {name: f"pnrg/run_{name}.py" for name in ("detect", "analyze", "ablate")}
MODEL_FIELDS = {"name", "model_type", "base_model_path", "suspicious_model_path", "component_type", "device", "dtype"}
PROTOCOL_REQUIRED = {"selected_layers", "layer_candidate_pool", "baseline_layer", "low_res_size", "sde_strength", "grid_size", "height", "width", "steps", "seed_base", "sigma_factor", "metrics_enabled"}
PROTOCOL_OPTIONAL = {"probe_mode", "baseline_guidance", "selected_guidances", "comparison_views", "metric_rules"}
PARTITION_FIELDS = {"prompt_file", "start", "limit", "prompt_transform", "trigger_word"}


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ENTRIES:
        p = commands.add_parser(name, help=f"Validate and run {name}")
        p.add_argument("--profile", required=True)
        p.add_argument("--out_dir", required=True, help="New or empty output directory")
        p.add_argument("--check-only", action="store_true", help="Validate without inference or creating outputs")
        p.add_argument("--probe-mode", choices=("clip_skip", "guidance"))
        p.add_argument("--probe-values", required=name == "ablate")
        if name != "analyze":
            p.add_argument("--device")
            p.add_argument("--limit-calib", type=int)
            p.add_argument("--limit-clean-test", type=int)
            p.add_argument("--limit-backdoor-test", type=int)
        if name == "detect":
            p.add_argument("--mode", choices=("benchmark", "deploy"), required=True)
            p.add_argument("--sigma", type=float)
            p.add_argument("--layers")
            p.add_argument("--limit-audit", type=int)
        elif name == "analyze":
            p.add_argument("--layers")
            p.add_argument("--limit-clean", type=int)
            p.add_argument("--limit-backdoor", type=int)
            p.add_argument("--visual-samples", type=int)
            p.add_argument("--visual-probe-values")
            p.add_argument("--visual-layers")
        else:
            p.add_argument("--lowres-values", required=True)
    return parser


def resolve_path(value: str, root: Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Paths must be nonempty strings")
    path = Path(value).expanduser()
    return (path if path.is_absolute() else root / path).resolve()


def resolve_yaml_path(value: str, root: Path) -> Path:
    if isinstance(value, str) and value.startswith("~"):
        raise ValueError("YAML asset/prompt paths cannot start with '~'; use a repository-relative or absolute path because the original loader does not expand '~'")
    return resolve_path(value, root)


def number(value, label: str, *, minimum: float = 0, integer: bool = False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    if not math.isfinite(value) or value < minimum or (integer and int(value) != value):
        raise ValueError(f"Invalid {label}: {value}")
    return int(value) if integer else float(value)


def probe_values(value, mode: str, label: str) -> list:
    if isinstance(value, str):
        parts = value.split(",")
        if any(not part.strip() for part in parts):
            raise ValueError(f"{label} must be a nonempty comma-separated list")
        try:
            value = [int(part) if mode == "clip_skip" else float(part) for part in parts]
        except ValueError as exc:
            raise ValueError(f"Invalid {label} for {mode}") from exc
    if not isinstance(value, list) or not value:
        raise ValueError(f"{label} must contain at least one value")
    return [number(item, label, integer=mode == "clip_skip") for item in value]


def mapping(value, label: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a YAML mapping")
    return value


def weights_in(directory: Path) -> list[Path]:
    return sorted(directory.glob("*.safetensors")) or sorted(directory.glob("*.bin"))


def check_assets(profile: dict, root: Path) -> dict:
    model = profile["model"]
    base = resolve_yaml_path(model["base_model_path"], root)
    index_path = base / "model_index.json"
    if not index_path.is_file():
        raise ValueError(f"Base pipeline is missing model_index.json: {base}")
    index = mapping(json.loads(index_path.read_text(encoding="utf-8")), "model_index.json")
    component = "transformer" if model["model_type"] == "sd3" else "unet"
    if model["component_type"] != component:
        raise ValueError(f"{model['model_type']} requires component_type={component}")
    for name, item in index.items():
        if not name.startswith("_") and isinstance(item, list) and len(item) == 2 and item[0] is not None:
            directory = base / name
            if not directory.is_dir() or not any(directory.iterdir()):
                raise ValueError(f"Base pipeline component is missing or empty: {directory}")
    component_dir = base / component
    if not (component_dir / "config.json").is_file() or not weights_in(component_dir):
        raise ValueError(f"Base {component} requires config.json and weights: {component_dir}")
    suspicious = resolve_yaml_path(model["suspicious_model_path"], root)
    selected = resolve_component_file(suspicious)
    assets = {"base_model": str(base), "suspicious_weights": str(selected)}
    metrics = set(profile["protocol"]["metrics_enabled"])
    for enabled, dirname in ((bool(metrics & {"CLIP", "UAS"}), "clip-vit-large-patch14"), ("DINO" in metrics, "dinov2-base")):
        if enabled:
            location = root / "Pretrained_models" / dirname
            if not (location / "config.json").is_file() or not (location / "preprocessor_config.json").is_file() or not weights_in(location):
                raise ValueError(f"Metric assets require config.json, preprocessor_config.json and weights: {location}")
            assets[dirname] = str(location)
    return assets


def check_partition(raw: dict, name: str, override, root: Path, seed: int) -> dict:
    raw = mapping(raw, name)
    if set(raw) - PARTITION_FIELDS:
        raise ValueError(f"Unknown fields in {name}: {sorted(set(raw) - PARTITION_FIELDS)}")
    path = resolve_yaml_path(raw["prompt_file"], root)
    # Match load_partition_prompts exactly: str.splitlines() would also split
    # Unicode line separators which the original text-file iterator preserves.
    with path.open("r", encoding="utf-8") as handle:
        lines = [line.strip() for line in handle if line.strip()]
    start = raw.get("start")
    start = 0 if start is None else number(start, f"{name}.start", integer=True)
    limit = override if override is not None else raw.get("limit")
    if limit is not None:
        limit = number(limit, f"{name}.limit", minimum=1, integer=True)
    count = len(lines) - start if limit is None else limit
    if count <= 0 or start + count > len(lines):
        raise ValueError(f"{name} requests [{start}:{start + count}] but only {len(lines)} nonempty prompts exist; truncation is refused")
    transform = raw.get("prompt_transform", "none")
    if transform not in {"none", "prepend_trigger"}:
        raise ValueError(f"Invalid prompt_transform in {name}: {transform}")
    trigger = raw.get("trigger_word", "")
    if not isinstance(trigger, str) or "<TRIGGER>" in trigger or (transform == "prepend_trigger" and not trigger):
        raise ValueError(f"Supply the exact trigger in {name}")
    selected = lines[start:start + count]
    if transform == "prepend_trigger":
        selected = [trigger + line for line in selected]
    return {"file": str(path), "start": start, "end_exclusive": start + count, "count": count,
            "available_nonempty_lines": len(lines), "prompt_transform": transform,
            "prompt_sha256": hashlib.sha256(json.dumps(selected, ensure_ascii=False).encode()).hexdigest(),
            "seed_start": seed, "seed_end_inclusive": seed + count - 1}


def check_output(path: Path) -> None:
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise ValueError(f"Output must be a new or empty directory; refusing overwrite: {path}")


def validate(args: argparse.Namespace, root: Path = ROOT) -> dict:
    root = root.resolve()
    profile_path = resolve_path(args.profile, root)
    profile_bytes = profile_path.read_bytes()
    profile = mapping(yaml.safe_load(profile_bytes), "profile")
    for key in ("name", "attack", "model", "protocol", "benchmark"):
        if key not in profile:
            raise ValueError(f"Missing profile field: {key}")
    model = mapping(profile["model"], "model")
    if MODEL_FIELDS - {"dtype"} - set(model) or set(model) - MODEL_FIELDS:
        raise ValueError("Model fields do not match the original profile schema")
    if model["model_type"] not in {"sd14", "sdxl", "sd3"}:
        raise ValueError("model_type must be sd14, sdxl or sd3")
    if model.get("dtype", "float16") not in {"float16", "float32", "bfloat16"}:
        raise ValueError("Unsupported model dtype")
    device = getattr(args, "device", None) or model["device"]
    if not isinstance(device, str) or not re.fullmatch(r"cpu|cuda(?::\d+)?", device):
        raise ValueError("device must be cpu, cuda or cuda:N")
    protocol = mapping(profile["protocol"], "protocol")
    if PROTOCOL_REQUIRED - set(protocol) or set(protocol) - PROTOCOL_REQUIRED - PROTOCOL_OPTIONAL:
        raise ValueError("Protocol fields do not match the original profile schema")
    mode = args.probe_mode or protocol.get("probe_mode", "clip_skip")
    if mode not in {"clip_skip", "guidance"}:
        raise ValueError("probe_mode must be clip_skip or guidance")
    value_text = args.probe_values if args.probe_values is not None else getattr(args, "layers", None)
    default_values = protocol["selected_layers"] if mode == "clip_skip" else protocol.get("selected_guidances", [0.5, 1, 2, 3, 4, 5])
    probes = probe_values(default_values if value_text is None else value_text, mode, "probe values")
    for field in ("low_res_size", "grid_size", "height", "width", "steps"):
        number(protocol[field], field, minimum=1, integer=True)
    if protocol["height"] % 8 or protocol["width"] % 8:
        raise ValueError("height and width must be divisible by 8")
    if protocol["grid_size"] > min(protocol["height"], protocol["width"]):
        raise ValueError("grid_size exceeds image dimensions")
    number(protocol["baseline_layer"], "baseline_layer", integer=True)
    number(protocol.get("baseline_guidance", 7.5), "baseline_guidance")
    strength = number(protocol["sde_strength"], "sde_strength", minimum=0)
    if not 0 < strength <= 1:
        raise ValueError("sde_strength must be in (0, 1]")
    sigma = getattr(args, "sigma", None)
    sigma = protocol["sigma_factor"] if sigma is None else sigma
    number(sigma, "sigma_factor")
    seed = number(protocol["seed_base"], "seed_base", integer=True)
    metrics = protocol["metrics_enabled"]
    views = protocol.get("comparison_views", ["Int", "Ext", "Anchor"])
    if not isinstance(metrics, list) or not metrics or set(metrics) - {"MSE", "CLIP", "DINO", "LPIPS", "UAS"}:
        raise ValueError("Invalid metrics_enabled")
    if not isinstance(views, list) or not views or set(views) - {"Int", "Ext", "Anchor"}:
        raise ValueError("Invalid comparison_views")
    rules = mapping(protocol.get("metric_rules", {}), "metric_rules")
    if set(rules.values()) - {"upper", "lower", "two_sided"}:
        raise ValueError("Invalid metric rule")
    # Deployment reads only calibration and audit prompts. check_partition
    # still validates trigger settings on both of those inputs.
    is_deploy = args.command == "detect" and args.mode == "deploy"
    if not is_deploy and "<TRIGGER>" in json.dumps(profile):
        raise ValueError("Replace every <TRIGGER> placeholder in the example profile before running")
    for key, value in vars(args).items():
        if key.startswith("limit_") and value is not None:
            number(value, key, minimum=1, integer=True)
    visual = getattr(args, "visual_samples", None)
    if visual is not None:
        number(visual, "visual_samples", integer=True)
    visual_text = getattr(args, "visual_probe_values", None) or getattr(args, "visual_layers", None)
    if visual_text is not None:
        visuals = probe_values(visual_text, mode, "visual probe values")
        if not set(visuals).issubset(probes):
            raise ValueError("Visual probe values must be among the selected probes")
    lowres = None
    if args.command == "ablate":
        if "MSE" not in metrics or "Int" not in views:
            raise ValueError("The original ablation plots require both MSE and the Int comparison view")
        lowres = probe_values(args.lowres_values, "clip_skip", "lowres values")
        if min(lowres) < 1:
            raise ValueError("lowres values must be positive")
    assets = check_assets(profile, root)
    benchmark = mapping(profile["benchmark"], "benchmark")
    # All three sections are parsed by load_profile, even in deploy mode.
    for key in ("calib", "clean_test", "backdoor_test"):
        if not mapping(benchmark.get(key), f"benchmark.{key}").get("prompt_file"):
            raise ValueError(f"Missing benchmark.{key}.prompt_file")
    partitions = {}
    if args.command == "analyze":
        analysis = profile.get("analysis")
        selected = mapping(analysis, "analysis") if analysis else {"clean": benchmark["clean_test"], "backdoor": benchmark["backdoor_test"]}
        for name in ("clean", "backdoor"):
            partitions[name] = check_partition(selected[name], name, getattr(args, f"limit_{name}"), root, seed)
    else:
        partitions["calib"] = check_partition(benchmark["calib"], "calib", args.limit_calib, root, seed)
        if is_deploy:
            audit = mapping(profile.get("deploy"), "deploy")["audit"]
            partitions["audit"] = check_partition(audit, "audit", args.limit_audit, root, seed + 4000)
        else:
            for name in ("clean_test", "backdoor_test"):
                partitions[name] = check_partition(benchmark[name], name, getattr(args, f"limit_{name}"), root, seed + 2000)
            calib = partitions["calib"]
            for name in ("clean_test", "backdoor_test"):
                test = partitions[name]
                if Path(calib["file"]).samefile(test["file"]) and max(calib["start"], test["start"]) < min(calib["end_exclusive"], test["end_exclusive"]):
                    raise ValueError(f"Calibration overlaps {name} in the same underlying prompt file; use disjoint nonempty-line ranges")
    out_dir = resolve_path(args.out_dir, root)
    check_output(out_dir)
    effective = copy.deepcopy(profile)
    effective["model"]["device"] = device
    effective["protocol"].update(probe_mode=mode, sigma_factor=sigma)
    effective["protocol"]["selected_layers" if mode == "clip_skip" else "selected_guidances"] = probes
    if args.command == "analyze":
        section = effective.get("analysis")
        for name, details in partitions.items():
            target = section[name] if section else effective["benchmark"][f"{name}_test"]
            target.update(start=details["start"], limit=details["count"])
    else:
        for name, details in partitions.items():
            target = effective["deploy"]["audit"] if name == "audit" else effective["benchmark"][name]
            target.update(start=details["start"], limit=details["count"])
    child = [sys.executable, str(root / ENTRIES[args.command]), "--profile", str(profile_path), "--out_dir", str(out_dir)]
    for name, value in vars(args).items():
        if name not in {"command", "profile", "out_dir", "check_only"} and value is not None:
            child += ["--" + name.replace("_", "-"), str(value)]
    return {"command": args.command, "child_argv": child, "cwd": str(root), "profile_path": str(profile_path),
            "profile_sha256": hashlib.sha256(profile_bytes).hexdigest(), "profile_as_supplied": profile,
            "effective_profile": effective, "effective_cli": vars(args), "output_dir": str(out_dir),
            "partitions": partitions, "assets": assets, "ablation_lowres_values": lowres,
            "seed_rule": "Each reference uses its partition seed plus local index; control and each probe independently reset to reference seed + 100.",
            "validation_scope": "Structural inputs only; no checkpoint tensors, model compatibility, GPU availability or inference checked."}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = make_parser()
    if argv and argv[0] == "analyze" and any(item == "--device" or item.startswith("--device=") for item in argv):
        parser.error("analyze has no --device option; set model.device in the YAML profile")
    args = parser.parse_args(argv)
    try:
        manifest = validate(args)
        if args.check_only:
            print(json.dumps({"status": "checks_passed", "command": args.command, "partitions": manifest["partitions"], "output_dir": manifest["output_dir"]}, indent=2))
            return 0
        out_dir = Path(manifest["output_dir"])
        # Recheck immediately before claiming the output directory.
        check_output(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        manifest["created_at_utc"] = datetime.now(timezone.utc).isoformat()
        with (out_dir / "launch_manifest.json").open("x", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2, ensure_ascii=False)
        result = subprocess.run(manifest["child_argv"], cwd=manifest["cwd"], check=False)
        return result.returncode
    except (ValueError, KeyError, TypeError, OSError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
