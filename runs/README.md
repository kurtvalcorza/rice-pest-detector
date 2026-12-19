# Run records

Each `run-*` folder holds the small records of one training run: `config.json` (the run's configuration and experiment record, including `manifest_sha256`), `history.jsonl` (one line per epoch of validation figures), `best.json` (the epoch kept and the figure it was chosen on), the `env-*.txt` snapshots of the runtime (Python, package and GPU versions), and `test_metrics.json` where a test look was run. All five runs trained on **split v1**: `manifest_sha256` `d505f2d6ab3d965134810a168066c869c1d95faeebb0c4e6b2fdd6226ca1c061`, frozen in `notebooks/split-v1/`.

Only those small files are tracked. `.gitignore` names them one by one, so a checkpoint, a detection cache or anything new stays out unless it is added to that list.

| Run | Model | Records here |
| :-- | :-- | :-- |
| `run-r18` | r18-1 | config, history, best, 2 env, test_metrics, calibration, parity, demo threshold, base vs fine-tuned |
| `run-r50` | r50-1 | config, history, best, env, calibration, parity |
| `run-r50v5` | r50-v5 (the app's demo model) | config, history, best, 2 env, test_metrics, calibration, 3 parity |
| `run-dfine-l` | D-FINE-L | config, history, best, 2 env, test_metrics, calibration, 4 parity |
| `run-rfdetr-m` | RF-DETR-M | config, history, best, env, test_metrics, calibration, 2 parity |

The calibration, parity and test records were added on 2026-12-18 from the project's working copy, each checked byte for byte against its source. The test records are the results of test looks already taken and reported in the evaluation record; adding them reads nothing new from the test split.

**Not here.** The weights (`best.pt`, `last.pt`, 80 to 514 MB each) are not published; the exported ONNX files are on [Kaggle](https://www.kaggle.com/models/kurtvalcorza/rice-pest-detector), with their SHA-256 in `models/*.manifest.json`. Each run folder also held `annotations_val.json`, which is byte-identical to `notebooks/split-v1/data/annotations_val.json`, so it is not repeated.

**Cited but not published.** Of the 22 files under `runs/` that the evaluation record and model cards cite, these stay out on purpose:

- `val_dets_onnx.json` (`run-r50v5`, `run-r50`, `run-r18`): detection caches of every detection on every validation photo, not records. Rebuild them with `tools/calibrate_scores.py --cache`.
- `dense_wsb_bootstrap*.json` (`run-r50v5`, `run-dfine-l`, `run-rfdetr-m`, `run-r50`): per-photo errors on the 18 crowded validation photos, kept with the working copy. The bootstrap results they back are in the evaluation record and were recomputed for the evidence register (J4).
- `run-r50v5/demo_threshold.json` was not found in any copy; the threshold it recorded (0.48) is in `models/rice-pest-r50-v5.manifest.json`.
