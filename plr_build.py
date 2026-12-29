#!/usr/bin/env python3
import json, os, sys, urllib.request, urllib.error

STATE_FILE = "/usr/data/printer_data/config/plr_state.json"
GCODES_DIR = "/usr/data/printer_data/gcodes"
LAST_RESUME_FILE = "/usr/data/printer_data/config/plr_last_resume.txt"
MOONRAKER_START_URL = "http://127.0.0.1:7125/printer/print/start"

if not os.path.exists(STATE_FILE):
    print("PLR_ERROR: No plr_state.json found")
    sys.exit(1)

with open(STATE_FILE) as f:
    st = json.load(f)

src = os.path.join(GCODES_DIR, st["filename"])
if not os.path.exists(src):
    print(f"PLR_ERROR: Source gcode not found: {src}")
    sys.exit(1)

base, ext = os.path.splitext(st["filename"])
if base.endswith("_PLR_RESUME"):
    resume_name = f"{base}_2{ext or '.gcode'}"
else:
    resume_name = f"{base}_PLR_RESUME{ext or '.gcode'}"
out_file = os.path.join(GCODES_DIR, resume_name)

# Scan prefix for EXCLUDE_OBJECT_DEFINE and active EXCLUDE_OBJECT_START
exclude_defines = []
active_obj = None
with open(src, "r", errors="ignore") as f:
    prefix = f.read(st["file_position"])
    # Skip any partial line at the exact byte offset so we start on a clean G-code line
    if prefix and not prefix.endswith("\n"):
        f.readline()
    remainder = f.read()

total_layers = None
current_layer = None
last_m73_r = None
est_time = None
layer_changes = 0
last_m106 = None
last_m220 = None
last_pa = None
last_smooth_time = None
for line in prefix.splitlines():
    s = line.strip()
    if s.startswith("EXCLUDE_OBJECT_DEFINE"):
        exclude_defines.append(s)
    elif s.startswith("EXCLUDE_OBJECT_START"):
        active_obj = s
    elif s.startswith("EXCLUDE_OBJECT_END"):
        active_obj = None
    elif s == ";LAYER_CHANGE":
        layer_changes += 1
    elif s.startswith("M106 ") or s == "M106":
        last_m106 = s
    elif s.startswith("M107"):
        last_m106 = "M107"
    elif s.startswith("M220 "):
        last_m220 = s
    elif s.startswith("SET_PRESSURE_ADVANCE"):
        code_part = s.split(";", 1)[0]
        for tok in code_part.split():
            if tok.startswith("ADVANCE="):
                last_pa = tok.split("=", 1)[1]
            elif tok.startswith("SMOOTH_TIME="):
                last_smooth_time = tok.split("=", 1)[1]
    elif s.startswith("SET_PRINT_STATS_INFO"):
        for tok in s.split():
            if tok.startswith("TOTAL_LAYER="):
                total_layers = tok.split("=", 1)[1]
            elif tok.startswith("CURRENT_LAYER="):
                current_layer = tok.split("=", 1)[1]
    elif s.startswith("M73 "):
        for tok in s.split():
            if tok.startswith("R"):
                last_m73_r = tok[1:]
    elif s.startswith("; total layer number:") or s.startswith("; total layers count ="):
        total_layers = total_layers or s.split(":", 1)[-1].split("=", 1)[-1].strip()
    elif s.startswith("; estimated printing time"):
        est_time = s

# Use exact saved print Z so Z-hops in remainder never shift the resume height
resume_z = round(float(st["z"]), 3)

header = [
    "; --- PLR AUTO-GENERATED RESUME ---",
]

if exclude_defines:
    header.extend(exclude_defines)

header.extend([
    f"M140 S{st['bed_temp']}",
    f"M104 S{st['extruder_temp']}",
    f"M190 S{st['bed_temp']}",
    f"M109 S{st['extruder_temp']}",
    "G28 X Y",
    f"SET_KINEMATIC_POSITION Z={round(resume_z + 3.0, 3)}",  # compensate for 3mm G28 XY lift
    "G92 E0",
    f"G1 X{st['x']} Y{st['y']} F9000",
    "G90",
    f"G1 Z{resume_z} F600",
    "M83",
])

if active_obj:
    header.append(active_obj)

if not current_layer and layer_changes > 0:
    current_layer = str(layer_changes)
if total_layers and current_layer:
    header.append(f"SET_PRINT_STATS_INFO TOTAL_LAYER={total_layers} CURRENT_LAYER={current_layer}")
elif total_layers:
    header.append(f"SET_PRINT_STATS_INFO TOTAL_LAYER={total_layers}")
elif current_layer:
    header.append(f"SET_PRINT_STATS_INFO CURRENT_LAYER={current_layer}")
if last_m73_r:
    header.append(f"M73 R{last_m73_r}")
if est_time:
    header.append(est_time)
# Restore fan speed (prefer live state if saved, else last gcode M106/M107)
if st.get("fan_speed") is not None:
    fan_val = int(round(float(st["fan_speed"]) * 255))
    header.append(f"M106 S{fan_val}" if fan_val > 0 else "M107")
elif last_m106:
    header.append(last_m106)

# Restore speed factor (prefer live state if saved, else last gcode M220)
if st.get("speed_factor") is not None:
    spd_pct = int(round(float(st["speed_factor"]) * 100))
    header.append(f"M220 S{spd_pct}")
elif last_m220:
    header.append(last_m220)

# Restore Pressure Advance & Smooth Time
if last_pa is not None or last_smooth_time is not None:
    pa_parts = ["SET_PRESSURE_ADVANCE"]
    if last_pa is not None:
        pa_parts.append(f"ADVANCE={last_pa}")
    if last_smooth_time is not None:
        pa_parts.append(f"SMOOTH_TIME={last_smooth_time}")
    header.append(" ".join(pa_parts))

header.append("; --- RESUMING STREAM ---")

# Inject live CURRENT_LAYER updates on every ;LAYER_CHANGE in remainder
next_layer = int(current_layer) if (current_layer and str(current_layer).isdigit()) else layer_changes
updated_lines = []
for line in remainder.splitlines():
    updated_lines.append(line)
    if line.strip() == ";LAYER_CHANGE":
        next_layer += 1
        updated_lines.append(f"SET_PRINT_STATS_INFO CURRENT_LAYER={next_layer}")
remainder = "\n".join(updated_lines)

# Auto-clean older PLR resume files so they never stack up
for fn in os.listdir(GCODES_DIR):
    if "_PLR_RESUME" in fn and fn.endswith(".gcode"):
        fp = os.path.join(GCODES_DIR, fn)
        if fp != out_file:
            try:
                os.remove(fp)
            except OSError:
                pass

with open(out_file, "w") as f:
    f.write("\n".join(header) + "\n" + remainder)

with open(LAST_RESUME_FILE, "w") as f:
    f.write(resume_name)

print(
    f"PLR_BUILT: {resume_name} (Z={st['z']}, byte={st['file_position']}, "
    f"defs={len(exclude_defines)}, active_obj={active_obj or 'None'})"
)


if "--no-start" in sys.argv:
    sys.exit(0)

payload = json.dumps({"filename": resume_name}).encode("utf-8")
req = urllib.request.Request(
    MOONRAKER_START_URL,
    data=payload,
    headers={"Content-Type": "application/json"},
    method="POST",
)
import socket
try:
    with urllib.request.urlopen(req, timeout=3) as resp:
        print(f"PLR_STARTED: {resume_name} (HTTP {resp.status})")
except (socket.timeout, TimeoutError):
    print(f"PLR_STARTED: {resume_name} (dispatched to Moonraker)")
except urllib.error.URLError as e:
    print(f"PLR_ERROR: Moonraker start failed: {e}")
    sys.exit(1)
