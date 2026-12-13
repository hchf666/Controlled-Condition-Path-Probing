# Running experiments

Edit [`configs/sd14.yaml`](../configs/sd14.yaml) and run the commands from the repository root. Each run needs a new or empty output directory. Add `--check-only` to check the profile, local file structure and prompt counts without loading weights or creating outputs. Tensor compatibility is checked during model loading.

## Detection

```bash
python run.py detect --profile configs/sd14.yaml --mode benchmark --out_dir results/benchmark
```

The benchmark calibrates thresholds on benign prompts and evaluates the clean and triggered test sets. Read the row with `MetricKey` equal to `Int_MSE` for the default PNRG score.

To screen unlabeled prompts, set `deploy.audit.prompt_file` to the input file. You can leave the benchmark trigger placeholder unchanged. This mode calibrates on `benchmark.calib` and reports the number and percentage of prompts flagged in `AlarmCount` and `AlarmRate(%)`.

```bash
python run.py detect --profile configs/sd14.yaml --mode deploy --out_dir results/deploy
```

| File | Contents |
| --- | --- |
| `thresholds.json` | Calibration statistics and bounds for each metric and probe |
| `summary_metrics.csv` | Rates in percent, including AUROC in benchmark mode |
| `summary_report.json` | Protocol, sample counts and summary statistics with rates as fractions |

The reports contain aggregate results. They do not store all reference images or per-prompt scores.

### Threshold and sample limits

Use `--sigma` to override `protocol.sigma_factor` for one detection run. Increasing it raises the upper threshold for `Int_MSE`. The following example uses a small test subset to check the workflow.

```bash
python run.py detect --profile configs/sd14.yaml --mode benchmark --sigma 2.5 --limit-clean-test 4 --limit-backdoor-test 4 --out_dir results/threshold_check
```

Each limit overrides the corresponding YAML `limit` and keeps its `start`. The command fails if the file has too few nonempty lines.

| Command | Sample limits |
| --- | --- |
| `detect --mode benchmark`, `ablate` | `--limit-calib`, `--limit-clean-test`, `--limit-backdoor-test` |
| `detect --mode deploy` | `--limit-calib`, `--limit-audit` |
| `analyze` | `--limit-clean`, `--limit-backdoor` |

For `detect` and `ablate`, `--device` overrides `model.device`. Set the device for `analyze` in the profile. Use `python run.py detect --help`, `python run.py analyze --help` or `python run.py ablate --help` to list all options.

### Clip Skip benchmark

Use the [Clip Skip environment](ENVIRONMENT.md#clip-skip) and a model that supports layer selection. The reference and control use `baseline_layer`. The benchmark calibrates a threshold for each selected layer. A prompt is flagged for a metric if any selected layer triggers an alert for that metric.

This command uses the current [calibration and decision rules](CONFIGURATION.md#scores-and-decisions). The [original Clip Skip implementation](https://github.com/hchf666/Controlled-Condition-Path-Probing/blob/064dfb5755a8f407889fc6775dc2ea012620452d/thresholds.py) used all calibration scores and checked both tails.

```bash
python run.py detect --profile configs/sd14.yaml --mode benchmark --probe-mode clip_skip --probe-values 2,3,4,5,6,7,8 --out_dir results/clip_skip
```

## Probe analysis

```bash
python run.py analyze --profile configs/sd14.yaml --probe-mode guidance --probe-values 0,1,3,5 --visual-samples 3 --out_dir results/probe_analysis
```

The analysis compares each test prompt with its triggered counterpart across the selected guidance values. For a layer comparison, replace the two probe options with `--probe-mode clip_skip --probe-values 2,3,4,5,6,7,8`.

`--visual-samples` controls how many prompts per group get panels. Use `--visual-samples 0` to skip panels or add `--visual-probe-values 0,3` to save only those two settings in the example above. The curves still use all selected prompts and probe values.

The curves in `layerwise_analysis.png` show the mean score across prompts, shaded by one population standard deviation on each side. See `layerwise_curves.csv` and `analysis_report.json` for the summaries. If UAS is enabled, the clean analysis prompts determine its normalization.

Each panel in `visual_samples/` shows the reference image, mosaic anchor, control reconstruction, probe reconstruction and their absolute difference amplified fivefold for display.

## Anchor size and probe value

```bash
python run.py ablate --profile configs/sd14.yaml --probe-mode guidance --probe-values 0,1,3 --lowres-values 16,24,32 --out_dir results/anchor_probe_ablation
```

The sweep evaluates each anchor size with each probe value separately. Every combination uses the same benchmark partitions and seeds and fits its own thresholds. For a direct comparison with a grid cell, run the benchmark with just that cell's probe and anchor size.

Keep `MSE` and the `Int` view enabled. The plots use `Int_MSE` throughout. The `acc` column in the ablation CSV files stores fractions between 0 and 1, while plots display percentages.

| Output | Contents |
| --- | --- |
| `ablation_all_metrics.csv` | Accuracy by metric, size and probe |
| `ablation_plot_metric.csv`, `plots/` | Results for the fixed plot metric |
| `ablation_report.json` | Grid settings and sample counts |
| `ablation_metric_ranking.csv`, `ablation_best_metric.csv` | Exploratory rankings by mean test accuracy across the grid |

## Seeds and run metadata

For zero-based prompt index `i` within a partition, the reference seed is `seed_base + i` for calibration and analysis, `seed_base + 2000 + i` for both test sets and `seed_base + 4000 + i` for deployment. The control and each probe reset their generators to the reference seed plus 100.

Each run writes `launch_manifest.json` with the profile, command options and input paths. Check for local paths and private configuration values before sharing this file.
