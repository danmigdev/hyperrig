"""Owned placement probes only: no Bluetooth providers or hardware are simulated here."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'upstream/pi32v2-isa')]
from pi32v2_form_asm import assemble
from mini_sdk_objects import SDKObjects
from build_hyperrig_mini_image import link_upstream, symbols_of, APPLICATION, check_sections, section_bytes

PROBE = '''.section .probe_code,"ax",@progbits
.global probe_fn
probe_fn:
    r0 = 7
    rts
.section .probe_data,"aw",@progbits
.global probe_data
probe_data:
    .long 0x12345678
.section .probe_zero,"aw",@progbits
.global probe_zero
probe_zero:
    .fill 12,1,0
.section .probe_registry,"a",@progbits
.global probe_registry
probe_registry:
    .long probe_fn
'''


def digest(data):
    return hashlib.sha256(data).hexdigest()


class SDKPlacement(unittest.TestCase):
    def setUp(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix='test-sdk-', dir=ROOT / 'build')
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)
        self.manifest = self.out / 'sdk.json'
        self.source = self.out / 'probe.s'
        self.object = self.out / 'probe.o'
        self.source.write_text(PROBE)
        self.object.write_bytes(assemble(PROBE))
        self.m = {'schema': 1,
                  'sources': [{'path': 'probe.s', 'sha256': digest(self.source.read_bytes())}],
                  'objects': [{'path': 'probe.o', 'sha256': digest(self.object.read_bytes()), 'sources': [0],
                               'providers': ['owned_probe'], 'sections': {
                                   '.probe_code': {'kind': 'flash_code'}, '.probe_data': {'kind': 'data'},
                                   '.probe_zero': {'kind': 'zero'},
                                   '.probe_registry': {'kind': 'registry', 'begin': 'probe_begin', 'end': 'probe_end'}}}],
                  'required_exports': ['probe_fn'], 'private_imports': {}}

    def load(self):
        self.manifest.write_text(json.dumps(self.m))
        return SDKObjects(self.manifest)

    def replace_source(self, text):
        self.source.write_text(text)
        self.object.write_bytes(assemble(text))
        self.m['sources'][0]['sha256'] = digest(self.source.read_bytes())
        self.m['objects'][0]['sha256'] = digest(self.object.read_bytes())

    def link(self, sdk):
        link = self.out / 'link'
        link.mkdir()
        for name, text in {
            'flash': '.section .flash,"ax",@progbits\n.global probe_app\nprobe_app:\n r0 = 5\n rts\n',
            'ram': '.section .ram,"aw",@progbits\n.long 9\n.section .bss,"aw",@nobits\n.fill 4,1,0\n',
            'tail': '.section .tail,"a",@progbits\n.long 11\n',
        }.items():
            (link / (name + '.o')).write_bytes(assemble(text))
        shutil.copyfile(ROOT / 'firmware/ultrarig/app.ld', link / 'app.ld')
        shutil.copyfile(ROOT / 'firmware/ultrarig/mini/append.ld', link / 'append.ld')
        sdk.place(link)
        sdk.check_providers(link, ['flash.o', 'ram.o', 'tail.o'])
        resident = {'probe_app': 0x02000120}
        sdk.check_application(resident)
        objects = [o['name'] for o in sdk.objects]
        private = sdk.bindings(resident)
        data = link_upstream(link, objects, private)
        application = symbols_of(data, APPLICATION)
        self.assertIn('probe_data', application)
        self.assertIn('probe_zero', application)
        self.assertEqual(sdk.bindings(application), private)
        return data, application

    def test_explicit_code_data_zero_and_relocated_registry_placement(self):
        sdk = self.load()
        data, application = self.link(sdk)
        check_sections(data)
        report = sdk.verify_link(data, application, self.out)
        kinds = {e['kind']: e for e in report['placement']}
        self.assertEqual(kinds['flash_code']['output'], '.append')
        self.assertEqual(kinds['registry']['output'], '.append')
        self.assertEqual(kinds['data']['output'], '.ram')
        self.assertEqual(kinds['zero']['output'], '.bss')
        self.assertIn(b'\x78\x56\x34\x12', section_bytes(data, '.ram'))
        self.assertNotEqual(section_bytes(data, '.append')[-4:], bytes(4))
        self.assertFalse(report['bluetooth_ready'])
        self.assertFalse(report['resident_code_removed'])

    def test_ram_code_is_explicit_and_included_in_the_ram_image(self):
        self.m['objects'][0]['sections']['.probe_code']['kind'] = 'ram_code'
        sdk = self.load()
        data, application = self.link(sdk)
        report = sdk.verify_link(data, application, self.out)
        self.assertEqual(next(e for e in report['placement'] if e['kind'] == 'ram_code')['output'], '.ram')

    def test_object_and_source_hashes_are_checked(self):
        for where in ('sources', 'objects'):
            with self.subTest(where=where):
                original = self.m[where][0]['sha256']
                self.m[where][0]['sha256'] = '0' * 64
                with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                    self.load()
                self.m[where][0]['sha256'] = original

    def test_changed_verified_input_is_refused(self):
        sdk = self.load()
        self.source.write_text(PROBE + '\n')
        with self.assertRaisesRegex(ValueError, 'input changed'):
            sdk.verify_inputs()

    def test_allocated_orphan_and_nonexistent_classifications_are_refused(self):
        del self.m['objects'][0]['sections']['.probe_registry']
        with self.assertRaisesRegex(ValueError, 'exact classification'):
            self.load()

    def test_relocation_bearing_zero_bytes_are_not_bss(self):
        self.replace_source(PROBE.replace('.probe_registry,"a"', '.probe_registry,"aw"'))
        self.m['objects'][0]['sections']['.probe_registry'] = {'kind': 'zero'}
        with self.assertRaisesRegex(ValueError, 'initializers or relocations'):
            self.load()

    def test_nonzero_initializers_cannot_be_discarded(self):
        self.m['objects'][0]['sections']['.probe_data'] = {'kind': 'zero'}
        with self.assertRaisesRegex(ValueError, 'initializers or relocations'):
            self.load()

    def test_prebound_absolute_imports_are_refused(self):
        self.replace_source(PROBE + '\n.global hr_probe_import\n.set hr_probe_import, 0x02001000\n')
        with self.assertRaisesRegex(ValueError, 'prebound/absolute'):
            self.load()

    def test_duplicate_provider_roles_and_symbols_are_refused(self):
        second = json.loads(json.dumps(self.m['objects'][0]))
        self.m['objects'].append(second)
        with self.assertRaisesRegex(ValueError, 'duplicate provider'):
            self.load()
        second['providers'] = ['second_probe']
        (self.out / 'second.o').write_bytes(assemble(PROBE.replace('r0 = 7', 'r0 = 8')))
        second.update(path='second.o', sha256=digest((self.out / 'second.o').read_bytes()))
        with self.assertRaisesRegex(ValueError, 'duplicate symbol provider'):
            self.load()

    def test_missing_exports_and_unresolved_providers_fail(self):
        self.m['required_exports'].append('missing_export')
        with self.assertRaisesRegex(ValueError, 'no object provider'):
            self.load()
        self.m['required_exports'].pop()
        self.replace_source(PROBE.replace('r0 = 7', 'call hr_missing'))
        with self.assertRaisesRegex(ValueError, 'unresolved SDK providers'):
            self.load()

    def test_private_imports_are_recomputed_and_missing_proof_is_a_gate(self):
        self.replace_source(PROBE.replace('r0 = 7', 'call hr_probe_import'))
        self.m['private_imports'] = {'hr_probe_import': {'symbol': 'probe_app', 'abi': None}}
        sdk = self.load()
        self.assertEqual(sdk.bindings({'probe_app': 0x2000120}), {'hr_probe_import': 0x2000120})
        self.assertEqual(sdk.bindings({'probe_app': 0x2000150}), {'hr_probe_import': 0x2000150})
        data, application = self.link(sdk)
        with self.assertRaisesRegex(ValueError, 'ABI reproving required'):
            sdk.verify_link(data, application, self.out)
        self.assertFalse(json.loads((self.out / 'sdk-abi-gate.json').read_text())['abi_body_fingerprints_match'])

    def test_private_import_body_proof_matches_final_link_or_blocks(self):
        self.replace_source(PROBE.replace('r0 = 7', 'call hr_probe_import'))
        evidence = self.out / 'owned-proof.txt'
        evidence.write_text('Owned probe_app returns integer 5; no production ABI claim.\n')
        # Obtain the actual owned assembler bytes, not a frozen application address.
        from mini_sdk_objects import symbols
        e, _ = symbols(assemble('.text\n r0 = 5\n rts\n'))
        body = e.get_section_by_name('.text').data()
        self.m['private_imports'] = {'hr_probe_import': {'symbol': 'probe_app', 'abi': {
            'bytes': len(body), 'sha256': digest(body),
            'evidence': {'path': evidence.name, 'sha256': digest(evidence.read_bytes())}}}}
        sdk = self.load()
        data, application = self.link(sdk)
        self.assertTrue(sdk.verify_link(data, application, self.out)['abi_body_fingerprints_match'])
        sdk.private['hr_probe_import']['abi']['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'ABI reproving required'):
            sdk.verify_link(data, application, self.out)

    def test_declared_storage_cannot_overflow_the_existing_heap(self):
        self.replace_source(PROBE.replace('.fill 12,1,0', '.fill 524288,1,0'))
        sdk = self.load()
        with self.assertRaisesRegex(SystemExit, 'bss reaches the end of the heap'):
            self.link(sdk)

    def test_final_data_extent_must_match_its_input_section(self):
        sdk = self.load()
        data, application = self.link(sdk)
        next(e for e in sdk.sections if e['kind'] == 'data')['bytes'] += 4
        with self.assertRaisesRegex(ValueError, 'outside declared layout'):
            sdk.verify_link(data, application, self.out)

    def test_copied_objects_cannot_change_after_validation(self):
        sdk = self.load()
        data, application = self.link(sdk)
        (self.out / 'link/sdk/object000.o').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'copied SDK object changed'):
            sdk.verify_link(data, application, self.out)

    def test_manifest_cannot_override_application_layout_symbols(self):
        self.m['objects'][0]['sections']['.probe_registry']['begin'] = 'ultrarig_heap_end'
        with self.assertRaisesRegex(ValueError, 'reserved application'):
            self.load()

    def test_invalid_section_classifications_fail(self):
        for kind in ('data', 'zero', 'rodata'):
            with self.subTest(kind=kind):
                self.m['objects'][0]['sections']['.probe_code']['kind'] = kind
                with self.assertRaises(ValueError):
                    self.load()

    def test_application_provider_collision_fails(self):
        sdk = self.load()
        with self.assertRaisesRegex(ValueError, 'collides'):
            sdk.check_application({'probe_fn': 0x2000120})


if __name__ == '__main__':
    unittest.main()
