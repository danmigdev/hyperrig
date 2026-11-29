"""A simulated Bluetooth MIDI controller (the central) against the pedal's code, in the pi32v2 simulator. Offline; no device is opened.

The controller's side is written here from the public specifications, apart from the firmware: the Specification for MIDI over
Bluetooth Low Energy 1.0 (a packet is a head with the high bits of a time, then MIDI with a byte of time before each status; running
status, with or without a new time; real time anywhere, also inside a message; SysEx over several packets; the I/O characteristic is
read, written without response and notified) and the Bluetooth Core Specification (a client's discovery with Read By Group Type,
Read By Type and Find Information, as much at a time as ATT_MTU takes; a service's group goes up to the next service; the structures
of advertising data). Checked:

- discovery, as a controller makes it, of the pedal's table (ble_midi.c's hyperrig_att_table): the MIDI service, its characteristic
  with the properties the specification asks for and its subscription; the editor's service and handles where they were; the
  advertisement names the service that is found, in well formed structures;
- a coder of packets in the styles controllers write, into ble_midi.c's way in, and a strict reader of the packets the pedal notifies;
  random streams both ways from a fixed seed, message by message;
- a whole session through midi.c, as a foot controller has it: not let in, let in and subscribed (the whole state), its program
  changes and scenes in every style, the pedal's answers that keep its lights right, an echo of the pedal's own message, a change made
  on the pedal, unsubscribed, the link lost and another one.

Answered here and not run: the radio, the application's attribute server with its permission checks (a link that is not encrypted
does not reach 18 and 19 at all), pairing, the stack's queue of notifications. Nothing of this is a hardware test.

Usage, from the repository root:
    python -B tools/check_mini_ble_central.py BUILD [--seed N] [--rounds N]
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product. The exit code is 1 when a check fails.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_midi as midi  # noqa: E402
import check_mini_transports as transports  # noqa: E402

SERVICE, IO = '03b80e5a-ede8-4b33-a751-6ce34ec4c700', '7772e5db-3868-4112-a1a9-f2669d106bf3'
EDITOR = '6e400001-b5a3-f393-e0a9-e50e24dcca9e'
PRIMARY, SECONDARY, CHARACTERISTIC, CCC = 0x2800, 0x2801, 0x2803, 0x2902
READ, WRITE_WITHOUT_RESPONSE, NOTIFY = 0x02, 0x04, 0x10
CHANNEL = {0x8: 2, 0x9: 2, 0xa: 2, 0xb: 2, 0xc: 1, 0xd: 1, 0xe: 2}           # data bytes of each kind of channel message
COMMON = {0xf1: 1, 0xf2: 2, 0xf3: 1, 0xf6: 0}                                # and of system common
REAL_TIME = (0xf8, 0xfa, 0xfb, 0xfc, 0xfe)
STYLES = ('each', 'running', 'running-timed')
MTUS = (23, 24, 27, 50, 67, 104, 185, 247, 517)
VALUE, SUBSCRIPTION, SECOND_LINK = 18, 19, 0x41


def uuid(raw):
    """A UUID as ATT carries it (least significant byte first): 16 bits as a number, 128 bits as text."""
    raw = bytes(raw)
    if len(raw) == 2:
        return raw[0] | raw[1] << 8
    h = raw[::-1].hex()
    return f'{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}'


# --- discovery (Core Specification, Volume 3, Part F 3.4.3 and 3.4.4, Part G 4.4 to 4.7) ---

class Server:
    """What an attribute server answers a client's discovery, from a table's attributes (handle, flags, UUID, value): a page of as many
    entries as ATT_MTU takes, all of one length; a service's group up to the attribute before the next service, the last one's to 0xFFFF."""

    def __init__(self, attributes, mtu=23):
        self.attrs, self.mtu = [(h, uuid(u), bytes(v)) for h, _, u, v in attributes], mtu

    def group_end(self, k):
        return next((h - 1 for h, t, _ in self.attrs[k + 1:] if t in (PRIMARY, SECONDARY)), 0xFFFF)

    def page(self, entries, size):
        out = []
        for e in entries:
            if out and size(e) != size(out[0]) or 2 + size(e) * (len(out) + 1) > self.mtu:
                break
            out.append(e)
        return out

    def read_by_group_type(self, start, end, kind):
        found = [(h, self.group_end(k), v) for k, (h, t, v) in enumerate(self.attrs) if start <= h <= end and t == kind]
        return self.page(found, lambda e: 4 + len(e[2]))

    def read_by_type(self, start, end, kind):
        return self.page([(h, v) for h, t, v in self.attrs if start <= h <= end and t == kind], lambda e: 2 + len(e[1]))

    def find_information(self, start, end):
        return self.page([(h, t) for h, t, _ in self.attrs if start <= h <= end], lambda e: 4 if isinstance(e[1], int) else 18)


def discover(server):
    """A client's discovery of everything, page by page: the primary services, their characteristics, their descriptors; and how many
    requests it took."""
    services, asked, start = [], 0, 1
    while start <= 0xFFFF:
        page = server.read_by_group_type(start, 0xFFFF, PRIMARY)
        asked += 1
        if not page:
            break
        services += [{'uuid': uuid(v), 'start': h, 'end': end, 'characteristics': []} for h, end, v in page]
        start = page[-1][1] + 1
    for s in services:
        chars, start = [], s['start']
        while start <= s['end']:
            page = server.read_by_type(start, s['end'], CHARACTERISTIC)
            asked += 1
            if not page:
                break
            chars += [{'declaration': h, 'properties': v[0], 'value': v[1] | v[2] << 8, 'uuid': uuid(v[3:]), 'descriptors': []} for h, v in page]
            start = page[-1][0] + 1
        for k, c in enumerate(chars):
            last, start = chars[k + 1]['declaration'] - 1 if k + 1 < len(chars) else s['end'], c['value'] + 1
            while start <= last:
                page = server.find_information(start, last)
                asked += 1
                if not page:
                    break
                c['descriptors'] += page
                start = page[-1][0] + 1
        s['characteristics'] = chars
    return services, asked


def structures(data):
    """The structures of advertising data (Core Specification Supplement, Part A): {type: data}, or None when they do not add up."""
    out, k = {}, 0
    while k < len(data):
        n = data[k]
        if not n or k + 1 + n > len(data):
            return None
        out[data[k + 1]] = bytes(data[k + 2:k + 1 + n])
        k += 1 + n
    return out


# --- the packet (the Specification for MIDI over Bluetooth Low Energy 1.0) ---

def size_of(status):
    return COMMON[status] if status in COMMON else CHANNEL.get(status >> 4, 0) if status < 0xf0 else 0


class Writer:
    """A controller's packets: messages (time in milliseconds, bytes of a whole message) in the order they happen, in a style:
    'each' a time and a status before every message; 'running' running status inside a packet, without a time when the time is the
    same; 'running-timed' running status with a time before each. Real time may go inside the message before it (between its data)
    or inside SysEx; SysEx goes on into the next packets. A packet holds ATT_MTU - 3 bytes. Running status starts again in each packet,
    and a packet holds less than 128 milliseconds, so that its times are read without doubt. order: the messages as a receiver
    completes them."""

    def __init__(self, mtu, style, rng):
        self.most, self.style, self.rng = mtu - 3, style, rng
        self.packets, self.order, self.cur, self.seen = [], [], None, Counter()

    def head(self, time):
        if self.cur:
            self.packets.append(bytes(self.cur))
        self.cur, self.first, self.last, self.running, self.after_data = bytearray([0x80 | time >> 7 & 0x3f]), time, None, None, False

    def room(self, n, time):
        if self.cur is None or len(self.cur) + n > self.most or (time - self.first) & 0x1fff >= 128:
            self.head(time)
            return True
        return False

    def stamp(self, time):
        self.cur.append(0x80 | time & 0x7f)
        self.last = time

    def write(self, messages):
        k = 0
        while k < len(messages):
            m, t = messages[k][1], messages[k][0] & 0x1fff
            then = messages[k + 1][1] if k + 1 < len(messages) else None
            real_time_next = then is not None and then[0] in REAL_TIME
            if m[0] == 0xf0:
                inside = real_time_next and self.rng.random() < 0.5
                self.sysex(t, m, then if inside else None)
                k += 2 if inside else 1
                continue
            inside = real_time_next and len(m) == 3 and self.rng.random() < 0.3
            running = self.style != 'each' and m[0] < 0xf0 and self.cur is not None and m[0] == self.running
            timed = not (running and self.style == 'running' and self.last == t and self.after_data)
            if self.room((len(m) - running) + timed + 2 * inside, t):
                running, timed = False, True                            # a new packet: no running status
            body = m[1:] if running else m
            if running:
                self.seen['running status after a time' if timed else 'running status straight after the data'] += 1
            if timed:
                self.stamp(t)
            if inside:
                self.seen['real time inside a message'] += 1
                self.cur += body[:-1]
                self.stamp(t)
                self.cur += then
                self.cur += body[-1:]
                self.order += [then, m]
                k += 2
            else:
                self.cur += body
                self.order.append(m)
                k += 1
            if m[0] < 0xf0:
                self.running, self.after_data = m[0], True
            elif m[0] in REAL_TIME:
                self.after_data = False
            else:
                self.running, self.after_data = None, False
        if self.cur:
            self.packets.append(bytes(self.cur))
            self.cur = None
        return self.packets

    def sysex(self, t, m, real_time):
        """F0 and its data in what is left of this packet and the next ones, a real time message perhaps among them, then F7 after a time."""
        data = m[1:-1]
        cut = self.rng.randrange(len(data) + 1) if real_time else None
        self.room(2, t)
        self.stamp(t)
        self.cur.append(0xf0)
        for i in range(len(data) + 1):
            if i == cut:
                self.seen['real time inside SysEx'] += 1
                self.room(2, t)
                self.stamp(t)
                self.cur += real_time
                self.order.append(real_time)
            if i == len(data):
                break
            if len(self.cur) + 1 > self.most:
                self.head(t)                                            # SysEx goes on: the next packet begins with its data
                self.seen['SysEx going on in the next packet'] += 1
            self.cur.append(data[i])
        self.room(2, t)
        self.stamp(t)
        self.cur.append(0xf7)
        self.order.append(m)
        self.running, self.after_data = None, False


class Reader:
    """A strict reader of packets: their messages with their times (13 bits), and every departure from the format. SysEx, and the
    running status of a packet, do not outlive it except SysEx, which goes on into the next."""

    def __init__(self):
        self.sysex = None

    def read(self, packet):
        out, errors = [], []
        packet = bytes(packet)
        if len(packet) < 2 or packet[0] & 0xc0 != 0x80:
            return out, ['no head']
        high, last, time, running, k = packet[0] & 0x3f, None, None, None, 1
        after_message = False

        def stamp(b):
            nonlocal high, last, time
            if last is not None and (b & 0x7f) < last:
                high = (high + 1) & 0x3f
            last = b & 0x7f
            time = high << 7 | last

        def data(n):
            """n data bytes from k on, a time and a real time message perhaps among them."""
            nonlocal k
            got = []
            while len(got) < n:
                if k >= len(packet):
                    errors.append(f'{k}: the message ends with the packet')
                    return None
                b = packet[k]
                if b & 0x80:
                    if k + 1 < len(packet) and packet[k + 1] in REAL_TIME:
                        stamp(b)
                        out.append((time, bytes([packet[k + 1]])))
                        k += 2
                        continue
                    errors.append(f'{k}: {b:#04x} where a data byte belongs')
                    return None
                got.append(b)
                k += 1
            return got

        if self.sysex is not None:
            while k < len(packet) and packet[k] < 0x80:
                self.sysex.append(packet[k])
                k += 1
        while k < len(packet):
            b = packet[k]
            if not b & 0x80:
                if self.sysex is not None:
                    self.sysex.append(b)
                    k += 1
                elif running and after_message:
                    got = data(CHANNEL[running >> 4])
                    if got is None:
                        break
                    out.append((time, bytes([running, *got])))
                else:
                    errors.append(f'{k}: a data byte without a time, and no message before it to run on from')
                    break
                continue
            stamp(b)
            k += 1
            if k == len(packet):
                errors.append(f'{k}: a time with nothing after it')
                break
            s = packet[k]
            after_message = False
            if s in REAL_TIME:
                out.append((time, bytes([s])))
                k += 1
                continue
            if s == 0xf7:
                if self.sysex is None:
                    errors.append(f'{k}: the end of SysEx without its beginning')
                else:
                    out.append((time, bytes([0xf0, *self.sysex, 0xf7])))
                    self.sysex = None
                running = None
                k += 1
                continue
            if self.sysex is not None:
                errors.append(f'{k}: {s:#04x} inside SysEx')
                self.sysex = None
            if s == 0xf0:
                self.sysex, running = [], None
                k += 1
                continue
            if s & 0x80:
                if s >= 0xf0 and s not in COMMON:
                    errors.append(f'{k}: {s:#04x} is no message')
                    break
                k += 1
                got = data(size_of(s))
                if got is None:
                    break
                out.append((time, bytes([s, *got])))
                running = s if s < 0xf0 else None
            else:
                if not running:
                    errors.append(f'{k}: running status with no status before it')
                    break
                got = data(CHANNEL[running >> 4])
                if got is None:
                    break
                out.append((time, bytes([running, *got])))
            after_message = running is not None
        return out, errors


def messages_of(stream):
    """The messages a receiver reads from a stream of MIDI bytes: running status, real time anywhere, SysEx whole."""
    out, running, cur, need, sysex = [], None, [], 0, None
    for b in stream:
        if b in REAL_TIME:
            out.append(bytes([b]))
        elif b == 0xf0:
            sysex, running, cur = [0xf0], None, []
        elif b == 0xf7:
            if sysex is not None:
                out.append(bytes(sysex + [0xf7]))
            sysex = None
        elif b & 0x80:
            sysex, cur, need = None, [b], size_of(b)
            running = b if b < 0xf0 else None
            if not need:
                out.append(bytes(cur))
                cur = []
        elif sysex is not None:
            sysex.append(b)
        else:
            if not cur and running:
                cur, need = [running], size_of(running)
            if cur:
                cur.append(b)
                if len(cur) - 1 == need:
                    out.append(bytes(cur))
                    cur = []
    return out


def random_messages(rng, n, start_ms):
    """Messages a controller might send, in time: every kind of channel message, system common, real time, SysEx."""
    out, ms = [], start_ms
    status = None
    for _ in range(n):
        ms += rng.choice((0, 0, 0, 1, 3, 20, 90))
        r = rng.random()
        if r < 0.65:
            if status is None or rng.random() < 0.4:
                status = rng.choice(list(CHANNEL)) << 4 | rng.randrange(16)
            m = bytes([status, *(rng.randrange(128) for _ in range(CHANNEL[status >> 4]))])
        elif r < 0.8:
            m = bytes([rng.choice(REAL_TIME)])
        elif r < 0.9:
            s = rng.choice(list(COMMON))
            m = bytes([s, *(rng.randrange(128) for _ in range(COMMON[s]))])
        else:
            m = bytes([0xf0, *(rng.randrange(128) for _ in range(rng.choice((0, 1, 5, 30, 70, 300))))]) + b'\xf7'
        out.append((ms, m))
    return out


# --- the pedal ---

class Pedal(transports.Air):
    """The pedal's Bluetooth MIDI with a chain of three blocks, three scenes, and its cable's port off."""

    def __init__(self, build):
        super().__init__(build)
        for number in (2, 8, 4):
            self.add(number)
        for k in (0, 1, 2):
            self.say(f'SNAPSAVE {k}')
        self.setting(midi.G_SCENE, -1)
        for s in (0, 1, 2):
            self.run('slot_commands_enable_command', s, 1)
        self.turns(600)

    def heard(self, turns=4, link=None):
        """What the pedal notified in the next turns, read strictly: (messages, errors, pieces)."""
        for _ in range(turns):
            self.turn()
        pieces = self.notified()
        reader, out, errors = Reader(), [], []
        for _, handle, data, _ in pieces:
            if handle != VALUE:
                errors.append(f'a notification of {handle}')
            got, wrong = reader.read(data)
            out += [m for _, m in got]
            errors += wrong
        return out, errors, [data for _, _, data, _ in pieces]


def hexes(messages):
    return [m.hex() for m in messages]


def check(build, seed=8, rounds=120):
    rows = []

    def row(name, good, seen=None):
        seen = json.loads(json.dumps(seen, default=lambda o: o.hex() if isinstance(o, (bytes, bytearray)) else str(o)))
        rows.append({'check': name, 'held': bool(good), 'seen': seen})

    rng = random.Random(seed)
    p = Pedal(build)

    # discovery
    table, end = transports.attributes(p.mem.read(p.where['hyperrig_att_table'], 512))
    found = {}
    for mtu in (23, 185):
        services, asked = discover(Server(table, mtu))
        found[mtu] = (services, asked)
    services, asked = found[23]
    by_uuid = {s['uuid']: s for s in services}
    handles = [h for h, _, _, _ in table]
    row('the table: handles 1 to 19, one after the other, then its end', handles == list(range(1, 20)) and end is not None, handles)
    row('a client finds the same services and characteristics a page at a time (ATT_MTU 23) as with ATT_MTU 185',
        found[23][0] == found[185][0] and found[23][1] > found[185][1], {'requests': [found[23][1], found[185][1]]})
    midi_service = by_uuid.get(SERVICE)
    chars = midi_service['characteristics'] if midi_service else []
    io = chars[0] if chars else {}
    attrs = {h: (uuid(u), v) for h, _, u, v in table}
    row('discovery finds the MIDI service, the last one, from 16 to the end', midi_service is not None and midi_service['start'] == 16 and
        midi_service['end'] == 0xFFFF and services[-1] is midi_service, [(s['uuid'], s['start'], s['end']) for s in services])
    row('its one characteristic is MIDI I/O, read, written without response and notified, as the specification asks; its value at 18 has '
        'that UUID too', len(chars) == 1 and io.get('uuid') == IO and io['properties'] & (READ | WRITE_WITHOUT_RESPONSE | NOTIFY) ==
        READ | WRITE_WITHOUT_RESPONSE | NOTIFY and io['value'] == VALUE and attrs[VALUE][0] == IO,
        [{k: v for k, v in c.items()} for c in chars])
    row('its descriptor is the subscription (0x2902) at 19, and there is no other', io.get('descriptors') == [(SUBSCRIPTION, CCC)], io.get('descriptors'))
    editor = by_uuid.get(EDITOR)
    editor_chars = [(c['declaration'], c['value'], c['properties'], c['descriptors']) for c in editor['characteristics']] if editor else None
    row("the editor's service is where it was (4 to 11), its lines at 6 and 8, 8's subscription at 9, the pairing characteristic at 11",
        editor is not None and (editor['start'], editor['end']) == (4, 11) and [(d, v) for d, v, _, _ in editor_chars] == [(5, 6), (7, 8), (10, 11)] and
        editor_chars[1][3] == [(9, CCC)], editor_chars)
    gatt = by_uuid.get(0x1801)
    row('the GATT service now ends at 15, before the MIDI service (it went to the end before): a computer that keeps the list of a '
        'pedal it paired with before must find it again', gatt is not None and (gatt['start'], gatt['end']) == (12, 15), gatt and (gatt['start'], gatt['end']))
    n, sub = p.att_read(SUBSCRIPTION)
    row('a client reads the value of 18 and gets nothing, and 19 (not subscribed yet)', p.att_read(VALUE)[0] == 0 and (n, sub) == (2, bytes(2)), [n, sub])

    # the advertisement, as a controller that looks for the MIDI service reads it
    name = b'HyperRig AB12'
    said = transports.advertised(build, name)
    adv, answer = structures(said.get('advertise', b'')), structures(said.get('answer', b''))
    listed = [uuid(adv[7][k:k + 16]) for k in range(0, len(adv[7]), 16)] if adv and 7 in adv else []
    row("the advertisement: well formed, at most 31 bytes, general discoverable and LE only (flags 0x06), the complete list of 128-bit "
        "services is the MIDI service that discovery finds; the answer to a scan has the complete name", adv is not None and
        len(said['advertise']) <= 31 and adv.get(1) == b'\x06' and listed == [SERVICE] and midi_service is not None and answer is not None and
        len(said['answer']) <= 31 and answer.get(9) == name, {k: v.hex() for k, v in said.items()})

    # the coder itself: what it writes, it reads back
    wrong = []
    for k in range(rounds):
        msgs = random_messages(rng, rng.randrange(1, 40), rng.randrange(1 << 16))
        w = Writer(rng.choice(MTUS), rng.choice(STYLES), rng)
        packets, reader, got, errors = w.write(msgs), Reader(), [], []
        for pk in packets:
            m, e = reader.read(pk)
            got += [x for _, x in m]
            errors += e
        if got != w.order or errors or any(len(pk) > w.most for pk in packets):
            wrong.append({'round': k, 'errors': errors, 'got': hexes(got)[:6], 'want': hexes(w.order)[:6]})
    row(f"the controller's coder reads back what it wrote, in {rounds} random streams of every style and ATT_MTU", not wrong, wrong[:3])

    # in: the controller's packets into ble_midi.c, what midi.c is given
    p.catch()
    wrong, styles, total, seen = [], set(), 0, Counter()
    for k in range(rounds):
        msgs = random_messages(rng, rng.randrange(1, 40), rng.randrange(1 << 16))
        style, mtu = rng.choice(STYLES), rng.choice(MTUS)
        w = Writer(mtu, style, rng)
        given, bytes_in = 0, 0
        p.events.clear()
        for pk in w.write(msgs):
            given += p.ble(pk)
        stream = transports.stream(p.events)
        got = messages_of(stream)
        total += len(w.order)
        styles.add(style)
        seen += w.seen
        if got != w.order:
            wrong.append({'round': k, 'style': style, 'mtu': mtu, 'got': hexes(got)[:8], 'want': hexes(w.order)[:8], 'packets': [pk.hex() for pk in w.packets[:2]]})
        elif given != len(stream):
            wrong.append({'round': k, 'given': given, 'bytes': len(stream)})
    row(f'in: {rounds} random streams ({total} messages: every channel message, system common, real time also inside a message and inside '
        'SysEx, SysEx over several packets) in every style and ATT_MTU from 23 to 517; midi.c is given every message, in order',
        not wrong and styles == set(STYLES) and len(seen) == 5, {'wrong': wrong[:3], 'covered': dict(seen)})
    p.catch(False)

    # out: what midi.c sends, notified at random ATT_MTU and times, read strictly
    wrong = []
    for k in range(rounds):
        events, want = [], []
        for _ in range(rng.randrange(1, 17)):
            if rng.random() < 0.15:
                events.append(bytes(4))
                continue
            st = rng.choice(list(CHANNEL)) << 4 | rng.randrange(16)
            data = [rng.randrange(128) for _ in range(CHANNEL[st >> 4])]
            events.append(bytes([st >> 4, st, *data]).ljust(4, b'\0'))
            want.append(bytes([st, *data]))
        mtu, ms = rng.choice(MTUS), rng.randrange(1 << 32)
        p.half(transports.MTU, mtu)
        p.mem.write(transports.SCRATCH, b''.join(events))
        sent = p.run('hyperrig_ble_midi_send', transports.SCRATCH, 4 * len(events), ms)
        pieces = [c for c in p.notified()]
        reader, got, errors, times = Reader(), [], [], set()
        for _, handle, data, _ in pieces:
            m, e = reader.read(data)
            got += [x for _, x in m]
            times |= {t for t, _ in m}
            errors += e
        most = min(64, mtu - 3)
        if (got != want or errors or times - {ms & 0x1fff} or sent != sum(len(d) for _, _, d, _ in pieces) or
                any(len(d) > most or h != VALUE for _, h, d, _ in pieces)):
            wrong.append({'round': k, 'mtu': mtu, 'ms': ms, 'errors': errors, 'got': hexes(got), 'want': hexes(want),
                          'pieces': [d.hex() for _, _, d, _ in pieces]})
    p.half(transports.MTU, 23)
    row(f'out: {rounds} random packets of events (every channel message, events of nothing among them) at random ATT_MTU and times; every '
        'notification is read strictly, holds what the link takes (at most 64 bytes), has the time of the turn, and together they are the '
        'messages in order', not wrong, wrong[:3])

    rows += session(build, rng)
    return rows


def session(build, rng):
    """A foot controller's session through midi.c, the cable's port off."""
    rows = []

    def row(name, good, seen=None):
        seen = json.loads(json.dumps(seen, default=lambda o: o.hex() if isinstance(o, (bytes, bytearray)) else str(o)))
        rows.append({'check': name, 'held': bool(good), 'seen': seen})

    p = Pedal(build)
    p.notified()

    def send(*messages, style='each', mtu=23, link=0x40):
        w = Writer(mtu, style, rng)
        for pk in w.write([(p.now, bytes(m)) for m in messages]):
            p.att_write(VALUE, pk, link=link)
        return w.packets

    def did(kind):
        return [d[1] for d in p.did if d[0] == kind]

    # connected, not let in
    p.key = 0
    p.did.clear()
    p.att_write(SUBSCRIPTION, [1, 0])
    send((0xc0, 5))
    heard, errors, _ = p.heard()
    row('not let in (not paired): a subscription brings nothing, and its program change is not done', not heard and not did('preset'), [hexes(heard), p.did])

    # let in: the whole state
    p.key = 1
    p.att_write(SUBSCRIPTION, [1, 0])
    heard, errors, pieces = p.heard()
    want = ['c000', 'b01500', 'b01800', 'b01600', 'b0667f', 'b0677f', 'b0687f']
    row('let in and subscribed: the whole state, read strictly: the preset, bypass, the amp, the tuner and each block (ATT_MTU 23: pieces '
        'of at most 20 bytes)', hexes(heard) == want and not errors and all(len(x) <= 20 for x in pieces), [hexes(heard), errors, [x.hex() for x in pieces]])
    n, sub = p.att_read(SUBSCRIPTION)
    row('the subscription reads back', (n, sub) == (2, bytes([1, 0])), sub)

    # its program changes and scenes, in every style
    p.half(transports.MTU, 185)
    p.turns(600)
    p.notified()
    seen, wrong = {}, []
    for k, style in enumerate(STYLES):
        preset = 3 + k
        p.did.clear()
        send((0xc0, preset), style=style, mtu=185)
        heard, errors, pieces = p.heard(turns=4)
        p.turns(600)
        p.notified()
        scene_heard = []
        for scene in (1, 2, 0):
            send((0xb0, 20, (scene + 1) % 3), (0xb0, 20, scene), style=style, mtu=185)
            got, e, _ = p.heard(turns=4)
            scene_heard.append((p.setting(midi.G_SCENE), hexes(got)[-1:], e))
            p.turns(600)
            p.notified()
        seen[style] = {'did': list(p.did), 'told': hexes(heard), 'errors': errors, 'scenes': scene_heard}
        if (did('preset') != [preset] or not hexes(heard) or hexes(heard)[0] != f'c0{preset:02x}' or errors or len(pieces) != 1 or
                [x[:2] for x in scene_heard] != [(1, ['b01401']), (2, ['b01402']), (0, ['b01400'])] or any(x[2] for x in scene_heard)):
            wrong.append(style)
    row('its program change loads the preset, and two scenes in one packet (the second with running status in two styles) end on the second, '
        'in every style; each is told back at once, so its lights follow (ATT_MTU 185: one notification)', not wrong, seen)

    # a program change and two scenes in one packet, with running status and clock among them
    p.did.clear()
    send((0xf8,), (0xc0, 9), (0xf8,), (0xb0, 20, 2), (0xb0, 20, 1), style='running', mtu=185)
    heard, errors, _ = p.heard(turns=6)
    row('a program change and two scenes in one packet, clock among them: the preset and the last scene are done',
        did('preset') == [9] and p.setting(midi.G_SCENE) == 1 and not errors, [p.did, p.setting(midi.G_SCENE), hexes(heard)])
    p.turns(600)
    p.notified()

    # an echo of the pedal's own message
    p.setting(midi.G_PRESET, 6)
    heard, errors, _ = p.heard(turns=2)
    p.did.clear()
    send(*[bytes.fromhex(m) for m in hexes(heard)])
    p.heard(turns=3)
    row("a change on the pedal is told (the preset); the controller's echo of it, straight back, is not taken", hexes(heard)[:1] == ['c006'] and
        not did('preset'), [hexes(heard), p.did])
    p.turns(600)
    p.notified()
    p.run('slot_commands_enable_command', 1, 0)
    heard, errors, _ = p.heard(turns=12)
    row('a block switched on the pedal is told', 'b06700' in hexes(heard) and not errors, hexes(heard))

    # unsubscribed
    p.att_write(SUBSCRIPTION, [0, 0])
    p.setting(midi.G_PRESET, 12)
    heard, _, _ = p.heard()
    p.did.clear()
    send((0xc0, 14))
    p.heard()
    row('unsubscribed: nothing is told, and what it sends is still done', not heard and did('preset') == [14], [hexes(heard), p.did])
    p.att_write(SUBSCRIPTION, [1, 0])
    heard, errors, _ = p.heard()
    row('subscribed again: the whole state again', hexes(heard)[:1] == ['c00e'] and not errors, hexes(heard))

    # the link lost, another one
    p.link(0)
    p.setting(midi.G_PRESET, 15)
    heard, _, _ = p.heard()
    p.link(SECOND_LINK)
    p.setting(midi.G_PRESET, 16)
    later, _, _ = p.heard()
    p.did.clear()
    send((0xc0, 17), link=SECOND_LINK)
    p.heard()
    taken = did('preset')
    p.att_write(SUBSCRIPTION, [1, 0], link=SECOND_LINK)
    again, errors, _ = p.heard()
    row('the link lost: nothing told; another link that is in: nothing told until it subscribes, its program change done; subscribed, the '
        'whole state', not heard and not later and taken == [17] and hexes(again)[:1] == ['c011'] and not errors,
        [hexes(heard), hexes(later), taken, hexes(again)])

    # more MIDI in one packet than midi.c's row holds
    p.turns(600)
    p.notified()
    done = {}
    for style in ('each', 'running'):
        before = p.told()[3]
        w = Writer(247, style, rng)
        packets = w.write([(p.now, bytes((0xb0, 7, v))) for v in range(60)])
        for pk in packets:
            p.att_write(VALUE, pk, link=SECOND_LINK)
        p.turns(400, step=20)
        done[style] = (len(packets), len(packets[0]), p.told()[3] - before)
    row("more MIDI in one packet than midi.c's row holds (eight rows of sixteen bytes), as ble_midi.c says: 60 controllers of a link of "
        'ATT_MTU 247, each after a time, are 180 bytes of MIDI; the first 42 are done, the rest of the packet is lost. With running status '
        'they are 121 bytes, and all are done', done == {'each': (1, 241, 42), 'running': (1, 123, 60)}, done)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('--seed', type=int, default=8)
    parser.add_argument('--rounds', type=int, default=120)
    args = parser.parse_args(argv)
    rows = check(args.build, args.seed, args.rounds)
    manifest = json.loads((ROOT / args.build / 'build-manifest.json').read_bytes())
    report = {'build': manifest['product'], 'area_sha256': manifest['area_sha256'], 'device_io': False, 'hardware_test': False, 'seed': args.seed,
              'rounds': args.rounds, 'checks': rows, 'held': all(r['held'] for r in rows)}
    print(json.dumps(report, indent=1))
    return 0 if report['held'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
