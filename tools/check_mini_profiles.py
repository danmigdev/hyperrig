"""The guitar profiles of a product build (mini/product/profiles.c) in the pi32v2 simulator. Offline; no device is opened.

The application's own code runs from the bytes of a built firmware:
- console   GTR: what it says at the start, all of it set and said back, what is out of range left as it was, the one in use; the rules of
            app/mini/mini-dev-rules.js permit what the firmware takes as it is written, and nothing it would leave;
- input     the profile's code on blocks of the input, by itself: nothing changed with none in use, the offset in the gain within 0.01 dB
            and held under the most the application's gain takes, the low cut against its own method, a full-level square without a
            wrap, the gate's opening, hold and closing, and the instructions a block takes;
- task      the application's audio task, a block at a time from the input to the output with no block in the chain (as in
            tools/check_mini_places.py): with none in use and with a profile at 0 dB the output is the same samples; an offset of
            +6 dB is twice as loud; the low cut takes away a low tone; the gate shuts a quiet one;
- room      the ticks the firmware counts for the profile in use (FXS cpu=), against those the code takes, and a block refused when
            the profile leaves no room for it, as for the global EQ;
- kept      the section 'G' of HyperRig's own record (mini/product/own.c): written by OWN keep and by GSAVE, read again in another run
            at the first turn of the control scan with the profile in use and its sound, and left when it is not there or does not fit.
- trim      input gain before the filters, peak readings without an amp, storage, and the ticks counted for it.
- low-pass  HyperRig's own settings for every preset (mini/product/options.c, HRSET) and the input's low-pass (mini/product/lowpass.c),
            which runs where the profile does: what the word takes and leaves, with the rules; off, the samples as they came; on, the
            level at many frequencies against the filter it is meant to be, at each of its frequencies; a square at full level; coming,
            going and a change of frequency without a step; the instructions and the ticks counted; the audio task; the section 'S'.
Nothing of this is a hardware or audio test: the converter, the processor's time and a guitar are not simulated.

Usage, from the repository root:
    python -B tools/check_mini_profiles.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product."""
from __future__ import annotations

import argparse
import cmath
import json
import math
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_places as places  # noqa: E402
import check_mini_scenes as scenes  # noqa: E402

RULES = ROOT / 'app/mini/mini-dev-rules.js'
RATE, BLOCK, SCRATCH = 48077, 128, 0x01CF0000
UNITY, MOST = 1 << 16, (1 << 20) - 1
TICK, CYCLES = 6, 2.1                         # cycles of a tick; cycles an instruction takes, as in tools/check_mini_effect_block.py
NO_LEVEL = -32768


def profile(name='', offset=0, cut=0, gate=0, spare=0, level=NO_LEVEL):
    raw = name.encode('ascii') if isinstance(name, str) else name
    return raw.ljust(10, b'\0')[:10] + struct.pack('<bBbBh', offset, cut, gate, spare, level)


def stored(active=-1, profiles=(), fmt=1):
    p = list(profiles) + [profile()] * (4 - len(profiles))
    return bytes([fmt, active & 0xFF]) + b''.join(p)


def answer_of(lines):
    parts = lines[0].split() if lines else []
    return (int(parts[1]), parts[2]) if len(parts) == 3 and parts[0] == 'GTR' else None


def node_rules(lines):
    source = ('const i = JSON.parse(require("fs").readFileSync(0, "utf8")); require("vm").runInThisContext(i.rules); const R = globalThis.HyperRigDevRules,'
              ' p = {version: "1", build_id: "0123456789abcdef"}; R.build(["HRID 1 1 0123456789abcdef banks=3"], p);'
              ' console.log(JSON.stringify({product: i.lines.map(x => R.rule(x, {}, p) === true), other: i.lines.map(x => R.rule(x, {}, null) === true)}));')
    done = subprocess.run(['node', '-e', source], input=json.dumps({'rules': RULES.read_text(encoding='utf-8'), 'lines': lines}),
                          capture_output=True, text=True, encoding='utf-8', timeout=120)
    if done.returncode:
        raise RuntimeError(done.stderr)
    return json.loads(done.stdout)


def sine(hz, amplitude, blocks, start=0):
    return [[int(amplitude * math.sin(2 * math.pi * hz * (BLOCK * k + i) / RATE)) for i in range(BLOCK)] for k in range(start, start + blocks)]


def level(samples, hz):
    """The amplitude of this frequency in the samples, as a fraction of the most a sample can be."""
    w = -2j * math.pi * hz / RATE
    return 2 * abs(sum(x * cmath.exp(w * i) for i, x in enumerate(samples))) / len(samples)


def db(x):
    return 20 * math.log10(max(x, 1e-12))


class Pedal(places.Places):
    def direct(self, blocks, gain=UNITY):
        """The profile's code on these blocks: the samples, the gains it gave back, the most instructions a block took."""
        out, gains, most = [], [], 0
        for b in blocks:
            self.mem.write(SCRATCH, struct.pack(f'<{BLOCK}i', *b))
            start = self.cpu.steps
            g = self.run('hyperrig_profile_input', SCRATCH, gain)
            most = max(most, self.cpu.steps - start)
            gains.append(g - (1 << 32) if g >> 31 else g)
            out += struct.unpack(f'<{BLOCK}i', self.mem.read(SCRATCH, 4 * BLOCK))
        return out, gains, most

    def set(self, data):
        return answer_of(self.say('GTR =' + data.hex()))


def cut_response(cut, hz):
    """The two sections of the method, each e^-w with w at 0.644 times the frequency."""
    fs = cut * 5 * 644 // 1000
    a = math.exp(-2 * math.pi * fs / RATE)
    z = cmath.exp(-2j * math.pi * hz / RATE)
    one = a * (1 - z) / (1 - a * z)
    return db(abs(one * one))


def lowcut(cut, samples):
    """The low cut as profiles.c works it, from a new start: whole numbers, the products less their last 30 bits, held at 2^27."""
    w = cut * 5 * 644 // 1000 * 140327
    a = (1 << 30) - w + (w * w >> 31) - ((w * w >> 30) * w // 6 >> 30)
    s, y1, y2, out = samples[0] >> 4, 0, 0, []
    for v in samples:
        x, was = v >> 4, y1
        y1 = (y1 + x - s) * a >> 30
        s = x
        y2 = (y2 + y1 - was) * a >> 30
        out.append(max(-(1 << 27), min((1 << 27) - 1, y2)) << 4)
    return out


STEPS = list(range(3000, 12001, 500))             # the low-pass, in Hz
FULL = (1 << 31) - 1


def butter(fc):
    """The five numbers of the low-pass as lowpass.c sets it: a biquad of the second order with a Q of 0.7071."""
    w = 2 * math.pi * fc / RATE
    cosine, alpha = math.cos(w), math.sin(w) * 0.70710678
    whole = 1 / (1 + alpha)
    b = (1 - cosine) * 0.5 * whole
    return b, 2 * b, b, 2 * cosine * whole, (alpha - 1) * whole


def butter_db(fc, hz):
    b0, b1, b2, a1, a2 = butter(fc)
    z = cmath.exp(-2j * math.pi * hz / RATE)
    return db(abs((b0 + b1 * z + b2 * z * z) / (1 - a1 * z - a2 * z * z)))


def butter_run(fc, samples, first=None):
    """That filter on these samples, begun as if the first sample (or `first`) had always been there, and held within 32 bits."""
    b0, b1, b2, a1, a2 = butter(fc)
    x1 = x2 = y1 = y2 = float(samples[0] if first is None else first)
    out = []
    for x in samples:
        y = max(-FULL, min(FULL, b0 * x + b1 * x1 + b2 * x2 + a1 * y1 + a2 * y2))
        x2, x1, y2, y1 = x1, x, y1, y
        out.append(y)
    return out


def options_said(lines):
    m = re.fullmatch(r'HRSET press=([01]) lpf=(\d+) trim=(-?\d+)', lines[0]) if len(lines) == 1 else None
    return tuple(map(int, m.groups())) if m else lines


def section_list(payload):
    """The sections of HyperRig's record by their letter, after the tag and the version."""
    out, at = {}, 5
    while at + 3 <= len(payload):
        n = payload[at + 1] | payload[at + 2] << 8
        out[payload[at]] = payload[at + 3:at + 3 + n]
        at += 3 + n
    return out


def record_of(payload):
    """A record of 11A as own.c writes it: a preset's head, the checksum of the payload, HyperRig's name."""
    head = struct.pack('<IIII', 0x51474B54, len(payload), zlib.crc32(payload), 0) + b'HyperRig'.ljust(24, b'\0')
    return head + payload


def check(build):
    rows = []

    def row(name, good, seen=None):
        rows.append({'check': name, 'held': bool(good), 'seen': seen})
        print('   ok  ' if good else '   FAIL', name, '' if good else json.dumps(seen, default=repr)[:900], flush=True)

    p = Pedal(build)

    # --- console ---
    start = answer_of(p.say('GTR'))
    row('GTR says none in use and four empty profiles at the start', start == (-1, stored().hex()), start)
    full = stored(1, [profile('Strat', 8, 20, -50, 0, -183), profile('Les Paul', -6, 0, 0, 0, -121), profile('Piezo', 12, 24, 0, 0, -250),
                      profile('Bass 5', 40, 80, -90, 0, NO_LEVEL)])
    got = p.set(full)
    row('GTR = sets all of it, and says it back', got == (1, full.hex()), got)
    bad = {
        'format 2': stored(1, fmt=2), 'in use 4': stored(4), 'in use -2': stored(-2),
        'offset 41': stored(0, [profile('a', 41)]), 'offset -25': stored(0, [profile('a', -25)]),
        'cut 3': stored(0, [profile('a', 0, 3)]), 'cut 81': stored(0, [profile('a', 0, 81)]),
        'gate -19': stored(0, [profile('a', 0, 0, -19)]), 'gate -91': stored(0, [profile('a', 0, 0, -91)]), 'gate 5': stored(0, [profile('a', 0, 0, 5)]),
        'spare 1': stored(0, [profile('a', 0, 0, 0, 1)]),
        'a control letter': stored(0, [profile(b'a\x01')]), 'a letter after the end': stored(0, [profile(b'a\0b')]),
        'a letter of 127': stored(0, [profile(b'\x7f')]),
    }
    left = {k: p.set(v) for k, v in bad.items()}
    row('what is out of its range leaves everything as it was', all(v == (1, full.hex()) for v in left.values()), left)
    short = answer_of(p.say('GTR =' + full.hex()[:-2]))
    upper = answer_of(p.say('GTR =' + stored(3, [profile('Zed', -6, 0, -40)]).hex().upper()))     # fa and d8: letters
    row('too few digits, or capitals, leave it', short == (1, full.hex()) and upper == (1, full.hex()), [short, upper])
    chosen = [answer_of(p.say(x))[0] for x in ('GTR 2', 'GTR -1', 'GTR 3', 'GTR 4', 'GTR 22', 'GTR -2', 'GTR x', 'GTR 0')]
    row('GTR n puts that one in use, -1 none; others leave it', chosen == [2, -1, 3, 3, 3, 3, 3, 0], chosen)

    # --- the next guitar: action 25 of the pairs and the stage view's tiles (actions.c), and of MIDI's map (map.c) ---
    def act(kind, a=0, b=0):
        p.mem.write(SCRATCH, bytes([kind, a, b]))
        return p.run('hyperrig_action', SCRATCH, 0, 0)
    p.set(stored(0, [profile('Strat'), profile(''), profile('Piezo'), profile('')]))
    steps = [(act(25), answer_of(p.say('GTR'))[0])[1] for _ in range(3)]
    row('Next guitar goes to the next profile that has a name, and round', steps == [2, 0, 2], steps)
    p.set(stored(-1, [profile(''), profile('Les Paul'), profile(''), profile('')]))
    act(25)
    first = answer_of(p.say('GTR'))[0]
    p.set(stored(-1))
    did = act(25)
    none = answer_of(p.say('GTR'))[0]
    row('from none it takes the first with a name; with no name it stays none', first == 1 and none == -1 and did == 1, [first, none, did])
    p.set(stored(0, [profile('Strat'), profile(''), profile('Piezo'), profile('')]))
    p.say('MAP 0 =02001eff19000000')                        # controller 30, any value, on any channel: the next guitar
    moved = []
    for value in (127, 0, 100):
        p.mem.write(SCRATCH, bytes([0xb0, 30, value]))
        p.run('hyperrig_map_message', SCRATCH, 0, 0)
        moved.append(answer_of(p.say('GTR'))[0])
    p.say('MAP 0 =0000000000000000')
    row('a message of MIDI\'s map with action 25 does it once a press', moved == [2, 2, 0], moved)

    corpus = ['GTR =' + full.hex(), 'GTR =' + stored().hex(), *('GTR =' + v.hex() for v in bad.values()), 'GTR 0', 'GTR 3', 'GTR -1', 'GTR 4', 'GTR -2',
              'GTR 22', 'GTR x', 'GTR 01', 'GTR =' + full.hex()[:-2], 'GTR =' + full.hex().upper(), 'GTR = ' + full.hex(), 'GTR 1 ']
    base = stored(2, [profile('Base', 2)])           # no line of the corpus sets this
    took = []
    for line in corpus:
        before = p.set(base)
        took.append(answer_of(p.say(line)) != before)
    ruled = node_rules(corpus)
    wrong = [[x, t, r] for x, t, r in zip(corpus, took, ruled['product']) if t != r]
    row('the rules permit what the firmware takes as it is written, and nothing it leaves', not wrong, wrong)
    row('the rules permit nothing of it to an editor of another build', not any(ruled['other']), ruled['other'])

    # --- input, the code by itself ---
    p.say('GTR -1')
    noise = [[((k * 7919 + i * 104729) * 65537 & 0x3FFFFFFF) - 0x20000000 for i in range(BLOCK)] for k in range(4)]
    out, gains, none_steps = p.direct(noise, 77777)
    row('with none in use the block and the gain are left as they are', out == [x for b in noise for x in b] and set(gains) == {77777}, [gains[:2], none_steps])

    seen = {}
    for half in (-24, -13, -1, 0, 1, 12, 40):
        p.set(stored(0, [profile('a', half)]))
        out, gains, steps = p.direct(noise[:1], UNITY)
        seen[half] = [round(db(gains[0] / UNITY) - half / 2, 4), out == noise[0], steps]
    row('the offset is in the gain, within 0.01 dB from -12 to +20 dB, and the block is left', all(abs(v[0]) < 0.01 and v[1] for v in seen.values()), seen)
    offset_steps = max(v[2] for v in seen.values())
    p.set(stored(0, [profile('a', 40)]))
    _, most, _ = p.direct(noise[:1], 2 << 16)
    row('the gain stays under 16 times, where the application\'s product would wrap', most == [MOST], most)
    p.set(stored(0, [profile('a', 0)]))
    _, zero, _ = p.direct(noise[:1], 123456)
    row('a profile of 0 dB gives the gain back as it is', zero == [123456], zero)

    curve, cut_steps = {}, 0
    for cut in (4, 20, 80):
        hz_cut = cut * 5
        p.set(stored(0, [profile('a', 0, cut)]))
        for hz in (hz_cut / 4, hz_cut / 2, hz_cut, 2 * hz_cut, 1000, 5000):
            cycles = math.ceil(2048 * hz / RATE)                    # whole cycles, after the start has died away
            window = round(cycles * RATE / hz)
            p.set(stored(0, [profile('a', 0, cut)]))
            out, _, steps = p.direct(sine(hz, 1 << 29, math.ceil((window + RATE * max(0.06, 1.5 / hz)) / BLOCK)))
            cut_steps = max(cut_steps, steps)
            got = db(level(out[-window:], hz) / (1 << 29))
            curve[f'{hz_cut} Hz cut, {hz:g} Hz'] = [round(got, 2), round(cut_response(cut, hz), 2)]
    off = {k: v for k, v in curve.items() if abs(v[0] - v[1]) > 0.1}
    near = {k: v for k, v in curve.items() if k.endswith(f', {k.split()[0]} Hz')}
    row('the low cut follows its method within 0.1 dB, from a quarter of its frequency to 5 kHz', not off, off or curve)
    row('at its frequency the low cut is 3 dB down, within 0.6 dB', all(abs(v[0] + 3) < 0.6 for v in near.values()), near)
    square = [[(1 << 31) - 1 if (BLOCK * k + i) // 37 % 2 else -(1 << 31) for i in range(BLOCK)] for k in range(8)]
    exact = {}
    for cut, blocks in ((80, square), (4, square), (20, noise)):
        p.set(stored(0, [profile('a', 0, cut)]))
        out, _, _ = p.direct(blocks)
        exact[cut] = out == lowcut(cut, [x for b in blocks for x in b])
    row('the low cut is the arithmetic of its method, sample for sample, also on a square at full level, which it holds without a wrap', all(exact.values()), exact)

    p.set(stored(0, [profile('a', 0, 0, -40)]))
    loud, quiet = sine(500, (1 << 31) * 10 ** (-30 / 20), 4), sine(500, (1 << 31) * 10 ** (-60 / 20), 60, 4)
    between = sine(500, (1 << 31) * 10 ** (-43 / 20), 30, 64)
    out, _, gate_open = p.direct(loud)
    row('a note over the threshold passes the gate as it is', out[BLOCK:] == [x for b in loud[1:] for x in b], gate_open)
    out, _, gate_moving = p.direct(quiet)
    blocks = [out[BLOCK * k:BLOCK * (k + 1)] for k in range(len(quiet))]
    held = [b == q for b, q in zip(blocks, quiet)]
    shut = [k for k, b in enumerate(blocks) if not any(b)]
    fading = [max(abs(x) for x in b) for b in blocks[19:35]]
    row('below it the gate stays open 50 ms, closes over 40 ms, and stays shut', all(held[:19]) and not held[19] and shut and shut[0] == 34 and shut == list(range(34, 60))
        and all(a >= b for a, b in zip(fading, fading[1:])), [held.count(True), shut[:2], fading[:4]])
    out, _, _ = p.direct(loud[:2])
    rising = [abs(out[i]) <= abs(loud[0][i]) for i in range(BLOCK)]
    row('a note over the threshold opens it within a block', all(rising) and out[BLOCK:] == loud[1] and abs(out[BLOCK - 1]) > 0.98 * abs(loud[0][-1]),
        [rising.count(True), out[BLOCK - 1], loud[0][-1]])
    p.direct(loud)
    out, _, _ = p.direct(between)
    row('between the threshold and 6 dB under it, an open gate stays open', out == [x for b in between for x in b])
    p.set(stored(0, [profile('a', 6, 20, -40)]))
    _, _, both = p.direct(sine(500, 1 << 28, 3) + quiet[:30])
    ticks = {k: round(v * CYCLES / TICK) for k, v in {'none': none_steps, 'offset': offset_steps, 'low cut': cut_steps, 'gate open': gate_open,
                                                       'gate moving': gate_moving, 'all three': both}.items()}
    row('the instructions of a block: none in use some ten, the low cut and the gate some hundreds of ticks', ticks['none'] < 20 and ticks['all three'] < 2500, ticks)
    print('   ticks of a block', json.dumps(ticks), flush=True)

    # --- room ---
    r = Pedal(build)
    r.mem.write(r.where[places.CONTROL] + 48, struct.pack('<I', 22700))
    load = lambda: int(next(x for x in r.say('FXS') if 'cpu=' in x).split('cpu=')[1].split('/')[0])  # noqa: E731
    counted = {'none': load()}
    for name, prof in (('offset', profile('a', 6)), ('low cut', profile('a', 6, 20)), ('gate', profile('a', 6, 0, -50)), ('all three', profile('a', 6, 20, -50))):
        r.set(stored(0, [prof]))
        counted[name] = load() - counted['none']
    r.say('GTR -1')
    counted['none again'] = load() - counted['none']
    row('the firmware counts 16 ticks for a profile in use, 900 more for the low cut, 650 more for the gate, none for none',
        [counted[k] for k in ('offset', 'low cut', 'gate', 'all three', 'none again')] == [16, 916, 666, 1566, 0], counted)
    row('what it counts is no less than what the code takes', ticks['offset'] <= 16 and ticks['low cut'] + ticks['offset'] <= 916
        and ticks['gate moving'] + ticks['offset'] <= 666 and ticks['all three'] <= 1566, [ticks, counted])
    r.mem.write(r.where[places.CONTROL] + 48, struct.pack('<I', counted['none'] + 340 + 1000))
    r.set(stored(0, [profile('a', 6, 20, -50)]))
    full = r.say('FXA Q 99 boost')
    r.say('GTR -1')
    fits = r.say('FXA Q 99 boost')
    row('a block that fits without the low cut and the gate is refused with them, as for the global EQ', full[:1] == ['ERR FXA not enough CPU']
        and fits[:1] and fits[0].startswith('FXA id='), [full, fits])

    # --- kept ---
    for name in ('preset_storage_available', 'preset_loader_load'):
        scenes.harness.RECORDED.pop(name, None)
    k = scenes.Pedal(build)
    k.stored, k.written = None, None
    mine = stored(2, [profile('Strat', 8, 20, -50, 0, -183), profile('Les Paul', -6), profile('Piezo', 12, 24, 0, 0, -250)])
    k.say('GTR =' + mine.hex())
    k.say('OWN keep')
    record = k.written or b''
    length = struct.unpack_from('<I', record, 4)[0] if len(record) >= 8 else 0
    sections = section_list(record[40:40 + length])
    row('OWN keep writes the profiles as the section G of the record of HyperRig, 66 bytes', sections.get(ord('G')) == mine, {chr(a): b.hex() for a, b in sections.items()})
    k2 = scenes.Pedal(build)
    k2.stored = record
    before = answer_of(k2.say('GTR'))
    k3 = scenes.Pedal(build)
    k3.stored = record
    k3.run('hyperrig_profile_turn')
    k3.mem.write(SCRATCH, struct.pack(f'<{BLOCK}i', *noise[0]))
    gain = k3.run('hyperrig_profile_input', SCRATCH, UNITY)
    row('another run reads them at the first turn of the control scan: the profile in use plays at once', before == (2, mine.hex())
        and answer_of(k3.say('GTR')) == (2, mine.hex()) and abs(db(gain / UNITY) - 6) < 0.01, [before, gain])
    k4 = scenes.Pedal(build)
    k4.at[k4.where['settings_store_record_store']] = lambda a: 0
    k4.at[k4.where['mode_and_settings_record_scan']] = lambda a: 0
    k4.stored, k4.written = record, None
    k4.say('GTR 0')
    result = k4.run('hyperrig_settings_keep')
    again = section_list((k4.written or b'')[40:40 + struct.unpack_from('<I', k4.written or bytes(8), 4)[0]])
    row('GSAVE keeps the change: the profile in use is the first now', result == 0 and again.get(ord('G')) == stored(0, [mine[2 + 16 * i:18 + 16 * i] for i in range(4)]),
        [result, (again.get(ord('G')) or b'').hex()])
    for name, payload in (('without a section G', b'HRS1\x01'), ('with a section G that does not fit', b'HRS1\x01G\x42\x00' + stored(5, fmt=2)[:66])):
        k5 = scenes.Pedal(build)
        k5.stored = record_of(payload)
        k5.run('hyperrig_profile_turn')
        row(f'a record {name}: none in use, four empty profiles', answer_of(k5.say('GTR')) == (-1, stored().hex()), answer_of(k5.say('GTR')))

    # --- the application's audio task ---
    def task(line, blocks):
        q = Pedal(build)
        if line:
            q.say(line)
        out = []
        for b in blocks:
            out += q.frame(b)[0]
        return out

    tone = sine(1000, (1 << 31) * 10 ** (-24 / 20), 24)
    plain = task(None, tone)
    zero = task('GTR =' + stored(0, [profile('a', 0)]).hex(), tone)
    row('in the audio task, a profile of 0 dB gives the same output as none', zero == plain, [plain[-3:], zero[-3:]])
    up = task('GTR =' + stored(0, [profile('a', 12)]).hex(), tone)
    louder = db(level(up[-BLOCK * 8:], 1000) / max(level(plain[-BLOCK * 8:], 1000), 1))
    row('in the audio task, +6 dB is twice as loud at the output', abs(louder - 6) < 0.05, round(louder, 3))
    low = sine(60, (1 << 31) * 10 ** (-24 / 20), 40)
    plain_low = task(None, low)
    cut_low = task('GTR =' + stored(0, [profile('a', 0, 60)]).hex(), low)
    taken = db(level(cut_low[-BLOCK * 16:], 60) / max(level(plain_low[-BLOCK * 16:], 60), 1))
    row('in the audio task, a low cut at 300 Hz takes 60 Hz down by its method', abs(taken - cut_response(60, 60)) < 0.3, [round(taken, 2), round(cut_response(60, 60), 2)])
    soft = sine(1000, (1 << 31) * 10 ** (-70 / 20), 60)
    gated = task('GTR =' + stored(0, [profile('a', 0, 0, -50)]).hex(), soft)
    row('in the audio task, the gate shuts a quiet tone', not any(gated[-BLOCK * 10:]) and any(task(None, soft)[-BLOCK * 10:]), max(abs(x) for x in gated[-BLOCK * 10:]))
    input_trim(build, row)
    lowpass(build, row, noise, tone, plain)
    return rows


def input_trim(build, row):
    """Run the pedal's input stage and the same controls available over USB and Bluetooth."""
    p = Pedal(build)
    levels = list(range(-30, 13))
    good = [f'HRSET trim={v}' for v in levels]
    invalid = [f'HRSET trim={s}' for s in ('-31', '13', '', '-', '+1', '-0', '01', '-01', '--1', '1.0', '5 ', '5 lpf=4000', '9999999')]
    p.say('HRSET press=1')
    p.say('HRSET lpf=6500')
    got = [options_said(p.say(line)) for line in good + invalid]
    row('trim accepts integer dB from -30 to 12 and preserves the other settings',
        got == [(1, 6500, v) for v in levels + [12] * len(invalid)], got)
    ruled = node_rules(good + invalid)
    row('the editor and firmware agree on trim values', ruled['product'] == [True] * len(good) + [False] * len(invalid)
        and not any(ruled['other']), ruled)
    row('trim and peak readings leave flash alone until GSAVE', p.say('HRSET peak') == ['HRSET peak=0,0'] and p.written is None)

    p.say('HRSET trim=-6')
    p.at[p.where['settings_store_record_store']] = lambda a: 0
    p.at[p.where['mode_and_settings_record_scan']] = lambda a: 0
    result = p.run('hyperrig_settings_keep')
    section = section_list((p.written or b'')[40:]).get(ord('S'), b'')
    row('GSAVE appends a signed trim byte after press and low-pass', result == 0 and section == bytes([1, 65, 250]), section.hex())
    reboot = scenes.Pedal(build)
    reboot.stored = p.written
    reboot.run('hyperrig_options_turn')
    got = options_said(reboot.say('HRSET'))
    row('the control scan restores trim at startup', got == (1, 6500, -6), got)
    sample = 1 << 27
    reboot.mem.write(SCRATCH, struct.pack(f'<{BLOCK}i', *([sample] * BLOCK)))
    reboot.run('hyperrig_input_trim', SCRATCH)
    first = struct.unpack('<i', reboot.mem.read(SCRATCH, 4))[0]
    row('the first block after reboot starts at the saved gain', first == sample * round(UNITY * 10 ** (-6 / 20)) // UNITY, first)
    reboot.say('HRSET trim=0')
    reboot.say('OWN keep')
    section = section_list((reboot.written or b'')[40:]).get(ord('S'), b'')
    row('resetting trim restores the two-byte settings layout', section == bytes([1, 65]), section.hex())

    q, ticks = Pedal(build), {}

    def run(name, block):
        q.mem.write(SCRATCH, struct.pack(f'<{BLOCK}i', *block))
        start = q.cpu.steps
        q.run('hyperrig_input_trim', SCRATCH)
        ticks[name] = round((q.cpu.steps - start) * CYCLES / TICK)
        return struct.unpack(f'<{BLOCK}i', q.mem.read(SCRATCH, 4 * BLOCK))

    def cost():
        return int(next(x for x in q.say('FXS') if 'cpu=' in x).split('cpu=')[1].split('/')[0])

    q.run('hyperrig_options_turn')
    baseline = cost()
    full = 1 << 30
    pattern = [-full, full - 128, -1, 0, 1, sample, -sample, 127] * (BLOCK // 8)
    plain = run('idle', pattern)
    q.say('HRSET peak')
    metered = run('meter', pattern)
    read = q.say('HRSET peak')
    row('zero trim preserves every sample and the meters report full scale when armed',
        list(plain) == list(metered) == pattern and read == ['HRSET peak=8388608,8388608'], read)
    row('the next peak reading starts at zero', q.say('HRSET peak') == ['HRSET peak=0,0'])
    blocks, previous = [sample] * BLOCK, sample
    for gain in (-6, 6):
        q.say(f'HRSET trim={gain}')
        ramp = run(f'ramp {gain}', blocks)
        q.say('HRSET peak')
        steady = run(f'gain {gain}', blocks)
        expected = sample * round(UNITY * 10 ** (gain / 20)) // UNITY
        row(f'{gain} dB reaches its new gain in one block without a step',
            all(0 <= (b - a) * gain for a, b in zip(ramp, ramp[1:])) and abs(ramp[0] - previous) < sample // 30
            and abs(ramp[-1] - expected) < sample // 30 and max(abs(x - expected) for x in steady) <= 128,
            [ramp[0], ramp[-1], steady[0], expected])
        previous = expected
        peak = q.say('HRSET peak')
        row(f'{gain} dB reads raw and trimmed peaks in converter units', peak == [f'HRSET peak={sample >> 7},{expected >> 7}'], peak)
    clipped = run('clip', [-full, full - 128] * (BLOCK // 2))
    row('a hot signal clips on both sides without wrapping', min(clipped[::2]) >= -full and max(clipped[::2]) <= -full + 128
        and min(clipped[1::2]) >= full - 128 and max(clipped[1::2]) < full, clipped[:2])
    counted = cost() - baseline
    q.say('HRSET trim=0')
    row('firmware reserves room for input gain and frees it at zero trim', cost() == baseline
        and max(ticks.values()) <= counted and ticks['idle'] < 20, [ticks, counted])
    print('   input trim ticks', json.dumps(ticks), 'reserved', counted, flush=True)

    # The audio task with no capture must feed the meter through the actual input hook.
    q.say('HRSET trim=6')
    q.frame(blocks)
    q.say('HRSET peak')
    q.frame(blocks)
    reading = q.say('HRSET peak')
    row('the audio task trims the input without a capture', reading == [f'HRSET peak={sample >> 7},{previous >> 7}'], reading)


def lowpass(build, row, noise, tone, plain):
    """HyperRig's own settings for every preset (options.c, HRSET) and the input's low-pass (lowpass.c)."""
    p = Pedal(build)
    said = lambda line, q=None: options_said((q or p).say(line))  # noqa: E731
    flat = lambda blocks: [x for b in blocks for x in b]  # noqa: E731

    # --- console ---
    start = said('HRSET')
    row('HRSET defaults to release, no low-pass and zero trim', start == (0, 0, 0), start)
    took = [said(f'HRSET lpf={hz}') for hz in STEPS] + [said('HRSET lpf=0')]
    row('HRSET lpf= takes 3 to 12 kHz in steps of 500 Hz, and 0 for off, and says it back', took == [(0, hz, 0) for hz in STEPS] + [(0, 0, 0)], took)
    press = [said('HRSET press=1'), said('HRSET lpf=6500'), said('HRSET press=0'), said('HRSET lpf=0')]
    row('HRSET press= takes 1 and 0; each of the two is set by itself', press == [(1, 0, 0), (1, 6500, 0), (0, 6500, 0), (0, 0, 0)], press)
    corpus = ['HRSET press=0', 'HRSET press=1', 'HRSET lpf=0', *(f'HRSET lpf={hz}' for hz in STEPS), 'HRSET lpf=2500', 'HRSET lpf=12500', 'HRSET lpf=3100',
              'HRSET lpf=3050', 'HRSET lpf=30000', 'HRSET lpf=65536', 'HRSET lpf=03000', 'HRSET lpf=00', 'HRSET lpf=', 'HRSET lpf=-3000', 'HRSET lpf=3000 ',
              'HRSET lpf=3e3', 'HRSET lpf=6000 press=1', 'HRSET press=2', 'HRSET press=01', 'HRSET press=', 'HRSET press=1 ', 'HRSET press=on', 'HRSET press',
              'HRSET x', 'HRSET PRESS=1', 'HRSET LPF=3000', 'HRSET =1', 'HRSET press=1 lpf=6000']
    took = []
    for line in corpus:
        base = (0 if line == 'HRSET press=1' else 1, 4500 if line == 'HRSET lpf=9500' else 9500, 0)      # what this line does not set
        said(f'HRSET press={base[0]}')
        said(f'HRSET lpf={base[1]}')
        took.append(said(line) != base)
    ruled = node_rules(corpus)
    wrong = [[x, t, r] for x, t, r in zip(corpus, took, ruled['product']) if t != r]
    row('the rules permit of HRSET what the firmware takes as it is written, and nothing it leaves', not wrong and sum(took) == 22, [wrong, sum(took)])
    row('the rules permit nothing of it to an editor of another build', not any(ruled['other']), ruled['other'])
    said('HRSET press=0')
    said('HRSET lpf=0')

    # --- the sound: the code by itself, where the profile runs ---
    def at(fc, q=None):
        """The low-pass at this frequency and at rest: off and gone first, so that it begins there; 0 leaves it off."""
        q = q or p
        q.say('HRSET lpf=0')
        q.run('hyperrig_lowpass_turn')
        q.direct(sine(1000, 1 << 20, 9))
        if fc:
            q.say(f'HRSET lpf={fc}')
            q.run('hyperrig_lowpass_turn')
            q.direct(sine(1000, 1 << 20, 9))

    def taken(hz, amplitude=(1 << 31) * 10 ** (-6 / 20), blocks=24):
        tones = sine(hz, amplitude, blocks)
        out, _, most = p.direct(tones)
        return db(level(out[-BLOCK * 16:], hz) / level(flat(tones[-16:]), hz)), most

    at(0)
    out, gains, off_steps = p.direct(noise, 77777)
    row('with the low-pass off the block and the gain are left as they are', out == flat(noise) and set(gains) == {77777}, [gains[:2], off_steps])
    at(5000)
    curve = {hz: (round(taken(hz)[0], 3), round(butter_db(5000, hz), 3)) for hz in (300, 1250, 2500, 4000, 5000, 6000, 7500, 10000, 15000, 20000)}
    row('the low-pass at 5 kHz follows its method within 0.1 dB, from 300 Hz to 20 kHz', all(abs(a - b) < 0.1 for a, b in curve.values()), curve)
    row('an octave above its frequency it is more than 12 dB down, and at a quarter of it less than 0.1 dB',
        curve[10000][0] < -12 and abs(curve[1250][0]) < 0.1, curve)
    near = {}
    for fc in STEPS:
        at(fc)
        near[fc] = round(taken(fc)[0], 3)
    row('at each of its 19 frequencies it is 3 dB down, within 0.1 dB', all(abs(v + 3.01) < 0.1 for v in near.values()), near)
    _, on_steps = taken(1000)
    at(3000)
    square = [[FULL if (BLOCK * k + i) * 1000 // RATE % 2 == 0 else -FULL for i in range(BLOCK)] for k in range(8)]
    out, _, _ = p.direct(square)
    settled = out[-BLOCK * 2:]
    # the model starts otherwise than the filter did: they are compared where both have settled into the square's own period
    model = butter_run(3000, flat(square))[-BLOCK * 2:]
    worst = max(abs(a - b) for a, b in zip(settled, model)) / FULL
    row('a square at full level is held within 32 bits, without a wrap, as the method with its bounds gives it',
        worst < 2e-3 and max(settled) == FULL and min(settled) == -FULL, [worst, max(settled), min(settled)])

    # coming and going, with a low tone that the filter leaves as loud as it is: every sample against the mix of the two
    at(0)
    low = sine(200, (1 << 31) * 10 ** (-3 / 20), 40)
    p.direct(low[:4])
    p.say('HRSET lpf=3000')
    p.run('hyperrig_lowpass_turn')
    coming, _, fade_steps = p.direct(low[4:16])
    x = flat(low[4:16])
    y = butter_run(3000, x)
    mix = [a + (b - a) * min(1024, i + 1) / 1024 for i, (a, b) in enumerate(zip(x, y))]
    off_way = max(abs(a - b) for a, b in zip(coming, mix)) / FULL
    step_in = max(abs(coming[i] - coming[i - 1]) for i in range(1, len(coming))) / max(abs(x[i] - x[i - 1]) for i in range(1, len(x)))
    p.say('HRSET lpf=0')
    p.run('hyperrig_lowpass_turn')
    going, _, _ = p.direct(low[16:28])
    x2 = flat(low[16:28])
    y2 = butter_run(3000, x + x2)[len(x):]
    mix2 = [a + (b - a) * max(0, 1024 - (i + 1)) / 1024 for i, (a, b) in enumerate(zip(x2, y2))]
    off_way2 = max(abs(a - b) for a, b in zip(going, mix2)) / FULL
    step_out = max(abs(going[i] - going[i - 1]) for i in range(1, len(going))) / max(abs(x2[i] - x2[i - 1]) for i in range(1, len(x2)))
    gone, _, gone_steps = p.direct(low[28:32])
    row('switched on it comes within 1,024 samples, and switched off it goes in as many: each sample is the mix of the two, and no step is larger than the tone\'s own',
        off_way < 1e-4 and off_way2 < 1e-4 and step_in < 1.02 and step_out < 1.02 and gone == flat(low[28:32]),
        [off_way, off_way2, step_in, step_out, fade_steps, gone_steps])

    # a change of frequency while it is on: the control scan's turns between the blocks, a tone of 8 kHz that it lets through more and more
    at(3000)
    high = sine(8000, (1 << 31) * 10 ** (-6 / 20), 120)
    p.direct(high[:8])
    p.say('HRSET lpf=12000')
    levels, peak, moving_steps = [], 0, 0
    for k in range(8, 120, 4):
        p.run('hyperrig_lowpass_turn')
        got, _, most = p.direct(high[k:k + 4])
        moving_steps = max(moving_steps, most)
        peak = max(peak, max(abs(v) for v in got))
        levels.append(round(db(level(got, 8000) / level(flat(high[k:k + 4]), 8000)), 2))
    row('a change of frequency goes there by itself, a quarter of the way in each turn of the control scan: the tone comes up, never falls, and no sample is over the tone\'s own',
        all(b >= a - 0.05 for a, b in zip(levels, levels[1:])) and butter_db(3000, 8000) < levels[0] < butter_db(12000, 8000) - 3
        and abs(levels[-1] - butter_db(12000, 8000)) < 0.1 and peak <= max(abs(v) for v in flat(high)) * 1.02, [levels, peak])

    ticks = {k: round(v * CYCLES / TICK) for k, v in {'off': off_steps, 'on': on_steps, 'coming': fade_steps, 'changing': moving_steps}.items()}
    row('the instructions of a block: off some ten ticks, on under the 760 that the firmware counts', ticks['off'] < 20 and ticks['on'] <= 760, ticks)
    print('   ticks of a block, low-pass', json.dumps(ticks), flush=True)

    # --- room ---
    r = Pedal(build)
    r.mem.write(r.where[places.CONTROL] + 48, struct.pack('<I', 22700))
    load = lambda: int(next(x for x in r.say('FXS') if 'cpu=' in x).split('cpu=')[1].split('/')[0])  # noqa: E731
    counted = {'none': load()}
    r.say('HRSET lpf=5000')
    counted['low-pass'] = load() - counted['none']
    r.set(stored(0, [profile('a', 6, 20, -50)]))
    counted['with a profile, its low cut and its gate'] = load() - counted['none']
    r.say('GTR -1')
    r.say('HRSET lpf=0')
    counted['off again'] = load() - counted['none']
    row('the firmware counts 760 ticks for the low-pass while it is on, beside a profile\'s, and none when it is off',
        [counted[k] for k in ('low-pass', 'with a profile, its low cut and its gate', 'off again')] == [760, 760 + 1566, 0], counted)
    r.mem.write(r.where[places.CONTROL] + 48, struct.pack('<I', counted['none'] + 340 + 500))
    r.say('HRSET lpf=5000')
    full = r.say('FXA Q 99 boost')
    r.say('HRSET lpf=0')
    fits = r.say('FXA Q 99 boost')
    row('a block that fits without the low-pass is refused with it, as for the global EQ', full[:1] == ['ERR FXA not enough CPU']
        and fits[:1] and fits[0].startswith('FXA id='), [full, fits])

    # --- the application's audio task ---
    def task(lines, blocks):
        q = Pedal(build)
        for line in lines:
            q.say(line)
        q.run('hyperrig_lowpass_turn')
        out = []
        for b in blocks:
            out += q.frame(b)[0]
        return out

    same = task(['HRSET press=1'], tone)
    row('in the audio task, with the low-pass off the output is the same samples as before', same == plain, [plain[-3:], same[-3:]])
    high = sine(9000, (1 << 31) * 10 ** (-24 / 20), 40)
    plain_high = task([], high)
    cut_high = task(['HRSET lpf=3000'], high)
    down = db(level(cut_high[-BLOCK * 16:], 9000) / max(level(plain_high[-BLOCK * 16:], 9000), 1))
    kept_low = task(['HRSET lpf=3000'], tone)
    as_was = db(level(kept_low[-BLOCK * 8:], 1000) / max(level(plain[-BLOCK * 8:], 1000), 1))
    row('in the audio task, the low-pass at 3 kHz takes 9 kHz down by its method, and leaves 1 kHz within its own 0.1 dB',
        abs(down - butter_db(3000, 9000)) < 0.3 and abs(as_was - butter_db(3000, 1000)) < 0.05, [round(down, 2), round(butter_db(3000, 9000), 2), round(as_was, 3)])
    low60 = sine(60, (1 << 31) * 10 ** (-24 / 20), 40)
    both = task(['GTR =' + stored(0, [profile('a', 0, 60)]).hex(), 'HRSET lpf=3000'], low60)
    cut60 = db(level(both[-BLOCK * 16:], 60) / max(level(task([], low60)[-BLOCK * 16:], 60), 1))
    both_high = task(['GTR =' + stored(0, [profile('a', 0, 60)]).hex(), 'HRSET lpf=3000'], high)
    down_too = db(level(both_high[-BLOCK * 16:], 9000) / max(level(plain_high[-BLOCK * 16:], 9000), 1))
    row('with a profile in use both work: its low cut on 60 Hz, the low-pass on 9 kHz', abs(cut60 - cut_response(60, 60)) < 0.3
        and abs(down_too - butter_db(3000, 9000) - cut_response(60, 9000)) < 0.3, [round(cut60, 2), round(down_too, 2)])

    # --- kept: the section S of HyperRig's record ---
    def keep(lines):
        k = scenes.Pedal(build)
        k.stored, k.written = None, None
        for line in lines:
            k.say(line)
        k.say('OWN keep')
        record = k.written or b''
        length = struct.unpack_from('<I', record, 4)[0] if len(record) >= 8 else 0
        return record, section_list(record[40:40 + length])

    first, sections = keep([])
    row('while both are as at first the record has no section S', ord('S') not in sections and len(first) > 40, {chr(a): b.hex() for a, b in sections.items()})
    record, sections = keep(['HRSET press=1', 'HRSET lpf=6000'])
    alone = [keep(['HRSET press=1'])[1].get(ord('S')), keep(['HRSET lpf=3000'])[1].get(ord('S')), keep(['HRSET lpf=12000'])[1].get(ord('S'))]
    row('OWN keep writes them as the section S: a byte of bits and the low-pass in hundreds of Hz', sections.get(ord('S')) == bytes([1, 60])
        and alone == [bytes([1, 0]), bytes([0, 30]), bytes([0, 120])], [{chr(a): b.hex() for a, b in sections.items()}, alone])
    back, _ = keep(['HRSET press=1', 'HRSET lpf=6000', 'HRSET press=0', 'HRSET lpf=0'])
    row('set back to what they were at first, the record is the bytes it was without them', back == first, [back.hex()[:120], first.hex()[:120]])
    k2 = scenes.Pedal(build)
    k2.stored = record
    asked = said('HRSET', k2)
    k3 = scenes.Pedal(build)
    k3.stored = record
    k3.run('hyperrig_options_turn')
    k3.run('hyperrig_lowpass_turn')
    tones, heard = sine(12000, (1 << 31) * 10 ** (-6 / 20), 24), []
    for b in tones:
        k3.mem.write(SCRATCH, struct.pack(f'<{BLOCK}i', *b))
        k3.run('hyperrig_profile_input', SCRATCH, UNITY)
        heard += struct.unpack(f'<{BLOCK}i', k3.mem.read(SCRATCH, 4 * BLOCK))
    down = db(level(heard[-BLOCK * 16:], 12000) / level(flat(tones[-16:]), 12000))
    row('another run reads them when the console asks first, and at the first turn of the control scan the low-pass is there',
        asked == (1, 6000, 0) and said('HRSET', k3) == (1, 6000, 0) and abs(down - butter_db(6000, 12000)) < 0.1, [asked, round(down, 2)])
    k4 = scenes.Pedal(build)
    k4.at[k4.where['settings_store_record_store']] = lambda a: 0
    k4.at[k4.where['mode_and_settings_record_scan']] = lambda a: 0
    k4.stored, k4.written = record, None
    k4.say('HRSET lpf=4500')
    result = k4.run('hyperrig_settings_keep')
    again = section_list((k4.written or b'')[40:40 + struct.unpack_from('<I', k4.written or bytes(8), 4)[0]])
    row('GSAVE keeps a change of them', result == 0 and again.get(ord('S')) == bytes([1, 45]), [result, (again.get(ord('S')) or b'').hex()])
    seen = {}
    for name, section in (('a byte of other bits and a frequency that is none of its steps', b'S\x02\x00\xfe\x1f'), ('a byte alone', b'S\x01\x00\x01'),
                          ('three bytes', b'S\x03\x00\x01\x50\x07'), ('a frequency over the top', b'S\x02\x00\x00\x7d'),
                          ('trim below range', b'S\x03\x00\x01\x50\xe1'), ('trim above range', b'S\x03\x00\x01\x50\x0d')):
        k5 = scenes.Pedal(build)
        k5.stored = record_of(b'HRS1\x01' + section)
        seen[name] = said('HRSET', k5)
    row('section S reads older layouts and ignores individual settings outside their ranges',
        seen == {'a byte of other bits and a frequency that is none of its steps': (0, 0, 0), 'a byte alone': (1, 0, 0), 'three bytes': (1, 8000, 7),
                 'a frequency over the top': (0, 0, 0), 'trim below range': (1, 8000, 0), 'trim above range': (1, 8000, 0)}, seen)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    args = parser.parse_args(argv)
    rows = check(args.build)
    held = all(r['held'] for r in rows)
    print(json.dumps({'kind': 'mini-profiles-check', 'build': args.build.name, 'hardware_test': False, 'held': held, 'checks': len(rows)}))
    return 0 if held else 1


if __name__ == '__main__':
    raise SystemExit(main())
