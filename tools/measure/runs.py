"""What the measuring runs share (tools/measure/m1_words.py to m8_session.py; the plan's section 2.5): the command line, the
pedal's inventory, the classes of change of section 2.4, one change measured with what was before and after it, and the
summary with the figures of section 2.7. Each run writes into a new folder: console.log (every line sent and every answer,
with its time), records.json (each change) and summary.json.

Nothing here is a hardware test by itself: a run reports what a pedal answered, and says in its summary which firmware
that was."""
from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import answers  # noqa: E402
import tone  # noqa: E402
import trace  # noqa: E402
from console import Console, DryLink, SerialLink, write_json  # noqa: E402
from fake import FakePedal  # noqa: E402

SLOTS = {'base': 3, 'light': 1, 'heavy': 4, 'other': 5, 'x1': 24, 'x2': 25, 'x3': 26, 'x4': 27, 'xs': 28}
EXPECTED = {
    'T1': 'no gate, no pause', 'T2': 'no gate, no pause', 'T3': 'gate; one pause', 'T4': "gate; the capture's flash read inside it",
    'T5': "gate; the IR's flash read inside it, three pauses", 'T6': 'gate; the longest', 'T6b': 'gate; the longest',
    'T7': "gate; the capture's path switched on or off", 'T8a': 'no gate, no pause', 'T8b': 'no gate, or a gate for memory',
    'T8c': "gate around the capture's read and swap", 'T8d': 'gate and pause', 'T9': 'gate around the read and the swap',
    'T10': 'pauses without a gate', 'T10b': 'pauses without a gate'}
COUNTED = ('locks', 'spinfull', 'lockq', 'heavy', 'hspinfull', 'hsettle')


def arguments(description, *, rounds, sound=False):
    parser = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--port', help="the pedal's serial port, as COM4")
    parser.add_argument('--out', type=Path, required=True, help='a new folder for the log and the results')
    parser.add_argument('--dry-run', action='store_true', help='no port: the words are printed and a pedal made of text answers')
    parser.add_argument('--rounds', type=int, default=rounds)
    parser.add_argument('--classes', help='only these classes, as T1,T4,T8c')
    for name, slot in SLOTS.items():
        parser.add_argument(f'--{name}', type=int, default=slot, help=f'the preset slot of {name} (default {slot})')
    parser.add_argument('--capture-b', type=int, help='the other capture for the swap (default: the first that is not the preset\'s)')
    parser.add_argument('--ir-b', type=int, help='the other cab IR (default: the first that is not the preset\'s)')
    parser.add_argument('--allow-chain-edit', action='store_true',
                        help="also the classes that change the chain in the pedal's memory without storing it (T3: FXR, T10b: FXIR)")
    if sound:
        parser.add_argument('--makes-sound', action='store_true', help='play the tone in place of the input (it is heard)')
    return parser


def start(args, **leaves):
    """The folder, the console and the pedal's inventory. In a dry run the console is a pedal made of text."""
    if not args.dry_run and not args.port:
        raise SystemExit('--port COMn, or --dry-run')
    out = args.out
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f'{out} is not empty: a run writes into a new folder')
    out.mkdir(parents=True, exist_ok=True)
    if args.dry_run:                                      # a pedal made of text, with the presets M0 would have made on it
        import m0_presets
        pedal = FakePedal()
        scratch = {key: getattr(args, key) for key in m0_presets.DEFAULT}
        if all(slot in m0_presets.SCRATCH for slot in scratch.values()):
            m0_presets.Maker(Console(DryLink(pedal), None, quiet=0, wait=lambda seconds: pedal.quiet(), save_slots=scratch.values(), edit=True),
                             args.base, scratch, say=lambda *a: None).make()
        link, wait = DryLink(pedal), lambda seconds: pedal.quiet()
    else:
        link, wait = SerialLink(args.port), time.sleep
    console = Console(link, out / 'console.log', quiet=0 if args.dry_run else 0.15, echo=print if args.dry_run else None, wait=wait,
                      edit=getattr(args, 'allow_chain_edit', False), **leaves)
    inv = inventory(console)
    inv['dry_run'] = bool(args.dry_run)
    write_json(out / 'inventory.json', inv)
    return console, out, inv


def inventory(console):
    """Which firmware, at which clock, with which presets, captures and cabs; and whether it is a probe build."""
    ask = console.ask
    out = {'hrid': answers.hrid(ask('HRID')), 'clkstate': answers.clkstate(ask('CLKSTATE')), 'mem': answers.mem(ask('MEM')),
           'pstat': answers.pstat(ask('PSTAT')), 'life': ask('LIFE'), 'crash': ask('CRASH'), 'plist': answers.plist(ask('PLIST')),
           'clist': answers.library(ask('CLIST'), 'CLIST'), 'ilist': answers.library(ask('ILIST'), 'ILIST'), 'lim': ask('LIM'),
           'probe': answers.irq(ask('PROBE IRQ')) is not None}
    if not out['hrid'] or not out['plist'] or not out['clist'] or not out['ilist']:
        raise SystemExit(f"the pedal did not answer as HyperRig 1.3.0 does: {out['hrid']}")
    return out


def classes(args, inv, console):
    """{name: {what, setup: [words], legs: [{pre: [words], word}], expected}} for the classes this pedal has the presets for;
    and {name: why} for those it has not."""
    presets, captures, irs = inv['plist']['presets'], inv['clist']['slots'], inv['ilist']['slots']
    have, out, missing = (lambda *slots: all(s in presets for s in slots)), {}, {}

    def add(name, what, setup, legs):
        out[name] = {'what': what, 'setup': setup, 'legs': [leg if isinstance(leg, dict) else {'pre': [], 'word': leg} for leg in legs],
                     'expected': EXPECTED[name]}

    def pair(name, what, a, b):
        if have(a, b):
            add(name, what, [f'PLOAD {a}'], [f'PLOAD {b}', f'PLOAD {a}'])
        else:
            missing[name] = f'no preset in slot {a if a not in presets else b}'

    base = args.base
    pair('T1', 'the same chain with other knob values', base, args.x1)
    if have(base):
        add('T2', 'the preset that plays, again', [f'PLOAD {base}'], [f'PLOAD {base}'])
    pair('T4', 'another capture of the same shape', base, args.x2)
    pair('T5', 'another cab IR', base, args.x3)
    pair('T6', 'another capture and another cab IR, a cab block with an IR of its own', base, args.x4)
    pair('T6b', 'another chain, capture and cab IR', base, args.other)
    pair('T7', 'a preset without a capture', base, args.light)
    if have(base):
        own = presets[base]
        other_capture = args.capture_b if args.capture_b is not None else next((c for c in sorted(captures) if c != own['capture']), None)
        other_ir = args.ir_b if args.ir_b is not None else next((i for i in sorted(irs) if i != own['ir']), None)
        if own['capture'] in captures and other_capture in captures:
            add('T9', 'CLOAD: another capture of the library', [f'PLOAD {base}'], [f'CLOAD {other_capture}', f"CLOAD {own['capture']}"])
        else:
            missing['T9'] = 'no second capture'
        if own['ir'] in irs and other_ir in irs:
            add('T10', 'ILOAD: another cab IR of the library', [f'PLOAD {base}'], [f'ILOAD {other_ir}', f"ILOAD {own['ir']}"])
        else:
            missing['T10'] = 'no second cab IR'
        if args.allow_chain_edit:
            chain = answers.fxs((console.ask(f'PLOAD {base}'), console.ask('FXS'))[1])['blocks']
            spare = next((b for b in chain if b['type'] == 'vibrato'), chain[-1] if chain else None)
            cab = next((b for b in chain if b['type'] == 'ir'), None)
            if spare:
                add('T3', f"another chain, the same capture and cab IR (the {spare['type']} taken out of what plays, then the preset again)",
                    [f'PLOAD {base}'], [{'pre': [f"FXR {spare['id']}"], 'word': f'PLOAD {base}'}])
            if cab and other_ir in irs:
                add('T10b', 'FXIR: an IR of its own for the cab block, and the preset\'s again', [f'PLOAD {base}'],
                    [f"FXIR {cab['id']} {other_ir}", f"FXIR {cab['id']} -1"])
        else:
            missing['T3'] = missing['T10b'] = 'needs --allow-chain-edit (the chain that plays is changed, nothing is stored)'
    if have(args.xs):
        console.ask(f'PLOAD {args.xs}')
        scenes = console.ask('SNAPS')
        present = scenes[0].split(' ')[1] if scenes and scenes[0].startswith('SNAPS ') else ''
        for k, name, what in ((1, 'T8a', 'a scene: knobs only'), (2, 'T8b', 'a scene: a delay and a reverb switched'),
                              (3, 'T8c', 'a scene with a capture of its own'), (4, 'T8d', "a scene with the cab block's own IR")):
            if present[:1] == '1' and present[k:k + 1] == '1':
                add(name, what, [f'PLOAD {args.xs}', 'SNAP 0'], [f'SNAP {k}', 'SNAP 0'])
            else:
                missing[name] = f'the preset in slot {args.xs} has no scene {k}'
    else:
        missing.update({name: f'no preset in slot {args.xs}' for name in ('T8a', 'T8b', 'T8c', 'T8d')})
    wanted = [c.strip() for c in args.classes.split(',')] if args.classes else None
    if wanted:
        unknown = [c for c in wanted if c not in out]
        if unknown:
            raise SystemExit(f'cannot run {unknown}: {[missing.get(c, "not a class") for c in unknown]}')
        out, missing = {name: out[name] for name in wanted}, {}
    return out, missing


def counters(console):
    """The counters a change is read against: pauses, holds and gate settles (FXS), lost input blocks, zero frames and
    dropped blocks (STAT), and the newest event's number."""
    fxs, stat, events = answers.fxs(console.ask('FXS')) or {}, answers.stat(console.ask('STAT')) or {}, answers.evt(console.ask('EVT')) or []
    return {'counters': fxs.get('counters') or {}, 'cpu': fxs.get('cpu'), 'aud': stat.get('AUD', {}), 'stg': stat.get('STG', {}),
            'seq': max((e['seq'] for e in events), default=0)}


def read_answer(word, lines):
    kind = word.split(' ')[0]
    parser = {'PLOAD': answers.pload, 'SNAP': answers.snap, 'CLOAD': answers.cload, 'ILOAD': answers.iload, 'PSAVE': answers.psave,
              'SNAPSAVE': answers.snapsave, 'SNAPCAP': answers.snapcap}.get(kind)
    return parser(lines) if parser else None


def arm(console):
    for word in ('PROBE IRQ CLEAR', 'PROBE FLASH CLEAR', 'PROBE RING CLEAR', 'PROBE GAP ARM'):
        console.ask(word)


def collect(console, *, patience=2.0):
    """What the probe build counted and traced since arm(): the trace stops by itself when something was asked of the sound
    task; it is stopped here when nothing was."""
    limit = console.now() + patience
    state = answers.gap(console.ask('PROBE GAP'))
    while state and state['state'] == 2 and console.now() < limit:
        console.wait(0.2)
        state = answers.gap(console.ask('PROBE GAP'))
    if not state:
        return None
    if state['state'] != 3:
        state = answers.gap(console.ask('PROBE GAP STOP'))
    data, trigger = trace.collect(console.ask, answers.gap_dump)
    rows = trace.records(data)
    return {'gap': state, 'figures': trace.figures(rows, trigger, state['period']), 'envelope': trace.envelope(rows), 'trigger': trigger,
            'irq': answers.irq(console.ask('PROBE IRQ')), 'flash': answers.flash(console.ask('PROBE FLASH')),
            'ring': answers.ring(console.ask('PROBE RING'))}


def change(console, word, *, probe=False, settle=0.35, mark=None):
    """One change, measured: what the counters were, the word and its answer, what they are afterwards, the events it left,
    and with a probe build its trace and counts. mark: called just before the word goes out (a recording's place)."""
    before = counters(console)
    if probe:
        arm(console)
    sent = console.now()
    marked = mark() if mark else None
    lines = console.ask(word, timeout=12)
    answered = console.now()
    console.wait(settle)
    probed = collect(console) if probe else None
    after = counters(console)
    events = [e for e in answers.evt(console.ask('EVT')) or [] if e['seq'] > before['seq']]
    delta = lambda group, names: {n: after[group].get(n, 0) - before[group].get(n, 0) for n in names if isinstance(after[group].get(n), int)}
    record = {'word': word, 'answer': lines, 'read': read_answer(word, lines), 'error': answers.error(lines),
              'host_ms': round((answered - sent) * 1000, 1), 'counters': delta('counters', COUNTED), 'audio': delta('aud', ('ovr', 'und', 'full')),
              'spinmax_us': after['counters'].get('spinmax_us'), 'hspinmax_us': after['counters'].get('hspinmax_us'),
              'loads': answers.pload_events(events), 'flash_events': answers.flash_events(events),
              'events': [e['name'] for e in events], 'raw_events': events, 'cpu': after['cpu'], 'block': after['stg'].get('blk'),
              'waited': after['stg'].get('lat')}
    if marked is not None:
        record['mark'] = marked
    if probed:
        record['probe'] = probed
    return record


def run_classes(console, table, rounds, *, probe=False, mark=None, settle=0.35, say=print):
    """Each class `rounds` times through its legs; the records in order."""
    records = []
    for name, cls in table.items():
        say(f"{name}: {cls['what']} ({rounds} rounds; expected by the code: {cls['expected']})")
        for word in cls['setup']:
            if answers.error(console.ask(word, timeout=12)):
                raise SystemExit(f'{name}: {word} was refused; the run stops here (see console.log)')
        console.wait(0.5)
        for k in range(rounds):
            for at, leg in enumerate(cls['legs']):
                for word in leg['pre']:
                    if answers.error(console.ask(word, timeout=12)):
                        raise SystemExit(f'{name}: {word} was refused; the run stops here (see console.log)')
                    console.wait(0.3)
                record = change(console, leg['word'], probe=probe, mark=mark, settle=settle)
                record.update({'class': name, 'round': k, 'leg': at})
                records.append(record)
                if record['error']:
                    raise SystemExit(f"{name}: {leg['word']} answered {record['error']}; the run stops here (see console.log)")
    return records


def spread(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return {'n': len(values), 'least': min(values), 'median': statistics.median(values), 'most': max(values)} if values else None


def summarize(records, table):
    """For each class the figures of the plan's 2.7, as far as this run's words give them. The times: apply_ms is the answer's
    own `ms` (of the apply, close to the gate-closed time on the slow way); gate_closed_ms, quiet_ms and the rest of a trace are
    counted in blocks of 2.66 ms; silence_ms is from a recording, to the sample."""
    out = {}
    for name, cls in table.items():
        mine = [r for r in records if r['class'] == name]
        if not mine:
            continue
        get = lambda *path: [value(r, path) for r in mine]
        row = {'what': cls['what'], 'expected_by_the_code': cls['expected'], 'changes': len(mine), 'words': sorted({r['word'] for r in mine}),
               'apply_ms': spread(v['ms'] for v in get('read') if v and 'ms' in v), 'host_ms': spread(get('host_ms')),
               'missing': spread(v['missing'] for v in get('read') if v and 'missing' in v),
               'pauses': spread(get('counters', 'locks')), 'holds': spread(get('counters', 'heavy')), 'gate_settles': spread(get('counters', 'hsettle')),
               'waits_that_fell_to_ticks': sum((r['counters'].get('spinfull') or 0) + (r['counters'].get('hspinfull') or 0) for r in mine),
               'underrun_frames': spread(get('audio', 'und')), 'input_blocks_lost': spread(get('audio', 'ovr')), 'blocks_dropped': spread(get('audio', 'full')),
               'preflight_us': spread(l['preflight_us'] for r in mine for l in r['loads']),
               'capture_install_ms': spread(ms for r in mine for ms in capture_loads(r)),
               'flash_writes': sum(len(r['flash_events']) for r in mine)}
        if any('probe' in r for r in mine):
            row.update({
                'gate_closed_ms': spread(get('probe', 'figures', 'gate_ms')), 'gate_closed_blocks': spread(get('probe', 'figures', 'gate_blocks')),
                'quiet_ms': spread((value(r, ('probe', 'figures', 'quiet')) or {}).get('ms', 0) for r in mine if 'probe' in r),
                'zero_blocks': spread(get('probe', 'figures', 'zero_blocks')), 'paused_blocks': spread(get('probe', 'figures', 'paused_blocks')),
                'held_blocks': spread(get('probe', 'figures', 'held_blocks')), 'capture_gate_blocks': spread(get('probe', 'figures', 'swap_blocks')),
                'latest_block_periods': spread(get('probe', 'figures', 'latest_block_periods')),
                'interrupt_gap_most_periods': spread(get('probe', 'irq', 'most_periods')), 'interrupt_gaps_over_two_periods': spread(get('probe', 'irq', 'over_two')),
                'flash_transactions': spread(get('probe', 'flash', 'n')), 'flash_longest_ms': spread(get('probe', 'flash', 'most_ms')),
                'flash_total_ms': spread(get('probe', 'flash', 'sum_ms')), 'flash_longer_than_an_interrupt': spread(get('probe', 'flash', 'over_interrupt')),
                'ring_reserve_least_frames': spread((value(r, ('probe', 'ring', 'fill')) or (None,))[0] for r in mine if 'probe' in r)})
        if any('recording' in r for r in mine):
            row.update({
                'silence_ms': spread((value(r, ('recording', 'longest_silence')) or {}).get('ms', 0) for r in mine if r.get('recording')),
                'silent_ms_in_all': spread(get('recording', 'silent_ms')),
                'dip_ms': spread((value(r, ('recording', 'dip')) or {}).get('ms', 0) for r in mine if r.get('recording')),
                'departs_ms': spread((value(r, ('recording', 'departs')) or {}).get('ms', 0) for r in mine if r.get('recording')),
                'fade_out_samples': spread(get('recording', 'fade_out_samples')), 'fade_in_samples': spread(get('recording', 'fade_in_samples')),
                'step_into_silence': spread(get('recording', 'step_into')), 'step_out_of_silence': spread(get('recording', 'step_out_of'))})
        out[name] = row
    return out


def value(record, path):
    for key in path:
        record = record.get(key) if isinstance(record, dict) else None
        if record is None:
            return None
    return record


def loaded_is(console, slot):
    """Before a preset is saved again under its own number: the pedal says that it is the one loaded (PLIST), or the run stops
    there. Otherwise what plays, whatever it is, would be stored over a preset of the regression set."""
    console.ask('PLIST')
    if console.current != slot:
        raise SystemExit(f'preset {slot} is not the one that is loaded (the pedal says {console.current}): nothing is saved, and the run stops here')


def nature(dry_run):
    """What a summary says of itself. A dry run measured nothing: a pedal made of text answered. A run on a port holds what one
    pedal's console answered and, with a recording, the samples its USB sound card gave: figures of that pedal at that time,
    which nobody listened to."""
    if dry_run:
        return {'dry_run': True, 'hardware_test': False, 'audio_test': False}
    return {'dry_run': False, 'measured_on': 'one pedal, through its console', 'listening_test': False}


def finish(console, out, inv, records, table, missing, *, run, notes=None, extra=None):
    """The results into the folder, and the tone off if it is on."""
    summary = {'run': run, 'firmware': inv['hrid'], 'clock_mhz': (inv['clkstate'] or {}).get('mhz'), 'probe_build': inv['probe'],
               'classes': summarize(records, table), 'not_run': missing, 'notes': notes or [], **nature(inv.get('dry_run', False)), **(extra or {})}
    traces = {str(k): r['probe'].pop('envelope') for k, r in enumerate(records) if 'envelope' in r.get('probe', {})}
    if traces:                                            # the output's peak of each block around a change, by the record's number
        write_json(out / 'traces.json', traces)
    write_json(out / 'records.json', records)
    write_json(out / 'summary.json', summary)
    return summary


def with_tone(console, args, say=print):
    """The tone on when the run was given --makes-sound; says so first. Returns whether it is on."""
    if not getattr(args, 'makes_sound', False):
        return False
    say(tone.NOTICE)
    tone.start(console)
    return True


def capture_loads(record):
    """The milliseconds of each capture install the events of a change name (to 10 ms: the firmware counts them in its ticks)."""
    return [(e['b'] & 0xFFFFFFFF) >> 8 for e in record.get('raw_events', []) if e['name'] == 'eng' and e['a'] == 2]


def recorded(records, data, look, rate):
    """Each record that has a mark gets what the recording shows after it."""
    for r in records:
        if r.get('mark') is not None:
            r['recording'] = look(data, r['mark'], rate=rate)
    return records


class DryRecorder:
    """In a dry run: a recording made of the measuring tone with the output gate closed for a tenth of a second after each
    mark, so that the analysis has something to look at. It says nothing about a pedal."""
    exclusive, problems, device = False, [], {'name': 'dry run', 'api': '-'}

    def __init__(self):
        self.marks = []

    def start(self):
        return self

    def frames(self):
        self.marks.append(24000 + 72000 * len(self.marks))
        return self.marks[-1]

    def stop(self):
        import sound
        data = sound.tone(24000 + 72000 * (len(self.marks) + 1))
        for mark in self.marks:
            data = sound.gate(data, mark + 600, 4800)
        return data


def record_run(console, table, rounds, args, out, *, probe=False, say=print):
    """The classes with a recording of the pedal's output running: the records, each with what the recording shows after its
    change; the file is recording.wav in the folder."""
    import sound
    if args.dry_run:
        recorder = DryRecorder().start()
    else:
        import record_usb
        recorder = record_usb.Recorder(args.device).start()
    try:
        console.wait(1.0)
        records = run_classes(console, table, rounds, probe=probe, mark=recorder.frames, settle=0.8, say=say)
        console.wait(1.0)
    finally:
        data = recorder.stop()
        sound.write_wav(out / 'recording.wav', 48000, data)
    recorded(records, data, sound.look, sound.RATE)
    return records, {'file': 'recording.wav', 'frames': int(len(data)), 'device': recorder.device['name'], 'api': recorder.device['api'],
                     'exclusive': recorder.exclusive, 'problems': recorder.problems[:5]}


def line(name, row, keys):
    """A class in one line: least/median/most of each key that the run has."""
    parts = []
    for key in keys:
        v = row.get(key)
        if isinstance(v, dict) and 'median' in v:
            parts.append(f"{key} {v['least']:g}/{v['median']:g}/{v['most']:g}")
        elif v is not None and not isinstance(v, dict):
            parts.append(f'{key} {v}')
    return f"{name:5s} n={row['changes']:<3d} " + '  '.join(parts)


def show(summary, keys, say=print):
    say('least/median/most of each class:')
    for name, row in summary['classes'].items():
        say('  ' + line(name, row, keys))
    if summary['not_run']:
        say(f"not run: {summary['not_run']}")
