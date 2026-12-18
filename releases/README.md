# Release records

One `release.json` per published model, in the format of the workspace's release gate (schema version 1). These three are **as-built records**: they describe the versions already on Kaggle Models (r50-v5 and RF-DETR-M version 3, D-FINE-L version 4), written on 2026-12-18 from the records that existed then. Nothing was re-uploaded.

| Model | Kaggle version | Review check | Open items |
| :-- | :-- | :-- | :-- |
| r50-v5 | 3 | evidence and verifier pointers only | none beyond those |
| RF-DETR-M | 3 | evidence and verifier pointers only | none beyond those |
| D-FINE-L | 4 | fails export parity; calibration warning | parity 2.95e-3 against a 1e-3 tolerance, waived by the owner on 2026-10-18 (`tools/build_notebook.py`, `D_FINE_WAIVER`); parity and the Platt fit were measured on the version 3 file (`c823f5d8…`), not the shipped version 4 file |

How to read the facts in these records:

- **Code commit.** The full SHA of the notebook commit each model was trained from, as the model cards name it ("Executed build"). Those commits are in the project's private working repository; the public history starts at the squashed commit `1febbb9`. D-FINE-L's resumed training session may have run the later notebook build, which changes nothing at 640 px (model card, "Executed build").
- **Dataset.** All three were trained on split v1 (`d505f2d6…`), the version the [dataset card](../docs/dataset-card.md) describes as letting capture sessions cross splits.
- **Calibration.** The Platt parameters and parity figures come from the run records (`runs/run-*/calibration_val.json`, `runs/run-*/parity_val10_t048.json`).
- **Weights.** The ONNX files sit beside each record only while it is checked; `*.onnx` is git-ignored, so they are never committed. Download them from Kaggle Models and run `release.py hash` to compare.
- **Approval.** Empty until the owner approves; an agent may prepare a record, never approve it.
