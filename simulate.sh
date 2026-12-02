#!/usr/bin/env bash
# One-click launcher for the FlyCLOPS-Zero experiment simulator (model flies, no hardware).
#
#   ./simulate.sh                          pick an experiment in the simulator launcher
#   ./simulate.sh strip/gradient_motion    open that experiment's simulator window directly
#   ./simulate.sh trail/surround_trail --no-ui   run to the end and print the summary
#
# Double-clicking it in the file manager works too (choose "Run" / "Run in Terminal").
# Any arguments are passed to scripts/simulate_experiment.py. The simulator never uses the
# camera, projector or IR backlight, so it can run next to a calibration or a real run
# (it does use CPU: close it before starting a real run).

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

cd "$REPO" || exit 1
echo "FlyCLOPS-Zero simulator ($(date '+%Y-%m-%d %H:%M')): model flies, no hardware, nothing is saved."
"$PY" scripts/simulate_experiment.py "$@"
status=$?
if [ $status -ne 0 ]; then
    echo "The simulator exited with an error (status $status)." >&2
    pause
fi
exit $status
