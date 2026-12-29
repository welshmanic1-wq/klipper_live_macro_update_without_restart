import os
import ast
import configparser

class DummyCfg:
    def __init__(self, section_name, options, printer):
        self._name = section_name
        self._opts = dict(options)
        self._printer = printer

    def get_name(self):
        return self._name

    def get_printer(self):
        return self._printer

    def get_prefix_options(self, prefix):
        return [k for k in self._opts if k.startswith(prefix)]

    def get(self, option, default=None):
        return self._opts.get(option, default)

    def getint(self, option, default=None, minval=None, maxval=None):
        val = self._opts.get(option)
        return default if val is None else int(val)

    def getfloat(self, option, default=None, minval=None, maxval=None, above=None, below=None):
        val = self._opts.get(option)
        return default if val is None else float(val)

    def getboolean(self, option, default=None):
        val = self._opts.get(option)
        if val is None:
            return default
        return str(val).strip().lower() in ('1', 'true', 'yes', 'on')

    def getscript(self, option, default=None):
        val = self._opts.get(option, default)
        if isinstance(val, tuple) and len(val) == 2:
            return val
        return ('gcode', val)


def _hot_reload_full_printer_cfg(printer, cp, reloaded):
    gcode = printer.lookup_object('gcode', None)
    toolhead = printer.lookup_object('toolhead', None)
    kin = toolhead.get_kinematics() if toolhead else None
    rails = {r.get_name(): r for r in getattr(kin, 'rails', [])} if kin else {}

    for sec in cp.sections():
        try:
            # [stepper_x], [stepper_y], [stepper_z], etc.
            if sec.startswith('stepper_') and sec in rails:
                rail = rails[sec]
                changed = []
                for opt in ('homing_speed', 'homing_retract_dist', 'position_min', 'position_max', 'position_endstop'):
                    if cp.has_option(sec, opt) and hasattr(rail, opt):
                        val = cp.getfloat(sec, opt)
                        if getattr(rail, opt) != val:
                            setattr(rail, opt, val)
                            changed.append(f"{opt}={val}")
                if changed:
                    reloaded.append(f"{sec}({', '.join(changed)})")

            # [tmc2209 ...]
            elif sec.startswith('tmc2209 '):
                st_name = sec.split(None, 1)[1].strip()
                tmc_obj = printer.lookup_object(sec, None)
                if tmc_obj is None:
                    continue
                changed = []
                if cp.has_option(sec, 'run_current') and gcode:
                    rc = cp.getfloat(sec, 'run_current')
                    hc_opt = f" HOLDCURRENT={cp.getfloat(sec, 'hold_current')}" if cp.has_option(sec, 'hold_current') else ""
                    gcode.run_script_from_command(f"SET_TMC_CURRENT STEPPER={st_name} CURRENT={rc}{hc_opt}")
                    changed.append(f"run={rc}")
                if cp.has_option(sec, 'home_current') and hasattr(tmc_obj, 'home_current'):
                    hc = cp.getfloat(sec, 'home_current')
                    if tmc_obj.home_current != hc:
                        tmc_obj.home_current = hc
                        changed.append(f"home={hc}")
                if cp.has_option(sec, 'driver_SGTHRS') and gcode:
                    sg = cp.getint(sec, 'driver_SGTHRS')
                    gcode.run_script_from_command(f"SET_TMC_FIELD STEPPER={st_name} FIELD=sgthrs VALUE={sg}")
                    changed.append(f"sgthrs={sg}")
                if changed:
                    reloaded.append(f"tmc:{st_name}({', '.join(changed)})")

            # [autotune_tmc ...]
            elif sec.startswith('autotune_tmc '):
                st_name = sec.split(None, 1)[1].strip()
                at_obj = printer.lookup_object(sec, None)
                if at_obj is not None and cp.has_option(sec, 'sg4_thrs') and gcode:
                    sg4 = cp.getint(sec, 'sg4_thrs')
                    if hasattr(at_obj, 'sg4_thrs'):
                        at_obj.sg4_thrs = sg4
                    gcode.run_script_from_command(f"SET_TMC_FIELD STEPPER={st_name} FIELD=sgthrs VALUE={sg4}")
                    reloaded.append(f"autotune:{st_name}(sg4_thrs={sg4})")

            # [firmware_retraction]
            elif sec == 'firmware_retraction' and gcode:
                args = []
                for opt, param in (
                    ('retract_length', 'RETRACT_LENGTH'),
                    ('retract_speed', 'RETRACT_SPEED'),
                    ('unretract_extra_length', 'UNRETRACT_EXTRA_LENGTH'),
                    ('unretract_speed', 'UNRETRACT_SPEED'),
                ):
                    if cp.has_option(sec, opt):
                        args.append(f"{param}={cp.getfloat(sec, opt)}")
                if args:
                    gcode.run_script_from_command("SET_RETRACTION " + " ".join(args))
                    reloaded.append("firmware_retraction")

            # [extruder] live pressure advance
            elif sec == 'extruder' and gcode:
                args = []
                if cp.has_option(sec, 'pressure_advance'):
                    args.append(f"ADVANCE={cp.getfloat(sec, 'pressure_advance')}")
                if cp.has_option(sec, 'pressure_advance_smooth_time'):
                    args.append(f"SMOOTH_TIME={cp.getfloat(sec, 'pressure_advance_smooth_time')}")
                if args:
                    gcode.run_script_from_command("SET_PRESSURE_ADVANCE " + " ".join(args))
                    reloaded.append("extruder(pa)")

            # [homing_override] gcode template
            elif sec == 'homing_override' and cp.has_option(sec, 'gcode'):
                ho = printer.lookup_object('homing_override', None)
                gm = printer.lookup_object('gcode_macro', None)
                if ho is not None and gm is not None and hasattr(ho, 'template'):
                    raw = cp.get(sec, 'gcode', raw=True)
                    ho.template = gm.load_template(raw)
                    reloaded.append("homing_override")
        except Exception:
            pass


class LiveMacros:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode_macro = self.printer.load_object(config, 'gcode_macro')
        self.watch_dir = config.get('directory', '/usr/data/printer_data/config')
        self.interval = config.getfloat('poll_interval', 2.0, minval=0.5)
        self._skip_dirs = {'config_backup', '.git', '__pycache__'}
        self._mtimes = {}
        self._timer = None

        self.gcode.register_command(
            'RELOAD_MACROS',
            self.cmd_RELOAD_MACROS,
            desc='Hot-patch macros and live-tunable config sections without restarting'
        )
        self.printer.register_event_handler('klippy:ready', self._handle_ready)

    def _handle_ready(self):
        self._mtimes = self._scan_mtimes()
        self._timer = self.reactor.register_timer(
            self._poll_event, self.reactor.monotonic() + self.interval
        )

    def _scan_mtimes(self):
        mtimes = {}
        for root, dirs, files in os.walk(self.watch_dir):
            dirs[:] = [
                d for d in dirs
                if not d.startswith('.') and not d.startswith('config_backup') and d not in self._skip_dirs
            ]
            for fname in files:
                if fname.endswith('.cfg'):
                    fpath = os.path.join(root, fname)
                    try:
                        mtimes[fpath] = os.path.getmtime(fpath)
                    except OSError:
                        pass
        return mtimes

    def _poll_event(self, eventtime):
        current = self._scan_mtimes()
        changed = [p for p, mt in current.items() if self._mtimes.get(p) != mt]
        self._mtimes = current

        if changed:
            msg = self._reload_files(changed)
            if msg:
                self.gcode.respond_info("[live_macros] " + msg)

        return eventtime + self.interval

    def _patch_eddy_ng(self, parser, section):
        eddy = self.printer.objects.get(section)
        if eddy is None:
            return []
        patched = []
        float_opts = (
            'tap_start_z', 'tap_target_z', 'home_trigger_height',
            'tap_speed', 'tap_samples_stddev', 'tap_threshold'
        )
        int_opts = ('tap_samples', 'tap_max_samples')
        bool_opts = ('tap_use_median', 'write_tap_plot')
        params = getattr(eddy, 'params', None)

        def _apply(opt, val):
            applied = False
            if params is not None and hasattr(params, opt):
                setattr(params, opt, val)
                applied = True
            elif hasattr(eddy, opt):
                setattr(eddy, opt, val)
                applied = True
            if applied:
                patched.append(f"{opt}={val}")
                if opt == 'home_trigger_height':
                    endstop = getattr(eddy, '_endstop', None) or getattr(eddy, 'endstop', None)
                    if endstop is not None and hasattr(endstop, '_home_trigger_height'):
                        endstop._home_trigger_height = val
                    scanner = getattr(eddy, '_scanner', None) or getattr(eddy, 'scan', None)
                    if scanner is not None and hasattr(scanner, '_scan_z'):
                        scanner._scan_z = val

        for opt in float_opts:
            if parser.has_option(section, opt):
                _apply(opt, parser.getfloat(section, opt))
        for opt in int_opts:
            if parser.has_option(section, opt):
                _apply(opt, parser.getint(section, opt))
        for opt in bool_opts:
            if parser.has_option(section, opt):
                _apply(opt, parser.getboolean(section, opt))
        return patched

    def _patch_bed_mesh(self, parser, section):
        bm = self.printer.objects.get('bed_mesh')
        bmc = getattr(bm, 'bmc', None) if bm else None
        if bmc is None:
            return []
        patched = []
        for opt in ('horizontal_move_z', 'speed'):
            if parser.has_option(section, opt):
                val = float(parser.get(section, opt))
                setattr(bmc, opt, val)
                if hasattr(bmc, 'probe_helper') and hasattr(bmc.probe_helper, opt):
                    setattr(bmc.probe_helper, opt, val)
                patched.append(f"{opt}={val}")
        for opt in ('fade_start', 'fade_end', 'fade_target'):
            if parser.has_option(section, opt) and hasattr(bm, opt):
                val = float(parser.get(section, opt))
                setattr(bm, opt, val)
                patched.append(f"{opt}={val}")
        return patched

    def _patch_printer(self, parser, section):
        th = self.printer.objects.get('toolhead')
        if th is None:
            return []
        patched = []
        vel = parser.get(section, 'max_velocity', fallback=None)
        acc = parser.get(section, 'max_accel', fallback=None)
        scv = parser.get(section, 'square_corner_velocity', fallback=None)
        parts = []
        if vel is not None:
            parts.append(f"VELOCITY={float(vel)}")
            patched.append(f"max_velocity={vel}")
        if acc is not None:
            parts.append(f"ACCEL={float(acc)}")
            patched.append(f"max_accel={acc}")
        if scv is not None:
            parts.append(f"SQUARE_CORNER_VELOCITY={float(scv)}")
            patched.append(f"scv={scv}")
        if parts:
            self.gcode.run_script_from_command("SET_VELOCITY_LIMIT " + " ".join(parts))
        return patched

    def _patch_input_shaper(self, parser, section):
        if 'input_shaper' not in self.printer.objects:
            return []
        parts = []
        patched = []
        for opt, arg in (
            ('shaper_freq_x', 'SHAPER_FREQ_X'),
            ('shaper_freq_y', 'SHAPER_FREQ_Y'),
            ('shaper_type_x', 'SHAPER_TYPE_X'),
            ('shaper_type_y', 'SHAPER_TYPE_Y'),
            ('damping_ratio_x', 'DAMPING_RATIO_X'),
            ('damping_ratio_y', 'DAMPING_RATIO_Y'),
        ):
            if parser.has_option(section, opt):
                val = parser.get(section, opt).strip()
                parts.append(f"{arg}={val}")
                patched.append(f"{opt}={val}")
        if parts:
            self.gcode.run_script_from_command("SET_INPUT_SHAPER " + " ".join(parts))
        return patched

    def _patch_generic_object(self, parser, section):
        obj = self.printer.objects.get(section)
        if obj is None:
            return []
        patched = []
        for opt, val in parser.items(section):
            if hasattr(obj, opt):
                cur = getattr(obj, opt)
                if isinstance(cur, bool):
                    new_val = val.strip().lower() in ('1', 'true', 'yes', 'on')
                elif isinstance(cur, int):
                    try:
                        new_val = int(val)
                    except ValueError:
                        continue
                elif isinstance(cur, float):
                    try:
                        new_val = float(val)
                    except ValueError:
                        continue
                else:
                    continue
                if cur != new_val:
                    setattr(obj, opt, new_val)
                    patched.append(f"{opt}={new_val}")
        return patched

    def _reload_files(self, file_paths):
        reloaded = []
        created = []
        errors = []

        for fpath in sorted(file_paths):
            fname = os.path.relpath(fpath, self.watch_dir)
            parser = configparser.RawConfigParser(interpolation=None)
            try:
                parser.read(fpath)
            except Exception as e:
                errors.append(f"{fname}: {e}")
                continue

            for section in parser.sections():
                try:
                    if section == 'bed_mesh':
                        p = self._patch_bed_mesh(parser, section)
                        if p:
                            reloaded.append("bed_mesh(" + ", ".join(p) + ")")
                    elif section.startswith('probe_eddy_ng'):
                        p = self._patch_eddy_ng(parser, section)
                        if p:
                            reloaded.append(section + "(" + ", ".join(p) + ")")
                        continue
                    if section == 'printer':
                        p = self._patch_printer(parser, section)
                        if p:
                            reloaded.append("printer(" + ", ".join(p) + ")")
                        continue
                    if section == 'input_shaper':
                        p = self._patch_input_shaper(parser, section)
                        if p:
                            reloaded.append("input_shaper(" + ", ".join(p) + ")")
                        continue
                    if not section.startswith('gcode_macro '):
                        p = self._patch_generic_object(parser, section)
                        if p:
                            reloaded.append(f"{section}(" + ", ".join(p) + ")")
                        continue

                    macro_name = section[len('gcode_macro '):].strip()
                    obj_name = f"gcode_macro {macro_name}"
                    opts = dict(parser.items(section))
                    existing = self.printer.objects.get(obj_name)

                    if existing is None:
                        from extras.gcode_macro import GCodeMacro
                        dummy = DummyCfg(obj_name, opts, self.printer)
                        new_macro = GCodeMacro(dummy)
                        self.printer.objects[obj_name] = new_macro
                        created.append(macro_name)
                        continue

                    changed_this = False
                    if 'gcode' in opts and hasattr(existing, 'template'):
                        dummy = DummyCfg(obj_name, opts, self.printer)
                        existing.template = self.gcode_macro.load_template(dummy, 'gcode')
                        changed_this = True

                    if hasattr(existing, 'variables'):
                        for opt, val in opts.items():
                            if opt.startswith('variable_'):
                                var_name = opt[len('variable_'):]
                                try:
                                    existing.variables[var_name] = ast.literal_eval(val)
                                except Exception:
                                    existing.variables[var_name] = val
                                changed_this = True

                    if changed_this:
                        reloaded.append(macro_name)
                except Exception as e:
                    errors.append(f"{section}: {e}")

        try:
            import configparser as _cp_mod
            _full_cp = _cp_mod.ConfigParser(interpolation=None, inline_comment_prefixes=('#', ';'))
            _full_cp.read('/usr/data/printer_data/config/printer.cfg')
            _hot_reload_full_printer_cfg(self.printer, _full_cp, reloaded)
        except Exception as e:
            errors.append(f"full_cfg: {e}")

        parts = []
        if reloaded:
            parts.append("Hot-reloaded: " + ", ".join(reloaded))
        if created:
            parts.append("New macro (live, no restart): " + ", ".join(created))
        if errors:
            parts.append("Errors: " + " | ".join(errors))
        return "\n".join(parts)

    def cmd_RELOAD_MACROS(self, gcmd):
        files = sorted(self._scan_mtimes().keys())
        self._mtimes = self._scan_mtimes()
        if not files:
            gcmd.respond_info("No .cfg files found in " + self.watch_dir)
            return
        msg = self._reload_files(files)
        gcmd.respond_info(msg if msg else "Nothing to reload.")

def load_config(config):
    return LiveMacros(config)
