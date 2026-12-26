# klipper_live_macro_update_without_restart
this live updates changes to macros, without the need for restarting klipper, making config changes/experimentation with new variables quicker, without the need for a klipper restart 


# Klipper / Kalico Live Macros & Config Hot-Patcher

Watches your config/ directory every 2 seconds and hot-patches changes in memory with zero restart whenever you click Save (not Save & Restart) in Mainsail or Fluidd.
Works on both mainline Klipper and Kalico, on any printer (Creality K1/K1 Max SimpleAF and standard Pi/Debian).

## What Hot-Patches Live (Zero Restart)
- Existing [gcode_macro ...]: swaps compiled gcode template and variable_* values.
- Brand-new [gcode_macro ...]: instantiates GCodeMacro and registers the command on the fly.
- [bed_mesh]: horizontal_move_z, speed, fade_start, fade_end, fade_target.
- [printer]: max_velocity, max_accel, square_corner_velocity (via SET_VELOCITY_LIMIT).
- [input_shaper]: shaper_freq_x/y, shaper_type_x/y, damping_ratio_x/y (via SET_INPUT_SHAPER).
- Other Klipper objects: numeric and boolean attributes already on the live Python object.

## Quick Install
tar -xzf live_macros_share.tar.gz
cd live_macros_release
chmod +x install.sh uninstall.sh
./install.sh

## Manual Install (K1 / SimpleAF)
cp live_macros.py /usr/data/klipper/klippy/extras/live_macros.py
printf "\n[live_macros]\ndirectory: /usr/data/printer_data/config\npoll_interval: 2.0\n" >> /usr/data/printer_data/config/printer.cfg
/etc/init.d/S55klipper_service restart

## Manual Install (Raspberry Pi / Debian)
cp live_macros.py ~/klipper/klippy/extras/live_macros.py
printf "\n[live_macros]\ndirectory: %s/printer_data/config\npoll_interval: 2.0\n" "$HOME" >> ~/printer_data/config/printer.cfg
sudo systemctl restart klipper

## Uninstall
cd live_macros_release
./uninstall.sh
