"""A recording of the pedal's output, looked at around the moments of a change: how long it is silent, to the sample, and the
shape of the way into the silence and out of it. For the recordings of tools/measure/record_usb.py (the pedal as a USB sound
card gives the blocks its output stage wrote, the gate and every fade applied, at the pedal's own rate of 48,077 samples a
second, which the computer calls 48,000) and for any other WAV file of 16 bits.

The measures, for one moment (a mark, in samples) and the stretch after it:
    silence    the runs of samples that are exactly quiet (not above `floor` on any channel) for at least `least` samples:
               the output gate's zeros. The longest one, and all of them added.
    dip        the stretch in which the level over a short window is under a quarter of the level before the mark
               (12 dB down): what a listener would call the gap, fades included.
    departs    the stretch in which that level is 3 dB or more away from the level before, up or down: a chain that
               plays on with something missing.
    fade       how many samples the level takes on the way into the longest silence and out of it (from nine tenths to
               one tenth of the level, stretched to the whole way): about 128 for the gate's block of fade, a few for a cut.
    step       the largest jump between two samples at each edge of the silence, as a part of the level before: a click.

It needs numpy. Offline: samples in, numbers out; what is measured is the file, and saying which pedal and which change
made it is the run's business."""
from __future__ import annotations

import wave

import numpy as np

RATE = 48077                                # the pedal's samples in a second, whatever the file's header says


def read_wav(path):
    """(the rate the header says, the samples as int16, one row a frame)."""
    with wave.open(str(path), 'rb') as f:
        if f.getsampwidth() != 2:
            raise ValueError('a recording of 16 bits is expected')
        data = np.frombuffer(f.readframes(f.getnframes()), dtype='<i2').reshape(-1, f.getnchannels())
        return f.getframerate(), data


def write_wav(path, rate, data):
    data = np.asarray(data, dtype='<i2')
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(1 if data.ndim == 1 else data.shape[1])
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(data.tobytes())


def loudest(data):
    """One row of the largest magnitude of the channels."""
    data = np.asarray(data)
    return np.abs(data.astype(np.int32)) if data.ndim == 1 else np.abs(data.astype(np.int32)).max(axis=1)


def silences(level, floor=2, least=64):
    """[(start, length)] of the runs of at least `least` samples that are not above `floor`."""
    quiet = np.concatenate(([0], (level <= floor).astype(np.int8), [0]))
    edges = np.flatnonzero(np.diff(quiet))
    return [(int(a), int(b - a)) for a, b in zip(edges[::2], edges[1::2]) if b - a >= least]


def short_level(level, window):
    """The largest magnitude in each window of samples ending at a sample: the level as an ear follows it."""
    if len(level) < window:
        return np.zeros(0, dtype=level.dtype)
    return np.lib.stride_tricks.sliding_window_view(level, window).max(axis=1)


def stretch(mask):
    """(first, last) of the True values of a mask, or None."""
    found = np.flatnonzero(mask)
    return (int(found[0]), int(found[-1])) if len(found) else None


def way(level, edge, into, reference, reach=1024):
    """The samples the level takes between nine tenths and one tenth of `reference` next to the edge of a silence, stretched to
    the whole way (by 1.25). into: the way down before the silence starts at `edge`; else the way up after it ends there.
    None when the level never gets to nine tenths within reach."""
    if reference <= 0:
        return None
    part = level[max(0, edge - reach):edge][::-1] if into else level[edge:edge + reach]
    if not len(part):
        return None
    # the envelope: the largest magnitude seen so far, going away from the silence, so that the wave's own zero crossings do not count
    rising = np.maximum.accumulate(part)
    low, high = np.flatnonzero(rising >= 0.1 * reference), np.flatnonzero(rising >= 0.9 * reference)
    if not len(low) or not len(high):
        return None
    return round(float(high[0] - low[0]) * 1.25, 1)


def look(data, mark, *, before=0.25, after=1.5, rate=RATE, floor=2, least=64, window=None):
    """The measures of the module's head for the change at `mark` (a sample of the recording). before, after: the seconds looked
    at on each side. Times are from the mark, in samples of the pedal and in milliseconds at the pedal's rate."""
    level = loudest(data)
    a, b = max(0, int(mark - before * rate)), min(len(level), int(mark + after * rate))
    if b - a < 16 or mark <= a:
        return None
    window = window or 2 * 110                           # two periods of the measuring tone (437 Hz)
    ms = lambda samples: round(samples * 1000 / rate, 3)
    lead = level[a:mark]
    reference = float(np.percentile(short_level(lead, min(window, len(lead))), 50)) if len(lead) else 0.0
    part = level[mark:b]
    runs = silences(part, floor, least)
    longest = max(runs, key=lambda r: r[1]) if runs else None
    out = {'level_before': round(reference, 1),
           'level_before_dbfs': round(20 * float(np.log10(max(reference, 1) / 32768)), 1),
           'silences': [{'at': s, 'at_ms': ms(s), 'samples': n, 'ms': ms(n)} for s, n in runs],
           'silent_samples': sum(n for _, n in runs), 'silent_ms': ms(sum(n for _, n in runs)),
           'longest_silence': {'at': longest[0], 'at_ms': ms(longest[0]), 'samples': longest[1], 'ms': ms(longest[1])} if longest else None}
    short = short_level(level[max(0, mark - window + 1):b], window)        # short[i]: the level over the window that ends at mark + i
    if reference > 0 and len(short):
        down, away = stretch(short < reference / 4), stretch((short < reference / 1.4125) | (short > reference * 1.4125))
        out['dip'] = {'from_ms': ms(down[0] - window + 1), 'to_ms': ms(down[1]), 'ms': ms(down[1] - down[0] + window)} if down else None
        out['departs'] = {'from_ms': ms(max(away[0] - window + 1, 0)), 'to_ms': ms(away[1]), 'ms': ms(away[1] - max(away[0] - window + 1, 0))} if away else None
        tail = short[-min(len(short), window * 4):]
        out['level_after'] = round(float(np.percentile(tail, 50)), 1)
        out['level_after_db'] = round(20 * float(np.log10(max(out['level_after'], 1) / reference)), 1)
    if longest and reference > 0:
        start, end = mark + longest[0], mark + longest[0] + longest[1]
        signed = np.asarray(data).astype(np.int32)
        signed = signed if signed.ndim == 1 else signed[:, 0]
        jump = lambda at: round(float(np.abs(np.diff(signed[max(0, at - 3):at + 3])).max()) / reference, 3) if at + 3 <= len(signed) else None
        out['fade_out_samples'] = way(level, start, True, reference)
        out['fade_in_samples'] = way(level, end, False, reference)
        out['step_into'], out['step_out_of'] = jump(start), jump(end)
    return out


def tone(samples, hz=437.06, level=8192, rate=RATE, channels=2):
    """A steady tone as int16, for the tests and for trying the analysis."""
    wave_ = np.round(level * np.sin(2 * np.pi * hz * np.arange(samples) / rate)).astype('<i2')
    return wave_ if channels == 1 else np.repeat(wave_[:, None], channels, axis=1)


def gate(data, start, closed, fade=128):
    """The same samples with the output gate closed at `start`: `fade` samples down, `closed` samples of zeros, `fade` up."""
    out = np.array(data, dtype=np.float64)
    ramp = np.arange(fade, 0, -1) / fade if fade else np.zeros(0)
    shape = (lambda r: r if out.ndim == 1 else r[:, None])
    out[start:start + fade] *= shape(ramp)
    out[start + fade:start + fade + closed] = 0
    out[start + fade + closed:start + 2 * fade + closed] *= shape(ramp[::-1])
    return np.round(out).astype('<i2')
