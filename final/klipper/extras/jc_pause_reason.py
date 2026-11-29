"""Optional Klipper integration for actual pause transitions and runout events.

Copy to Klipper's klippy/extras, include panel_pause_reason.cfg and enable
[jc_pause_reason]. Existing command handlers and sensor protections are retained.
"""
import logging


SOURCES = ('unknown', 'sensor', 'gcode', 'web', 'screen', 'ai')
REASONS = ('manual', 'filament_runout', 'filament_motion', 'filament_change',
           'gcode', 'ai_detection', 'timelapse', 'unknown')


class JCPauseReason:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.installed = False
        self.sensor_context = None
        self.sensor_hooks = 0
        self.printer.register_event_handler('klippy:ready', self._ready)

    def _paused(self):
        return bool(self.pause_resume.get_status(self.printer.get_reactor().monotonic())['is_paused'])

    def _store(self, event):
        # Same copy-on-write variable storage used by SET_GCODE_VARIABLE.
        variables = dict(self.macro.variables)
        variables['event'] = event
        self.macro.variables = variables

    def _report(self, source, reason, detail=''):
        try:
            if not self._paused():
                return
            filename = self.stats.get_status(self.printer.get_reactor().monotonic()).get('filename', '')
            if not filename:
                return
            previous = self.macro.variables.get('event', {})
            sequence = int(previous.get('sequence', 0)) + 1
            self._store(dict(active=True, sequence=sequence, source=source,
                             filename=filename, reason=reason, detail=str(detail)[:47]))
        except Exception:
            # Diagnostics must not mask a printer command or weaken a sensor.
            logging.exception('jc_pause_reason: could not publish pause cause')

    def _clear(self):
        try:
            if not self._paused():
                previous = self.macro.variables.get('event', {})
                self._store(dict(active=False, sequence=int(previous.get('sequence', 0)),
                                 source='unknown', filename='', reason='', detail=''))
        except Exception:
            logging.exception('jc_pause_reason: could not clear pause cause')

    def _pause(self, original, gcmd):
        was_paused = self._paused()
        source = str(gcmd.get('SOURCE', 'unknown')).lower()
        source = source if source in SOURCES else 'unknown'
        reason = str(gcmd.get('REASON', 'manual')).lower()
        reason = reason if reason in REASONS else 'unknown'
        detail = gcmd.get('DETAIL', '')
        if self.sensor_context is not None:
            source, reason, detail = self.sensor_context
        elif source == 'unknown' and self.sd is not None and getattr(self.sd, 'cmd_from_sd', False) is True:
            source, reason = 'gcode', 'gcode'
        try:
            return original(gcmd)
        finally:
            if not was_paused:
                self._report(source, reason, detail)

    def _runout(self, original, helper, name, reason, eventtime):
        was_paused = self._paused()
        previous = self.sensor_context
        automatic = getattr(helper, 'runout_pause', False) is True
        if automatic and not was_paused and previous is None:
            self.sensor_context = ('sensor', reason, name)
        try:
            return original(eventtime)
        finally:
            if automatic and not was_paused:
                self._report('sensor', reason, name)
            self.sensor_context = previous

    def _wrap_command(self, name, pause=False):
        original = self.gcode.register_command(name, None)
        if original is None:
            return
        if pause:
            def handler(gcmd):
                return self._pause(original, gcmd)
        else:
            def handler(gcmd):
                try:
                    return original(gcmd)
                finally:
                    self._clear()
        self.gcode.register_command(name, handler)

    def _ready(self):
        if self.installed:
            return
        self.gcode = self.printer.lookup_object('gcode')
        self.pause_resume = self.printer.lookup_object('pause_resume', None)
        self.stats = self.printer.lookup_object('print_stats', None)
        self.sd = self.printer.lookup_object('virtual_sdcard', None)
        self.macro = self.printer.lookup_object('gcode_macro _JC_PAUSE_REASON', None)
        if self.pause_resume is None or self.stats is None or not isinstance(getattr(self.macro, 'variables', None), dict):
            logging.warning('jc_pause_reason: include panel_pause_reason.cfg and configure pause_resume/virtual_sdcard')
            return
        self._wrap_command('PAUSE', pause=True)
        for name in ('RESUME', 'CANCEL_PRINT', 'CLEAR_PAUSE', 'SDCARD_RESET_FILE', 'SDCARD_PRINT_FILE'):
            self._wrap_command(name)
        for name, obj in self.printer.lookup_objects():
            if not name.startswith(('filament_switch_sensor ', 'filament_motion_sensor ')):
                continue
            helper = getattr(obj, 'runout_helper', None)
            original = getattr(helper, '_runout_event_handler', None)
            if not callable(original):
                logging.warning('jc_pause_reason: unsupported sensor callback for %s', name)
                continue
            reason = 'filament_motion' if name.startswith('filament_motion_sensor ') else 'filament_runout'
            def handler(eventtime, original=original, helper=helper, name=name, reason=reason):
                return self._runout(original, helper, name, reason, eventtime)
            helper._runout_event_handler = handler
            self.sensor_hooks += 1
        self.installed = True
        self._clear()
        logging.info('jc_pause_reason: active, sensor_hooks=%d', self.sensor_hooks)

    def get_status(self, eventtime):
        return dict(active=self.installed, sensor_hooks=self.sensor_hooks)


def load_config(config):
    return JCPauseReason(config)
