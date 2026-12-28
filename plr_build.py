#!/usr/bin/env python3
import json, os, sys

STATE_FILE = "/usr/data/printer_data/config/plr_state.json"
GCODES_DIR = "/usr/data/printer_data/gcodes"
OUT_FILE = os.path.join(GCODES_DIR, "plr_resume.gcode")

if not os.path.exists(STATE_FILE):
    print("PLR_ERROR: No plr_state.json found")
    sys.exit(1)

with open(STATE_FILE) as f:
    st = json.load(f)

src = os.path.join(GCODES_DIR, st["filename"])
if not os.path.exists(src):
    print(f"PLR_ERROR: Source gcode not found: {src}")
    sys.exit(1)

with open(src, "r", errors="ignore") as f:
    f.seek(st["file_position"])
    remainder = f.read()

header = [
    "; --- PLR AUTO-GENERATED RESUME ---",
    f"M140 S{st['bed_temp']}",
    f"M104 S{st['extruder_temp']}",
    f"M190 S{st['bed_temp']}",
    f"M109 S{st['extruder_temp']}",
    "G28 X Y",
    f"SET_KINEMATIC_POSITION Z={round(st['z'] + 3.0, 3)}",  # compensate for 3mm G28 XY lift
    "G92 E0",
    f"G1 X{st['x']} Y{st['y']} F9000",
    "G90",
    f"G1 Z{st['z']} F600",
    "M83",
    "; --- RESUMING STREAM ---",
]

with open(OUT_FILE, "w") as f:
    f.write("\n".join(header) + "\n" + remainder)

print(f"PLR_BUILT: plr_resume.gcode (Z={st['z']}, byte={st['file_position']})")
