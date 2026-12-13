"""Exercise the probe runner with in-memory images and no model weights."""
from contextlib import nullcontext
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]


class FakeGenerator:
    def __init__(self, device):
        self.device = device

    def manual_seed(self, seed):
        self.seed = seed
        return self


class ProbeProtocolTests(unittest.TestCase):
    def setUp(self):
        # Load a private copy so other imports never inherit the torch stub.
        torch = SimpleNamespace(Generator=FakeGenerator, no_grad=nullcontext)
        with patch.dict(sys.modules, {"torch": torch}):
            protocol = runpy.run_path(str(ROOT / "pnrg" / "core" / "probe_protocol.py"))
        self.load_prompts = protocol["load_partition_prompts"]
        self.profile = protocol["load_profile"](ROOT / "configs" / "sd14.yaml")

        def generate(**kwargs):
            return SimpleNamespace(images=[Image.new("RGB", (32, 32))])

        self.pipes = Mock()
        self.pipes.t2i.side_effect = self.pipes.i2i.side_effect = generate
        pipelines = {"device": "cpu", "t2i": self.pipes.t2i, "i2i": self.pipes.i2i}
        self.metrics = Mock()
        self.metrics.compute_pair_metrics.side_effect = (
            lambda a, b, enabled_metrics, grid_size: {m: 0.25 for m in enabled_metrics}
        )
        self.runner = protocol["ControlledProbeRunner"](self.profile, pipelines, self.metrics)

    def test_user_supplied_prompt_files_are_separate_and_paired(self):
        benchmark = self.profile.benchmark
        with TemporaryDirectory() as tmp:
            calib = Path(tmp) / "calib.txt"
            clean = Path(tmp) / "clean.txt"
            calib.write_text("calibration fixture\n", encoding="utf-8")
            clean.write_text("first fixture\nsecond fixture\n", encoding="utf-8")
            benchmark.calib.prompt_file = str(calib)
            benchmark.clean_test.prompt_file = benchmark.backdoor_test.prompt_file = str(clean)
            self.assertEqual(self.load_prompts(benchmark.calib), ["calibration fixture"])
            prompts = self.load_prompts(benchmark.clean_test)
            self.assertEqual(prompts, ["first fixture", "second fixture"])
            benchmark.backdoor_test.trigger_word = "test "
            self.assertEqual(self.load_prompts(benchmark.backdoor_test), ["test " + p for p in prompts])

    def test_example_pairs_candidate_and_null(self):
        trace = self.runner.process_single_sample_trace("a cat", seed=42)
        calls = self.pipes.mock_calls
        self.assertEqual([c[0] for c in calls], ["t2i", "i2i", "i2i"])
        self.assertEqual([c.kwargs["prompt"] for c in calls], ["a cat", "a cat", ""])
        self.assertEqual([c.kwargs["guidance_scale"] for c in calls], [7.5, 7.5, 0.0])
        self.assertEqual([c.kwargs["generator"].seed for c in calls], [42, 142, 142])
        candidate, null = calls[1].kwargs, calls[2].kwargs
        self.assertIsNot(candidate["generator"], null["generator"])
        self.assertIs(candidate["image"], trace["anchor_img"])
        self.assertIs(null["image"], trace["anchor_img"])
        self.assertEqual(trace["raw_scores"], {"Int_MSE": {0.0: 0.25}})
        pair = self.metrics.compute_pair_metrics.call_args.args
        self.assertIs(pair[0], trace["ctl_img"])
        self.assertIs(pair[1], trace["probe_imgs"][0.0])

    def test_clip_skip_keeps_candidate_prompt(self):
        self.profile.protocol.probe_mode = "clip_skip"
        self.profile.protocol.selected_layers = [2, 4]
        scores = self.runner.process_single_sample_raw("a cat", seed=42)
        calls = self.pipes.mock_calls
        self.assertEqual([c.kwargs["clip_skip"] for c in calls], [1, 1, 2, 4])
        self.assertTrue(all(c.kwargs["prompt"] == "a cat" for c in calls))
        self.assertEqual(scores["Int_MSE"], {2: 0.25, 4: 0.25})
