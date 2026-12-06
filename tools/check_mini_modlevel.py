"""The level of the application's chorus, flanger, phaser and tremolo of a built product firmware (mini/product/modlevel.c), in the pi32v2
simulator. Offline; no device is opened.

The application's audio task runs whole blocks of 128 samples from the bytes of the firmware, as in tools/check_mini_places.py, with one of the
four in the chain, in mono and in stereo. Looked at:
- list      the four have a level, -12 to 12 dB and 0 at first, in the first row that had no meaning; with --before, every other line of the
            list is as in that build;
- 0 dB      the level's own code touches no sample and takes some ten instructions; with --before, the output of each of the four is the
            same samples as that build's, before and after the AMP block, in mono and in stereo;
- levels    every level by the code itself, sample for sample against its arithmetic; in the audio task, at -12, 6 and 12 dB, what the
            level's code is given and what it leaves, read from the memory each time the task calls it: once for a block of sound, given
            the samples the same run gives at 0 dB, left as those times the gain, on both channels of a block that was worked on two (a
            chorus, a tremolo set to stereo) and on one alone otherwise; and the pedal's output, both channels, the output of 0 dB times
            the gain within the rounding of what follows the block;
- moving    a level that changes goes there on a straight line over one block, sample for sample; a block that is off is as it came,
            whatever its level; one that comes on is at its level at once;
- stored    a record with a number beyond -12 to 12 in the level's row is read with it held at the end, as the application holds every knob;
            one that reached the block's memory past that reading is 0 dB;
            a preset stored with a level is read with it, and a scene keeps it; with --before, a preset that build stored is read with
            0, that build's own knob command leaves nothing but 0 in that row, and it plays a preset stored with a level as without;
- room      the instructions of a block, against the ticks the firmware counts while a level is not 0 dB; nothing of it comes from the flash;
- copy      with --copy, a whole copy of a pedal's flash: no preset in it has anything but 0 in the level's row of one of the four.
Nothing of this is a hardware or audio test: how a level sounds, and the processor's time, are not simulated.

Usage, from the repository root:
    python -B tools/check_mini_modlevel.py BUILD [--before BUILD] [--copy FLASH]
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product; --before: one from before the levels."""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_places as places  # noqa: E402
import check_mini_scenes as scenes  # noqa: E402

BLOCK, UNITY, LIMIT, COST = 128, 1 << 16, (1 << 27) - 1, 620
FOUR = {'chorus': (11, 6), 'flanger': (12, 6), 'phaser': (13, 5), 'tremolo': (14, 5)}            # the type, and the row of its level
GAINS = [round(10 ** (db / 20) * UNITY) for db in range(-12, 13)]
SCRATCH, OTHER, OBJECT = 0x01CF0000, 0x01CF1000, 0x01CF2000
HEAD = 40                                                # of a stored record, before the preset's part
TICK, CYCLES = 6, 2.1


def gain(db):
    return GAINS[db + 12]


def held(v):
    return max(-LIMIT, min(LIMIT, v))


def scaled(samples, db):
    """What the level makes of these samples at rest: each held, times the gain less its last 16 bits, held."""
    g = gain(db)
    return [held(held(x) * g >> 16) for x in samples]


def moved(samples, was, to):
    """The block in which the level goes from one gain to another: on a straight line, the last sample at the new one."""
    step = int((gain(to) - gain(was)) / len(samples))
    g = gain(to) - step * len(samples)
    out = []
    for x in samples:
        g += step
        out.append(held(held(x) * g >> 16))
    return out


def listing(p):
    """The list of the effects as the console sends it: {name: its rows}."""
    p.panel.lines.clear()
    p.run('console_reports_effect_table', limit=3_000_000)
    out, name = {}, None
    for line in ''.join(p.panel.lines).split('\n'):
        if line.startswith('FXT ') and line[4:5].isdigit():
            name = line.split()[2]
            out[name] = [line]
        elif line.startswith('FXT  ') and name:
            out[name].append(line)
    return out


class Pedal(places.Places):
    def level(self, ident, name, db):
        return self.say(f'FXP {ident} {FOUR[name][1]} {db}')

    def row(self, ident, name):
        return struct.unpack('<h', self.mem.read(self.object(ident) + 70 + 2 * FOUR[name][1], 2))[0]

    def play_all(self, blocks, first=0):
        """Each block's (left, right), one after the other."""
        return [self.frame(places.signal(k)) for k in range(first, first + blocks)]

    def by_itself(self, kind, row, db, left, right=None, two=0, clock=None):
        """The level's own code on these samples, with an object of this kind at place 3: (left, right, instructions)."""
        at = self.where[places.EFFECTS] + 3 * 480
        self.mem.write(at, bytes([kind]) + bytes(479))
        self.mem.write(at + 70 + 2 * row, struct.pack('<h', db))
        self.mem.write(self.where[places.CONTROL] + 10, bytes([two]))
        if clock is not None:
            self.mem.write(self.where[places.STEREO] + 20, struct.pack('<i', clock))
        self.mem.write(SCRATCH, struct.pack(f'<{len(left)}i', *left))
        if right is not None:
            self.mem.write(OTHER, struct.pack(f'<{len(right)}i', *right))
        start = self.cpu.steps
        self.run('hyperrig_modlevel_sound', at, SCRATCH, len(left), OTHER if right is not None else 0)
        steps = self.cpu.steps - start
        self.mem.write(self.where[places.CONTROL] + 10, bytes(1))
        return (list(struct.unpack(f'<{len(left)}i', self.mem.read(SCRATCH, 4 * len(left)))),
                list(struct.unpack(f'<{len(right)}i', self.mem.read(OTHER, 4 * len(right)))) if right is not None else None, steps)


class Tap:
    """What the level's code is given and what it leaves, each time the audio task calls it: read from the memory at its first instruction
    and at the one it returns to. The code itself runs as it is."""

    def __init__(self, p):
        self.p, self.calls, self.open = p, [], None
        self.entry, self.kept = p.where['hyperrig_modlevel_sound'], p.cpu.step
        p.cpu.step = self.step

    def words(self, at, n):
        return list(struct.unpack(f'<{n}i', self.p.mem.read(at, 4 * n)))

    def step(self):
        p, cpu = self.p, self.p.cpu
        if cpu.pc == self.entry:
            obj, left, count, right = cpu.R[:4]
            two = bool(right and p.mem.read(p.where[places.CONTROL] + 10, 1)[0])        # as the code itself decides
            self.open = (cpu.rets, obj, left, count, right, two, self.words(left, count), self.words(right, count) if right else None)
        elif self.open and cpu.pc == self.open[0]:
            _, obj, left, count, right, two, a, b = self.open
            self.calls.append({'kind': p.mem.read(obj, 1)[0], 'count': count, 'two': two, 'before': (a, b),
                               'after': (self.words(left, count), self.words(right, count) if right else None)})
            self.open = None
        return self.kept()

    def of(self, kind):
        return [c for c in self.calls if c['kind'] == kind]


def near(out, flat, db):
    """The pedal's output at a level against its output at 0 dB: the gain, within the rounding of what follows the block."""
    g = gain(db)
    most = 2 * (g >> 16) + 3
    return all(abs(a - (b * g >> 16)) <= most for (l1, r1), (l0, r0) in zip(out, flat) for one_, zero in ((l1, l0), (r1, r0)) for a, b in zip(one_, zero))


def one(build, name, bank, stereo, db=None, setup=(), ahead=()):
    """A pedal with one of the four in this section, behind the blocks named ahead, set up, and its level set before any sound."""
    p = Pedal(build, stereo)
    for other in ahead:
        p.fxa(bank, other)
    ident = p.fxa(bank, name)
    for line in setup:
        p.say(line.format(id=ident))
    if db is not None:
        p.level(ident, name, db)
    return p, ident


def check(build, before=None, copy=None):
    rows = []

    def row(name, good, seen=None):
        rows.append({'check': name, 'held': bool(good), 'seen': seen})
        print('   ok  ' if good else '   FAIL', name, '' if good else json.dumps(seen, default=repr)[:900], flush=True)

    # --- the list ---
    p = Pedal(build)
    here = listing(p)
    want = {'chorus': 'FXT  6 nivel_db -12..12 (0)', 'flanger': 'FXT  6 nivel_db -12..12 (0)', 'phaser': 'FXT  5 nivel_db -12..12 (0)', 'tremolo': 'FXT  5 nivel_db -12..12 (0)'}
    row('the chorus, the flanger, the phaser and the tremolo have a level, -12 to 12 dB and 0 at first, as their last row',
        all(here[n][-1] == line and len(here[n]) == 2 + FOUR[n][1] for n, line in want.items()) and not any('nivel_db' in x for x in here['vibrato']),
        {n: here[n][-2:] for n in want})
    if before:
        there = listing(Pedal(before))
        other = {n: (there.get(n), rows_) for n, rows_ in here.items() if (rows_[:-1] if n in want else rows_) != there.get(n)}
        row('every other line of the list is as in the build from before', set(here) == set(there) and not other, other)

    ends = {}
    for name, (kind, r_) in FOUR.items():
        at = p.run('preset_application_metadata', kind, r_)
        ends[name] = struct.unpack('<3h', p.mem.read(at, 6)) if at else None
    row('the application\'s own answer for that row, which MIDI\'s knobs and the ramps ask for a knob\'s ends, is -12 to 12 and 0 at first',
        all(v == (-12, 12, 0) for v in ends.values()), ends)

    # --- a block that is made, and its knob ---
    made = {}
    for name in FOUR:
        q, ident = one(build, name, 'Q', 0)
        first = q.row(ident, name)
        said = [(q.level(ident, name, db), q.row(ident, name)) for db in (7, -12, 12, 13, -13, 300)]
        made[name] = (first, said)
    row('a block that is made has 0 dB; its knob takes -12 to 12, and a number beyond is held at the end, as the application holds every knob',
        all(v[0] == 0 and v[1] == [(['FXP ok 7'], 7), (['FXP ok -12'], -12), (['FXP ok 12'], 12), (['FXP ok 12'], 12), (['FXP ok -12'], -12), (['FXP ok 12'], 12)]
            for v in made.values()), made)

    # --- 0 dB ---
    noise = [((i * 2654435761) & 0xFFFFFFF) - 0x8000000 for i in range(BLOCK)]
    loud = [((i * 40503) & 0x7FFFFFFF) - 0x40000000 for i in range(BLOCK)]
    p = Pedal(build)
    still = {name: p.by_itself(kind, r, 0, noise, noise, 1, clock=10 + kind) for name, (kind, r) in FOUR.items()}
    row('at 0 dB the level\'s code touches no sample, of either channel, and takes some ten instructions',
        all(v[0] == noise and v[1] == noise and v[2] < 60 for v in still.values()), {n: v[2] for n, v in still.items()})
    others = {kind: p.by_itself(kind, 6, 6, noise, noise, 1)[2] for kind in (2, 5, 15, 40)}
    row('for a block that is none of the four it is a few instructions, whatever is in that row', all(v < 12 for v in others.values()), others)
    if before:
        same = {}
        for name in FOUR:
            for bank, stereo in (('P', 0), ('Q', 0), ('Q', 100), ('P', 100)):
                a, b = one(build, name, bank, stereo)[0].play_all(5), one(before, name, bank, stereo)[0].play_all(5)
                same[f'{name} {bank} {"stereo" if stereo else "mono"}'] = a == b
        row('at 0 dB each of the four gives the same samples as the build from before: before and after the AMP block, in mono and in stereo', all(same.values()),
            [k for k, v in same.items() if not v])

    # --- every level, the code by itself ---
    wrong = []
    for db in range(-12, 13):
        for data in (noise, loud):
            out = p.by_itself(11, 6, db, data, data, 1, clock=2000 + 10 * db)      # a clock that is far from the last: a block that begins, at its level
            want = scaled(data, db) if db else data                               # 0 dB is no gain of 1: the samples are not looked at
            if out[0] != want or out[1] != want:
                wrong.append(db)
    row('each level from -12 to 12 dB is its gain on every sample of both channels, held within 2^27; 0 dB is the samples as they came, also those beyond 2^27',
        not wrong, wrong)
    mono = p.by_itself(12, 6, 6, noise, noise, 0, clock=500)
    row('a block that was worked on one channel leaves the other alone', mono[0] == scaled(noise, 6) and mono[1] == noise, mono[2])
    odd = {v: p.by_itself(13, 5, v, noise, noise, 1, clock=600 + 10 * k)[:2] == (noise, noise) for k, v in enumerate((13, -13, 100, -300, 32767, -32768))}
    row('a number that is not within -12 to 12 is 0 dB: the samples as they came', all(odd.values()), odd)
    steady = p.by_itself(14, 5, 6, noise, None, 0, clock=700)
    p.by_itself(14, 5, 6, noise, None, 0, clock=701)
    going = p.by_itself(14, 5, -3, noise, None, 0, clock=702)
    back = p.by_itself(14, 5, 0, noise, None, 0, clock=703)
    rest = p.by_itself(14, 5, 0, noise, None, 0, clock=704)
    row('a level that changes goes there on a straight line over one block, and at 0 dB again the samples are as they came',
        steady[0] == scaled(noise, 6) and going[0] == moved(noise, 6, -3) and back[0] == moved(noise, -3, 0) and rest[0] == noise, [going[2], back[2], rest[2]])
    again = p.by_itself(14, 5, 9, noise, None, 0, clock=900)
    row('a block that was off, or is new, begins at its level, not on the way from the one before', again[0] == scaled(noise, 9), again[2])
    quiet = [0] * BLOCK
    kinds = {'small': noise, 'beyond 2^27': loud, 'silence': quiet}
    rest_ = {k: p.by_itself(12, 6, 12, data, None, 0, clock=3000 + 10 * i)[2] for i, (k, data) in enumerate(kinds.items())}
    move_ = {}
    for i, (k, data) in enumerate(kinds.items()):
        p.by_itself(12, 6, -12, data, None, 0, clock=3100 + 10 * i)
        move_[k] = p.by_itself(12, 6, 12, data, None, 0, clock=3101 + 10 * i)[2]
    both_ = {k: p.by_itself(11, 6, 12, data, data, 1, clock=3200 + 10 * i)[2] for i, (k, data) in enumerate(kinds.items())}
    ticks = {k: math.ceil(v * CYCLES / TICK) for k, v in {'0 dB': still['chorus'][2], 'one channel at rest': max(rest_.values()), 'one channel moving': max(move_.values()),
                                                           'two channels': max(both_.values())}.items()}
    row(f'the instructions of a block, the longest of small samples, samples beyond 2^27 and silence: at 0 dB some ten ticks, a channel no more than the {COST} that '
        'the firmware counts for it', ticks['0 dB'] < 20 and max(ticks['one channel at rest'], ticks['one channel moving']) <= COST and ticks['two channels'] <= 2 * COST,
        [ticks, rest_, move_, both_])
    print('   ticks of a block', json.dumps(ticks), flush=True)

    # nothing of it from the flash
    seen, watched = set(), {'steps': 0, 'reads': 0}
    kept_read, kept_step, cpu = p.cpu.mem.read, p.cpu.step, p.cpu
    first = p.where['hyperrig_modlevel_sound']

    def step():
        watched['steps'] += 1
        if 0x02000000 <= cpu.pc < 0x03000000:
            seen.add(('instruction', hex(cpu.pc)))
        return kept_step()

    def read(address, n):
        watched['reads'] += 1
        if 0x02000000 <= address < 0x03000000:
            seen.add(('read', hex(address)))
        return kept_read(address, n)

    cpu.mem.read, cpu.step = read, step
    try:
        p.by_itself(11, 6, 5, noise, noise, 1, clock=1100)
        p.by_itself(11, 6, -5, noise, noise, 1, clock=1101)
        sound = dict(watched), set(seen)
        seen.clear()
        p.run('hyperrig_modlevel_cost')                    # not of the sound, and in the flash: the watch must see it
    finally:
        cpu.mem.read, cpu.step = kept_read, kept_step
    row('while it works nothing comes from the flash, neither an instruction nor a number; the same watch sees the flash under the code that counts its ticks',
        not sound[1] and sound[0]['steps'] > 2000 and sound[0]['reads'] > 500 and 0x01C00000 <= first < 0x02000000 and any(x[0] == 'instruction' for x in seen),
        [sound[0], sorted(sound[1])[:6], len(seen)])

    # --- in the audio task ---
    cases = [('chorus', 'Q', 100, (), ()), ('chorus', 'Q', 0, (), ()), ('chorus', 'P', 0, (), ()), ('chorus', 'P', 100, (), ()), ('chorus', 'Q', 100, ('FXP {id} 5 1',), ()),
             ('tremolo', 'Q', 100, ('FXP {id} 4 1',), ()), ('tremolo', 'Q', 100, (), ()), ('tremolo', 'Q', 0, ('FXP {id} 4 1',), ()), ('tremolo', 'P', 0, (), ()),
             ('flanger', 'Q', 100, (), ()), ('flanger', 'P', 0, (), ()), ('phaser', 'Q', 100, (), ()), ('phaser', 'P', 0, (), ()),
             ('chorus', 'Q', 100, ('FXP {id} 4 300',), ()), ('flanger', 'Q', 0, ('FXP {id} 5 300',), ()), ('phaser', 'Q', 0, ('FXP {id} 4 300',), ()),
             ('flanger', 'Q', 100, (), ('chorus',)), ('phaser', 'Q', 100, (), ('tremolo',)), ('chorus', 'Q', 100, (), ('flanger',)),
             ('tremolo', 'Q', 100, ('FXP {id} 4 1',), ('chorus',)), ('chorus', 'Q', 100, (), ('chorus',)), ('tremolo', 'P', 100, ('FXP {id} 4 1',), ('phaser',))]
    frames, off, worked = 4, [], {}

    def tapped(name, bank, stereo, db, setup, ahead):
        q, ident = one(build, name, bank, stereo, db, setup, ahead)
        tap = Tap(q)
        out = q.play_all(frames)
        mine = tap.of(FOUR[name][0])
        return out, mine[1::2] if name in ahead else mine, tap.calls            # behind one of its own kind, it is the second of each block of sound

    for name, bank, stereo, setup, ahead in cases:
        tag = f'{" ".join(ahead)}{" > " if ahead else ""}{name} {bank} {"stereo" if stereo else "mono"} {" ".join(setup).replace("{id} ", "")}'.strip()
        flat, zero, every = tapped(name, bank, stereo, None, setup, ahead)
        unlike = any(c['two'] and c['before'][0] != c['before'][1] for c in zero)
        worked[tag] = ('two, unlike' if unlike else 'two') if all(c['two'] for c in zero) else 'one' if not any(c['two'] for c in zero) else 'mixed'
        if len(zero) != frames or len(every) != frames * (1 + len(ahead)) or any(c['count'] != BLOCK or c['after'] != c['before'] for c in every):
            off.append((tag, 'at 0 dB: once for a block of sound, and no sample touched', len(zero), len(every)))
        for db in (-12, 6, 12):
            out, calls, _ = tapped(name, bank, stereo, db, setup, ahead)
            for k, (c, f) in enumerate(zip(calls, zero)):
                (l0, r0), (l1, r1) = c['before'], c['after']
                if len(calls) != frames or c['count'] != BLOCK or c['two'] != f['two'] or c['before'] != f['before']:
                    off.append((tag, db, k, 'given'))
                elif l1 != scaled(l0, db):
                    off.append((tag, db, k, 'left'))
                elif r1 != (scaled(r0, db) if c['two'] else r0):
                    off.append((tag, db, k, 'right'))
            if not near(out, flat, db):
                off.append((tag, db, 'output'))
    row('in the audio task, at -12, 6 and 12 dB: the level\'s code is called once for a block of sound and given the samples of the same run at 0 dB; it leaves them '
        'times the gain, both channels of a block that was worked on two and one alone otherwise; the pedal\'s output is that of 0 dB times the gain, both channels',
        not off, off[:8])
    row('a chorus and a tremolo set to stereo, behind the AMP block of a stereo pedal, were worked on two channels that were unlike each other; a flanger and a '
        'phaser on one wherever they were put',
        any(v == 'two, unlike' for k, v in worked.items() if 'chorus Q stereo' in k) and any(v == 'two, unlike' for k, v in worked.items() if 'tremolo Q stereo FXP 4 1' in k)
        and all(v == 'one' for k, v in worked.items() if k.split(' > ')[-1].split()[0] in ('flanger', 'phaser')) and 'mixed' not in worked.values(), worked)
    print('   worked on', json.dumps(worked), flush=True)

    # a knob that glides: the application works the block in pieces, and the level comes once, behind the last
    def gliding(db):
        q, ident = one(build, 'chorus', 'Q', 100, db)
        tap = Tap(q)
        out = q.play_all(2)
        q.run('dispatch_helpers_parameter_apply', ident, 1, 90, 8)
        return out + q.play_all(6, 2), tap.calls

    (flat, zero), (up, calls) = gliding(None), gliding(6)
    plain = one(build, 'chorus', 'Q', 100)[0].play_all(8)
    wrong = [k for k, (c, f) in enumerate(zip(calls, zero)) if c['count'] != BLOCK or not c['two'] or c['before'] != f['before'] or f['after'] != f['before']
             or c['after'] != (scaled(c['before'][0], 6), scaled(c['before'][1], 6))]
    row('while a knob of the block glides, the level is called once for a block of sound all the same, and is the same gain on every sample of both channels',
        len(calls) == len(zero) == 8 and not wrong and near(up, flat, 6) and flat != plain, [len(calls), len(zero), wrong])

    # a level that moves, in the audio task: the block of the change is the straight line, the next ones the new gain
    q, ident = one(build, 'tremolo', 'Q', 0)
    tap = Tap(q)
    flat = one(build, 'tremolo', 'Q', 0)[0].play_all(6)
    out = q.play_all(2)
    q.level(ident, 'tremolo', 6)
    out += q.play_all(2, 2)
    q.level(ident, 'tremolo', -12)
    out += q.play_all(2, 4)
    want = [lambda x: x, lambda x: x, lambda x: moved(x, 0, 6), lambda x: scaled(x, 6), lambda x: moved(x, 6, -12), lambda x: scaled(x, -12)]
    wrong = [k for k, (c, f) in enumerate(zip(tap.calls, want)) if c['after'][0] != f(c['before'][0])]
    row('in the audio task a level that is set while it plays goes there over one block, on a straight line, and stays', len(tap.calls) == 6 and not wrong
        and near(out[3:4], flat[3:4], 6) and near(out[5:], flat[5:], -12), [len(tap.calls), wrong])

    # off: as it came, whatever the level; on again: at its level
    def switched(db, later=None):
        q, ident = one(build, 'flanger', 'Q', 0, db)
        tap = Tap(q)
        q.play_all(2)
        q.say(f'FXE {ident} 0')
        gone = q.play_all(8, 2)
        fading = len(tap.calls) - 2
        if later is not None:
            q.level(ident, 'flanger', later)
        q.say(f'FXE {ident} 1')
        return gone, q.play_all(8, 10), tap.calls, fading

    (off0, on0, calls0, fading0), (off12, on12, calls12, fading12) = switched(None), switched(12)
    _, on6, calls6, fading6 = switched(12, -6)
    row('a block that is switched off is called while it fades, at its level, and then no more: the pedal\'s output is then the same samples whatever the level',
        0 < fading12 == fading0 < 8 and off0[-2:] == off12[-2:] and all(c['after'][0] == scaled(c['before'][0], 12) for c in calls12[:2 + fading12])
        and all(c['after'] == c['before'] for c in calls0), [fading0, fading12, len(calls0), len(calls12)])
    back, other = calls12[2 + fading12:], calls6[2 + fading6:]
    row('switched on again it is at its level from its first block, also at a level that was set while it was off: not on the way from the one before',
        back and len(calls12) == len(calls0) == len(calls6) and all(c['after'][0] == scaled(c['before'][0], 12) for c in back) and near(on12[-2:], on0[-2:], 12)
        and all(c['after'][0] == scaled(c['before'][0], -6) for c in other) and near(on6[-2:], on0[-2:], -6), [len(back), len(other), len(calls12), len(calls0)])

    # --- stored ---
    q, ident = one(build, 'phaser', 'Q', 0)
    flat = q.play_all(4)
    odd = {}
    for v in (300, -300, 13, -13):
        r, i = one(build, 'phaser', 'Q', 0)
        r.mem.write(r.object(i) + 70 + 2 * FOUR['phaser'][1], struct.pack('<h', v))
        odd[v] = r.play_all(4) == flat and r.run('hyperrig_modlevel_cost') == 0
    row('a number beyond -12 to 12 that is put into the block\'s memory itself, past the application\'s reading, plays at 0 dB, the same samples, and costs nothing',
        all(odd.values()), odd)
    # a record from elsewhere: the place of a stored level is the one byte of the preset's part in which two records differ
    five, six = (one(build, 'chorus', 'Q', 0, db)[0].save() for db in (5, 6))
    differ = [k for k in range(HEAD, len(five)) if five[k] != six[k]] if five and six and len(five) == len(six) else []
    held_at, older = {}, {}
    for v in (300, -300, 13, -13, 7, -7):
        if len(differ) != 1:
            break
        payload = bytearray(five[HEAD:])
        payload[differ[0] - HEAD:differ[0] - HEAD + 2] = struct.pack('<h', v)
        made_ = scenes.record(bytes(payload), b'Kept')
        r = Pedal(build)
        held_at[v] = [r.apply(made_)] + [r.row(k, 'chorus') for k in range(16) if r.mem.read(r.object(k) + 2, 1)[0]]
        if before:
            r = Pedal(before)
            older[v] = [r.apply(made_)] + [r.row(k, 'chorus') for k in range(16) if r.mem.read(r.object(k) + 2, 1)[0]]
    row('a stored record with a number beyond the ends in the level\'s row is read with it held at the end, as the application holds every knob it reads',
        held_at == {300: [0, 12], -300: [0, -12], 13: [0, 12], -13: [0, -12], 7: [0, 7], -7: [0, -7]}, [differ, held_at])
    if before:
        row('the build from before reads 0 in that row whatever a record holds there: it can have stored nothing else',
            older == {v: [0, 0] for v in (300, -300, 13, -13, 7, -7)}, older)
    q, ident = one(build, 'chorus', 'Q', 0, 5)
    record = q.save()
    r = Pedal(build)
    missed = r.apply(record)
    read = [(r.mem.read(r.object(k), 1)[0], r.row(k, 'chorus')) for k in range(16) if r.mem.read(r.object(k) + 2, 1)[0]]
    row('a preset stored with a level is read with it', bool(record) and missed == 0 and read == [(11, 5)], [missed, read])
    q, ident = one(build, 'chorus', 'Q', 0, 5)
    q.say('SNAPSAVE 0')
    q.level(ident, 'chorus', -7)
    q.say('SNAPSAVE 5')
    went = [(q.say(f'SNAP {k}')[0].split()[:3], q.row(ident, 'chorus')) for k in (0, 5, 0)]
    record = q.save()
    r = Pedal(build)
    missed = r.apply(record)
    there = [k for k in range(16) if r.mem.read(r.object(k) + 2, 1)[0]]
    again = [(r.say(f'SNAP {k}')[0].split()[:3], r.row(there[0], 'chorus')) for k in (5, 0)] if there else None
    row('a scene keeps the level of a block, one of the first four scenes and one of the other four, also through a stored preset',
        went == [(['SNAP', 'ok', '0'], 5), (['SNAP', 'ok', '5'], -7), (['SNAP', 'ok', '0'], 5)] and bool(record) and missed == 0
        and again == [(['SNAP', 'ok', '5'], -7), (['SNAP', 'ok', '0'], 5)], [went, missed, again])
    if before:
        old = {}
        for name in FOUR:
            q, _ = one(before, name, 'Q', 0)
            record = q.save()
            r = Pedal(build)
            missed = r.apply(record)
            old[name] = [missed] + [(r.mem.read(r.object(k), 1)[0], r.row(k, name)) for k in range(16) if r.mem.read(r.object(k) + 2, 1)[0]]
        row('a preset that the build from before stored is read with 0 dB', old == {n: [0, (FOUR[n][0], 0)] for n in FOUR}, old)
        kept = [one(build, 'chorus', 'Q', 0, db)[0].save() for db in (5, None)]
        a, b = Pedal(before), Pedal(before)
        missed = [a.apply(kept[0]), b.apply(kept[1])]
        row('the build from before reads a preset stored with a level, and plays it as the same preset stored without one', all(kept) and missed == [0, 0]
            and a.play_all(4) == b.play_all(4), missed)
        left = {}
        for name in FOUR:
            q, ident = one(before, name, 'Q', 0)
            left[name] = [(q.level(ident, name, v), q.row(ident, name)) for v in (5, -5, 12, 300)]
        row('the build from before leaves nothing but 0 in that row: its own knob command holds a row without a name at 0',
            all(all(r == 0 for _, r in v) for v in left.values()), left)

    # --- room ---
    q, ident = one(build, 'chorus', 'Q', 100)
    load = lambda: q.run('effect_setup_total_cost')  # noqa: E731
    counted = {'0 dB': load()}
    q.level(ident, 'chorus', 3)
    counted['a chorus with a level'] = load() - counted['0 dB']
    q.say(f'FXP {ident} 5 1')
    counted['set to mono'] = load() - counted['0 dB']
    q.say(f'FXE {ident} 0')
    counted['off'] = load()
    q.say(f'FXE {ident} 1')
    q.level(ident, 'chorus', 0)
    counted['0 dB again'] = load() - counted['0 dB']
    more = {}
    for name, setup in (('flanger', ()), ('phaser', ()), ('tremolo', ()), ('tremolo', ('FXP {id} 4 1',))):
        r, i = one(build, name, 'Q', 0, None, setup)
        base = r.run('effect_setup_total_cost')
        r.level(i, name, -6)
        more[f'{name} {" ".join(setup)}'.strip()] = r.run('effect_setup_total_cost') - base
    row(f'the firmware counts {COST} ticks for a channel while its level is not 0 dB: twice for a chorus that is not set to mono and a tremolo set to stereo, none at 0 dB or off',
        counted['a chorus with a level'] == 2 * COST and counted['0 dB again'] == 0 and q.run('hyperrig_modlevel_cost') == 0
        and list(more.values()) == [COST, COST, COST, 2 * COST], [counted, more])

    # --- a copy of a pedal's flash ---
    if copy:
        found = list(scenes.stored_presets(Path(copy).read_bytes()))
        r, other, blocks = Pedal(build), [], 0
        for at, record in found:
            r.say('PNEW')
            if r.apply(record) is None:
                continue
            for k in range(16):
                kind = r.mem.read(r.object(k), 1)[0]
                if r.mem.read(r.object(k) + 2, 1)[0] and 11 <= kind <= 14:
                    blocks += 1
                    name = next(n for n, v in FOUR.items() if v[0] == kind)
                    if r.row(k, name):
                        other.append((hex(at), name, r.row(k, name)))
        row(f'no preset of the copy has anything but 0 in the level\'s row of one of the four ({len(found)} presets, {blocks} such blocks)', found and not other, other)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    parser.add_argument('--before', type=Path)
    parser.add_argument('--copy', help='a whole copy of a pedal\'s flash; nothing of it is printed but counts')
    a = parser.parse_args(argv)
    rows = check(a.build.as_posix(), a.before and a.before.as_posix(), a.copy)
    held = all(r['held'] for r in rows)
    print(json.dumps({'kind': 'mini-modlevel-check', 'build': a.build.name, 'hardware_test': False, 'held': held, 'checks': len(rows)}))
    return 0 if held else 1


if __name__ == '__main__':
    raise SystemExit(main())
