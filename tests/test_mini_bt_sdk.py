"""tools/mini_bt_sdk.py: the pinned SDK libraries, their members, and the IR patch."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]
import mini_bt_sdk as sdk  # noqa: E402


def archive(entries, long_names=False):
    """A System V archive of {name: bytes}; long_names puts the names in the // table."""
    out, table = b'!<arch>\n', b''
    heads = []
    for name, body in entries.items():
        if long_names:
            heads.append((f'/{len(table)}'.encode(), body))
            table += name.encode() + b'/\n'
        else:
            heads.append((name.encode() + b'/', body))
    if long_names:
        out += b'//'.ljust(48) + str(len(table)).encode().ljust(10) + b'`\n' + table + (b'\n' if len(table) & 1 else b'')
    for name, body in heads:
        out += name.ljust(16) + b'0'.ljust(32) + str(len(body)).encode().ljust(10) + b'`\n' + body
        out += b'\n' if len(body) & 1 else b''
    return out


class Lock(unittest.TestCase):
    def test_every_library_is_pinned_at_the_commit(self):
        lock = json.loads(sdk.LOCK.read_bytes())
        self.assertEqual(lock['commit'], '64afb30b805af5f5d3c2e6471e970c3fd0ba40ad')
        self.assertEqual(set(lock['archives']), {'btstack.a', 'btctrler.a', 'system.a', 'crypto_toolbox_Osize.a',
                                                 'lib_ccm_aes.a', 'cpu.a', 'wl_rf_common.a'})
        for name, pin in lock['archives'].items():
            self.assertIn(lock['commit'], pin['url'])
            self.assertTrue(pin['url'].endswith('/' + pin['path']))
            self.assertEqual(len(pin['sha256']), 64)
            self.assertGreater(pin['bytes'], 0)

    def test_the_sources_it_names_are_here(self):
        for source in sdk.OWNED_LTO:
            self.assertTrue((ROOT / source).is_file(), source)
        for name in sdk.GLUE_C:
            self.assertTrue((ROOT / sdk.GLUE / f'{name}.c').is_file(), name)
        for name in sdk.SERVICES:
            self.assertTrue((ROOT / sdk.AUDIO / f'{name}.c').is_file(), name)
        for name in ('media_nowait.ll', 'roots.txt', 'registries.ld', 'runtime.patch'):
            self.assertTrue((ROOT / sdk.SDK_DIR / name).is_file(), name)
        self.assertNotIn(b'\r', (ROOT / sdk.SDK_DIR / 'roots.txt').read_bytes())


class Members(unittest.TestCase):
    def test_short_and_long_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            for long_names, other in ((False, 'wlc.c.o'), (True, 'a_rather_long_member_name.c.o')):
                path = Path(tmp) / 'lib.a'
                path.write_bytes(archive({'delay.c.o': b'abc', other: b'\x00' * 4}, long_names))
                self.assertEqual(sdk.members(path), {'delay.c.o': b'abc', other: b'\x00' * 4})

    def test_not_an_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'lib.a'
            path.write_bytes(b'nothing')
            with self.assertRaises(SystemExit):
                sdk.members(path)


class Patch(unittest.TestCase):
    BEFORE = '\n'.join(f'line {i}' for i in range(40)) + '\n'

    def test_a_patch_applies_and_gives_the_text_back(self):
        after = self.BEFORE.replace('line 3\n', 'line 3\nadded\n').replace('line 30\n', '').replace('line 39', 'last')
        patch = sdk.make_patch(self.BEFORE, after)
        self.assertEqual(sdk.apply_patch(self.BEFORE, patch), after)

    def test_a_patch_refuses_other_text(self):
        patch = sdk.make_patch(self.BEFORE, self.BEFORE.replace('line 20', 'twenty'))
        with self.assertRaises(SystemExit):
            sdk.apply_patch(self.BEFORE.replace('line 19', 'nineteen'), patch)

    def test_the_module_line_is_fixed(self):
        text = "; ModuleID = 'build/somewhere/strict.elf.0.4.opt.bc'\nsource_filename = \"ld-temp.o\"\n"
        self.assertEqual(sdk.normalized(text), sdk.MODULE + '\nsource_filename = "ld-temp.o"\n')
        with self.assertRaises(SystemExit):
            sdk.normalized('source_filename = "x"\n')

    def test_the_log_functions_become_empty_and_internal(self):
        declared = {'puts': 'i32 @puts(i8* nocapture readonly) local_unnamed_addr #10',
                    'printf': 'i32 @printf(i8* nocapture readonly, ...) local_unnamed_addr #10',
                    'putchar': 'i32 @putchar(i32) local_unnamed_addr #10',
                    'put_buf': 'void @put_buf(i8*, i32) local_unnamed_addr #5',
                    'log_print': 'void @log_print(i32, i8*, i8*, ...) local_unnamed_addr #5',
                    'printf_buf': 'void @printf_buf(i8*, i32) local_unnamed_addr #5'}
        self.assertEqual(set(declared), set(sdk.QUIET))
        text = 'define void @f() {\n  call void (i32, i8*, i8*, ...) @log_print(i32 1, i8* null, i8* null)\n  ret void\n}\n'
        text += ''.join(f'declare {d}\n' for d in declared.values())
        out = sdk.quiet(text)
        self.assertNotIn('declare ', out)
        self.assertIn('define internal i32 @printf(i8* nocapture readonly, ...) {\n  ret i32 0\n}\n', out)
        self.assertIn('define internal void @log_print(i32, i8*, i8*, ...) {\n  ret void\n}\n', out)
        self.assertIn('@log_print(i32 1, i8* null, i8* null)', out)            # the call stays for the compiler to drop
        with self.assertRaises(SystemExit):
            sdk.quiet(text.replace('declare void @put_buf(i8*, i32) local_unnamed_addr #5\n', ''))

    def test_the_committed_patch_names_no_build_folder(self):
        text = (ROOT / sdk.SDK_DIR / 'runtime.patch').read_text(encoding='utf-8')
        self.assertTrue(text.startswith('--- selected.ll\n+++ compiled.ll\n'))
        for word in ('/mnt/', 'Users', 'build/w2'):
            self.assertNotIn(word, text)


if __name__ == '__main__':
    unittest.main()
