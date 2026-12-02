#!/usr/bin/env bash
# Install (or remove) the FlyCLOPS-Zero desktop shortcuts for the current user.
#
#   ./install_shortcuts.sh               desktop icons + application-menu entries
#   ./install_shortcuts.sh --menu-only   only the application menu (no desktop icons)
#   ./install_shortcuts.sh --desktop-only
#   ./install_shortcuts.sh --dry-run     show what would be written, change nothing
#   ./install_shortcuts.sh --uninstall   remove the shortcuts this script installs
#
# Shortcuts (each opens a terminal that shows the log, then the program's window):
#   FlyCLOPS Experiments      run_experiments.sh          run console (real runs: drives the rig)
#   FlyCLOPS Calibration      calibrate.sh                calibration wizard (drives the rig)
#   FlyCLOPS Verify           calibrate.sh --verify       check the active calibration (drives the rig)
#   FlyCLOPS Simulator        simulate.sh                 experiment simulator (no hardware)
#
# The shortcuts point at this checkout of the repository: run the script again after moving it.
# Environment overrides (used by the tests): FLYCLOPS_DESKTOP_DIR, FLYCLOPS_APPS_DIR, FLYCLOPS_TERMINAL.

set -u
REPO="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

desktop=1 menu=1 dry=0 uninstall=0
for a in "$@"; do
    case "$a" in
        --menu-only) desktop=0 ;;
        --desktop-only) menu=0 ;;
        --dry-run) dry=1 ;;
        --uninstall) uninstall=1 ;;
        -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $a (see --help)" >&2; exit 2 ;;
    esac
done

DESKTOP_DIR="${FLYCLOPS_DESKTOP_DIR:-$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")}"
APPS_DIR="${FLYCLOPS_APPS_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/applications}"

# Terminal that runs the launcher scripts (they print the run log and wait on errors).
TERM_CMD="${FLYCLOPS_TERMINAL:-}"
if [ -z "$TERM_CMD" ]; then
    if command -v gnome-terminal >/dev/null 2>&1; then TERM_CMD="gnome-terminal --title=%TITLE% --"
    elif command -v x-terminal-emulator >/dev/null 2>&1; then TERM_CMD="x-terminal-emulator -T %TITLE% -e"
    elif command -v xterm >/dev/null 2>&1; then TERM_CMD="xterm -T %TITLE% -e"
    else TERM_CMD="none"
    fi
fi

# file name | Name | Comment | script + args | icon | terminal title
SHORTCUTS=(
"FlyCLOPS-Experiments.desktop|FlyCLOPS Experiments|Run console: dataset, flies, live run, review (drives the rig)|run_experiments.sh|experiments.png|FlyCLOPS experiments"
"FlyCLOPS-Calibration.desktop|FlyCLOPS Calibration|Calibration wizard (drives the camera, projector and IR backlight)|calibrate.sh|calibration.png|FlyCLOPS calibration"
"FlyCLOPS-Verify.desktop|FlyCLOPS Verify|Check the active calibration against the rig (calibrate.sh --verify)|calibrate.sh --verify|verify.png|FlyCLOPS verify calibration"
"FlyCLOPS-Simulator.desktop|FlyCLOPS Simulator|Simulate any experiment with model flies (no hardware)|simulate.sh|simulator.png|FlyCLOPS simulator"
)

targets=()
[ $desktop -eq 1 ] && targets+=("$DESKTOP_DIR")
[ $menu -eq 1 ] && targets+=("$APPS_DIR")

entry() {  # name comment exec icon terminal(true|false)
    printf '[Desktop Entry]\nType=Application\nVersion=1.0\nName=%s\nComment=%s\nExec=%s\nPath=%s\nIcon=%s\nTerminal=%s\nCategories=Science;\nStartupNotify=true\n' \
        "$1" "$2" "$3" "$REPO" "$4" "$5"
}

status=0
for line in "${SHORTCUTS[@]}"; do
    IFS='|' read -r file name comment cmd icon title <<<"$line"
    script="${cmd%% *}"
    args=""; [ "$cmd" != "$script" ] && args=" ${cmd#* }"
    if [ "$TERM_CMD" = "none" ]; then
        exec_line="$REPO/$script$args"; term=true
    else
        exec_line="${TERM_CMD//%TITLE%/\"$title\"} $REPO/$script$args"; term=false
    fi
    for dir in "${targets[@]}"; do
        dst="$dir/$file"
        if [ $uninstall -eq 1 ]; then
            if [ -e "$dst" ] && grep -q "FlyCLOPS" "$dst"; then
                if [ $dry -eq 1 ]; then echo "would remove $dst"; else rm -f "$dst" && echo "removed $dst"; fi
            fi
            continue
        fi
        if [ ! -x "$REPO/$script" ]; then
            echo "missing or not executable: $REPO/$script" >&2; status=1; continue
        fi
        if [ $dry -eq 1 ]; then
            echo "would write $dst:"; entry "$name" "$comment" "$exec_line" "$REPO/assets/icons/$icon" "$term" | sed 's/^/    /'
            continue
        fi
        mkdir -p "$dir"
        entry "$name" "$comment" "$exec_line" "$REPO/assets/icons/$icon" "$term" >"$dst"
        chmod +x "$dst"
        # GNOME desktop icons only launch when marked trusted ("Allow Launching").
        if [ "$dir" = "$DESKTOP_DIR" ] && command -v gio >/dev/null 2>&1; then
            gio set "$dst" metadata::trusted true 2>/dev/null || true
        fi
        echo "installed $dst"
    done
done

if [ $uninstall -eq 0 ] && [ $dry -eq 0 ] && [ $menu -eq 1 ] && command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi
if [ $uninstall -eq 0 ] && [ $dry -eq 0 ] && [ $desktop -eq 1 ]; then
    echo "If a desktop icon shows a warning sign, right-click it and choose \"Allow Launching\"."
fi
exit $status
