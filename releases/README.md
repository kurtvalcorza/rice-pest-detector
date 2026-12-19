# Release records

One `release.json` per published model, in the format of the workspace's release gate (schema version 1). These three are **as-built records**: they describe the versions already on Kaggle Models (r50-v5 and RF-DETR-M version 3, D-FINE-L version 4), written on 2026-12-18 from the records that existed then. Nothing was re-uploaded.

| Model | Kaggle version | Review check | Open items |
| :-- | :-- | :-- | :-- |
| r50-v5 | 3 | passes | owner approval |
| RF-DETR-M | 3 | passes | owner approval |
| D-FINE-L | 4 | fails export parity only; calibration warning | parity 2.95e-3 against a 1e-3 tolerance, waived by the owner on 2026-10-18 (`tools/build_notebook.py`, `D_FINE_WAIVER`); parity and the Platt fit were measured on the version 3 file (`c823f5d8…`), not the shipped version 4 file |

How to read the facts in these records:

- **Code commit.** The full SHA of the notebook commit each model was trained from, as the model cards name it ("Executed build"). Those commits are in the project's private working repository; the public history starts at the squashed commit `1febbb9`. D-FINE-L's resumed training session may have run the later notebook build, which changes nothing at 640 px (model card, "Executed build").
- **Dataset.** All three were trained on split v1 (`d505f2d6…`), the version the [dataset card](../docs/dataset-card.md) describes as letting capture sessions cross splits.
- **Calibration.** The Platt parameters and parity figures come from the run records (`runs/run-*/calibration_val.json`, `runs/run-*/parity_val10_t048.json`).
- **Which parity.** The gate compares detections at the shipped threshold (0.48, or 0.5 for D-FINE-L). The stricter query-by-query comparison at 0.04 fails for r50-v5 (one query near the cut differs by 0.059) and for D-FINE-L, and passes for RF-DETR-M (`runs/run-*/parity_query_val10.json`; explained in `docs/evaluation-record.md`, "Parity at 0.04"). Below the shipped threshold, those queries are never shown.
- **Weights.** The ONNX files sit beside each record only while it is checked; `*.onnx` is git-ignored, so they are never committed. Download them from Kaggle Models and run `release.py hash` to compare. Run `release.py check --root . releases/<model>/release.json` from the repository root: the record's paths are relative to it.
- **Warnings under release-gate 0.3.** Checked against version 0.3 of the release gate, each record also prints one note and six warnings: no quality floor is recorded; export parity does not record the runtime, precision, device or weight hash it was run on; calibration does not record its fit data, its error before and after the fit, a reliability diagram, the threshold's basis or the box matching; and no record is signed. The run records did not capture these facts for the published models, so the fields are left empty rather than guessed, and signing waits for the owner. Warnings do not change a verdict. Filling the parity fields means rerunning export parity with the weights and recording where it ran.
- **Pass pointers.** Each record points at the [evidence register](../docs/evidence-register.md) and the [verifier pass report](../docs/verifier-pass/README.md) at the commits where they landed. A pointer says where the result is, not that it was good: read both before approving.
- **Approval.** Empty until the owner approves; an agent may prepare a record, never approve it.
