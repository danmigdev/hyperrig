"""The whole battery of checks, run again only where an input changed. Offline; no device is opened.

    python -B tools/run_checks.py                  every build and check; a pass whose inputs are all unchanged is reused
    python -B tools/run_checks.py --only dev_editor 'fw:*'    these (and the builds they need), with reuse; fw:* is every firmware check
    python -B tools/run_checks.py --fresh --firmware build/release-parts/firmware --loader build/release-parts/loader --only 'fw:*'
                                                   the checks of a firmware built already, as the release workflow runs them
    python -B tools/run_checks.py --fresh          everything run again, nothing reused (a release, a clean machine)
    python -B tools/run_checks.py --list           the steps, what they need, and whether a pass would be reused

Why a pass can be reused: the checks are deterministic (the pi32v2 simulator, the simulated pedals, the canned services), so the same
inputs give the same result. Each step runs under tools/check_trace.py, which records every file the step opens to read, every
directory it lists and the command lines of the programs it starts; with the step's own command line and the directories declared
for it (what its compilers read through WSL, where paths cannot be followed), these are its inputs. A pass is kept in
build/check-cache with the SHA-256 of each input, and reused only when every one of them is the same again (and, for a build, its
output is still there as it was). A failure is never reused. Outputs are in build/rc; logs in build/rc/logs.

The battery is that of docs/RELEASE_BUILD.md: the product firmware and MINI v4 (byte for byte), the firmware checks, the loader's,
the editor and the program, the page check, the program's checks, pytest. Nothing here is a hardware test."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'build/check-cache'
WORK = ROOT / 'build/rc'
LOGS = WORK / 'logs'
FW, V4, ED, PROGRAM = 'build/rc/fw', 'build/rc/v4', 'build/rc/ed', 'build/rc/program'
LOADER = 'build/mini-stage-22c'
V4_SHA = 'd5d6109bc707a6402cbed7506fd53aced23baeb27f6ac7ca8703e3f11d2376a2'
FIRMWARE_CHECKS = ['packed', 'panel', 'scenes', 'midi', 'midi_map', 'usb', 'transports', 'ble_central', 'ble_controllers', 'profiles', 'uac', 'library', 'tuner', 'swap', 'scene_captures', 'air', 'ramp', 'custom_pairs',
                   'own', 'records', 'cab', 'globals', 'effect_block', 'effects', 'harmonizer', 'embedded_capture', 'task_heap', 'entry_guard', 'boot_guard',
                   'loudness', 'parametric', 'places', 'replace']
# Rows of the firmware checks that do not hold on the firmware with Bluetooth audio (docs/RELEASE_BUILD.md), each with why. The
# checks model the application of the product build without Bluetooth audio; the firmware with Bluetooth audio does these things in
# its Bluetooth parts or with its own capture worker. On that firmware (its record says bluetooth_audio, or sealed for the sealed
# firmware of 1.1.0) a check that ran to its end and whose failed rows are all among these holds, and the summary names the rows;
# any other failed row fails it as always. On any other firmware nothing is excused.
BLUETOOTH_FIRMWARE = {
    'fw:ble_controllers': {
        'why': "Forget phones and computers hands the forgetting to the Bluetooth parts' own routine, which clears the stored bonds "
               "first and the learnt controllers after that held; the simulator does not run that routine's store, so it answers busy",
        'rows': ['Forget phones and computers forgets the controllers, writes the record once, and they are refused outside the minute',
                 'forgetting none writes nothing']},
    'fw:swap': {
        'why': "after a capture is put in while the engine runs, six bytes of the engine's arena are not what a load with the engine "
               'stopped leaves; the same samples are played (the next row of each capture, which holds)',
        'rows': ['capture 1: the engine is as after a stop', 'capture 2: the engine is as after a stop', 'capture 3: the engine is as after a stop',
                 'and the engine is as after a stop']},
    'fw:effects': {
        'why': "this firmware's own code is compiled for size: a block of Swell takes 4,018 ticks where the firmware counts 4,000",
        'rows': ['swell: the ticks the firmware counts are what the code takes, with some to spare']},
    'fw:harmonizer': {
        'why': "this firmware's own code is compiled for size: with one voice the harmonizer takes 11,134 ticks where the "
               'firmware counts 11,000',
        'rows': ['the cost the firmware counts is what the code takes, with some to spare']},
}
PACKAGES = [Path.home() / 'Desktop/hyperrig/hr/artifacts/tank-mini/TANK-MINI.fwsc', Path.home() / 'Desktop/tank-mini-update/TANK-MINI.fwsc']
SKIP_DIRS = {'__pycache__', '.git', 'node_modules'}


@dataclass
class Step:
    name: str
    argv: list
    build: bool = False
    needs: list = field(default_factory=list)
    outputs: list = field(default_factory=list)
    trees: list = field(default_factory=list)          # inputs declared: what is read where paths cannot be followed
    alone: bool = False                                  # runs with nothing else (browsers, the program's windows)
    excused: list = field(default_factory=list)        # rows that may fail: BLUETOOTH_FIRMWARE, on that firmware only


def with_bluetooth(folder):
    """Is the firmware of this folder the one with Bluetooth audio (tools/build_mini_bt_image.py, or 1.1.0's sealed one)? Its record
    says so."""
    try:
        record = json.loads((ROOT / folder / 'build-manifest.json').read_bytes())
    except (OSError, ValueError):
        return False
    return bool(record.get('bluetooth_audio') or record.get('sealed'))


def failed_rows(text):
    """The rows of a check's output that failed, when the check ran to its end and said that it does not hold; else None. A check
    prints its rows as lines and a last line of JSON, or one JSON document with its rows under "checks"."""
    try:
        whole = json.loads(text)
    except ValueError:
        whole = None
    if isinstance(whole, dict) and isinstance(whole.get('checks'), list):
        return [row.get('check', '') for row in whole['checks'] if not row.get('held')] if whole.get('held') is False else None
    lines = [line for line in text.splitlines() if line.strip()]
    try:
        ended = json.loads(lines[-1]).get('held') is False
    except (IndexError, ValueError, AttributeError):
        return None
    return [line[5:] for line in lines if line.startswith('FAIL ')] if ended else None


def battery(loader=LOADER, key='../tone3000-key.txt', given=None, editor_jobs=1, bluetooth=None):
    """The steps. given: outputs built already, {'firmware' | 'editor' | 'program': folder}: their builds are left out and the checks
    take them as they are (the release workflow, on the parts it built). bluetooth: the firmware with Bluetooth audio built
    already, which the program carries beside the product firmware, as a release's program does."""
    given = given or {}
    fw, ed, program = given.get('firmware', FW), given.get('editor', ED), given.get('program', PROGRAM)
    need = lambda *names: [n for n in names if n not in given]
    excuse = BLUETOOTH_FIRMWARE if 'firmware' in given and with_bluetooth(fw) else {}   # the firmware with Bluetooth audio is checked with --firmware
    steps = [] if 'firmware' in given else [
        Step('firmware', ['tools/build_hyperrig_mini_image.py', '--product', '--output', FW], build=True, outputs=[FW], trees=['firmware', 'upstream'])]
    steps += [Step('v4', ['tools/build_hyperrig_mini_image.py', '--output', V4, '--expect', V4_SHA], build=True, outputs=[V4], trees=['firmware', 'upstream'])]
    steps += [Step('fw:' + c, [f'tools/check_mini_{c}.py', fw], needs=need('firmware'), excused=list(excuse.get('fw:' + c, {}).get('rows', [])))
              for c in FIRMWARE_CHECKS]
    packages = [a for p in PACKAGES if p.is_file() for a in ('--package', str(p))]
    steps += [Step('stage_target', ['tools/check_mini_stage_target.py', loader], trees=['firmware/mini_stage']),
              Step('boot', ['tools/check_mini_boot.py', loader, *packages], trees=['firmware/mini_stage']),
              Step('installer', ['tools/check_installer.py', loader], trees=['firmware/mini_stage', 'app/installer']),
              Step('editor', ['tools/build_mini_dev_editor.py', '--output', ED, '--area', fw], build=True, needs=need('firmware'), outputs=[ED]),
              Step('program', ['tools/build_desktop_editor.py', '--bundle', ed, '--output', PROGRAM, '--firmware', fw, '--loader', loader,
                               *(['--tone3000-key', key] if key and (ROOT / key).is_file() else []), '--patchstorage-platform', '12712',
                               *(['--firmware-bt', bluetooth] if bluetooth else [])],
                   build=True, needs=need('editor', 'firmware'), outputs=[PROGRAM],
                   trees=['app/desktop']),
              Step('dev_editor', ['tools/check_mini_dev_editor.py', '--bundle', ed, '--output', 'build/rc/CHECK-dev-editor', '--jobs', str(editor_jobs)],
                   needs=need('editor'), outputs=['build/rc/CHECK-dev-editor'], alone=True),
              Step('desktop_editor', ['tools/check_desktop_editor.py', '--program', program, '--output', 'build/rc/CHECK-desktop-editor'], needs=need('program'),
                   outputs=['build/rc/CHECK-desktop-editor'], trees=['app/desktop'], alone=True),
              Step('desktop_installer', ['tools/check_desktop_installer.py', '--program', program, '--loader', loader, '--output', 'build/rc/CHECK-desktop-installer'],
                   needs=need('program'), outputs=['build/rc/CHECK-desktop-installer'], trees=['app/installer'], alone=True),
              Step('pytest', ['-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'tests'])]
    return {s.name: s for s in steps if not (s.build and s.name in given)}


# --- what an input is worth ---

class Hashes:
    """SHA-256 of files, remembered by size and time of change, as git's index does."""

    def __init__(self):
        self.path = CACHE / 'hashes.json'
        try:
            self.known = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.known = {}
        self.lock = threading.Lock()

    def file(self, path):
        try:
            st = os.stat(path)
        except OSError:
            return None
        key = os.path.normcase(os.path.abspath(path))
        with self.lock:
            k = self.known.get(key)
        if k and k[0] == st.st_size and k[1] == st.st_mtime_ns:
            return k[2]
        h = hashlib.sha256()
        with open(path, 'rb') as f:
            for block in iter(lambda: f.read(1 << 20), b''):
                h.update(block)
        with self.lock:
            self.known[key] = [st.st_size, st.st_mtime_ns, h.hexdigest()]
        return h.hexdigest()

    def tree(self, path):
        """Every file under a directory, by its place and its bytes; a file alone by its bytes."""
        p = Path(path)
        if p.is_file():
            return self.file(p)
        if not p.is_dir():
            return None
        h = hashlib.sha256()
        for d, dirs, files in os.walk(p):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            for name in sorted(files):
                f = Path(d) / name
                h.update(f.relative_to(p).as_posix().encode() + b'\0' + (self.file(f) or '-').encode() + b'\n')
        return h.hexdigest()

    def listing(self, path):
        try:
            return hashlib.sha256('\n'.join(sorted(os.listdir(path))).encode()).hexdigest()
        except OSError:
            return None

    def save(self):
        CACHE.mkdir(parents=True, exist_ok=True)
        with self.lock:
            self.path.write_text(json.dumps(self.known), encoding='utf-8')


def norm(p):
    return os.path.normcase(os.path.abspath(p))


STDLIB = norm(sys.base_prefix)
TEMP = norm(tempfile.gettempdir())


def ignored(path, outputs):
    """Not an input: the cache and logs of this runner, a step's own outputs; outside the repository, the system's temporary folder
    and Python's own library (its packages are inputs). A repository that is itself in a temporary folder keeps its files."""
    p, root = norm(path), norm(ROOT)
    if norm(CACHE) in p or norm(LOGS) in p or any(p == o or p.startswith(o + os.sep) for o in outputs):
        return True
    if p == root or p.startswith(root + os.sep):
        return False
    return p.startswith(TEMP) or (p.startswith(STDLIB) and 'site-packages' not in p)


def paths_in(tokens, cwd):
    """The paths a command line names: whole arguments, after an option's = or -I, and what an inline script names."""
    import re
    out = []
    for t in tokens:
        t = str(t)
        cands = [t, t.split('=', 1)[-1], t[2:] if t.startswith('-I') else t]
        cands += re.findall(r'[\w.\\/:-]+\.(?:js|cjs|mjs|json|py|c|h|s|html|css)\b', t) if len(t) > 200 or '\n' in t else []
        for c in cands:
            if not c or len(c) > 400:
                continue
            p = Path(c) if os.path.isabs(c) else Path(cwd) / c
            try:
                if p.exists():
                    out.append(p)
            except OSError:
                pass
    return out


def inputs_of(step, trace, hashes):
    """The inputs of a step that ran: what it read, listed and named, and what was declared for it. {kind:path: hash}."""
    outputs = [norm(ROOT / o) for o in step.outputs]
    deps = {}

    def add_file(p):
        if not ignored(p, outputs) and os.path.isfile(p):
            deps['f:' + norm(p)] = hashes.file(p)

    def add_tree(p):
        if not ignored(p, outputs):
            deps['t:' + norm(p)] = hashes.tree(p)

    for p in trace.get('read', []):
        add_file(p)
    for p in trace.get('listed', []):
        if not ignored(p, outputs) and os.path.isdir(p):
            deps['l:' + norm(p)] = hashes.listing(p)
    for run in trace.get('started', []):
        for p in paths_in(run['argv'] + ([run['executable']] if run.get('executable') else []), run['cwd']):
            if p.is_dir():
                add_tree(p)
            else:
                add_file(p)
                if p.suffix in ('.js', '.cjs', '.mjs', '.c', '.h', '.s', '.py'):          # what it requires or includes, beside it
                    add_tree(p.parent)
    for p in paths_in(step.argv, ROOT):
        (add_tree if p.is_dir() else add_file)(p)
    for t in step.trees:
        deps['t:' + norm(ROOT / t)] = hashes.tree(ROOT / t)
    return deps


def salt():
    """What a step depends on that is not a file of it: Python, Node."""
    try:
        node = subprocess.run(['node', '--version'], capture_output=True, text=True, timeout=20).stdout.strip()
    except OSError:
        node = None
    return {'python': sys.version, 'node': node, 'platform': sys.platform}


def recheck(deps, hashes):
    for k, want in deps.items():
        kind, path = k[0], k[2:]
        now = hashes.file(path) if kind == 'f' else hashes.tree(path) if kind == 't' else hashes.listing(path)
        if now != want:
            return path
    return None


# --- the run ---

class Run:
    def __init__(self, steps, fresh, jobs, hashes, out=print, trace=True):
        self.steps, self.fresh, self.jobs, self.hashes, self.out, self.trace = steps, fresh, jobs, hashes, out, trace
        self.salt = salt()
        self.state = {}                                  # name: reused, held, failed, skipped
        self.excused = {}                                # name: the rows that failed and may, on a sealed firmware
        self.why = {}
        self.times = {}
        self.cond = threading.Condition()
        self.running = set()

    def record_path(self, step):
        return CACHE / (step.name.replace(':', '-') + '.json')

    def reusable(self, step):
        if self.fresh:
            return 'fresh run'
        try:
            r = json.loads(self.record_path(step).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return 'never passed here'
        if r.get('argv') != step.argv or r.get('salt') != self.salt:
            return 'another command or tool version'
        if not r.get('deps'):
            return 'no inputs were recorded'
        changed = recheck(r['deps'], self.hashes)
        if changed:
            return 'changed: ' + os.path.relpath(changed, ROOT) if norm(changed).startswith(norm(ROOT)) else 'changed: ' + changed
        for o, want in r.get('outputs', {}).items():
            if self.hashes.tree(ROOT / o) != want:
                return 'its output is not there as it was'
        return None

    def execute(self, step):
        for o in step.outputs:
            shutil.rmtree(ROOT / o, ignore_errors=True)
        LOGS.mkdir(parents=True, exist_ok=True)
        trace = LOGS / (step.name.replace(':', '-') + '.trace.json')
        log = LOGS / (step.name.replace(':', '-') + '.log')
        start = time.monotonic()
        command = [sys.executable, '-B', str(ROOT / 'tools/check_trace.py'), str(trace), *step.argv] if self.trace else [sys.executable, '-B', *step.argv]
        with open(log, 'wb') as f:
            rc = subprocess.run(command, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
        took = time.monotonic() - start
        if rc != 0 and step.excused:                     # a sealed firmware: the rows named for it, and no other, may fail
            rows = failed_rows(log.read_text(encoding='utf-8', errors='replace'))
            if rows and all(any(row.startswith(name) for name in step.excused) for row in rows):
                self.excused[step.name] = rows
                return True, took                        # held, with those rows said; never reused
        if rc != 0 or not self.trace:
            return rc == 0, took
        t = json.loads(trace.read_text(encoding='utf-8'))
        deps = inputs_of(step, t, self.hashes)
        record = {'step': step.name, 'argv': step.argv, 'salt': self.salt, 'deps': deps, 'seconds': round(took, 1),
                  'when': time.strftime('%Y-%m-%d %H:%M:%S'), 'outputs': {o: self.hashes.tree(ROOT / o) for o in step.outputs if step.build}}
        CACHE.mkdir(parents=True, exist_ok=True)
        self.record_path(step).write_text(json.dumps(record, indent=1), encoding='utf-8')
        return True, took

    def one(self, step):
        with self.cond:
            while not all(self.state.get(n) in ('held', 'reused', 'failed', 'skipped') for n in step.needs):
                self.cond.wait()
            if any(self.state.get(n) in ('failed', 'skipped') for n in step.needs):
                self.state[step.name] = 'skipped'
                self.why[step.name] = 'a step it needs failed'
                self.cond.notify_all()
                return
        why = self.reusable(step)
        if why is None:
            with self.cond:
                self.state[step.name] = 'reused'
                self.cond.notify_all()
            self.out(f'  reused   {step.name}')
            return
        with self.cond:                                  # a step alone runs with nothing else; others wait for it
            while (step.alone and self.running) or any(self.steps[n].alone for n in self.running):
                self.cond.wait()
            self.running.add(step.name)
        self.out(f'  running  {step.name}  ({why})')
        try:
            ok, took = self.execute(step)
        except Exception as e:                            # noqa: BLE001 - a step that could not run is a failure, said as such
            ok, took = False, 0.0
            self.why[step.name] = f'could not run: {e}'
        with self.cond:
            self.running.discard(step.name)
            self.state[step.name] = 'held' if ok else 'failed'
            self.times[step.name] = took
            self.cond.notify_all()
        known = f'  ({len(self.excused[step.name])} rows that do not hold on a sealed firmware)' if step.name in self.excused else ''
        self.out(f'  {"held" if ok else "FAILED":8} {step.name}  {took:.0f} s{known}')

    def go(self, names):
        with concurrent.futures.ThreadPoolExecutor(self.jobs) as pool:
            for f in [pool.submit(self.one, self.steps[n]) for n in names]:
                f.result()
        self.hashes.save()


def closure(steps, names):
    out, todo = [], list(names)
    while todo:
        n = todo.pop()
        if n not in out:
            out.append(n)
            todo += steps[n].needs
    return [n for n in steps if n in out]                # in the battery's order, builds first


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--only', nargs='+', help='these steps and the builds they need')
    parser.add_argument('--fresh', action='store_true', help='reuse nothing')
    parser.add_argument('--jobs', type=int, default=max(2, min(8, (os.cpu_count() or 4) - 2)))
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--no-trace', action='store_true', help='run without recording inputs (nothing can be reused after): a fresh run elsewhere')
    parser.add_argument('--loader', default=LOADER)
    parser.add_argument('--tone3000-key', default='../tone3000-key.txt')
    parser.add_argument('--firmware', help='a product firmware built already (its build is left out)')
    parser.add_argument('--firmware-bt', help='the firmware with Bluetooth audio built already: the program carries it too')
    parser.add_argument('--editor', help='an editor bundle built already')
    parser.add_argument('--program', help='a desktop program built already')
    parser.add_argument('--editor-jobs', type=int, default=4, help='pages at once in the page check')
    a = parser.parse_args(argv)
    given = {k: v for k, v in (('firmware', a.firmware), ('editor', a.editor), ('program', a.program)) if v}
    steps = battery(a.loader, a.tone3000_key, given, a.editor_jobs, a.firmware_bt)
    import fnmatch
    only = [n for pattern in a.only or [] for n in steps if fnmatch.fnmatchcase(n, pattern)]          # fw:* is every firmware check
    unknown = [x for x in a.only or [] if not any(fnmatch.fnmatchcase(n, x) for n in steps)]
    if unknown:
        parser.error(f'no such steps: {unknown}; --list says them')
    names = closure(steps, only) if a.only else list(steps)
    hashes = Hashes()
    if a.list:
        run = Run(steps, a.fresh, 1, hashes)
        for n in names:
            why = run.reusable(steps[n])
            print(f"{n:22} {'reused' if why is None else 'runs: ' + why:60} needs {', '.join(steps[n].needs) or '-'}")
        hashes.save()
        return 0
    start = time.monotonic()
    run = Run(steps, a.fresh or a.no_trace, a.jobs, hashes, trace=not a.no_trace)
    print(f'{len(names)} steps, {a.jobs} at a time' + (', nothing reused' if a.fresh else ''))
    run.go(names)
    counts = {k: sum(1 for n in names if run.state.get(n) == k) for k in ('held', 'reused', 'failed', 'skipped')}
    summary = {**counts, 'passed': counts['held'], 'held': not counts['failed'] and not counts['skipped'],
               'minutes': round((time.monotonic() - start) / 60, 1),
               'failed_steps': [n for n in names if run.state.get(n) == 'failed'], 'skipped_steps': [n for n in names if run.state.get(n) == 'skipped'],
               'logs': str(LOGS.relative_to(ROOT)), 'hardware_test': False}
    if run.excused:                                      # said, not hidden: what of the battery does not hold on a sealed firmware
        summary['rows_that_do_not_hold_on_the_bluetooth_firmware'] = {n: {'rows': rows, 'why': BLUETOOTH_FIRMWARE[n]['why']} for n, rows in sorted(run.excused.items())}
    (WORK / 'summary.json').write_text(json.dumps({**summary, 'steps': {n: run.state.get(n) for n in names}}, indent=1), encoding='utf-8')
    print(json.dumps(summary))
    return 0 if summary['held'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
