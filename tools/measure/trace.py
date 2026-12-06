"""The trace of PROBE GAP (firmware/ultrarig/mini/product/probe.c), read on the computer: a record for each block of sound
around a change, the oldest first, and the figures of a change from them. Offline: the bytes of a dump in, numbers out.

A record is 8 bytes, little-endian: the output block's peak by 256 (16 bits), the input block's peak by 32,768 (16 bits),
the flags, the time since the block before in units of 8,192 ticks, the frames the output wrote as zeros since the block
before, and the frames that waited in the output ring before this block, by 2."""
from __future__ import annotations

import struct

from answers import BLOCK_MS

ASKED, PAUSED, GATE_ASKED, GATE, HOLD, SWAP, ENGINE, STARTED = (1 << k for k in range(8))
NAMES = {ASKED: 'pause asked', PAUSED: 'paused', GATE_ASKED: 'gate asked', GATE: 'gate applied', HOLD: 'hold', SWAP: "capture's gate",
         ENGINE: 'engine', STARTED: 'output'}
RECORD = struct.Struct('<HHBBBB')
UNIT = 8192                                 # ticks in a record's unit of time


def records(data):
    """[{out, in, flags, late, under, waiting}] of a dump's bytes."""
    if len(data) % RECORD.size:
        raise ValueError('a dump is whole records of 8 bytes')
    return [dict(zip(('out', 'in', 'flags', 'late', 'under', 'waiting'), RECORD.unpack_from(data, at))) for at in range(0, len(data), RECORD.size)]


def collect(ask, parse_dump):
    """All the records of a stopped trace: `PROBE GAP DUMP <from>` until the end, with ask(text) -> lines."""
    data, at = b'', 0
    while True:
        got = parse_dump(ask(f'PROBE GAP DUMP {at}'))
        if got is None:
            raise ValueError(f'PROBE GAP DUMP {at}: not a dump')
        data += got['data']
        at = len(data) // RECORD.size
        if not got['data'] or at >= got['blocks']:
            return data, got['trigger']


def runs(rows, test):
    """[(first, last)] of the stretches of records for which test(record) holds."""
    out, start = [], None
    for i, r in enumerate(rows):
        if test(r) and start is None:
            start = i
        elif not test(r) and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(rows) - 1))
    return out


def figures(rows, trigger, period, unit=UNIT):
    """What a change did, from its trace. period: a block's ticks (PROBE GAP says it). Times are counted in blocks of
    2.66 ms: what the trace can tell is to the block, not to the sample (the recording tells that).

    quiet: the stretch from the first block after the trigger whose output peak is under 1/32 of the mean before the trigger
    to the last such block, as (first, last) from the trigger, its blocks and its milliseconds; None when no block is low.
    gate: blocks with the gate applied, and from which block to which, from the trigger.
    order: when each thing asked of the sound task began and ended, in blocks from the trigger."""
    if not rows:
        return None
    before = rows[:trigger] if trigger and trigger > 0 else rows
    mean = sum(r['out'] for r in before) / len(before)
    mean_in = sum(r['in'] for r in before) / len(before)
    start = trigger if trigger is not None and trigger >= 0 else 0
    low = [i for i, r in enumerate(rows) if i >= start and r['out'] < mean / 32] if mean >= 32 else []
    low_in = [i for i, r in enumerate(rows) if i >= start and r['in'] < mean_in / 32] if mean_in >= 32 else []
    gate = runs(rows, lambda r: r['flags'] & GATE)
    order = []
    for bit, name in NAMES.items():
        if bit in (ENGINE, STARTED):
            for a, b in runs(rows, lambda r, bit=bit: not r['flags'] & bit):
                order.append({'what': f'no {name}', 'from': a - start, 'to': b - start, 'blocks': b - a + 1})
        else:
            for a, b in runs(rows, lambda r, bit=bit: r['flags'] & bit):
                order.append({'what': name, 'from': a - start, 'to': b - start, 'blocks': b - a + 1})
    late = max(r['late'] for r in rows[1:]) if len(rows) > 1 else 0
    span = lambda found: {'first': found[0] - start, 'last': found[-1] - start, 'blocks': found[-1] - found[0] + 1, 'low_blocks': len(found),
                          'ms': round((found[-1] - found[0] + 1) * BLOCK_MS, 2)} if found else None
    return {
        'blocks': len(rows), 'trigger': trigger, 'mean_out': round(mean, 1), 'mean_in': round(mean_in, 1),
        'quiet': span(low), 'quiet_at_input': span(low_in),
        'zero_blocks': sum(1 for r in rows if not r['out'] and r['flags'] & STARTED),
        'gate_blocks': sum(b - a + 1 for a, b in gate), 'gate_ms': round(sum(b - a + 1 for a, b in gate) * BLOCK_MS, 2),
        'gate': [{'from': a - start, 'to': b - start} for a, b in gate],
        'paused_blocks': sum(1 for r in rows if r['flags'] & PAUSED), 'held_blocks': sum(1 for r in rows if r['flags'] & HOLD),
        'swap_blocks': sum(1 for r in rows if r['flags'] & SWAP),
        'latest_block_periods': round(late * unit / period, 2) if period else None,
        'underrun_frames': sum(r['under'] for r in rows),
        'waiting_least': min(r['waiting'] for r in rows) * 2, 'waiting_most': max(r['waiting'] for r in rows) * 2,
        'order': sorted(order, key=lambda item: (item['from'], item['what'])),
    }


def envelope(rows):
    """The output's peak of each block, 0 to 1, for a drawing."""
    return [round(min(r['out'], 32767) / 32767, 5) for r in rows]
