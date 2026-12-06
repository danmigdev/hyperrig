"""The USB sound card of a product build (mini/product/uac.c), recording and playback, in the pi32v2 simulator. Offline; no device is opened, nothing is sent over USB.

The application's own code runs from the bytes of a built firmware: the console word UAC and the trial of the port, the application's list of
USB functions as the start of the device fills it (with the serial port and MIDI), the whole configuration descriptor as the application
writes it, the requests of the computer, the setting up of the endpoint, the copy at the end of each block of the audio task, and the
endpoint's interrupt. The controller is stood in for: what is written to its registers and handed to it is recorded. The audio task is
stood in for by blocks put into the output ring at the pedal's rate, 48,077 frames a second, against the computer's frames of 1 ms.

Checked: the descriptors (USB Audio 1.0, two channels of 16 bits at 48 kHz, an asynchronous isochronous IN endpoint 3) within the whole
configuration, their interface numbers with and without MIDI, and that nothing of it is there while it is off; the trial and its end;
the endpoint set up isochronous when the computer chooses the streaming setting, and stopped by setting 0 or a reset; the packets: 48 or
49 frames, 48.077 a millisecond on the mean, every frame of the output once and in order, both channels, one channel made two; with a
pedal clock that drifts from the computer's a frame more or less now and then, and still every frame once; the ticks of the copy
against what the firmware counts for it in the room for blocks. The playback: its streaming interface, its endpoint (3 OUT, adaptive,
made isochronous and kept so in every write of RXCSR), the computer's packets of 48 frames a millisecond against the pedal's blocks: a
tone at its frequency, without a gap and clean, the ring started once, with the computer's clock 0.2 % faster and slower; the recording
without the playback; a pedal in mono; full scale; setting 0; the ticks of the mix against what is counted for it.

What it cannot tell: whether the controller takes the isochronous mode as written, and how a computer or a phone takes the stream. That
is for the pedal to show. Nothing of this is a hardware or audio test.

The parts with pedals of their own run at once, each in a process of its own; the rows are the same, in the same order.

Usage, from the repository root:
    python -B tools/check_mini_uac.py BUILD
BUILD is an output directory of tools/build_hyperrig_mini_image.py --product."""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import struct
import sys
from pathlib import Path

import numpy as np
import numpy.fft  # noqa: F401  the parts measure with it in their own processes; imported here, it is among what this check reads

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_scenes as scenes  # noqa: E402

STATE, LEFT, RIGHT = 'L01c26890', 'L01c224a8', 'L01c22ca8'
S_FUNCTIONS, S_PRESENT, S_CONFIGURED, S_WRITER, S_TWO = 3376, 1, 3, 540, 580
BUF, DEVICE, REQUEST = 0x01CF0000, 0x01CF1000, 0x01CF1100
HEAP = 0x01CF4000                                 # where the stood-in heap gives USB audio its memory
EP3_COUNT, CON0 = 0x11814, 0x11800
BLOCK, PEDAL, TICK, CYCLES = 128, 48077, 6, 2.1


class Mic:
    """A product build with the controller stood in for."""

    def __init__(self, build, second=512, memory=True, wished=False):
        """Since 1.3.0 USB audio takes its memory at the pedal's start, and only when it is turned on for that start
        (mini/product/features.c). The pedal of a part has it, and is off as its own switch leaves it; memory=False is a pedal
        that was started without, and wished=True one as the start leaves it, with the port wished for."""
        self.p = p = scenes.Pedal(build)
        self.given, self.no_heap = [], False               # what was asked of the heap; whether it has nothing to give
        self.hooks, self.resets, self.phases, self.data, self.configs, self.writes, self.handlers = {}, [], [], [], [], [], {}
        self.packets, self.restarts, self.cdc, self.index, self.taddr = [], 0, 0, None, None
        self.txcsr, self.iso = {}, []                  # the TXCSR of each endpoint; whether each packet went isochronous
        self.rx_csr, self.rx_count, self.rx_writes, self.rx_iso = 0, 0, [], []      # the playback endpoint's RXCSR as the controller has it
        self.rx_half = 0                                                              # the place of its buffer the next packet goes into
        self.rx_second = second                                                       # where the second place is, in bytes on
        own = {
            'L0201c202': lambda a: self.hooks.__setitem__(a[1], a[2]) or 0,
            'L0201c220': lambda a: self.resets.append(a[2]) or 0,
            'phase3_p4_usb_set_setup_phase': lambda a: self.phases.append(a[1]) or 0,
            'L0201ba8a': lambda a: self.data.append(bytes(p.mem.read(a[2], a[3]))) or 0,
            'phase3_p4_usb_g_ep_config': self.config,
            'L02005cb8': lambda a: setattr(self, 'index', a[0]) or 0,
            'L02001ac0': self.musb_write,
            'sdk_usb_set_dma_taddr': lambda a: setattr(self, 'taddr', a[2]) or 0,
            'L02006af8': self.ready,
            'L02001b94': self.musb_read,
            'L02005d1c': self.rxcsr,
            'L0201c442': lambda a: self.handlers.__setitem__(a[1], a[2]) or 0,
            'storage_coordination_irq_enter': lambda a: 0,
            'storage_coordination_irq_leave': lambda a: 0,
            'link_and_print_link_pause': lambda a: 0,
            'link_and_print_link_resume': self.restart,
            'phase3_p4_cdc_ready': lambda a: self.cdc,
            'L0203c15c': lambda a: self.given.append(a[0]) or (0 if self.no_heap else HEAP),
        }
        for name, f in own.items():
            p.at[p.where[name]] = f
        self.state = p.where[STATE]
        if memory:
            self.start()
            if not wished:
                p.say('UAC off')

    def start(self):
        """The pedal's start with USB audio turned on for it: what hyperrig_uac_memory answers."""
        self.p.run('hyperrig_uac_memory')
        return self.p.cpu.R[0]

    def config(self, a):
        """An endpoint set up: its buffer. The playback's isochronous OUT endpoint takes packets into two places of its buffer in turn,
        the buffer and a place further on, as the controller does (seen on the pedal: 512 bytes on)."""
        self.configs.append(tuple(a))
        if a[1] == 3:
            self.rx_half = 0
        return 0

    def heard(self, frames, half=None):
        """A packet of the computer's frames into the playback endpoint, in the place the controller is at (or the one given, a packet
        out of step), and its interrupt."""
        inbox = next(c[3] for c in reversed(self.configs) if c[1] == 3)
        h = self.rx_half if half is None else half
        self.p.mem.write(inbox + self.rx_second * h, b''.join(struct.pack('<hh', *f) for f in frames))
        self.rx_half = h ^ 1
        self.rx_csr, self.rx_count = 1, 4 * len(frames)
        self.p.where['__heard'] = self.handlers[3]
        self.p.run('__heard')

    def musb_write(self, a):
        """A register of the endpoint chosen by the index; TX_CSR2 is the high byte of its TXCSR."""
        self.writes.append((self.index, a[0], a[1] & 0xFF))
        if a[0] == 18:
            self.txcsr[self.index] = (self.txcsr.get(self.index, 0) & 0xFF) | (a[1] & 0xFF) << 8
        return 0

    def ready(self, a):
        """usb_write_txcsr: the whole TXCSR of the endpoint, its sixteen bits (the SDK's TXCSRP_DIR is bit 13, TXCSRP_ISOCHRONOUS bit 14).
        A packet goes when TxPktRdy is set; it goes as an isochronous one only while the endpoint is isochronous and in."""
        self.txcsr[a[1]] = a[2] & 0xFFFF
        if a[1] == 3 and a[2] & 1:
            n = struct.unpack('<I', self.p.mem.read(EP3_COUNT, 4))[0]
            self.packets.append(bytes(self.p.mem.read(self.taddr, n)))
            self.iso.append(self.txcsr[3] >> 8 & 0x60 == 0x60)
        return 0

    def restart(self, a):
        self.restarts += 1
        return 0

    def musb_read(self, a):
        """The registers of the endpoint chosen by the index: RXCSR1 with RxPktRdy, the count of the packet in two bytes."""
        if self.index != 3:
            return 0
        return {20: self.rx_csr, 22: self.rx_count & 0xFF, 23: self.rx_count >> 8}.get(a[0], 0)

    def rxcsr(self, a):
        """usb_write_rxcsr: the endpoint's sixteen bits (RXCSRP_ISOCHRONOUS is bit 14); a flush gives the packet back."""
        self.rx_writes.append((a[1], a[2] & 0xFFFF))
        if a[1] == 3:
            self.rx_iso.append(a[2] >> 8 & 0x40 == 0x40)
            if a[2] & 0x10:
                self.rx_csr = 0
        return 0

    def byte(self, offset, value=None):
        if value is not None:
            self.p.mem.write(self.state + offset, bytes([value]))
        return self.p.mem.read(self.state + offset, 1)[0]

    def word(self, offset, value=None):
        if value is not None:
            self.p.mem.write(self.state + offset, struct.pack('<I', value & 0xFFFFFFFF))
        return struct.unpack('<I', self.p.mem.read(self.state + offset, 4))[0]

    def answer(self, line='UAC'):
        got = self.p.say(line)
        return [int(x) for x in got[0].split()[1:]] if got and got[0].startswith('UAC ') else got

    def functions(self, cdc=True):
        """The start of the device: the serial port in the list, then HyperRig's."""
        self.p.mem.write(self.state + S_FUNCTIONS, bytes(32))
        if cdc:
            self.p.mem.write(self.state + S_FUNCTIONS, struct.pack('<I', self.p.where['phase3_p4_cdc_desc_config']))
        self.p.run('hyperrig_usb_functions')
        return list(struct.unpack('<8I', self.p.mem.read(self.state + S_FUNCTIONS, 32)))

    def configuration(self):
        self.p.mem.write(BUF, bytes(800))
        self.p.run('phase3_p5_set_descriptor', 0, BUF)
        total = struct.unpack_from('<H', self.p.mem.read(BUF, 4), 2)[0]
        return bytes(self.p.mem.read(BUF, total))

    def request(self, hook, *raw):
        self.p.mem.write(REQUEST, bytes(raw) + bytes(8 - len(raw)))
        self.p.where['__hook'] = hook
        self.phases.clear(), self.data.clear()
        self.p.run('__hook', DEVICE, REQUEST)
        return list(self.phases), list(self.data)


def descriptors(raw):
    out, at = [], 0
    while at + 2 <= len(raw) and raw[at]:
        out.append(raw[at:at + raw[at]])
        at += raw[at]
    return out, at == len(raw)


def frame_value(k):
    """What the output ring holds at frame k: left and right, 24 bits in 32, so that their top 16 bits tell k."""
    left, right = k & 0xFFFF, (3 * k + 7) & 0xFFFF
    as24 = lambda v: ((v - 0x10000 if v & 0x8000 else v) << 8) & 0xFFFFFFFF  # noqa: E731
    return as24(left), as24(right)


def stream(m, seconds, drift=0.0, mono_every=0, burst=False):
    """The audio task and the computer, a millisecond at a time: blocks into the output ring as the pedal makes them, a packet a frame."""
    p, made, packets, start, base = m.p, 0, len(m.packets), m.word(S_WRITER), getattr(m, 'blocks', 0)
    copy_most = 0
    rate = PEDAL * (1 + drift) / 1000
    for ms in range(1, int(seconds * 1000) + 1):
        due = int(ms * rate / BLOCK)
        if burst and due % 2:
            due -= 1                                          # blocks two at a time
        while made < due:
            slot = (start + made) & 3
            two = 0 if mono_every and (base + made) % mono_every == mono_every - 1 else 1
            values = [frame_value((base + made) * BLOCK + i) for i in range(BLOCK)]
            p.mem.write(p.where[LEFT] + 512 * slot, struct.pack(f'<{BLOCK}I', *[v[0] for v in values]))
            p.mem.write(p.where[RIGHT] + 512 * slot, struct.pack(f'<{BLOCK}I', *[v[1] for v in values]))
            m.byte(S_TWO + slot, two)
            m.word(S_WRITER, start + made)
            steps = p.cpu.steps
            p.run('hyperrig_uac_block')
            copy_most = max(copy_most, p.cpu.steps - steps)
            m.word(S_WRITER, start + made + 1)
            made += 1
        p.where['__sent'] = m.handlers[0x83]
        p.run('__sent')
    m.blocks = base + made                                    # the next run goes on with the frames
    return m.packets[packets:], copy_most


def tone(k, amplitude=16384, hz=1000.0, right=0.5):
    """The computer's frame k: a tone at 48 kHz, the right channel at a part of the left."""
    v = amplitude * math.sin(2 * math.pi * hz * k / 48000)
    return round(v), round(right * v)


def play(m, seconds, signal, drift=0.0, mono_every=0, own=None, record=False, step_out=()):
    """The computer plays and the audio task runs, a millisecond at a time: a packet of the computer's frames (48 a millisecond by its
    clock, 0.2 % more or less with drift), then the blocks the pedal makes by then at 48,077 a second, with own(k) of the pedal's own
    sound in them (silence without), and what each block holds after the mix. With record, the recording's endpoint is served too.
    In the milliseconds of step_out the controller takes the packet into the same half as the one before (out of step)."""
    p, made, sent, start, out, most = m.p, 0, 0, m.word(S_WRITER), [], 0
    for ms in range(1, int(seconds * 1000) + 1):
        n = int(ms * 48 * (1 + drift)) - sent
        m.heard([signal(sent + i) for i in range(n)], half=(m.rx_half ^ 1) if ms in step_out else None)
        sent += n
        while made < int(ms * PEDAL / 1000 / BLOCK):
            slot = (start + made) & 3
            two = 0 if mono_every and made % mono_every == mono_every - 1 else 1
            mine = [own(made * BLOCK + i) for i in range(BLOCK)] if own else [(0, 0)] * BLOCK
            p.mem.write(p.where[LEFT] + 512 * slot, struct.pack(f'<{BLOCK}I', *[v[0] & 0xFFFFFFFF for v in mine]))
            p.mem.write(p.where[RIGHT] + 512 * slot, struct.pack(f'<{BLOCK}I', *[v[1] & 0xFFFFFFFF for v in mine]))
            m.byte(S_TWO + slot, two)
            m.word(S_WRITER, start + made)
            steps = p.cpu.steps
            p.run('hyperrig_uac_block')
            most = max(most, p.cpu.steps - steps)
            m.word(S_WRITER, start + made + 1)
            out.append((two, struct.unpack(f'<{BLOCK}i', p.mem.read(p.where[LEFT] + 512 * slot, 512)),
                        struct.unpack(f'<{BLOCK}i', p.mem.read(p.where[RIGHT] + 512 * slot, 512))))
            made += 1
        if record:
            p.where['__sent'] = m.handlers[0x83]
            p.run('__sent')
    m.word(S_WRITER, start + made)
    return out, most


def tone_quality(left, start):
    """The tone after start, by its analytic signal: its frequency in hertz at the pedal's rate (from the phase over all of it), the swing
    of its frequency over windows of 1,024 frames in percent (the converter's step following the ring), its envelope against its middle
    in dB (a gap would be a dip), and what is not the tone in dB of it, the worst of fits of four cycles at their own frequency."""
    x = np.array(left[start:], dtype=np.float64) / 256.0
    n = len(x)
    gain = np.zeros(n)
    gain[0] = 1
    gain[1:(n + 1) // 2] = 2
    analytic = np.fft.ifft(np.fft.fft(x) * gain)
    edge = 2000
    phase = np.unwrap(np.angle(analytic))
    t = np.arange(n)[edge:-edge]
    slope = np.polyfit(t, phase[edge:-edge], 1)[0]
    hz = slope * PEDAL / (2 * math.pi)
    local = (phase[edge + 1024:n - edge] - phase[edge:n - edge - 1024]) / 1024
    swing = float((local.max() - local.min()) / slope * 100)
    envelope = np.abs(analytic)[edge:-edge]
    levels = 20 * np.log10(envelope / float(np.median(envelope)))
    worst = -200.0
    for k in range(edge, n - edge - 192, 192):
        seg = x[k:k + 192]
        w = (phase[k + 191] - phase[k]) / 191
        tt = np.arange(192)
        basis = np.stack([np.sin(w * tt), np.cos(w * tt), np.ones(192)], axis=1)
        fit, *_ = np.linalg.lstsq(basis, seg, rcond=None)
        rest = seg - basis @ fit
        worst = max(worst, 20 * math.log10(max(float(np.sqrt(np.mean(rest ** 2))), 1e-9) / max(float(np.hypot(fit[0], fit[1])) / math.sqrt(2), 1e-9)))
    return hz, swing, (round(float(levels.min()), 3), round(float(levels.max()), 3)), worst


class Rows(list):
    """The rows of one part of the check, as it makes them. A part's name among them says where that part's rows go."""

    def __call__(self, name, good, seen=None):
        self.append({'check': name, 'held': bool(good), 'seen': seen})


def playback(build, row):
    """The playback, step 2: the computer plays into the pedal's output."""
    m = Mic(build)
    m.answer('UAC on')
    m.functions()
    m.configuration()
    control, rec_if, play_if = sorted(m.hooks)[-3:]
    hook = m.hooks[play_if]
    phases, _ = m.request(hook, 0x01, 11, 1, 0, play_if, 0, 0, 0)
    out_config = next((c for c in reversed(m.configs) if c[1] == 3), None)
    row('the playback\'s setting: acknowledged, endpoint 3 OUT set up with its interrupt and buffer, its packet of 200 bytes, made isochronous',
        phases == [0] and out_config is not None and out_config[2] == 1 and (3, 19, 25) in m.writes and m.rx_writes[:1] == [(3, 0x4000)] and 3 in m.handlers,
        [phases, out_config, m.writes[-3:], m.rx_writes[:2], list(m.handlers)])
    _, data = m.request(hook, 0x81, 10, 0, 0, play_if, 0, 1, 0)
    row('which setting of the playback: 1', data == [b'\x01'], data)

    out, most = play(m, 3.0, tone)
    left = [v for two, l, r in out for v in l]
    first = next((i for i, v in enumerate(left) if v), None)
    hz, swing, levels, rest = tone_quality(left, (first or 0) + 2400)
    row('nothing until the ring has 8 ms of the computer\'s (the third block), then the tone', first is not None and 250 <= first < 400, first)
    row('the tone at its frequency, 1 kHz, at the pedal\'s rate, steady: its frequency swings less than 0.03 % as the step follows the ring',
        abs(hz - 1000.0) < 0.5 and swing < 0.03, [round(hz, 3), round(swing, 4)])
    row('no gap: the envelope within 0.2 dB', max(map(abs, levels)) < 0.2, levels)
    row('clean: what is not the tone 60 dB under it (linear interpolation)', rest < -60, round(rest, 1))
    right = [v for two, l, r in out for v in r]
    ratio = float(np.sqrt(np.mean(np.square(right[first + 2400:]))) / np.sqrt(np.mean(np.square(left[first + 2400:]))))
    row('the right channel is the computer\'s right', abs(ratio - 0.5) < 0.01, round(ratio, 4))
    state = m.answer()
    row('UAC counts the packets and frames heard, one start of the playback', state[6] == 1 and state[7] == 3000 and state[8] == 144000 and state[9] == 1, state)
    row('every write of RXCSR keeps the endpoint isochronous', len(m.rx_iso) > 3000 and all(m.rx_iso), [len(m.rx_iso), m.rx_iso.count(False)])


def triangles(build, row, second, step_out, name):
    """The computer's packets into the two places of the endpoint's buffer, the second the given bytes on."""
    def triangle(k):
        v = abs(k % 64000 - 32000) - 16000                # a frame apart, a step of 1: a packet twice or missed is a jump of 48
        return v, v

    t = Mic(build, second=second)
    t.answer('UAC on')
    t.functions()
    t.configuration()
    pif = sorted(t.hooks)[-1]
    t.request(t.hooks[pif], 0x01, 11, 1, 0, pif, 0, 0, 0)
    got, _ = play(t, 1.0, triangle, step_out=step_out)
    lv = [v >> 8 for two, l, r in got for v in l]
    f0 = next((i for i, v in enumerate(lv) if v), 0)
    steps = np.diff(np.array(lv[f0 + 8:]))
    row(f'{name}: a triangle comes out without a jump', len(steps) > 40000 and int(np.abs(steps).max()) <= 2,
        [len(steps), int(np.abs(steps).max()) if len(steps) else None, t.answer()[7:]])


def clock(build, row, drift, name):
    """The computer's clock faster or slower than the pedal's, while it plays."""
    d = Mic(build)
    d.answer('UAC on')
    d.functions()
    d.configuration()
    pi = sorted(d.hooks)[-1]
    d.request(d.hooks[pi], 0x01, 11, 1, 0, pi, 0, 0, 0)
    got, _ = play(d, 8.0, tone, drift=drift)
    lv = [v for two, l, r in got for v in l]
    f0 = next(i for i, v in enumerate(lv) if v)
    hz2, swing2, levels2, rest2 = tone_quality(lv, f0 + 4 * PEDAL)        # once the step has followed
    row(f'the computer\'s clock 0.2 % {name}: the ring starts once and the tone goes on, at its pitch, steady, without a gap and clean',
        d.answer()[9] == 1 and max(map(abs, levels2)) < 0.2 and rest2 < -60 and swing2 < 0.03 and abs(hz2 - 1000 * (1 + drift)) < 0.5,
        [d.answer(), round(hz2, 2), round(swing2, 4), levels2, round(rest2, 1)])


def mono_pedal(build, row):
    mono = Mic(build)
    mono.answer('UAC on')
    mono.functions()
    mono.configuration()
    pi = sorted(mono.hooks)[-1]
    mono.request(mono.hooks[pi], 0x01, 11, 1, 0, pi, 0, 0, 0)
    got, _ = play(mono, 1.0, tone, mono_every=5)
    after = [b for b in got[60:]]
    level = lambda blocks: float(np.sqrt(np.mean(np.square([v for two, l, r in blocks for v in l]))))  # noqa: E731
    row('a pedal in mono gets the two channels in its one', abs(level([b for b in after if not b[0]]) / level([b for b in after if b[0]]) - 0.75) < 0.01,
        round(level([b for b in after if not b[0]]) / level([b for b in after if b[0]]), 4))


def full_scale(build, row):
    full = Mic(build)
    full.answer('UAC on')
    full.functions()
    full.configuration()
    pi = sorted(full.hooks)[-1]
    full.request(full.hooks[pi], 0x01, 11, 1, 0, pi, 0, 0, 0)
    got, _ = play(full, 0.3, lambda k: (30000, -30000), own=lambda k: (8000000, -8000000))
    tail = got[-1]
    row('full scale: saturated, never wrapped round', set(tail[1]) == {0x7FFFFF} and set(tail[2]) == {-0x800000}, [tail[1][:2], tail[2][:2]])


def recording_too(build, row):
    """The playback with the recording going, then the playback alone: the ticks of the mix against what is counted for each."""
    both = Mic(build)
    both.answer('UAC on')
    both.functions()
    both.configuration()
    ri, pi = sorted(both.hooks)[-2:]
    both.request(both.hooks[ri], 0x01, 11, 1, 0, ri, 0, 0, 0)
    both.request(both.hooks[pi], 0x01, 11, 1, 0, pi, 0, 0, 0)
    both.packets.clear()
    play(both, 1.5, lambda k: tone(k, 8192), own=lambda k: (frame_value(k)[0] - (1 << 32) if frame_value(k)[0] >> 31 else frame_value(k)[0],
                                                           frame_value(k)[1] - (1 << 32) if frame_value(k)[1] >> 31 else frame_value(k)[1]), record=True)
    lefts = [struct.unpack_from('<h', x, 4 * i)[0] & 0xFFFF for x in both.packets for i in range(len(x) // 4)]
    s0 = next((i for i, v in enumerate(lefts) if v), 0)
    seq = lefts[s0:]
    gaps = [k for k in range(1, len(seq)) if seq[k] != (seq[k - 1] + 1) & 0xFFFF]
    row('the recording has the pedal\'s own sound alone, not the playback', len(seq) > 60000 and not gaps, [len(seq), gaps[:3]])
    cost = both.p.run('hyperrig_extra_cost')
    both.request(both.hooks[pi], 0x01, 11, 0, 0, pi, 0, 0, 0)
    got, _ = play(both, 0.05, tone)
    row('setting 0 stops the playback: the blocks are left as they are', all(not any(l) for two, l, r in got) and both.answer()[6] == 0, both.answer())

    alone = Mic(build)
    alone.answer('UAC on')
    alone.functions()
    alone.configuration()
    pi = sorted(alone.hooks)[-1]
    alone.request(alone.hooks[pi], 0x01, 11, 1, 0, pi, 0, 0, 0)
    _, most = play(alone, 0.5, tone)
    ticks = round(most * CYCLES / TICK)
    counted = alone.p.run('hyperrig_extra_cost')
    row('the mix of a block takes no more ticks than the room for blocks counts while the computer plays, with the recording\'s as well',
        ticks <= counted and cost == counted + 400, {'ticks of the mix': ticks, 'instructions': most, 'counted': counted, 'with the recording': cost})


def link(build, row):
    """The trial, the descriptors, the requests, the packets, stopped and the room, on one pedal; where the other parts' rows go."""
    # Since 1.3.0: the memory at the pedal's start, and only for a start with USB audio turned on.
    bare = Mic(build, memory=False)
    row('a pedal started without USB audio says so (4), nothing streaming, nothing playing', bare.answer() == [4] + [0] * 9, bare.answer())
    plain = bare.functions()
    row('and its device has the serial port alone', plain[1:] == [0] * 7, plain)
    bare.answer('UAC on')
    for t in range(1, 25):
        bare.p.run('hyperrig_uac_turn', 10 * t)
    after = (bare.restarts, bare.answer(), bare.functions()[1:], bare.given)
    row('UAC on changes nothing there: no restart of the link, nothing offered, no memory asked for',
        after == (0, [4] + [0] * 9, [0] * 7, []), after)
    bare.no_heap = True
    refused = (bare.start(), bare.answer())
    row('a start that finds no memory for it goes on without: 0, and still 4', refused == (0, [4] + [0] * 9), refused)
    wished = Mic(build, wished=True)
    row('a start with USB audio turned on takes its memory once, in one piece of about 10 KB',
        len(wished.given) == 1 and 10000 <= wished.given[0] <= 11000 and wished.start() == 1 and len(wished.given) == 1, wished.given)
    listed = wished.functions()
    row('and the microphone is offered as the device starts, without a trial: UAC says waiting (1)',
        listed[1] == wished.p.where['hyperrig_uac_describe'] and listed[2:] == [0] * 6 and wished.answer() == [1] + [0] * 9 and wished.restarts == 0,
        (listed, wished.answer(), wished.restarts))
    m = Mic(build)
    row('UAC says off after its own Off, nothing streaming, nothing playing', m.answer() == [0] * 10, m.answer())
    plain = m.functions()
    row('off, the device has the serial port alone: nothing of the microphone in the list', plain[1:] == [0] * 7, plain)

    # the trial
    m.answer('UAC on')
    for t in range(1, 25):
        m.p.run('hyperrig_uac_turn', 10 * t)
    row('UAC on restarts the link once, after its answer has gone', m.restarts == 1, m.restarts)
    listed = m.functions()
    row('then the microphone is after the serial port', listed[1] == m.p.where['hyperrig_uac_describe'] and listed[2:] == [0] * 6, listed)
    m.byte(S_PRESENT, 1)
    m.byte(S_CONFIGURED, 1)
    m.cdc = 1
    for t in range(1, 60):
        m.p.run('hyperrig_uac_turn', 1000 + 1000 * t)
    row('with the editor back over the link, the trial ends and it stays on', m.answer()[0] == 2 and m.restarts == 1, [m.answer(), m.restarts])

    t2 = Mic(build)
    t2.answer('UAC on')
    for t in range(1, 25):
        t2.p.run('hyperrig_uac_turn', 10 * t)
    t2.functions()
    t2.byte(S_PRESENT, 1)
    for t in range(1, 50):
        t2.p.run('hyperrig_uac_turn', 1000 + 1000 * t)
    row('without the editor back within 45 s, the link is restarted without it and it is off', t2.restarts == 2 and t2.answer()[0] == 3
        and t2.functions()[1:] == [0] * 7, [t2.restarts, t2.answer()])

    # the descriptors, with MIDI and without
    with_midi = Mic(build)
    with_midi.p.say('MIDI on')
    with_midi.answer('UAC on')
    order = with_midi.functions()
    row('with MIDI on, the list is the serial port, MIDI, the microphone', order[2] == with_midi.p.where['hyperrig_uac_describe'] and order[1] not in (0, order[2])
        and order[3:] == [0] * 5, order)
    for mic, interfaces, name in ((m, 5, 'without MIDI'), (with_midi, 7, 'with MIDI')):
        mic.functions()
        whole = mic.configuration()
        parts, whole_ok = descriptors(whole)
        iad = [d for d in parts if d[1] == 11]
        ours = next((d for d in iad if d[4] == 1 and d[2] == interfaces - 3 and d[3] == 3), None)
        first = ours[2] if ours else None
        eps = [d[2] for d in parts if d[1] == 5]
        alts = [(d[2], d[3], d[4], d[6]) for d in parts if d[1] == 4 and d[2] in (first, (first or 0) + 1, (first or 0) + 2)]
        control = next((i for i, d in enumerate(parts) if d[1] == 4 and d[2] == first and d[5] == 1 and d[6] == 1), None)
        header = parts[control + 1] if control is not None else None
        fmt = next((d for d in parts if d[1] == 0x24 and d[2] == 2 and len(d) == 11), None)
        ep = next((d for d in parts if d[1] == 5 and d[2] == 0x83), None)
        out_ep = next((d for d in parts if d[1] == 5 and d[2] == 0x03), None)
        inside = parts[control + 1:next((i for i in range(control + 1, len(parts)) if parts[i][1] == 4), len(parts))] if control is not None else []
        terminals = [bytes(d[2:8]) for d in inside if d[1] == 0x24 and d[2] in (2, 3) and len(d) in (9, 12)]
        formats = [d for d in parts if d[1] == 0x24 and d[2] == 2 and len(d) == 11]
        good = (whole_ok and len(whole) <= 768 and whole[4] == interfaces and ours is not None
                and alts == [(first, 0, 0, 1), (first + 1, 0, 0, 2), (first + 1, 1, 1, 2), (first + 2, 0, 0, 2), (first + 2, 1, 1, 2)]
                and header is not None and header[5] | header[6] << 8 == 52 and list(header[7:10]) == [2, first + 1, first + 2]
                and terminals == [bytes([2, 1, 1, 2, 0, 2]), bytes([3, 2, 1, 1, 0, 1]), bytes([2, 3, 1, 1, 0, 2]), bytes([3, 4, 1, 3, 0, 3])]
                and len(formats) == 2 and formats[0] == formats[1]
                and out_ep is not None and out_ep[3] == 9 and out_ep[4] | out_ep[5] << 8 == 196 and out_ep[6] == 1
                and fmt is not None and list(fmt[3:8]) == [1, 2, 2, 16, 1] and fmt[8] | fmt[9] << 8 | fmt[10] << 16 == 48000
                and ep is not None and ep[3] == 5 and ep[4] | ep[5] << 8 == 200 and ep[6] == 1 and len(eps) == len(set(eps)))
        row(f'the whole configuration {name}: {interfaces} interfaces, USB Audio 1.0, a microphone and a speaker, two channels of 16 bits at 48 kHz, '
            'IN 3 isochronous and asynchronous, OUT 3 isochronous and adaptive, no endpoint twice', good, {'length': len(whole), 'interfaces': whole[4] if len(whole) > 4 else None, 'endpoints': [hex(e) for e in eps], 'alts': alts,
                                       'hex': whole.hex()})

    # the requests and the endpoint
    m.functions()
    m.configuration()
    stream_if, play_if = sorted(m.hooks)[-2:]
    hook = m.hooks[stream_if]
    phases, _ = m.request(hook, 0x01, 11, 1, 0, stream_if, 0, 0, 0)
    row('the streaming setting: acknowledged, endpoint 3 IN set up with its interrupt, made isochronous, switched on, a first packet sent',
        phases == [0] and m.configs and m.configs[-1][:3] == (0, 0x83, 1) and (3, 18, 0x60) in m.writes and 0x83 in m.handlers
        and not struct.unpack('<I', m.p.mem.read(CON0, 4))[0] & 1 << 22 and len(m.packets) == 1, [phases, m.configs, m.writes, list(m.handlers), len(m.packets)])
    _, data = m.request(hook, 0x81, 10, 0, 0, stream_if, 0, 1, 0)
    row('which setting: 1', data == [b'\x01'], data)
    bad, _ = m.request(hook, 0x01, 11, 2, 0, stream_if, 0, 0, 0)
    row('a setting that is not there is refused', bad == [3], bad)
    m.request(hook, 0x01, 11, 1, 0, stream_if, 0, 0, 0)

    # the packets
    m.packets.clear()
    packets, copy_steps = stream(m, 3.0, mono_every=7)
    frames = [[struct.unpack_from('<hh', x, 4 * i) for i in range(len(x) // 4)] for x in packets]
    sizes = [len(f) for f in frames]
    started = next((k for k, f in enumerate(frames) if any(any(v) for v in f)), None)
    flat = [v for f in frames[started:] for v in f] if started is not None else []
    lefts = [v[0] & 0xFFFF for v in flat]
    gaps = [k for k in range(1, len(lefts)) if lefts[k] != (lefts[k - 1] + 1) & 0xFFFF]
    first_k = None if not lefts else lefts[0]
    rights = []
    if lefts:
        base = next(k for k in range(0, 1 << 20) if k & 0xFFFF == first_k and (k // BLOCK) >= 0)
        for j, v in enumerate(flat):
            k = base + j
            mono = (k // BLOCK) % 7 == 6
            rights.append((v[1] & 0xFFFF) == (v[0] & 0xFFFF if mono else (3 * k + 7) & 0xFFFF))
    mean = sum(sizes[started:]) / max(len(sizes) - (started or 0), 1)
    row('48 or 49 frames a packet, after some of silence while two blocks are made', set(sizes) <= {48, 49} and started is not None and started < 16,
        [sorted(set(sizes)), started])
    row('48.077 frames a millisecond on the mean', abs(mean - 48.077) < 0.002, mean)
    row('every frame of the output once and in order', not gaps and len(lefts) > 140000, [len(lefts), gaps[:5]])
    row('every packet is made ready with the endpoint still isochronous and in (TXCSR 0x6001), not only the first',
        len(m.iso) > 1000 and all(m.iso), [len(m.iso), m.iso.count(False), hex(m.txcsr.get(3, 0))])
    row('both channels, and a block of one channel made two', rights and all(rights), rights.count(False))
    state = m.answer()
    row('UAC counts the packets (two firsts, of the two starts, and the rest), one start of the reading, the silent ones', state[1] == 1
        and state[2] == 2 + len(packets) and state[4] == 1 and state[5] == started + 2, [state, len(packets), started])

    row.append('drifting')

    # stopped
    m.request(hook, 0x01, 11, 0, 0, stream_if, 0, 0, 0)
    before = len(m.packets)
    m.p.where['__sent'] = m.handlers[0x83]
    m.p.run('__sent')
    m.p.run('hyperrig_uac_block')
    row('setting 0 stops it: no packet more, nothing copied', len(m.packets) == before and m.answer()[1] == 0, m.answer())

    row.extend(PLAYBACK)

    # the room
    ticks = round(copy_steps * CYCLES / TICK)
    m.request(hook, 0x01, 11, 1, 0, stream_if, 0, 0, 0)
    counted = m.p.run('hyperrig_extra_cost')
    m.request(hook, 0x01, 11, 0, 0, stream_if, 0, 0, 0)
    row('the copy of a block takes no more ticks than the room for blocks counts for it while it streams, and none when it does not',
        ticks <= 400 and counted == 400 and m.p.run('hyperrig_extra_cost') == 0, {'ticks of the copy': ticks, 'instructions': copy_steps, 'counted': counted})


def recording_drift(build, row):
    """The recording with the pedal's clock faster, then slower, than the computer's, on one pedal."""
    drifting = Mic(build)
    drifting.answer('UAC on')
    drifting.functions()
    drifting.configuration()
    rec_if = sorted(drifting.hooks)[-2]
    h = drifting.hooks[rec_if]
    drifting.request(h, 0x01, 11, 1, 0, rec_if, 0, 0, 0)
    for drift, name in ((0.002, 'faster'), (-0.002, 'slower')):
        drifting.packets.clear()
        got, _ = stream(drifting, 3.0, drift=drift, burst=True)
        fr = [[struct.unpack_from('<hh', x, 4 * i)[0] & 0xFFFF for i in range(len(x) // 4)] for x in got]
        s0 = next((k for k, f in enumerate(fr) if any(f)), 0)
        seq = [v for f in fr[s0:] for v in f]
        gaps = [k for k in range(1, len(seq)) if seq[k] != (seq[k - 1] + 1) & 0xFFFF]
        sz = sorted({len(f) for f in fr[s0 + 300:]})
        row(f'a pedal clock 0.2 % {name} than the computer\'s, blocks two at a time: a frame more or less now and then, every frame once',
            not gaps and set(sz) <= {47, 48, 49, 50} and len(sz) >= 3, [sz, gaps[:5], drifting.answer()])


# The parts apart from the link's, each with pedals of its own: its simulated seconds (the longest go first), what runs it, and with what.
PARTS = {
    'drifting': (6.0, recording_drift, ()),
    'playback': (3.0, playback, ()),
    'triangle 512': (1.0, triangles, (512, (), 'the controller\'s two places, in turn, the second 512 bytes on: every packet taken once and in order')),
    'triangle 256': (1.0, triangles, (256, (), 'the second place 256 bytes on')),
    'triangle 1024': (1.0, triangles, (1024, (1, 300, 301, 700), 'the second place 1,024 bytes on, the first packet in it and packets out of '
                                                                  'step: each taken from the place it came into')),
    'faster': (8.0, clock, (0.002, 'faster')),
    'slower': (8.0, clock, (-0.002, 'slower')),
    'mono': (1.0, mono_pedal, ()),
    'full': (0.3, full_scale, ()),
    'recording too': (2.0, recording_too, ()),
}
PLAYBACK = ['playback', 'triangle 512', 'triangle 256', 'triangle 1024', 'faster', 'slower', 'mono', 'full', 'recording too']


def part(job):
    name, build = job
    _, run, extra = PARTS[name]
    rows = Rows()
    run(build, rows, *extra)
    return list(rows)


def check(build):
    """The parts run at once, each in a process of its own; this process runs the link's part itself (and so reads what the others
    read). The rows come out in the order of the whole check."""
    names = sorted(PARTS, key=lambda n: -PARTS[n][0])
    with concurrent.futures.ProcessPoolExecutor(max_workers=min(len(names), os.cpu_count() or 1)) as pool:
        running = {n: pool.submit(part, (n, build)) for n in names}
        mine = Rows()
        link(build, mine)
        done = {n: f.result() for n, f in running.items()}
    rows = [r for item in mine for r in (done[item] if isinstance(item, str) else [item])]
    for r in rows:
        print('   ok  ' if r['held'] else '   FAIL', r['check'], '' if r['held'] else json.dumps(r['seen'], default=repr)[:900], flush=True)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('build', type=Path)
    args = parser.parse_args(argv)
    rows = check(args.build)
    held = all(r['held'] for r in rows)
    print(json.dumps({'kind': 'mini-uac-check', 'build': args.build.name, 'hardware_test': False, 'held': held, 'checks': len(rows)}))
    return 0 if held else 1


if __name__ == '__main__':
    raise SystemExit(main())
