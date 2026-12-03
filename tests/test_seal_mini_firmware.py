"""The sealing of a firmware built outside the repository: what its record and its link lose, and that the sealed firmware of the
lock, when it was fetched, is whole. Nothing is built or downloaded here."""
import io
import json
import struct
import sys
import unittest
from pathlib import Path

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import seal_mini_firmware as seals  # noqa: E402


def linked(symbols, code=b'\x01\x02\x03\x04'):
    """A 32-bit little-endian link with one loaded section and these symbols: (name, type) each."""
    strings = b'\0' + b''.join(name.encode() + b'\0' for name, _ in symbols)
    offsets, at = [], 1
    for name, _ in symbols:
        offsets.append(at)
        at += len(name) + 1
    table = bytes(16) + b''.join(struct.pack('<IIIBBH', offsets[i], 0x1000 + i, 0, kind, 0, 1) for i, (_, kind) in enumerate(symbols))
    names = b'\0.text\0.symtab\0.strtab\0.shstrtab\0'
    bodies = [b'', code, table, strings, names]
    place, placed = 52, []
    for body in bodies:
        placed.append(place)
        place += len(body)
    heads = [struct.pack('<10I', 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
             struct.pack('<10I', 1, 1, 6, 0x1000, placed[1], len(code), 0, 0, 4, 0),
             struct.pack('<10I', 7, 2, 0, 0, placed[2], len(table), 3, 1, 4, 16),
             struct.pack('<10I', 15, 3, 0, 0, placed[3], len(strings), 0, 0, 1, 0),
             struct.pack('<10I', 23, 3, 0, 0, placed[4], len(names), 0, 0, 1, 0)]
    head = b'\x7fELF' + bytes([1, 1, 1]) + bytes(9) + struct.pack('<HHIIIIIHHHHHH', 1, 0, 1, 0, 0, place, 0, 52, 0, 0, 40, len(heads), 4)
    return head + b''.join(bodies) + b''.join(heads)


class Sealing(unittest.TestCase):
    def test_the_names_of_source_files_are_emptied_and_nothing_else(self):
        elf = linked([('/mnt/d/tree/one.c', seals.STT_FILE), ('start', 2), ('table', 1), ('two.c', seals.STT_FILE), ('start_again', 2)])
        self.assertIn(b'/mnt/', ELFFile(io.BytesIO(elf)).get_section_by_name('.strtab').data())
        sealed = seals.without_file_names(elf)
        self.assertEqual(len(sealed), len(elf))
        before, after = ELFFile(io.BytesIO(elf)), ELFFile(io.BytesIO(sealed))
        self.assertEqual(after.get_section_by_name('.text').data(), before.get_section_by_name('.text').data())
        kept = [(s.name, s['st_info']['type'], s['st_value']) for s in after.get_section_by_name('.symtab').iter_symbols()]
        self.assertEqual(kept, [('', 'STT_NOTYPE', 0), ('', 'STT_FILE', 0x1000), ('start', 'STT_FUNC', 0x1001), ('table', 'STT_OBJECT', 0x1002),
                                ('', 'STT_FILE', 0x1003), ('start_again', 'STT_FUNC', 0x1004)])
        strings = after.get_section_by_name('.strtab').data()
        self.assertNotIn(b'mnt', strings)
        self.assertNotIn(b'.c', strings)
        self.assertEqual(seals.without_file_names(sealed), sealed)

    def test_a_sealed_record_names_no_file_of_its_build(self):
        names = {'one/a.c': 'a' * 64, 'two/b.o': 'b' * 64}
        record = {'product': {'version': '1.1.0', 'build_id': '0' * 16}, 'area_sha256': 'c' * 64, 'elf_sha256': 'd' * 64, 'source_sha256': names,
                  'experimental_sdk': {'inputs': ['/mnt/d/x']},'application_from_source_sha256': 'e' * 64, 'link_passes': 2, 'room_left_bytes': 47}
        sealed = seals.sealed_record(record, b'the link, sealed')
        self.assertFalse(set(seals.LEFT_OUT) & set(sealed))
        self.assertEqual(sealed['elf_sha256'], seals.sha(b'the link, sealed'))
        self.assertEqual(sealed['sealed'], {'built': 'outside the repository', 'files_of_the_build': 2, 'files_sha256': seals.digest_of(names),
                                            'elf_sha256_before_sealing': 'd' * 64})
        self.assertEqual({k: sealed[k] for k in ('product', 'area_sha256', 'room_left_bytes')},
                         {k: record[k] for k in ('product', 'area_sha256', 'room_left_bytes')})
        self.assertEqual(seals.digest_of(dict(reversed(list(names.items())))), seals.digest_of(names))
        self.assertNotEqual(seals.digest_of({**names, 'one/a.c': 'f' * 64}), seals.digest_of(names))
        self.assertNotIn('one/a.c', json.dumps(sealed))

    def test_a_path_of_a_computer_is_found_in_the_record_and_in_the_link(self):
        clean = {'build-manifest.json': b'{"where": "firmware/app.c", "ratio": "1:2"}', 'app.bin': bytes(range(256)) * 4,
                 'link/app.elf': linked([('start', 2)])}
        self.assertEqual(seals.local_text(clean), [])
        for name, body in (('build-manifest.json', b'{"where": "/home/app.c"}'),('build-manifest.json', b'{"where": "D:\\\\tree\\\\app.c"}'),
                           ('build-manifest.json', b'{"where": "D:/tree/app.c"}'), ('link/app.elf', linked([('/mnt/d/tree/app.c', seals.STT_FILE)])),
                           ('app.bin', b'\x00/home/app\x00')):
            found = seals.local_text({**clean, name: body})
            self.assertTrue(found and all(f.startswith(name) for f in found), (name, found))

    def test_the_sealed_firmware_of_the_lock_is_whole(self):
        lock = json.loads((ROOT / 'release/product.lock.json').read_bytes())
        pin = lock.get('firmware')
        if not pin:
            self.skipTest('this release compiles its firmware')
        seal = json.loads((ROOT / pin['lock']).read_bytes())
        version = (ROOT / 'firmware/ultrarig/mini/product/VERSION').read_text(encoding='ascii').strip()
        self.assertEqual(seal['product']['version'], version)
        self.assertEqual({name[len(pin['prefix']):] for name in seal['files']}, set(seals.FILES))
        self.assertRegex(seal['sha256'], '^[0-9a-f]{64}$')
        held = ROOT / pin['directory']
        if not held.is_dir():
            self.skipTest('the sealed firmware was not fetched here')
        files = seals.read(held)
        for name, raw in files.items():
            self.assertEqual(seals.sha(raw), seal['files'][pin['prefix'] + name]['sha256'], name)
        found = seals.check(files, version)
        self.assertEqual((found['product'], found['area_sha256']), (seal['product'], seal['area_sha256']))
        record = json.loads(files['build-manifest.json'])
        with self.assertRaisesRegex(ValueError, 'differs from its record'):
            seals.check({**files, 'hyperrig-mini.app-area.bin': files['hyperrig-mini.app-area.bin'][:-1] + b'\x00'}, version)
        with self.assertRaisesRegex(ValueError, 'not a sealed one'):
            seals.check({**files, 'build-manifest.json': json.dumps({**record, 'source_sha256': {}}).encode()}, version)
        with self.assertRaisesRegex(ValueError, 'is version'):
            seals.check(files, '9.9.9')


if __name__ == '__main__':
    unittest.main()
