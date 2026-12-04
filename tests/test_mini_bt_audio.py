"""tools/mini_bt_audio.py: the SBC decoder as pinned, the one changed header, and how each audio object is compiled."""
import difflib
import hashlib
import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]
import mini_bt_audio as audio  # noqa: E402

DECODER = ROOT / audio.DECODER


def git_blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


class Sources(unittest.TestCase):
    def test_the_decoder_is_the_pinned_one_unchanged(self):
        origin = json.loads((DECODER / 'origin.json').read_bytes())
        self.assertEqual(origin['commit'], '2b49e57bd1fae85ac32ac1f41cdb7c794de335f6')
        on_disk = {p.relative_to(DECODER).as_posix() for p in DECODER.rglob('*')
                   if p.is_file() and p.name not in ('origin.json', 'README.md')}
        self.assertEqual(on_disk, set(origin['files']))
        for name, pin in origin['files'].items():
            data = (DECODER / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), pin['sha256'], name)
            self.assertEqual(git_blob(data), pin['git_blob_sha1'], name)

    def test_the_changed_header_differs_only_in_its_notice_and_the_zero_bit_read(self):
        upstream = (DECODER / 'include/oi_bitstream.h').read_text().splitlines()
        changed = (ROOT / audio.AUDIO / 'decoder/oi_bitstream.h').read_text().splitlines()
        diff = [line for line in difflib.ndiff(upstream, changed) if line[:2] in ('- ', '+ ')]
        self.assertTrue(all(line.startswith('+ ') for line in diff), 'nothing of the original is taken away')
        added = [line[2:] for line in diff]
        self.assertTrue(added[0].startswith('/* Changed for HyperRig'))
        self.assertEqual(added[3:], ['    /* A zero-bit SBC allocation consumes no bits and represents zero. */ \\',
                                     '    if ((bits) == 0) { \\', '        result = 0; \\', '    } else { \\', '    } \\'])

    def test_every_object_has_its_source(self):
        for name, (source, *_rest) in audio.OBJECTS.items():
            self.assertTrue((ROOT / source).is_file(), name)
        self.assertEqual(len(audio.PLACED), 19)
        self.assertEqual(audio.WHOLE, audio.PLACED[:16])


class Commands(unittest.TestCase):
    def test_the_flags_of_each_kind(self):
        decoder = audio.argv('00-alloc.o', 'build/x.o')
        owner = audio.argv('00-audio_owner.o', 'build/x.o')
        probe = audio.argv('25-state_probe.o', 'build/x.o')
        self.assertEqual(decoder[0], audio.CLANG)
        self.assertIn('-fno-common', decoder)
        self.assertNotIn('-DHYPERRIG_MINI_PRODUCT_AUDIO', decoder)
        self.assertNotIn('-fno-common', owner)
        self.assertIn('-DHYPERRIG_MINI_PRODUCT_AUDIO', owner)
        self.assertNotIn('-Werror', probe)
        for argv in (decoder, owner, probe):
            self.assertEqual(argv[-4:], ['-c', argv[-3], '-o', 'build/x.o'])
            self.assertLess(argv.index(f'{audio.AUDIO}/decoder'), argv.index(f'{audio.DECODER}/include'),
                            'the changed header comes first')


def elf_with(sections):
    """A minimal ELF32 relocatable object: {name: (type, flags, entsize, data)}."""
    names = b'\0' + b''.join(n.encode() + b'\0' for n in [*sections, '.shstrtab'])
    body, headers, offset = b'', [b'\0' * 40], 52
    position = 1
    for name, (kind, flags, entsize, data) in sections.items():
        headers.append(struct.pack('<10I', position, kind, flags, 0, offset + len(body), len(data), 0, 0, 1, entsize))
        position += len(name) + 1
        body += data
    headers.append(struct.pack('<10I', position, 3, 0, 0, offset + len(body), len(names), 0, 0, 1, 0))
    body += names
    shoff = offset + len(body)
    head = b'\x7fELF\x01\x01\x01' + b'\0' * 9 + struct.pack('<HHIIIIIHHHHHH', 1, 0, 1, 0, 0, shoff, 0, 52, 0, 0, 40,
                                                           len(headers), len(headers) - 1)
    return head + body + b''.join(headers)


class WholeTables(unittest.TestCase):
    def flags(self, data, index):
        shoff = struct.unpack_from('<I', data, 32)[0]
        return struct.unpack_from('<I', data, shoff + index * 40 + 8)[0]

    def test_only_fixed_width_tables_lose_the_merge_flag(self):
        raw = elf_with({'.rodata.cst4': (1, 0x12, 4, b'\1\0\0\0\2\0\0\0'),
                        '.rodata.str1.1': (1, 0x32, 1, b'abc\0'),
                        '.text': (1, 0x6, 0, b'\0\0')})
        out = audio.whole_tables(raw)
        self.assertEqual((self.flags(out, 1), self.flags(out, 2), self.flags(out, 3)), (0x02, 0x32, 0x06))
        self.assertEqual(len(out), len(raw))

    def test_a_table_that_is_not_whole_entries_is_refused(self):
        with self.assertRaises(ValueError):
            audio.whole_tables(elf_with({'.rodata.cst4': (1, 0x12, 4, b'\1\0\0')}))


if __name__ == '__main__':
    unittest.main()
