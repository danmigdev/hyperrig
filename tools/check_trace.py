"""Run one check or build with a record of what it reads, for tools/run_checks.py.

    python -B tools/check_trace.py RECORD tools/check_mini_midi.py build/v70
    python -B tools/check_trace.py RECORD -m pytest -q tests

What is recorded, through Python's audit hooks (PEP 578), in RECORD (JSON): every file the process opens to read (its imports with the
rest), every directory it lists, the files it writes, and the command lines of the programs it starts, with their working directories.
tools/run_checks.py turns these into the inputs of the check. Nothing here changes what the check does or what it answers."""
from __future__ import annotations

import atexit
import json
import os
import re
import runpy
import sys

WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def text(value):
    return os.fsdecode(value) if isinstance(value, (bytes, os.PathLike)) else str(value)


def split(line):
    """A command line as Windows gives it to Popen's audit (one string), back into its arguments: quoted ones whole."""
    return [m.group(1).replace('\\"', '"') if m.group(1) is not None else m.group(2) for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|(\S+)', line)]


def main():
    record, rest = sys.argv[1], sys.argv[2:]
    read, written, listed, started = set(), set(), set(), []

    def hook(event, args):
        try:
            if event == 'open':
                path, mode, flags = args
                if isinstance(path, int) or path is None:
                    return
                where = os.path.abspath(text(path))
                if (mode and any(c in mode for c in 'wax+')) or (flags and flags & WRITES):
                    written.add(where)
                else:
                    read.add(where)
            elif event in ('os.listdir', 'os.scandir'):
                path = args[0]
                if not isinstance(path, int):
                    listed.add(os.path.abspath(text(path) if path is not None else '.'))
            elif event == 'subprocess.Popen':
                executable, argv, cwd, _ = args
                items = argv if isinstance(argv, (list, tuple)) else split(text(argv))
                started.append({'argv': [text(a) for a in items], 'cwd': os.path.abspath(text(cwd)) if cwd else os.getcwd(),
                                'executable': text(executable) if executable else None})
        except Exception:                       # a record is never a reason for the check to fail
            pass

    def keep():
        with open(record, 'w', encoding='utf-8') as f:     # opened after the hook: this write is recorded, and is left out below
            json.dump({'read': sorted(read - written), 'written': sorted(written), 'listed': sorted(listed), 'started': started,
                       'cwd': os.getcwd()}, f, indent=1)

    sys.addaudithook(hook)
    atexit.register(keep)
    if rest[0] == '-m':
        sys.argv = [rest[1], *rest[2:]]
        sys.path[0] = os.getcwd()                         # as python -m does
        runpy.run_module(rest[1], run_name='__main__', alter_sys=True)
    else:
        sys.argv = rest
        sys.path[0] = os.path.dirname(os.path.abspath(rest[0]))
        runpy.run_path(rest[0], run_name='__main__')


if __name__ == '__main__':
    main()
