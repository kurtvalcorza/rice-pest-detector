# Dependency manifests for the published models

One [model-dependabot](https://github.com/kurtvalcorza/model-dependabot) manifest per published model, so its upstream dependencies can be watched: the base checkpoint each was fine-tuned from (pinned to a commit), and the dataset it was trained on (its DOI and the archive's SHA-256, the value `src/rice_pest_detector/fetch.py` pins).

| Manifest | Weights (SHA-256) | Fine-tuned from |
| :-- | :-- | :-- |
| `rice-pest-r50-v5.toml` | `releases/r50-v5/rice-pest-r50-v5.onnx` (`dc3927ae…`) | `PekingU/rtdetr_r50vd` at `df939e66…` |
| `rice-pest-rfdetr-m.toml` | `releases/rf-detr-m/rice-pest-rfdetr-m.onnx` (`07161f11…`) | `Roboflow/rf-detr-medium` at `1b5b6724…` |
| `rice-pest-dfine-l.toml` | `releases/d-fine-l/rice-pest-dfine-l.onnx` (`3cf578df…`) | `ustc-community/dfine-large-coco` at `aa8f8211…` |

All three name the dataset `10.5281/zenodo.20066074`. The weight hashes are those in each `releases/*/release.json`; the base checkpoints and revisions are those the model cards and training notebooks pin.

## Registering

The ONNX files are not in git. Each manifest therefore has a registration record (`*.record.json`), written where the weights are with `model-dependabot record`. It holds each file's hash, size and format and no weight bytes, so registration and checks can run anywhere:

```sh
model-dependabot register models/dependabot/rice-pest-r50-v5.toml --from-record models/dependabot/rice-pest-r50-v5.record.json
model-dependabot check --all
```

Rewrite a record whenever its weights change: `register --from-record` refuses a record whose manifest or file list no longer matches.

## What is not covered

- **The software environment.** The models were trained on Colab before the repository had a hash-locked environment (`notebooks/kaggle/requirements-kaggle.lock.txt` came later), so no lock file describes the packages that built them, and the manifests declare no `[environment]`. What is recorded: each training notebook wrote an `env-*.txt` snapshot into its run folder (`runs/run-r50v5/`, `runs/run-rfdetr-m/`, `runs/run-dfine-l/`, five snapshots, all on 2026-10-17). All five give Python 3.13.15, torch 2.11.0+cu130 (CUDA 13.0), transformers 5.20.1, a Tesla T4 with driver 580.82.07, and the same `pip freeze` of 722 lines (for example filelock 4.0.7, huggingface_hub 1.33.0, httpx 0.28.1, numpy 2.1.3). What is not recorded: package hashes (`pip freeze` has none), which of a run's snapshots belongs to the session that wrote the kept checkpoint, and the environment of the ONNX export (onnx and onnxruntime are not in the freeze). The committed notebooks hold no outputs. The freeze has not been scanned for vulnerabilities, and model-dependabot does not count a missing environment as a gap, so a clean check says nothing about vulnerable packages. The app runs the ONNX files with its own runtime, pinned in `app/pubspec.lock`.
- **Licences** are not written here: `register` records what each source declares.

## Last check

2026-12-19, model-dependabot 0.1.0 at `c1f6751`: all three registered from their records with no gaps and one `fine-tuned-from` edge each; `check --all` passed every source with no alerts and no watch events. The vulnerability source (osv) had no entries to check, for the reason above.
