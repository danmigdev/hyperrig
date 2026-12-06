"""The parts of a product build that can be left out of the pedal's start (mini/product/features.c), in the pi32v2 simulator.
Offline; no device is opened.

The application's own code runs from the bytes of a built firmware: the console word HRFEAT, the two calls of the start
(hyperrig_bluetooth_wished, hyperrig_features_start), the turn of the control scan (hyperrig_features_turn) and HyperRig's own record
with its section F as mini/product/own.c writes and reads it, on the one record of tools/check_mini_scenes.py. The application's
minute for letting a device in is opened by its own console_helpers_key_open. Stood in for: the restart, which is noted and ends the
run as it ends the pedal's; USB audio's taking of its memory (tools/check_mini_uac.py has that); the application's interrupt nesting,
its event log and its advertisement, which are noted.

Checked: the default, which keeps nothing and starts Bluetooth; what HRFEAT answers, takes and keeps, and that the bit of the minute
is not the console's; a start with USB audio wished, with and without memory for it; a start without Bluetooth; the way back on the
pedal: the minute open with a switch down restarts nothing, however long, nor with the application's gesture of A and B not over,
nor before the switches have been up for 300 ms, and then the wish is kept once, with the minute for the next start, and the pedal
restarts once with an empty request; a hold that went on until the minute was closed again keeps nothing and restarts nothing; HRFEAT
go waits for the switches the same way; the start after the way back opens the minute once, as the application does, when its
Bluetooth is up, and takes the bit out of the record; a start whose Bluetooth does not come up forgets it; a pedal with Bluetooth
never restarts for an open minute.

What it cannot tell: what a pedal does when it restarts, and what its start's guard makes of a switch that is down then. Nothing of
this is a hardware test.

Usage, from the repository root:
    python -B tools/check_mini_features.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product or of tools/build_mini_bt_image.py."""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_scenes as scenes  # noqa: E402

STATE, SETTINGS, GESTURE = 'L01c26890', 'L01c1f180', 'L01c2685e'
S_LOCK, S_BLE, S_LINK, S_STARTING, S_UNTIL, S_MINUTE, S_RADIO_OFF, S_LEVEL = 58, 60, 82, 1456, 1528, 1532, 1536, 1567
G_TICKS, G_RAW = 24, 116
HEAD, AT_SECTIONS = 40, 5
USB_AUDIO, NO_BLUETOOTH, ONCE = 1, 2, 4
SETTLED_MS, MINUTE_WAIT_MS = 300, 20000
A, B, C = 0, 1, 2


class Restarted(Exception):
    """The pedal restarts: nothing of this run goes on."""


def signed(v):
    return v - (1 << 32) if v & 0x80000000 else v


class Pedal:
    """One start of a pedal: a build, the record it finds, and whether USB audio finds its memory."""

    def __init__(self, build, stored=None, memory=1):
        self.p = p = scenes.Pedal(build)
        for name in ('console_helpers_key_open', 'console_helpers_now_ms'):      # the application's own run here, not the harness's notes of them
            scenes.harness.RECORDED.pop(name, None)
        p.stored = stored
        self.log, self.requests, self.memory = [], [], memory
        own = {
            'hyperrig_restart_with': self.restart,
            'storage_coordination_irq_enter': lambda a: self.log.append('enter') or 0,
            'storage_coordination_irq_leave': lambda a: self.log.append('leave') or 0,
            'storage_coordination_notify': lambda a: self.log.append(('notify', a[0], signed(a[1]), a[2])) or 0,
            'console_helpers_ble_advertise': lambda a: self.log.append('advertise') or 0,
            'hyperrig_uac_memory': lambda a: self.log.append('uac') or self.memory,
        }
        for name, f in own.items():
            p.at[p.where[name]] = f
        self.state, self.settings = p.where[STATE], p.where[SETTINGS]

    def restart(self, a):
        self.requests.append(bytes(self.p.mem.read(a[0], 80)))
        raise Restarted()

    def byte(self, offset, value=None):
        if value is not None:
            self.p.mem.write(self.state + offset, bytes([value]))
        return self.p.mem.read(self.state + offset, 1)[0]

    def word(self, offset):
        return struct.unpack('<I', self.p.mem.read(self.state + offset, 4))[0]

    def switches(self, *down, gesture=None):
        """The levels of A, B and C as the scan keeps them, and the application's gesture of A and B (0: neither is down)."""
        raw = self.p.mem.read(self.settings + G_RAW, 3)
        for f in (A, B, C):
            self.byte(S_LEVEL + raw[f], int(f in down))
        self.p.mem.write(self.p.where[GESTURE], bytes([(2 if A in down and B in down else 3 if A in down or B in down else 0) if gesture is None else gesture]))

    def begin(self):
        """The start, as main_task has it: whether the Bluetooth starts, then what is wished takes its memory."""
        wished = self.p.run('hyperrig_bluetooth_wished')
        self.p.run('hyperrig_features_start')
        return wished

    def say(self, line='HRFEAT'):
        try:
            got = self.p.say(line)
        except Restarted:                      # a build that restarts inside the word: said so, and the rows tell
            return ['restarted inside the word']
        if got and got[0].startswith('HRFEAT want='):
            return [int(x.split('=')[1]) for x in got[0].split()[1:]]
        return got

    def minute(self, ms):
        """The application opens its minute, as the hold of A and B and the console's BLE pair do."""
        self.p.mem.write(self.settings + G_TICKS, struct.pack('<I', ms // 10))
        self.p.run('console_helpers_key_open', ms)

    def turns(self, start, ms, step=10):
        """Turns of the control scan from start for ms milliseconds. The time of the turn in which the pedal restarted, or None."""
        for now in range(start, start + ms, step):
            try:
                self.p.run('hyperrig_features_turn', now)
            except Restarted:
                return now
        return None

    def section(self):
        """Section F of HyperRig's own record as it is stored: its bytes, or None when the record has none (or is not there)."""
        w = self.p.stored
        if not w or len(w) < HEAD + AT_SECTIONS:
            return None
        length = struct.unpack_from('<I', w, 4)[0]
        payload, at = w[HEAD:HEAD + length], AT_SECTIONS
        while at + 3 <= len(payload):
            n = payload[at + 1] | payload[at + 2] << 8
            if payload[at] == ord('F'):
                return bytes(payload[at + 3:at + 3 + n])
            at += 3 + n
        return None

    def writes(self):
        """How often the record was written since this was last asked."""
        n, self.p.written = int(self.p.written is not None), None
        return n


def check(build):
    rows = []

    def row(name, good, seen=None):
        rows.append({'check': name, 'held': bool(good), 'seen': seen})

    def started(want, memory=1, bluetooth_up=True, link=0):
        """A pedal that keeps these wishes, started: with its Bluetooth up as it is wished, unless told otherwise."""
        first = Pedal(build)
        first.begin()
        if want:
            # the bit of the minute is not the console's: it gets into the record as the way back puts it there
            first.say(f'HRFEAT {want & 3}')
            if want & ONCE:
                w = bytearray(first.p.stored)
                length = struct.unpack_from('<I', w, 4)[0]
                at = w.rindex(b'F\x01\x00', HEAD, HEAD + length) + 3
                w[at] |= ONCE
                struct.pack_into('<I', w, 8, scenes.zlib.crc32(bytes(w[HEAD:HEAD + length])))
                first.p.stored = bytes(w)
        m = Pedal(build, first.p.stored, memory)
        wished = m.begin()
        m.byte(S_BLE, int(bool(wished) and bluetooth_up))
        m.byte(S_STARTING, 0)
        m.p.mem.write(m.state + S_LINK, struct.pack('<H', link))
        m.writes()
        return m, wished

    # the default
    m = Pedal(build)
    wished = m.begin()
    row('a pedal that keeps nothing starts its Bluetooth and takes no memory for USB audio', wished == 1 and 'uac' not in m.log, [wished, m.log])
    row('HRFEAT says so: nothing wished, nothing off, bits 1 and 2 known', m.say() == [0, 0, 3, 0], m.say())
    row('and asking keeps nothing: no record is written', m.writes() == 0 and m.section() is None, m.section())

    # the console
    one = m.say('HRFEAT 1')
    row('HRFEAT 1 wishes USB audio for the next start and keeps it at once, in a record written whole where there was none',
        one == [1, 0, 3, 0] and m.section() == b'\x01' and m.writes() == 1, [one, m.section()])
    three = m.say('HRFEAT 3')
    row('HRFEAT 3 wishes both departures; this start is as it began', three == [3, 0, 3, 0] and m.section() == b'\x03', [three, m.section()])
    two = m.say('HRFEAT 2')
    row('HRFEAT 2 is a pedal without Bluetooth from the next start', two == [2, 0, 3, 0] and m.section() == b'\x02', [two, m.section()])
    refused = [m.say(f'HRFEAT {x}') for x in ('4', '5', '7', '8', 'x', '1 1', 'GO')]
    row('other bits, and the bit of the minute, are not the console\'s: refused, and nothing is kept', all(isinstance(r, list) and r and
        isinstance(r[0], str) and r[0].startswith('ERR HRFEAT') for r in refused) and m.section() == b'\x02' and m.say() == [2, 0, 3, 0], [refused, m.section()])
    zero = m.say('HRFEAT 0')
    row('HRFEAT 0 is the default again, and the record has no section for it', zero == [0, 0, 3, 0] and m.section() is None, [zero, m.section()])

    # starts
    m, wished = started(USB_AUDIO)
    row('a start with USB audio wished takes its memory once, and Bluetooth starts', wished == 1 and m.log.count('uac') == 1 and m.say() == [1, 1, 3, 0],
        [wished, m.log, m.say()])
    m, wished = started(USB_AUDIO, memory=0)
    row('a start that finds no memory for USB audio says that it is not on', m.say() == [1, 0, 3, 0], m.say())
    m, wished = started(NO_BLUETOOTH)
    row('a start without Bluetooth: main_task is told not to start it, and HRFEAT says it is off', wished == 0 and m.say() == [2, 2, 3, 0]
        and 'uac' not in m.log, [wished, m.say(), m.log])
    quiet = m.turns(0, 3000)
    row('turns of the scan with the minute closed restart nothing and keep nothing', quiet is None and m.writes() == 0 and not m.requests, [quiet, m.requests])

    # the way back on the pedal
    m.switches(A, B)
    m.minute(3000)
    held = m.turns(3000, 12000)
    row('the minute opened with A and B down: no restart and nothing kept while they are down, for twelve seconds',
        held is None and m.writes() == 0 and m.section() == b'\x02', [held, m.section()])
    m.switches(B)
    one_down = m.turns(15000, 2000)
    m.switches(C, gesture=0)
    other = m.turns(17000, 2000)
    row('nor with one of them still down, nor with C down', one_down is None and other is None and m.writes() == 0, [one_down, other])
    m.switches(gesture=3)
    gesture = m.turns(19000, 2000)
    row('nor while the application\'s gesture of A and B is not over', gesture is None and m.writes() == 0, gesture)
    m.switches()
    early = m.turns(21000, SETTLED_MS - 10)
    row('nor in the first 300 ms after the switches are up', early is None and m.writes() == 0, early)
    m.switches(C, gesture=0)
    m.turns(21290, 20)
    m.switches()
    again = m.turns(21310, SETTLED_MS - 10)
    row('a switch that goes down in that time starts the wait again', again is None and m.writes() == 0, again)
    done = m.turns(21600, 1000)
    row('with the switches up for 300 ms the wish for Bluetooth is kept once, with the minute for the next start, and the pedal restarts once, with an empty request',
        done is not None and done <= 21620 and m.section() == bytes([ONCE]) and m.writes() == 1 and m.requests == [bytes(80)], [done, m.section(), m.requests])
    way_back = m.p.stored

    m, wished = started(USB_AUDIO | NO_BLUETOOTH)
    m.switches(A, B)
    m.minute(1000)
    m.turns(1000, 500)
    m.switches()
    done = m.turns(1500, 1000)
    row('USB audio\'s wish stays as it is in that', done is not None and m.section() == bytes([USB_AUDIO | ONCE]), [done, m.section()])

    m, wished = started(NO_BLUETOOTH)
    m.switches()
    m.minute(500)                      # the console's BLE pair: nobody is on a switch
    done = m.turns(500, 1000)
    row('the minute opened with no switch down (the console\'s BLE pair) restarts after the same 300 ms', done is not None and 780 <= done <= 810
        and m.section() == bytes([ONCE]), [done, m.section()])

    m, wished = started(NO_BLUETOOTH)
    m.switches(A, B)
    m.minute(2500)
    m.turns(2500, 3500)
    m.byte(S_MINUTE, 0)                # six seconds: the application turns the radio off and closes the minute
    m.byte(S_RADIO_OFF, 1)
    m.turns(6000, 1000)
    m.switches()
    off = m.turns(7000, 3000)
    row('a hold that went on until the application closed the minute again keeps nothing and restarts nothing',
        off is None and m.writes() == 0 and m.section() == b'\x02' and not m.requests, [off, m.section()])
    m.switches(A, B)
    m.minute(20000)
    m.turns(20000, 200)
    m.switches()
    later = m.turns(20200, 1000)
    row('and a hold of three seconds after that is the way back as before', later is not None and m.section() == bytes([ONCE]), [later, m.section()])

    # HRFEAT go
    m, wished = started(NO_BLUETOOTH)
    m.switches(A)
    answer = m.say('HRFEAT go')
    waits = m.turns(0, 2000)
    m.switches()
    goes = m.turns(2000, 1000)
    row('HRFEAT go answers and restarts in a turn of the scan, not while a switch is down, and 300 ms after it is up; it keeps nothing',
        answer == ['HRFEAT go'] and waits is None and goes is not None and 2280 <= goes <= 2310 and m.writes() == 0 and m.section() == b'\x02'
        and m.requests == [bytes(80)], [answer, waits, goes, m.section()])

    # the start after the way back
    m = Pedal(build, way_back)
    wished = m.begin()
    row('the start after the way back starts the Bluetooth, and HRFEAT shows the wishes alone', wished == 1 and m.say() == [0, 0, 3, 0], [wished, m.say()])
    m.byte(S_STARTING, 1)
    m.byte(S_BLE, 0)
    m.writes()
    m.log.clear()
    starting = m.turns(0, 3000)
    m.byte(S_STARTING, 0)
    not_up = m.turns(3000, 1000)
    row('while its Bluetooth is starting, and before it is up, the minute stays closed and the record as it is',
        starting is None and not_up is None and m.byte(S_MINUTE) == 0 and m.section() == bytes([ONCE]) and m.writes() == 0 and not m.log,
        [starting, not_up, m.byte(S_MINUTE), m.log])
    m.byte(S_BLE, 1)
    m.byte(S_RADIO_OFF, 1)
    m.p.mem.write(m.settings + G_TICKS, struct.pack('<I', 432))
    m.log.clear()
    opened = m.turns(4000, 10)
    row('when it is up the minute opens, as the application opens it: under its lock and released, for a minute from now, the radio not off, noted in the events, the advertisement made anew',
        opened is None and m.byte(S_MINUTE) == 1 and m.word(S_UNTIL) == 4320 + 60000 and m.byte(S_RADIO_OFF) == 0 and m.byte(S_LOCK) == 0
        and m.log[:4] == ['enter', 'leave', ('notify', 32, -7, 1), 'advertise'],
        [m.byte(S_MINUTE), m.word(S_UNTIL), m.byte(S_RADIO_OFF), m.byte(S_LOCK), m.log[:6]])
    row('and the bit is out of the record, which has no section again', m.section() is None and m.writes() == 1, m.section())
    m.byte(S_MINUTE, 0)
    m.log.clear()
    after = m.turns(4010, 3000)
    row('once: later turns open nothing, write nothing, restart nothing', after is None and m.byte(S_MINUTE) == 0 and m.writes() == 0
        and 'advertise' not in m.log and not m.requests, [after, m.log])
    fresh = Pedal(build, m.p.stored)
    fresh.begin()
    fresh.byte(S_BLE, 1)
    fresh.turns(0, 1000)
    row('and the start after that opens none', fresh.byte(S_MINUTE) == 0 and fresh.writes() == 0, fresh.byte(S_MINUTE))

    m = Pedal(build, way_back)
    m.begin()
    m.byte(S_BLE, 1)
    m.byte(S_STARTING, 0)
    m.p.mem.write(m.state + S_LINK, struct.pack('<H', 64))
    m.log.clear()
    m.turns(0, 10)
    row('with a device linked already the minute opens and the advertisement is left alone', m.byte(S_MINUTE) == 1 and 'advertise' not in m.log
        and ('notify', 32, -7, 1) in m.log, m.log[:6])

    m = Pedal(build, way_back)
    m.begin()
    m.byte(S_BLE, 0)
    m.byte(S_STARTING, 0)              # a safe session: the application did not start its Bluetooth
    m.writes()
    waiting = m.turns(0, MINUTE_WAIT_MS - 10)
    kept_meanwhile = m.section()
    gone = m.turns(MINUTE_WAIT_MS - 10, 100)
    row('a start whose Bluetooth does not come up waits twenty seconds, then forgets the minute: none is opened',
        waiting is None and kept_meanwhile == bytes([ONCE]) and gone is None and m.section() is None and m.byte(S_MINUTE) == 0 and m.writes() == 1,
        [kept_meanwhile, m.section(), m.byte(S_MINUTE)])

    m, wished = started(NO_BLUETOOTH | ONCE)
    m.turns(0, 50)
    row('a record that says both no Bluetooth and the minute: the start has no Bluetooth, and the bit is taken out at once',
        wished == 0 and m.section() == b'\x02' and m.byte(S_MINUTE) == 0 and not m.requests, [wished, m.section()])

    # a pedal with Bluetooth
    m, wished = started(0)
    m.switches(A, B)
    m.minute(2500)
    m.turns(2500, 1000)
    m.switches()
    never = m.turns(3500, 5000)
    row('a pedal with Bluetooth never restarts for an open minute, and keeps nothing', never is None and m.writes() == 0 and m.section() is None
        and not m.requests, [never, m.section()])

    # the whole record's writer
    m, wished = started(USB_AUDIO)
    m.p.mem.write(scenes.SCRATCH, bytes(8))
    n = m.p.run('hyperrig_features_put', scenes.SCRATCH, 8)
    none = m.p.run('hyperrig_features_put', scenes.SCRATCH + 4, 0)
    row('the record\'s writer gets the byte of the wishes, and nothing where there is no room', n == 1 and m.p.mem.read(scenes.SCRATCH, 1) == b'\x01'
        and none == 0, [n, none])
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build')
    a = parser.parse_args(argv)
    rows = check(a.build)
    for r in rows:
        print('   ok  ' if r['held'] else '   FAIL', r['check'], '' if r['held'] else json.dumps(r['seen'], default=repr)[:600])
    print(json.dumps({'held': all(r['held'] for r in rows), 'checks': len(rows), 'hardware_test': False}))
    return 0 if all(r['held'] for r in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
