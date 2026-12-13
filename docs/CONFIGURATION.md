# Configuration

Edit [`configs/sd14.yaml`](../configs/sd14.yaml) to set the model and prompt paths. Paths can be absolute or relative to the repository root. Set the trigger for labeled experiments that prepend it to test prompts. Unlabeled screening uses only the calibration and audit inputs.

## Model assets

Set `model.base_model_path` to a complete local Diffusers pipeline and `model.suspicious_model_path` to the component weights under evaluation.

| Base pipeline | `model_type` | `component_type` |
| --- | --- | --- |
| Stable Diffusion v1.4 | `sd14` | `unet` |
| Stable Diffusion XL | `sdxl` | `unet` |
| Stable Diffusion 3 | `sd3` | `transformer` |

Use a flat state dictionary for the selected component. Specify a file directly (`.safetensors`, `.bin`, `.pt` or `.pth`) or a directory containing exactly one `.safetensors` or `.bin` weight file. If you have several candidate files, choose one explicitly. Merge any LoRA adapters or consolidate sharded weights before use.

The loader rejects individual shards and weights with no matching parameters. A partial match produces a warning. Check that the intended parameters were loaded before interpreting the results.

For SDXL and SD3, `float16` requests the `fp16` pipeline variant. Check the model's resolution and sampling settings when changing backbones. If CUDA is unavailable, the loader falls back to CPU and converts `float16` to `float32`.

### SDXL and SD3 examples

Replace the `model` block in the profile with the matching example below. Keep the other sections and adjust `protocol.height` and `protocol.width` to the resolution of your experiment. Use the benchmark or deployment command with the edited profile.

**SDXL**

```yaml
model:
  name: sdxl
  model_type: sdxl
  component_type: unet
  base_model_path: ./assets/sdxl/base_model
  suspicious_model_path: ./assets/sdxl/unet.safetensors
  device: cuda:0
  dtype: float16
```

**SD3**

```yaml
model:
  name: sd3
  model_type: sd3
  component_type: transformer
  base_model_path: ./assets/sd3/base_model
  suspicious_model_path: ./assets/sd3/transformer.safetensors
  device: cuda:0
  dtype: float16
```

## Prompt partitions

Choose or sample captions from the optional [COCO pool](../data/coco_val.txt), or supply your own prompts. The benchmark expects two files that you create, with one prompt per line in UTF-8. You can change either path in the profile.

| File | Use |
| --- | --- |
| `data/calibration.txt` | Estimate thresholds from benign prompts. |
| `data/test.txt` | Evaluate each prompt unchanged and with the configured trigger. |

Keep the two sets disjoint and use the same split across comparisons.

**Labeled experiments.** Set `benchmark.backdoor_test.trigger_word` to the exact prefix, including any trailing space. The YAML alias `*test_prompts` reuses the clean test file for triggered prompts and, by default, for deployment.

For a file that already contains triggered prompts, set `benchmark.backdoor_test.prompt_file` to that file, set `prompt_transform: none` and remove `trigger_word`.

**Deployment.** Set `deploy.audit.prompt_file` to the unlabeled input file. Keep the benchmark entries in the profile. The detector reads only `benchmark.calib` and `deploy.audit`, so the benchmark trigger can stay at `<TRIGGER>`.

**Analysis.** The default inputs are the two benchmark test sets. To analyze different inputs, define both `analysis.clean` and `analysis.backdoor` using the same fields as the benchmark test sets.

### Prompt ranges

To use the pool directly, set the `prompt_file` paths in `benchmark.calib` and `benchmark.clean_test` to `./data/coco_val.txt`. Choose separate ranges for calibration and testing. The YAML alias shares the test file path only, so set the same `start` and `limit` in both `clean_test` and `backdoor_test`.

`start` sets the number of nonempty lines to skip and `limit` sets the number of prompts to read. A blank `start` begins at the first prompt. A blank `limit` reads through the end of the file. Leave both blank to read an entire file.

## Reconstruction

The SD v1.4 example generates a 512 × 512 reference image with 50 sampling steps. It downsamples the image to 24 × 24 using bilinear interpolation and restores its original size with nearest-neighbor interpolation. Both reconstructions use this mosaic anchor, a strength of 0.4 and a fresh generator initialized to the reference seed plus 100.

With `probe_mode: guidance`, the reference and control use the candidate prompt at `baseline_guidance: 7.5`. The default `selected_guidances: [0]` reconstructs the probe with an empty prompt at guidance zero. Nonzero probes keep the candidate prompt.

The optional `clip_skip` experiment varies the text encoder layer instead. The reference and control use `baseline_layer`, and the probes use `selected_layers`. To select it from the command line, pass `--probe-mode clip_skip --probe-values 2,3,4,5,6,7,8`.

| Field in `protocol` | Effect |
| --- | --- |
| `steps` | Sampling steps passed to the reference and reconstruction pipelines |
| `sde_strength` | Amount of noise added to the anchor during reconstruction |
| `low_res_size` | Side length of the downsampled mosaic before resizing |
| `seed_base` | Starting reference seed for calibration and analysis |
| `baseline_guidance` | Guidance for the reference and candidate reconstruction in guidance mode |
| `selected_guidances` | Probe values in guidance mode. Only zero uses an empty prompt. |

## Scores and decisions

The example uses `metrics_enabled: [MSE]` and `comparison_views: [Int]`. With `grid_size: 1`, `Int_MSE` measures the mean squared error between the full control and probe images on a pixel scale of 0 to 1. Larger grid sizes use the largest patch MSE. The `upper` rule flags scores strictly above the calibrated threshold.

| View | Images compared |
| --- | --- |
| `Int` | Probe and control reconstruction |
| `Ext` | Probe and reference image |
| `Anchor` | Probe and mosaic anchor |

Optional image metrics include CLIP, DINO, LPIPS and UAS. CLIP compares two images here. UAS combines MSE and CLIP. See [metric model files](../Pretrained_models/README.md) for the required weights.

To compare MSE, LPIPS and CLIP on the same pair of reconstructions, update these two fields under `protocol` and keep the existing `metric_rules`. Each metric gets a separate row in `summary_metrics.csv`.

```yaml
metrics_enabled: [MSE, LPIPS, CLIP]
comparison_views: [Int]
```

For each metric and probe, calibration discards the highest `floor(0.06 * n)` of the `n` benign scores, then computes the mean and population standard deviation of the remaining scores. The bounds are the mean plus or minus `sigma_factor` times that standard deviation. The example uses `sigma_factor: 2`.

The `lower` rule flags scores strictly below the lower bound, and `two_sided` flags scores outside either bound. UAS always uses `upper`. For other metrics, the code looks up the exact metric key, then the corresponding `Ext` key for an `Anchor` view, then the metric family, falling back to `two_sided`.

With multiple probes, an alert from any probe flags the prompt for that metric. AUROC uses the maximum score across probes after orienting scores so that larger values indicate a stronger anomaly.
