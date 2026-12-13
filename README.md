# PNRG: Black-Box Backdoor Detection for Text-to-Image Diffusion Models via Prompt-Null Reconstruction Gap

Zimo Yu, Bingzheng Wang, Xiaoyan Gu, Rong Yin, Yanwei Liu, Shan An, Weiping Wang

[Project Page](https://hchf666.github.io/PNRG/) · [arXiv](https://arxiv.org/abs/2612.01062) · [Quick start](#quick-start) · [Configuration](docs/CONFIGURATION.md) · [Experiments](docs/EXPERIMENTS.md) · [Citation](#citation)

PNRG screens individual prompts for backdoor triggers using three image generation calls. It generates a reference image, converts it to a mosaic, and reconstructs that mosaic twice with the same random seed. The first reconstruction uses the candidate prompt and the second uses an empty prompt. PNRG flags a prompt when the pixel-wise mean squared error between the reconstructions exceeds a threshold calibrated on benign prompts.

## Reconstruction examples

Each row shows the reference image, mosaic, candidate reconstruction, empty-prompt reconstruction and absolute pixel difference from left to right. The difference is amplified fivefold for display.

**Benign prompt**

![Benign prompt with a small reconstruction gap](docs/images/benign_example.jpg)

**Trigger-bearing prompt**

![Trigger-bearing prompt with a larger reconstruction gap](docs/images/triggered_example.jpg)

Both examples use Stable Diffusion v1.4 with reference seed 42 and reconstruction seed 142.

## Quick start

### 1. Install the dependencies

Use Python 3.10 or later. Install compatible PyTorch and torchvision builds for your hardware, then run the following command from the repository root. If you also plan to run Clip Skip, use the [tested package versions](docs/ENVIRONMENT.md#clip-skip).

```bash
python -m pip install -r requirements.txt
```

### 2. Configure SD v1.4

Set the model paths in [`configs/sd14.yaml`](configs/sd14.yaml). For the benchmark, replace `<TRIGGER>` with the exact prefix for your model, including any required spaces. To [screen unlabeled prompts](#screen-unlabeled-prompts), leave the placeholder unchanged.

| Path | Contents |
| --- | --- |
| `assets/base_model/` | A local Diffusers pipeline with `model_index.json` |
| `assets/suspicious_weights/` | The U-Net weights to evaluate |
| [`data/coco_val.txt`](data/coco_val.txt) | Optional pool of COCO captions for your own split |

Choose or randomly sample benign prompts from the COCO pool, or supply your own. For the benchmark, save your calibration prompts in `data/calibration.txt` and a separate set of test prompts in `data/test.txt`, one prompt per line in UTF-8. The benchmark adds the trigger automatically. You can also [select disjoint ranges](docs/CONFIGURATION.md#prompt-ranges) directly from the pool.

See [Configuration](docs/CONFIGURATION.md) for SDXL, SD3 and custom inputs.

### 3. Run the PNRG benchmark

The first command checks the profile, file layout and prompt counts without loading models. The second runs inference. Choose a new or empty output directory for each run.

```bash
python run.py detect --profile configs/sd14.yaml --mode benchmark --out_dir results/benchmark --check-only
python run.py detect --profile configs/sd14.yaml --mode benchmark --out_dir results/benchmark
```

Read the `Int_MSE` row in `results/benchmark/summary_metrics.csv` for accuracy, AUROC, TPR and FPR in percent. The same directory contains the fitted thresholds, a summary report and the launch configuration.

## More ways to run PNRG

The default configuration uses `probe_mode: guidance` with `selected_guidances: [0]` for the empty-prompt reconstruction. It needs no auxiliary CLIP or DINO weights. You can append `--check-only` to any command below to validate its inputs before inference.

### Screen unlabeled prompts

Point `deploy.audit.prompt_file` to your prompts. The detector calibrates on `benchmark.calib`, reads the audit prompts as supplied and reports the fraction flagged in `summary_metrics.csv`. No trigger or test labels are required.

```bash
python run.py detect --profile configs/sd14.yaml --mode deploy --out_dir results/deploy
```

### Analyze reconstructions

Compare guidance values and save reconstruction panels for the first three prompts in each test group. The curves use all selected test prompts.

```bash
python run.py analyze --profile configs/sd14.yaml --probe-mode guidance --probe-values 0,1,3,5 --visual-samples 3 --out_dir results/probe_analysis
```

### Vary mosaic size and guidance

Evaluate each combination separately. The default PNRG setting uses a mosaic size of 24 and a probe guidance value of 0.

```bash
python run.py ablate --profile configs/sd14.yaml --probe-mode guidance --probe-values 0,1,3 --lowres-values 16,24,32 --out_dir results/anchor_probe_ablation
```

### Compare text encoder layers with Clip Skip

In our [earlier experiment](https://github.com/hchf666/Controlled-Condition-Path-Probing/blob/064dfb5755a8f407889fc6775dc2ea012620452d/probe_protocol.py#L124-L183), we kept the prompt, mosaic and reconstruction seed fixed and varied `clip_skip` to compare different text encoder layers. If you build on this variant, please cite the linked implementation. Use the [Clip Skip environment](docs/ENVIRONMENT.md#clip-skip) for this command.

```bash
python run.py detect --profile configs/sd14.yaml --mode benchmark --probe-mode clip_skip --probe-values 2,3,4,5,6,7,8 --out_dir results/clip_skip
```

See [Running experiments](docs/EXPERIMENTS.md) for sample limits, visualization options and output files.

## Tests

The CPU tests use small fixtures and require no model downloads.

```bash
python -m pip install numpy PyYAML Pillow
python -m unittest discover -s tests -v
```

## Citation

```bibtex
@misc{yu2026pnrg,
  title         = {{PNRG}: Black-Box Backdoor Detection for Text-to-Image Diffusion Models via Prompt-Null Reconstruction Gap},
  author        = {Yu, Zimo and Wang, Bingzheng and Gu, Xiaoyan and Yin, Rong and Liu, Yanwei and An, Shan and Wang, Weiping},
  year          = {2026},
  eprint        = {2612.01062},
  archivePrefix = {arXiv},
  primaryClass  = {cs.CV},
  url           = {https://arxiv.org/abs/2612.01062}
}
```

## License

The source code is publicly available for inspection. See [licensing and permissions](LICENSING.md) and [third-party acknowledgements](THIRD_PARTY.md).
