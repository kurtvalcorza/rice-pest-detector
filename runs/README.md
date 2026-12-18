# Run records

Each `run-*` folder holds the small records of one training run: `config.json` (the run's configuration and experiment record, including `manifest_sha256`), `history.jsonl` (one line per epoch of validation figures), `best.json` (the epoch kept and the figure it was chosen on), the `env-*.txt` snapshots of the runtime (Python, package and GPU versions), and `test_metrics.json` where a test look was run. All five runs trained on **split v1**: `manifest_sha256` `d505f2d6ab3d965134810a168066c869c1d95faeebb0c4e6b2fdd6226ca1c061`, frozen in `notebooks/split-v1/`.

Only those small files are tracked. `.gitignore` names them one by one, so a checkpoint, a detection cache or anything new stays out unless it is added to that list.

| Run | Model | Records here |
| :-- | :-- | :-- |
| `run-r18` | r18-1 | config, history, best, 2 env, test_metrics |
| `run-r50` | r50-1 | config, history, best, env |
| `run-r50v5` | r50-v5 (the app's demo model) | config, history, best, 2 env |
| `run-dfine-l` | D-FINE-L | config, history, best, 2 env |
| `run-rfdetr-m` | RF-DETR-M | config, history, best, env |

**Not here.** The weights (`best.pt`, `last.pt`, 80 to 514 MB each) are not published; the exported ONNX files are on [Kaggle](https://www.kaggle.com/models/kurtvalcorza/rice-pest-detector), with their SHA-256 in `models/*.manifest.json`. Each run folder also held `annotations_val.json`, which is byte-identical to `notebooks/split-v1/data/annotations_val.json`, so it is not repeated.

**Cited but missing (2026-12-18).** The evaluation record and model cards cite 22 files under `runs/`. These records were kept only in the local, untracked `runs/` folder and are no longer available, so the figures they back cannot be recomputed from a record:

- `run-r50v5`: `test_metrics.json` (the single test look), `parity_query_val10.json`, `demo_threshold.json`, `dense_wsb_bootstrap_vs_r50-1.json`, `val_dets_onnx.json`
- `run-dfine-l`: `test_metrics.json`, `parity_query_val10.json`, `parity_val10_t048.json`, `parity_val10_t048_rerun.json`, `parity_val10_t050_rerun.json`, `dense_wsb_bootstrap_vs_r50-v5.json`
- `run-rfdetr-m`: `test_metrics.json`, `dense_wsb_bootstrap_vs_r50-v5.json`
- `run-r50`: `parity_val10.json`, `dense_wsb_bootstrap.json`, `val_dets_onnx.json`
- `run-r18`: `parity_val10.json`, `calibration_val.json`, `base_vs_finetuned_val.json`, `val_dets_onnx.json`

The `val_dets_onnx.json` files are detection caches, not records, and stay untracked by design; they can be rebuilt with `tools/calibrate_scores.py --cache`. The rest are small records: if one is found or regenerated, put it in its run folder and it will be tracked.
