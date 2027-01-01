# The package list of the finished runs

`packages.lock` is the hash-locked package list that the Kaggle editions, their seed runs and the six split v2 runs of r50-v5 and RF-DETR-M installed (SHA-256 `89739ff3…`, transformers 5.20.1). `tools/build_notebook.py` builds those notebooks from this copy, so that they keep stating the versions the runs used. Do not edit it, and do not use it for anything new: notebooks for new runs install [`notebooks/kaggle/requirements-kaggle.lock.txt`](../kaggle/requirements-kaggle.lock.txt).

**Known security alerts.** This list keeps the older versions of transformers and filelock, which have published security alerts. They were fixed in the list for new runs on 2027-01-01. GitHub's alerts do not cover this copy, so their absence says nothing about it. Running one of these notebooks still installs the older versions.

- transformers 5.20.1: one high alert (GHSA-p9cj-vqc4-6qf6), in the `transformers serve` command. The notebooks do not run that command.
- filelock 4.2.4: 30 alerts. [`docs/osv-triage-2026-12-19.md`](../../docs/osv-triage-2026-12-19.md) checks which of them the notebooks can reach.
