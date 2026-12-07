"""Which entries of the processor's table the application's functions use, from a built firmware's program (ELF), with a few real
instances of each and with what the upstream models say of each: whether it has a model, whether its model reads the flags, and
which flags it writes.

    python -B tools/lift_census.py BUILD/link/app.elf OUT.json

The translator of tools/lift needs a rule for every entry listed here, and its rules are proven against these instances."""
from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[1]
for path in ('upstream/pi32v2-isa/tools/hwtest', 'upstream/pi32v2-isa/tools/llvm', 'upstream/pi32v2-isa'):
    sys.path.insert(0, str(ROOT / path))
import check  # noqa: E402
from pi32v2isa import objdump, table  # noqa: E402

INSTANCES = 8


def functions_of(path):
    """(address, bytes up to the next function or the section's end, name) of every function, and the sections."""
    with open(path, 'rb') as f:
        elf = ELFFile(f)
        sections = [(s['sh_addr'], s.data(), s.name) for s in elf.iter_sections() if s['sh_type'] == 'SHT_PROGBITS' and s['sh_addr'] and s['sh_size']]
        starts = sorted({(s['st_value'], s.name) for s in elf.get_section_by_name('.symtab').iter_symbols() if s['st_info']['type'] == 'STT_FUNC' and s['st_value']})
    out = []
    for k, (address, name) in enumerate(starts):
        for base, data, _ in sections:
            if base <= address < base + len(data):
                end = min(base + len(data), starts[k + 1][0] if k + 1 < len(starts) and starts[k + 1][0] > address else 1 << 32)
                out.append((address, data[address - base:end - base], name))
    return out, sections


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    tab = table.load()
    decoder = objdump.Decoder(tab)                       # every entry: the chip has the floating point and the rest
    models = check.load_models()
    functions, _ = functions_of(argv[0])
    counts, instances, stopped, total = Counter(), defaultdict(dict), [], 0
    for address, code, name in functions:
        at = 0
        while at < len(code):
            got = decoder.decode(code, at)
            if got is None:
                stopped.append(f'{name}+{at:#x}')
                break
            insn, raw, length, text = got
            counts[insn.id] += 1
            total += 1
            if len(instances[insn.id]) < INSTANCES:
                instances[insn.id].setdefault(code[at:at + length].hex(), {'at': address + at, 'text': text, 'in': name})
            at += length
    rng = random.Random(1)
    entries = {}
    for ident, count in counts.most_common():
        insn = tab.by_id(ident)
        model = models.get(ident)
        reads, writes = None, None
        if model is not None and not check.takes_state(model):
            reads, writes = False, 0
            for word, _ in instances[ident].items():
                raw = decoder.decode(bytes.fromhex(word), 0)[1]
                op = check.operands(insn, raw)
                for _ in range(24):
                    R = [rng.choice((0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, rng.getrandbits(32), rng.getrandbits(8))) for _ in range(16)]
                    try:
                        seen = [model(list(R), flags, op) for flags in (0, 15, 2, 4)]
                    except Exception:                    # a model that wants its hardware run's context
                        reads = None
                        break
                    if any(s[0] != seen[0][0] for s in seen):
                        reads = True
                    for flags, (_, out) in zip((0, 15, 2, 4), seen):
                        if out is not None:
                            writes |= (out ^ flags) & 15     # bits that came out other than they went in
                if reads is None:
                    break
        entries[ident] = {'count': count, 'syntax': insn.syntax, 'fields': {n: f.kind for n, f in insn.fields.items()}, 'block': bool(insn.block),
                          'model': model is not None, 'state': bool(model is not None and check.takes_state(model)), 'reads_flags': reads,
                          'flag_bits_seen_written': writes, 'instances': instances[ident]}
    Path(argv[1]).write_text(json.dumps({'functions': len(functions), 'instructions': total, 'stopped': stopped, 'entries': entries}, indent=1), encoding='utf-8')
    readers = [i for i, e in entries.items() if e['reads_flags']]
    unknown = [i for i, e in entries.items() if e['reads_flags'] is None]
    print(f'{len(functions)} functions, {total} instructions, {len(entries)} entries; without a model: {[i for i, e in entries.items() if not e["model"]]}')
    print(f'entries whose model reads the flags ({len(readers)}):', ' '.join(f'{i}:{entries[i]["count"]}' for i in readers))
    print(f'entries whose model needs the memory or the stack ({sum(e["state"] for e in entries.values())}), or its run\'s context ({len(unknown) - sum(e["state"] for e in entries.values())})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
