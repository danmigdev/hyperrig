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

    def test_main_says_its_summary_when_every_step_is_reused(self):
        steps = {'s': self.steps['s']}
        with mock.patch.object(rc, 'battery', return_value=steps), mock.patch('builtins.print'):
            self.assertEqual(rc.main(['--jobs', '1']), 0)
            shutil.rmtree(rc.WORK)                          # a new machine with the passes of another: nothing has run here
            self.assertEqual(rc.main(['--jobs', '1']), 0)
        summary = json.loads((rc.WORK / 'summary.json').read_text())
        self.assertEqual((summary['reused'], summary['held']), (1, True))

    def test_what_a_step_compiles_for_itself_is_no_input(self):
        made = self.dir / 'made'
        made.mkdir()
        (made / 'program').write_bytes(b'compiled here')
        step = rc.Step('s', [], scratch=[str(made.relative_to(ROOT))])
        deps = rc.inputs_of(step, {'read': [str(made / 'program'), str(self.data)], 'started': [{'argv': [str(made / 'program')], 'cwd': str(ROOT)}]},
                            rc.Hashes())
        self.assertEqual(sorted(deps), ['f:' + rc.norm(self.data)])
        steps = rc.battery()
        self.assertEqual((steps['installer'].scratch, steps['pytest'].scratch), (['build/installer-host'], ['build/mini-stage-test']))

    def test_the_battery(self):
        steps = rc.battery()
        self.assertEqual(sum(1 for n in steps if n.startswith('fw:')), len(rc.FIRMWARE_CHECKS))
        self.assertEqual(steps['fw:packed'].argv, ['tools/check_mini_packed.py', rc.FW])
        self.assertEqual(rc.closure(steps, ['fw:packed']), ['firmware', 'fw:packed'])
        supplied = rc.battery(given={'firmware': 'build/packed-fixture'})
        self.assertEqual(supplied['fw:packed'].argv, ['tools/check_mini_packed.py', 'build/packed-fixture'])
        self.assertEqual(supplied['fw:packed'].needs, [])
        self.assertEqual(rc.closure(steps, ['desktop_editor']), ['firmware', 'editor', 'program', 'desktop_editor'])
        for s in steps.values():
            self.assertTrue(all(n in steps for n in s.needs), s.name)
        self.assertNotIn('--firmware-bt', steps['program'].argv)
        both = rc.battery(given={'firmware': 'build/f', 'editor': 'build/e'}, bluetooth='build/f-bt')['program'].argv
        self.assertEqual(both[both.index('--firmware-bt') + 1], 'build/f-bt', 'the program of the checks carries both, as a release does')

    def test_program_rebuild_uses_the_pi_package_when_supplied(self):
        self.assertNotIn('--rpi', rc.battery()['program'].argv)
        package = self.dir / 'hyperrig-rpi.tar.gz'
        package.write_bytes(b'first package')
        path = str(package.relative_to(ROOT))
        with mock.patch.object(rc, 'Run', wraps=rc.Run) as run, mock.patch('builtins.print'):
            self.assertEqual(rc.main(['--list', '--firmware', 'build/f', '--editor', 'build/e', '--rpi', path, '--only', 'desktop_editor']), 0)
        program = run.call_args.args[0]['program']
        self.assertEqual(program.argv[program.argv.index('--rpi') + 1], path)
        deps = rc.inputs_of(program, {}, rc.Hashes())
        package.write_bytes(b'updated package')
        self.assertIn(rc.norm(package), rc.recheck(deps, rc.Hashes()))

    def test_only_the_bluetooth_firmware_is_excused_and_only_its_named_rows(self):
        rows = {n: v['rows'] for n, v in rc.BLUETOOTH_FIRMWARE.items()}
        self.assertTrue(all(n in rc.battery() and v['why'] and v['rows'] for n, v in rc.BLUETOOTH_FIRMWARE.items()))
        self.assertTrue(all(not s.excused for s in rc.battery().values()), "the battery's own firmware is the standard one")
        plain, kept, built = self.dir / 'plain', self.dir / 'sealed', self.dir / 'bluetooth'
        for folder, record in ((plain, {'product': {}}), (kept, {'product': {}, 'sealed': {'built': 'outside the repository'}}),
                               (built, {'product': {}, 'bluetooth_audio': True})):
            folder.mkdir()
            (folder / 'build-manifest.json').write_text(json.dumps(record))
        self.assertFalse(rc.with_bluetooth(plain) or rc.with_bluetooth(self.dir / 'nothing'))
        self.assertTrue(rc.with_bluetooth(kept) and rc.with_bluetooth(built))
        self.assertTrue(all(not s.excused for s in rc.battery(given={'firmware': str(plain)}).values()))
        for folder in (kept, built):
            steps = rc.battery(given={'firmware': str(folder)})
            self.assertEqual({n: s.excused for n, s in steps.items() if s.excused}, rows)

        ended = '{"kind": "a-check", "held": false, "checks": 3}'
        self.assertEqual(rc.failed_rows(f'ok   one\nFAIL two [1]\nFAIL three\n{ended}\n'), ['two [1]', 'three'])
        self.assertIsNone(rc.failed_rows('ok   one\nFAIL two [1]\nTraceback (most recent call last):\n'), 'a check that did not end')
        self.assertIsNone(rc.failed_rows('ok   one\n{"kind": "a-check", "held": true}\n'))
        self.assertIsNone(rc.failed_rows(''))
        document = {'build': 'b', 'checks': [{'check': 'one', 'held': True}, {'check': 'two', 'held': False, 'seen': 1}], 'held': False}
        self.assertEqual(rc.failed_rows(json.dumps(document, indent=1)), ['two'], 'a check that prints one document')
        self.assertIsNone(rc.failed_rows(json.dumps({**document, 'held': True})))

        def said(text):
            """The state of a step that prints this and fails, with row 'two' excused; and what the run says of it."""
            script = self.dir / 'work/rows.py'
            script.write_text(f'print({text!r})\nraise SystemExit(1)\n')
            step = rc.Step('fw:rows', [str(script.relative_to(ROOT))], excused=['two'])
            run = rc.Run({'fw:rows': step}, True, 1, rc.Hashes(), out=lambda *_: None, trace=False)
            run.go(['fw:rows'])
            return run.state['fw:rows'], run.excused
        self.assertEqual(said(f'ok   one\nFAIL two [1]\n{ended}'), ('held', {'fw:rows': ['two [1]']}))
        self.assertEqual(said(f'FAIL two [1]\nFAIL three\n{ended}'), ('failed', {}), 'a row that is not named')
        self.assertEqual(said('FAIL two [1]\nTraceback (most recent call last):'), ('failed', {}), 'a check that did not end')
        self.assertEqual(said(f'ok   one\n{ended}'), ('failed', {}), 'a failure without a failed row')

    def test_an_excused_pass_is_reused_with_its_rows_said_again(self):
        script = self.dir / 'work/rows.py'
        text = 'ok   one\nFAIL two [1]\n{"kind": "a-check", "held": false, "checks": 2}'
        script.write_text(f'print({text!r})\nraise SystemExit(1)\n')

        def once(excused):
            step = rc.Step('fw:rows', [str(script.relative_to(ROOT))], excused=excused)
            said = []
            run = rc.Run({'fw:rows': step}, False, 1, rc.Hashes(), out=said.append)
            run.go(['fw:rows'])
            return run.state['fw:rows'], run.excused, said, run.reused_from

        self.assertEqual(once(['two'])[:2], ('held', {'fw:rows': ['two [1]']}))
        self.assertEqual(json.loads((self.dir / 'cache/fw-rows.json').read_text())['excused'], ['two [1]'])
        state, excused, said, where = once(['two'])
        self.assertEqual((state, excused), ('reused', {'fw:rows': ['two [1]']}), 'reused, and its rows said again')
        self.assertIn('1 rows that do not hold', said[-1])
        self.assertEqual(where['fw:rows']['excused'], ['two [1]'])
        self.assertEqual(once([])[0], 'failed', 'a row that is not excused any more: the step runs again')

    def test_a_pass_says_where_it_held(self):
        with mock.patch.dict(rc.os.environ, {'GITHUB_RUN_ID': '7', 'GITHUB_RUN_ATTEMPT': '2', 'GITHUB_SHA': 'c0ffee'}):
            self.assertEqual(rc.provenance(), {'run': '7/2', 'commit': 'c0ffee'})
            self.assertEqual(self.run_once(), 'held')
        record = json.loads((self.dir / 'cache/s.json').read_text())
        self.assertEqual((record['run'], record['commit']), ('7/2', 'c0ffee'))
        said = []
        run = rc.Run(self.steps, False, 1, rc.Hashes(), out=said.append)
        run.go(['s'])
        self.assertEqual(run.state['s'], 'reused')
        self.assertEqual({k: run.reused_from['s'][k] for k in ('run', 'commit')}, {'run': '7/2', 'commit': 'c0ffee'})
        self.assertIn('run 7/2, commit c0ffee', said[-1])

    def test_a_compiled_module_is_its_source(self):
        cache = self.dir / 'pkg/__pycache__'
        cache.mkdir(parents=True)
        source, compiled, alone = self.dir / 'pkg/mod.py', cache / 'mod.cpython-312.pyc', cache / 'only.cpython-312.pyc'
        source.write_text('x = 1\n')
        compiled.write_bytes(b'made at one time')
        alone.write_bytes(b'no source beside it')
        deps = rc.inputs_of(rc.Step('s', []), {'read': [str(compiled), str(alone)]}, rc.Hashes())
        self.assertEqual(sorted(deps), sorted(['f:' + rc.norm(source), 'f:' + rc.norm(alone)]))
        compiled.write_bytes(b'made again, another time')       # as every install of the package does
        self.assertEqual(rc.inputs_of(rc.Step('s', []), {'read': [str(compiled), str(alone)]}, rc.Hashes()), deps)

    def test_shards_share_every_step_once(self):
        steps = rc.battery(given={'firmware': 'build/f'})
        names = rc.closure(steps, [n for n in steps if n.startswith('fw:')] + ['stage_target', 'installer', 'pytest'])
        self.assertTrue(all(n in rc.WEIGHTS for n in names), 'every step the workflow shares has its time')
        for n in (1, 2, 3):
            parts = [rc.shard(steps, names, k, n) for k in range(1, n + 1)]
            self.assertEqual(sorted(x for p in parts for x in p), sorted(names), f'{n} shards')
            self.assertEqual(parts, [rc.shard(steps, names, k, n) for k in range(1, n + 1)], 'the same sharing every time')
        weight = lambda part: sum(rc.WEIGHTS[x] for x in part)
        one, two = (rc.shard(steps, names, k, 2) for k in (1, 2))
        self.assertLess(abs(weight(one) - weight(two)), max(rc.WEIGHTS.values()), 'about the same time in each')
        full = rc.battery()
        both = rc.closure(full, ['fw:packed', 'fw:uac'])
        self.assertEqual([rc.shard(full, both, k, 2) for k in (1, 2)], [['firmware', 'fw:packed'], ['firmware', 'fw:uac']],
                         'each with the builds it needs')
        self.assertEqual(rc.shard_arg('2/3'), (2, 3))
        for wrong in ('3/2', '0/2', 'two'):
            with self.assertRaises(rc.argparse.ArgumentTypeError):
                rc.shard_arg(wrong)


if __name__ == '__main__':
    unittest.main()
