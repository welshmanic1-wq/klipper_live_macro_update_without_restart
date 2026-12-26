#!/bin/sh
set -e
if [ -d "/usr/data/klipper/klippy/extras" ]; then
    rm -f /usr/data/klipper/klippy/extras/live_macros.py
    /etc/init.d/S55klipper_service restart
elif [ -d "$HOME/klipper/klippy/extras" ]; then
    rm -f "$HOME/klipper/klippy/extras/live_macros.py"
    sudo systemctl restart klipper
fi
echo "Removed live_macros.py. Remove [live_macros] from printer.cfg manually if desired."
