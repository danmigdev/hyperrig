"""Host mocks only: never open a real GPIO device or inspect a Raspberry Pi."""
import errno
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('diagnose_gpio', HERE/'diagnose_gpio.py')
diag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diag)


class MetadataTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'posix' and shutil.which('cc'), 'requires existing Linux C headers')
    def test_ioctl_numbers_and_struct_layout_match_linux_headers(self):
        source = '''#include <linux/gpio.h>
#include <stddef.h>
_Static_assert(sizeof(struct gpiochip_info)==68, "chip size");
_Static_assert(sizeof(struct gpio_v2_line_info)==256, "line size");
_Static_assert(offsetof(struct gpio_v2_line_info,offset)==64, "offset");
_Static_assert(offsetof(struct gpio_v2_line_info,flags)==72, "flags");
_Static_assert(GPIO_GET_CHIPINFO_IOCTL==0x8044B401UL, "chip ioctl");
_Static_assert(GPIO_V2_GET_LINEINFO_IOCTL==0xC100B405UL, "line ioctl");
'''
        result = subprocess.run(['cc', '-std=c11', '-x', 'c', '-fsyntax-only', '-'],
                                input=source, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def run_chip(self, failure=None, label=b'pinctrl-bcm2835', lines=28, used=(17,)):
        self.commands = []

        def ioctl(fd, command, data, mutate):
            self.assertEqual((fd, mutate), (42, True))
            self.commands.append(command)
            self.assertIn(command, (diag.CHIP_INFO, diag.LINE_INFO_V2))
            if failure:
                raise OSError(failure, 'PRIVATE user/path/credential should never print')
            if command == diag.CHIP_INFO:
                self.assertEqual(len(data), 68)
                data[32:64] = label.ljust(32, b'\0')
                struct.pack_into('=I', data, 64, lines)
            else:
                self.assertEqual(len(data), 256)
                offset = struct.unpack_from('=I', data, 64)[0]
                data[:32] = ('GPIO%d' % offset).encode().ljust(32, b'\0')
                data[32:64] = b'PRIVATE-consumer-serial'.ljust(32, b'\0')
                struct.pack_into('=Q', data, 72, 4 | (offset in used))

        with patch.object(diag.os, 'open', return_value=42) as opened, \
             patch.object(diag.os, 'fstat', return_value=type('Stat', (), {'st_mode': stat.S_IFCHR})()), \
             patch.object(diag.os, 'close') as closed:
            value = diag.inspect_chip('/dev/gpiochip0', ioctl)
            opened.assert_called_once_with('/dev/gpiochip0', os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
            closed.assert_called_once_with(42)
        self.assertNotIn('PRIVATE', json.dumps(value))
        return value

    def test_occupation_is_metadata_only_and_redacted(self):
        result = self.run_chip()
        self.assertEqual(result['used_offsets'], [17])
        self.assertTrue(result['targets']['17']['used'])
        self.assertFalse(result['targets']['27']['used'])
        self.assertFalse(result['request_permission_or_electrical_readiness_proven'])
        self.assertEqual(len(self.commands), 29)

    def test_unknown_label_redacted(self):
        self.assertEqual(self.run_chip(label=b'PRIVATE-serial')['controller'], 'other_redacted')

    def test_bad_line_count_never_queries_lines(self):
        self.assertEqual(self.run_chip(lines=10000)['status'], 'line_count_outside_diagnostic_limit')
        self.assertEqual(self.commands, [diag.CHIP_INFO])

    def test_ioctl_error_has_no_raw_error_text(self):
        self.assertEqual(self.run_chip(failure=errno.EACCES)['status'], 'EACCES')

    def test_open_denied_never_invokes_ioctl(self):
        with patch.object(diag.os, 'open', side_effect=PermissionError(errno.EACCES, 'PRIVATE')):
            result = diag.inspect_chip('/dev/gpiochip0', lambda *a: self.fail('ioctl called'))
        self.assertEqual(result['status'], 'EACCES')

    def test_noncanonical_paths_rejected_before_open(self):
        for path in ('/dev/mem', '/dev/gpiochip0/../x', '/tmp/gpiochip0', '/dev/gpiochip0-symlink'):
            with self.subTest(path=path), patch.object(diag.os, 'open') as opened:
                with self.assertRaises(ValueError):
                    diag.inspect_chip(path, lambda *a: self.fail('ioctl called'))
                opened.assert_not_called()

    def test_product_model_does_not_expose_custom_serial(self):
        with patch('builtins.open', return_value=io.BytesIO(b'PRIVATE-serial\0')):
            result = diag.read_model()
        self.assertEqual(result, {'status': 'other_model_redacted', 'is_pi3': False})

    def test_pi3_model_is_accepted(self):
        with patch('builtins.open', return_value=io.BytesIO(b'Raspberry Pi 3 Model B Plus Rev 1.3\0')):
            self.assertTrue(diag.read_model()['is_pi3'])

    def test_missing_model_does_not_open_gpio(self):
        with patch.object(diag.sys, 'argv', ['diagnose_gpio.py']), \
             patch.object(diag.os, 'geteuid', return_value=1000), \
             patch.object(diag, 'read_model', return_value={'is_pi3': False}), \
             patch.object(diag.os, 'open') as opened, patch('sys.stdout', new_callable=io.StringIO):
            diag.main()
            opened.assert_not_called()


@unittest.skipUnless(os.name == 'posix', 'POSIX shell mock tests')
class ShellTests(unittest.TestCase):
    def run_shell(self, uid='1000', compiler=True, python=True, compiler_ok=True, args=()):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            scripts = {
                'id': '#!/bin/sh\nprintf "%s\\n" '+uid+'\n',
                'uname': '#!/bin/sh\ncase "$1" in -s) echo Linux;; -r) echo 6.1.fixture;; -m) echo aarch64;; *) exit 9;; esac\n',
            }
            if compiler:
                scripts['cc'] = '#!/bin/sh\n[ "$*" = "-std=c11 -x c -fsyntax-only -" ] || exit 9\nexit '+('0' if compiler_ok else '1')+'\n'
            if python:
                scripts['python3'] = '#!/bin/sh\n[ "$1 $2 $3" = "-I -S -B" ] || exit 9\necho gpio_metadata=fixture_no_device_access\n'
            for name, body in scripts.items():
                file = folder/name
                file.write_text(body)
                file.chmod(0o755)
            before = sorted(p.name for p in folder.iterdir())
            result = subprocess.run(['/bin/sh', str(HERE/'diagnose.sh'), *args],
                                    env={'PATH': str(folder)}, cwd=folder, capture_output=True, text=True)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), before)
            self.assertEqual(result.stderr, '')
            return result

    def test_full_probe_uses_only_syntax_checks_and_metadata_helper(self):
        result = self.run_shell()
        self.assertEqual(result.returncode, 0)
        self.assertIn('linux_gpio_v2_header_symbols=yes', result.stdout)
        self.assertIn('usbkey_execute=not_run', result.stdout)

    def test_missing_tools_are_reported_without_fallback(self):
        result = self.run_shell(compiler=False, python=False)
        self.assertIn('compiler_command=unavailable', result.stdout)
        self.assertIn('gpio_occupation=unknown', result.stdout)

    def test_unusable_compiler_reported(self):
        self.assertIn('compiler_c11_syntax=no', self.run_shell(compiler_ok=False).stdout)

    def test_root_is_rejected(self):
        result = self.run_shell(uid='0')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, 'status=run_as_normal_user_without_sudo\n')

    def test_execute_option_is_not_supported(self):
        result = self.run_shell(args=('--execute',))
        self.assertEqual(result.returncode, 2)
        self.assertNotIn('fixture_no_device_access', result.stdout)


if __name__ == '__main__':
    unittest.main()
