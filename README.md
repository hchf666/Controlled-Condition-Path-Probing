# Unified Audit

`unified_audit` is the standalone implementation of the controlled conditional perturbation audit protocol.

It keeps the original `detect_*.py` scripts untouched and provides:

1. `run_detect.py`
   Unified detector for `benchmark` and `deploy` modes.
2. `run_search.py`
   Offline `sigma x layer subset` search on pilot benchmark data.

## Quick start

Benchmark mode:

```bash
python /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/run_detect.py \
  --profile /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/profiles/sd14_badt2i.yaml \
  --mode benchmark \
  --out_dir /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/runs/sd14_badt2i
```

Deploy mode:

```bash
python /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/run_detect.py \
  --profile /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/profiles/sdxl_dreambooth.yaml \
  --mode deploy \
  --out_dir /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/runs/sdxl_dreambooth_deploy
```

Offline search:

```bash
python /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/run_search.py \
  --profiles \
    /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/profiles/sd14_badt2i.yaml \
    /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/profiles/sd14_eviledit.yaml \
    /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/profiles/sd14_dreambooth.yaml \
  --out_dir /home/yuzimo/Backdoor_attack/clip_skip_test/unified_audit/search_runs/sd14
```

## Outputs

`run_detect.py` writes:

1. `thresholds.json`
2. `summary_metrics.csv`
3. `summary_report.json`

`run_search.py` writes:

1. `search_summary.csv`
2. `best_config.json`

