# Klipper / Kalico Live Macros, Config Hot-Patcher & Power-Loss Recovery (PLR)

Watches your config/ directory every 2 seconds and hot-patches changes in memory with zero restart whenever you click Save (not Save & Restart) in Mainsail or Fluidd. Works on both mainline Klipper and Kalico, on any printer (Creality K1/K1 Max SimpleAF and standard Pi/Debian).

Also includes Power-Loss Recovery (PLR) (plr_state.py + plr_build.py) with automatic +3.0 mm G28 X Y homing lift compensation and boot-time persistence so Klipper/SimpleAF updates don't wipe your custom extras.

## What Hot-Patches Live (Zero Restart)
- Existing [gcode_macro ...]: swaps compiled gcode template and variable_* values.
- Brand-new [gcode_macro ...]: instantiates GCodeMacro and registers the command on the fly.
- [probe_eddy_ng btt_eddy] (eddyng.cfg): patches eddy.params live (tap_start_z, tap_target_z, home_trigger_height).
- [bed_mesh]: horizontal_move_z, speed, fade_start, fade_end, fade_target.
- [printer]: max_velocity, max_accel, square_corner_velocity (via SET_VELOCITY_LIMIT).
- [input_shaper]: shaper_freq_x/y, shaper_type_x/y, damping_ratio_x/y (via SET_INPUT_SHAPER).
- Other Klipper objects: numeric and boolean attributes already on the live Python object.

## Files Included
- live_macros.py -> /usr/data/klipper/klippy/extras/live_macros.py (Hot-reloads macros, eddyng.cfg, and live Klipper objects with zero restart.)
- plr_state.py -> /usr/data/klipper/klippy/extras/plr_state.py (Tracks print state to JSON while ignoring plr_resume.gcode.)
- plr_build.py -> /usr/data/printer_data/config/plr_build.py (Builds plr_resume.gcode with SET_KINEMATIC_POSITION Z={z + 3.0} after G28 X Y.)

## Quick Install
tar -xzf live_macros_share.tar.gz
cd live_macros_release
chmod +x install.sh uninstall.sh
./install.sh

## All-in-One Manual Install (K1 / SimpleAF — Live Macros + PLR + Update Persistence)
cp -v live_macros.py plr_state.py /usr/data/klipper/klippy/extras/
cp -v plr_build.py /usr/data/printer_data/config/
printf "\n[live_macros]\ndirectory: /usr/data/printer_data/config\npoll_interval: 2.0\n" >> /usr/data/printer_data/config/printer.cfg
mkdir -p /usr/data/printer_data/config/config_backups
cp -v /usr/data/printer_data/config/plr_build.py /usr/data/klipper/klippy/extras/plr_state.py /usr/data/klipper/klippy/extras/live_macros.py /usr/data/printer_data/config/config_backups/
cat << 'EOF' > /etc/init.d/S54restore_custom_extras
#!/bin/sh
BACKUP_DIR="/usr/data/printer_data/config/config_backups"
EXTRAS_DIR="/usr/data/klipper/klippy/extras"
for f in plr_state.py live_macros.py; do
    if [ -f "$BACKUP_DIR/$f" ]; then
        if [ ! -f "$EXTRAS_DIR/$f" ] || ! cmp -s "$BACKUP_DIR/$f" "$EXTRAS_DIR/$f"; then
            cp -f "$BACKUP_DIR/$f" "$EXTRAS_DIR/$f"
            logger -t restore_custom_extras "Restored $f from backup"
        fi
    fi
done
EOF
chmod +x /etc/init.d/S54restore_custom_extras
/etc/init.d/S54restore_custom_extras
/etc/init.d/S55klipper_service restart

## Manual Install (Raspberry Pi / Debian)
cp live_macros.py ~/klipper/klippy/extras/live_macros.py
printf "\n[live_macros]\ndirectory: %s/printer_data/config\npoll_interval: 2.0\n" "$HOME" >> ~/printer_data/config/printer.cfg
sudo systemctl restart klipper

## Power-Loss Recovery (PLR) Setup & Usage
How It Works:
- plr_state.py continuously records Z height, temperatures, and print progress while ignoring plr_resume.gcode so a resume never overwrites the saved state.
- plr_build.py generates plr_resume
