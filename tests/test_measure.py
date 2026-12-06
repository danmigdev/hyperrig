"""tools/measure: the measuring runs' console with its allow-list, the parsers of the pedal's answers, the block trace, the
analysis of a recording and the preset maker, on made-up data and a pedal made of text. Offline: no port, no sound device."""
import contextlib
import io
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/measure'))

import analyze_recording  # noqa: E402
import answers  # noqa: E402
import console as link  # noqa: E402
import m0_presets  # noqa: E402
import m1_words  # noqa: E402
import m2_record  # noqa: E402
import m3_swap  # noqa: E402
import m4_traces  # noqa: E402
import m5_saves  # noqa: E402
import m6_music  # noqa: E402
import m7_latency  # noqa: E402
import m8_session  # noqa: E402
import runs  # noqa: E402
import sound  # noqa: E402
import tone  # noqa: E402
import trace  # noqa: E402
from fake import FakePedal  # noqa: E402


def quiet(function, *args):
    """A script's main with what it prints kept; (its exit code, the text)."""
    text = io.StringIO()
    with contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
        try:
            code = function(*args)
        except SystemExit as stop:
            code = stop.code
    return code, text.getvalue()


class AllowList(unittest.TestCase):
    def test_reading_and_playing_words_need_no_leave(self):
        for text in ('PLIST', 'FXS', 'STAT', 'EVT', 'EVT 12', 'PSTAT', 'CLKSTATE', 'SNAPCAP'):
            self.assertEqual(link.kind_of(text), 'read', text)
        for text in ('PLOAD 3', 'PLOAD 28', 'SNAP 7', 'SNAPCAP 3 0', 'SNAPCAP 3 -1', 'CLOAD 14', 'ILOAD 7'):
            self.assertEqual(link.kind_of(text), 'play', text)
        for text in ('PROBE GAP', 'PROBE GAP ARM', 'PROBE GAP STOP', 'PROBE GAP DUMP 384', 'PROBE IRQ CLEAR', 'PROBE FLASH', 'PROBE RING CLEAR', 'PROBE MUSIC CLEAR'):
            self.assertEqual(link.kind_of(text), 'probe', text)

    def test_what_is_not_on_the_list_is_refused(self):
        for text in ('PNEW', 'PDEL 3', 'CDEL 2', 'IDEL 1', 'GSAVE', 'PSAVE 24 X', 'SNAPSAVE 1', 'CSAVE 9 x', 'ISAVE 3 x', 'PNAME 3 x', 'FXR 2', 'FXP 4 1 45',
                     'PROBE RESTART', 'PROBE CRAM FILL', 'PROBE LAT', 'INJ on', 'CLKTEST 15', 'CLKTEST 10', 'CLKSTATE RESET', 'STAGE', 'HRFEAT 1', 'UAC on', 'BLE forget',
                     'PLOAD 30', 'PLOAD 31', 'TUNE', 'UAC', 'HRFEAT', 'MODEL', 'SNAPNAME', 'LIM 1 -10 100', 'MEM 1', 'PLOAD 3\nPSAVE 3 x', 'PLOAD 3 ', ' PLOAD 3', '', 'ILOAD 8', 'CLOAD 15', 'AUDIO OFF', 'LDBEGIN 100'):
            with self.assertRaises(link.Refused, msg=text):
                link.kind_of(text)

    def test_saves_only_to_the_slots_given_and_never_to_the_pedals_own(self):
        self.assertEqual(link.kind_of('PSAVE 24 X1 KNOBS', save_slots=[24, 25]), 'save')
        self.assertEqual(link.kind_of('PDEL 25', save_slots=[24, 25]), 'save')
        with self.assertRaises(link.Refused):
            link.kind_of('PSAVE 26 X3 CAB', save_slots=[24, 25])
        for slot in (0, 1, 3, 4, 5, 30, 31):                     # 1A and 1B, bank 2, HyperRig's record and its pair: even when asked for
            for word in (f'PSAVE {slot} x', f'PDEL {slot}'):
                with self.assertRaises(link.Refused, msg=word):
                    link.kind_of(word, save_slots=range(32))
        self.assertEqual(link.kind_of('SNAPSAVE 2', save_slots=[28], current=28), 'save')
        for current in (None, 3, 27):                            # a scene is stored into the preset that is loaded
            with self.assertRaises(link.Refused):
                link.kind_of('SNAPSAVE 2', save_slots=[28], current=current)
        self.assertEqual(link.kind_of('CSAVE 14 M5 CAPTURE', capture_slots=[14]), 'save')
        self.assertEqual(link.kind_of('ISAVE 6 M5 CAB', ir_slots=[6]), 'save')
        for word, leaves in (('CSAVE 13 x', {'capture_slots': [14]}), ('ISAVE 5 x', {'ir_slots': [6]}), ('GSAVE', {'save_slots': [24]})):
            with self.assertRaises(link.Refused, msg=word):
                link.kind_of(word, **leaves)
        self.assertEqual(link.kind_of('GSAVE', settings=True), 'save')

    def test_sound_and_the_chain_each_need_their_leave_and_the_clock_has_none(self):
        for text in ('INJBEGIN 440', 'INJB 0 00ff', 'INJ on', 'INJ off', 'INJ free', 'PROBE LAT', 'PROBE LAT 4', 'PROBE LAT INT', 'PROBE LAT INT 16'):
            self.assertEqual(link.kind_of(text, sound=True), 'sound', text)
            with self.assertRaises(link.Refused, msg=text):
                link.kind_of(text, edit=True, settings=True, save_slots=[24])
        for text in ('FXP 4 1 45', 'FXE 5 0', 'FXA Q 99 spring', 'FXR 3', 'FXIR 2 -1', 'FXIR 2 7'):
            self.assertEqual(link.kind_of(text, edit=True), 'edit', text)
        for text in ('CLKSTATE RESET', 'CLKTEST 15', 'CLKTEST 30'):
            with self.assertRaises(link.Refused, msg=text):
                link.kind_of(text, sound=True, edit=True, settings=True, save_slots=range(32), capture_slots=range(15), ir_slots=range(8))


class Scripted:
    """A link that gives the lines of each read as they were scripted."""

    def __init__(self, reads):
        self.reads, self.wrote = list(reads), []

    def write(self, text):
        self.wrote.append(text)

    def lines(self):
        return self.reads.pop(0) if self.wrote and self.reads else []

    def close(self):
        pass


class Framing(unittest.TestCase):
    def console(self, reads, **leaves):
        clock = iter(range(10 ** 6))
        self.log = log = tempfile.NamedTemporaryFile('r', suffix='.log', delete=False)
        self.addCleanup(lambda: (log.close(), Path(log.name).unlink()))
        self.link = Scripted(reads)
        return link.Console(self.link, self.log.name, quiet=0.15, clock_now=lambda: next(clock) * 0.05, wait=lambda s: None, **leaves)

    def test_an_answer_ends_at_its_last_line_or_when_nothing_follows(self):
        c = self.console([[], ["PRE 3 6 2 1 'CLEAN AMB' t=p8,p9 s=3"], ['@L 1 2 3', 'PLIST end current=3'], ['late']])
        self.assertEqual(c.ask('PLIST'), ["PRE 3 6 2 1 'CLEAN AMB' t=p8,p9 s=3", 'PLIST end current=3'])
        self.assertEqual(c.current, 3)
        # A list whose last line is known may pause between two lines for longer than the quiet that ends other answers (a pedal's
        # PLIST did, 190 ms before the line of slot 30): the answer goes on to its last line.
        c = self.console([[], ["PRE 5 6 4 2 'CRNCH RHYTM' t=p1 s=3"], [], [], [], [], ["PRE 30 82 83 49 'HyperRig' t=p0 s=0", 'PLIST end current=5'], ['late']])
        self.assertEqual(c.ask('PLIST'), ["PRE 5 6 4 2 'CRNCH RHYTM' t=p1 s=3", "PRE 30 82 83 49 'HyperRig' t=p0 s=0", 'PLIST end current=5'])
        self.assertEqual(c.current, 5)
        c = self.console([['STG win=1 blk=5/6'], ['W espera_c0=1 max=2 split=0'], [], [], [], [], ['never read']])
        self.assertEqual(c.ask('STAT'), ['STG win=1 blk=5/6', 'W espera_c0=1 max=2 split=0'])
        c = self.console([['ERR PLOAD empty or invalid slot'], ['more']])
        self.assertEqual(c.ask('PLOAD 9'), ['ERR PLOAD empty or invalid slot'])
        self.assertIsNone(c.current)

    def test_a_refused_word_never_reaches_the_link_and_the_log_has_every_line(self):
        c = self.console([["PLOAD ok 24 'X1 KNOBS' missing=0 capture=2 ir=1 ms=3"]], save_slots=[24])
        with self.assertRaises(link.Refused):
            c.ask('PSAVE 3 CLEAN AMB')
        self.assertEqual(self.link.wrote, [])
        c.ask('PLOAD 24')
        with self.assertRaises(link.Refused):                    # slot 28 was not given
            c.ask('PSAVE 28 XS SCENES')
        c.close()
        log = Path(self.log.name).read_text(encoding='utf-8').splitlines()
        self.assertEqual([line.split()[1] for line in log], ['>>>', '<<<'])
        self.assertIn('PLOAD 24', log[0])
        self.assertIn("PLOAD ok 24 'X1 KNOBS'", log[1])


class Answers(unittest.TestCase):
    def test_the_loads(self):
        self.assertEqual(answers.pload(["PLOAD ok 3 'CLEAN AMB' missing=0 capture=2 ir=1 ms=521"]),
                         {'slot': 3, 'name': 'CLEAN AMB', 'missing': 0, 'capture': 2, 'ir': 1, 'ms': 521, 'notes': ''})
        self.assertEqual(answers.pload(["PLOAD ok 4 'A 'B'' missing=1 capture=3 ir=-1 ms=210 stereo=mono"])['notes'], 'stereo=mono')
        self.assertIsNone(answers.pload(['ERR PLOAD empty or invalid slot']))
        self.assertEqual(answers.snap(['SNAP ok 3 missing=0 ms=148']), {'scene': 3, 'missing': 0, 'ms': 148, 'notes': ''})
        self.assertEqual(answers.cload(['CLOAD ok 0 audio=2']), {'slot': 0, 'audio': 2})
        self.assertEqual(answers.iload(['ILOAD ok 2']), {'slot': 2})
        self.assertEqual(answers.psave(["PSAVE ok 24 'X1 KNOBS' 6 blocks capture=2 ir=1"]), {'slot': 24, 'name': 'X1 KNOBS', 'blocks': 6, 'capture': 2, 'ir': 1})
        self.assertEqual(answers.snapsave(['SNAPSAVE ok 4 preset=28']), {'scene': 4, 'preset': 28})
        self.assertEqual(answers.snapcap(['SNAPCAP -1 -1 -1 0 -1 -1 -1 -1 preset=2']), {'of': [-1, -1, -1, 0, -1, -1, -1, -1], 'preset': 2})
        self.assertEqual(answers.hrid(['HRID 1 1.3.0-dev.6 e2dde652cd9ba0b3 banks=3']), {'version': '1.3.0-dev.6', 'build_id': 'e2dde652cd9ba0b3'})

    def test_the_lists(self):
        got = answers.plist(["PRE 1 1 1 -1 'Preset 1B' t=q2 s=1 amp=0", "PRE 3 6 2 1 'CLEAN AMB' t=p8,p9,q7,q15,q5,q46 s=3", 'PLIST end current=3'])
        self.assertEqual(got['current'], 3)
        self.assertEqual(got['presets'][3], {'blocks': 6, 'capture': 2, 'ir': 1, 'name': 'CLEAN AMB', 'types': ['p8', 'p9', 'q7', 'q15', 'q5', 'q46'],
                                             'scenes': 3, 'notes': ''})
        self.assertEqual(got['presets'][1]['notes'], 'amp=0')
        self.assertIsNone(answers.plist(["PRE 3 6 2 1 'CLEAN AMB' t=p8 s=3"]))
        caps = answers.library(["CAP 2 4892 'Victory MKX Clean' trim=0.0", "CAP 3 4892 'Marshall 1959BJA SUPER' trim=-11.5", 'CLIST end current=2 slots=15'], 'CLIST')
        self.assertEqual((caps['current'], caps['places'], caps['slots'][3]), (2, 15, {'bytes': 4892, 'name': 'Marshall 1959BJA SUPER', 'notes': 'trim=-11.5'}))
        irs = answers.library(["IRS 1 8090 'ML_JAZZ_120' fs=48", 'ILIST end current=1 slots=8'], 'ILIST')
        self.assertEqual(irs['slots'], {1: {'bytes': 8090, 'name': 'ML_JAZZ_120', 'notes': 'fs=48'}})
        types = answers.fxt(FakePedal().answer('FXT'))
        self.assertEqual((types['delay']['id'], types['delay']['mem'], types['delay']['params'][1]), (5, 34864, {'name': 'realim_pct', 'min': 0, 'max': 95, 'default': 35}))
        self.assertEqual(types['ir']['params'][2]['name'], 'ir_slot')

    def test_the_chain_and_the_counters(self):
        lines = ['FX P0 id=0 comp on=1 p=-24,40,8,0,0,0,0 ticks=825 l=0 g=-1 fu=0 mem=0', 'FX Q1 id=4 delay on=0 p=350,35,30,30,0,0,0 ticks=1940 l=0 g=-1 fu=0 mem=34864',
                 'FXS amp=1 on=1', 'FXS cpu=6570/24130 ticks (27%) mem_fx=65360 B',
                 'FXS lockq=0 locks=12 spinfull=1 spinmax_us=2443 heavy=5 hspinfull=0 hspinmax_us=900 hsettle=4', 'FXS peak=4406 ticks skipped=0']
        got = answers.fxs(lines)
        self.assertEqual(got['blocks'][1], {'section': 'Q', 'place': 1, 'id': 4, 'type': 'delay', 'on': 0, 'p': [350, 35, 30, 30, 0, 0, 0], 'ticks': 1940, 'lane': 0, 'mem': 34864})
        self.assertEqual((got['cpu'], got['mem_fx']), ((6570, 24130), 65360))
        self.assertEqual(answers.counters(lines), {'lockq': 0, 'locks': 12, 'spinfull': 1, 'spinmax_us': 2443, 'heavy': 5, 'hspinfull': 0, 'hspinmax_us': 900, 'hsettle': 4})
        stat = answers.stat(['AUD mode=2 in=812 out=812 blk=406 ovr=1 und=64 full=0 pk_in=1 pk_out=2 iis=0/0 err=0',
                             'STG win=793 in=2433/5878 pre=975/2663 eng=129907/134236 post=5789/10698 out=828/1322 blk=139976/144893 lat=412/2380 isr=1498/3163',
                             'W espera_c0=313 max=4524 split=0'])
        self.assertEqual((stat['AUD']['und'], stat['AUD']['ovr'], stat['STG']['blk'], stat['STG']['lat'], stat['W']['max']), (64, 1, (139976, 144893), (412, 2380), 4524))
        self.assertEqual(answers.pstat(['PSTAT live=16 erased=2 garbage=0 old=0 bad=0 seq=81 bg=3 sync=1 glb=18/30 fw=1/16'])['glb'], (18, 30))

    def test_the_event_log(self):
        erase, program = 2 << 24 | 0xC3000, 1 << 24 | 0xC1000
        events = answers.evt([f'EV 7 1200 flash {program} 231000', f'EV 8 1640 flash {erase} 46120', f'EV 9 2000 pload {(7400 << 8) | 25} {(128 << 16) | 212}',
                              'EV 10 2100 late 5 6', 'EVT end 10 4 0 0'])
        self.assertEqual(len(events), 4)
        self.assertEqual(answers.flash_events(events), [{'seq': 7, 'ms': 1200, 'kind': 'program', 'address': 0xC1000, 'us': 231000},
                                                        {'seq': 8, 'ms': 1640, 'kind': 'erase', 'address': 0xC3000, 'us': 46120}])
        self.assertEqual(answers.pload_events(events), [{'seq': 9, 'ms': 2000, 'slot': 25, 'preflight_us': 7400, 'apply_ms': 212, 'underrun_frames': 128}])
        self.assertIsNone(answers.evt(['EV 7 1200 flash 1 2']))          # the end line did not come

    def test_the_probe_words(self):
        irq = answers.irq(['IRQ n=115 le125=108 le2=3 le4=2 le8=0 le16=0 le32=1 more=1', 'IRQ most=3514240 at=7109 half=87856 mhz=396'])
        self.assertEqual((irq['most_periods'], irq['late'], irq['over_two']), (40.0, 7, 4))
        flash = answers.flash(['FLASH n=14 sum=26208600 most=13200000 ms=66000 mhz=396', 'FLASH c05=3 c1=1 c15=1 c2=2 c4=1 c8=1', 'FLASH c16=1 c32=1 c64=1 c128=1 more=1',
                               'FLASH long 112200 doing=2', 'FLASH long 1320000 doing=3'])
        self.assertEqual((flash['most_ms'], flash['over_interrupt'], flash['long']), (200.0, 9, [{'ticks': 112200, 'doing': 'program', 'ms': 1.7},
                                                                                                 {'ticks': 1320000, 'doing': 'erase', 'ms': 20.0}]))
        ring = answers.ring(['RING n=5 fill=0/116/200 made=87856/132416/170441 starts=0', 'RING und=64 full=2 ovr=3 period=175712 latency=404 mhz=396'])
        self.assertEqual((ring['fill'], ring['latency'], ring['latency_ms']), ((0, 116, 200), 404, 8.403))
        lat = answers.lat(['LAT mode=cable rounds=4 found=4 least=412 most=413 median=413 level=268435456', 'LAT + 0 413 412 413 413 -1 -1 -1 -1'])
        self.assertEqual((lat['mode'], lat['delays'], lat['median_ms']), ('cable', [413, 412, 413, 413], 8.59))
        self.assertIsNone(answers.lat(['LAT none rounds=2 done=0']))
        music = answers.music(FakePedal().answer('PROBE MUSIC'))
        self.assertEqual((music['out']['underruns'], music['more']), (2, {'least': 202, 'dry': 45, 'work_most': 3100000, 'hook': 0}))
        self.assertEqual(answers.gap(['GAP state=3 blocks=512 trig=64 gate=12 zero=11 low=11 first=65 last=75', 'GAP pause=4 hold=1 swap=0 late=64 under=64 in_low=0 mean=8192/8192',
                                      'GAP unit=8192 period=175712 mhz=396'])['mean'], (8192, 8192))
        dump = answers.gap_dump(['GAP + 8 ' + '0020002040150060' * 8, 'GAP + 16 ' + '000000204c150060', 'GAP end blocks=17 trig=9'])
        self.assertEqual((dump['from'], len(dump['data']), dump['blocks'], dump['trigger']), (8, 72, 17, 9))
        self.assertIsNone(answers.gap_dump(['ERR PROBE GAP STOP first']))


class Trace(unittest.TestCase):
    def rows(self):
        """Sixty blocks of sound, the gate asked, twelve blocks behind it (one fading, ten of zeros with a pause, one late), sound again."""
        row = lambda out, flags, late=21, under=0: struct.pack('<HHBBBB', out, 8192, flags | trace.ENGINE | trace.STARTED, late, under, 96)
        data = b''.join(row(8192, 0) for _ in range(60))
        data += row(4096, trace.GATE_ASKED)
        data += b''.join(row(0, trace.GATE_ASKED | trace.GATE | (trace.ASKED | trace.PAUSED if 3 <= k < 7 else 0), late=64 if k == 5 else 21, under=64 if k == 6 else 0)
                         for k in range(10))
        data += row(4096, trace.GATE) + b''.join(row(8192, 0) for _ in range(30))
        return data

    def test_the_figures_of_a_change(self):
        rows = trace.records(self.rows())
        self.assertEqual(len(rows), 102)
        got = trace.figures(rows, 60, 175712)
        self.assertEqual((got['gate_blocks'], got['gate'], got['zero_blocks'], got['paused_blocks']), (11, [{'from': 1, 'to': 11}], 10, 4))
        self.assertEqual(got['quiet'], {'first': 1, 'last': 10, 'blocks': 10, 'low_blocks': 10, 'ms': 26.62})
        self.assertEqual((got['gate_ms'], got['latest_block_periods'], got['underrun_frames'], got['waiting_least']), (29.29, 2.98, 64, 192))
        self.assertIn({'what': 'gate asked', 'from': 0, 'to': 10, 'blocks': 11}, got['order'])
        self.assertIn({'what': 'paused', 'from': 4, 'to': 7, 'blocks': 4}, got['order'])
        self.assertEqual(trace.envelope(rows)[59:63], [0.25001, 0.125, 0.0, 0.0])
        with self.assertRaises(ValueError):
            trace.records(b'123')

    def test_a_trace_that_nothing_triggered(self):
        rows = trace.records(self.rows())[:50]
        got = trace.figures(rows, -1, 175712)
        self.assertEqual((got['quiet'], got['gate_blocks'], got['order']), (None, 0, []))

    def test_the_dump_is_asked_for_until_its_end(self):
        data, asked = self.rows(), []

        def ask(text):
            asked.append(text)
            at = int(text.split()[-1])
            part = data[8 * at:8 * (at + 40)]                    # the pedal gives a part a call
            return [f'GAP + {at + k} ' + part[8 * k:8 * k + 64].hex() for k in range(0, len(part) // 8, 8)] + ['GAP end blocks=102 trig=60']
        got, trigger = trace.collect(ask, answers.gap_dump)
        self.assertEqual((got, trigger, asked), (data, 60, ['PROBE GAP DUMP 0', 'PROBE GAP DUMP 40', 'PROBE GAP DUMP 80']))


class Recording(unittest.TestCase):
    def test_the_gates_silence_to_the_sample_and_its_fades(self):
        base = sound.tone(3 * sound.RATE)
        mark = sound.RATE
        got = sound.look(sound.gate(base, mark + 300, 5000), mark)
        self.assertEqual(got['longest_silence'], {'at': 428, 'at_ms': 8.902, 'samples': 5000, 'ms': 104.0})
        self.assertEqual((got['silent_samples'], got['level_before_dbfs']), (5000, -12.0))
        self.assertTrue(100 <= got['fade_out_samples'] <= 160 and 100 <= got['fade_in_samples'] <= 160, got)      # a block of fade: 128
        self.assertTrue(got['step_into'] < 0.05 and got['step_out_of'] < 0.05, got)
        self.assertTrue(104 <= got['dip']['ms'] <= 110 and abs(got['level_after_db']) < 0.2, got)

    def test_a_cut_is_told_from_a_fade(self):
        data, mark = np.array(sound.tone(3 * sound.RATE)), sound.RATE
        data[mark + 500:mark + 4500] = 0
        got = sound.look(data, mark)
        self.assertEqual(got['longest_silence']['samples'], 4000)
        self.assertTrue(got['fade_out_samples'] < 50 and got['fade_in_samples'] < 50, got)
        self.assertTrue(max(got['step_into'], got['step_out_of']) > 0.3, got)

    def test_sound_that_plays_on_and_sound_that_only_changes(self):
        base, mark = sound.tone(3 * sound.RATE), sound.RATE
        got = sound.look(base, mark)
        self.assertEqual((got['silences'], got['dip'], got['departs']), ([], None, None))
        softer = np.array(base, dtype=np.float64)
        softer[mark + 200:mark + 3200] *= 0.4                    # a stretch without something of the chain: no silence, another level
        got = sound.look(np.round(softer).astype('<i2'), mark)
        self.assertEqual((got['silent_samples'], got['dip']), (0, None))
        self.assertTrue(55 <= got['departs']['ms'] <= 70, got)

    def test_two_silences_after_one_change_and_a_mark_outside(self):
        base, mark = sound.tone(3 * sound.RATE), sound.RATE
        data = sound.gate(sound.gate(base, mark + 300, 2000), mark + 9000, 700)
        got = sound.look(data, mark)
        self.assertEqual([(s['at'], s['samples']) for s in got['silences']], [(428, 2000), (9128, 700)])
        self.assertEqual((got['silent_samples'], got['longest_silence']['samples']), (2700, 2000))
        self.assertIsNone(sound.look(base, 0))

    def test_a_wav_file_and_the_tool_that_reads_it_again(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'recording.wav'
            data = sound.gate(sound.tone(2 * sound.RATE), sound.RATE + 300, 5000)
            sound.write_wav(path, 48000, data)
            rate, back = sound.read_wav(path)
            self.assertEqual((rate, back.shape), (48000, (2 * sound.RATE, 2)))
            self.assertTrue((back == data).all())
            code, text = quiet(analyze_recording.main, [str(path), '--at', str(sound.RATE)])
            self.assertEqual(code, 0)
            self.assertIn('silent 5000 samples (104.0 ms) from 8.902 ms', text)
            code, text = quiet(analyze_recording.main, [str(path), '--find'])
            self.assertEqual(text.strip(), f'at {sound.RATE + 428}: 5000 samples (104.0 ms)')


class Tone(unittest.TestCase):
    def test_the_loop_is_whole_periods_and_goes_in_as_the_firmware_takes_it(self):
        samples = struct.unpack(f'<{tone.SAMPLES}h', tone.loop())
        self.assertEqual(samples[:tone.PERIOD], samples[-tone.PERIOD:])
        self.assertEqual((max(samples), min(samples), samples[0], round(tone.HZ)), (8189, -8189, 0, 437))
        pedal = FakePedal()
        c = link.Console(link.DryLink(pedal), None, quiet=0, wait=lambda s: None, sound=True)
        self.assertEqual(tone.start(c), {'on': 1, 'samples': 440, 'pos': 0})
        self.assertEqual(bytes(pedal.tone), tone.loop())
        self.assertTrue(all(link.kind_of(word, sound=True) == 'sound' for word in c.sent))
        self.assertEqual(tone.stop(c)['samples'], 0)
        with self.assertRaises(link.Refused):                    # without the leave for sound nothing goes out
            tone.start(link.Console(link.DryLink(FakePedal()), None, quiet=0, wait=lambda s: None))


class Presets(unittest.TestCase):
    def maker(self, pedal, **more):
        slots = dict(m0_presets.DEFAULT)
        c = link.Console(link.DryLink(pedal), None, quiet=0, wait=lambda s: pedal.quiet(), save_slots=slots.values(), edit=True)
        return m0_presets.Maker(c, 3, slots, say=lambda *a: None, **more), c

    def test_the_five_are_made_from_2a_and_only_the_scratch_slots_are_written(self):
        pedal = FakePedal()
        before = {n: json.dumps(p, sort_keys=True) for n, p in pedal.presets.items()}
        maker, c = self.maker(pedal)
        report = maker.make()
        saved = [w for w in c.sent if w.split()[0] in ('PSAVE', 'SNAPSAVE', 'PDEL')]
        self.assertEqual([w for w in saved if w.startswith('PSAVE')], ['PSAVE 24 X1 KNOBS', 'PSAVE 25 X2 CAPTURE', 'PSAVE 26 X3 CAB', 'PSAVE 27 X4 BOTH', 'PSAVE 28 XS SCENES'])
        self.assertEqual({n: json.dumps(p, sort_keys=True) for n, p in pedal.presets.items() if n < 24 or n > 28}, before)
        p = pedal.presets
        self.assertEqual([(p[n]['capture'], p[n]['ir']) for n in range(24, 29)], [(2, 1), (0, 1), (2, 0), (0, 0), (2, 1)])
        self.assertNotEqual(p[24]['chain'], p[3]['chain'])
        self.assertEqual([b['type'] for b in p[24]['chain']], [b['type'] for b in p[3]['chain']])
        cab = next(b for b in p[27]['chain'] if b['type'] == 'ir')
        delay = next(b for b in p[27]['chain'] if b['type'] == 'delay')
        self.assertEqual((cab['p'][2], delay['p'][1]), (3, 95))                  # the IR of slot 2 as the block's own; the feedback at its top
        self.assertIn("the pedal refused a spring", report['made']['x4']['reverb'])
        self.assertIn('ambience stands in', report['made']['x4']['reverb'])
        self.assertEqual(sorted(p[28]['scenes']), [0, 1, 2, 3, 4])
        self.assertEqual(p[28]['snapcap'][3], 0)
        self.assertEqual([b['on'] for b in p[28]['scenes'][2]['blocks'] if b['type'] in ('delay', 'ambience')], [0, 0])
        self.assertEqual(next(b for b in p[28]['scenes'][4]['blocks'] if b['type'] == 'ir')['p'][2], 3)
        self.assertEqual((pedal.current, pedal.capture, pedal.ir), (3, 2, 1))    # the pedal is on 2A again
        self.assertEqual(report['store_after']['sync'], 0)

    def test_with_room_in_the_pool_x4_gets_its_spring(self):
        pedal = FakePedal(ir_memory=4000)
        report = self.maker(pedal)[0].make()
        self.assertEqual(report['made']['x4']['reverb'], 'a spring added')
        self.assertEqual([b['type'] for b in pedal.presets[27]['chain']][-1], 'spring')
        self.assertEqual(report['notes'], [])

    def test_a_scene_is_only_saved_into_the_preset_the_pedal_says_is_loaded(self):
        pedal = FakePedal()
        maker, c = self.maker(pedal)
        maker.make()
        c.ask('PLOAD 28')
        c.ask('SNAPSAVE 1')
        self.assertEqual(c.sent[-2:], ['PLIST', 'SNAPSAVE 1'])
        before = json.dumps(pedal.presets, sort_keys=True)
        pedal.answer('PLOAD 3')                                  # a footswitch, behind the session's back
        with self.assertRaises(link.Refused) as no:
            c.ask('SNAPSAVE 1')
        self.assertIn('the preset that is loaded (3)', str(no.exception))
        self.assertEqual((c.sent[-1], json.dumps(pedal.presets, sort_keys=True)), ('PLIST', before))

    def test_it_stops_at_the_first_answer_it_does_not_expect_and_says_what_was_done(self):
        pedal = FakePedal(wrong={'PSAVE 25 X2 CAPTURE': ['ERR PSAVE out of memory']})
        maker, c = self.maker(pedal)
        with self.assertRaises(m0_presets.Stopped) as stop:
            maker.make()
        self.assertIn("'PSAVE 25 X2 CAPTURE' (X2 CAPTURE saved to slot 25) answered ['ERR PSAVE out of memory']", str(stop.exception))
        self.assertEqual(c.sent[-1], 'PSAVE 25 X2 CAPTURE')                      # nothing is sent after it
        self.assertIn('X1 KNOBS saved to slot 24', maker.done)
        self.assertEqual(sorted(n for n in pedal.presets if 24 <= n <= 28), [24])
        pedal = FakePedal(wrong={'PLOAD 3': ["PLOAD ok 4 'LOWGAIN LEAD' missing=0 capture=3 ir=1 ms=3"]})
        maker, c = self.maker(pedal)
        with self.assertRaises(m0_presets.Stopped):
            maker.make()
        self.assertFalse([w for w in c.sent if w.startswith('PSAVE')])

    def test_a_slot_that_holds_something_else_is_left_alone(self):
        pedal = FakePedal()
        pedal.presets[26] = {'name': 'MY SOUND', 'capture': 2, 'ir': 1, 'chain': [], 'scenes': {}, 'snapcap': [-1] * 8}
        maker, c = self.maker(pedal)
        with self.assertRaises(m0_presets.Stopped) as stop:
            maker.make()
        self.assertIn("slot 26 holds 'MY SOUND'", str(stop.exception))
        self.assertFalse([w for w in c.sent if w.split()[0] in ('PSAVE', 'PLOAD', 'FXP')])
        pedal = FakePedal()
        self.maker(pedal)[0].make()
        with self.assertRaises(m0_presets.Stopped) as stop:              # made before: only with --replace
            self.maker(pedal)[0].make()
        self.assertIn('pass --replace', str(stop.exception))
        self.maker(pedal, replace=True)[0].make()

    def test_the_removal_takes_only_what_this_script_made(self):
        pedal = FakePedal()
        self.maker(pedal)[0].make()
        pedal.presets[26]['name'] = 'MY SOUND'
        maker, c = self.maker(pedal)
        report = maker.remove()
        self.assertEqual((report['removed'], report['left']), ([24, 25, 27, 28], ["slot 26: holds 'MY SOUND', not made by this script; left alone"]))
        self.assertEqual(sorted(pedal.presets), [0, 1, 3, 4, 5, 26, 30])
        self.assertEqual([w for w in c.sent if w.startswith('PDEL')], ['PDEL 24', 'PDEL 25', 'PDEL 27', 'PDEL 28'])

    def test_the_command_line_refuses_a_slot_outside_24_to_28(self):
        for wrong in (['--x1', '3'], ['--xs', '29'], ['--x2', '24'], ['--base', '24']):
            code, text = quiet(m0_presets.main, ['--dry-run', *wrong])
            self.assertEqual(code, 2, wrong)
            self.assertIn('the scratch slots are 24 to 28', text)
        code, text = quiet(m0_presets.main, ['--dry-run'])
        self.assertEqual(code, 0)
        self.assertIn('SAVES presets to the scratch slots [24, 25, 26, 27, 28]', text)
        self.assertIn('PSAVE 28 XS SCENES\n', text)                      # a dry run prints the words
        code, text = quiet(m0_presets.main, ['--dry-run', '--remove'])
        self.assertEqual(code, 0)
        self.assertIn('PDEL 28\n', text)


class Runs(unittest.TestCase):
    def nowhere(self):
        """A folder that does not exist yet, in one that is taken away after the test."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return str(Path(folder.name) / 'run')

    def run_script(self, module, *args):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        out = Path(folder.name) / 'run'
        code, text = quiet(module.main, ['--dry-run', '--out', str(out), *args])
        self.assertEqual(code, 0, text[-2000:])
        return out, text, json.loads((out / 'summary.json').read_bytes())

    def test_m1_runs_every_class_with_the_words_the_firmware_has(self):
        out, text, summary = self.run_script(m1_words, '--rounds', '2')
        self.assertEqual(sorted(summary['classes']), ['T1', 'T10', 'T2', 'T4', 'T5', 'T6', 'T6b', 'T7', 'T8a', 'T8b', 'T8c', 'T8d', 'T9'])
        self.assertEqual(sorted(summary['not_run']), ['T10b', 'T3'])
        self.assertEqual((summary['classes']['T1']['words'], summary['classes']['T1']['changes']), (['PLOAD 24', 'PLOAD 3'], 4))
        self.assertEqual(summary['classes']['T8c']['words'], ['SNAP 0', 'SNAP 3'])
        self.assertEqual(summary['classes']['T4']['apply_ms'], {'n': 4, 'least': 210, 'median': 210.0, 'most': 210})
        self.assertEqual((summary['hardware_test'], summary['dry_run'], summary['run']), (False, True, 'M1'))
        log = (out / 'console.log').read_text(encoding='utf-8')
        sent = [line.split('>>> ', 1)[1] for line in log.splitlines() if '>>> ' in line]
        self.assertTrue(all(link.kind_of(word) in ('read', 'play', 'probe') for word in sent))       # nothing that stores, sounds or edits
        records = json.loads((out / 'records.json').read_bytes())
        self.assertEqual(records[0]['loads'][0]['apply_ms'], 3)

    def test_m1_with_the_leave_to_edit_the_chain_also_has_t3_and_t10b(self):
        out, text, summary = self.run_script(m1_words, '--rounds', '1', '--allow-chain-edit', '--classes', 'T3,T10b')
        self.assertEqual(sorted(summary['classes']), ['T10b', 'T3'])
        self.assertEqual(summary['classes']['T3']['words'], ['PLOAD 3'])
        sent = [line.split('>>> ', 1)[1] for line in (out / 'console.log').read_text(encoding='utf-8').splitlines() if '>>> ' in line]
        self.assertIn('FXR 3', sent)
        self.assertFalse([w for w in sent if w.split()[0] in ('PSAVE', 'SNAPSAVE', 'GSAVE', 'PDEL')])

    def test_m2_needs_the_flag_for_sound_and_measures_the_recording(self):
        code, text = quiet(m2_record.main, ['--dry-run', '--out', self.nowhere()])
        self.assertEqual(code, 2)
        self.assertIn('--makes-sound', text)
        out, text, summary = self.run_script(m2_record, '--makes-sound', '--rounds', '1', '--classes', 'T4,T9')
        self.assertIn('THIS RUN MAKES SOUND', text)
        self.assertEqual(summary['classes']['T4']['silence_ms']['median'], 99.84)        # the dry run's own made-up recording
        self.assertTrue((out / 'recording.wav').is_file())
        sent = [line.split('>>> ', 1)[1] for line in (out / 'console.log').read_text(encoding='utf-8').splitlines() if '>>> ' in line]
        self.assertEqual((sent.count('INJ on'), sent[-2:]), (1, ['INJ off', 'INJ free']))          # the tone is taken away at the end

    def test_m3_says_which_of_the_two_the_figures_show(self):
        out, text, summary = self.run_script(m3_swap, '--rounds', '1')
        self.assertEqual(sorted(summary['verdict']), ['T8c', 'T9'])
        self.assertEqual(summary['verdict']['T9']['says'], 'the output gate is closed for the whole install')
        row = lambda **more: {'what': '', 'apply_ms': None, 'host_ms': None, **more}
        said = m3_swap.verdict({'classes': {'a': row(silence_ms={'median': 131.2}, fade_out_samples={'median': 130}), 'b': row(silence_ms={'median': 0}),
                                            'c': row(gate_closed_ms={'median': 0}), 'd': row()}})
        self.assertEqual([said[k]['says'] for k in 'abcd'], ['the output is silent for the whole install', 'the output is not silent: at most a short dip',
                                                            "the output gate stays open: only the capture's own gate",
                                                            'not decided: it needs the recording (--makes-sound) or a probe build'])

    def test_m4_reads_the_trace_and_the_counts_of_each_change(self):
        out, text, summary = self.run_script(m4_traces, '--rounds', '1', '--classes', 'T6')
        row = summary['classes']['T6']
        self.assertEqual((row['gate_closed_blocks']['median'], row['flash_transactions']['median'], row['interrupt_gap_most_periods']['median']), (36, 40, 1.59))
        traces = json.loads((out / 'traces.json').read_bytes())
        self.assertEqual((sorted(traces), len(traces['0'])), (['0', '1'], 512))

    def test_m5_saves_only_where_it_was_told_to(self):
        for slot in ('3', '4', '5', '0', '30'):
            code, text = quiet(m5_saves.main, ['--dry-run', '--out', self.nowhere(), '--save-slot', slot])
            self.assertEqual(code, 2, slot)
            self.assertIn('never written by a measuring run', text)
        out, text, summary = self.run_script(m5_saves, '--save-slot', '24', '--more-slots', '28', '--settings', '--rounds', '2')
        self.assertIn('WRITES FLASH', text)
        self.assertEqual(sorted(summary['classes']), ['GSAVE', 'PSAVE', 'SNAPSAVE', 'background', 'by itself'])
        sent = [line.split('>>> ', 1)[1] for line in (out / 'console.log').read_text(encoding='utf-8').splitlines() if '>>> ' in line]
        saves = [w for w in sent if w.split()[0] in ('PSAVE', 'SNAPSAVE', 'GSAVE', 'CSAVE', 'ISAVE', 'PDEL')]
        self.assertEqual(sorted(set(saves)), ['GSAVE', 'PSAVE 24 X1 KNOBS', 'SNAPSAVE 1'])
        self.assertEqual(summary['flash_chip']['sector_erase_us']['median'], 46000)
        self.assertEqual(summary['store']['erased_inside_a_save'], 0)
        code, text = quiet(m5_saves.main, ['--dry-run', '--out', self.nowhere(), '--save-slot', '24', '--capture-slot', '2'])
        self.assertIn("capture slot 2 holds 'Victory MKX Clean'", str(code) + text)

    def test_a_preset_is_saved_again_only_while_the_pedal_says_it_is_the_one_loaded(self):
        pedal = FakePedal()
        c = link.Console(link.DryLink(pedal), None, quiet=0, wait=lambda s: None, save_slots=[24, 28], edit=True)
        full = link.Console(link.DryLink(pedal), None, quiet=0, wait=lambda s: pedal.quiet(), save_slots=range(24, 29), edit=True)
        m0_presets.Maker(full, 3, dict(m0_presets.DEFAULT), say=lambda *a: None).make()
        c.ask('PLOAD 24')
        runs.loaded_is(c, 24)
        pedal.answer('PLOAD 4')                                  # a footswitch, behind the session's back
        with self.assertRaises(SystemExit) as stop:
            runs.loaded_is(c, 24)
        self.assertIn('preset 24 is not the one that is loaded (the pedal says 4)', str(stop.exception))

    def test_m6_m7_and_m8_run_dry(self):
        out, text, summary = self.run_script(m6_music, '--rounds', '1', '--classes', 'T4')
        self.assertEqual((summary['classes']['T4']['changes'], summary['classes']['T4']['host_kept_away_ms']['median']), (2, 47.0))
        out, text, summary = self.run_script(m7_latency, '--makes-sound', '--cable')
        self.assertEqual((summary['latency']['base']['digital']['latency_frames'], summary['latency']['cable']['latency_samples']), (412, 413))
        self.assertEqual(summary['latency']['base']['digital']['waits_at_least_frames'], 64)
        code, text = quiet(m7_latency.main, ['--dry-run', '--cable', '--out', self.nowhere()])
        self.assertEqual(code, 2)
        out, text, summary = self.run_script(m8_session, '--minutes', '2')
        self.assertEqual((summary['minutes'], summary['changes'], summary['creep']['latency_change_frames'], summary['refused']), (2, 20, 0, []))

    def test_a_run_never_writes_into_a_folder_that_holds_something(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'kept.txt').write_text('x')
            code, text = quiet(m1_words.main, ['--dry-run', '--out', folder])
            self.assertIn('is not empty', str(code))
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ['kept.txt'])

    def test_the_summary_of_a_class(self):
        table = {'T4': {'what': 'w', 'expected': 'e'}}
        record = lambda ms, locks, gate: {'class': 'T4', 'word': 'PLOAD 25', 'read': {'ms': ms, 'missing': 0}, 'host_ms': ms + 30.0,
                                         'counters': {'locks': locks, 'heavy': 1, 'hsettle': 1, 'spinfull': 1, 'hspinfull': 0}, 'audio': {'und': 0, 'ovr': 0, 'full': 0},
                                         'loads': [{'preflight_us': 7400}], 'flash_events': [],
                                         'probe': {'figures': {'gate_ms': gate, 'gate_blocks': 80, 'quiet': {'ms': gate - 5.3}, 'zero_blocks': 78, 'paused_blocks': 6,
                                                               'held_blocks': 0, 'swap_blocks': 3, 'latest_block_periods': 1.1},
                                                   'irq': {'most_periods': 1.6, 'over_two': 0}, 'flash': {'n': 21, 'most_ms': 1.08, 'sum_ms': 22.0, 'over_interrupt': 0},
                                                   'ring': {'fill': (64, 118, 192)}}}
        got = runs.summarize([record(210, 2, 213.0), record(218, 2, 221.0), record(211, 3, 213.0)], table)['T4']
        self.assertEqual(got['apply_ms'], {'n': 3, 'least': 210, 'median': 211, 'most': 218})
        self.assertEqual((got['pauses']['most'], got['waits_that_fell_to_ticks'], got['gate_closed_ms']['median'], got['quiet_ms']['least']), (3, 3, 213.0, 207.7))
        self.assertEqual((got['ring_reserve_least_frames']['least'], got['flash_transactions']['median'], got['preflight_us']['median']), (64, 21, 7400))
        self.assertIn('T4    n=3   apply_ms 210/211/218', runs.line('T4', got, ('apply_ms', 'pauses')))


if __name__ == '__main__':
    unittest.main()
