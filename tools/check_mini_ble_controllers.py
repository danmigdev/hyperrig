"""Bluetooth MIDI controllers that pair at every connection (mini/product/ble_midi.c and its product options in the application), in the
pi32v2 simulator. Offline; no device is opened.

The application's own code runs from the bytes of app.bin: its handler of the Security Manager's events (boundary_hooks_sm_handler)
with a request to pair as the stack gives it (SM_EVENT_JUST_WORKS_REQUEST: the event, its length, the link, the address's type, the
address), whether the pedal takes changes from the link (console_helpers_key_window), the rule of the main task that ends a link
without the key, Forget phones and computers (bond_records_and_prints_bond_reset), and ble_midi.c and air.c. Replaced, and recorded:
the stack's answers to the request (confirm, decline), its count of bonded devices, the clock, the pedal's log, the stack's other
commands, HyperRig's record (the section read, the section written) and what reaches midi.c. Checked:

- the application's rule is kept: a device pairs when none is bonded, or in the minute, and not else;
- a device that pairs and subscribes on a link the pedal takes changes from is learnt (once, written into the record); one that
  subscribes on another connection, or on a link that was let in again, is not;
- a device that was learnt pairs again outside the minute; its link takes MIDI and sends it, and takes no changes (the key's window
  says 0 while the link is encrypted); a link that shows the key afterwards, or another connection on the same handle, is what the
  application makes of it; with Bluetooth closed it is refused as before;
- four controllers, newest first, the oldest goes; the list read from the record; Forget phones and computers forgets it, and
  writes the record once;
- a link that has subscribed to MIDI is kept by the main task's rule and by air.c's silence; another one is ended as before.

Not run here: the radio, the stack's pairing itself, the attribute server's permission checks, the flash under the record
(tools/check_mini_own.py has it). Nothing of this is a hardware test.

Usage, from the repository root:
    python -B tools/check_mini_ble_controllers.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product. The exit code is 1 when a check fails.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_swap as swap  # noqa: E402

sim = swap.sim
PACKET, SECTION, MIDI_PACKET = 0x01C70000, 0x01C70100, 0x01C70200
LINK, ENCRYPTED, AUTH, AUTH_KEY, MINUTE, MINUTE_END, CLOSED, CHANGES = 82, 59, 62, 1252, 1532, 382 * 4, 1536, 1260
SINCE, LAST_LOOK = 300 * 4, 335 * 4
MIDI_VALUE, MIDI_SUBSCRIPTION, SILENT = 18, 19, 90000
JUST_WORKS = 0xD0
FOOT = bytes([0, 0xfc, 0xe3, 0x59, 0xa9, 0x68, 0xf0])          # an address's type, then six bytes as the stack gives them


def address(k):
    return bytes([k & 1, 0x10 + k, 0x20, 0x30, 0x40, 0x50, 0xc0])


class Pedal(swap.Pedal):
    def restart(self):
        super().restart()
        self.now, self.bonded, self.record = 100_000, 1, None
        self.answers, self.log, self.kept, self.midi, self.dropped = [], [], [], [], []
        services = {
            'boundary_hooks_activity_note': lambda a: 0,
            'storage_coordination_irq_enter': lambda a: 0,
            'storage_coordination_irq_leave': lambda a: 0,
            'storage_coordination_notify': lambda a: self.log.append((a[0], self.signed(a[1]), a[2])) or 0,
            'console_helpers_now_ms': lambda a: self.now,
            'L020522e2': lambda a: self.answers.append(('confirm', a[0])) or 0,
            'L020535be': lambda a: self.answers.append(('decline', a[0])) or 0,
            'L0204cb82': lambda a: self.bonded,
            'L0204c744': lambda a: 0,
            'L0204cb1e': lambda a: 0,
            'L0203feb8': lambda a: 0,
            'console_helpers_ble_advertise': lambda a: 0,
            'console_helpers_ble_drop': lambda a: self.dropped.append(a[0]) or 0,
            'hyperrig_own_section': self.section,
            'hyperrig_own_section_keep': lambda a: self.kept.append((chr(a[0]), self.cpu.mem.read(a[1], a[2]) if a[2] else b'')) or 0,
            'hyperrig_midi_events': lambda a: self.midi.append(self.cpu.mem.read(a[0], a[1])) or 1,
        }
        for name, f in services.items():
            self.services[self.where[name]] = f
        self.state(CHANGES, 7)

    def call(self, name, *args, limit=80_000_000):
        """Arguments after the fourth on the stack, as the compiler passes them."""
        if len(args) > 4:
            self.cpu.mem.write(sim.STACK_TOP, b''.join(struct.pack('<I', x & sim.M) for x in args[4:]))
        return super().call(name, *args[:4], limit=limit)

    @staticmethod
    def signed(v):
        return v - (1 << 32) if v & 0x80000000 else v

    def section(self, a):
        letter, length = a[0], a[1]
        data = self.record if self.record is not None and letter == ord('C') else None
        self.cpu.mem.write(length, struct.pack('<I', len(data) if data else 0))
        if not data:
            return 0
        self.cpu.mem.write(SECTION, data)
        return SECTION

    def link(self, handle, encrypted=0):
        self.state(LINK, handle, 'H')
        self.state(ENCRYPTED, encrypted, 'B')

    def connect(self, handle, encrypted=0):
        """A connection ends and another one comes, as the application counts them."""
        self.state(CHANGES, self.state(CHANGES) + 2)
        self.link(handle, encrypted)

    def minute(self, running):
        self.state(MINUTE, 1 if running else 0, 'B')
        self.state(MINUTE_END, self.now + 30_000 if running else 0)

    def pair(self, handle, who):
        """A request to pair: what the handler answered, and the value it logged."""
        self.answers.clear()
        self.log.clear()
        self.cpu.mem.write(PACKET, bytes([JUST_WORKS, 9]) + struct.pack('<H', handle) + who)
        self.call('boundary_hooks_sm_handler', 4, 0, PACKET, 11)
        told = [b for e, a, b in self.log if e == 32 and a == -6]
        return self.answers[:], told

    def subscribe(self, handle, on=1):
        self.cpu.mem.write(PACKET, bytes([on, 0]))
        self.call('hyperrig_att_write', handle, MIDI_SUBSCRIPTION, 0, 0, PACKET, 2)

    def play(self, handle, data):
        self.midi.clear()
        self.cpu.mem.write(MIDI_PACKET, bytes(data))
        self.call('hyperrig_att_write', handle, MIDI_VALUE, 0, 0, MIDI_PACKET, len(data))
        return self.midi[:]

    def turn(self):
        self.kept.clear()
        self.call('hyperrig_ble_midi_turn')
        return self.kept[:]

    def window(self):
        return self.call('console_helpers_key_window')

    def only(self):
        return self.call('hyperrig_ble_midi_only')

    def rule(self, since):
        """The main task's rule for a link without the key, from where it looks at the time: 'ended' or 'kept'."""
        cpu, base = self.cpu, self.where['L01c26890']
        self.state(SINCE, (self.now - since) & 0xffffffff)
        self.state(LAST_LOOK, 0)
        self.state(AUTH, 0, 'B')
        cpu.R[13], cpu.R[14], cpu.R[9] = self.now, base, 0
        cpu.pc, cpu.sp, start = self.where['L0201971e'], sim.STACK_TOP, cpu.steps
        stops = {self.where['L0201a156']: 'ended', self.where['L02019744']: 'kept'}
        while cpu.pc not in stops:
            service = self.services.get(cpu.pc)
            if service:
                cpu.R[0] = (service(list(cpu.R[:4])) or 0) & sim.M
                cpu.pc = cpu.rets
                continue
            cpu.step()
            if cpu.steps - start > 100_000:
                raise RuntimeError('the rule: too many steps')
        return stops[cpu.pc]


def check(build, row):
    p = Pedal(build)
    p.turn()                                                  # read once: no record

    # the application's rule
    p.bonded = 0
    p.connect(0x40)
    a = p.pair(0x40, address(1))
    p.bonded = 1
    p.connect(0x41)
    b = p.pair(0x41, address(1))
    row('nobody bonded: a device pairs; bonded and outside the minute: not', a == ([('confirm', 0x40)], [1]) and
        b == ([('decline', 0x41)], [256]), [a, b])
    p.minute(True)
    p.connect(0x42)
    c = p.pair(0x42, FOOT)
    p.link(0x42, encrypted=1)
    row('in the minute it pairs, and its link is one the pedal takes changes from', c == ([('confirm', 0x42)], [257]) and
        p.window() == 1 and p.only() == 0, [c, p.window(), p.only()])

    # learnt
    p.subscribe(0x42)
    learnt = p.turn()
    again = p.turn()
    row('it subscribes to MIDI: it is learnt and written into the record once', learnt == [('C', FOOT)] and again == [], [learnt, again])
    p.minute(False)
    p.connect(0x43, encrypted=1)
    p.subscribe(0x43)
    row('a link that subscribes without having paired on this connection is not learnt', p.turn() == [], p.kept)

    # let in again
    p.connect(0x44)
    d = p.pair(0x44, FOOT)
    p.link(0x44, encrypted=1)
    row('outside the minute the controller that was learnt pairs again, as when nobody is bonded', d == ([('confirm', 0x44)], [1]), d)
    row('its link is for MIDI only: the key\'s window says 0 though it is encrypted', p.only() == 1 and p.window() == 0,
        [p.only(), p.window()])
    taken = p.play(0x44, [0x80, 0x81, 0xc0, 0x05])
    row('a program change from it reaches midi.c', b''.join(taken) == bytes([15, 0xc0, 0, 0, 15, 0x05, 0, 0]), [t.hex() for t in taken])
    p.subscribe(0x44)
    listening = [p.call('hyperrig_ble_midi_listening') for _ in range(2)]
    row('it subscribes and gets the whole state, then what changes', listening == [2, 1], listening)
    row('and is not learnt again', p.turn() == [], p.kept)
    p.connect(0x44, encrypted=1)
    row('another connection on the same handle is what the application makes of it', p.only() == 0 and p.window() == 1,
        [p.only(), p.window()])
    p.connect(0x45)
    p.pair(0x45, FOOT)
    p.link(0x45, encrypted=1)
    p.state(CHANGES, p.state(CHANGES) + 1)
    row('a link that was let in again and shows the key is an editor\'s like any other', p.only() == 0 and p.window() == 1,
        [p.only(), p.window()])
    p.connect(0x46)
    p.state(CLOSED, 1, 'B')
    e = p.pair(0x46, FOOT)
    p.state(CLOSED, 0, 'B')
    p.link(0x46, encrypted=1)
    row('with Bluetooth closed to new devices it is refused as before', e[0] == [('decline', 0x46)] and p.only() == 0, [e, p.only()])
    p.minute(True)
    p.connect(0x47)
    f = p.pair(0x47, FOOT)
    p.link(0x47, encrypted=1)
    row('in the minute it pairs as any device does, and its link takes changes', f == ([('confirm', 0x47)], [257]) and
        p.only() == 0 and p.window() == 1, [f, p.only(), p.window()])
    p.minute(False)

    # the list
    q = Pedal(build)
    q.turn()
    written = []
    for k in range(1, 6):
        q.minute(True)
        q.connect(0x50 + k)
        q.pair(0x50 + k, address(k))
        q.link(0x50 + k, encrypted=1)
        q.subscribe(0x50 + k)
        written.append(q.turn())
    q.minute(False)
    last = written[-1][0][1] if written[-1] else b''
    four = [address(k) for k in (5, 4, 3, 2)]
    row('four controllers, newest first; the oldest goes', all(len(w) == 1 for w in written) and last == b''.join(four),
        [w[0][1].hex() if w else None for w in written])
    refused = [q.pair(0x60, address(1))[0], q.pair(0x60, address(2))[0]]
    row('the one that went is refused outside the minute, one of the four is let in', refused == [[('decline', 0x60)], [('confirm', 0x60)]],
        refused)
    q.minute(True)
    q.connect(0x61)
    q.pair(0x61, address(3))
    q.link(0x61, encrypted=1)
    q.subscribe(0x61)
    moved = q.turn()
    q.minute(False)
    row('one of them that subscribes again in the minute comes first', moved == [('C', b''.join(address(k) for k in (3, 5, 4, 2)))],
        [m[1].hex() for m in moved])

    r = Pedal(build)
    r.record = FOOT + address(2) + b'\x01'                     # a part of an address is not one
    r.turn()
    r.connect(0x70)
    g = r.pair(0x70, FOOT)
    r.connect(0x71)
    h = r.pair(0x71, address(2))
    r.connect(0x72)
    i = r.pair(0x72, address(3))
    row('the controllers are read from HyperRig\'s record', g[0] == [('confirm', 0x70)] and h[0] == [('confirm', 0x71)] and
        i[0] == [('decline', 0x72)], [g, h, i])

    # forgotten
    r.connect(0x73)
    r.pair(0x73, FOOT)
    r.link(0x73, encrypted=1)
    r.state(60, 0, 'B')
    r.call('bond_records_and_prints_bond_reset')
    row('Forget phones and computers with Bluetooth off does nothing here', r.turn() == [] and r.only() == 1, [r.kept, r.only()])
    r.state(60, 1, 'B')
    r.link(0, 0)
    r.call('bond_records_and_prints_bond_reset')
    r.link(0x73, encrypted=1)
    forgot = r.turn()
    r.connect(0x74)
    j = r.pair(0x74, FOOT)
    row('Forget phones and computers forgets the controllers, writes the record once, and they are refused outside the minute',
        forgot == [('C', b'')] and r.turn() == [] and j[0] == [('decline', 0x74)], [forgot, j])
    r.call('hyperrig_ble_midi_forget')
    row('forgetting none writes nothing', r.turn() == [], r.kept)

    # kept
    k = Pedal(build)
    k.turn()
    k.connect(0x80)
    k0 = k.call('hyperrig_ble_midi_kept')
    ended = k.rule(15_000), k.rule(14_999)
    k.subscribe(0x80)
    k1 = k.call('hyperrig_ble_midi_kept')
    kept = k.rule(15_000), k.rule(10 ** 6)
    k.subscribe(0x80, on=0)
    k2 = k.call('hyperrig_ble_midi_kept')
    after = k.rule(15_000)
    row('the main task ends a link without the key after 15 s, as before', ended == ('ended', 'kept') and k0 == 0, [ended, k0])
    row('a link that has subscribed to MIDI is kept, however long', kept == ('kept', 'kept') and k1 == 1, [kept, k1])
    row('unsubscribed, it is ended again', after == 'ended' and k2 == 0, [after, k2])
    k.subscribe(0x80)
    k.connect(0x81)
    row('another link is not kept by the subscription of one before', k.call('hyperrig_ble_midi_kept') == 0 and k.rule(15_000) == 'ended',
        k.call('hyperrig_ble_midi_kept'))

    k.connect(0x82)
    k.dropped.clear()
    k.call('hyperrig_air_turn', 1000)
    k.subscribe(0x82)
    k.call('hyperrig_air_turn', 1000 + SILENT)
    k.call('hyperrig_air_turn', 1000 + 3 * SILENT)
    held = k.dropped[:]
    k.subscribe(0x82, on=0)
    k.call('hyperrig_air_turn', 1000 + 3 * SILENT + 1)
    row('air.c keeps a subscribed link through the silence, and ends it when it unsubscribes', held == [] and k.dropped == [0x82],
        [held, k.dropped])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    args = parser.parse_args(argv)
    rows = []

    def row(name, good, seen):
        rows.append(bool(good))
        print(('ok   ' if good else 'FAIL ') + name, '' if good else seen, flush=True)
    check(args.build.resolve(), row)
    print(json.dumps({'kind': 'mini-ble-controllers-check', 'held': all(rows), 'checks': len(rows), 'hardware_test': False}))
    return 0 if all(rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
