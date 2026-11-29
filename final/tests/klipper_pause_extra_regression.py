"""Exercise the optional Klipper integration using original-handler stand-ins."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('jc_pause_reason', ROOT / 'klipper/extras/jc_pause_reason.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class Printer:
    def __init__(self):
        self.paused = False
        self.calls = []
        self.handlers = {'PAUSE': self.pause, 'RESUME': self.resume, 'CANCEL_PRINT': self.resume}
        self.macro = SimpleNamespace(variables={'event': dict(active=False, sequence=0)})
        self.sd = SimpleNamespace(cmd_from_sd=False)
        self.objects = {'gcode': self, 'pause_resume': SimpleNamespace(get_status=lambda t: {'is_paused': self.paused}),
                        'print_stats': SimpleNamespace(get_status=lambda t: {'filename': 'part.gcode'}),
                        'virtual_sdcard': self.sd, 'gcode_macro _JC_PAUSE_REASON': self.macro}

    def get_printer(self): return self
    def register_event_handler(self, name, callback): pass
    def get_reactor(self): return SimpleNamespace(monotonic=lambda: 1)
    def lookup_object(self, name, default=None): return self.objects.get(name, default)
    def lookup_objects(self): return list(self.objects.items())
    def register_command(self, name, handler):
        old = self.handlers.pop(name, None)
        if handler is not None: self.handlers[name] = handler
        return old
    def pause(self, params): self.calls.append('PAUSE'); self.paused = True; return 'preserved'
    def resume(self, params): self.calls.append('RESUME'); self.paused = False

    def sensor(self, name='filament_switch_sensor runout', automatic=True):
        helper = SimpleNamespace(runout_pause=automatic)
        def original(eventtime):
            self.calls.append(('runout', eventtime))
            if automatic: self.handlers['PAUSE']({})
            return 'sensor preserved'
        helper._runout_event_handler = original
        self.objects[name] = SimpleNamespace(runout_helper=helper)
        return helper


class ExtraTests(unittest.TestCase):
    def setUp(self):
        self.printer = Printer()

    def install(self):
        extra = MODULE.load_config(self.printer)
        extra._ready()
        return extra

    def event(self): return self.printer.macro.variables['event']

    def test_explicit_sources_preserve_original_handler(self):
        self.install()
        for source in ('web', 'screen', 'ai'):
            result = self.printer.handlers['PAUSE']({'SOURCE': source, 'REASON': 'manual'})
            self.assertEqual(result, 'preserved')
            self.assertEqual(self.event()['source'], source)
            self.printer.handlers['RESUME']({})
            self.assertFalse(self.event()['active'])
        self.assertEqual(self.printer.calls.count('PAUSE'), 3)

    def test_untagged_external_is_unknown_sd_is_gcode(self):
        self.install()
        self.printer.handlers['PAUSE']({})
        self.assertEqual(self.event()['source'], 'unknown')
        self.printer.handlers['RESUME']({})
        self.printer.sd.cmd_from_sd = True
        self.printer.handlers['PAUSE']({})
        self.assertEqual(self.event()['source'], 'gcode')

    def test_automatic_runout_retains_sensor_protection(self):
        helper = self.printer.sensor()
        extra = self.install()
        self.assertEqual(helper._runout_event_handler(42), 'sensor preserved')
        self.assertTrue(helper.runout_pause)
        self.assertEqual(self.printer.calls[0], ('runout', 42))
        self.assertEqual((self.event()['source'], self.event()['reason']), ('sensor', 'filament_runout'))
        self.assertEqual(extra.sensor_hooks, 1)

    def test_removing_filament_during_manual_pause_keeps_manual_cause(self):
        helper = self.printer.sensor()
        self.install()
        for source in ('screen', 'unknown'):
            self.printer.handlers['PAUSE']({'SOURCE': source})
            before = self.event().copy()
            helper._runout_event_handler(7)
            self.assertEqual(self.event(), before)
            self.printer.handlers['RESUME']({})

    def test_motion_sensor_reason(self):
        helper = self.printer.sensor('filament_motion_sensor encoder')
        self.install()
        helper._runout_event_handler(5)
        self.assertEqual(self.event()['reason'], 'filament_motion')

    def test_runout_context_wins_over_an_interleaved_tagged_request(self):
        helper = self.printer.sensor()
        helper._runout_event_handler = lambda t: self.printer.handlers['PAUSE']({'SOURCE': 'screen'})
        self.install()
        helper._runout_event_handler(5)
        self.assertEqual(self.event()['source'], 'sensor')

    def test_disabled_automatic_pause_is_not_reenabled_or_inferred(self):
        helper = self.printer.sensor(automatic=False)
        self.install()
        helper._runout_event_handler(4)
        self.assertFalse(helper.runout_pause)
        self.assertFalse(self.printer.paused)
        self.assertFalse(self.event()['active'])

    def test_failed_resume_does_not_clear_cause(self):
        def rejected(params): raise ValueError('no filament')
        self.printer.handlers['RESUME'] = rejected
        self.install()
        self.printer.handlers['PAUSE']({'SOURCE': 'ai'})
        before = self.event().copy()
        with self.assertRaises(ValueError): self.printer.handlers['RESUME']({})
        self.assertEqual(self.event(), before)

    def test_repeated_pause_does_not_overwrite_cause(self):
        self.install()
        self.printer.handlers['PAUSE']({'SOURCE': 'screen'})
        before = self.event().copy()
        self.printer.handlers['PAUSE']({'SOURCE': 'web'})
        self.assertEqual(self.event(), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
