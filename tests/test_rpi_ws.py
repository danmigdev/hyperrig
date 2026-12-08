"""WebSocket for a HyperRig on a Raspberry Pi (platform/rpi/core/hrws.c): SHA-1 against its published vectors and Python's own,
the handshake's answer as RFC 6455 has it, who is refused, and a client's frames read in every length form. Runs on a PC: no
Raspberry Pi, no network."""
from __future__ import annotations

import base64
import hashlib
import os
import shutil
import struct
import tempfile
import unittest
from pathlib import Path

from test_rpi_core import PLATFORM, linux, shell, tools

PROGRAM = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hrws.h"
static size_t unhex(const char *t, uint8_t *to)
{
    size_t n = strlen(t) / 2, i;
    for (i = 0; i < n; ++i) {
        unsigned v;
        sscanf(t + 2 * i, "%2x", &v);
        to[i] = (uint8_t)v;
    }
    return n;
}
static uint8_t in[300000], out[300000];
int main(int argc, char **argv)
{
    if (!strcmp(argv[1], "sha1")) {
        uint8_t d[20];
        size_t n = unhex(argv[2], in);
        int i;
        hr_sha1(in, n, d);
        for (i = 0; i < 20; ++i)
            printf("%02x", d[i]);
        printf("\n");
        return 0;
    }
    if (!strcmp(argv[1], "shake")) {                    /* the request comes from a file: its lines end with CR LF */
        char request[4096], answer[512];
        FILE *f = fopen(argv[2], "rb");
        size_t n = fread(request, 1, sizeof request - 1, f);
        int said;
        request[n] = 0;
        fclose(f);
        said = hr_ws_handshake(request, "/hyperrig", "https://localhost\0http://localhost\0http://localhost:\0", answer);
        printf("%d %s", said, answer);
        return 0;
    }
    if (!strcmp(argv[1], "frame")) {                    /* frame FILE ROOM: what is read of the file's bytes */
        FILE *f = fopen(argv[2], "rb");
        size_t n = fread(in, 1, sizeof in, f), size = 0;
        int opcode = -1;
        long took = hr_ws_frame(in, n, out, (size_t)atol(argv[3]), &size, &opcode);
        size_t i;
        fclose(f);
        printf("%ld %d %zu ", took, opcode, size);
        for (i = 0; took > 0 && i < size && i < 64; ++i)
            printf("%02x", out[i]);
        printf("\n");
        return 0;
    }
    if (!strcmp(argv[1], "head")) {
        uint8_t head[10];
        int n = hr_ws_head(head, (size_t)atol(argv[2]), atoi(argv[3])), i;
        for (i = 0; i < n; ++i)
            printf("%02x", head[i]);
        printf("\n");
        return 0;
    }
    return 2;
}
'''


def masked(payload, opcode=2, final=True, mask=b'\x37\xfa\x21\x3d', reserved=0, unmasked=False):
    """A client's frame, as RFC 6455 has it."""
    first = (0x80 if final else 0) | reserved | opcode
    n = len(payload)
    flag = 0 if unmasked else 0x80
    head = bytes([first, flag | n]) if n < 126 else bytes([first, flag | 126]) + struct.pack('>H', n) if n < 65536 else bytes([first, flag | 127]) + struct.pack('>Q', n)
    if unmasked:
        return head + payload
    return head + mask + bytes(b ^ mask[k & 3] for k, b in enumerate(payload))


@unittest.skipUnless(tools(), 'no C compiler for Linux here (on Windows: WSL)')
class WebSocket(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='hr-ws-', dir=Path(__file__).resolve().parents[1] / 'build'))
        (cls.folder / 'try.c').write_bytes(PROGRAM.encode('ascii'))
        here, core = linux(cls.folder), linux(PLATFORM / 'core')
        built = shell(f'cc -O2 -std=c11 -D_DEFAULT_SOURCE -Wall -Wextra -I{core} -o {here}/try {here}/try.c {core}/hrws.c')
        assert built.returncode == 0, built.stderr.decode('utf-8', 'replace')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def run_it(self, *words):
        done = shell(f'{linux(self.folder)}/try ' + ' '.join(words))
        return done.stdout.decode('ascii', 'replace')

    def frame(self, data, room):
        """What the C reads of the bytes: (took, opcode, size, the first 64 bytes of the payload in hexadecimal)."""
        (self.folder / 'frame').write_bytes(data)
        parts = self.run_it('frame', f'{linux(self.folder)}/frame', str(room)).split()
        return int(parts[0]), int(parts[1]), int(parts[2]), parts[3] if len(parts) > 3 else ''

    def shake(self, lines):
        (self.folder / 'request').write_bytes(('\r\n'.join(lines) + '\r\n\r\n').encode('ascii'))
        said = self.run_it('shake', f'{linux(self.folder)}/request')
        return int(said.split(' ', 1)[0]), said.split(' ', 1)[1]

    def test_sha1_is_the_published_one(self):
        self.assertEqual(self.run_it('sha1', b'abc'.hex()).strip(), 'a9993e364706816aba3e25717850c26c9cd0d89d')
        self.assertEqual(self.run_it('sha1', b'abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq'.hex()).strip(), '84983e441c3bd26ebaae4aa1f95129e5e54670f1')
        for count in (0, 1, 55, 56, 57, 63, 64, 65, 119, 120, 128, 1000):
            data = bytes((11 * k + count) & 255 for k in range(count))
            self.assertEqual(self.run_it('sha1', data.hex() or '""').strip(), hashlib.sha1(data).hexdigest(), count)

    def test_the_handshake_answers_as_rfc_6455_has_it(self):
        base = ['GET /hyperrig HTTP/1.1', 'Host: hyperrig.local:5156', 'Upgrade: websocket', 'Connection: keep-alive, Upgrade', 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==',
                'Sec-WebSocket-Version: 13']
        said, answer = self.shake(base + ['Origin: https://localhost'])
        self.assertEqual(said, 0)
        self.assertTrue(answer.startswith('HTTP/1.1 101 '), answer)
        self.assertIn('\r\nSec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=\r\n', answer)             # RFC 6455's own example
        key = base64.b64encode(os.urandom(16)).decode('ascii')
        said, answer = self.shake(base[:4] + [f'sec-websocket-key:   {key}  ', 'SEC-WEBSOCKET-VERSION: 13'])            # names in any case; no origin: no page's
        want = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode('ascii')).digest()).decode('ascii')
        self.assertEqual((said, f'Sec-WebSocket-Accept: {want}\r\n' in answer), (0, True))
        self.assertEqual(self.shake(base + ['Origin: http://localhost:8123'])[0], 0)                    # an origin that ends with ':' takes any port

    def test_what_is_refused(self):
        base = ['Host: x', 'Upgrade: websocket', 'Connection: Upgrade', 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==', 'Sec-WebSocket-Version: 13']
        for first, more, code in (('GET /hyperrig HTTP/1.1', ['Origin: https://some.site.example'], '403'),     # a page of another site
                                  ('GET /hyperrig HTTP/1.1', ['Origin: http://localhost.example'], '403'),
                                  ('GET /hyperrig HTTP/1.1', ['Origin: http://localhost:80x'], '403'), ('GET /hyperrig HTTP/1.1', ['Origin: http://localhost:123456'], '403'),
                                  ('GET /hyperrig HTTP/1.1', ['Origin: https://localhost:8000'], '403'),
                                  ('GET /other HTTP/1.1', [], '404'), ('POST /hyperrig HTTP/1.1', [], '400'), ('GET /hyperrig HTTP/1.0', [], '400')):
            said, answer = self.shake([first] + base + more)
            self.assertEqual((said, answer.split(' ')[1]), (-1, code), (first, more))
        for missing in range(1, len(base)):
            said, answer = self.shake(['GET /hyperrig HTTP/1.1'] + base[:missing] + base[missing + 1:])
            self.assertEqual((said, answer.split(' ')[1]), (-1, '400'), base[missing])
        said, _ = self.shake(['GET /hyperrig HTTP/1.1'] + base[:-1] + ['Sec-WebSocket-Version: 8'])
        self.assertEqual(said, -1)

    def test_a_clients_frames_are_read_in_every_length_form(self):
        for size in (0, 1, 125, 126, 127, 65535, 65536, 70000):
            payload = bytes((k * 7 + size) & 255 for k in range(size))
            frame = masked(payload)
            self.assertEqual(self.frame(frame, 300000), (len(frame), 2, size, payload[:64].hex()), size)
            self.assertEqual(self.frame(frame[:-1], 300000)[0], 0, size)                         # not all there yet
            self.assertEqual(self.frame(frame + b'more', 300000)[0], len(frame), size)          # what comes behind it is not its

    def test_what_is_no_clients_frame(self):
        for frame, why in ((masked(b'x', unmasked=True), 'not masked'), (masked(b'x', reserved=0x40), 'a reserved bit'), (masked(b'x', opcode=9, final=False), 'a control frame in pieces'),
                           (masked(b'x' * 126, opcode=9), 'a control frame of more than 125'), (masked(b'x' * 200), 'more than the room')):
            self.assertEqual(self.frame(frame, 150)[0], -1, why)
        self.assertEqual(self.frame(masked(b'ping', opcode=9), 150), (len(masked(b'ping')), 9, 4, b'ping'.hex()))

    def test_a_servers_head(self):
        self.assertEqual(self.run_it('head', '5', '2').strip(), '8205')
        self.assertEqual(self.run_it('head', '125', '1').strip(), '817d')
        self.assertEqual(self.run_it('head', '126', '2').strip(), '827e007e')
        self.assertEqual(self.run_it('head', '65535', '2').strip(), '827effff')
        self.assertEqual(self.run_it('head', '65536', '2').strip(), '827f0000000000010000')
        self.assertEqual(self.run_it('head', '0', '8').strip(), '8800')


if __name__ == '__main__':
    unittest.main()
