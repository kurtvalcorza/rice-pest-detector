# The package list of the finished runs

`packages.lock` is the hash-locked package list that the six seed runs of the Kaggle editions and the six split v2 runs of r50-v5 and RF-DETR-M installed (SHA-256 `89739ff3…`, transformers 5.20.1). The three Kaggle edition notebooks have carried it since 2026-10-23. `tools/build_notebook.py` builds all 15 notebooks from this copy, so that they stay as they were.

The recorded runs of the three Kaggle editions are older: in October 2026 they installed the list before this one (SHA-256 `c1321d4b…`), which had Pillow 12.3.0 instead of 13.0.0. It is in the repository's history: `notebooks/kaggle/requirements-kaggle.lock.txt` at commit `422d97b`.

Do not edit `packages.lock`, and do not use it for anything new: notebooks for new runs install [`notebooks/kaggle/requirements-kaggle.lock.txt`](../kaggle/requirements-kaggle.lock.txt).

**Known security alerts.** This list keeps the older versions of transformers and filelock, which have published security alerts. They were fixed in the list for new runs on 2027-01-01. GitHub's alerts do not cover this copy, so their absence says nothing about it. Running one of these notebooks still installs the older versions.

- transformers 5.20.1: one high alert (GHSA-p9cj-vqc4-6qf6), in the `transformers serve` command. The notebooks do not run that command.
- filelock 4.2.4: 30 alerts. [`docs/osv-triage-2026-12-19.md`](../../docs/osv-triage-2026-12-19.md) checks which of them the notebooks can reach.
