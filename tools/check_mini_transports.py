"""Run in the pi32v2 simulator what of MIDI's other ways in can run without the port's controller as host and without the radio. Offline.

The pedal as the USB host of a MIDI controller (firmware/ultrarig/mini/product/usb_host_midi.c): the MIDI streaming interface found in
configurations of several kinds, the steps of finding a controller with a simulated one answering the control transfers, its packets into
what MIDI does, a full row, a controller taken out, one that is no MIDI controller, and no host at all. MIDI over Bluetooth Low Energy
(ble_midi.c): packets with times, running status, real time and SysEx over two packets, into what MIDI does. And midi.c's way in for
both (hyperrig_midi_events): what comes that way is done as the cable's is, also when the cable's port is off. The MIDI service in the
pedal's table of attributes: the application's fifteen attributes byte for byte, the service after them, the attribute server given
HyperRig's table and callbacks, reads and writes of the service and of the editor's handles, MIDI in only from a link that is in, the
subscription, MIDI out as notifications through midi.c with the cable off, and the advertisement's bytes.

The reset of the bus, the control transfers and the reads of the endpoint are answered here, and so are the radio's commands (room,
notifications, advertising data): of the port as host there is nothing in the firmware yet, and nothing of this is a hardware test.

Usage, from the repository root:
    python -B tools/check_mini_transports.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_midi as midi  # noqa: E402
import mini_sim as sim  # noqa: E402

SCRATCH, PORT = 0x01C74800, 0x01C74F00
IDLE, FIND, DEVICE, ADDRESS, HEAD, WHOLE, CHOOSE, LISTEN, NOT_MIDI, GONE = range(10)
S_ENGINE = 280


def configuration(*parts, value=1):
    body = b''.join(parts)
    return bytes([9, 2, (9 + len(body)) & 255, (9 + len(body)) >> 8, 2, value, 0, 0x80, 50]) + body


def interface(number, cls, sub, endpoints, setting=0):
    return bytes([9, 4, number, setting, endpoints, cls, sub, 0, 0])


def endpoint(address, kind=2, size=64):
    return bytes([9, 5, address, kind, size & 255, size >> 8, 0, 0, 0])


AUDIO_CONTROL = interface(0, 1, 1, 0) + bytes([9, 0x24, 1, 0, 1, 9, 0, 1, 1])
MS_HEAD = bytes([7, 0x24, 1, 0, 1, 65, 0]) + bytes([6, 0x24, 2, 1, 1, 0, 6, 0x24, 2, 2, 2, 0, 9, 0x24, 3, 1, 3, 1, 2, 1, 0, 9, 0x24, 3, 2, 4, 1, 1, 1, 0])
CLASS_EP = bytes([5, 0x25, 1, 1, 1])
PLAIN = configuration(AUDIO_CONTROL, interface(1, 1, 3, 2), MS_HEAD, endpoint(0x02), CLASS_EP, endpoint(0x81), CLASS_EP)
KINDS = {
    'a plain controller: out 2, in 1': (PLAIN, (1, 0, 0x81, 0x02, 64, 64)),
    'a keyboard before it, whose interrupt endpoint is not MIDI': (configuration(interface(0, 3, 1, 1), bytes([9, 0x21, 0x11, 1, 0, 1, 0x22, 63, 0]), endpoint(0x83, 3, 8),
                                                                                AUDIO_CONTROL[:2] + bytes([1]) + AUDIO_CONTROL[3:], interface(2, 1, 3, 2), MS_HEAD,
                                                                                endpoint(0x81, 2, 32), CLASS_EP, endpoint(0x01, 2, 32), CLASS_EP), (2, 0, 0x81, 0x01, 32, 32)),
    'in by interrupt, in a second setting': (configuration(AUDIO_CONTROL, interface(1, 1, 3, 0), interface(1, 1, 3, 1, setting=1), MS_HEAD, endpoint(0x84, 3, 16), CLASS_EP),
                                             (1, 1, 0x84, 0, 16, 0)),
    'only out: nothing to listen to': (configuration(AUDIO_CONTROL, interface(1, 1, 3, 1), MS_HEAD, endpoint(0x02), CLASS_EP), None),
    'mass storage': (configuration(interface(0, 8, 6, 2), endpoint(0x81), endpoint(0x02)), None),
    'a descriptor of length 0 ends the reading': (configuration(AUDIO_CONTROL, bytes([0, 4]), interface(1, 1, 3, 2), endpoint(0x81)), None),
    'one that goes past the end': (configuration(AUDIO_CONTROL, interface(1, 1, 3, 2), MS_HEAD, endpoint(0x81))[:-3], None),
}
DEVICE_DESCRIPTOR = bytes([18, 1, 0, 2, 0, 0, 0, 64, 0x34, 0x12, 0x78, 0x56, 0, 1, 1, 2, 0, 1])


class Pedal(midi.Player):
    """The MIDI check's pedal with its port off, a simulated controller on the port as host, and what reaches midi.c's way in."""

    def __init__(self, build):
        super().__init__(build, midi=False)
        self.mem.write(self.where[midi.STATE] + S_ENGINE, struct.pack('<I', 1))
        self.device, self.config, self.requests, self.reads_of, self.events = None, PLAIN, [], [], None
        for name, f in {'hyperrig_usb_host_reset': lambda a: 1 if self.device else -1, 'hyperrig_usb_host_control': self.control,
                        'hyperrig_usb_host_read': self.endpoint_in}.items():
            self.at[self.where[name]] = f

    def catch(self, on=True):
        """What is given to midi.c's way in is kept here, and not done."""
        self.events = [] if on else None
        if on:
            self.at[self.where['hyperrig_midi_events']] = lambda a: self.events.append(self.mem.read(a[0], a[1])) or 1
        else:
            self.at.pop(self.where['hyperrig_midi_events'], None)

    def control(self, a):
        address, setup, data, size = a[:4]
        s = self.mem.read(setup, 8)
        self.requests.append((address, s[0], s[1], s[2] | s[3] << 8, s[4] | s[5] << 8, s[6] | s[7] << 8))
        if not self.device:
            return -1
        if s[1] == 6:
            answer = {1: DEVICE_DESCRIPTOR, 2: self.config}.get(s[3], b'')[:size]
            self.mem.write(data, answer)
            return len(answer)
        return 0

    def endpoint_in(self, a):
        address, number, data, size = a[:4]
        self.reads_of.append((address, number, size))
        if not self.device:
            return -1
        if not self.device_packets:
            return 0
        packet = self.device_packets.pop(0)[:size]
        self.mem.write(data, packet)
        return len(packet)

    def plug(self, config=PLAIN):
        self.device, self.config, self.device_packets = True, config, []
        self.requests.clear()
        self.reads_of.clear()

    def host_turn(self):
        return self.run('hyperrig_usb_host_turn', self.now)

    def find(self, config):
        self.mem.write(SCRATCH, config)
        self.mem.write(PORT, bytes(8))
        found = self.run('hyperrig_usb_midi_find', SCRATCH, len(config), PORT)
        port = self.mem.read(PORT, 8)
        return (port[0], port[1], port[2], port[3], port[4] | port[5] << 8, port[6] | port[7] << 8) if found else None

    def ble(self, packet):
        self.mem.write(SCRATCH, bytes(packet))
        return self.run('hyperrig_ble_midi_received', SCRATCH, len(packet))


def stream(events):
    """The bytes of MIDI in events of USB-MIDI, as midi.c reads them."""
    sizes = {0x5: 1, 0x2: 2, 0x6: 2, 0xc: 2, 0xd: 2, 0xf: 1, 0x3: 3, 0x4: 3, 0x7: 3, 0x8: 3, 0x9: 3, 0xa: 3, 0xb: 3, 0xe: 3}
    out = []
    for e in events:
        for k in range(0, len(e), 4):
            if e[k] < 16:
                out += e[k + 1:k + 1 + sizes.get(e[k], 0)]
    return out


def check(build):
    rows = []

    def row(name, good, seen=None):
        rows.append({'check': name, 'held': bool(good), 'seen': seen})

    p = Pedal(build)
    for name, (config, want) in KINDS.items():
        row(f'the MIDI streaming interface of a configuration: {name}', p.find(config) == want, p.find(config))
    own = midi.Player(build)                              # its port started: it described its MIDI function at SCRATCH + 16
    function = own.mem.read(midi.SCRATCH + 16, 100)
    row('the MIDI function the pedal itself gives over the cable, as a host would read it, is found', p.find(configuration(function)) == (3, 0, 0x81, 0x01, 64, 64),
        p.find(configuration(function)))

    # finding a controller
    p.plug()
    states = [p.host_turn()]
    p.run('hyperrig_usb_host_start')
    for _ in range(8):
        states.append(p.host_turn())
    want = [(0, 0x80, 6, 0x100, 0, 18), (0, 0x00, 5, 1, 0, 0), (1, 0x80, 6, 0x200, 0, 9), (1, 0x80, 6, 0x200, 0, len(PLAIN)), (1, 0x00, 9, 1, 0, 0)]
    row('found: its device, an address, the head of its configuration and the whole, the configuration chosen; then it is listened to',
        states[:6] == [IDLE, DEVICE, ADDRESS, HEAD, WHOLE, CHOOSE] and states[6:] == [LISTEN] * 3 and p.requests == want and p.reads_of == [(1, 1, 64)] * 2,
        {'states': states, 'requests': p.requests, 'reads': p.reads_of})

    # its packets, caught at midi.c's way in
    p.catch()
    p.device_packets = [bytes([0x0c, 0xc0, 5, 0, 0x1b, 0xb3, 20, 2, 0, 0, 0, 0, 0x29, 0x91, 60, 100]), bytes([0x0f, 0xf8, 0, 0])]
    for _ in range(3):
        p.host_turn()
    row('its events go on as the cable\'s: the cable made the pedal\'s one, events of nothing left out', p.events == [bytes([0x0c, 0xc0, 5, 0, 0x0b, 0xb3, 20, 2, 0x09, 0x91, 60, 100]),
                                                                                                                      bytes([0x0f, 0xf8, 0, 0])], [e.hex() for e in p.events])
    # a full row: the packet waits, and nothing more is read
    p.at[p.where['hyperrig_midi_events']] = lambda a: 0
    p.device_packets = [bytes([0x0c, 0xc0, 7, 0]), bytes([0x0c, 0xc0, 8, 0])]
    p.reads_of.clear()
    for _ in range(3):
        p.host_turn()
    waited = list(p.reads_of)
    p.catch()
    p.host_turn()
    p.host_turn()
    row('when midi.c has no room the packet waits, and the controller is not asked for more', waited == [(1, 1, 64)] and [e.hex() for e in p.events] == ['0cc00700', '0cc00800'],
        {'reads while full': waited, 'then': [e.hex() for e in p.events]})
    p.catch(False)

    # done by midi.c, with the cable's port off
    p.device_packets = [bytes([0x1c, 0xc0, 11, 0])]
    p.did.clear()
    p.host_turn()
    p.host_turn()
    p.turn()
    p.turn()
    row('a program change of the controller loads its preset, with the port of the cable off', ('preset', 11) in p.did, p.did)

    # taken out, then back
    p.device = None
    gone = [p.host_turn() for _ in range(5)]
    p.plug()
    soon = p.host_turn()
    p.time(p.now + 1000)
    back = [p.host_turn() for _ in range(7)]
    row('taken out it is looked for again three times; put back it is found within a second', gone == [FIND, FIND, FIND, GONE, GONE] and soon == GONE and
        back == [FIND, DEVICE, ADDRESS, HEAD, WHOLE, CHOOSE, LISTEN], [gone, soon, back])

    p.plug(KINDS['mass storage'][0])
    p.run('hyperrig_usb_host_start')
    seen = [p.host_turn() for _ in range(6)]
    row('a device that is no MIDI controller is left alone', seen[-1] == NOT_MIDI and not p.reads_of, seen)
    p.run('hyperrig_usb_host_stop')
    row('stopped, the host does nothing', p.host_turn() == IDLE)

    plain = Pedal(build)
    for name in ('hyperrig_usb_host_reset', 'hyperrig_usb_host_control', 'hyperrig_usb_host_read'):
        plain.at.pop(plain.where[name], None)
    plain.run('hyperrig_usb_host_start')
    seen = [plain.host_turn() for _ in range(4)]
    row('in this firmware there is no host below: three tries, and it gives up', seen == [FIND, FIND, GONE, GONE], seen)

    # MIDI over Bluetooth
    b = Pedal(build)
    b.catch()
    cases = [
        ('one message after the head and its time', [0x80, 0x80, 0xc0, 5], [0xc0, 5]),
        ('two messages, each with its time', [0xa1, 0x82, 0xb0, 20, 1, 0x83, 0x90, 60, 100], [0xb0, 20, 1, 0x90, 60, 100]),
        ('running status after a time', [0x80, 0x81, 0xb0, 20, 1, 0x82, 21, 127], [0xb0, 20, 1, 21, 127]),
        ('running status straight after the data', [0x80, 0x81, 0xb0, 20, 1, 21, 127, 22, 0], [0xb0, 20, 1, 21, 127, 22, 0]),
        ('real time between the data of a message', [0x80, 0x81, 0x90, 60, 0x82, 0xf8, 100], [0x90, 60, 0xf8, 100]),
        ('SysEx that goes on into the next packet', [0x80, 0x81, 0xf0, 0x7e, 0x01], [0xf0, 0x7e, 0x01]),
        ('and its end, then a message', [0x80, 0x02, 0x03, 0x84, 0xf7, 0x85, 0xc0, 9], [0x02, 0x03, 0xf7, 0xc0, 9]),
    ]
    wrong = []
    for name, packet, want in cases:
        b.events.clear()
        given = b.ble(packet)
        got = stream(b.events)
        if got != want or given != len(want):
            wrong.append([name, got, given])
    row('MIDI over Bluetooth: the bytes of MIDI of each packet, the times left out', not wrong, wrong)
    b.events.clear()
    given = [b.ble([0x40, 0x80, 0xc0, 5]), b.ble([0x80]), b.ble([])]
    row('a packet without its head is not taken', given == [0, 0, 0] and not b.events, given)
    long = [0x80] + [0x81, 0xb0, 7, 64] * 40
    b.events.clear()
    given = b.ble(long)
    row('a long packet goes on in packets of sixteen events', given == 120 and [len(e) for e in b.events] == [64] * 7 + [32] and stream(b.events) == [0xb0, 7, 64] * 40,
        [given, [len(e) for e in b.events]])
    b.catch(False)
    b.did.clear()
    b.ble([0x80, 0x80, 0xc0, 13])
    b.turn()
    b.turn()
    row('a program change over Bluetooth loads its preset, with the port of the cable off', ('preset', 13) in b.did, b.did)
    rows += service(build)
    return rows


MIDI_SERVICE = bytes.fromhex('03B80E5AEDE84B33A7516CE34EC4C700')[::-1]
MIDI_IO = bytes.fromhex('7772E5DB38684112A1A9F2669D106BF3')[::-1]
# The 15 editor attributes preceding the end marker of the factory MINI table.
EDITOR_ATTRIBUTE_BYTES = 257
EDITOR_ATTRIBUTE_SHA256 = '6e379add66c0fd6fb2d8b533beb0500015b1e9426c9146047f6fd8103098be79'
LINK, MTU, ROOM = 82, 84, 0x01C74E00


def attributes(table):
    """The attributes of a table in btstack's form, until a size of 0: (handle, flags, UUID, value)."""
    out, k = [], 0
    while k + 2 <= len(table):
        size = table[k] | table[k + 1] << 8
        if not size:
            return out, k + 2
        flags, handle = table[k + 2] | table[k + 3] << 8, table[k + 4] | table[k + 5] << 8
        wide = 16 if flags & 0x200 else 2
        out.append((handle, flags, table[k + 6:k + 6 + wide], table[k + 6 + wide:k + size]))
        k += size
    return out, None


class Air(Pedal):
    """The pedal's Bluetooth MIDI service: the stack's commands answered and kept, a link and whether it is in."""

    def __init__(self, build):
        super().__init__(build)
        self.key, self.room, self.commands, self.app_calls = 1, 512, [], []
        self.at[self.where['console_helpers_key_window']] = lambda a: self.key
        # The combined stack routes the same application commands through its SDK adapter.
        command = self.where.get('hr_bt_app_legacy_command', self.where['L0204c744'])
        self.at[command] = self.command
        self.at[self.where['att_read_att_read']] = lambda a: self.app_calls.append(('read', *a[:4], *self.stack(1))) or 7
        self.at[self.where['boundary_hooks_att_write']] = lambda a: self.app_calls.append(('write', *a[:4], *self.stack(2))) or 0
        self.link(0x40)
        self.half(MTU, 23)

    def stack(self, n):
        return list(struct.unpack(f'<{n}I', self.mem.read(self.cpu.sp, 4 * n)))

    def half(self, offset, value):
        self.mem.write(self.where[midi.STATE] + offset, struct.pack('<H', value))

    def link(self, handle):
        self.half(LINK, handle)

    def command(self, a):
        what, count = a[0], a[1]
        if what == 9:
            self.mem.write(a[2], struct.pack('<I', self.room))
        elif what == 10:
            length, kind = self.stack(2)
            self.commands.append(('notify', a[2], self.mem.read(a[3], length), kind))
        elif what in (3, 4):
            self.commands.append(('advertise' if what == 3 else 'answer', self.mem.read(a[3], a[2])))
        else:
            self.commands.append((what, count))
        return 0

    def call(self, name, *args):
        if len(args) > 4:
            self.mem.write(sim.STACK_TOP, b''.join(struct.pack('<I', x) for x in args[4:]))
        return self.run(name, *args[:4])

    def att_write(self, handle, data, link=0x40):
        self.mem.write(SCRATCH, bytes(data))
        return self.call('hyperrig_att_write', link, handle, 0, 0, SCRATCH, len(data))

    def att_read(self, handle, size=30, link=0x40, buffer=SCRATCH):
        self.mem.write(SCRATCH, bytes(32))
        n = self.call('hyperrig_att_read', link, handle, 0, buffer, size)
        return n, self.mem.read(SCRATCH, 2)

    def notified(self):
        out = [c for c in self.commands if c[0] == 'notify']
        self.commands.clear()
        return out


def advertised(build, name=b'HyperRig AB12'):
    """What the pedal gives the stack to advertise, with no link and Bluetooth on: {'advertise': its data, 'answer': its answer to a scan}."""
    a = Air(build)
    s = a.where[midi.STATE]
    a.mem.write(s + 60, b'\x01')
    a.mem.write(s + 61, b'\x00')
    a.mem.write(s + 1536, b'\x00')
    a.link(0)
    a.mem.write(a.where['L01c1f180'] + 17, b'\x01')
    a.at[a.where['console_helpers_ble_name']] = lambda x: a.mem.write(s + 2072, name) or a.mem.write(s + 56, bytes([len(name)])) or 0
    recorded = midi.scenes.harness.RECORDED
    kept = recorded.pop('console_helpers_ble_advertise', None)          # the other checks have it answered; here it runs
    try:
        a.run('console_helpers_ble_advertise')
    finally:
        if kept is not None:
            recorded['console_helpers_ble_advertise'] = kept
    return {c[0]: c[1] for c in a.commands if c[0] in ('advertise', 'answer')}


def service(build):
    """The MIDI service in the pedal's table of attributes beside the editor's, its reads and writes, MIDI out, the advertisement."""
    rows = []

    def row(name, good, seen=None):
        seen = json.loads(json.dumps(seen, default=lambda o: o.hex() if isinstance(o, (bytes, bytearray)) else str(o)))
        rows.append({'check': name, 'held': bool(good), 'seen': seen})

    t = Air(build)
    table = t.mem.read(t.where['hyperrig_att_table'], 512)
    ours, end = attributes(table)
    editor_prefix = table[:EDITOR_ATTRIBUTE_BYTES]
    row("the table: the application's fifteen attributes, byte for byte, so the editor's handles stay",
        hashlib.sha256(editor_prefix).hexdigest() == EDITOR_ATTRIBUTE_SHA256 and
        [handle for handle, _, _, _ in ours[:15]] == list(range(1, 16)),
        [(h, hex(f)) for h, f, _, _ in ours])
    want = [(16, 0x0002, b'\x00\x28', MIDI_SERVICE), (17, 0x0002, b'\x03\x28', bytes([0x16, 18, 0]) + MIDI_IO), (18, 0x6316, MIDI_IO, b''),
            (19, 0x610a, b'\x02\x29', b'\x00\x00')]
    row('then the MIDI service at 16, its characteristic at 17 (read, write without an answer, notify), the value at 18 and its subscription '
        'at 19, both on an encrypted link as the pairing characteristic at 11 (0x6000); then the end',
        ours[15:] == want and end is not None and ours[10][1] & 0xf000 == 0x6000, [(h, hex(f), u.hex(), v.hex()) for h, f, u, v in ours[15:]])

    for name in ('L0204d5ba', 'L020537a2', 'L0204d6e8'):
        t.at[t.where[name]] = lambda a: 0
    t.run('L0205443e')
    given = struct.unpack('<3I', t.mem.read(t.where['L01c21c58'] + 16, 12))
    row("the attribute server gets HyperRig's table and its two callbacks",
        given == (t.where['hyperrig_att_table'], t.where['hyperrig_att_read'], t.where['hyperrig_att_write']), [hex(x) for x in given])

    # reads and writes
    reads = [t.att_read(18), t.att_read(19), t.att_read(19, buffer=0)]
    app_read = t.att_read(3, size=24)
    row('reads: the value answers nothing, the subscription two bytes (none yet), its length when asked; another handle is the '
        "application's, with all five of its arguments", reads == [(0, bytes(2)), (2, bytes(2)), (2, bytes(2))] and app_read[0] == 7 and
        t.app_calls == [('read', 0x40, 3, 0, SCRATCH, 24)], [reads, app_read, t.app_calls])
    t.app_calls.clear()
    t.att_write(6, b'HRID\n')
    row("a write to the editor's line (6) is the application's, with all six of its arguments", t.app_calls == [('write', 0x40, 6, 0, 0, SCRATCH, 5)], t.app_calls)
    t.catch()
    t.att_write(18, [0x80, 0x80, 0xc0, 5])
    took = stream(t.events)
    t.events.clear()
    t.key = 0
    t.att_write(18, [0x80, 0x80, 0xc0, 6])
    t.key = 1
    t.att_write(18, [0x80, 0x80, 0xc0, 7], link=0x41)
    row('MIDI in from the link that is in; none from a link that is not (no key, not paired), none from another link',
        took == [0xc0, 5] and not t.events, [took, stream(t.events)])
    t.catch(False)

    listening = [t.run('hyperrig_ble_midi_listening')]
    t.att_write(19, [1, 0])
    listening += [t.run('hyperrig_ble_midi_listening') for _ in range(2)]
    subscribed = t.att_read(19)
    t.key = 0
    listening.append(t.run('hyperrig_ble_midi_listening'))
    t.key = 1
    t.link(0)
    listening.append(t.run('hyperrig_ble_midi_listening'))
    t.link(0x40)
    listening.append(t.run('hyperrig_ble_midi_listening'))
    row('a subscription: listened to once it is there (2 the first turn: the whole state, then 1), read back; not while the link is not '
        'in; gone with the link, and not back with another one', listening == [0, 2, 1, 0, 0, 0] and subscribed == (2, bytes([1, 0])),
        [listening, subscribed])

    # out
    cc = lambda c, v: [0x0b, 0xb0, c, v]
    t.mem.write(SCRATCH, bytes(sum([cc(20 + k, k) for k in range(5)] + [[0x0c, 0xc0, 9, 0], [0, 0, 0, 0]], [])))
    sent = t.run('hyperrig_ble_midi_send', SCRATCH, 28, 0x1234)
    pieces = [c[2] for c in t.notified()]
    head, time = 0x80 | 0x1234 >> 7 & 0x3f, 0x80 | 0x1234 & 0x7f
    want = [bytes([head] + sum([[time, 0xb0, 20 + k, k] for k in range(4)], [])), bytes([head, time, 0xb0, 24, 4, time, 0xc0, 9])]
    row('out: a head and a time, each message after its time, in pieces of what the link takes (MTU 23: 20 bytes); events of nothing left out',
        pieces == want and sent == sum(map(len, want)), [p.hex() for p in pieces])
    t.half(MTU, 185)
    t.run('hyperrig_ble_midi_send', SCRATCH, 28, 0x1234)
    pieces = [c[2] for c in t.notified()]
    row('with a larger MTU, one piece', len(pieces) == 1 and len(pieces[0]) == 1 + 5 * 4 + 3, [p.hex() for p in pieces])
    t.room = 64
    row('the room of the stack: a packet of sixteen events wants 96 bytes', t.run('hyperrig_ble_midi_room') == 0)
    t.room = 512

    # through midi.c, the cable's port off
    m = Air(build)
    m.att_write(19, [1, 0])
    for _ in range(3):
        m.turn()
    whole = b''.join(c[2] for c in m.notified())
    m.att_write(18, [0x80, 0x80, 0xc0, 13])
    for _ in range(3):
        m.turn()
    after = [c[2].hex() for c in m.notified()]
    m.att_write(19, [0, 0])
    m.att_write(18, [0x80, 0x80, 0xc0, 14])
    for _ in range(3):
        m.turn()
    row('through midi.c with the cable off: a link that subscribes gets the whole state (the preset), a preset loaded from it is done; '
        'unsubscribed, nothing more is sent', bytes([0xc0]) in whole and ('preset', 13) in m.did and not m.notified(),
        {'whole': whole.hex(), 'after the program change': after})

    # the advertisement
    name = b'HyperRig AB12'
    said = advertised(build, name)
    row("the advertisement: the flags and the MIDI service's UUID, where a controller looks for it; the answer to a scan has the whole name",
        said.get('advertise') == bytes([2, 1, 6, 17, 7]) + MIDI_SERVICE and said.get('answer') == bytes([len(name) + 1, 9]) + name,
        {k: v.hex() for k, v in said.items()})
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    args = parser.parse_args(argv)
    rows = check(args.build)
    manifest = json.loads((ROOT / args.build / 'build-manifest.json').read_bytes())
    report = {'build': manifest['product'], 'area_sha256': manifest['area_sha256'], 'device_io': False, 'hardware_test': False, 'checks': rows,
              'held': all(r['held'] for r in rows)}
    print(json.dumps(report, indent=1))
    return 0 if report['held'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
