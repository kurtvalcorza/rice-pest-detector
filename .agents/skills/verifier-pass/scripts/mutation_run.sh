#!/usr/bin/env bash
# Full mutmut run with limits, then a recheck of random catches and timeouts. Linux or WSL only.
#   bash mutation_run.sh [workers=6] [recheck=200]
# Run from the root of a throwaway checkout, with its venv active and mutmut 3.10 installed. See MUTATION.md.
set -u
WORKERS="${1:-6}"; RECHECK="${2:-200}"
case "$WORKERS$RECHECK" in *[!0-9]*|"") echo "workers and recheck must be whole numbers"; exit 2;; esac
[ "$WORKERS" -gt 0 ] && [ "$RECHECK" -gt 0 ] || { echo "workers and recheck must be above 0"; exit 2; }
MIN_FREE_MB="${MIN_FREE_MB:-10240}"; MAX_USED_MB="${MAX_USED_MB:-3072}"
TIMEOUT_LIMIT_S="${TIMEOUT_LIMIT_S:-600}"   # wall-clock limit for each rechecked timeout
BASELINE_LIMIT_S="${BASELINE_LIMIT_S:-7200}"   # wall-clock limit for the no-mutant run: the whole selected suite
for v in MIN_FREE_MB MAX_USED_MB TIMEOUT_LIMIT_S BASELINE_LIMIT_S; do   # 0 (or 00) would switch a guard off
  case "${!v}" in *[!0-9]*|"") echo "$v must be a whole number above 0"; exit 2;; esac
  d="${!v}"; while [ "${#d}" -gt 1 ] && [ "${d#0}" != "$d" ]; do d="${d#0}"; done
  [ "${#d}" -le 9 ] || { echo "$v is too large"; exit 2; }   # bash arithmetic would overflow
  [ "$((10#${!v}))" -gt 0 ] || { echo "$v must be a whole number above 0"; exit 2; }
  printf -v "$v" '%d' "$((10#${!v}))"
done
DISK=/; [ -d /mnt/c ] && DISK=/mnt/c   # on WSL the real limit is C:
free_mb() { df -Pm "$DISK" | awk 'NR==2{print $4}'; }
# One thread per worker: torch/OpenMP threads spin in forked workers and hit the CPU limit (false timeouts).
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}" MKL_NUM_THREADS="${MKL_NUM_THREADS:-1}" OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-1}"

command -v mutmut >/dev/null || { echo "mutmut is not installed in this environment"; exit 2; }
[ -e mutants ] && { echo "mutants/ already exists: use a new checkout"; exit 2; }
[ "$(free_mb)" -ge "$MIN_FREE_MB" ] || { echo "only $(free_mb) MB free on $DISK, need $MIN_FREE_MB"; exit 2; }
prlimit --core=1:1 --pid $$ || exit 2   # no crash dumps from mutants that loop forever
TMPDIR="$(mktemp -d)" || exit 2; export TMPDIR; trap 'rm -rf -- "${TMPDIR:?}"' EXIT
# If this script is stopped, stop mutmut too: otherwise it runs on with no disk guard.
GPID=""
stop_group() { [ -n "$GPID" ] && { kill -TERM -- "-$GPID"; sleep 2; kill -KILL -- "-$GPID"; } 2>/dev/null; }
trap 'echo "STOPPED by a signal"; stop_group; exit 3' TERM HUP INT

# Run "$@" in its own process group, logging to $LOG; stop the whole group (exit 3) if the folder
# passes MAX_USED_MB or the disk drops under MIN_FREE_MB. Returns the command's exit code.
guarded() {
  setsid "$@" > "$LOG" 2>&1 < /dev/null & local pid=$!
  GPID=$pid
  while kill -0 "$pid" 2>/dev/null; do
    sleep 2
    USED=$(du -smc . "$TMPDIR" 2>/dev/null | tail -1 | cut -f1); FREE=$(free_mb)
    if [ "${USED:-0}" -gt "$MAX_USED_MB" ] || [ "${FREE:-0}" -lt "$MIN_FREE_MB" ]; then
      echo "STOPPED: folder ${USED} MB, ${FREE} MB free on $DISK"
      stop_group; wait "$pid"; exit 3
    fi
  done
  wait "$pid"
}

git log --oneline -1
LOG=mutmut-run.log guarded mutmut run --max-children "$WORKERS"; RC=$?
[ "$RC" = 0 ] || { echo "mutmut failed ($RC)"; tail -20 mutmut-run.log; exit 3; }

mutmut results < /dev/null > mutmut-results.txt 2>/dev/null
echo "== not caught (mutmut show NAME prints the change)"
grep -E ": (survived|suspicious|no tests|timeout)" mutmut-results.txt

# Two samples: catches (exit 1, or 3 for a pytest internal error, which mutmut 3.10 also counts as killed) and timeouts (mutmut 3.10 records them as 36, 24, -24, 152 or 255).
python - "$RECHECK" <<'P'
import json, pathlib, random, sys
codes = {}
for meta in pathlib.Path("mutants").rglob("*.meta"):
    codes.update(json.loads(meta.read_text())["exit_code_by_key"])
for name, wanted in (("mutmut-sample.txt", {1, 3}), ("mutmut-timeouts.txt", {36, 24, -24, 152, 255})):
    keys = sorted(k for k, code in codes.items() if code in wanted)
    random.Random(0).shuffle(keys)
    pathlib.Path(name).write_text("".join(k + "\n" for k in keys[: int(sys.argv[1])]))
P
N=$(grep -c . mutmut-sample.txt); T=$(grep -c . mutmut-timeouts.txt)
[ $((N + T)) -gt 0 ] || { echo "nothing was caught, so there is nothing to recheck"; exit 3; }
: > mutmut-false.txt
if [ "$N" -gt 0 ]; then
  echo "== recheck of $N random catches, one at a time"
  LOG=mutmut-recheck.log guarded xargs -d '\n' -a mutmut-sample.txt mutmut run --max-children 1 \
    || { echo "recheck failed"; tail -5 mutmut-recheck.log; exit 3; }
  mutmut results < /dev/null > mutmut-results2.txt 2>/dev/null
  # A sampled catch is false if the recheck now lists it, by its exact name, as not caught.
  awk 'NR==FNR{s[$1]; next} {n=$1; sub(/:$/, "", n)} (n in s)' mutmut-sample.txt mutmut-results2.txt > mutmut-false.txt
fi
FALSE=$(grep -c . mutmut-false.txt)
echo "$((N - FALSE)) of $N catches are real"

# Timeouts count toward the score too. Each sampled one runs the tests once more, outside mutmut
# (a named mutmut rerun resets other results), with the mutant switched on and a long wall-clock
# limit. Tests that now pass mean the timeout was false; a failure or a hang to the limit is real.
: > mutmut-timeouts-false.txt
if [ "$T" -gt 0 ]; then
  echo "== recheck of $T timeouts, one at a time, up to ${TIMEOUT_LIMIT_S} s each"
  mapfile -t ARGS < <(python - <<'P'
import pathlib, tomllib
p = pathlib.Path("pyproject.toml")
cfg = tomllib.loads(p.read_text()).get("tool", {}).get("mutmut", {}) if p.exists() else {}
for arg in cfg.get("pytest_add_cli_args", []):  # one per line; none at all prints nothing, not ""
    print(arg)
P
)
  # The mutated code must come first on the path, as mutmut arranges it: otherwise an editable
  # install of a src/ layout imports the original code, and every timeout looks false.
  MPATH="$PWD/mutants/src:$PWD/mutants/source:$PWD/mutants${PYTHONPATH:+:$PYTHONPATH}"
  # First the tests with no mutant on: they must pass, or a broken harness would make every timeout look real.
  LOG=mutmut-timeout-recheck.log guarded env -C mutants PYTHONPATH="$MPATH" MUTANT_UNDER_TEST= \
    timeout -s KILL "$BASELINE_LIMIT_S" python -m pytest --rootdir=. -q "${ARGS[@]}" \
    || { echo "timeout recheck could not run the tests: they fail with no mutant"; tail -5 mutmut-timeout-recheck.log; exit 3; }
  while read -r name; do
    LOG=mutmut-timeout-recheck.log guarded env -C mutants PYTHONPATH="$MPATH" MUTANT_UNDER_TEST="$name" \
      timeout -s KILL "$TIMEOUT_LIMIT_S" python -m pytest --rootdir=. -q "${ARGS[@]}" \
      && echo "$name" >> mutmut-timeouts-false.txt
  done < mutmut-timeouts.txt
fi
TFALSE=$(grep -c . mutmut-timeouts-false.txt)
echo "$((T - TFALSE)) of $T timeouts are real"
[ "$FALSE" = 0 ] && [ "$TFALSE" = 0 ] || { cat mutmut-false.txt mutmut-timeouts-false.txt; echo "the score is not reliable"; exit 1; }
# The score, printed only now that the recheck has found no false catch.
mutmut export-cicd-stats > /dev/null 2>&1 < /dev/null; cat mutants/mutmut-cicd-stats.json; echo
