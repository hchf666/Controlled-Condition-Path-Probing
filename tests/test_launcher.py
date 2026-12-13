"""Launcher checks use tiny fake assets and never import torch or run models."""
from __future__ import annotations

import copy
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml


REPOSITORY = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("pnrg_launcher_under_test", REPOSITORY / "run.py")
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.profile = {
            "name": "fixture", "attack": "fixture",
            "model": {"name": "fixture", "model_type": "sd14", "base_model_path": "assets/base",
                      "suspicious_model_path": "assets/suspicious", "component_type": "unet",
                      "device": "cuda:0", "dtype": "float16"},
            "protocol": {"selected_layers": [2, 3], "layer_candidate_pool": [2, 3], "baseline_layer": 1,
                         "low_res_size": 24, "sde_strength": 0.4, "grid_size": 1, "height": 512,
                         "width": 512, "steps": 50, "seed_base": 42, "sigma_factor": 2,
                         "metrics_enabled": ["MSE"], "probe_mode": "clip_skip",
                         "comparison_views": ["Int"], "metric_rules": {"Int_MSE": "upper"}},
            "benchmark": {"calib": {"prompt_file": "data/prompts.txt", "start": 0, "limit": 2},
                          "clean_test": {"prompt_file": "data/prompts.txt", "start": 2, "limit": 3},
                          "backdoor_test": {"prompt_file": "data/prompts.txt", "start": 2, "limit": 3,
                                            "prompt_transform": "prepend_trigger", "trigger_word": "test "}},
            "deploy": {"audit": {"prompt_file": "data/prompts.txt", "start": 2, "limit": 3}},
        }
        (self.root / "data").mkdir()
        (self.root / "data/prompts.txt").write_text("\nfirst\n\n second \nthird\nfourth\nfifth\n", encoding="utf-8")
        self.make_assets("sd14")
        self.save_profile()

    def make_assets(self, model_type):
        component = "transformer" if model_type == "sd3" else "unet"
        base = self.root / "assets/base"
        folder = base / component
        folder.mkdir(parents=True, exist_ok=True)
        (base / "model_index.json").write_text(json.dumps({component: ["diffusers", "MockModel"]}))
        (folder / "config.json").write_text("{}")
        (folder / "diffusion_pytorch_model.safetensors").write_bytes(b"fixture")
        suspect = self.root / "assets/suspicious"
        suspect.mkdir(exist_ok=True)
        (suspect / "diffusion_pytorch_model.safetensors").write_bytes(b"fixture")
        self.profile["model"]["model_type"] = model_type
        self.profile["model"]["component_type"] = component

    def save_profile(self):
        (self.root / "profile.yaml").write_text(yaml.safe_dump(self.profile), encoding="utf-8")

    def arguments(self, command="detect", extra=()):
        argv = [command, "--profile", "profile.yaml", "--out_dir", "outputs/run"]
        if command == "detect":
            argv += ["--mode", "benchmark"]
        elif command == "ablate":
            argv += ["--lowres-values", "16,24", "--probe-values", "2,3"]
        return launcher.make_parser().parse_args([*argv, *extra])

    def check(self, command="detect", extra=()):
        return launcher.validate(self.arguments(command, extra), self.root)

    def installed_copy(self):
        shutil.copy2(REPOSITORY / "run.py", self.root / "run.py")
        directory = self.root / "pnrg"
        directory.mkdir(exist_ok=True)
        (directory / "core").mkdir()
        shutil.copy2(REPOSITORY / "pnrg/core/weights.py", directory / "core/weights.py")
        for command in ("detect", "analyze", "ablate"):
            (directory / f"run_{command}.py").write_text(
                "import json, pathlib, sys\n"
                "p=pathlib.Path(sys.argv[sys.argv.index('--out_dir')+1])\n"
                "assert (p/'launch_manifest.json').is_file()\n"
                "(p/'child.json').write_text(json.dumps({'argv':sys.argv,'cwd':str(pathlib.Path.cwd())}))\n"
            )
        # A check-only invocation must not even attempt importing these modules.
        (self.root / "torch.py").write_text("raise RuntimeError('torch must not be imported')\n")

    def execute(self, *extra):
        return subprocess.run([sys.executable, str(self.root / "run.py"), *extra], cwd=self.root.parent,
                              capture_output=True, text=True, check=False)

    def test_all_model_types_and_exact_counts(self):
        for model_type in ("sd14", "sdxl", "sd3"):
            with self.subTest(model_type=model_type):
                self.make_assets(model_type)
                self.save_profile()
                result = self.check()
                self.assertEqual(result["partitions"]["calib"]["count"], 2)
                self.assertEqual(result["partitions"]["clean_test"]["count"], 3)
                self.assertEqual(result["partitions"]["calib"]["seed_start"], 42)
                self.assertEqual(result["partitions"]["clean_test"]["seed_start"], 2042)
                self.assertFalse((self.root / "outputs").exists())

    def test_supported_options_match_original_entrypoints(self):
        parser = launcher.make_parser()
        subparsers = next(action for action in parser._actions if hasattr(action, "choices") and isinstance(action.choices, dict))
        for command, relative in launcher.ENTRIES.items():
            with self.subTest(command=command):
                tree = ast.parse((REPOSITORY / relative).read_text())
                expected = {node.args[0].value for node in ast.walk(tree)
                            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                            and node.func.attr == "add_argument" and node.args
                            and isinstance(node.args[0], ast.Constant)}
                actual = {option for action in subparsers.choices[command]._actions for option in action.option_strings}
                self.assertEqual(actual - {"-h", "--help", "--check-only"}, expected)

    def test_missing_assets_fail_before_output(self):
        (self.root / "assets/base/unet/config.json").unlink()
        with self.assertRaisesRegex(ValueError, "config.json"):
            self.check()
        self.assertFalse((self.root / "outputs").exists())

    def test_ambiguous_component_requires_explicit_file(self):
        folder = self.root / "assets/suspicious"
        (folder / "a.bin").write_bytes(b"fixture")
        (folder / "a.safetensors").write_bytes(b"fixture")
        with self.assertRaisesRegex(ValueError, "Multiple component"):
            self.check()
        self.profile["model"]["suspicious_model_path"] = "assets/suspicious/a.safetensors"
        self.save_profile()
        self.assertEqual(Path(self.check()["assets"]["suspicious_weights"]).name, "a.safetensors")

    def test_single_component_shard_is_rejected(self):
        folder = self.root / "assets/suspicious"
        (folder / "diffusion_pytorch_model.safetensors").rename(folder / "model-00001-of-00002.safetensors")
        with self.assertRaisesRegex(ValueError, "single shard"):
            self.check()

    def test_deploy_checks_sections_read_by_profile_loader(self):
        del self.profile["benchmark"]["clean_test"]
        self.save_profile()
        with self.assertRaisesRegex(ValueError, "benchmark.clean_test"):
            self.check(extra=("--mode", "deploy"))

    def test_missing_clip_assets_fail(self):
        self.profile["protocol"]["metrics_enabled"] = ["MSE", "CLIP"]
        self.save_profile()
        with self.assertRaisesRegex(ValueError, "clip-vit-large-patch14"):
            self.check()

    def test_optional_prompt_ranges(self):
        audit = self.profile["deploy"]["audit"]
        for start, limit, expected in ((None, None, (0, 5)), (None, 2, (0, 2)),
                                       (2, None, (2, 3)), (1, 2, (1, 2))):
            with self.subTest(start=start, limit=limit):
                audit.update(start=start, limit=limit)
                self.save_profile()
                part = self.check(extra=("--mode", "deploy"))["partitions"]["audit"]
                self.assertEqual((part["start"], part["count"]), expected)

    def test_no_silent_truncation_or_empty_partition(self):
        for limit in (4, 0):
            with self.subTest(limit=limit):
                self.profile["benchmark"]["clean_test"]["limit"] = limit
                self.save_profile()
                with self.assertRaises(ValueError):
                    self.check()

    def test_unicode_line_separators_match_original_file_iteration(self):
        text = "first\u2028still first\nsecond\nthird\nfourth\nfifth\n"
        (self.root / "data/prompts.txt").write_text(text, encoding="utf-8")
        result = self.check()
        expected = ["first\u2028still first", "second"]
        digest = hashlib.sha256(json.dumps(expected, ensure_ascii=False).encode()).hexdigest()
        self.assertEqual(result["partitions"]["calib"]["available_nonempty_lines"], 5)
        self.assertEqual(result["partitions"]["calib"]["prompt_sha256"], digest)

    def test_yaml_tilde_paths_are_rejected_without_silent_expansion(self):
        for section, key in (("model", "base_model_path"), ("model", "suspicious_model_path"),
                             ("calib", "prompt_file")):
            with self.subTest(section=section, key=key):
                original = copy.deepcopy(self.profile)
                target = self.profile["model"] if section == "model" else self.profile["benchmark"][section]
                target[key] = "~/example"
                self.save_profile()
                with self.assertRaisesRegex(ValueError, "does not expand"):
                    self.check()
                self.profile = original

    def test_manifest_effective_partition_limits_include_cli_overrides(self):
        result = self.check(extra=("--limit-calib", "1", "--limit-clean-test", "2", "--limit-backdoor-test", "1"))
        self.assertEqual(result["effective_profile"]["benchmark"]["calib"]["limit"], 1)
        self.assertEqual(result["effective_profile"]["benchmark"]["clean_test"]["limit"], 2)
        self.assertEqual(result["effective_profile"]["benchmark"]["backdoor_test"]["limit"], 1)
        self.assertEqual(result["profile_as_supplied"]["benchmark"]["calib"]["limit"], 2)
        result = self.check("analyze", extra=("--limit-clean", "1"))
        self.assertEqual(result["effective_profile"]["benchmark"]["clean_test"]["limit"], 1)
        self.assertEqual(result["profile_as_supplied"]["benchmark"]["clean_test"]["limit"], 3)
        result = self.check(extra=("--mode", "deploy", "--limit-audit", "1"))
        self.assertEqual(result["effective_profile"]["deploy"]["audit"]["limit"], 1)
        self.assertEqual(result["profile_as_supplied"]["deploy"]["audit"]["limit"], 3)

    def test_override_can_create_overlap(self):
        with self.assertRaisesRegex(ValueError, "overlaps clean_test"):
            self.check(extra=("--limit-calib", "3"))

    def test_backdoor_overlap_is_checked_before_trigger_transform(self):
        self.profile["benchmark"]["backdoor_test"]["start"] = 1
        self.save_profile()
        with self.assertRaisesRegex(ValueError, "overlaps backdoor_test"):
            self.check()

    def test_same_file_alias_is_checked(self):
        (self.root / "data/alias.txt").symlink_to("prompts.txt")
        self.profile["benchmark"]["clean_test"].update(prompt_file="data/alias.txt", start=1)
        self.save_profile()
        with self.assertRaisesRegex(ValueError, "overlaps clean_test"):
            self.check()

    def test_benchmark_rejects_placeholder_even_in_unused_section(self):
        self.profile["analysis"] = {"backdoor": {"trigger_word": "<TRIGGER> "}}
        self.save_profile()
        with self.assertRaisesRegex(ValueError, "placeholder"):
            self.check()

    def test_deploy_does_not_need_benchmark_trigger_or_test_files(self):
        benchmark = self.profile["benchmark"]
        benchmark["backdoor_test"]["trigger_word"] = "<TRIGGER> "
        for name in ("clean_test", "backdoor_test"):
            benchmark[name]["prompt_file"] = "data/unused.txt"
        self.save_profile()
        parts = self.check(extra=("--mode", "deploy"))["partitions"]
        self.assertEqual(set(parts), {"calib", "audit"})
        self.assertEqual(parts["audit"]["prompt_transform"], "none")
        self.assertEqual(parts["audit"]["count"], 3)
        for command in ("detect", "analyze", "ablate"):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, "placeholder"):
                self.check(command)

    def test_deploy_still_checks_active_prompt_transforms(self):
        for section, key in (("benchmark", "calib"), ("deploy", "audit")):
            with self.subTest(partition=key):
                original = self.profile[section][key]
                self.profile[section][key] = dict(original, prompt_transform="prepend_trigger",
                                                   trigger_word="<TRIGGER> ")
                self.save_profile()
                with self.assertRaisesRegex(ValueError, "exact trigger"):
                    self.check(extra=("--mode", "deploy"))
                self.profile[section][key] = original

    def test_nonempty_output_is_preserved(self):
        path = self.root / "outputs/run"
        path.mkdir(parents=True)
        (path / "existing.txt").write_text("keep")
        with self.assertRaisesRegex(ValueError, "refusing overwrite"):
            self.check()
        self.assertEqual((path / "existing.txt").read_text(), "keep")

    def test_analyze_and_deploy_use_original_seed_offsets(self):
        result = self.check("analyze")
        self.assertEqual(set(result["partitions"]), {"clean", "backdoor"})
        self.assertEqual(result["partitions"]["backdoor"]["seed_start"], 42)
        result = self.check(extra=("--mode", "deploy"))
        self.assertEqual(set(result["partitions"]), {"calib", "audit"})
        self.assertEqual(result["partitions"]["audit"]["seed_start"], 4042)

    def test_ablation_requires_plotted_metric_and_view(self):
        self.assertEqual(self.check("ablate")["ablation_lowres_values"], [16, 24])
        for field, value in (("metrics_enabled", ["LPIPS"]), ("comparison_views", ["Ext"])):
            original = copy.deepcopy(self.profile)
            self.profile["protocol"][field] = value
            self.save_profile()
            with self.assertRaisesRegex(ValueError, "MSE.*Int"):
                self.check("ablate")
            self.profile = original

    def test_invalid_numeric_and_probe_values(self):
        for extra in (("--probe-values", "2.5"), ("--probe-values", "2,,3"),
                      ("--sigma", "nan"), ("--limit-clean-test", "-1"),
                      ("--device", "cuda:-1")):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.check(extra=extra)

    def test_guidance_zero_and_child_arguments_are_preserved(self):
        result = self.check(extra=("--probe-mode", "guidance", "--probe-values", "0,1.5", "--sigma", "3", "--device", "cpu"))
        self.assertEqual(result["effective_profile"]["protocol"]["selected_guidances"], [0.0, 1.5])
        self.assertEqual(result["effective_profile"]["protocol"]["sigma_factor"], 3)
        self.assertIn("--probe-mode", result["child_argv"])
        self.assertIn("0,1.5", result["child_argv"])
        self.assertEqual(result["effective_profile"]["model"]["device"], "cpu")

    def test_help_and_check_only_are_cpu_only_and_do_not_write(self):
        self.installed_copy()
        for args in (("--help",), ("analyze", "--help"),
                     ("detect", "--profile", "profile.yaml", "--out_dir", "outputs/run", "--mode", "benchmark", "--check-only")):
            with self.subTest(args=args):
                result = self.execute(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "outputs").exists())
        self.assertFalse((self.root / "__pycache__/torch.cpython-310.pyc").exists())

    def test_analyze_device_and_unknown_flags_are_rejected(self):
        self.installed_copy()
        result = self.execute("analyze", "--device", "cpu")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("set model.device", result.stderr)
        result = self.execute("detect", "--profile", "profile.yaml", "--out_dir", "outputs/run",
                              "--mode", "benchmark", "--unknown-option", "x")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unrecognized arguments", result.stderr)
        self.assertFalse((self.root / "outputs").exists())

    def test_launch_manifest_precedes_child_and_cwd_is_repository(self):
        self.installed_copy()
        result = self.execute("detect", "--profile", "profile.yaml", "--out_dir", "outputs/run",
                              "--mode", "benchmark", "--device", "cpu")
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((self.root / "outputs/run/launch_manifest.json").read_text())
        child = json.loads((self.root / "outputs/run/child.json").read_text())
        self.assertTrue(self.root.samefile(child["cwd"]))
        self.assertTrue((self.root / "profile.yaml").samefile(child["argv"][child["argv"].index("--profile") + 1]))
        self.assertEqual(manifest["partitions"]["clean_test"]["count"], 3)
        self.assertIn("created_at_utc", manifest)

    def test_child_failure_is_reported_without_retry_or_output_replacement(self):
        self.installed_copy()
        (self.root / "pnrg/run_detect.py").write_text("raise SystemExit(7)\n")
        result = self.execute("detect", "--profile", "profile.yaml", "--out_dir", "outputs/run", "--mode", "benchmark")
        self.assertEqual(result.returncode, 7)
        self.assertTrue((self.root / "outputs/run/launch_manifest.json").is_file())


if __name__ == "__main__":
    unittest.main()
