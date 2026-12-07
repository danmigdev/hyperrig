"""The key of a HyperRig on a Raspberry Pi (platform/rpi/core/hrkey.c): its SHA-256 and HMAC against the published test vectors
and against Python's own, and the mark of a nonce as the editor's side makes it. Runs on a PC: no Raspberry Pi, no network."""
from __future__ import annotations

import hashlib
import hmac
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from test_rpi_core import PLATFORM, linux, shell, tools

PROGRAM = r'''
#include <stdio.h>
#include <string.h>
#include "hrkey.h"
int main(int argc, char **argv)
{
    uint8_t a[4096], b[4096], out[32];
    char text[65];
    size_t n = strlen(argv[2]) / 2, m = argc > 3 ? strlen(argv[3]) / 2 : 0;
    if (!strcmp(argv[1], "file"))
        return hr_key_read(argv[3], out) ? 1 : (hr_key_hex(out, 32, text), puts(text), 0);
    if (hr_key_unhex(argv[2], a, n) || (argc > 3 && hr_key_unhex(argv[3], b, m)))
        return 2;
    if (!strcmp(argv[1], "sha"))
        hr_sha256(a, n, out);
    else if (!strcmp(argv[1], "hmac"))
        hr_hmac_sha256(a, n, b, m, out);
    else if (!strcmp(argv[1], "mark"))
        hr_key_mark(a, b, out);
    else
        return 2;
    hr_key_hex(out, 32, text);
    puts(text);
    return 0;
}
'''


@unittest.skipUnless(tools(), 'no C compiler for Linux here (on Windows: WSL)')
class Key(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='hr-key-', dir=Path(__file__).resolve().parents[1] / 'build'))
        (cls.folder / 'try.c').write_bytes(PROGRAM.encode('ascii'))
        here, core = linux(cls.folder), linux(PLATFORM / 'core')
        built = shell(f'cc -O2 -std=c11 -Wall -Wextra -I{core} -o {here}/try {here}/try.c {core}/hrkey.c')
        assert built.returncode == 0, built.stderr.decode('utf-8', 'replace')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def run_it(self, *words):
        done = shell(f'{linux(self.folder)}/try ' + ' '.join(words))
        return done.returncode, done.stdout.decode('ascii').strip()

    def test_sha256_is_the_published_one(self):
        # FIPS 180-4's examples, the empty message, and lengths around the block's edge
        self.assertEqual(self.run_it('sha', b'abc'.hex()), (0, 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'))
        self.assertEqual(self.run_it('sha', b'abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq'.hex()),
                         (0, '248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1'))
        for count in (1, 55, 56, 57, 63, 64, 65, 119, 120, 128, 1000):
            data = bytes((7 * k + count) & 255 for k in range(count))
            self.assertEqual(self.run_it('sha', data.hex()), (0, hashlib.sha256(data).hexdigest()), count)

    def test_hmac_is_rfc_4231s(self):
        self.assertEqual(self.run_it('hmac', '0b' * 20, b'Hi There'.hex()), (0, 'b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7'))
        self.assertEqual(self.run_it('hmac', b'Jefe'.hex(), b'what do ya want for nothing?'.hex()), (0, '5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843'))
        long_key = 'aa' * 131                                 # a key longer than a block is hashed first
        self.assertEqual(self.run_it('hmac', long_key, b'Test Using Larger Than Block-Size Key - Hash Key First'.hex()),
                         (0, '60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54'))

    def test_the_mark_is_what_the_other_side_makes(self):
        # the editor's side (app/desktop/pi.js) and tools/hr_ask.py make it so: HMAC-SHA-256 of "hyperrig-pi-1" and the nonce, under the key
        for seed in (1, 2, 3):
            key, nonce = hashlib.sha256(bytes([seed])).digest(), hashlib.sha256(bytes([seed + 9])).digest()[:16]
            self.assertEqual(self.run_it('mark', key.hex(), nonce.hex()), (0, hmac.new(key, b'hyperrig-pi-1' + nonce, hashlib.sha256).hexdigest()))

    def test_a_key_file_is_64_digits_and_nothing_else(self):
        key = os.urandom(32).hex()
        for text, good in ((key + '\n', True), (key, True), (key.upper() + '\r\n', True), (key[:-2] + '\n', False), (key + '00\n', False), ('x' + key[1:] + '\n', False), ('', False)):
            (self.folder / 'key').write_bytes(text.encode('ascii'))
            code, said = self.run_it('file', '00', f'{linux(self.folder)}/key')
            self.assertEqual((code == 0, said.lower() if good else ''), (good, key if good else ''), repr(text[:8]))


if __name__ == '__main__':
    unittest.main()
