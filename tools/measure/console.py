"""The console of a HyperRig pedal for the measuring runs (tools/measure/m0_presets.py to m8_session.py).

One line goes out and the answer's lines come back; each of them is written to a log with its time. Only words of an
allow-list are sent: a run says, when it opens the console, which kinds it needs beside the reading words, and a word of
another kind is refused here, before anything reaches the pedal.

    reads            always: HRID, PLIST, CLIST, ILIST, PSTAT, SNAPS, FXS, FXT, STAT, EVT, MEM, CLKSTATE, LIFE, CRASH,
                     LIM, INJ, SNAPCAP and PING, each alone on its line (what changes nothing)
    plays            always: PLOAD, SNAP, SNAPCAP, CLOAD, ILOAD (what plays changes; nothing is stored)
    probe            always: the PROBE words of a probe build that only count and report
    sound=True       INJBEGIN, INJB, INJ (a tone in place of the input) and PROBE LAT (pulses): they are heard
    save_slots=...   PSAVE, SNAPSAVE and PDEL, only for these preset slots; never 0, 1, 3, 4, 5, 30 or 31. SNAPSAVE stores
                     into the preset that is loaded, so the pedal is asked which that is (PLIST) right before it
    capture_slots=   CSAVE, only for these slots of the capture library
    ir_slots=        ISAVE, only for these slots of the cab library
    settings=True    GSAVE
    edit=True        FXP, FXE, FXA, FXR, FXIR: the chain that plays, in the pedal's memory only

No run changes the processor's speed, restarts the pedal or turns a feature on or off: those words are not on the list.
A run at another speed is the same script after the speed was changed by other means; each summary says the speed.

The port is opened with pyserial, which is imported only then; `DryLink` and tools/measure/fake.py stand in for it in a
dry run and in the tests. Opening a port and sending these words is the measuring session's own act: nothing in this
module is a hardware test by itself.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

NEVER_SAVED = frozenset({0, 1, 3, 4, 5, 30, 31})     # 1A and 1B, bank 2 (the pedal's own presets), HyperRig's record and its pair
# the reading words the runs send, each without anything after it: with something after it a word of these may store or switch
READS = frozenset('PING HRID PLIST PSTAT CLIST ILIST SNAPS SNAPCAP FXS FXT STAT EVT MEM CLKSTATE LIFE CRASH LIM INJ'.split())
ENDS = {'PLIST': 'PLIST end', 'CLIST': 'CLIST end', 'ILIST': 'ILIST end', 'FXT': 'FXT end', 'EVT': 'EVT end',
        'FXS': 'FXS peak=', 'PROBE GAP DUMP': 'GAP end', 'PROBE GAP': 'GAP unit=',
        'PROBE GAP STOP': 'GAP unit=', 'PROBE GAP ARM': 'GAP armed', 'PROBE IRQ': 'IRQ most=', 'PROBE RING': 'RING und=',
        'PROBE MUSIC': 'MUSIC more'}
NAME = r'[^\x00-\x1f\x7f]{1,23}'
PROBE = re.compile(r'PROBE (?:GAP(?: ARM| STOP| DUMP \d{1,3})?|IRQ(?: CLEAR)?|FLASH(?: CLEAR)?|RING(?: CLEAR)?|MUSIC(?: CLEAR)?|WORKER|POOL)$')


class Refused(Exception):
    """A word that this run may not send."""


def kind_of(text, *, sound=False, save_slots=(), capture_slots=(), ir_slots=(), settings=False, edit=False, current=None):
    """The kind of a console line when it may be sent with these leaves; Refused, with the reason, when not.
    current: the preset that is loaded as far as this session knows, for SNAPSAVE (which stores into it)."""
    if not isinstance(text, str) or text != text.strip() or not text or re.search(r'[\r\n\0]', text) or len(text.encode('utf-8')) > 190:
        raise Refused(f'not a console line: {text!r}')
    word = text.split(' ')[0]
    slots = frozenset(save_slots) - NEVER_SAVED
    if text in READS or re.fullmatch(r'EVT \d{1,3}', text):
        return 'read'
    if re.fullmatch(r'PLOAD (?:[0-9]|[12][0-9])', text) or re.fullmatch(r'SNAP [0-7]', text) or \
            re.fullmatch(r'SNAPCAP [0-7] (?:-1|[0-9]|1[0-4])', text) or re.fullmatch(r'CLOAD (?:[0-9]|1[0-4])', text) or \
            re.fullmatch(r'ILOAD [0-7]', text):
        return 'play'
    if PROBE.match(text):
        return 'probe'
    if re.fullmatch(r'PROBE LAT(?: INT)?(?: (?:[1-9]|[12][0-9]|3[0-2]))?', text) or re.fullmatch(r'INJBEGIN [1-9]\d{0,4}', text) or \
            re.fullmatch(r'INJB (?:0|[1-9]\d{0,5}) (?:[0-9a-f]{2}){1,90}', text) or re.fullmatch(r'INJ (?:on|off|free)', text):
        if not sound:
            raise Refused(f'{word} is heard: this run was not given the leave to make sound')
        return 'sound'
    m = re.fullmatch(rf'PSAVE (\d{{1,2}}) {NAME}', text) or re.fullmatch(r'PDEL (\d{1,2})', text)
    if m:
        slot = int(m.group(1))
        if slot in NEVER_SAVED:
            raise Refused(f'{word} {slot}: that slot is never written by a measuring run')
        if slot not in slots:
            raise Refused(f'{word} {slot}: not one of the slots this run was given ({sorted(slots) or "none"})')
        return 'save'
    if re.fullmatch(r'SNAPSAVE [0-7]', text):
        if current not in slots:
            raise Refused(f'SNAPSAVE stores into the preset that is loaded ({current}), which is not one of the slots this run was given')
        return 'save'
    m = re.fullmatch(rf'CSAVE (\d{{1,2}}) {NAME}', text)
    if m:
        if int(m.group(1)) not in frozenset(capture_slots) or int(m.group(1)) > 14:
            raise Refused(f'CSAVE {m.group(1)}: not a capture slot this run was given')
        return 'save'
    m = re.fullmatch(rf'ISAVE ([0-7]) {NAME}', text)
    if m:
        if int(m.group(1)) not in frozenset(ir_slots):
            raise Refused(f'ISAVE {m.group(1)}: not a cab slot this run was given')
        return 'save'
    if text == 'GSAVE':
        if not settings:
            raise Refused('GSAVE: this run was not given the leave to store the settings')
        return 'save'
    if re.fullmatch(r'FXP (?:0|[1-9]|1[0-5]) [0-6] -?(?:0|[1-9]\d{0,4})', text) or re.fullmatch(r'FXE (?:0|[1-9]|1[0-5]) [01]', text) or \
            re.fullmatch(r'FXA [PQ] 99 [a-z0-9_]{1,16}', text) or re.fullmatch(r'FXR (?:0|[1-9]|1[0-5])', text) or \
            re.fullmatch(r'FXIR (?:0|[1-9]|1[0-5]) (?:-1|[0-7])', text):
        if not edit:
            raise Refused(f'{word} changes the chain that plays: this run was not given that leave')
        return 'edit'
    raise Refused(f'{text!r} is not a word of the measuring runs')


class SerialLink:
    """The pedal's serial port over USB."""

    def __init__(self, port):
        import serial                                    # pyserial; only a run that opens a port needs it
        self.port = serial.Serial(port, 115200, timeout=0.02, write_timeout=2)
        self.left = b''
        # The pedal's console passes over the first line after the port is opened (seen on a pedal: HRID sent first got no answer):
        # an empty line first, and what it brings is not an answer to anything.
        time.sleep(0.3)
        self.port.write(bytes([10]))                     # a line end
        self.port.flush()
        time.sleep(0.4)
        self.port.reset_input_buffer()

    def write(self, text):
        self.port.write(text.encode('utf-8') + b'\n')
        self.port.flush()

    def lines(self):
        """The whole lines that came since the last call."""
        self.left += self.port.read(4096)
        *whole, self.left = self.left.split(b'\n')
        return [line.decode('utf-8', 'replace').rstrip('\r') for line in whole]

    def close(self):
        self.port.close()


class DryLink:
    """No port: what a simulated pedal (tools/measure/fake.py) answers, at once."""

    def __init__(self, pedal):
        self.pedal, self.waiting = pedal, []

    def write(self, text):
        self.waiting += self.pedal.answer(text)

    def lines(self):
        out, self.waiting = self.waiting, []
        return out

    def close(self):
        pass


class Console:
    """The allow-list, the framing of an answer, and the log."""

    def __init__(self, link, log, *, sound=False, save_slots=(), capture_slots=(), ir_slots=(), settings=False, edit=False,
                 quiet=0.15, clock_now=time.monotonic, wait=time.sleep, echo=None):
        self.link, self.leaves = link, dict(sound=sound, save_slots=tuple(save_slots), capture_slots=tuple(capture_slots),
                                            ir_slots=tuple(ir_slots), settings=settings, edit=edit)
        self.quiet, self.now, self.wait, self.echo = quiet, clock_now, wait, echo
        self.current, self.sent, self.started = None, [], clock_now()
        self.log = Path(log).open('a', encoding='utf-8', newline='\n') if log else None

    def note(self, text):
        """A line of the run's own in the log."""
        self._log('---', text)

    def _log(self, mark, text):
        if self.log:
            self.log.write(f'{(self.now() - self.started) * 1000:10.1f} {mark} {text}\n')
            self.log.flush()

    def ask(self, text, timeout=8.0, end=None):
        """One line; the lines of the answer. The answer is over at the line that ends this word's answer when one is known,
        at a line ERR, or when a line came and nothing followed for a moment. Lines the pedal says by itself (@...) are left out."""
        if text.split(' ')[0] == 'SNAPSAVE':              # it stores into the preset that is loaded: the pedal says which that is, now
            self.current = None                           # (a footswitch or MIDI may have loaded another since this session's last word)
            self.ask('PLIST')
        kind_of(text, current=self.current, **self.leaves)
        end = end if end is not None else ENDS.get(text) or ENDS.get(' '.join(text.split(' ')[:3])) or \
            ENDS.get(' '.join(text.split(' ')[:2])) or ENDS.get(text.split(' ')[0] if ' ' not in text else '')
        self.link.lines()                                 # what came before is not this word's answer
        self.sent.append(text)
        self._log('>>>', text)
        if self.echo:
            self.echo(text)
        self.link.write(text)
        got, since, limit = [], None, self.now() + timeout
        while self.now() < limit:
            fresh = [line for line in self.link.lines() if line.strip() and not line.startswith('@')]
            for line in fresh:
                self._log('<<<', line)
            got += fresh
            if fresh:
                since = self.now()
                if any(line.startswith('ERR') or (end and line.startswith(end)) for line in fresh):
                    break
            elif since is not None and self.now() - since >= (self.quiet * 10 if end else self.quiet):
                break                                     # a list whose last line is known may pause between two lines (PLIST did, 190 ms)
            else:
                self.wait(0.005)
        self._learn(text, got)
        return got

    def _learn(self, text, got):
        first = got[0] if got else ''
        m = re.match(r'PLOAD ok (\d+) ', first) or re.match(r'PSAVE ok (\d+) ', first)
        if m and text.split(' ')[0] in ('PLOAD', 'PSAVE'):
            self.current = int(m.group(1))
        elif text == 'PLIST' and got:
            m = re.match(r'PLIST end current=(-?\d+)', got[-1])
            if m:
                self.current = int(m.group(1))
        elif text.split(' ')[0] in ('PLOAD', 'PDEL'):
            self.current = None                           # refused, or the loaded one was removed: not known any more

    def close(self):
        self.link.close()
        if self.log:
            self.log.close()


def write_json(path, data):
    Path(path).write_bytes((json.dumps(data, indent=2, sort_keys=True) + '\n').encode('utf-8'))
