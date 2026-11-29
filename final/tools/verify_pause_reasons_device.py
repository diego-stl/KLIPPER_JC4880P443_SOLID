"""Verify pause attribution on the validated display, against its test server only."""
import argparse
import json
from pathlib import Path
import re
import time

from serial.tools import list_ports
from moonraker_console import Client
from verify_portal_device import PanelSerial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='COM8')
    parser.add_argument('--output', type=Path, default=Path('verification/pause-reasons-device.log'))
    parser.add_argument('--leave-paused', action='store_true')
    args = parser.parse_args()
    board = next((p for p in list_ports.comports() if p.device == args.port), None)
    if not board or (board.vid, board.pid, (board.serial_number or '').upper()) != (0x303A, 0x1001, '80:F1:B2:D1:7F:0B'):
        raise RuntimeError('The port does not identify the validated JC4880 display')
    checks, observed, client = {}, {}, None
    success = False
    try:
        with PanelSerial(args.output, args.port) as session:
            session.read(.3)
            session.command('M', r'panel> ', seconds=2)
            network = session.command('status', r'DISPLAY_SAVE[^\r\n]*[\r\n]', seconds=8)
            endpoint = re.search(r'Moonraker=(\S+) puerto=(\d+)', network)
            if not endpoint or endpoint[2] != '17125':
                raise RuntimeError('Device tests require the saved simulator endpoint on port 17125')
            # Client verifies identity, interactive mode and rejects redirects.
            client = Client(f'http://{endpoint[1]}:{endpoint[2]}')
            session.command('screen live', seconds=.5)

            def status():
                return session.command('panel status', r'PANEL_METADATA[^\r\n]*[\r\n]', seconds=4)

            def wait_state(state, source, confirmed, reason=None):
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    text = status()
                    match = re.search(r'PANEL_PAUSE source=(\d+) confirmed=(\d+) request_pending=(\d+) reason=([^\r\n]*)', text)
                    if (f'PANEL_STATUS state={state} available=1 ws=1 snapshot=1' in text and match and
                        int(match[1]) == source and int(match[2]) == confirmed and
                        (reason is None or match[4].strip() == reason)):
                        return match[0]
                    session.read(.3)
                raise RuntimeError(f'Device did not report state={state} source={source} confirmed={confirmed}: {text}')

            client.action('standby')
            client.action('start', filename='04_pieza_larga_3_min.gcode')
            client.action('auto', enabled=False)
            wait_state('printing', 0, 0)
            cases = [('sensor', 1, 'filament_runout'), ('gcode', 2, 'filament_change'),
                     ('web', 3, 'manual'), ('ai', 5, 'ai_detection'), ('screen', 4, 'manual'),
                     ('unknown', 0, None)]
            for source, expected, reason in cases:
                if source == 'screen':
                    result = session.command('panel test pause', r'PANEL_TEST_PAUSE[^\r\n]*[\r\n]', seconds=6)
                    if 'PANEL_TEST_PAUSE accepted=1' not in result:
                        raise RuntimeError('Typed panel pause was not accepted by its simulator guard')
                elif source == 'web':
                    client.api('/printer/print/pause', {})
                elif source == 'gcode':
                    client.action('gcode', script='M600')
                elif source == 'unknown':
                    client.action('gcode', script='PAUSE')
                else:
                    client.action('pause', source=source, reason=reason, detail='Prueba de origen ' + source)
                observed[source] = wait_state('paused', expected, int(expected != 0), reason)
                checks[source] = True
                print('PASS device origin=' + source, flush=True)
                if source == 'screen':
                    commands = client.api('/__test/requests')
                    checks['screen_tagged_command'] = any(
                        r.get('body', {}).get('script', '').startswith('JC_PAUSE SOURCE=screen') for r in commands)
                client.action('resume')
                wait_state('printing', 0, 0)

            client.action('pause', source='ai', reason='ai_detection')
            wait_state('paused', 5, 1, 'ai_detection')
            stale = client.api('/__test/status')['status']['gcode_macro _JC_PAUSE_REASON']['event']
            client.action('resume')
            wait_state('printing', 0, 0)
            client.action('gcode', script='PAUSE')
            wait_state('paused', 0, 0)
            client.api('/__test/control', {'delta': {'gcode_macro _JC_PAUSE_REASON': {'event': stale}}})
            session.read(.5)
            wait_state('paused', 0, 0)
            checks['stale_reason_not_reused'] = True
            client.action('resume')
            wait_state('printing', 0, 0)
            client.action('pause', source='sensor', reason='filament_runout', detail='Prueba: falta de filamento')
            wait_state('paused', 1, 1, 'filament_runout')
            client.action('disconnect_ws')
            deadline = time.monotonic() + 6
            offline = ''
            while time.monotonic() < deadline:
                text = status()
                if re.search(r'PANEL_STATUS .*available=0', text):
                    offline = text
                    break
                session.read(.1)
            if not offline:
                raise RuntimeError('Could not observe the connection loss before reconnect')
            observed['disconnect'] = re.search(r'PANEL_STATUS[^\r\n]*', offline)[0]
            wait_state('paused', 1, 1, 'filament_runout')
            checks['reason_restored_on_reconnect'] = True
            session.command('screen live', seconds=.4)
            screen = session.command('screen status', r'SCREEN_STATUS[^\r\n]*[\r\n]', seconds=3)
            checks['paused_view_interactive'] = bool(re.search(r'SCREEN_STATUS active=0 view=paused pending=0', screen))
            checks['no_runtime_fault'] = not re.search(
                r'Guru Meditation|assert failed|CORRUPT HEAP|stack overflow', session.text, re.I)
            success = all(checks.values())
    finally:
        if client is not None and (not success or not args.leave_paused):
            client.action('standby')
        report = dict(passed=success, checks=checks, observed=observed,
                      simulator_only=True, port_closed=True, left_paused=success and args.leave_paused)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.with_suffix('.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2), flush=True)
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
