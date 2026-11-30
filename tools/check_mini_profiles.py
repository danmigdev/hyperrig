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
Nothing of this is a hardware or audio test: the converter, the processor's time and a guitar are not simulated.

Usage, from the repository root:
    python -B tools/check_mini_profiles.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product."""
from __future__ import annotations

import argparse
import cmath
import json
import math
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
    return rows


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
