# Split v1, frozen for the committed notebooks

Every committed training notebook (`notebooks/train_colab*.ipynb` and the Kaggle editions in `notebooks/kaggle/`) records a run on **split v1**. To keep them reproducible after the split moved to version 2 on 2026-12-02, `tools/build_notebook.py` builds them from this folder, not from the live `src/` and `data/`:

- `rice_pest_detector/`: the package as it was at commit `7b96426` (the Colab notebooks embed it; the Kaggle editions carry it).
- `data/`: split v1's manifest and COCO annotations at the same commit. `split_manifest.json` SHA-256 `87e8536e…`. The Kaggle editions download the same files from the public repository at `DATA_COMMIT`.

Do not edit these files: `python -m tools.build_notebook --check-all` and the tests compare every notebook byte for byte, and the declarations list each file's SHA-256. A notebook for a run on split v2 is a new variant built from the live `src/` and `data/`. Why the split changed: "Split v2" in `docs/evaluation-record.md`.
