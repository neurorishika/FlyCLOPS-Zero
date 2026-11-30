#!/usr/bin/env bash
# One-click launcher for the FlyCLOPS-Zero calibration wizard.
#
#   ./calibrate.sh             full calibration
#   ./calibrate.sh --verify    check the active calibration against the rig
#   ./calibrate.sh --edges     re-measure only the arena edges
#
# Double-clicking it in the file manager works too (choose "Run" / "Run in Terminal").
# Any arguments are passed to scripts/calibrate.py.

set -u
REPO="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
PY="${FLYCLOPS_PYTHON:-$HOME/mambaforge/envs/flyclops-zero/bin/python}"

if [ ! -x "$PY" ]; then
    echo "Python not found at $PY (conda env 'flyclops-zero'). Set FLYCLOPS_PYTHON to override." >&2
    { read -r -p "Press Enter to close" _ </dev/tty; } 2>/dev/null || true
    exit 1
fi
export DISPLAY="${DISPLAY:-:0}"

pause() { { read -r -p "Press Enter to close" _ </dev/tty; } 2>/dev/null || true; }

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
echo "FlyCLOPS-Zero calibration ($(date '+%Y-%m-%d %H:%M')); session logs: the calibration store's logs/ (python scripts/calibrations.py path -> its folder)"
"$PY" scripts/calibrate.py "$@"
status=$?
if [ $status -ne 0 ]; then
    echo "Calibration wizard exited with an error (status $status)." >&2
    pause
fi
exit $status
