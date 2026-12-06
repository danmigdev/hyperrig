"""The probe build (HYPERRIG_PROBE=1, mini/product/probe.c) in the firmware's sources: everything it adds stands under its
switch, so that a build without it has none of it. Offline: the sources are read, nothing is built here; that the built
images are the same is shown by building both (tools/check_mini_probe.py says of a built image whether it has the hooks)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TREES = (ROOT / 'firmware/ultrarig/bt', ROOT / 'firmware/ultrarig')
HOOKS = {'hyperrig_probe_input': '01c01e5e_audio_task.s', 'hyperrig_probe_block': '01c01e5e_audio_task.s',
         'hyperrig_probe_irq': '01c03278_interrupt_and_stack_calls.s', 'hyperrig_probe_flash_in': '01c00000_storage_control.s',
         'hyperrig_probe_flash_out': '01c00000_storage_control.s'}


def uses(path, word):
    """(line number, the conditions open there) of every line of an assembly file that names `word`, comments left out."""
    open_now, found = [], []
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        code = line.split(';')[0]
        first = code.split()[:1]
        if first and first[0] in ('.if', '.ifdef', '.ifndef'):
            open_now.append(' '.join(code.split()))
        elif first == ['.else']:
            open_now.append('else of ' + open_now.pop())
        elif first == ['.endif']:
            open_now.pop()
        elif word in code:
            found.append((number, tuple(open_now)))
    return found


class ProbeSources(unittest.TestCase):
    def test_the_assembly_names_the_probe_only_under_its_switch(self):
        seen = 0
        for tree in TREES:
            for path in sorted([*tree.glob('*.s'), *tree.glob('ram/*.s'), *tree.glob('flash/*.s')]):
                for number, conditions in uses(path, 'hyperrig_probe_'):
                    seen += 1
                    self.assertIn('.if HYPERRIG_PROBE', conditions, f'{path.relative_to(ROOT).as_posix()}:{number}')
        self.assertGreaterEqual(seen, len(HOOKS))

    def test_each_hook_of_the_measuring_words_is_called_once_in_the_tree_with_the_music(self):
        tree = TREES[0]
        for hook, name in HOOKS.items():
            calls = [(path.name, number) for path in sorted(tree.glob('ram/*.s')) for number, _ in uses(path, hook)]
            self.assertEqual([file for file, _ in calls], [name], hook)
        # the switch is 0 unless the build sets it, in both sections
        for name in ('ram.s', 'flash.s'):
            self.assertRegex((tree / name).read_text(encoding='utf-8'), r'\.ifndef HYPERRIG_PROBE\n\.set HYPERRIG_PROBE, 0\n\.endif\n')

    def test_the_hooks_in_the_flash_layer_keep_the_registers_its_callers_count_on(self):
        """The application's functions know which registers the ones they call leave alone, and count on r1 to r3 across the flash
        layer. A hook in C leaves none of them alone: without this a cab block's way back to the preset's cab answered
        "flash verify failed" on a pedal with the measuring build, and only there."""
        text = (TREES[0] / 'ram/01c00000_storage_control.s').read_text(encoding='utf-8')
        for hook in ('hyperrig_probe_flash_in', 'hyperrig_probe_flash_out'):
            wanted = f'    [--sp] = {{r3-r0}}'
            lines = text.splitlines()
            at = lines.index(f'    call {hook}')
            self.assertTrue(lines[at - 1].startswith(wanted), hook)
            self.assertEqual(lines[at + 1], '    {r3-r0} = [sp++]', hook)

    def test_the_c_of_the_probe_and_of_the_music_is_under_the_same_switch(self):
        probe = (ROOT / 'firmware/ultrarig/mini/product/probe.c').read_text(encoding='utf-8')
        body = probe[probe.index('#ifdef HYPERRIG_PROBE'):]
        self.assertEqual(body.rstrip().splitlines()[-1].split()[0], '#endif')
        before = probe[:probe.index('#ifdef HYPERRIG_PROBE')]
        code = [line.strip() for line in re.sub(r'/\*.*?\*/', '', before, flags=re.S).splitlines() if line.strip()]
        self.assertEqual(code, ['#include <stdint.h>', 'typedef int hyperrig_probe_file;'])     # nothing else is compiled without the switch
        for hook in HOOKS:
            self.assertIn(f'{hook}(', body)
        for name in ('audio_handoff.c', 'audio_owner.c', 'audio_output_hook.c'):
            depth, open_probe = [], 0
            for number, line in enumerate((ROOT / 'firmware/mini_bt_audio' / name).read_text(encoding='utf-8').splitlines(), 1):
                word = line.split()[:1]
                if word and word[0] in ('#if', '#ifdef', '#ifndef'):
                    depth.append('HYPERRIG_PROBE' in line and word[0] != '#ifndef')
                elif word == ['#else']:
                    depth[-1] = False
                elif word == ['#endif']:
                    depth.pop()
                elif 'hr_audio_probe_more' in line:
                    open_probe += 1
                    self.assertTrue(any(depth), f'{name}:{number}')
            self.assertTrue(open_probe, name)


if __name__ == '__main__':
    unittest.main()
