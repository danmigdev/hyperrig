"""Offline test of the Pi service's two independent libraries and links.

Run under Linux, with a service built without ALSA, using a local translation:
    python3 tests/rpi_actions.py build/pc-actions/hr_service build/hyperrig-pedal-38/base-image.bin
No pedal or Pi. Only temporary flash files and loopback sockets.
"""
import contextlib
import pathlib
import socket
import subprocess
import sys
import tempfile
import time


def ports():
    for _ in range(32):
        with socket.socket() as a, socket.socket() as b:
            a.bind(('127.0.0.1', 0))
            port = a.getsockname()[1]
            try:
                b.bind(('127.0.0.1', port + 2))
                return port
            except OSError:
                continue
    raise RuntimeError('No free pair of ports')


def connect(port, process):
    for _ in range(500):
        if process.poll() is not None:
            raise RuntimeError('Service exited early')
        try:
            sock = socket.create_connection(('127.0.0.1', port), 8)
            reply = sock.makefile('rb')
            assert reply.readline() == b'HRPI 0\n'
            return sock, reply
        except ConnectionRefusedError:
            time.sleep(.02)
    raise RuntimeError('Service did not start')


def command(pair, text, expect=None):
    sock, reply = pair
    sock.sendall((text + '\nHRPI names\n').encode())
    lines = []
    while True:
        line = reply.readline().decode().strip()
        assert line, (text, lines)
        if line.startswith('HRPI names '):
            break
        if not line.startswith(('LVL ', 'EV ')) or text == 'LVL':
            lines.append(line)
    response = '\n'.join(lines)
    if expect is not None:
        assert expect in response, (text, expect, response)
    else:
        assert response and 'ERR ' not in response, (text, response)
    return response


@contextlib.contextmanager
def service(exe, image, folder):
    port = ports()
    process = subprocess.Popen([exe, image, '--open', '--bind', '127.0.0.1', '--port', str(port), '--web-port', '0',
                                '--mute', '--flash', folder / 'flash.bin', '--settings', folder / 'service'])
    clients = []
    try:
        g = connect(port, process)
        clients.append(g)
        command(g, 'HRPI about', 'actions=1')
        command(g, 'HRPI setup both', 'HRPI setup both')
        v = connect(port + 2, process)
        clients.append(v)
        yield lambda *args: command(g, *args), lambda *args: command(v, *args)
    finally:
        for sock, reply in clients:
            reply.close()
            sock.close()
        process.terminate()
        assert process.wait(timeout=10) == 0


def check(exe, image, folder):
    with service(exe, image, folder) as (g, v):
        g('HRPI about', 'inputtrim=1')
        for ch in [g, v]:
            ch('HRPI inputtrim', 'HRPI inputtrim 0')
            ch('HRPI inputpeak', 'HRPI inputpeak 0 0')  # no sound card
            ch('HRPI inputpeak 1', 'HRPI ERR')
        g('HRPI inputtrim -30', 'HRPI inputtrim -30')
        v('HRPI inputtrim 12', 'HRPI inputtrim 12')
        for bad in ['-31', '13', '0 1', '1.5', 'none']:
            g('HRPI inputtrim ' + bad, 'HRPI ERR')
        # A pedal setting inside a copy must not consume DSP budget or replace the Pi's instrument trim.
        if 'trim=' in g('HRSET'):
            ticks = g('FXS', 'FXS cpu=').split('FXS cpu=')[1].split('/')[0]
            g('HRSET trim=-12', 'trim=-12')
            g('FXS', f'FXS cpu={ticks}/')
            g('HRSET trim=0', 'trim=0')
        g('HRPI inputtrim', 'HRPI inputtrim -30')
        g('HRPI setup', 'g=0,0 v=0,0')
        # The input filters and profile gate are global per line. Distinct
        # settings must survive simultaneous use of both flash files.
        for ch, hz in [(g, 65), (v, 80)]:
            ch(f'HPF {hz}', f'HPF hz={hz}')
            ch('GSAVE', 'GSAVE ok')
        for ch, first, second in [(g, 'Guitar', 'Lead'), (v, 'Voice', 'Chorus')]:
            ch('PNEW')
            ch('FXA P 99 boost')
            ch('FXA Q 99 delay')
            ch('SNAPSAVE 0')
            ch('SNAPNAME 0 Verse')
            ch('SNAPSAVE 7')
            ch('SNAPNAME 7 High')
            ch('PSAVE 0 ' + first)
            ch('PNEW')
            ch('AMPX 0')
            ch('FXA Q 99 eq')
            ch('SNAPSAVE 1')
            ch('SNAPNAME 1 Second')
            ch('PSAVE 1 ' + second)
        g('HRPI slots 2', '0:Voice;1:Chorus')
        v('HRPI slots 1', '0:Guitar;1:Lead')
        g('HRPI target 2 0', 'active=0 scenes=10000001 b=boost,amp,delay n=0:Verse;7:High')
        g('HRPI target 2 1', 'active=1 scenes=01000000 b=eq n=1:Second')
        v('LVL', ' p=1 ')
        original = v('PREC 0 head')
        g('HRPI recent 2', 'seq=0 status=none')
        g('HRPI link 1 1 0', '1.1>0')
        g('HRPI action 1 1 1', 'HRPI action 1 1 1 0 -1 0')
        g('HRPI action 1 1 1 -')
        g('HRPI links', 'HRPI links -')
        rule = 'HRPI action 1 0 -1 0 7 0 0:boost:0:12 1:amp:6:45 2:delay:-1:0 2:delay:2:53'
        g(rule, rule)
        v('HRPI action 1 0 -1', rule)
        g('HRPI actions 1 0', '100000000')
        g('HRPI action 2 0 -1 1 -1 0')
        g('HRPI action 2 0 7 1 1 0 0:eq:0:-5')
        g('HRPI actions 2 0', '100000001')
        v('LVL', ' p=1 ')
        for bad in ['0 -1 1', '0 1 0', '0 8 0', '0 -1 0 2:gate:0:-10', '0 -1 0 1:amp:0:0', '0 -1 0 0:boost:0:25',
                    '0 -1 0 0:boost:-1:2', '0 -1 0 2:delay:2:10 2:delay:2:50', '30 -1 0', '0 -1 0 0:boost:7:2',
                    '0 -1 0 0:boost:0:1' + ' 2:delay:0:123' * 8]:
            g('HRPI action 1 0 -1 ' + bad, 'HRPI ERR')
        g('HRPI action 1 0 -1', rule)
        g('PLOAD 0')
        time.sleep(.15)
        g('LVL', ' p=0 ')
        v('LVL', ' p=0 ')
        v('SNAPS', 'current=7')
        v('HRPI recent 2', 'seq=1 status=ok from=0.-1 p=0 s=7 loaded=1 count=4')
        v('AMPEQ', 'drive=45')
        v('FXS', 'boost on=1 p=12,')
        v('FXS', 'delay on=0 p=350,35,53,')
        v('PSAVE 0 Accident', 'ERR PSAVE')
        v('SNAPSAVE 7', 'ERR SNAPSAVE')
        assert v('PREC 0 head') == original
        v('FXP 0 0 10')
        v('HRPI clear 2', 'seq=2 status=cleared')
        v('FXS', 'boost on=1 p=10,')
        v('FXS', 'delay on=1 p=350,35,30,')
        v('AMPEQ', 'drive=0')
        g('PLOAD 0')
        v('HRPI recent 2', 'seq=3 status=ok')
        v('HRPI keep 2', 'seq=4 status=kept')
        v('FXS', 'boost on=1 p=12,')
        assert v('PREC 0 head') == original
        v('SNAP 7')
        time.sleep(.08)
        g('LVL', ' p=1 ')
        g('SNAPS', 'current=1')
        g('FXS', 'eq on=1 p=-5,')
        v('HRPI recent 1', 'status=ok from=0.7')
        g('HRPI clear 1')
        g('FXS', 'eq on=1 p=0,')
        v('PLOAD 1')
        v('HRPI protect 2 1')
        g('PLOAD 0')
        v('HRPI recent 2', 'status=dirty')
        v('LVL', ' p=1 ')
        v('HRPI protect 2 0')
        g('HRPI action 1 0 7 0 0 1 2:delay:2:47')
        g('SNAP 7')
        v('HRPI recent 2', 'status=inactive')
        v('LVL', ' p=1 ')
        g('HRPI setup guitar')
        g('PLOAD 0')
        g('HRPI setup both')
        time.sleep(.08)
        v('LVL', ' p=1 ')
        v('HRPI recent 2', 'status=inactive')
        g('PLOAD 0')
        g('SNAP 7')
        v('SNAPS', 'current=0')
        v('FXS', 'delay on=1 p=350,35,47,')
        g('HRPI inputtrim', 'HRPI inputtrim -30')
        v('HRPI inputtrim', 'HRPI inputtrim 12')
        v('HRPI clear 2')
        time.sleep(.1)
    with service(exe, image, folder) as (g, v):
        time.sleep(.1)
        g('HRPI inputtrim', 'HRPI inputtrim -30')
        v('HRPI inputtrim', 'HRPI inputtrim 12')
        g('HRPI recent 1', 'seq=0')
        g('HRPI recent 2', 'seq=0')
        g('HPF', 'HPF hz=65')
        v('HPF', 'HPF hz=80')
        g('HRPI action 1 0 -1', rule)
        g('HRPI action 2 0 7', '1 1 0 0:eq:0:-5')
        v('HRPI copies 2')
        v('@* PNEW')
        v('@* AMPX 0')
        v('@0 FXA P 99 gate')
        v('@1 FXA Q 99 boost')
        v('@* SNAPSAVE 5')
        v('@* PSAVE 3 Long')
        g('HRPI target 2 3', 'scenes=00000100 b=gate,boost')
        v('@* PLOAD 1', '@0 PLOAD ok')
        g('HRPI action 1 1 -1 3 5 0 1:boost:0:14')
        g('PLOAD 1')
        time.sleep(.1)
        v('@1 LVL', ' p=3 ')
        v('@1 FXS', 'boost on=1 p=14,')
        v('@1 SNAP 5')
        v('HRPI clear 2')
        g('PLOAD 0')
        v('@1 FXS', 'FXS amp=0')
        assert 'boost' not in v('@1 FXS')
        v('HRPI clear 2')
        v('@* PNEW')
        v('@* AMPX 0')
        v('@0 FXA P 99 eq')
        v('@1 FXA Q 99 delay')
        v('@* SNAPSAVE 5')
        v('@* PSAVE 3 Changed')
        v('@* PLOAD 1', '@0 PLOAD ok')
        g('PLOAD 1')
        v('HRPI recent 2', 'status=changed')
        v('LVL', ' p=1 ')


def check_midi_and_nested(exe, image, folder):
    with service(exe, image, folder) as (g, v):
        for ch in [g, v]:
            ch('PNEW')
            ch('AMPX 0')
            ch('FXA Q 99 boost')
            ch('SNAPSAVE 0')
            ch('SNAPSAVE 7')
            ch('PSAVE 0 One')
            ch('PSAVE 1 Two')
        g('HRPI action 1 0 -1 0 0 0')
        g('HRPI action 1 0 0 0 7 0 0:boost:0:8')
        g('HRPI action 2 0 -1 1 0 0')
        g('MIDI >c000')
        time.sleep(.15)
        g('LVL', ' p=0 ')
        v('LVL', ' p=0 ')
        v('HRPI recent 2', 'status=ok from=0.-1')
        g('HRPI recent 1', 'seq=0')
        g('MIDI >b01400')
        time.sleep(.15)
        v('HRPI recent 2', 'status=ok from=0.0')
        v('FXS', 'boost on=1 p=8,')
        g('HRPI action 1 1 -1 1 0 0')
        v('HRPI protect 2 1')
        g('PLOAD 1')
        v('HRPI recent 2', 'status=dirty from=1.-1 p=0 s=7 loaded=0 count=1')
        v('HRPI protect 2 0')
        v('HRPI clear 2')
        # The EQ marker in the first copy stands for the nested branch in the next.
        for cmd in ['HRPI copies 2', '@* PNEW', '@0 AMPX 0', '@0 FXA Q 99 eq', '@0 FXA Q 99 delay',
                    '@0 FXL 0 1', '@0 FXL 1 2', '@0 FXP 0 0 -15', '@0 FXP 0 1 -15', '@0 FXP 0 2 4301',
                    '@0 FXP 0 3 -15', '@1 FXA Q 99 boost', '@* PSAVE 6 Nested']:
            v(cmd)
        v('HRPI target 2 6', 'b=amp,boost,delay')
        v('HRPI action 1 0 -1 6 -1 0 1:boost:0:11 0:amp:3:33 2:delay:-1:0 0:amp:6:88')
        g('PLOAD 0')
        v('HRPI recent 2', 'count=4 1:boost:0:11 0:amp:3:33 2:delay:-1:0 0:amp:6:90')
        v('@1 FXS', 'boost on=1 p=11,')
        v('@1 AMPEQ', 'mid=33')
        v('@1 AMPEQ', 'drive=90')
        v('@0 FXS', 'delay on=0')
        g('HRPI setup guitar')
        g('HRPI setup both')
        v('HRPI recent 2', 'status=cleared')
        v('@1 AMPEQ', 'mid=0')
        v('@1 AMPEQ', 'drive=0')
        v('@0 FXS', 'delay on=1')


def check_input_settings_upgrade(exe, image, folder):
    with service(exe, image, folder) as (g, v):
        g('HPF 95')
        g('GSAVE', 'GSAVE ok')
    # Older services kept globals in the first flash. Reproduce the erased
    # private sector of that second file and the old settings format.
    second = folder / 'flash-2.bin'
    before = second.read_bytes()
    assert before[0xfe000:0xff000] == bytes([255]) * 4096
    settings = folder / 'service'
    # This older single-line setting kept stereo playback, even with a
    # remembered split output preference for the two-line mode.
    settings.write_text('lines=1\nout=split\n')
    with service(exe, image, folder) as (g, v):
        g('HRPI setup', 'out=mix')
        v('HPF', 'HPF hz=95')
        after = second.read_bytes()
        assert before[:0xfe000] == after[:0xfe000] and before[0xff000:] == after[0xff000:]
        v('HPF 85')
        v('GSAVE', 'GSAVE ok')
    with service(exe, image, folder) as (g, v):
        g('HPF', 'HPF hz=95')
        v('HPF', 'HPF hz=85')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temp:
        check_input_settings_upgrade(sys.argv[1], sys.argv[2], pathlib.Path(temp))
    with tempfile.TemporaryDirectory() as temp:
        check(sys.argv[1], sys.argv[2], pathlib.Path(temp))
    with tempfile.TemporaryDirectory() as temp:
        check_midi_and_nested(sys.argv[1], sys.argv[2], pathlib.Path(temp))
    print('Pi link protocol passed')
