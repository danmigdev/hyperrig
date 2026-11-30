"""tools/run_checks.py: a pass is reused only while every input of its step is the same; a failure never is."""
import json
import shutil
import sys
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import run_checks as rc  # noqa: E402


class Reuse(unittest.TestCase):
    def setUp(self):
        # under build/, not the system's temporary folder, which the runner leaves out of a step's inputs
        self.dir = ROOT / 'build' / f'test-run-checks-{uuid.uuid4().hex[:8]}'
        self.dir.mkdir(parents=True)
        self.patches = [mock.patch.object(rc, 'CACHE', self.dir / 'cache'), mock.patch.object(rc, 'WORK', self.dir / 'rc'),
                        mock.patch.object(rc, 'LOGS', self.dir / 'rc/logs')]
        for p in self.patches:
            p.start()
        work = self.dir / 'work'                         # the step's own folder, apart from the cache: the import system lists it
        work.mkdir()
        self.data, self.named, self.script = work / 'data.txt', work / 'named.txt', work / 'step.py'
        self.data.write_text('one')
        self.named.write_text('first')
        # a step that reads a file, starts a program that is given another, and holds unless the first says "fail"
        self.script.write_text(
            'import subprocess, sys\n'
            f'text = open({str(self.data)!r}).read()\n'
            f'subprocess.run([sys.executable, "-c", "pass", {str(self.named)!r}])\n'
            'raise SystemExit(1 if text == "fail" else 0)\n')
        self.steps = {'s': rc.Step('s', [str(self.script.relative_to(ROOT))])}

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_once(self, fresh=False):
        said = []
        run = rc.Run(self.steps, fresh, 1, rc.Hashes(), out=said.append)
        run.go(['s'])
        return run.state['s']

    def test_reused_only_while_inputs_are_the_same(self):
        self.assertEqual(self.run_once(), 'held')
        record = json.loads((self.dir / 'cache/s.json').read_text())
        self.assertIn('f:' + rc.norm(self.data), record['deps'])
        self.assertIn('f:' + rc.norm(self.named), record['deps'], 'a file given to a program the step started')
        self.assertEqual(self.run_once(), 'reused')
        self.assertEqual(self.run_once(fresh=True), 'held', 'a fresh run reuses nothing')
        self.named.write_text('second')
        self.assertEqual(self.run_once(), 'held', 'a file given to a program changed')
        self.assertEqual(self.run_once(), 'reused')
        self.data.write_text('fail')
        self.assertEqual(self.run_once(), 'failed')
        self.assertEqual(self.run_once(), 'failed', 'a failure is never reused')
        self.data.write_text('one')
        self.assertEqual(self.run_once(), 'reused', 'back to the inputs of the last pass')

    def test_a_step_after_a_failure_is_skipped(self):
        self.data.write_text('fail')
        self.steps['t'] = rc.Step('t', [str(self.script.relative_to(ROOT))], needs=['s'])
        run = rc.Run(self.steps, False, 2, rc.Hashes(), out=lambda *_: None)
        run.go(['s', 't'])
        self.assertEqual((run.state['s'], run.state['t']), ('failed', 'skipped'))

    def test_main_fails_when_a_pass_is_followed_by_a_failure(self):
        steps = {'pass': rc.Step('pass', ['-c', 'pass']),
                 'fail': rc.Step('fail', ['-c', 'raise SystemExit(1)']),
                 'skip': rc.Step('skip', ['-c', 'pass'], needs=['fail'])}
        with mock.patch.object(rc, 'battery', return_value=steps), mock.patch('builtins.print'):
            self.assertEqual(rc.main(['--fresh', '--no-trace', '--jobs', '1']), 1)
        summary = json.loads((rc.WORK / 'summary.json').read_text())
        self.assertIs(summary['held'], False)
        self.assertEqual((summary['passed'], summary['failed'], summary['skipped']), (1, 1, 1))

    def test_the_battery(self):
        steps = rc.battery()
        self.assertEqual(sum(1 for n in steps if n.startswith('fw:')), len(rc.FIRMWARE_CHECKS))
        self.assertEqual(rc.closure(steps, ['desktop_editor']), ['firmware', 'editor', 'program', 'desktop_editor'])
        for s in steps.values():
            self.assertTrue(all(n in steps for n in s.needs), s.name)


if __name__ == '__main__':
    unittest.main()
