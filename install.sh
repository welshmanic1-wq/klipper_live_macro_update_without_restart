#!/bin/sh
set -e
if [ -d "/usr/data/klipper/klippy/extras" ]; then
    EXTRAS_DIR="/usr/data/klipper/klippy/extras"
    CFG_DIR="/usr/data/printer_data/config"
    RESTART_CMD="/etc/init.d/S55klipper_service restart"
elif [ -d "$HOME/klipper/klippy/extras" ]; then
    EXTRAS_DIR="$HOME/klipper/klippy/extras"
    CFG_DIR="$HOME/printer_data/config"
    RESTART_CMD="sudo systemctl restart klipper"
else
    echo "Could not auto-detect Klipper extras directory."
    exit 1
fi
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cp "$SCRIPT_DIR/live_macros.py" "$EXTRAS_DIR/live_macros.py"
PRINTER_CFG="$CFG_DIR/printer.cfg"
if [ -f "$PRINTER_CFG" ] && ! grep -q "^\[live_macros\]" "$PRINTER_CFG"; then
    printf "\n[live_macros]\ndirectory: %s\npoll_interval: 2.0\n" "$CFG_DIR" >> "$PRINTER_CFG"
    echo "Added [live_macros] to $PRINTER_CFG"
fi
echo "Installed live_macros.py to $EXTRAS_DIR"
$RESTART_CMD
echo "Done."
