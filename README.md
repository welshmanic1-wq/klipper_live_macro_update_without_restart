# Klipper / Kalico Live Macros & Config Hot-Patcher (((( USE AT OWN RISK ))))

Watches your `config/` directory every 2 seconds and hot-patches changes in memory with zero restart whenever you click **Save** (not Save & Restart) in Mainsail or Fluidd.
Works on both mainline Klipper and Kalico, on any printer (Creality K1/K1 Max SimpleAF and standard Pi/Debian).

## What Hot-Patches Live (Zero Restart)

- Existing `[gcode_macro ...]`: swaps compiled gcode template and `variable_*` values.
- Brand-new `[gcode_macro ...]`: instantiates `GCodeMacro` and registers the command on the fly.
- `[bed_mesh]`: `horizontal_move_z`, `speed`, `fade_start`, `fade_end`, `fade_target`.
- `[printer]`: `max_velocity`, `max_accel`, `square_corner_velocity` (via `SET_VELOCITY_LIMIT`).
- `[input_shaper]`: `shaper_freq_x/y`, `shaper_type_x/y`, `damping_ratio_x/y` (via `SET_INPUT_SHAPER`).
- Other Klipper objects: numeric and boolean attributes already on the live Python object.

## Included Bonus: K1 Power Suite (`k1_suite.py` & `k1_power_suite.cfg`)

Optional companion scripts and macros for config safety and live tuning:

- `CFG_SNAPSHOT` — Timestamped backup of all `.cfg` files before making changes.
- `CFG_ROLLBACK` — Restores the most recent `.cfg` snapshot.
- `CONFIG_DIFF` — Compares `printer.cfg` against your last snapshot and warns if any edited keys require a full Klipper restart.
- `LIVE_TMC_SET` — Adjusts TMC2209 `CURRENT` or `SGTHRS` on the fly with zero restart (e.g. `LIVE_TMC_SET STEPPER=stepper_x CURRENT=1.2 SGTHRS=95`).
- `ADAPTIVE_START` — Filament-aware pre-heat, heat-soak, and auxiliary fan setup (e.g. `ADAPTIVE_START MATERIAL=PC-ABS BED=105 EXTRUDER=270`).

## Install K1 Power Suite (K1 / SimpleAF)

```bash
mkdir -p /usr/data/printer_data/config/k1_suite/snapshots
cp k1_suite.py /usr/data/printer_data/config/k1_suite/k1_suite.py
chmod +x /usr/data/printer_data/config/k1_suite/k1_suite.py
cp k1_power_suite.cfg /usr/data/printer_data/config/k1_power_suite.cfg
grep -q "k1_power_suite.cfg" /usr/data/printer_data/config/printer.cfg || sed -i '1i [include k1_power_suite.cfg]' /usr/data/printer_data/config/printer.cfg
/etc/init.d/S55klipper_service restart
```

## Quick Install

```bash
tar -xzf live_macros_share.tar.gz
cd live_macros_release
chmod +x install.sh uninstall.sh
./install.sh
```

## Manual Install (K1 / SimpleAF)

```bash
cp live_macros.py /usr/data/klipper/klippy/extras/live_macros.py
printf "\n[live_macros]\ndirectory: /usr/data/printer_data/config\npoll_interval: 2.0\n" >> /usr/data/printer_data/config/printer.cfg
/etc/init.d/S55klipper_service restart
```

## Manual Install (Raspberry Pi / Debian)

```bash
cp live_macros.py ~/klipper/klippy/extras/live_macros.py
printf "\n[live_macros]\ndirectory: %s/printer_data/config\npoll_interval: 2.0\n" "$HOME" >> ~/printer_data/config/printer.cfg
sudo systemctl restart klipper
```

## Uninstall

```bash
cd live_macros_release
./uninstall.sh
```
