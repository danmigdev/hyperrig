"""Run M0 of the plan (docs/plans/20261206_012220_smoother_changes_1_5_0.md, 2.4 and 2.5): the presets the measuring runs
change between, made from the base preset (2A, slot 3) through the console and saved to the five scratch slots.

    X1 (slot 24)  the base with other knob values (the same chain: the quick way of a preset change)
    X2 (slot 25)  the base with another capture of the same shape, the same cab IR
    X3 (slot 26)  the base with another cab IR, the same capture
    X4 (slot 27)  the base with both others, the cab block with an IR of its own, the delay's feedback at its top, and a reverb
    XS (slot 28)  the base with five scenes: 0 as it is, 1 knobs only, 2 the delay and the reverb switched off, 3 a capture of
                  its own, 4 the cab block's own IR

The console forms are the firmware's and the editor's (app/mini/mini-dev-rules.js, mini-profile-fx.js): PLOAD n, FXS, FXT,
FXP id knob value, FXE id 0|1, FXA Q 99 type, FXIR id slot, CLOAD n, ILOAD n, PSAVE n name, SNAPSAVE k, SNAPCAP k capture,
SNAP k, PDEL n. Every step is checked by its answer; at the first answer that is not the expected one the script stops and
says what it had done by then.

X4's extras beside the base's chain, whose memory for effects is full on the measured pedal: the cab block that is there
gets the IR of its own (no second cab block is added); the delay that is there gets the long feedback; and for the reverb a
spring is asked for (the smallest, 6 KB), and when the pedal refuses it for memory or processor the chain's own Ambience,
which is a reverb with a tail, stands in. What was done is in the report.

WHAT IT DOES TO THE PEDAL: it loads presets, changes knobs, capture and cab IR of what plays (so the sound changes, though the
script plays nothing by itself), and SAVES to the scratch slots, eleven pair writes in all (five PSAVE, six SNAPSAVE). It writes to no other slot: a slot
outside 24 to 28 is refused, and the base, bank 2 and HyperRig's record are only read. Take a backup with the editor first.

    python -B tools/measure/m0_presets.py --dry-run                         the words, and a pedal made of text answering
    python -B tools/measure/m0_presets.py --port COM4 --out build/measure/m0-01
    python -B tools/measure/m0_presets.py --port COM4 --out build/measure/m0-remove --remove      the five removed again (PDEL)

It takes about a minute. Nothing here is a hardware test by itself."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answers  # noqa: E402
from console import Console, DryLink, SerialLink, write_json  # noqa: E402

SCRATCH = range(24, 29)
NAMES = {'x1': 'X1 KNOBS', 'x2': 'X2 CAPTURE', 'x3': 'X3 CAB', 'x4': 'X4 BOTH', 'xs': 'XS SCENES'}
DEFAULT = {'x1': 24, 'x2': 25, 'x3': 26, 'x4': 27, 'xs': 28}


class Stopped(Exception):
    """An answer that was not the expected one."""


class Maker:
    def __init__(self, console, base, slots, *, capture=None, ir=None, own_ir=None, replace=False, say=print, pause=1.5):
        self.c, self.base, self.slots, self.replace, self.say, self.pause = console, base, slots, replace, say, pause
        self.asked = {'capture': capture, 'ir': ir, 'own_ir': own_ir}
        self.done, self.report = [], {'made': {}, 'notes': []}

    # --- one step ---
    def step(self, word, good, what):
        """The word; `good(lines)` says whether the answer is the expected one and gives what was read."""
        lines = self.c.ask(word, timeout=12)
        got = good(lines)
        if not got:
            raise Stopped(f'{word!r} ({what}) answered {lines!r}')
        self.done.append(what)
        return got

    def load(self, slot):
        return self.step(f'PLOAD {slot}', lambda l: (answers.pload(l) or {}).get('slot') == slot and answers.pload(l), f'preset {slot} loaded')

    def chain(self):
        return self.step('FXS', lambda l: answers.fxs(l) if answers.fxs(l) and answers.fxs(l)['blocks'] else None, 'the chain read')['blocks']

    def knob(self, block, name, value):
        names = [p['name'] for p in self.types[block['type']]['params']]
        if name not in names:
            return None
        return self.step(f"FXP {block['id']} {names.index(name)} {value}", lambda l: l[:1] == [f'FXP ok {value}'] and l, f"{block['type']} {name} = {value}")

    def other_value(self, block, name, by):
        spec = next((p for p in self.types[block['type']]['params'] if p['name'] == name), None)
        if not spec:
            return None
        now = block['p'][[p['name'] for p in self.types[block['type']]['params']].index(name)]
        return now + by if now + by <= spec['max'] else max(spec['min'], now - by)

    def save(self, key, check):
        slot, name = self.slots[key], NAMES[key]
        got = self.step(f'PSAVE {slot} {name}', lambda l: (answers.psave(l) or {}).get('slot') == slot and answers.psave(l)['name'] == name and answers.psave(l),
                        f'{name} saved to slot {slot}')
        if not check(got):
            raise Stopped(f'PSAVE {slot} stored capture={got["capture"]} ir={got["ir"]}, which is not what {name} is meant to hold')
        self.report['made'][key] = {'slot': slot, 'name': name, **{k: got[k] for k in ('blocks', 'capture', 'ir')}}
        self.c.wait(self.pause)                           # the pedal erases the block it retired when nobody plays
        return got

    def scene(self, k, what):
        self.step(f'SNAPSAVE {k}', lambda l: answers.snapsave(l) == {'scene': k, 'preset': self.slots['xs']} and l, f'scene {k} ({what}) saved')
        self.c.wait(self.pause)

    def back(self):
        self.step('SNAP 0', lambda l: (answers.snap(l) or {}).get('scene') == 0 and l, 'scene 0 again')

    # --- the whole ---
    def survey(self):
        ask = self.c.ask
        self.hrid = answers.hrid(ask('HRID'))
        listed, self.types = answers.plist(ask('PLIST')), answers.fxt(ask('FXT'))
        captures, irs = answers.library(ask('CLIST'), 'CLIST'), answers.library(ask('ILIST'), 'ILIST')
        self.before = answers.pstat(ask('PSTAT'))
        if not (self.hrid and listed and self.types and captures and irs):
            raise Stopped('the pedal did not answer HRID, PLIST, FXT, CLIST and ILIST as HyperRig does')
        presets = listed['presets']
        if self.base not in presets:
            raise Stopped(f'there is no preset in slot {self.base} to start from')
        base = presets[self.base]
        for key, slot in self.slots.items():
            if slot in presets and (presets[slot]['name'] != NAMES[key] or not self.replace):
                raise Stopped(f"slot {slot} holds '{presets[slot]['name']}': " + ('made by this script before; pass --replace to make it again'
                              if presets[slot]['name'] == NAMES[key] else 'not made by this script; it is left alone'))
        pick = lambda asked, have, avoid, what: asked if asked is not None else next((n for n in sorted(have) if n not in avoid), None)
        self.capture = pick(self.asked['capture'], captures['slots'], {base['capture']}, 'capture')
        self.ir = pick(self.asked['ir'], irs['slots'], {base['ir']}, 'cab IR')
        self.own_ir = pick(self.asked['own_ir'], irs['slots'], {base['ir'], self.ir}, 'cab IR')
        if self.own_ir is None:                           # two IRs only: the block's own is the one the preset had
            self.own_ir = base['ir'] if base['ir'] in irs['slots'] else None
        problems = [what for what, n, have in (('another capture', self.capture, captures['slots']), ('another cab IR', self.ir, irs['slots']),
                                               ('a cab IR for the block', self.own_ir, irs['slots'])) if n not in have]
        if problems or self.capture == base['capture'] or self.ir == base['ir']:
            raise Stopped(f'the libraries do not have {problems or "a capture and a cab IR other than the base preset has"}')
        self.report.update({'firmware': self.hrid, 'base': {'slot': self.base, **base}, 'other_capture': self.capture, 'other_ir': self.ir,
                            'own_ir': self.own_ir, 'store_before': self.before})

    def blocks(self):
        chain = self.chain()
        find = lambda *kinds: next((b for b in chain if b['type'] in kinds), None)
        reverbs = [name for name, t in self.types.items() if t['category'] == 'reverb']
        return chain, find('delay'), find('ir'), find(*reverbs)

    def make(self):
        self.survey()
        base, ours = self.report['base'], self.slots
        # X1: the same chain, other knob values
        self.load(self.base)
        chain, delay, cab, reverb = self.blocks()
        turned = []
        for block, name, by in ((delay, 'mezcla_pct', 15), (delay, 'realim_pct', 10)) if delay else ((chain[0], self.types[chain[0]['type']]['params'][0]['name'], 1),):
            value = self.other_value(block, name, by)
            if value is not None and self.knob(block, name, value):
                turned.append((block['type'], name, value))
        if not turned:
            raise Stopped('no knob of the base preset could be given another value for X1')
        self.save('x1', lambda got: (got['capture'], got['ir']) == (base['capture'], base['ir']))
        self.report['made']['x1']['knobs'] = turned
        # X2: another capture
        self.load(self.base)
        self.step(f'CLOAD {self.capture}', lambda l: (answers.cload(l) or {}).get('slot') == self.capture and l, f'capture {self.capture} loaded')
        self.save('x2', lambda got: (got['capture'], got['ir']) == (self.capture, base['ir']))
        # X3: another cab IR
        self.load(self.base)
        self.step(f'ILOAD {self.ir}', lambda l: answers.iload(l) == {'slot': self.ir} and l, f'cab IR {self.ir} loaded')
        self.save('x3', lambda got: (got['capture'], got['ir']) == (base['capture'], self.ir))
        # X4: both, the cab block's own IR, a long delay, a reverb
        self.load(self.base)
        self.step(f'CLOAD {self.capture}', lambda l: (answers.cload(l) or {}).get('slot') == self.capture and l, f'capture {self.capture} loaded')
        self.step(f'ILOAD {self.ir}', lambda l: answers.iload(l) == {'slot': self.ir} and l, f'cab IR {self.ir} loaded')
        chain, delay, cab, reverb = self.blocks()
        extras = {}
        if cab:
            lines = self.c.ask(f"FXIR {cab['id']} {self.own_ir}", timeout=12)
            extras['cab_own_ir'] = self.own_ir if lines[:1] == [f"FXIR ok {cab['id']} {self.own_ir}"] else f'refused: {lines}'
        else:
            extras['cab_own_ir'] = 'the base preset has no cab block: none'
        if delay:
            top = next(p['max'] for p in self.types['delay']['params'] if p['name'] == 'realim_pct')
            self.knob(delay, 'realim_pct', top)
            extras['delay_feedback'] = top
        else:
            extras['delay_feedback'] = 'the base preset has no delay: none'
        lines = self.c.ask('FXA Q 99 spring', timeout=12)
        if lines and lines[0].startswith('FXA id=') and lines[0].endswith(' spring'):
            extras['reverb'] = 'a spring added'
        elif answers.error(lines):
            extras['reverb'] = (f"the pedal refused a spring ({answers.error(lines)}): the chain's own {reverb['type']} stands in" if reverb
                                else f'the pedal refused a spring ({answers.error(lines)}) and the chain has no reverb: X4 has none')
        else:
            raise Stopped(f"'FXA Q 99 spring' answered {lines!r}")
        self.done.append(f'X4 extras: {extras}')
        self.save('x4', lambda got: (got['capture'], got['ir']) == (self.capture, self.ir))
        self.report['made']['x4'].update(extras)
        if any(str(v).startswith(('refused', 'the pedal refused')) for v in extras.values()):
            self.report['notes'].append(f'X4: {extras}')
        # XS: scenes
        self.load(self.base)
        self.save('xs', lambda got: (got['capture'], got['ir']) == (base['capture'], base['ir']))
        chain, delay, cab, reverb = self.blocks()
        scenes = {0: 'as the preset is'}
        self.scene(0, scenes[0])
        if delay:
            for name, by in (('mezcla_pct', 15), ('realim_pct', 10)):
                self.knob(delay, name, self.other_value(delay, name, by))
            scenes[1] = "knobs only (the delay's mix and feedback)"
        else:
            name = self.types[chain[0]['type']]['params'][0]['name']
            self.knob(chain[0], name, self.other_value(chain[0], name, 1))
            scenes[1] = f"knobs only ({chain[0]['type']} {name})"
        self.scene(1, scenes[1])
        self.back()
        off = [b for b in (delay, reverb) if b]
        for b in off:
            self.step(f"FXE {b['id']} 0", lambda l: l[:1] and l[0].startswith('FXE ok') and l, f"{b['type']} switched off")
        scenes[2] = 'switched off: ' + (', '.join(b['type'] for b in off) or 'nothing (the chain has neither a delay nor a reverb)')
        self.scene(2, scenes[2])
        self.back()
        self.scene(3, 'before its capture')
        own = base['capture']
        self.step(f'SNAPCAP 3 {self.capture}', lambda l: (answers.snapcap(l) or {}).get('of', [None] * 4)[3] == self.capture and l, f'scene 3 takes capture {self.capture}')
        scenes[3] = f'the capture {self.capture} of its own (the preset has {own})'
        self.scene(3, scenes[3])
        self.back()
        if cab:
            self.step(f"FXIR {cab['id']} {self.own_ir}", lambda l: l[:1] == [f"FXIR ok {cab['id']} {self.own_ir}"] and l, f"the cab block's own IR {self.own_ir}")
            scenes[4] = f"the cab block's own IR {self.own_ir}"
            self.scene(4, scenes[4])
            self.back()
        else:
            self.report['notes'].append('XS has no scene 4: the base preset has no cab block')
        self.report['made']['xs']['scenes'] = scenes
        # the pedal as it was, and what it holds now
        self.load(self.base)
        self.check()
        return self.report

    def check(self):
        listed = answers.plist(self.c.ask('PLIST'))['presets']
        for key, made in self.report['made'].items():
            there = listed.get(made['slot'])
            if not there or there['name'] != made['name'] or (there['capture'], there['ir']) != (made['capture'], made['ir']):
                raise Stopped(f"after the saves PLIST does not show {made['name']} in slot {made['slot']} as it was stored: {there}")
        self.report['store_after'] = answers.pstat(self.c.ask('PSTAT'))
        before, after = self.before or {}, self.report['store_after'] or {}
        if after.get('sync', 0) > before.get('sync', 0):
            self.report['notes'].append(f"{after['sync'] - before['sync']} of the saves had to erase a block themselves (no erased spare was left)")
        self.done.append('PLIST shows the five as they were stored')

    def remove(self):
        listed = answers.plist(self.c.ask('PLIST'))
        if not listed:
            raise Stopped('PLIST was not answered')
        presets, removed, left = listed['presets'], [], []
        if self.base in presets:
            self.load(self.base)
        for key, slot in self.slots.items():
            if slot not in presets:
                left.append(f'slot {slot}: empty')
            elif presets[slot]['name'] != NAMES[key]:
                left.append(f"slot {slot}: holds '{presets[slot]['name']}', not made by this script; left alone")
            else:
                self.step(f'PDEL {slot}', lambda l: l[:1] == [f'PDEL ok {slot}'] and l, f'{NAMES[key]} removed from slot {slot}')
                removed.append(slot)
                self.c.wait(self.pause)
        self.report.update({'removed': removed, 'left': left, 'store_after': answers.pstat(self.c.ask('PSTAT'))})
        return self.report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--port')
    parser.add_argument('--out', type=Path, help='a new folder for the log and the report (not needed for a dry run)')
    parser.add_argument('--dry-run', action='store_true', help='no port: the words are printed and a pedal made of text answers')
    parser.add_argument('--base', type=int, default=3, help='the preset to start from (2A is slot 3); only read')
    for key, slot in DEFAULT.items():
        parser.add_argument(f'--{key}', type=int, default=slot, help=f'the scratch slot of {NAMES[key]} (default {slot})')
    parser.add_argument('--capture', type=int, help='the other capture (default: the first of the library that the base has not)')
    parser.add_argument('--ir', type=int, help='the other cab IR (default: the first that the base has not)')
    parser.add_argument('--own-ir', type=int, help="the cab block's own IR (default: a third one when there is one)")
    parser.add_argument('--replace', action='store_true', help='make again what this script made before in these slots')
    parser.add_argument('--remove', action='store_true', help='remove the five again (PDEL), each only when it is the one this script made')
    args = parser.parse_args(argv)
    slots = {key: getattr(args, key) for key in DEFAULT}
    outside = {key: slot for key, slot in slots.items() if slot not in SCRATCH}
    if outside or len(set(slots.values())) != len(slots) or args.base in slots.values():
        parser.error(f'the scratch slots are 24 to 28, each used once, and not the base: {outside or slots}')
    if not args.dry_run and not (args.port and args.out):
        parser.error('--port COMn and --out FOLDER, or --dry-run')
    if args.out:
        if args.out.exists() and any(args.out.iterdir()):
            parser.error(f'{args.out} is not empty: a run writes into a new folder')
        args.out.mkdir(parents=True, exist_ok=True)
    print('M0: this run loads presets and changes what plays (the sound changes; it plays nothing by itself), and it '
          + ('REMOVES the presets it made from' if args.remove else 'SAVES presets to') + f' the scratch slots {sorted(slots.values())}. No other slot is written.')
    if args.dry_run:
        from fake import FakePedal
        pedal = FakePedal()
        if args.remove:                                   # something to remove: what a run before would have made
            quiet = Console(DryLink(pedal), None, quiet=0, wait=lambda s: pedal.quiet(), save_slots=slots.values(), edit=True)
            Maker(quiet, args.base, slots, say=lambda *a: None).make()
        link = DryLink(pedal)
    else:
        link = SerialLink(args.port)
    console = Console(link, args.out / 'console.log' if args.out else None, quiet=0 if args.dry_run else 0.15, echo=print if args.dry_run else None,
                      wait=(lambda seconds: pedal.quiet()) if args.dry_run else time.sleep, save_slots=slots.values(), edit=True)
    maker = Maker(console, args.base, slots, capture=args.capture, ir=args.ir, own_ir=args.own_ir, replace=args.replace)
    try:
        report = maker.remove() if args.remove else maker.make()
        code = 0
    except Stopped as stop:
        report = {**maker.report, 'stopped': str(stop), 'done_before': maker.done, 'loaded_now': console.current}
        print(f'STOPPED: {stop}')
        print('done before that: ' + ('; '.join(maker.done) or 'nothing'))
        print(f'the pedal now: preset {console.current} is loaded; saved so far: {sorted(m["slot"] for m in maker.report["made"].values())}')
        code = 2
    finally:
        console.close()
    report.update({'run': 'M0', 'words_sent': console.sent, 'dry_run': bool(args.dry_run), **({'hardware_test': False} if args.dry_run else {})})
    if args.out:
        write_json(args.out / 'report.json', report)
    print(json.dumps({k: v for k, v in report.items() if k not in ('words_sent', 'base')}, indent=2))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
