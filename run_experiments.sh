#!/usr/bin/env bash
# One-click launcher for FlyCLOPS-Zero experiments: opens the run console
# (dataset -> flies -> live run -> review -> next run).
#
#   ./run_experiments.sh                          run console
#   ./run_experiments.sh --dataset NAME           console with a dataset preselected
#   ./run_experiments.sh --console --camera synthetic --headless   rehearse without hardware
#
# Double-clicking it in the file manager works too (choose "Run" / "Run in Terminal").
# Any arguments are passed to scripts/run_experiment.py.

set -u
REPO="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
PY="${FLYCLOPS_PYTHON:-$HOME/mambaforge/envs/flyclops-zero/bin/python}"

pause() { { read -r -p "Press Enter to close" _ </dev/tty; } 2>/dev/null || true; }

if [ ! -x "$PY" ]; then
    echo "Python not found at $PY (conda env 'flyclops-zero'). Set FLYCLOPS_PYTHON to override." >&2
    pause
    exit 1
fi
export DISPLAY="${DISPLAY:-:0}"

# Only one program can use the camera at a time (simulated / replay / autotest runs don't use it).
# Only python processes actually running the scripts count (not shells that merely mention them).
busy="$(pgrep -af "scripts/(calibrate|run_experiment)\.py" | awk '$2 ~ /(^|\/)python[0-9.]*$/' \
        | grep -Ev -- "--camera (synthetic|replay)|--replay|--autotest|--simulate|--smoke|--help" || true)"
if [ -n "$busy" ]; then
    echo "The camera is in use (a calibration or experiment is already running):" >&2
    echo "$busy" >&2
    pause
    exit 1
fi

cd "$REPO" || exit 1
DATA="$(sed -n 's/^data_dir:[[:space:]]*\([^#[:space:]]*\).*/\1/p' "$REPO/config.yaml")"
case "$DATA" in /*) ;; *) DATA="$REPO/$DATA" ;; esac
echo "FlyCLOPS-Zero experiments ($(date '+%Y-%m-%d %H:%M')); data: ${DATA}/<dataset>/<group>/<run>/ (or the console's Data folder)"
echo "Keep this terminal open: it shows the run log. Close the console window to finish."
"$PY" scripts/run_experiment.py "$@"
status=$?
if [ $status -ne 0 ]; then
    echo "The run console exited with an error (status $status)." >&2
    pause
fi
exit $status
