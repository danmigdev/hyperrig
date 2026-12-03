"""Opt-in, offline SDK object placement; never enables a radio or removes resident code.

Manifest schema 1: sources are {path, sha256} records, objects additionally carry
sources (indices into sources), providers (unique ownership labels), and sections.
sections maps each exact ELF section name to {kind}; kinds are flash_code,
ram_code, rodata, registry, data and zero. Registry entries also require begin/end
symbol names. required_exports names real object definitions. private_imports maps
an undefined hr_* name to {symbol, abi}, where symbol is an application symbol,
and abi is null (a blocking reproving gate) or {bytes, sha256, evidence: {path,
sha256}}. Paths resolve relative to the manifest. Evidence records are provenance,
not an automatic proof of calling convention, runtime ownership or hardware safety.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re

from elftools.elf.elffile import ELFFile

NAME = re.compile(r'[A-Za-z_][A-Za-z_0-9]*\Z')
SECTION = re.compile(r'\.[A-Za-z_0-9.]+\Z')
KINDS = {'flash_code', 'ram_code', 'rodata', 'registry', 'data', 'zero'}


def require(ok, message):
    if not ok:
        raise ValueError('experimental SDK: ' + message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def symbol_name(name):
    require(isinstance(name, str) and NAME.fullmatch(name), f'invalid symbol name {name!r}')
    return name


def symbols(data):
    elf = ELFFile(io.BytesIO(data))
    return elf, list(elf.get_section_by_name('.symtab').iter_symbols())


class SDKObjects:
    def __init__(self, path):
        self.path = Path(path).resolve()
        raw = self.path.read_bytes()
        self.digest = sha(raw)
        self.support_digest = sha(Path(__file__).read_bytes())
        self.identity = sha(raw + self.support_digest.encode('ascii'))
        m = json.loads(raw)
        require(set(m) == {'schema', 'sources', 'objects', 'required_exports', 'private_imports'}, 'unknown or missing manifest fields')
        require(type(m['schema']) is int and m['schema'] == 1, 'unsupported manifest schema')
        self.inputs = {self.path: self.digest}
        self.sources = [self.input(s) for s in m['sources']]
        require(self.sources and m['objects'], 'sources and objects must not be empty')
        self.objects, self.sections, self.defined, self.used = [], [], {}, set()
        providers = set()
        self.registries = {}
        for number, item in enumerate(m['objects']):
            require(set(item) == {'path', 'sha256', 'sources', 'providers', 'sections'}, 'invalid object fields')
            require(item['sources'] and all(type(i) is int and 0 <= i < len(self.sources) for i in item['sources']), 'object needs verified source indices')
            require(item['providers'], 'object needs explicit provider ownership labels')
            for provider in item['providers']:
                symbol_name(provider)
                require(provider not in providers, f'duplicate provider ownership: {provider}')
                providers.add(provider)
            path = self.input({'path': item['path'], 'sha256': item['sha256']})
            data = path.read_bytes()
            require(all(old['sha256'] != sha(data) for old in self.objects), 'duplicate object bytes')
            elf, table = symbols(data)
            require(elf['e_type'] == 'ET_REL' and elf.elfclass == 32 and elf.little_endian, 'expected a little-endian 32-bit relocatable object')
            # This is the machine emitted by the pinned pi32v2 compiler/assembler.
            require(elf['e_machine'] == 0xF1, 'object is not pi32v2')
            obj = f'sdk/object{number:03d}.o'
            self.objects.append({'name': obj, 'path': path, 'sha256': sha(data), 'providers': item['providers']})
            for s in table:
                if not s.name or s['st_info']['type'] in ('STT_FILE', 'STT_SECTION'):
                    continue
                if s['st_shndx'] == 'SHN_ABS':
                    raise ValueError(f'experimental SDK: prebound/absolute symbol is forbidden: {s.name}')
                require(s['st_shndx'] != 'SHN_COMMON', f'COMMON storage needs explicit section placement: {s.name}')
                if s['st_shndx'] == 'SHN_UNDEF':
                    self.used.add(s.name)
                elif s['st_info']['bind'] != 'STB_LOCAL':
                    require(isinstance(s['st_shndx'], int) and elf.get_section(s['st_shndx'])['sh_flags'] & 2,
                            f'provider is not in allocated storage/code: {s.name}')
                    require(s.name not in self.defined, f'duplicate symbol provider: {s.name}')
                    self.defined[s.name] = obj
            relocated = {s['sh_info'] for s in elf.iter_sections()
                         if s['sh_type'] in ('SHT_REL', 'SHT_RELA') and s.num_relocations()}
            allocated = {s.name: (i, s) for i, s in enumerate(elf.iter_sections()) if s['sh_flags'] & 2 and s['sh_size']}
            require(len(allocated) == sum(bool(s['sh_flags'] & 2 and s['sh_size']) for s in elf.iter_sections()), 'duplicate allocated section names')
            require(set(item['sections']) == set(allocated), f'{obj}: every allocated section needs an exact classification')
            for section, spec in item['sections'].items():
                require(SECTION.fullmatch(section), f'invalid section name {section!r}')
                index, s = allocated[section]
                kind = spec.get('kind')
                require(kind in KINDS, f'unknown section classification: {kind}')
                require(set(spec) == ({'kind', 'begin', 'end'} if kind == 'registry' else {'kind'}), 'invalid section classification fields')
                flags, size, align = s['sh_flags'], s['sh_size'], s['sh_addralign'] or 1
                require(not flags & ~0x37 and align <= 4096 and align & (align - 1) == 0, f'unsupported section flags/alignment: {section}')
                require(size <= 0x100000, f'oversized section: {section}')
                require(s['sh_type'] in ('SHT_PROGBITS', 'SHT_NOBITS'), f'unsupported section type: {section}')
                writable, executable = bool(flags & 1), bool(flags & 4)
                if kind in ('flash_code', 'ram_code'):
                    require(executable and not writable and s['sh_type'] == 'SHT_PROGBITS', f'not executable code: {section}')
                elif kind in ('rodata', 'registry'):
                    require(not writable and not executable and s['sh_type'] == 'SHT_PROGBITS', f'not read-only data: {section}')
                else:
                    require(writable and not executable, f'not writable storage: {section}')
                    if kind == 'data':
                        require(s['sh_type'] == 'SHT_PROGBITS', f'initialized data has no bytes: {section}')
                    else:
                        require(index not in relocated and not any(s.data()), f'zero storage has initializers or relocations: {section}')
                entry = {'object': obj, 'section': section, 'kind': kind, 'bytes': size, 'align': align,
                         'anchor': f'__hr_sdk_{number:03d}_{len(self.sections):03d}'}
                if kind == 'registry':
                    pair = (symbol_name(spec['begin']), symbol_name(spec['end']))
                    require(pair[0] != pair[1], 'registry bounds must be different')
                    entry['registry'] = pair
                    self.registries.setdefault(pair, []).append(entry)
                self.sections.append(entry)
        self.exports = [symbol_name(n) for n in m['required_exports']]
        require(self.exports and len(set(self.exports)) == len(self.exports), 'required exports must be nonempty and unique')
        require(set(self.exports) <= self.defined.keys(), 'required export has no object provider')
        self.private = m['private_imports']
        for name, binding in self.private.items():
            symbol_name(name)
            require(name.startswith('hr_') and name in self.used and name not in self.defined, f'private import must be undefined, not prebound: {name}')
            require(set(binding) == {'symbol', 'abi'}, 'private import requires a symbolic target and an explicit ABI gate')
            symbol_name(binding['symbol'])
            proof = binding['abi']
            if proof is not None:
                require(set(proof) == {'bytes', 'sha256', 'evidence'}, 'invalid ABI evidence fields')
                require(type(proof['bytes']) is int and 0 < proof['bytes'] <= 65536, 'invalid ABI body extent')
                self.digest_value(proof['sha256'])
                self.input(proof['evidence'])
        bounds = [n for pair in self.registries for n in pair]
        require(len(bounds) == len(set(bounds)), 'registry bounds overlap between groups')
        require(not (set(bounds) & (self.defined.keys() | self.private.keys())), 'registry bound has another provider')
        missing = self.used - self.defined.keys() - self.private.keys() - set(bounds)
        require(not missing, f'unresolved SDK providers: {sorted(missing)}')
        reserved = ('__hr_sdk_', 'ultrarig_', 'hyperrig_', 'HYPERRIG_')
        require(not any(n.startswith(reserved) for n in set(bounds) | self.defined.keys()), 'reserved application/placement symbol')
        require(not any(n.startswith('__hr_sdk_') for n in self.used), 'reserved placement symbol')
        self.verify_inputs()

    @staticmethod
    def digest_value(value):
        require(isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value), 'invalid SHA256')

    def input(self, record):
        require(set(record) == {'path', 'sha256'}, 'input needs path and SHA256')
        self.digest_value(record['sha256'])
        path = (self.path.parent / record['path']).resolve()
        require(path.is_file() and sha(path.read_bytes()) == record['sha256'], f'input hash mismatch: {path}')
        require(path not in self.inputs or self.inputs[path] == record['sha256'], 'conflicting input hashes')
        self.inputs[path] = record['sha256']
        return path

    def verify_inputs(self):
        for path, digest in self.inputs.items():
            require(sha(path.read_bytes()) == digest, f'input changed: {path}')

    def check_application(self, application):
        """Check the resident namespace before the first link containing SDK sections."""
        for names, description in (
            (self.defined.keys(), 'SDK provider'),
            (self.private.keys(), 'private import'),
            ({n for pair in self.registries for n in pair}, 'registry bound'),
        ):
            collisions = names & application.keys()
            require(not collisions, f'{description} collides with application: {sorted(collisions)}')

    def bindings(self, application):
        missing = {x['symbol'] for x in self.private.values()} - application.keys()
        require(not missing, f'application import targets unavailable: {sorted(missing)}')
        return {name: application[x['symbol']] for name, x in self.private.items()}

    def verify_copies(self, link):
        for obj in self.objects:
            require(sha((link / obj['name']).read_bytes()) == obj['sha256'], f'copied SDK object changed: {obj["name"]}')

    def check_providers(self, link, resident_objects):
        self.verify_copies(link)
        for obj in resident_objects:
            _, table = symbols((link / obj).read_bytes())
            for s in table:
                if s.name and s['st_shndx'] != 'SHN_UNDEF' and s['st_info']['bind'] != 'STB_LOCAL':
                    require(s.name not in self.defined, f'duplicate application/SDK provider: {s.name}')

    def place(self, link):
        (link / 'sdk').mkdir()
        for obj in self.objects:
            (link / obj['name']).write_bytes(obj['path'].read_bytes())

        def entry(e):
            a = e['anchor']
            return f"    . = ALIGN({e['align']});\n    {a}_start = .;\n    KEEP({e['object']}({e['section']}))\n    {a}_end = .;\n"

        def group(kind):
            return ''.join(entry(e) for e in self.sections if e['kind'] == kind)

        registry = ''
        for (begin, end), entries in self.registries.items():
            registry += f'    . = ALIGN({max(e["align"] for e in entries)});\n    {begin} = .;\n'
            registry += ''.join(entry(e) for e in entries)
            registry += f'    {end} = .;\n'

        def replace(path, changes):
            text = path.read_text(encoding='ascii')
            for old, new in changes:
                require(text.count(old) == 1, f'link template anchor changed: {old}')
                text = text.replace(old, new)
            path.write_text(text, encoding='ascii')

        replace(link / 'app.ld', [
            ('    *(.ram_text .ram_text.*)', '    audio/*.o(.ram_text .ram_text.*) guard/*.o(.ram_text .ram_text.*) c/*.o(.ram_text .ram_text.*)\n' + group('ram_code')),
            ('    *(.data .data.* .sdata .sdata.*)', '    audio/*.o(.data .data.* .sdata .sdata.*) guard/*.o(.data .data.* .sdata .sdata.*) c/*.o(.data .data.* .sdata .sdata.*)\n' + group('data')),
            ('    *(.bss .bss.* .sbss .sbss.* COMMON)', '    audio/*.o(.bss .bss.* .sbss .sbss.* COMMON) guard/*.o(.bss .bss.* .sbss .sbss.* COMMON) c/*.o(.bss .bss.* .sbss .sbss.* COMMON)\n' + group('zero') + '    . = ALIGN(4);'),
        ])
        replace(link / 'append.ld', [('    hyperrig_mini_c_end = .;',
                                     group('flash_code') + group('rodata') + registry + '    hyperrig_mini_c_end = .;')])

    def verify_link(self, data, application, output):
        elf, table = symbols(data)
        by_name = {}
        for s in table:
            if s.name and s['st_shndx'] != 'SHN_UNDEF':
                by_name.setdefault(s.name, []).append(s)

        def one(name):
            got = by_name.get(name, [])
            require(len({s['st_value'] for s in got}) == 1, f'linked symbol missing/ambiguous: {name}')
            return got[0]

        for name in self.used | set(self.exports):
            one(name)
        placement = []
        for e in self.sections:
            start, end = one(e['anchor'] + '_start')['st_value'], one(e['anchor'] + '_end')['st_value']
            section = '.bss' if e['kind'] == 'zero' else '.ram' if e['kind'] in ('data', 'ram_code') else '.append'
            dest = elf.get_section_by_name(section)
            require(dest is not None and dest['sh_addr'] <= start <= end <= dest['sh_addr'] + dest['sh_size']
                    and end - start == e['bytes'] and start % e['align'] == 0, f'section outside declared layout: {e["section"]}')
            require(section != '.bss' or dest['sh_type'] == 'SHT_NOBITS', 'zero storage was not emitted as NOBITS')
            placement.append({**e, 'start': hex(start), 'end': hex(end), 'output': section})
        require(one('ultrarig_bss_start')['st_value'] % 4 == 0 and one('ultrarig_bss_size')['st_value'] % 4 == 0,
                'startup zero span is not word aligned')
        gates = []
        for name, binding in self.private.items():
            target, proof = one(binding['symbol']), binding['abi']
            require(one(name)['st_value'] == application[binding['symbol']] == target['st_value'], f'stale private import: {name}')
            section = elf.get_section(target['st_shndx']) if isinstance(target['st_shndx'], int) else None
            record = {'import': name, 'symbol': binding['symbol'], 'address': hex(target['st_value']), 'held': False}
            if proof and section is not None and section['sh_type'] == 'SHT_PROGBITS':
                offset = target['st_value'] - section['sh_addr']
                require(0 <= offset < offset + proof['bytes'] <= section['sh_size'], 'ABI evidence extends beyond its target section')
                actual = sha(section.data()[offset:offset + proof['bytes']])
                record.update(bytes=proof['bytes'], sha256=actual, held=actual == proof['sha256'])
            gates.append(record)
        self.verify_copies(output / 'link')
        report = {'manifest_sha256': self.digest, 'builder_support_sha256': self.support_digest,
                  'inputs_sha256': {str(p): h for p, h in self.inputs.items()},
                  'required_exports': self.exports, 'placement': placement, 'private_imports': gates,
                  'abi_body_fingerprints_match': all(g['held'] for g in gates), 'bluetooth_ready': False,
                  'hardware_test': False, 'resident_code_removed': False,
                  'remaining_gates': ['full calling-convention and ownership review', 'production placement and memory validation',
                                      'radio/audio integration and separately approved hardware qualification']}
        (output / 'sdk-abi-gate.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        require(report['abi_body_fingerprints_match'], 'ABI reproving required for the final application layout; see sdk-abi-gate.json')
        self.verify_inputs()
        return report
