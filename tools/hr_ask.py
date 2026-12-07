"""Lines to the pedal's console on the network (platform/rpi/tools/hr_service.c), and what it answers.

    python -B tools/hr_ask.py HOST[:PORT] [--key FILE] LINE [LINE ...] [--quiet SECONDS]

Each LINE is sent as an editor sends it (one that begins with @ names a file with a line in each row); what comes back is printed until nothing has come for --quiet seconds (0.3 unless
told). The port is 5155 unless given. The service greets a connection and, unless it was started open, wants the mark of its
greeting under its key: --key names the file with that key (64 hexadecimal digits). The exit code is 1 when the connection
fails, the key is not taken, or a line gets no answer at all."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import socket
import sys
import time
from pathlib import Path

WHAT = b'hyperrig-pi-1'                                    # what a mark is of: this, then the nonce (platform/rpi/core/hrkey.c)


class Refused(OSError):
    pass


def mark(key, nonce):
    return hmac.new(key, WHAT + nonce, hashlib.sha256).digest()


def greeted(link, key, wait=5.0):
    """The service's greeting and, when it wants one, the mark under the key. Raises Refused."""
    link.settimeout(wait)
    got = b''
    while not got.endswith(b'\n'):
        piece = link.recv(1)
        if not piece:
            raise Refused('the service ended the connection: ' + got.decode('ascii', 'replace').strip())
        got += piece
    words = got.decode('ascii', 'replace').split()
    if words[:2] == ['HRPI', '0']:
        return
    if len(words) != 3 or words[:2] != ['HRPI', '1']:
        raise Refused('the service says: ' + ' '.join(words))
    if key is None:
        raise Refused('the service wants its key (--key FILE)')
    link.sendall(b'HRPI ' + mark(key, bytes.fromhex(words[2])).hex().encode('ascii') + b'\n')
    got = b''
    while not got.endswith(b'\n'):
        piece = link.recv(1)
        if not piece:
            break
        got += piece
    if got.strip() != b'HRPI ok':
        raise Refused('the key was not taken')


def ask(host, port, lines, quiet=0.3, wait=5.0, key=None):
    """What the console answers to each line: a list of texts. A line without any answer within `wait` seconds gives ''."""
    answers = []
    with socket.create_connection((host, port), timeout=wait) as link:
        greeted(link, key, wait)
        for line in lines:
            link.sendall(line.encode('ascii') + b'\n')
            got, last, began = b'', None, time.monotonic()
            link.settimeout(0.05)
            while True:
                try:
                    piece = link.recv(65536)
                    if not piece:
                        break
                    got += piece
                    last = time.monotonic()
                except (socket.timeout, BlockingIOError):
                    now = time.monotonic()
                    if (last is not None and now - last >= quiet) or (last is None and now - began >= wait):
                        break
            answers.append(got.decode('ascii', 'replace'))
    return answers


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('host')
    parser.add_argument('lines', nargs='+')
    parser.add_argument('--quiet', type=float, default=0.3)
    parser.add_argument('--key', type=Path)
    args = parser.parse_args(argv)
    args.lines = [row for line in args.lines for row in (Path(line[1:]).read_text(encoding='ascii').splitlines() if line.startswith('@') else [line]) if row]
    host, _, port = args.host.partition(':')
    try:
        key = bytes.fromhex(args.key.read_text(encoding='ascii').strip()) if args.key else None
        answers = ask(host, int(port or 5155), args.lines, args.quiet, key=key)
    except (OSError, ValueError) as error:
        print(f'no connection to {args.host}: {error}')
        return 1
    silent = 0
    for line, answer in zip(args.lines, answers):
        print(f'> {line}')
        for row in answer.splitlines():
            print(f'  {row}')
        silent += not answer
    return 1 if silent else 0


if __name__ == '__main__':
    raise SystemExit(main())
