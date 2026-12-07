"""Lines to the pedal's console on the network (platform/rpi/tools/hr_service.c), and what it answers.

    python -B tools/hr_ask.py HOST[:PORT] LINE [LINE ...] [--quiet SECONDS]

Each LINE is sent as an editor sends it; what comes back is printed until nothing has come for --quiet seconds (0.3 unless
told). The port is 5155 unless given. The exit code is 1 when the connection fails or a line gets no answer at all."""
from __future__ import annotations

import argparse
import socket
import sys
import time


def ask(host, port, lines, quiet=0.3, wait=5.0):
    """What the console answers to each line: a list of texts. A line without any answer within `wait` seconds gives ''."""
    answers = []
    with socket.create_connection((host, port), timeout=wait) as link:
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
    args = parser.parse_args(argv)
    host, _, port = args.host.partition(':')
    try:
        answers = ask(host, int(port or 5155), args.lines, args.quiet)
    except OSError as error:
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
