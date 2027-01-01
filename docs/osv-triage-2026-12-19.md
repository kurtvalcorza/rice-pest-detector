# osv-scanner triage (2026-12-19)

> **Update, 2027-01-01.** The package list for new runs now has filelock 4.3.0 and transformers 5.25.0. The list scanned below is kept as `notebooks/finished-runs/packages.lock`, because the finished runs' notebooks install it, so the verdicts below still apply to those notebooks.

This note checks whether the known vulnerabilities that osv-scanner reports for this repository's lock files are reachable from its code. It does not change any version.

## The scan

osv-scanner 2.8.0, run on 2026-12-19 at commit `862442e`, one lock file at a time (`osv-scanner scan source --lockfile <file>`):

| Lock file | Packages scanned | Findings | Exit code |
| :-- | --: | --: | --: |
| `requirements.txt` | 12 direct; 56 with the dependencies osv-scanner resolved itself | 0 | 0 |
| `notebooks/kaggle/requirements-kaggle.lock.txt` | 61 | 30, all in `filelock` 4.2.4 | 1 |
| `app/pubspec.lock` | 98 | 0 | 0 |

`requirements.txt` pins only direct packages. osv-scanner resolves the rest itself, from the newest releases on the day it runs. On 2026-12-19 that gave `httpx2` 2.18.1 and `httpcore2` 2.18.1, with no findings. The 12 httpx and httpcore findings recorded earlier in `docs/verifier-pass/README.md` came from an earlier resolution and are not reproduced here. Their advisory ids were not recorded, so they cannot be checked one by one.

## How reachability was checked

1. This repository's own code. `git grep` for `import filelock`, `from filelock`, `FileLock`, `SoftFileLock`, `ReadWriteLock`, `httpx` and `httpcore` over every tracked file except the lock files and the lock text embedded in the notebooks. The only match is `FileLock.exclusive` in `app/test/photo_scrub_test.dart`, which is Dart's own file lock, not the Python package. So no code in this repository imports or calls `filelock` directly.
2. The packages that pull `filelock` in. The Kaggle lock lists it "via huggingface-hub, torch". The Kaggle notebooks call `from_pretrained` (`src/rice_pest_detector/train.py:75`, `tools/export_onnx.py:149`), which downloads the base checkpoint through `huggingface_hub`. In `huggingface_hub` 2.8.0 the download takes `filelock.FileLock`, and falls back to `filelock.SoftFileLock` when the file system has no `flock` (`huggingface_hub/utils/_fixes.py:94-125`, `huggingface_hub/utils/_shared_blobs.py:348-361`). `torch` 2.16.0 uses `FileLock` and `BaseFileLock` in `torch/utils/_filelock.py` and in the `torch._inductor` caches, which this repository's training does not call (it does not use `torch.compile`). No file outside `filelock` itself names `ReadWriteLock`, `SoftReadWriteLock`, `StrictSoftFileLock` or the async locks.
3. Where it runs. The lock is installed only inside a Kaggle notebook session (Linux, one user). Windows-only advisories do not apply there.

The package code in step 2 was read in the local test environment (`huggingface_hub` 2.8.0, `torch` 2.16.0, `filelock` 4.6.1), not in the versions the Kaggle lock pins (`huggingface-hub` 2.2.0, `torch` 2.14.1, `filelock` 4.2.4). The pinned versions may use the locks differently.

## Verdicts

"Reachable" means the affected class is called on the notebook's path, through `huggingface_hub`; it does not mean the attack works. Every one of these advisories needs a second local user, or a planted file, in the same directory as the lock. A Kaggle session has neither by default, but that is a judgement about the threat, and it is the owner's call.

| Advisory | Package | Version | Fixed in | Affected code | Call site in this repository | Verdict |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| GHSA-386w-3w6q-9c53 | filelock | 4.2.4 | 4.2.12 | `FileLock` on Unix | `from_pretrained` → `huggingface_hub` `FileLock` | reachable (indirect) |
| GHSA-69rv-9gxw-r2jh | filelock | 4.2.4 | 4.3.0 | `SoftFileLock` recovery | `huggingface_hub` falls back to `SoftFileLock` only without `flock` | unknown |
| GHSA-gvhc-qmqx-22pq | filelock | 4.2.4 | 4.3.0 | `SoftFileLock` recovery | as above | unknown |
| GHSA-h4mc-mqxc-5vrm | filelock | 4.2.4 | 4.3.0 | soft locks with a foreign procfs mount | as above | unknown |
| GHSA-6w8w-m5rc-xhvp | filelock | 4.2.4 | 4.3.0 | mixed strict and soft locks | none found | not reachable |
| GHSA-7mx6-8qvh-pvc4 | filelock | 4.2.4 | 4.3.0 | lock trees on Linux (overflow UID) | not determined from the advisory summary | unknown |
| GHSA-8f2v-28m2-26xx | filelock | 4.2.4 | 4.3.0 | strict lock publication | none found (no strict lock) | not reachable |
| GHSA-f37p-fqrx-f498 | filelock | 4.2.4 | 4.3.0 | strict lock acquisition (read-only oplock) | none found | not reachable |
| GHSA-f65c-c2qh-wf3m | filelock | 4.2.4 | 4.3.0 | `StrictSoftFileLock` | none found | not reachable |
| GHSA-gqj6-5294-r46r | filelock | 4.2.4 | 4.3.0 | strict soft lock | none found | not reachable |
| GHSA-q5j8-xrw5-8mhf | filelock | 4.2.4 | 4.3.0 | strict sentinel beside a soft lock | none found | not reachable |
| GHSA-jcqr-c9r9-vgjh | filelock | 4.2.4 | 4.3.0 | strict lock, Windows | none found; Kaggle is Linux | not reachable |
| GHSA-qhq2-c99f-cqjv | filelock | 4.2.4 | 4.3.0 | strict lock claims, Windows | none found; Kaggle is Linux | not reachable |
| GHSA-57mc-wxv7-332q | filelock | 4.2.4 | 4.3.0 | read-handle oplock, async, Windows | none found; Kaggle is Linux | not reachable |
| GHSA-6hxh-7x44-pwfg | filelock | 4.2.4 | 4.3.0 | soft-lock recovery, Windows | Kaggle is Linux | not reachable |
| GHSA-fmp2-7mgr-gp5h | filelock | 4.2.4 | 4.3.0 | soft-lock recovery, Windows | Kaggle is Linux | not reachable |
| GHSA-8gxc-gmm5-cjc4 | filelock | 4.2.4 | 4.3.0 | async release | none found (no async lock) | not reachable |
| GHSA-c7vg-7rqj-fjhq | filelock | 4.2.4 | 4.3.0 | async locks | none found | not reachable |
| GHSA-cx2x-xp53-fq3w | filelock | 4.2.4 | 4.3.0 | async lock construction | none found | not reachable |
| GHSA-22wc-j8c9-7gxg | filelock | 4.2.4 | 4.3.0 | `ReadWriteLock` | none found | not reachable |
| GHSA-5qxg-3g64-7g62 | filelock | 4.2.4 | 4.3.0 | read-write locks | none found | not reachable |
| GHSA-hjx8-83j4-9x3q | filelock | 4.2.4 | 4.3.0 | `ReadWriteLock` | none found | not reachable |
| GHSA-jcf5-mpj4-xfg8 | filelock | 4.2.4 | 4.3.0 | `ReadWriteLock` | none found | not reachable |
| GHSA-qg3h-xpfc-449f | filelock | 4.2.4 | 4.3.0 | `ReadWriteLock` | none found | not reachable |
| GHSA-v72p-9mx4-gh3c | filelock | 4.2.4 | 4.3.0 | `ReadWriteLock` | none found | not reachable |
| GHSA-vggp-mrgc-7g8j | filelock | 4.2.4 | 4.3.0 | `ReadWriteLock` | none found | not reachable |
| GHSA-fff3-xpx8-wvvv | filelock | 4.2.4 | 4.3.0 | `SoftReadWriteLock` | none found | not reachable |
| GHSA-j77v-qg7h-37qr | filelock | 4.2.4 | 4.3.0 | `SoftReadWriteLock` | none found | not reachable |
| GHSA-jw9g-h6rh-jp8v | filelock | 4.2.4 | 4.3.0 | `SoftReadWriteLock` | none found | not reachable |
| GHSA-x3f4-g3q6-f985 | filelock | 4.2.4 | 4.3.0 | `SoftReadWriteLock` | none found | not reachable |

Count: 1 reachable (indirect), 4 unknown, 25 not reachable. The affected-code column is taken from each advisory's one-line summary, not from the advisory text or the patch.

## What was not checked

- The 12 earlier `requirements.txt` findings: not reproduced, ids not recorded.
- The `filelock` call sites in the pinned `huggingface-hub` 2.2.0 and `torch` 2.14.1; only the newer local copies were read.
- The full advisory texts and patches.
- The packages in the Colab sessions that trained the published models (see `models/dependabot/README.md`): they were not scanned.

The raw scanner output is not kept in the repository.
