"""The simulated Bluetooth MIDI controller's own parts (tools/check_mini_ble_central.py), without a build: its packet coder, its strict
reader, its discovery and the structures of advertising data, against forms of the Specification for MIDI over Bluetooth Low Energy 1.0
and the Bluetooth Core Specification."""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import check_mini_ble_central as central  # noqa: E402


def read(*packets):
    reader, out, errors = central.Reader(), [], []
    for p in packets:
        m, e = reader.read(bytes(p))
        out += m
        errors += e
    return out, errors


class Reader(unittest.TestCase):
    def test_a_time_before_each_message(self):
        self.assertEqual(read([0x81, 0x82, 0x90, 60, 100, 0x83, 0x80, 60, 0]),
                         ([(130, bytes([0x90, 60, 100])), (131, bytes([0x80, 60, 0]))], []))

    def test_running_status_with_and_without_a_time(self):
        out, errors = read([0x80, 0x81, 0xb0, 20, 1, 21, 127, 0x82, 22, 0])
        self.assertEqual(errors, [])
        self.assertEqual(out, [(1, bytes([0xb0, 20, 1])), (1, bytes([0xb0, 21, 127])), (2, bytes([0xb0, 22, 0]))])

    def test_real_time_inside_a_message_comes_first(self):
        out, errors = read([0x80, 0x81, 0x90, 60, 0x82, 0xf8, 100])
        self.assertEqual(errors, [])
        self.assertEqual([m for _, m in out], [b'\xf8', bytes([0x90, 60, 100])])

    def test_sysex_over_two_packets_with_real_time_inside(self):
        out, errors = read([0x80, 0x81, 0xf0, 1, 2], [0x80, 3, 0x82, 0xfe, 4, 0x83, 0xf7])
        self.assertEqual(errors, [])
        self.assertEqual([m for _, m in out], [b'\xfe', bytes([0xf0, 1, 2, 3, 4, 0xf7])])

    def test_the_low_time_wraps_inside_a_packet(self):
        out, errors = read([0x80, 0xfe, 0xc0, 1, 0x81, 0xc0, 2])
        self.assertEqual(errors, [])
        self.assertEqual([t for t, _ in out], [126, 129])

    def test_departures_from_the_format(self):
        for packet, error in [([0x40, 0x81, 0xc0, 1], 'no head'), ([0x80, 0x81], 'a time with nothing after it'),
                              ([0x80, 0x81, 0x90, 60], 'the message ends with the packet'), ([0x80, 5], 'a data byte without a time'),
                              ([0x80, 0x81, 0xf7], 'the end of SysEx without its beginning'), ([0x80, 0x81, 0xf4], 'is no message'),
                              ([0x80, 0x81, 7], 'running status with no status before it')]:
            with self.subTest(packet=bytes(packet).hex()):
                _, errors = read(packet)
                self.assertTrue(errors and error in errors[0], errors)


class Writer(unittest.TestCase):
    def test_each_message_after_its_time(self):
        w = central.Writer(23, 'each', random.Random(0))
        self.assertEqual(w.write([(130, bytes([0x90, 60, 100])), (131, bytes([0x80, 60, 0]))]), [bytes([0x81, 0x82, 0x90, 60, 100, 0x83, 0x80, 60, 0])])

    def test_running_status_straight_after_the_data(self):
        w = central.Writer(23, 'running', random.Random(0))
        self.assertEqual(w.write([(5, bytes([0xb0, 20, 1])), (5, bytes([0xb0, 21, 127])), (6, bytes([0xb0, 22, 0]))]),
                         [bytes([0x80, 0x85, 0xb0, 20, 1, 21, 127, 0x86, 22, 0])])

    def test_sysex_goes_on_with_its_data(self):
        w = central.Writer(23, 'each', random.Random(0))
        packets = w.write([(0, bytes([0xf0, *range(40), 0xf7]))])
        self.assertEqual(len(packets), 3)
        self.assertTrue(all(len(p) <= 20 for p in packets))
        self.assertTrue(all(p[1] < 0x80 for p in packets[1:]), [p.hex() for p in packets])
        self.assertEqual(read(*packets), ([(0, bytes([0xf0, *range(40), 0xf7]))], []))

    def test_what_it_writes_it_reads_back(self):
        rng = random.Random(3)
        for k in range(300):
            w = central.Writer(rng.choice(central.MTUS), rng.choice(central.STYLES), rng)
            packets = w.write(central.random_messages(rng, rng.randrange(1, 40), rng.randrange(1 << 16)))
            out, errors = read(*packets)
            with self.subTest(round=k):
                self.assertEqual(errors, [])
                self.assertEqual([m for _, m in out], w.order)
                self.assertTrue(all(len(p) <= w.most and p[0] & 0xc0 == 0x80 for p in packets))


class Stream(unittest.TestCase):
    def test_messages_of_a_stream(self):
        stream = [0x90, 60, 100, 61, 0xf8, 101, 0xf0, 1, 0xfa, 2, 0xf7, 0xc0, 5, 6, 0xf1, 9, 0xf6]
        self.assertEqual(central.messages_of(stream), [bytes([0x90, 60, 100]), b'\xf8', bytes([0x90, 61, 101]), b'\xfa', bytes([0xf0, 1, 2, 0xf7]),
                                                       bytes([0xc0, 5]), bytes([0xc0, 6]), bytes([0xf1, 9]), b'\xf6'])


def attribute(handle, kind, value, wide=False):
    return handle, 0x200 if wide else 0, kind.to_bytes(2, 'little') if isinstance(kind, int) else kind, bytes(value)


MIDI = bytes.fromhex(central.SERVICE.replace('-', ''))[::-1]
IO = bytes.fromhex(central.IO.replace('-', ''))[::-1]


class Discovery(unittest.TestCase):
    TABLE = [attribute(1, central.PRIMARY, b'\x00\x18'), attribute(2, central.CHARACTERISTIC, b'\x02\x03\x00\x00\x2a'), attribute(3, 0x2a00, b'pedal'),
             attribute(4, central.PRIMARY, MIDI), attribute(5, central.CHARACTERISTIC, bytes([0x16, 6, 0]) + IO),
             attribute(6, IO, b'', wide=True), attribute(7, central.CCC, b'\x00\x00')]

    def test_services_characteristics_and_descriptors(self):
        for mtu in (23, 247):
            services, asked = central.discover(central.Server(self.TABLE, mtu))
            with self.subTest(mtu=mtu):
                self.assertEqual([(s['uuid'], s['start'], s['end']) for s in services], [(0x1800, 1, 3), (central.SERVICE, 4, 0xFFFF)])
                c = services[1]['characteristics']
                self.assertEqual([(x['declaration'], x['value'], x['properties'], x['uuid'], x['descriptors']) for x in c],
                                 [(5, 6, 0x16, central.IO, [(7, central.CCC)])])

    def test_a_page_holds_what_att_mtu_takes(self):
        s = central.Server(self.TABLE, 23)
        self.assertEqual(len(s.read_by_group_type(1, 0xFFFF, central.PRIMARY)), 1)    # 2 + 6, then a 128-bit one of another length
        self.assertEqual(len(s.read_by_group_type(4, 0xFFFF, central.PRIMARY)), 1)    # 2 + 20
        self.assertEqual(central.Server(self.TABLE, 23).find_information(5, 7), [(5, central.CHARACTERISTIC)])
        self.assertEqual(central.Server(self.TABLE, 23).find_information(6, 7), [(6, central.IO)])


class Advertising(unittest.TestCase):
    def test_structures(self):
        self.assertEqual(central.structures(bytes([2, 1, 6, 17, 7]) + MIDI), {1: b'\x06', 7: MIDI})
        self.assertIsNone(central.structures(bytes([2, 1, 6, 18, 7]) + MIDI))           # one more than there is
        self.assertIsNone(central.structures(bytes([2, 1, 6, 0])))


if __name__ == '__main__':
    unittest.main()
