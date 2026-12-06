"""A pedal made of text, for the dry runs of the measuring scripts and for their tests: it answers the console words the runs
send in the forms the firmware uses, from a small model of presets, chain, scenes, captures and cabs. It starts as the
measured pedal was read on 6 December 2026: 1A and 1B, the three presets of bank 2 (slots 3, 4, 5), HyperRig's record in
slot 30, five captures of one shape, three cab IRs.

It is not the firmware and proves nothing about it: times, memory and sound here are made up. What a run does with a real
pedal is only known from that pedal."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OWN = {'ambience': (46, 'reverb', 9300, 12000, [('size_pct', 0, 100, 50), ('decay_pct', 0, 100, 40), ('mezcla_pct', 0, 100, 25), ('tono_pct', 0, 100, 50),
                                               ('pre_ms', 0, 100, 10), ('nivel_db', -24, 12, 0), ('duck_pct', 0, 100, 0)])}
POOL = 65536


def types_of_the_application():
    """{name: {id, cost, category, mem, params}} from the answers a pedal once gave (tests/data/pedal_answers.json), and Ambience."""
    lines = json.loads((ROOT / 'tests/data/pedal_answers.json').read_bytes())['FXT']
    types, now = {}, None
    for line in lines:
        m = re.match(r'FXT (\d+) (\S+) cost=(\d+) cat=(\S+) mem=(\d+)', line)
        if m:
            now = types[m.group(2)] = {'id': int(m.group(1)), 'cost': int(m.group(3)), 'category': m.group(4), 'mem': int(m.group(5)), 'params': []}
            continue
        m = re.match(r'FXT\s+(\d+) (\S+) (-?\d+)\.\.(-?\d+) \((-?\d+)\)$', line)
        if m and now is not None:
            now['params'].append((m.group(2), int(m.group(3)), int(m.group(4)), int(m.group(5))))
    for name, (ident, category, cost, mem, params) in OWN.items():
        types[name] = {'id': ident, 'cost': cost, 'category': category, 'mem': mem, 'params': params}
    return types


def block(types, ident, section, kind, **knobs):
    row = [default for _, _, _, default in types[kind]['params']] + [0] * 7
    out = {'id': ident, 'section': section, 'type': kind, 'on': 1, 'p': row[:7]}
    for name, value in knobs.items():
        out['p'][[n for n, *_ in types[kind]['params']].index(name)] = value
    return out


class FakePedal:
    def __init__(self, *, ir_memory=16192, probe=True, wrong=None):
        """ir_memory: what the cab's convolution holds of the pool here, set so that 2A's chain fills it as the pedal's does.
        wrong: {console line: answer lines} to say in place of the model's, for the tests of what a run does then."""
        self.types = t = types_of_the_application()
        self.ir_memory, self.probe, self.wrong, self.heard = ir_memory, probe, dict(wrong or {}), []
        chains = {
            3: [block(t, 0, 'P', 'comp'), block(t, 1, 'P', 'ts9'), block(t, 2, 'Q', 'ir'), block(t, 3, 'Q', 'vibrato'), block(t, 4, 'Q', 'delay'), block(t, 5, 'Q', 'ambience')],
            4: [block(t, 0, 'P', 'gate'), block(t, 1, 'P', 'ts9'), block(t, 2, 'Q', 'ir'), block(t, 3, 'Q', 'geq'), block(t, 4, 'Q', 'delay')],
            5: [block(t, 0, 'P', 'gate'), block(t, 1, 'P', 'ts9'), block(t, 2, 'Q', 'ir'), block(t, 3, 'Q', 'geq'), block(t, 4, 'Q', 'delay'), block(t, 5, 'Q', 'ambience')],
            1: [block(t, 0, 'Q', 'boost')], 0: [],
        }
        meta = {0: ('Preset 1A', -1, -1), 1: ('Preset 1B', 1, -1), 3: ('CLEAN AMB', 2, 1), 4: ('LOWGAIN LEAD', 3, 1), 5: ('CRNCH RHYTM', 4, 2)}
        self.presets = {n: {'name': name, 'capture': c, 'ir': i, 'chain': chains[n], 'scenes': {}, 'snapcap': [-1] * 8} for n, (name, c, i) in meta.items()}
        self.presets[30] = {'name': 'HyperRig', 'capture': -1, 'ir': -1, 'chain': [], 'scenes': {}, 'snapcap': [-1] * 8, 'own': True}
        self.captures = {0: '94 Match C30 A 3 MV30', 1: 'A2-Lite 0 layers', 2: 'Victory MKX Clean', 3: 'Marshall 1959BJA SUPER', 4: 'PEAVEY - 5150 II - CRUN'}
        self.irs = {0: ("3 OH 412 TRAD V30-MB1 L", 2042), 1: ('ML_JAZZ_120', 8090), 2: ('ML_ORNG', 4012)}
        self.stat = {'erased': 2, 'garbage': 0, 'seq': 81, 'bg': 0, 'sync': 0}
        self.events, self.seq, self.clock, self.tone, self.locks = [], 0, 1000, None, 0
        self.load(3)

    # --- the model ---
    def load(self, slot):
        stored = self.presets[slot]
        self.current, self.chain = slot, copy.deepcopy(stored['chain'])
        self.capture, self.ir, self.scene = stored['capture'], stored['ir'], 0 if stored['scenes'] else -1
        self.scenes, self.snapcap = copy.deepcopy(stored['scenes']), list(stored['snapcap'])

    def used(self, chain=None):
        return sum(self.types[b['type']]['mem'] + (self.ir_memory if b['type'] == 'ir' else 0) for b in (self.chain if chain is None else chain) if b['on'])

    def find(self, ident):
        return next((b for b in self.chain if b['id'] == ident), None)

    def event(self, name, a, b):
        self.seq += 1
        self.events.append(f'EV {self.seq} {self.clock} {name} {a} {b}')

    def store(self, slot, name):
        self.presets[slot] = {'name': name, 'capture': self.capture if self.snapcap[max(self.scene, 0)] < 0 else self.presets.get(self.current, {}).get('capture', self.capture),
                              'ir': self.ir, 'chain': copy.deepcopy(self.chain), 'scenes': copy.deepcopy(self.scenes), 'snapcap': list(self.snapcap)}
        self.current = slot
        if self.stat['erased']:
            self.stat['erased'] -= 1
            self.stat['garbage'] += 1
        else:
            self.stat['sync'] += 1
        self.stat['seq'] += 1
        self.event('flash', 1 << 24 | 0xC1000, 231000)

    def quiet(self):
        """The pedal by itself when nobody plays: a garbage block is erased."""
        if self.stat['garbage']:
            self.stat['garbage'] -= 1
            self.stat['erased'] += 1
            self.stat['bg'] += 1
            self.event('flash', 2 << 24 | 0xC1000, 46000)

    # --- the console ---
    def answer(self, line):
        self.heard.append(line)
        self.clock += 40
        if line in self.wrong:
            return list(self.wrong[line])
        word, _, rest = line.partition(' ')
        a = rest.split(' ') if rest else []
        handler = getattr(self, 'say_' + word, None)
        return handler(a, rest) if handler else [f'ERR {word} unknown']

    def say_PING(self, a, rest):
        return ['PONG tankm_fw M5.71 rel ble']

    def say_HRID(self, a, rest):
        return ['HRID 1 1.3.0-dev.6 e2dde652cd9ba0b3 banks=3']

    def say_PLIST(self, a, rest):
        rows = []
        for n in sorted(self.presets):
            s = self.presets[n]
            kinds = ','.join(b['section'].lower() + str(self.types[b['type']]['id']) for b in s['chain']) or '-'
            bits = sum(1 << k for k in s['scenes']) or (15 if n == 0 else 1 if n == 1 else 3)
            rows.append(f"PRE {n} {len(s['chain'])} {s['capture']} {s['ir']} '{s['name']}' t={kinds} s={bits}")
        return rows + [f'PLIST end current={self.current}']

    def say_PSTAT(self, a, rest):
        s = self.stat
        return [f"PSTAT live=16 erased={s['erased']} garbage={s['garbage']} old=0 bad=0 seq={s['seq']} bg={s['bg']} sync={s['sync']} glb=18/30 fw=1/16"]

    def say_CLIST(self, a, rest):
        return [f"CAP {n} 4892 '{name}' trim=0.0" for n, name in sorted(self.captures.items())] + [f'CLIST end current={self.capture} slots=15']

    def say_ILIST(self, a, rest):
        return [f"IRS {n} {size} '{name}' fs=48" for n, (name, size) in sorted(self.irs.items())] + [f'ILIST end current={self.ir} slots=8']

    def say_FXT(self, a, rest):
        rows = []
        for name, kind in sorted(self.types.items(), key=lambda item: item[1]['id']):
            rows.append(f"FXT {kind['id']} {name} cost={kind['cost']} cat={kind['category']} mem={kind['mem']}")
            rows += [f'FXT  {k} {p} {lo}..{hi} ({default})' for k, (p, lo, hi, default) in enumerate(kind['params'])]
        return rows + ['FXT end']

    def say_FXS(self, a, rest):
        rows, at = [], {'P': 0, 'Q': 0}
        for b in self.chain:
            mem = self.types[b['type']]['mem'] + (self.ir_memory if b['type'] == 'ir' else 0)
            rows.append(f"FX {b['section']}{at[b['section']]} id={b['id']} {b['type']} on={b['on']} p={','.join(map(str, b['p']))} ticks=1000 l=0 g=-1 fu=0 mem={mem}")
            at[b['section']] += 1
        return rows + ['FXS amp=1 on=1', f'FXS cpu=6570/24130 ticks (27%) mem_fx={self.used()} B', 'FXS c1=0 a=0 wait=0/0 jobs=0 to=0 seq=0 skip=0 laneB par=0',
                       'FXS eng=0 posts=0 takes=0 canc=0 lat=0/0 run=0',
                       f'FXS lockq=0 locks={self.locks} spinfull=0 spinmax_us=2443 heavy={self.locks // 2} hspinfull=0 hspinmax_us=1200 hsettle={self.locks // 3}',
                       'FXS peak=4406 ticks skipped=0']

    def say_PLOAD(self, a, rest):
        slot = int(a[0])
        if slot not in self.presets or self.presets[slot].get('own'):
            return ['ERR PLOAD empty or invalid slot']
        was = (self.capture, self.ir, [b['type'] for b in self.chain])
        self.load(slot)
        now = (self.capture, self.ir, [b['type'] for b in self.chain])
        ms = 3 if was == now else 40 + 170 * (was[0] != now[0]) + 260 * (was[1] != now[1])
        self.locks += 0 if was == now else 2 + 3 * (was[1] != now[1])
        self.event('pload', slot, ms)
        return [f"PLOAD ok {slot} '{self.presets[slot]['name']}' missing=0 capture={self.capture} ir={self.ir} ms={ms}"]

    def say_PSAVE(self, a, rest):
        slot, name = int(a[0]), rest.partition(' ')[2]
        if slot >= 30:
            return ['ERR PSAVE 0..29 <name>']
        self.store(slot, name)
        return [f"PSAVE ok {slot} '{name}' {len(self.chain)} blocks capture={self.presets[slot]['capture']} ir={self.ir}"]

    def say_PDEL(self, a, rest):
        slot = int(a[0])
        if slot not in self.presets or slot >= 30:
            return ['ERR PDEL']
        del self.presets[slot]
        if self.current == slot:
            self.current = -1
        return [f'PDEL ok {slot}']

    def say_SNAPS(self, a, rest):
        return ['SNAPS ' + ''.join('1' if k in self.scenes else '0' for k in range(8)) + f' current={self.scene}']

    def say_SNAPSAVE(self, a, rest):
        k = int(a[0])
        self.scenes[k] = {'blocks': copy.deepcopy(self.chain), 'capture': self.snapcap[k]}
        self.scene = k
        if self.current >= 0:
            self.store(self.current, self.presets[self.current]['name'])
        return [f'SNAPSAVE ok {k} preset={self.current}']

    def say_SNAP(self, a, rest):
        k = int(a[0])
        if k not in self.scenes:
            return ['ERR SNAP empty slot']
        had = {b['id']: b for b in self.chain}
        gated = False
        for b in self.scenes[k]['blocks']:
            if b['id'] in had:
                gated |= had[b['id']]['type'] == 'ir' and had[b['id']]['p'][2] != b['p'][2]
                had[b['id']].update(on=b['on'], p=list(b['p']))
        own = self.presets[self.current]['capture'] if self.current in self.presets else self.capture
        want = self.snapcap[k] if self.snapcap[k] >= 0 else own
        gated |= want != self.capture
        self.capture, self.scene = want, k
        return [f'SNAP ok {k} missing=0 ms={150 if gated else 1}']

    def say_SNAPCAP(self, a, rest):
        if a:
            k, c = int(a[0]), int(a[1])
            if k not in self.scenes or (c >= 0 and c not in self.captures):
                return ['ERR SNAPCAP']
            self.snapcap[k] = c
            if self.scene == k and c >= 0:
                self.capture = c
        own = self.presets[self.current]['capture'] if self.current in self.presets else self.capture
        return ['SNAPCAP ' + ' '.join(map(str, self.snapcap)) + f' preset={own}']

    def say_CLOAD(self, a, rest):
        if int(a[0]) not in self.captures:
            return ['ERR CLOAD empty or invalid slot (-1)']
        self.capture = int(a[0])
        return [f'CLOAD ok {a[0]} audio=2']

    def say_ILOAD(self, a, rest):
        if int(a[0]) not in self.irs:
            return ['ERR ILOAD empty or invalid slot']
        self.ir = int(a[0])
        return [f'ILOAD ok {a[0]}']

    def say_FXP(self, a, rest):
        b = self.find(int(a[0]))
        if not b:
            return ['ERR FXP no such block']
        b['p'][int(a[1])] = int(a[2])
        return [f'FXP ok {a[2]}']

    def say_FXE(self, a, rest):
        b = self.find(int(a[0]))
        if not b:
            return ['ERR FXE no such block']
        b['on'] = int(a[1])
        return [f'FXE ok cpu=6000/24130 ticks (25%) mem_fx={self.used()} B']

    def say_FXA(self, a, rest):
        if a[2] not in self.types:
            return ['ERR FXA unknown effect']
        new = {'id': min(set(range(16)) - {b['id'] for b in self.chain}), 'section': a[0], 'type': a[2], 'on': 1,
               'p': ([d for *_, d in self.types[a[2]]['params']] + [0] * 7)[:7]}
        if self.used(self.chain + [new]) > POOL:
            return [f"ERR FXA out of memory: need {-(-self.types[a[2]]['mem'] // 1024)} KB"]
        self.chain.append(new)
        return [f"FXA id={new['id']} {a[2]}", f'FX cpu=7000/24130 ticks (29%) mem_fx={self.used()} B']

    def say_FXR(self, a, rest):
        b = self.find(int(a[0]))
        if not b:
            return ['ERR FXR no such block']
        self.chain.remove(b)
        return [f'FXR ok cpu=5000/24130 ticks (20%) mem_fx={self.used()} B']

    def say_FXIR(self, a, rest):
        b, slot = self.find(int(a[0])), int(a[1])
        if not b or b['type'] != 'ir':
            return ['ERR FXIR usage']
        if slot >= 0 and slot not in self.irs:
            return ['ERR FXIR empty or invalid slot (-1)']
        b['p'][2] = slot + 1
        return [f'FXIR ok {a[0]} {a[1]}']

    def say_GSAVE(self, a, rest):
        self.event('flash', 1 << 24 | 0xFE480, 1900)
        return ['GSAVE ok slot=19/30']

    def say_CSAVE(self, a, rest):
        self.captures[int(a[0])] = rest.partition(' ')[2]
        return [f"CSAVE ok {a[0]} '{self.captures[int(a[0])]}' 4892 B"]

    def say_ISAVE(self, a, rest):
        self.irs[int(a[0])] = (rest.partition(' ')[2], self.irs[self.ir][1])
        return [f"ISAVE ok {a[0]} '{self.irs[int(a[0])][0]}' 4076 samples fs=48"]

    def say_STAT(self, a, rest):
        return ['AUD mode=2 in=812000 out=812000 blk=406000 ovr=0 und=0 full=0 pk_in=1200 pk_out=900 iis=0/0 err=0',
                'STG win=793 in=2433/5878 pre=975/2663 eng=129907/134236 post=5789/10698 out=828/1322 blk=139976/144893 lat=412/2380 isr=1498/3163',
                'W espera_c0=313 max=4524 split=0']

    def say_EVT(self, a, rest):
        return self.events[-24:] + [f'EVT end {self.seq} {len(self.events)} 0 0']

    def say_MEM(self, a, rest):
        return [f'MEM heap=242528 largest=12293 free=29112 B in 14 chunks (3 5 6) effects={self.used()} B arena=101024 B pool=65536 pool_used={self.used()}']

    def say_LVL(self, a, rest):
        return [f'LVL in=-642 out=-519 ci=0 co=0 fx=6570/24130 mem={self.used()} sk=0 m=2 g=0/0 b=1200 s=3 a=1 e=131410/170446 am=101024 c=11 p={self.current} tu=0 lim=0 ce=0 und=0 ovl=0']

    def say_CLKSTATE(self, a, rest):
        return ['CLKSTATE mhz=396 state=ok why=test target=396 hi=396 safe=0 boot=3 best=396 steps=360:ok,372:ok,384:ok,396:ok bud=24130 lim=170446 base=139976 eng=129907']

    def say_LIFE(self, a, rest):
        return ['LIFE v=1 boots=41 exc=0 wdg=0 asrt=0 tst=2 hours=31.4 since=M5.71']

    def say_CRASH(self, a, rest):
        return ['CRASH none']

    def say_LIM(self, a, rest):
        return ['LIM on=0 thr=-10 rel=100 lat=48 samples=0']

    def say_UAC(self, a, rest):
        return ['UAC 4 0 0 0 0 0 0 0 0 0']

    def say_INJBEGIN(self, a, rest):
        self.tone = bytearray(2 * int(a[0]))
        return [f'OK INJBEGIN {a[0]}']

    def say_INJB(self, a, rest):
        data = bytes.fromhex(a[1])
        self.tone[int(a[0]):int(a[0]) + len(data)] = data
        return [f'OK INJB {a[0]} {len(data)}']

    def say_INJ(self, a, rest):
        if a and a[0] == 'free':
            self.tone = None
        if a and a[0] == 'on' and self.tone is None:
            return ['ERR INJ no loop loaded (INJBEGIN / INJB first)']
        self.playing = bool(a and a[0] == 'on')
        return [f"INJ on={int(getattr(self, 'playing', False))} samples={len(self.tone) // 2 if self.tone is not None else 0} pos=0"]

    def say_PROBE(self, a, rest):
        if not self.probe:
            return ['ERR PROBE unknown']
        if rest == 'GAP ARM':
            return ['GAP armed']
        if rest.startswith('GAP DUMP'):
            start = int(a[2])
            rows = [f'GAP + {at} ' + ('0020002040150060' if not 64 <= i < 100 else '000000204c150060') * 1 for at in range(start, min(start + 128, 512), 8) for i in [at]]
            rows = [f'GAP + {at} ' + ''.join(('0020002040150060' if not 64 <= i < 100 else '000000204c150060') for i in range(at, at + 8))
                    for at in range(start, min(start + 128, 512), 8)]
            return rows + ['GAP end blocks=512 trig=64']
        if rest.startswith('GAP'):
            return ['GAP state=3 blocks=512 trig=64 gate=36 zero=36 low=36 first=64 last=99', 'GAP pause=0 hold=0 swap=0 late=21 under=0 in_low=0 mean=8192/8192',
                    'GAP unit=8192 period=175712 mhz=396']
        if rest.startswith('IRQ'):
            return ['IRQ n=1500 le125=1490 le2=10 le4=0 le8=0 le16=0 le32=0 more=0', 'IRQ most=140000 at=40600 half=87856 mhz=396']
        if rest.startswith('FLASH'):
            return ['FLASH n=40 sum=2900000 most=71000 ms=66000 mhz=396', 'FLASH c05=4 c1=0 c15=36 c2=0 c4=0 c8=0', 'FLASH c16=0 c32=0 c64=0 c128=0 more=0']
        if rest.startswith('RING'):
            return ['RING n=1900 fill=64/118/192 made=138000/141000/158000 starts=1', 'RING und=0 full=0 ovr=0 period=175712 latency=412 mhz=396']
        if rest.startswith('LAT'):
            return ['LAT mode=' + ('int' if 'INT' in a else 'cable') + ' rounds=16 found=16 least=412 most=413 median=413 level=268435456',
                    'LAT + 0 412 413 413 413 412 413 413 413', 'LAT + 8 413 413 412 413 413 413 413 413']
        if rest.startswith('MUSIC'):
            return ['MUSIC decode n=5000 sum=59000000 least=10044 most=47000 mix n=11000 sum=22000000 least=1989 most=2600',
                    'MUSIC out underruns=2 starts=3 queued=1290 refused=0 full=0 dropped=0 ring=0', 'MUSIC link gap_most=1500000 long_gaps=0',
                    'MUSIC more least=202 dry=45 work_most=3100000 hook=0']
        return ['ERR PROBE']
