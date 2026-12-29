# Lightweight Power-Loss Recovery state tracker for Klipper/Kalico
import json, os, time, logging

STATE_FILE = "/usr/data/printer_data/config/plr_state.json"

class PlrState:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.interval = config.getfloat('save_interval', 0.25, minval=0.1)
        self.last_z = -1.0
        self.timer = None

        self.gcode.register_command('PLR_SAVE_STATE', self.cmd_SAVE, desc="Save current PLR state")
        self.gcode.register_command('PLR_CLEAR', self.cmd_CLEAR, desc="Clear saved PLR state")
        self.gcode.register_command('PLR_STATUS', self.cmd_STATUS, desc="Show saved PLR state")
        self.printer.register_event_handler("klippy:ready", self._on_ready)
        self.printer.register_event_handler("klippy:shutdown", self._on_shutdown)

    def _on_ready(self):
        self.timer = self.reactor.register_timer(self._tick, self.reactor.monotonic() + self.interval)

    def _on_shutdown(self):
        if self.timer is not None:
            self.reactor.unregister_timer(self.timer)
            self.timer = None

    def _write_state(self, force=False):
        try:
            ps = self.printer.lookup_object('print_stats', None)
            vsd = self.printer.lookup_object('virtual_sdcard', None)
            gm = self.printer.lookup_object('gcode_move', None)
            pheaters = self.printer.lookup_object('heaters', None)
            if not (ps and vsd and gm and pheaters):
                return
            st = ps.get_status(self.reactor.monotonic())
            if st.get('state') != 'printing':
                return
            pos = gm.get_status(self.reactor.monotonic())['gcode_position']
            z = round(float(pos[2]), 3)
            # Track file_position continuously (skip only if byte offset hasn't moved)
            cur_pos = int(vsd.file_position)
            if not force and cur_pos == getattr(self, 'last_file_pos', -1):
                return
            self.last_file_pos = cur_pos
            self.last_z = z
            ext = pheaters.lookup_heater('extruder').get_status(self.reactor.monotonic())
            bed = pheaters.lookup_heater('heater_bed').get_status(self.reactor.monotonic())
            data = {
                "filename": st.get('filename', ''),
                "file_position": int(vsd.file_position),
                "x": round(float(pos[0]), 3),
                "y": round(float(pos[1]), 3),
                "z": z,
                "e": round(float(pos[3]), 3),
                "extruder_temp": round(float(ext.get('target', 0)), 1),
                "bed_temp": round(float(bed.get('target', 0)), 1),
                "timestamp": time.time(),
            }
            tmp = STATE_FILE + ".tmp"
            with open(tmp, "w") as f:
                json.dump(data, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, STATE_FILE)
        except Exception as e:
            logging.exception("PLR write error: %s", e)

    def _tick(self, eventtime):
        self._write_state(force=False)
        return eventtime + self.interval

    def cmd_SAVE(self, gcmd):
        self._write_state(force=True)
        gcmd.respond_info("PLR: State saved.")

    def cmd_CLEAR(self, gcmd):
        if os.path.exists(STATE_FILE):
            os.remove(STATE_FILE)
        self.last_z = -1.0
        gcmd.respond_info("PLR: State cleared.")

    def cmd_STATUS(self, gcmd):
        if not os.path.exists(STATE_FILE):
            gcmd.respond_info("PLR: No recovery state found.")
            return
        with open(STATE_FILE) as f:
            d = json.load(f)
        gcmd.respond_info(
            "PLR READY: %s | Z=%.3f | pos=%d | bed=%.0fC | noz=%.0fC"
            % (d['filename'], d['z'], d['file_position'], d['bed_temp'], d['extruder_temp'])
        )

    def get_status(self, eventtime):
        if not os.path.exists(STATE_FILE):
            return {"has_state": False, "filename": "", "z": 0.0, "bed_temp": 0.0, "extruder_temp": 0.0}
        try:
            with open(STATE_FILE) as f:
                d = json.load(f)
            return {
                "has_state": True,
                "filename": d.get("filename", ""),
                "z": round(float(d.get("z", 0.0)), 3),
                "bed_temp": round(float(d.get("bed_temp", 0.0)), 1),
                "extruder_temp": round(float(d.get("extruder_temp", 0.0)), 1),
            }
        except Exception:
            return {"has_state": False, "filename": "", "z": 0.0, "bed_temp": 0.0, "extruder_temp": 0.0}

def load_config(config):
    return PlrState(config)
