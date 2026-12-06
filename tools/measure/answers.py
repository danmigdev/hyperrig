"""What the pedal answers, read into numbers: the words the measuring runs use (tools/measure/console.py), on the
firmware 1.3.0 and on its probe build (firmware/ultrarig/mini/product/probe.c). A parser returns None for an answer that
is not the one it reads, so that a run can stop at the first answer it does not expect. Offline: text in, numbers out."""
from __future__ import annotations

import re

BLOCK, RATE = 128, 48077                    # a block of sound, and the samples in a second
BLOCK_MS = BLOCK * 1000 / RATE


def number(text):
    try:
        return int(text, 0) if not re.fullmatch(r'-?0\d+', text) else int(text)
    except ValueError:
        return text


def fields(line):
    """name=value of a line: an integer where it is one, a/b as a pair, text else."""
    out = {}
    for name, value in re.findall(r"(\w+)=('[^']*'|\S+)", line):
        if value.startswith("'"):
            out[name] = value[1:-1]
        elif re.fullmatch(r'-?\d+(?:/-?\d+)+', value):
            out[name] = tuple(int(v) for v in value.split('/'))
        else:
            out[name] = number(value)
    return out


def first(lines, start):
    return next((line for line in lines if line.startswith(start)), None)


def error(lines):
    """The first line ERR of an answer, or None."""
    return first(lines, 'ERR')


def hrid(lines):
    m = lines and re.fullmatch(r'HRID 1 (\S+) ([0-9a-f]{16}) banks=3', lines[0])
    return {'version': m.group(1), 'build_id': m.group(2)} if m else None


def pload(lines):
    m = lines and re.match(r"PLOAD ok (\d+) '(.*)' missing=(\d+) capture=(-?\d+) ir=(-?\d+) ms=(\d+)(.*)$", lines[0])
    return {'slot': int(m.group(1)), 'name': m.group(2), 'missing': int(m.group(3)), 'capture': int(m.group(4)),
            'ir': int(m.group(5)), 'ms': int(m.group(6)), 'notes': m.group(7).strip()} if m else None


def snap(lines):
    m = lines and re.match(r'SNAP ok (\d) missing=(\d+) ms=(\d+)(.*)$', lines[0])
    return {'scene': int(m.group(1)), 'missing': int(m.group(2)), 'ms': int(m.group(3)), 'notes': m.group(4).strip()} if m else None


def cload(lines):
    m = lines and re.match(r'CLOAD ok (\d+) audio=(-?\d+)', lines[0])
    return {'slot': int(m.group(1)), 'audio': int(m.group(2))} if m else None


def iload(lines):
    m = lines and re.match(r'ILOAD ok (\d+)', lines[0])
    return {'slot': int(m.group(1))} if m else None


def psave(lines):
    m = lines and re.match(r"PSAVE ok (\d+) '(.*)' (\d+) blocks capture=(-?\d+) ir=(-?\d+)$", lines[0])
    return {'slot': int(m.group(1)), 'name': m.group(2), 'blocks': int(m.group(3)), 'capture': int(m.group(4)),
            'ir': int(m.group(5))} if m else None


def snapsave(lines):
    m = lines and re.match(r'SNAPSAVE ok (\d) preset=(-?\d+)$', lines[0])
    return {'scene': int(m.group(1)), 'preset': int(m.group(2))} if m else None


def snapcap(lines):
    m = lines and re.match(r'SNAPCAP((?: -?\d+){8}) preset=(-?\d+)$', lines[0])
    return {'of': [int(v) for v in m.group(1).split()], 'preset': int(m.group(2))} if m else None


def plist(lines):
    """{slot: {blocks, capture, ir, name, types}} and the slot that is loaded."""
    end = lines and re.fullmatch(r'PLIST end current=(-?\d+)', lines[-1])
    if not end:
        return None
    presets = {}
    for line in lines[:-1]:
        m = re.match(r"PRE (\d+) (\d+) (-?\d+) (-?\d+) '(.*)' t=(\S+) s=(\d+)(.*)$", line)
        if not m:
            return None
        presets[int(m.group(1))] = {'blocks': int(m.group(2)), 'capture': int(m.group(3)), 'ir': int(m.group(4)), 'name': m.group(5),
                                    'types': [] if m.group(6) == '-' else m.group(6).split(','), 'scenes': int(m.group(7)),
                                    'notes': m.group(8).strip()}
    return {'presets': presets, 'current': int(end.group(1))}


def library(lines, word):
    """CLIST or ILIST: {slot: {bytes, name}}, the slot that is loaded, and how many slots there are."""
    row, last = ('CAP', 'CLIST') if word == 'CLIST' else ('IRS', 'ILIST')
    end = lines and re.fullmatch(rf'{last} end current=(-?\d+) slots=(\d+)', lines[-1])
    if not end:
        return None
    slots = {}
    for line in lines[:-1]:
        m = re.match(rf"{row} (\d+) (\d+) '(.*)'(.*)$", line)
        if not m:
            return None
        slots[int(m.group(1))] = {'bytes': int(m.group(2)), 'name': m.group(3), 'notes': m.group(4).strip()}
    return {'slots': slots, 'current': int(end.group(1)), 'places': int(end.group(2))}


def fxt(lines):
    """{type name: {id, cost, mem, params: [{name, min, max, default}]}}."""
    if not lines or lines[-1] != 'FXT end':
        return None
    types, now = {}, None
    for line in lines[:-1]:
        m = re.match(r'FXT (\d+) (\S+) cost=(\d+) cat=(\S+) mem=(\d+)', line)
        if m:
            now = types[m.group(2)] = {'id': int(m.group(1)), 'cost': int(m.group(3)), 'category': m.group(4), 'mem': int(m.group(5)), 'params': []}
            continue
        m = re.match(r'FXT\s+(\d+) (\S+) (-?\d+)\.\.(-?\d+) \((-?\d+)\)$', line)
        if m and now is not None and int(m.group(1)) == len(now['params']):
            now['params'].append({'name': m.group(2), 'min': int(m.group(3)), 'max': int(m.group(4)), 'default': int(m.group(5))})
    return types


def fxs(lines):
    """The chain that plays: its blocks, the processor's line, and the counters of pauses, holds and the gate."""
    if not lines or not any(line.startswith('FXS ') for line in lines):
        return None
    out = {'blocks': []}
    for line in lines:
        m = re.match(r'FX ([PQ])(\d+) id=(\d+) (\S+) on=([01]) p=((?:-?\d+,){6}-?\d+) ticks=(\d+) l=(\d+) g=(-?\d+)', line)
        if m:
            out['blocks'].append({'section': m.group(1), 'place': int(m.group(2)), 'id': int(m.group(3)), 'type': m.group(4), 'on': int(m.group(5)),
                                  'p': [int(v) for v in m.group(6).split(',')], 'ticks': int(m.group(7)), 'lane': int(m.group(8)),
                                  **{k: v for k, v in fields(line).items() if k in ('mem',)}})
            continue
        m = re.match(r'FXS cpu=(\d+)/(\d+) ticks', line)
        if m:
            out['cpu'] = (int(m.group(1)), int(m.group(2)))
            out['mem_fx'] = fields(line).get('mem_fx')
        elif line.startswith('FXS lockq='):
            out['counters'] = fields(line)
        elif line.startswith('FXS amp='):
            out['amp'] = fields(line)
        elif line.startswith('FXS peak='):
            out['peak'] = fields(line)
    return out


def counters(lines):
    """Of FXS: pauses (locks), pauses not answered in 4 ms (spinfull), the longest wait (spinmax_us), the second core's queue
    not empty in time (lockq), holds (heavy), holds not answered (hspinfull), the longest (hspinmax_us), gate openings that
    waited for three blocks (hsettle)."""
    got = fxs(lines)
    return got.get('counters') if got else None


def stat(lines):
    """STAT: AUD (interrupt calls, blocks, ovr, und, full), STG (average/worst of each stage, ticks) and the rest by their word."""
    out = {}
    for line in lines:
        word = line.split(' ')[0]
        if word in ('AUD', 'STG', 'W', 'T', 'DSP', 'NIVEL') and '=' in line:
            out.setdefault(word, {}).update(fields(line))
    return out or None


def evt(lines):
    """The event log's lines: {seq, ms, name, a, b} each, the oldest first as the pedal prints them."""
    out = []
    for line in lines:
        m = re.fullmatch(r'EV (\d+) (\d+) (\S+) (-?\d+) (-?\d+)', line)
        if m:
            out.append({'seq': int(m.group(1)), 'ms': int(m.group(2)), 'name': m.group(3), 'a': int(m.group(4)), 'b': int(m.group(5))})
    return out if lines and lines[-1].startswith('EVT end') else None


def flash_events(events):
    """Of the events `flash`: what was done (1 a program call, 2 a sector erase), where, and how long in microseconds."""
    out = []
    for e in events or []:
        if e['name'] == 'flash':
            a = e['a'] & 0xFFFFFFFF
            out.append({'seq': e['seq'], 'ms': e['ms'], 'kind': 'erase' if a >> 24 == 2 else 'program' if a >> 24 == 1 else str(a >> 24),
                        'address': a & 0xFFFFFF, 'us': e['b']})
    return out


def pload_events(events):
    """Of the events `pload`: the slot, the microseconds of the preflight (the stored record read and unpacked while the old
    preset plays), the apply's milliseconds and the frames of output underrun during the load."""
    out = []
    for e in events or []:
        if e['name'] == 'pload':
            a, b = e['a'] & 0xFFFFFFFF, e['b'] & 0xFFFFFFFF
            out.append({'seq': e['seq'], 'ms': e['ms'], 'slot': a & 0xFF, 'preflight_us': a >> 8, 'apply_ms': b & 0xFFFF,
                        'underrun_frames': b >> 16 & 0x7FFF})
    return out


def pstat(lines):
    got = fields(lines[0]) if lines and lines[0].startswith('PSTAT ') else None
    return got


def mem(lines):
    return fields(lines[0]) if lines and lines[0].startswith('MEM ') else None


def clkstate(lines):
    return fields(lines[0]) if lines and lines[0].startswith('CLKSTATE ') else None


def inj(lines):
    line = first(lines, 'INJ on=')
    return fields(line) if line else None


# --- the probe build's words ---

def gap(lines):
    """PROBE GAP: state (0 off, 1 armed, 2 triggered, 3 stopped), blocks recorded, where the trigger is (-1: none), blocks with
    the gate applied, with a peak of zero, under 1/32 of the mean before the trigger (with the first and the last of them),
    paused, held, with the capture's own gate, the latest block (in `unit` ticks), frames of underrun, and the input's low blocks."""
    out = {}
    for line in lines:
        if line.startswith('GAP ') and '=' in line:
            out.update(fields(line))
    return out if 'state' in out and 'period' in out else None


def gap_dump(lines):
    """PROBE GAP DUMP <from>: the bytes of the records this call gave, where they start, and (blocks, trigger) of the end line."""
    data, start = b'', None
    for line in lines:
        m = re.fullmatch(r'GAP \+ (\d+) ((?:[0-9a-f]{16})+)', line)
        if m:
            start = int(m.group(1)) if start is None else start
            data += bytes.fromhex(m.group(2))
    end = lines and re.fullmatch(r'GAP end blocks=(\d+) trig=(-?\d+)', lines[-1])
    return {'from': start, 'data': data, 'blocks': int(end.group(1)), 'trigger': int(end.group(2))} if end else None


def irq(lines):
    """PROBE IRQ: intervals counted, by length in periods of 64 frames (up to 1.25, 2, 4, 8, 16, 32, more), the longest in
    ticks, the block count then, a period's ticks."""
    out = {}
    for line in lines:
        if line.startswith('IRQ '):
            out.update(fields(line))
    if 'n' not in out or 'half' not in out:
        return None
    out['most_periods'] = round(out['most'] / out['half'], 2) if out['half'] else None
    out['late'] = sum(out[k] for k in ('le2', 'le4', 'le8', 'le16', 'le32', 'more'))
    out['over_two'] = sum(out[k] for k in ('le4', 'le8', 'le16', 'le32', 'more'))
    return out


FLASH_CLASSES = ('c05', 'c1', 'c15', 'c2', 'c4', 'c8', 'c16', 'c32', 'c64', 'c128', 'more')
DOING = {0: '-', 1: 'read', 2: 'program', 3: 'erase', 4: 'pause', 5: 'preset load', 6: 'capture or IR load', 7: 'capture install'}


def flash(lines):
    """PROBE FLASH: transactions, their sum and the longest in ticks, by length (under 0.5, 1, 1.5, 2, 4, 8, 16, 32, 64, 128 ms,
    more), and the last long ones (1.5 ms or more) with what the storage was doing."""
    out, long = {}, []
    for line in lines:
        m = re.fullmatch(r'FLASH long (\d+) doing=(\d+)', line)
        if m:
            long.append({'ticks': int(m.group(1)), 'doing': DOING.get(int(m.group(2)), m.group(2))})
        elif line.startswith('FLASH '):
            out.update(fields(line))
    if 'n' not in out or 'more' not in out:
        return None
    per_ms = out.get('ms') or 0
    out['most_ms'] = round(out['most'] / per_ms, 3) if per_ms else None
    out['sum_ms'] = round(out['sum'] / per_ms, 3) if per_ms else None
    out['long'] = [{**item, 'ms': round(item['ticks'] / per_ms, 3) if per_ms else None} for item in long]
    out['over_interrupt'] = sum(out[k] for k in FLASH_CLASSES[3:])        # 1.5 ms or more: longer than 64 frames
    return out


def ring(lines):
    """PROBE RING: blocks counted, the frames waiting in the output ring when a block is made (least/mean/most), the ticks from
    the input's block to that moment (least/mean/most), the output's starts, und/full/ovr since CLEAR, and the latency from
    one DMA lane to the other in frames, with it in milliseconds."""
    out = {}
    for line in lines:
        if line.startswith('RING '):
            out.update(fields(line))
    if 'n' not in out or 'latency' not in out:
        return None
    out['latency_ms'] = round(out['latency'] * 1000 / RATE, 3) if out['latency'] >= 0 else None
    return out


def lat(lines):
    """PROBE LAT: the rounds, how many found their pulse, the least, the largest and the median delay in samples, each
    round's delay (-1: not found), and the median in milliseconds. None when the pedal made no blocks (LAT none)."""
    head = first(lines, 'LAT mode=')
    if not head:
        return None
    out = fields(head)
    out['delays'] = [int(v) for line in lines if line.startswith('LAT + ') for v in line.split(' ')[3:]][:out['rounds']]
    out['median_ms'] = round(out['median'] * 1000 / RATE, 3) if out['median'] >= 0 else None
    return out


def music(lines):
    """PROBE MUSIC: the mixer's underruns, starts and queue, the packet ring, the longest gap between packets, and the four
    more: the fewest frames queued while it played (-1: it did not play), the half blocks with a stream on and nothing played,
    the longest time between two runs of the owner's timer work (ticks), how often the output's hook was put back."""
    out = {}
    for line in lines:
        word = line.split(' ')[1] if line.startswith('MUSIC ') and line.count(' ') > 1 else None
        if word in ('out', 'link', 'more', 'decode', 'steps', 'jobs'):
            out[word] = fields(line)
    return out if 'out' in out and 'more' in out else None
