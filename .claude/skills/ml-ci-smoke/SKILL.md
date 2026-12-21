---
name: ml-ci-smoke
description: Gives an ML repo a cheap CPU-only CI job that proves the pipeline still runs end to end on synthetic data (build a tiny dataset, train one short epoch, export, check export parity, validate the manifest), so a broken pipeline is caught before a GPU hour is spent and no real data ever enters CI. Use when the owner asks for "CI for the model", to "smoke test the pipeline", "does training still run", "ML CI", or when an ML repo has no CPU job that runs training and export.
---

# ML CI smoke test

Copied from the ml-ci-smoke skill at agent-workspace a221165, cleaned for this public repository.

A rented GPU session is the expensive place to find out that a refactor broke the data loader. This skill moves that discovery to a free CPU runner: on every push the job builds a synthetic dataset, runs the project's own manifest builder, trains for a few tiny epochs, exports, and checks that the export matches the PyTorch model. It proves the pipeline runs and learns on easy synthetic classes. It says nothing about accuracy on real data.

Files:

- [templates/ml-smoke.yml](templates/ml-smoke.yml): the GitHub Actions job. Lines marked `# PROJECT:` are the only ones to change.
- [scripts/make_synthetic.py](scripts/make_synthetic.py): standard-library generator of tiny PNG datasets, byte-identical for a seed, with a `SYNTHETIC` marker file in the root.
- The worked project-side smoke test is this repository's own `tests/test_pipeline_smoke.py`, with its detection-data generator `tests/synthetic_detection.py`; CI runs it in its own step of `.github/workflows/tests.yml`.

## The hard rule: CI only ever sees synthetic data

Data stays under its terms (see the project's data rules and its dataset card, DC2). CI runners are someone else's machines and their logs are kept, so no real image, label file or manifest built from real data goes near them. The smoke test builds its dataset with the generator, refuses any dataset root without the `SYNTHETIC` marker, and the workflow fails if the project's raw-data folder exists on the runner. No secrets are needed, and none are given to the job.

## Steps

### 1. Check what the project exposes

The smoke test drives four entry points the project already uses for real runs, plus a fifth when the project calibrates thresholds. If one is missing, adding it is project work and comes first:

- a manifest builder that reads a folder tree (this repository: `prepare()` in `src/rice_pest_detector/manifest.py`);
- a train entry point whose epochs, input size and batch size can be overridden, and that can skip the pretrained-weight download (this repository: `train.fit` with the tiny `__tiny__` model, as `tests/test_pipeline_smoke.py` calls it);
- an export (this repository: `tools/export_onnx.py`);
- a parity check between the trained model and the export, with a pass/fail verdict (this repository: the parity step at the end of `tests/test_pipeline_smoke.py`);
- optional: a threshold calibration step, when the project ships one.

The smoke test also asserts that the manifest it built records the dataset content hash (dataset-card DC1), so the link the other stages rely on is checked on every push.

Done when each entry point is named with its file, or listed as missing and reported to the owner.

### 2. Generate the synthetic dataset in the project's layout

Copy `scripts/make_synthetic.py` into the project (for example `tools/ci/make_synthetic.py`). Choose arguments that satisfy the project's split rules: for example, a split that needs at least 3 groups per class for train, val and test, and 2 negative sources so `neg_val` and `neg_test` each get one. A detection project whose labels are boxes needs its own generator; this repository's is `tests/synthetic_detection.py`. `--layout` sets the path template; `--capture-devices` writes a `capture.csv`; `--negative-sources` and `--negative-images` write grey non-class images. Each class has a distinct colour, so one short epoch can separate them, and each image has its own pattern, so perceptual-hash dedup keeps every group.

Done when the project's manifest builder accepts the generated tree with every split it needs non-empty.

### 3. Write the project's smoke test

Start from this repository's `tests/test_pipeline_smoke.py`. Keep its order and add the learning check: generate, build manifest, train tiny, check that it learned, export, check parity and the export's manifest. That file has the learning check: it trains a tiny model for 30 epochs on large synthetic boxes and asserts a validation mAP50 of at least 0.5, which shuffled labels (0.26) and a learning rate of 0 (0.00) do not reach. Assert on facts the pipeline writes (history epochs, a parity verdict, class names in the sidecar).

A run that executes can still be wrong. A wrong label mapping crashes nothing and gives worse numbers. Wrong labels and wrong preprocessing are among the most reported faults in deep learning code (Humbatova et al. 2020, arXiv:1910.11015), and silent bugs give wrong behaviour without a crash (Tambon et al. 2021, arXiv:2112.13314). So the test also asserts that the seeded run learns something:

1. The training loss is finite and lower at the last epoch than at the first.
2. Accuracy on the validation split is well above chance. The classes differ by colour, so a working pipeline reaches it; write the threshold in the test before the first run.
3. No weight is NaN or inf, in the last epoch's checkpoint as well as the best one.

Finite weights show that no NaN or inf reached the weights. They do not show that no gradient was NaN or inf: gradient clipping, a skipped optimiser step or a frozen layer can hide one. The best checkpoint can come from an early epoch, so check the last epoch's weights too, or a divergence after the best epoch passes unseen. If the project's fit() saves only the best checkpoint, the finite-loss check in 1 is what covers the later epochs; say so in the test, since its weight check then covers the best epoch only.

Fix the seed and pick settings that learn in a few epochs; training the head only, at a raised learning rate, is one way. Accuracy is the check that matters: with the labels shuffled the loss can still fall, so the accuracy check is the one that fails. This check does not catch a normalisation that training and serving share, since colour-separable classes are likely to train under any normalisation (inferred, not tested here); the train/serve preprocessing rule in verifier-pass `INTEGRITY.md` covers a mismatch between them.

The parity check covers what this run trains: a small model, FP32, on a CPU runner. It says nothing about the real architecture, FP16 or the phone or browser runtime. Conversion faults follow operator sequences (Jajal et al. 2023, arXiv:2303.17708), so a different model can convert differently. Check the shipped model on its device at release.

Put plainly: the smoke job's export-parity check runs on a tiny synthetic model on CPU. A pass shows that the export path works. It does not show that the real architecture, the shipped precision or the deployment runtime keeps parity. That is the job of release-gate RG6, run on the shipped weights, which records the runtime, precision, device and the hash of the weights it ran on ([release-gate SPEC.md](../release-gate/SPEC.md), RG6).

Done when the test passes locally on CPU, fails when one of the four entry points is broken on purpose (plant the fault, see it fail, restore), and fails when the training labels are shuffled or the learning rate is 0.

### 4. Wire the workflow

Copy `templates/ml-smoke.yml` to the project's `.github/workflows/`. Change only the `# PROJECT:` lines. The template expects a `uv.lock`; a project that installs from pip requirement or lock files (this repository does, in `.github/workflows/tests.yml`) either adds a uv lock or swaps the install step for its pip lock, keeping the CPU-only torch index. Actions stay pinned by full commit SHA with the version in a comment.

Done when the workflow file passes this skill's template checks (every `uses:` pinned to a 40-hex SHA, `permissions: contents: read`) and the owner has said yes to pushing it.

### 5. Keep it under about 5 minutes

The budget is a target, not a measured figure: measure the first real CI run and record it. A hosted 2-vCPU runner is slower than a desktop CPU. `torch.set_num_threads(2)` may not cap CPU use (ONNX Runtime can run threads of its own), so do not count on two threads to bound a shared runner. Levers: the smallest model in the roster, input size 64, a few groups per class with a few images each and a few epochs, `num_workers=0`, two threads, no pretrained weights, the uv cache. The workflow's `timeout-minutes: 15` stops a hung loop.

Done when the first run's duration is recorded in the project and is under the target, or the overrun is reported with its slowest step.

### 6. Pick the pilot with the owner

Which repository gets the job first is the owner's call. Check that its CI can run at all (Actions enabled, billing working) before pushing. Ask by multiple choice, with the trade-offs.

Done when the owner has picked the pilot repo.

## How it fits with the other skills

- **verifier-pass** checks that the code does what it claims; this skill checks that the pipeline still runs at all, cheaply, on every push.
- **dataset-card** documents the real data; the synthetic data here never gets a card, because it never trains a model anyone uses.
- **evidence-pass** must not cite a smoke run as evidence about a model: a smoke run proves execution only.

## Changing this skill

In this repository the copy is checked by `tests/test_mlops_skills.py`: both copies exist and match byte for byte, the frontmatter names the skill, and every relative link resolves. Run `python -m pytest tests/test_mlops_skills.py` after any edit.
