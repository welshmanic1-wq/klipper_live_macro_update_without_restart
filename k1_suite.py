#!/usr/bin/env python3
import os, sys, shutil, time, difflib, re

CFG_DIR = "/usr/data/printer_data/config"
SNAP_DIR = os.path.join(CFG_DIR, "k1_suite", "snapshots")
MAIN_CFG = os.path.join(CFG_DIR, "printer.cfg")

# Keys that strictly require a Klipper/firmware restart
RESTART_KEYS = (
    "pin", "step_pin", "dir_pin", "enable_pin", "uart_pin", "cs_pin",
    "rotation_distance", "microsteps", "full_steps_per_rotation",
    "max_z_velocity", "max_z_accel", "kinematics", "serial",
    "sensor_type", "sensor_pin", "heater_pin", "spi_bus"
)

def snapshot(label="manual"):
    ts = time.strftime("%Y%m%d_%H%M%S")
    dest = os.path.join(SNAP_DIR, f"{ts}_{label}")
    os.makedirs(dest, exist_ok=True)
    for f in os.listdir(CFG_DIR):
        if f.endswith(".cfg"):
            shutil.copy2(os.path.join(CFG_DIR, f), os.path.join(dest, f))
    print(f"SNAPSHOT_CREATED: {os.path.basename(dest)}")

def rollback():
    snaps = sorted([d for d in os.listdir(SNAP_DIR) if os.path.isdir(os.path.join(SNAP_DIR, d))])
    if not snaps:
        print("NO_SNAPSHOTS_FOUND")
        return
    latest = snaps[-1]
    src = os.path.join(SNAP_DIR, latest)
    for f in os.listdir(src):
        if f.endswith(".cfg"):
            shutil.copy2(os.path.join(src, f), os.path.join(CFG_DIR, f))
    print(f"ROLLED_BACK_TO: {latest} (Run RESTART if hardware keys changed)")

def config_diff():
    snaps = sorted([d for d in os.listdir(SNAP_DIR) if os.path.isdir(os.path.join(SNAP_DIR, d))])
    if not snaps:
        print("NO_BASELINE_SNAPSHOT: Run CFG_SNAPSHOT first.")
        return
    base_cfg = os.path.join(SNAP_DIR, snaps[-1], "printer.cfg")
    if not os.path.exists(base_cfg):
        print("BASELINE_MISSING_PRINTER_CFG")
        return
    with open(base_cfg) as f: old = f.readlines()
    with open(MAIN_CFG) as f: new = f.readlines()
    diff = list(difflib.unified_diff(old, new, lineterm=""))
    if not diff:
        print("CONFIG_DIFF: No changes since last snapshot.")
        return
    needs_restart = []
    for line in diff:
        if (line.startswith("+") or line.startswith("-")) and not (line.startswith("+++") or line.startswith("---")):
            key = line[1:].split(":")[0].strip().lower()
            if key in RESTART_KEYS:
                needs_restart.append(line.strip())
    if needs_restart:
        print("RESTART_REQUIRED: Hardware/kinematic keys changed:")
        for r in needs_restart[:10]:
            print(f"  {r}")
    else:
        print("HOT_PATCH_SAFE: Only macro/soft-tuning changes detected. No restart needed.")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "snapshot":
        snapshot(sys.argv[2] if len(sys.argv) > 2 else "manual")
    elif cmd == "rollback":
        rollback()
    elif cmd == "diff":
        config_diff()
    else:
        print("Usage: k1_suite.py [snapshot|rollback|diff]")
