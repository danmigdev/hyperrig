"""The probe build's words for the changes and the saves (firmware/ultrarig/mini/product/probe.c: PROBE GAP, IRQ, FLASH, RING and
LAT, and the four more numbers of PROBE MUSIC), in the pi32v2 simulator. Offline; no device is opened.

The firmware's own code runs from the bytes of a probe build (HYPERRIG_PROBE=1 python -B tools/build_mini_bt_image.py ...): the
console line handler for the words, and the hooks as the application calls them: the two of a block with blocks of sound made
here, the interrupt's with clock values, the flash layer's two, the music's with its own functions around them. Replaced are the
clock (a word of memory here), a task's sleep (during which this check makes the blocks, as the sound task would), and the
music's surroundings (whose call it is, the SDK's packet getter, the timer).

Checked: that the application calls each hook where the measure belongs; that every word answers what was put in, read back
with the parsers the measuring runs use (tools/measure/answers.py, trace.py), so both ends are checked against each other; that
a trace stops by itself and a dump is the records in order; that the latency's pulse is found at the delay a loop was given;
and how many instructions each hook adds to a block, an interrupt or a flash transaction, armed and not.

On a build without the probe there is one row: PROBE is not a word of it and it has none of the hooks.

This is no hardware or audio test: the processor's time, the converters, the interrupt itself and the flash are not simulated.
Instructions are counted.

Usage, from the repository root:
    python -B tools/check_mini_probe.py BUILD
BUILD is an output directory of tools/build_mini_bt_image.py. The exit code is 1 when a check fails.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools/measure')]
import check_mini_library as library  # noqa: E402
import answers  # noqa: E402
import trace  # noqa: E402

sim = library.sim
M = sim.M
CLOCK, MHZ, BLOCK = 0x10704, 396, 128
SECOND = MHZ * 1_000_000 // 6
PERIOD, PER_MS = SECOND * 4 // 48077 * 32, SECOND // 1000
HALF, UNIT = PERIOD // 2, 8192
NESTED_STACK = sim.STACK_TOP - 0x3000
HOOKS = ('hyperrig_probe_input', 'hyperrig_probe_block', 'hyperrig_probe_irq', 'hyperrig_probe_flash_in', 'hyperrig_probe_flash_out')
ASKED, PAUSED, DOING, GATE_ASKED, GATE_APPLIED, ACTIVITIES = 20, 21, 22, 34, 35, 391      # bytes of the application's state
MODE, HOLD, IN_READ, STARTED, OUT_PLACE, OUT_READ, OUT_WRITE, STAMPS, BLOCKS, OVERRUN, UNDERRUN, FULL = 280, 328, 384, 524, 532, 536, 540, 1764, 4084, 4088, 4092, 4096


class CPU(sim.CPU):
    """The simulator's processor with the two registers the music's code reads: which core it is on, and the interrupt setting."""
    core = 0

    def effect(self, insn, raw, pc, size, registers):
        if insn.id == 'mov.r_sr' and raw['s'] in (6, 11):
            return {'regs': {raw['r']: self.core if raw['s'] == 6 else self.icfg}}, raw, None
        if insn.id == 'mov.sr_r' and raw['s'] == 11:
            self.icfg = registers[raw['r']]
            return {}, raw, None
        return super().effect(insn, raw, pc, size, registers)


sim.CPU = CPU                                             # library.Pedal makes its processor by this name


class Pedal(library.Pedal):
    def __init__(self, build):
        super().__init__(build, bytearray(b'\xff' * 0x100000))

    def restart(self):
        super().restart()
        self.S, self.now, self.sleeping, self.reserve = self.where['L01c26890'], 5_000_000, [], 192
        if 'L0203feb8' in self.where:
            self.services[self.where['L0203feb8']] = self.sleep
        self.word(self.where['L01c1f180'] + 44, MHZ)
        self.state(MODE, 2)
        self.state(STARTED, 1)

    def sleep(self, a):
        """Ten milliseconds of a task that waits: what this check has put there happens meanwhile."""
        for turn in self.sleeping:
            turn()
        return 0

    def word(self, address, value=None, form='I'):
        if value is not None:
            self.cpu.mem.write(address, struct.pack('<' + form, value & (M if form == 'I' else 0xFF)))
        return struct.unpack('<' + form, self.cpu.mem.read(address, struct.calcsize(form)))[0]

    def state(self, at, value=None, form='I'):
        return self.word(self.S + at, value, form)

    def call(self, name, *args, limit=5_000_000):
        """A function of the firmware, to its return; also from inside a console line, which goes on afterwards. Returns what it
        gave and the instructions it took."""
        cpu = self.cpu
        kept = (list(cpu.R), cpu.flags, cpu.sp, cpu.rets, cpu.pc, cpu.seq, cpu.after_then)
        cpu.R[:4] = [(list(args) + [0, 0, 0, 0])[k] & M for k in range(4)]
        cpu.rets, cpu.pc, cpu.sp, start = sim.RETURN, self.where[name], NESTED_STACK, cpu.steps
        cpu.after_then = None
        while cpu.pc != sim.RETURN:
            service = self.services.get(cpu.pc)
            if service:
                cpu.R[0] = (service(list(cpu.R[:4])) or 0) & M
                cpu.pc = cpu.rets
                continue
            cpu.step()
            if cpu.steps - start > limit:
                raise RuntimeError(f'{name}: too many steps')
        result, took = cpu.R[0], cpu.steps - start
        cpu.R[:], cpu.flags, cpu.sp, cpu.rets, cpu.pc, cpu.seq, cpu.after_then = kept
        return result, took

    def samples(self, address, values=None):
        if values is not None:
            self.cpu.mem.write(address, struct.pack('<128i', *values))
        return list(struct.unpack('<128i', self.cpu.mem.read(address, 512)))

    def block(self, inp=None, out=None, *, made=0.8, late=1.0, flags=None, under=0):
        """One block as the audio task runs its two hooks around it. inp: 128 samples in the input ring's scale, or None for what
        is there; out: 128 samples in the output ring's, or what makes them of the input the first hook left. Returns that input,
        the output block as the second hook left it, and the instructions of the two hooks."""
        slot_in, slot_out = self.state(IN_READ) & 3, self.state(OUT_WRITE) & 3
        at_in, at_out = self.where['L01c234a8'] + 512 * slot_in, self.where['L01c224a8'] + 512 * slot_out
        self.now += round(late * PERIOD)                 # a block ends a period, or more, after the one before
        whole = (self.now - round(made * PERIOD)) & M
        self.state(STAMPS + 4 * slot_in, whole)
        for at, value in (flags or {}).items():
            self.state(at, value, 'I' if at >= 256 else 'B')
        if under:
            self.state(UNDERRUN, self.state(UNDERRUN) + under)
        if inp is not None:
            self.samples(at_in, inp)
        self.word(CLOCK, whole)
        _, first = self.call('hyperrig_probe_input', at_in)
        seen = self.samples(at_in)
        made_out = out(seen) if callable(out) else out if out is not None else [0] * BLOCK
        self.samples(at_out, made_out)
        self.samples(self.where['L01c22ca8'] + 512 * slot_out, made_out)
        write = self.state(OUT_WRITE)                    # the interrupt is `reserve` frames behind the block that was just made
        behind = -(-self.reserve // BLOCK)
        self.state(OUT_READ, write - behind)
        self.state(OUT_PLACE, behind * BLOCK - self.reserve)
        self.word(CLOCK, self.now)
        _, second = self.call('hyperrig_probe_block')
        written = self.samples(at_out)
        self.state(IN_READ, self.state(IN_READ) + 1)
        self.state(OUT_WRITE, write + 1)
        self.state(BLOCKS, self.state(BLOCKS) + 1)
        return seen, written, (first, second)


def calls_from(p, start, count):
    """Where the next `count` instructions from an address call."""
    out, pc = [], start
    for _ in range(count):
        insn, raw, size = p.cpu.decode(pc)
        name = sim._sim.branch_field(insn)
        if name and insn.id.startswith('call'):
            out.append(pc + size + sim._check.operands(insn, raw)[name])
        pc += size
    return out


def tone(level, k):
    return [round(level * (1 if (BLOCK * k + i) // 24 % 2 else -1)) for i in range(BLOCK)]


def check(build, row):
    p = Pedal(build)
    w = p.where
    if 'hyperrig_probe_console' not in w:
        answer = p.line('PROBE IRQ')
        row('a build without the probe: PROBE is not a word of it, and it has none of the hooks',
            not any(name in w for name in HOOKS) and not any(line.startswith(('IRQ', 'GAP', 'FLASH', 'RING', 'LAT')) for line in answer), answer)
        return

    # --- where the application calls the hooks ---
    at = lambda name: w[name]
    row('the audio task calls the first hook with the block of the input, before a stroke takes its place',
        at('hyperrig_probe_input') in calls_from(p, at('L01c01fa0'), 40) and at('hyperrig_probe_input') not in calls_from(p, at('L01c01fd6'), 40), None)
    row('and the second one where the block is made, after the copy for the USB sound card',
        calls_from(p, at('L01c02b5a'), 2) == [at('hyperrig_uac_block'), at('hyperrig_probe_block')], [hex(a) for a in calls_from(p, at('L01c02b5a'), 2)])
    row("the sound's interrupt gives its hook the clock it has just read",
        calls_from(p, at('interrupt_and_stack_calls_timer_interrupt'), 7)[:2] == [at('storage_platform_clock'), at('hyperrig_probe_irq')], None)
    enter, leave = calls_from(p, at('storage_control_bus_enter'), 14), calls_from(p, at('L01c0041a'), 12)
    row('a flash transaction is timed from where the other core is stopped to just before it comes back',
        at('hyperrig_probe_flash_in') in enter and enter.index(at('hyperrig_probe_flash_in')) == enter.index(at('storage_platform_enter')) + 1
        and at('hyperrig_probe_flash_out') in leave and leave.index(at('storage_platform_leave')) == leave.index(at('hyperrig_probe_flash_out')) + 1,
        [[hex(a) for a in enter], [hex(a) for a in leave]])
    in_ram = lambda name: 0x01C00000 <= w[name] < 0x01C80000
    row('the hooks are in the RAM, as what calls them', all(in_ram(name) for name in HOOKS), {name: hex(w[name]) for name in HOOKS})

    # --- before any word: the hooks count nothing, and cost little ---
    _, _, idle = p.block(tone(1 << 28, 0), tone(1 << 21, 0))
    _, irq_idle = p.call('hyperrig_probe_irq', p.now)
    p.call('hyperrig_probe_flash_in')
    _, flash_idle = p.call('hyperrig_probe_flash_out')
    first = answers.irq(p.line('PROBE IRQ'))
    row('before the first word nothing is counted', first and first['n'] == 0 and first['most'] == 0 and first['half'] == HALF and first['mhz'] == MHZ, first)

    # --- PROBE IRQ ---
    p.line('PROBE IRQ CLEAR')
    t = p.now
    p.call('hyperrig_probe_irq', t)
    given = [1.0] * 100 + [1.2] * 3 + [1.5] * 3 + [3.0] * 2 + [20.0] + [40.0] + [1.0] * 5
    counted = []
    for k, periods in enumerate(given):
        t += round(periods * HALF)
        p.state(BLOCKS, 7000 + k)
        counted.append(p.call('hyperrig_probe_irq', t)[1])
    got = answers.irq(p.line('PROBE IRQ'))
    row('PROBE IRQ: the intervals by length, the longest and the block it was at',
        got and [got[k] for k in ('n', 'le125', 'le2', 'le4', 'le8', 'le16', 'le32', 'more')] == [len(given), 108, 3, 2, 0, 0, 1, 1]
        and got['most'] == round(40.0 * HALF) and got['at'] == 7000 + given.index(40.0) and got['most_periods'] == 40.0 and got['over_two'] == 4, got)
    cleared = answers.irq(p.line('PROBE IRQ CLEAR'))
    row('and CLEAR starts them again', cleared and cleared['n'] == 0 and cleared['more'] == 0 and cleared['most'] == 0, cleared)

    # --- PROBE FLASH ---
    p.line('PROBE FLASH CLEAR')
    lengths = [0.3, 0.9, 1.2, 1.7, 3, 6, 12, 20, 50, 100, 200, 0.2, 0.2, 1.6]           # milliseconds
    doing = {1.7: 2, 3: 1, 6: 1, 12: 1, 20: 3, 50: 3, 100: 3, 200: 3, 1.6: 2}          # what the storage does in the long ones
    flash_counted = []
    for ms in lengths:
        code = doing.get(ms, 0)
        p.state(DOING, 1 if code else 0, 'B')
        p.state(ACTIVITIES + 1, code, 'B')
        p.word(CLOCK, t)
        p.call('hyperrig_probe_flash_in')
        t += round(ms * PER_MS)
        p.word(CLOCK, t)
        flash_counted.append(p.call('hyperrig_probe_flash_out')[1])
        t += 1000
    got = answers.flash(p.line('PROBE FLASH'))
    ticks = [round(ms * PER_MS) for ms in lengths]
    row('PROBE FLASH: the transactions by length, their sum and the longest',
        got and [got[k] for k in answers.FLASH_CLASSES] == [3, 1, 1, 2, 1, 1, 1, 1, 1, 1, 1] and got['n'] == len(lengths) and got['sum'] == sum(ticks)
        and got['most'] == max(ticks) and got['ms'] == PER_MS and got['most_ms'] == 200.0 and got['over_interrupt'] == 9, got)
    row('and what the storage was doing in the long ones, the oldest first',
        got and [(item['ticks'], item['doing']) for item in got['long']] ==
        [(round(ms * PER_MS), answers.DOING[doing[ms]]) for ms in lengths if ms >= 1.5], got and got['long'])
    for k in range(20):                                   # more long ones than it keeps: the last sixteen stay
        p.word(CLOCK, t)
        p.call('hyperrig_probe_flash_in')
        t += (2 + k) * PER_MS
        p.word(CLOCK, t)
        p.call('hyperrig_probe_flash_out')
    got = answers.flash(p.line('PROBE FLASH'))
    row('of more than sixteen long ones the last sixteen are kept', got and [item['ticks'] for item in got['long']] == [(2 + k) * PER_MS for k in range(4, 20)],
        got and got['long'])

    # --- PROBE RING ---
    p.line('PROBE RING CLEAR')
    ring_given = [(192, 0.8), (128, 0.9), (64, 0.5), (200, 0.97), (0, 0.6)]
    p.state(UNDERRUN, p.state(UNDERRUN) + 0)
    for reserve, made in ring_given:
        p.reserve = reserve
        p.block(tone(1 << 28, 0), tone(1 << 21, 0), made=made)
    p.state(UNDERRUN, p.state(UNDERRUN) + 64)
    p.state(FULL, p.state(FULL) + 2)
    p.state(OVERRUN, p.state(OVERRUN) + 3)
    got = answers.ring(p.line('PROBE RING'))
    fills, mades = [r for r, _ in ring_given], [round(m * PERIOD) for _, m in ring_given]
    mean_fill, mean_made = sum(f + BLOCK for f in fills) // len(fills) - BLOCK, (sum(m >> 6 for m in mades) // len(mades)) << 6
    row('PROBE RING: the frames that wait when a block is made, and the time from the input to that moment',
        got and got['n'] == len(ring_given) and got['fill'] == (min(fills), mean_fill, max(fills)) and got['made'] == (min(mades), mean_made, max(mades))
        and (got['und'], got['full'], got['ovr']) == (64, 2, 3) and got['period'] == PERIOD, got)
    row('and from both the latency between the two DMA lanes: the block fills, is made, waits, and its half plays after the other',
        got and got['latency'] == mean_made * BLOCK // PERIOD + mean_fill + BLOCK + BLOCK // 2 and abs(got['latency_ms'] - got['latency'] * 1000 / 48077) < 0.001, got)
    p.state(STARTED, 0)
    p.block(tone(1 << 28, 0), tone(1 << 21, 0))
    p.state(STARTED, 1)
    p.block(tone(1 << 28, 0), tone(1 << 21, 0))
    got2 = answers.ring(p.line('PROBE RING'))
    row('a block before the output has started is not counted, and the start is', got2 and got2['n'] == got['n'] + 1 and got2['starts'] == got['starts'] + 1, got2)
    p.reserve = 192

    # --- PROBE GAP ---
    row('PROBE GAP ARM', p.line('PROBE GAP ARM') == ['GAP armed'], None)
    row('while it is armed the dump and the pattern of PROBE CRAM wait',
        p.line('PROBE GAP DUMP 0') == ['ERR PROBE GAP STOP first'] and p.line('PROBE CRAM FILL') == ['ERR PROBE GAP STOP first'], None)
    fed, armed_cost = [], []
    loud_in, loud_out = 1 << 28, 1 << 21

    def feed(k, out_level, flags=None, late=1.0, under=0, in_level=loud_in):
        _, _, cost = p.block(tone(in_level, k), tone(out_level, k), late=late, flags=flags, under=under)
        armed_cost.append(cost)
        state = lambda at, form='I': p.state(at, form=form)
        bits = (1 if state(ASKED, 'B') else 0) | (2 if state(PAUSED, 'B') else 0) | (4 if state(GATE_ASKED, 'B') else 0) | (8 if state(GATE_APPLIED, 'B') else 0) \
            | (16 if state(HOLD) else 0) | (32 if p.word(w['hyperrig_gate'], form='B') else 0) | (64 if state(MODE) == 2 else 0) | (128 if state(STARTED) else 0)
        fed.append({'out': min(out_level >> 8, 0xFFFF), 'in': min(in_level >> 15, 0xFFFF), 'flags': bits,
                    'late': min(round(late * PERIOD) >> 13, 255), 'under': min(under, 255), 'waiting': min(p.reserve // 2, 255)})

    for k in range(70):                                   # it plays
        feed(k, loud_out)
    change = len(fed)
    feed(70, loud_out // 2, {GATE_ASKED: 1})              # the gate is asked: the block that fades
    for k in range(71, 82):                               # closed: zeros, a pause inside it, one block that came late, an underrun
        feed(k, 0, {GATE_APPLIED: 1, ASKED: 1 if 73 <= k < 78 else 0, PAUSED: 1 if 74 <= k < 78 else 0, HOLD: 1 if k == 76 else 0},
             late=3.0 if k == 75 else 1.0, under=64 if k == 76 else 0)
    feed(82, loud_out // 2, {GATE_ASKED: 0})              # it opens: the block that fades in
    feed(83, loud_out, {GATE_APPLIED: 0})
    state_now = answers.gap(p.line('PROBE GAP'))
    row('a block with something asked of the sound task triggers it', state_now and state_now['state'] == 2 and state_now['trig'] == change
        and state_now['blocks'] == len(fed), state_now)
    k = 84
    while answers.gap(p.line('PROBE GAP'))['state'] == 2 and k < 700:
        for _ in range(60):
            feed(k, loud_out)
            k += 1
            if p.word(w['pv'], form='B') != 2:
                break
    summary = answers.gap(p.line('PROBE GAP'))
    total = change + 448
    row('and it stops by itself 448 blocks after', summary and summary['state'] == 3 and len(fed) >= total and p.word(w['pv'], form='B') == 3, [summary, len(fed)])
    kept = fed[total - 512:total]
    trigger = change - (total - 512)
    data, said = trace.collect(p.line, answers.gap_dump)
    row('the dump is the last 512 blocks in order, the trigger among them', trace.records(data) == kept and said == trigger, [said, trigger, len(data)])
    low = [i for i, r in enumerate(kept) if r['out'] < (sum(x['out'] for x in kept[:trigger]) // trigger) // 32]
    row('PROBE GAP says what they add up to',
        summary and (summary['blocks'], summary['trig'], summary['gate'], summary['zero'], summary['low'], summary['first'], summary['last']) ==
        (512, trigger, 12, 11, len(low), low[0], low[-1]) and (summary['pause'], summary['hold'], summary['late'], summary['under']) == (4, 1, round(3.0 * PERIOD) >> 13, 64)
        and summary['unit'] == UNIT and summary['period'] == PERIOD, summary)
    figures = trace.figures(trace.records(data), said, summary['period'])
    row('and the figures of the change on the computer are the same: the gate closed for 12 blocks, 11 of zeros, the pause inside it',
        figures['gate_blocks'] == 12 and figures['gate'] == [{'from': 1, 'to': 12}] and figures['zero_blocks'] == 11 and figures['quiet']['blocks'] == 11
        and figures['quiet']['first'] == 1 and figures['paused_blocks'] == 4 and figures['latest_block_periods'] == round((round(3.0 * PERIOD) >> 13) * UNIT / PERIOD, 2)
        and figures['underrun_frames'] == 64 and {'what': 'pause asked', 'from': 3, 'to': 7, 'blocks': 5} in figures['order'], figures)
    p.line('PROBE GAP ARM')
    for k in range(30):
        feed(k, loud_out)
    stopped = answers.gap(p.line('PROBE GAP STOP'))
    row('PROBE GAP STOP stops one that nothing triggered: what was recorded, and no trigger', stopped and stopped['state'] == 3 and stopped['blocks'] == 30
        and stopped['trig'] == -1 and trace.collect(p.line, answers.gap_dump)[1] == -1, stopped)
    p.line('PROBE GAP ARM')
    for k in range(5):
        feed(k, loud_out)
    feed(5, loud_out, late=2.6)
    late = answers.gap(p.line('PROBE GAP'))
    row('a block that comes more than two periods late triggers it too', late and late['state'] == 2 and late['trig'] == 5, late)
    p.line('PROBE GAP STOP')
    row('PROBE CRAM FILL takes the trace away, so that a pattern is never read as one',
        p.line('PROBE CRAM FILL')[0].startswith('CRAM fill') and answers.gap(p.line('PROBE GAP'))['blocks'] == 0, None)

    # --- PROBE LAT ---
    lat_cost = []

    def loop(delay, gain, word):
        """The pedal's output through a cable to its input, `delay` samples later and `gain` times as large in the input's scale;
        the blocks are made during the word's wait. Returns the answer read, its lines, and the output blocks as the probe left them."""
        sent, made = [], []

        def turn():
            for _ in range(4):                            # ten milliseconds are about four blocks
                at = BLOCK * len(made) - delay            # what the input gets now left the output `delay` samples ago
                inp = [sent[at + i] * gain if 0 <= at + i < len(sent) else 0 for i in range(BLOCK)]
                _, written, cost = p.block(inp, tone(loud_out, len(made)))
                sent.extend(written)
                made.append(written)
                lat_cost.append(sum(cost))
        p.sleeping = [turn]
        answer = p.line(word, limit=400_000_000)
        p.sleeping = []
        return answers.lat(answer), answer, made

    for delay in (413, 384, 500):
        got, answer, made = loop(delay, 64, 'PROBE LAT 4')
        silent, pulses = sum(1 for written in made if not any(written)), sum(1 for written in made if sum(1 for v in written if v) == 1)
        # a round is the pulse's block and thirteen silent ones after it, in which the input is searched
        row(f'PROBE LAT: a pulse in a silent output comes back through a loop of {delay} samples, and that is what it says',
            got and (got['mode'], got['rounds'], got['found'], got['least'], got['most'], got['median']) == ('cable', 4, 4, delay, delay, delay)
            and got['delays'] == [delay] * 4 and (len(made), silent, pulses) == (56, 52, 4), [answer, len(made), silent, pulses])
    got, answer, made = loop(413, 0, 'PROBE LAT 3')
    row('without a cable nothing is found', got and got['found'] == 0 and got['median'] == -1 and got['delays'] == [-1] * 3, answer)
    after = [p.block(tone(loud_in, k), tone(loud_out, k))[1] for k in range(3)]
    row('and the sound is back when the rounds are over', after == [tone(loud_out, k) for k in range(3)], None)

    def chain(delay, word):
        """A chain that gives its input back `delay` samples later, in the output ring's scale. Returns the answer read, its lines,
        and the input blocks as the probe left them."""
        heard, made = [], []

        def turn():
            for _ in range(4):
                def out(seen):
                    heard.extend(seen)
                    at = len(heard) - BLOCK - delay
                    return [heard[at + i] >> 6 if at + i >= 0 else 0 for i in range(BLOCK)]
                made.append(p.block(tone(loud_in, len(made)), out)[0])
        p.sleeping = [turn]
        answer = p.line(word, limit=400_000_000)
        p.sleeping = []
        return answers.lat(answer), answer, made

    for delay in (0, 112, 300):
        got, answer, made = chain(delay, 'PROBE LAT INT 4')
        row(f'PROBE LAT INT: the pulse in place of the input is found {delay} samples later where the output stage writes',
            got and (got['mode'], got['found'], got['least'], got['most'], got['median']) == ('int', 4, delay, delay, delay)
            and all(sum(1 for v in seen if v) <= 1 for seen in made[:52]), answer)
    p.state(18, 1, 'B')
    row('not while a stroke of INJ plays in place of the input', p.line('PROBE LAT INT') == ['ERR PROBE LAT INT while INJ plays'], None)
    p.state(18, 0, 'B')
    row('and when no blocks are made it says so, and leaves nothing armed',
        p.line('PROBE LAT 2', limit=400_000_000) == ['LAT none rounds=2 done=0'] and p.word(w['lat'], form='B') == 0, None)

    # --- PROBE MUSIC's four more ---
    more = lambda: answers.music(p.line('PROBE MUSIC'))['more']
    row('PROBE MUSIC: nothing yet', more() == {'least': -1, 'dry': 0, 'work_most': 0, 'hook': 0}, None)
    context = {'irq': 0}
    name = NESTED_STACK + 0x800
    p.cpu.mem.write(name, b'btstack\0')
    for function, value in (('hr_bt_resident_irq_in_context_bool', lambda a: context['irq']), ('hr_bt_resident_irq_disabled', lambda a: 0),
                            ('hr_bt_resident_os_current_task_name', lambda a: name), ('hr_bt_resident_irq_system_disable', p.nothing),
                            ('hr_bt_resident_irq_system_enable', p.nothing), ('hr_bt_resident_irq_local_disable', p.nothing),
                            ('hr_bt_resident_irq_local_enable', p.nothing), ('hr_bt_resident_sys_timer_add', lambda a: 1),
                            ('hr_audio_decoder_kick', p.nothing), ('hr_audio_sdk_get_packet_nowait', lambda a: p.word(a[0], 0) and 0)):
        p.services[w[function]] = value
    p.services[w['hr_audio_irq_context']] = lambda a: context['irq']
    owner, handoff, hook = w['hr_audio_owner_probe'], w['hr_audio_handoff_probe'], w['hr_audio_hook_probe']
    half = NESTED_STACK + 0x1000
    p.cpu.mem.write(NESTED_STACK + 0x900, bytes([0x21, 0x15, 2, 53]))             # 44.1 kHz, joint stereo, 16 blocks, 8 subbands, loudness
    started = (p.call('hr_audio_owner_init', owner, handoff, 30, limit=50_000_000)[0],
               p.call('hr_audio_owner_start', owner, NESTED_STACK + 0x900, limit=50_000_000)[0])
    generation = p.word(owner + 4)
    row('the music: its owner and hand-over start here as on the pedal', started == (0, 0) and p.word(owner + 8) == 1, [started, generation])

    def render():
        context['irq'] = 1
        p.cpu.mem.write(half, bytes(512))
        result = p.call('hr_audio_handoff_render', handoff, half, 512, limit=20_000_000)[0]
        context['irq'] = 0
        return result

    rendered = [render() for _ in range(3)]
    now = more()
    row('a half block with a stream on and nothing to play is counted', rendered == [0, 0, 0] and now['dry'] == 3 and now['least'] == -1, [rendered, now])
    frames = NESTED_STACK + 0x1400
    p.cpu.mem.write(frames, struct.pack('<256h', *([1000, -1000] * 128)))
    epoch, p.cpu.core = p.word(handoff + 4), 1
    published = [p.call('hr_audio_handoff_publish', handoff, epoch, frames, 128, limit=20_000_000)[0] for _ in range(12)]
    p.cpu.core = 0
    queued = []
    for _ in range(14):                                   # the interrupt takes 128 frames a half into its queue, and plays from 30 ms on
        render()
        queued.append(answers.music(p.line('PROBE MUSIC'))['out']['queued'])
    now = more()
    # Since 1.3.0 the playback also waits for a reserve that is still packets before the decoder (pcm.h). This scene hands frames to
    # the queue and no packets to their owner, so a build with a reserve never starts here: every half is dry, and nothing was
    # ever the fewest. A build without one plays from 30 ms on.
    playing = now['least'] > 1000 and now['least'] in queued and 3 < now['dry'] < 17
    waiting = now['least'] == -1 and now['dry'] == 17 and queued[-1] == max(queued) >= 1408
    row('while it plays, the fewest frames it had queued; a playback that waits for packets that this scene does not give stays dry',
        published == [0] * 12 and (playing or waiting), [published, queued, now, 'plays' if playing else 'waits for its reserve'])
    p.word(CLOCK, 1000)
    work = [p.call('hr_audio_owner_work', owner, generation, limit=20_000_000)[0]]
    for clock in (1000 + 2 * PER_MS, 1000 + 2 * PER_MS + 45 * PER_MS, 1000 + 49 * PER_MS):
        p.word(CLOCK, clock)
        work.append(p.call('hr_audio_owner_work', owner, generation, limit=20_000_000)[0])
    now = more()
    row("the longest time between two runs of the owner's timer work", now['work_most'] == 45 * PER_MS, [work, now])
    slots = p.S + 4192
    binding = NESTED_STACK + 0x1800
    p.cpu.mem.write(binding, struct.pack('<4I', slots, slots + 4, 0, w['ram_callbacks_output_block']))
    p.word(slots, 0)
    p.word(slots + 4, w['ram_callbacks_output_block'])
    installed = p.call('hr_audio_output_hook_install', hook, handoff, binding)[0]
    kept = p.call('hr_audio_output_hook_restore', hook)[0], more()['hook']
    p.word(slots, 0)                                      # the application put its own callback back, as an engine's start does
    p.word(slots + 4, w['ram_callbacks_output_block'])
    again = p.call('hr_audio_output_hook_restore', hook)[0], more()['hook'], p.word(slots + 4) == w['hr_audio_output_hook_callback']
    row('and how often the hook in the output had to be put back', installed == 0 and kept == (0, 0) and again == (0, 1, True), [installed, kept, again])
    p.line('PROBE MUSIC CLEAR')
    row('PROBE MUSIC CLEAR starts the four again', more() == {'least': -1, 'dry': 0, 'work_most': 0, 'hook': 0}, more())

    # --- what the hooks add ---
    # the call sites add to each: a call and its return, and at two of them a register moved (one to three instructions)
    _, _, counting = p.block(tone(loud_in, 0), tone(loud_out, 0))
    cost = {'a block, before any word': sum(idle), 'a block, counting for PROBE RING': sum(counting),
            'a block while a trace is armed': max(first + second for first, second in armed_cost),
            'a block during the rounds of PROBE LAT': max(lat_cost),
            'an interrupt, before any word': irq_idle, 'an interrupt, counting': max(counted),
            'a flash transaction, before any word': flash_idle + 6, 'a flash transaction, counting': max(flash_counted) + 6}
    row('instructions the hooks add, by the simulator', cost['a block, before any word'] <= 60 and cost['a block, counting for PROBE RING'] <= 110
        and cost['a block while a trace is armed'] <= 3000 and cost['a block during the rounds of PROBE LAT'] <= 2200
        and cost['an interrupt, counting'] <= 60 and cost['a flash transaction, counting'] <= 100, cost)
    print(json.dumps({'instructions': cost}), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    args = parser.parse_args(argv)
    rows = []

    def row(name, good, seen):
        rows.append(bool(good))
        print(('ok   ' if good else 'FAIL ') + name, '' if good and not isinstance(seen, dict) else seen, flush=True)
    check(args.build.resolve(), row)
    print(json.dumps({'kind': 'mini-probe-check', 'held': all(rows), 'checks': len(rows), 'hardware_test': False}))
    return 0 if all(rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
