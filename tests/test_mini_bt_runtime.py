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
    'pools': 'cc6677e2d02d7cb933cce8540857b78b102b0a1e7fea07064934771c7d0eb385',
    'identity': '69afa922c4e04e5ed74101664a2931889bc0b12837505a99534f6e2dd7c84883',
    'exports': '60a1edda5ad0fd103664ab90ed13e32bb4f40ee986f7309f56b273f6b11d4269',
    'store': '6af186f48eac9f14fdfa5ab4f6d43285db0b927c05609f1a4f4987f5342fd835',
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
