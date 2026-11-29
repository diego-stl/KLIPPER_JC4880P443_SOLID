"""Render the shipped Klipper templates and validate their actual G-code quoting."""
import ast
import configparser
from pathlib import Path
import shlex
import unittest
import jinja2

ROOT = Path(__file__).resolve().parents[1]
CONFIG = configparser.RawConfigParser()
CONFIG.read(ROOT / 'klipper/panel_pause_reason.cfg', encoding='utf-8')
ENV = jinja2.Environment(block_start_string='{%', block_end_string='%}',
                         variable_start_string='{', variable_end_string='}')


def extended_tokens(line):
    # Match Klipper GCodeDispatch._get_extended_params (quoted #/; are data).
    lexer = shlex.shlex(line, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = '#;'
    return list(lexer)


class MacroTests(unittest.TestCase):
    def setUp(self):
        self.event = ast.literal_eval(CONFIG['gcode_macro _JC_PAUSE_REASON']['variable_event'])
        self.printer = {'pause_resume': {'is_paused': True},
                        'print_stats': {'state': 'paused', 'filename': 'part.gcode'},
                        'gcode_macro _JC_PAUSE_REASON': {'event': self.event}}

    def render(self, name, **params):
        output = ENV.from_string(CONFIG['gcode_macro ' + name]['gcode']).render(printer=self.printer, params=params)
        return [line.strip() for line in output.splitlines() if line.strip()]

    def record(self, lines):
        self.assertEqual(len(lines), 1)
        tokens = extended_tokens(lines[0])
        self.assertEqual(tokens[0], 'SET_GCODE_VARIABLE')
        return ast.literal_eval(dict(word.split('=', 1) for word in tokens[1:])['VALUE'])

    def test_all_sources_and_atomic_record(self):
        for source in ('sensor', 'gcode', 'web', 'screen', 'ai', 'unknown'):
            event = self.record(self.render('JC_PAUSE_REPORT', SOURCE=source, REASON='manual'))
            self.assertEqual(event, dict(active=True, sequence=1, source=source,
                                         filename='part.gcode', reason='manual', detail=''))

    def test_filename_and_detail_quoting(self):
        filename = 'folder/part "a" \'b\' \\ñ.gcode'
        detail = 'IA: "fallo"; \'sí\' \\ruta\nsegunda línea'
        self.printer['print_stats']['filename'] = filename
        event = self.record(self.render('JC_PAUSE_REPORT', SOURCE='ai', REASON='ai_detection', DETAIL=detail))
        self.assertEqual(event['filename'], filename)
        self.assertEqual(event['detail'], detail)

    def test_no_report_before_pause(self):
        self.printer['pause_resume']['is_paused'] = False
        self.assertEqual(self.render('JC_PAUSE_REPORT', SOURCE='screen'), [])

    def test_clear_only_after_successful_resume(self):
        self.assertEqual(self.render('JC_PAUSE_CLEAR'), [])
        self.event['sequence'] = 17
        self.printer['pause_resume']['is_paused'] = False
        event = self.record(self.render('JC_PAUSE_CLEAR'))
        self.assertFalse(event['active'])
        self.assertEqual(event['sequence'], 17)

    def test_pause_preserves_existing_macro_and_reports_afterwards(self):
        self.printer['pause_resume']['is_paused'] = False
        self.printer['print_stats']['state'] = 'printing'
        lines = self.render('JC_PAUSE', SOURCE='screen', DETAIL='Antes de imprimir')
        self.assertEqual(lines[0], 'PAUSE SOURCE=screen REASON=manual DETAIL="Antes de imprimir"')
        self.assertTrue(lines[1].startswith('JC_PAUSE_REPORT '))
        self.printer['pause_resume']['is_paused'] = True
        self.assertEqual(self.render('JC_PAUSE', SOURCE='web'), [])

    def test_untrusted_parameters_cannot_add_commands(self):
        self.printer['pause_resume']['is_paused'] = False
        self.printer['print_stats']['state'] = 'printing'
        lines = self.render('JC_PAUSE', SOURCE='ai\nG28', REASON='manual\nM112', DETAIL='"\nM104 S300; bad')
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith('PAUSE SOURCE=unknown REASON=unknown DETAIL='))
        params = dict(word.split('=', 1) for word in extended_tokens(lines[1])[1:])
        self.assertNotIn('\n', params['DETAIL'])
        self.assertNotIn(';', params['DETAIL'])

    def test_python_component_owns_the_cause_without_late_macro_override(self):
        self.printer['jc_pause_reason'] = {'active': True}
        self.printer['pause_resume']['is_paused'] = False
        self.printer['print_stats']['state'] = 'printing'
        lines = self.render('JC_PAUSE', SOURCE='screen', DETAIL='Cambio')
        self.assertEqual(lines, ['PAUSE SOURCE=screen REASON=manual DETAIL="Cambio"'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
