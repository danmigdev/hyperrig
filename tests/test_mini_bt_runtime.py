"""tools/mini_bt_runtime.py: the Bluetooth parts' object as the firmware links it, from the SDK's runtime object."""
import hashlib
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT)]
import mini_bt_runtime as runtime  # noqa: E402

from elftools.elf.elffile import ELFFile  # noqa: E402

INPUT = ROOT / 'build/bt-runtime-input/tight-runtime.o'
INPUT_SHA = 'd8feac33a675f258dd6d00ff579efd0e8c6f268dd4cfa10643150f564448c2a6'
STEPS = {
    'pools': '610f61100d1ca78a9bcfa48469bbda490a3ddf156f7652c1008204d8373ee4e9',
    'identity': '6a560bd4ac6482fc79d3d8c9cb0aff96eef433c4e7287111f360105ef9baeef6',
    'exports': 'ee40b3d79e7b760d2bbc5b4d37868519c1b4697a7306b6e121ad009a6933203f',
    'store': '212e1623129cbe740351d27b43811b5da40acd32a4ec32ec7d129c19a1485837',
}
TOOLCHAIN = ROOT / runtime.BIN / 'ld'


class Refusals(unittest.TestCase):
    def test_each_step_refuses_an_object_that_is_not_the_sdk_s(self):
        from build_ultrarig_app import FormAssembler
        assembler = FormAssembler()
        assembler.assemble('.section .flash,"ax",@progbits\nboot:\n    rts\nacl_tx_pool:\n    rts\n', 'other.s')
        other = assembler.finish()
        for step in (runtime.pools, runtime.identity, runtime.confirmation, runtime.store):
            with self.assertRaises((ValueError, KeyError)):
                step(other)


@unittest.skipUnless(INPUT.is_file() and TOOLCHAIN.exists(), 'the runtime input or the toolchain is not here')
class Build(unittest.TestCase):
    def test_the_steps_from_the_pinned_input(self):
        data = INPUT.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), INPUT_SHA)
        steps = {}
        out = runtime.build(data, steps=steps)
        for name, wanted in STEPS.items():
            self.assertEqual(hashlib.sha256(steps[name]).hexdigest(), wanted, name)
        table = ELFFile(io.BytesIO(out)).get_section_by_name('.symtab')
        for name in ('agc_tlb', 'boot', 'hci_scan_control', 'gbredr_local_dev', 'hr_classic_confirmation_event', 'hr_classic_vm_ops'):
            self.assertTrue(table.get_symbol_by_name(name), name)
        self.assertEqual(table.get_symbol_by_name('agc_tlb')[0]['st_info']['bind'], 'STB_GLOBAL')


if __name__ == '__main__':
    unittest.main()
