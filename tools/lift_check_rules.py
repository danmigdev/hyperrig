"""Every rule of tools/lift_rules.py against the upstream model of its table entry.

    python -B tools/lift_check_rules.py CENSUS.json OUT_FOLDER [--cases N] [--only ID ...]

CENSUS.json is what tools/lift_census.py wrote: the entries the application uses, with real instances of each. For each instance
the rule's C is compiled (with the C compiler of the machine: on Windows the one of WSL) and run on random registers, carry and
memory; the same instruction is run on the same state by upstream's model (through the checks' simulator, tools/mini_sim.py); the
registers, sp, the carry where the rule gives one, the stores and, for a branch or a block opener, whether it is taken, are compared.

What is not compared here, because it is the translator's and not a rule's: calls, returns through pc, table branches, repeat
loops and the processor's own instructions. A carry is compared only where a rule gives one: add, subtract and the two forms that
take the carry. This runs on a PC; it says nothing of a pedal."""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import lift_rules as rules  # noqa: E402
import mini_sim as sim  # noqa: E402

for path in ('upstream/pi32v2-isa/tools/hwtest', 'upstream/pi32v2-isa'):
    sys.path.insert(0, str(ROOT / path))
import check  # noqa: E402
from pi32v2isa import objdump  # noqa: E402

M = 0xFFFFFFFF
CODE = 0x01C40000                                       # where the instruction under test stands
EDGES = (0, 1, 2, 0x7F, 0x80, 0xFF, 0x7FFF, 0x8000, 0xFFFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0x3F800000, 0xBF800000, 0x40490FDB, 0x7F800000, 0x7FC00000)


def pattern(address):
    """The byte that memory holds where nothing was stored: the same here and in the C."""
    return ((address & M) * 2654435761 >> 24) & 0xFF


class Memory(sim.Memory):
    def _page(self, a):
        p = self.pages.get(a >> 12)
        if p is None:
            base = (a >> 12) << 12
            p = self.pages[a >> 12] = bytearray(pattern(base + k) for k in range(4096))
        return p


def linux(path):
    path = Path(path).resolve()
    return path.as_posix() if os.name != 'nt' else f'/mnt/{path.drive[0].lower()}{path.as_posix()[2:]}'


def shell(command, timeout=900):
    argv = ['sh', '-c', command] if os.name != 'nt' else ['wsl', '-e', 'sh', '-c', command]
    return subprocess.run(argv, capture_output=True, timeout=timeout)


def state(rng, memory_form):
    """Registers, sp and carry. For a form that touches memory the registers are addresses of words, far from one another."""
    if memory_form:
        R = [(0x01C00000 + rng.randrange(0x100, 0x7000) * 8) & M for _ in range(16)]
        for k in rng.sample(range(16), 4):
            R[k] = rng.choice((0, 4, 8, 16, 64, 256)) if rng.random() < 0.7 else rng.getrandbits(32)
    else:
        R = [rng.choice(EDGES) if rng.random() < 0.45 else rng.getrandbits(32) >> rng.choice((0, 0, 0, 8, 16, 24)) for _ in range(16)]
    return R, 0x01C60000 + rng.randrange(0x100, 0x800) * 4, rng.getrandbits(1)


def body(kind):
    """The C of a rule's result, as statements on the variables of a case."""
    if kind[0] == 'set':
        lines = [f'uint32_t t{k} = {expr};' for k, (_, expr) in enumerate(kind[1])]
        if kind[2] is not None:
            lines.append(f'uint32_t tc = {kind[2]}, tv = {kind[2].replace("ADD_C", "ADD_V", 1)};')
        lines += [f'{name} = t{k};' for k, (name, _) in enumerate(kind[1])]
        if kind[2] is not None:
            lines.append('fc = tc; fv = tv; fr = t0;')
        return ' '.join(lines)
    if kind[0] == 'set64':
        return f'uint64_t t = {kind[3]}; {kind[1]} = (uint32_t)(t >> 32); {kind[2]} = (uint32_t)t;'
    if kind[0] == 'do':
        return kind[1]
    if kind[0] == 'return':
        return kind[1]
    if kind[0] in ('branch', 'if'):
        return f'taken = {kind[1]} ? 1u : 0u;' if kind[1] is not None else 'taken = 1u;'
    return None


HEAD = r'''#include <stdio.h>
#include <stdlib.h>
#include "hr_lift.h"
static uint32_t wrote_at[64], wrote_what[64], wrote;
uint32_t HR_LD8(uint32_t a) { for (uint32_t k = wrote; k--;) if (wrote_at[k] == a) return wrote_what[k]; return (uint32_t)(((uint64_t)a * 2654435761u) >> 24) & 0xFFu; }
void HR_ST8(uint32_t a, uint32_t v) { if (wrote < 64u) { wrote_at[wrote] = a; wrote_what[wrote] = v; ++wrote; } }
struct st { uint32_t r[16], sp, fc, rets, flags; };
#define OPEN uint32_t r0 = s->r[0], r1 = s->r[1], r2 = s->r[2], r3 = s->r[3], r4 = s->r[4], r5 = s->r[5], r6 = s->r[6], r7 = s->r[7], r8 = s->r[8], \
    r9 = s->r[9], r10 = s->r[10], r11 = s->r[11], r12 = s->r[12], r13 = s->r[13], r14 = s->r[14], r15 = s->r[15], sp = s->sp, fc = s->fc, rets = s->rets, fz = s->flags >> 2 & 1u, taken = 0, fv = s->flags & 1u, fr = s->flags & 4u ? 0u : s->flags & 8u ? 0x80000000u : 1u; \
    (void)fz; (void)rets; (void)taken;
#define CLOSE s->r[0] = r0; s->r[1] = r1; s->r[2] = r2; s->r[3] = r3; s->r[4] = r4; s->r[5] = r5; s->r[6] = r6; s->r[7] = r7; s->r[8] = r8; s->r[9] = r9; \
    s->r[10] = r10; s->r[11] = r11; s->r[12] = r12; s->r[13] = r13; s->r[14] = r14; s->r[15] = r15; s->sp = sp; s->fc = fc; s->flags = HR_FLAGS(fr, fc, fv); return taken;
'''
TAIL = r'''
int main(int argc, char **argv)
{
    FILE *f = fopen(argv[1], "r");
    unsigned which;
    struct st s;
    (void)argc;
    while (fscanf(f, "%u", &which) == 1) {
        for (int k = 0; k < 16; ++k) fscanf(f, "%x", &s.r[k]);
        fscanf(f, "%x %x %x %x", &s.sp, &s.fc, &s.rets, &s.flags);
        wrote = 0;
        uint32_t taken = cases[which](&s);
        printf("%u", which);
        for (int k = 0; k < 16; ++k) printf(" %x", s.r[k]);
        printf(" %x %x %x %u", s.sp, s.fc | s.flags << 4, taken, wrote);
        for (uint32_t k = 0; k < wrote; ++k) printf(" %x %x", wrote_at[k], wrote_what[k]);
        printf("\n");
    }
    return 0;
}
'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('census', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--cases', type=int, default=40)
    parser.add_argument('--only', nargs='*')
    args = parser.parse_args(argv)
    entries = json.loads(args.census.read_text(encoding='utf-8'))['entries']
    cpu = sim.CPU()
    cpu.mem = Memory()
    decoder = objdump.Decoder(cpu.tab)
    rng = random.Random(3)
    functions, inputs, wanted, skipped, no_rule = [], [], [], {}, {}
    for ident, entry in entries.items():
        if args.only and ident not in args.only:
            continue
        for word, instance in entry['instances'].items():
            try:
                kind = rules.rule(ident, instance['text'])
            except rules.NoRule as error:
                no_rule[ident] = str(error)
                break
            code = body(kind)
            if code is None:
                skipped[ident] = kind[0]
                break
            raw_bytes = bytes.fromhex(word)
            insn, raw, size, text = decoder.decode(raw_bytes, 0)
            base = cpu.tab.by_id(ident[:-2]) if ident.endswith('.p') else insn       # the first of a pair, by itself: its base form
            base_raw = raw
            if base is not insn:
                from pi32v2isa import table
                tp, bp = table.placeholders(insn.syntax), table.placeholders(base.syntax)
                base_raw = dict(zip(bp, (raw[f] for f in tp)))
                base_raw.update({f: raw[f] for f in base.fields if f not in base_raw and f in raw})
            number = len(functions)
            functions.append(f'static uint32_t case_{number}(struct st *s) {{ OPEN {{ {code} }} CLOSE }}   /* {ident}: {text.strip()} */')
            memory_form = '[' in text
            made = 0
            for _ in range(args.cases * 4):
                if made == args.cases:
                    break
                R, sp, carry = state(rng, memory_form)
                cpu.R, cpu.sp, cpu.flags, cpu.rets, cpu.pc = list(R), sp, carry << 1 | rng.choice((0, 1, 4, 5, 8, 9)), 0x01C41000, CODE
                cpu.mem.pages.clear()
                try:
                    res, op, tgt = cpu.effect(base, base_raw, CODE, size, cpu.R)
                except (sim.Misaligned, RuntimeError, ZeroDivisionError, ValueError, KeyError, IndexError, OverflowError):
                    continue
                out = list(R)
                for r, v in (res.get('regs') or {}).items():
                    out[r] = v & M
                taken = None
                if kind[0] == 'if':
                    taken = int((res.get('regs') or {}).get(8) == 0x100)
                    out = list(R)
                elif kind[0] == 'branch':
                    taken = int(bool(res.get('exit')))
                flags = res.get('flags')
                mem = {}
                after = res.get('sp', sp) & M
                for a, v in (res.get('mem') or {}).items():
                    a = int(a, 16) if isinstance(a, str) else a
                    if not (a & M == (sp - 4) & M and v & M == CODE):         # the word the hardware test's runner keeps under the stack: not the instruction's
                        mem[a & M] = v & M
                inputs.append(f'{number} ' + ' '.join(f'{v:x}' for v in R) + f' {sp:x} {carry:x} {cpu.rets:x} {cpu.flags:x}')
                wanted.append({'case': number, 'id': ident, 'text': text.strip(), 'in': R, 'sp_in': sp, 'carry_in': carry, 'regs': out, 'sp': res.get('sp', sp) & M,
                               'carry': None if flags is None else flags >> 1 & 1, 'flags': flags, 'gives_carry': kind[0] == 'set' and kind[2] is not None, 'taken': taken, 'mem': mem})
                made += 1
            if not made:
                skipped[ident] = 'no state the model takes'
    args.out.mkdir(parents=True, exist_ok=True)
    source = HEAD + '\n'.join(functions) + '\nstatic uint32_t (*const cases[])(struct st *) = { ' + ', '.join(f'case_{k}' for k in range(len(functions))) + ' };\n' + TAIL
    (args.out / 'rules.c').write_bytes(source.encode('utf-8'))
    (args.out / 'inputs.txt').write_bytes(('\n'.join(inputs) + '\n').encode('ascii'))
    shutil.copy(ROOT / 'tools/lift/hr_lift.h', args.out / 'hr_lift.h')
    here = linux(args.out)
    built = shell(f'cd {here} && cc -O1 -std=c11 -ffp-contract=off -fno-strict-aliasing -w -o rules rules.c -lm 2>&1 | head -40 && ./rules inputs.txt > outputs.txt; echo done $?')
    said = built.stdout.decode('utf-8', 'replace')
    if 'error' in said:
        print(said[:3000])
        return 2
    bad = {}
    lines = (args.out / 'outputs.txt').read_text(encoding='ascii').splitlines()
    if len(lines) != len(wanted):
        print(f'{len(lines)} results for {len(wanted)} cases: {said[-600:]}')
        return 2
    for line, want in zip(lines, wanted):
        v = [int(x, 16) for x in line.split()[1:]]
        regs, sp, carry, taken, count = v[:16], v[16], v[17] & 1, v[18], int(line.split()[20])
        all_four = v[17] >> 4
        stores = {}
        for k in range(count):
            stores[v[20 + 2 * k]] = v[21 + 2 * k]
        words = {}
        for a in {x & ~3 for x in stores}:
            words[a] = sum((stores.get(a + k, pattern(a + k)) & 0xFF) << 8 * k for k in range(4))
        words = {a: w for a, w in words.items() if w != sum(pattern(a + k) << 8 * k for k in range(4))}
        why = []
        if regs != want['regs']:
            why.append('registers ' + ', '.join(f'r{k}: {regs[k]:#x}, model {want["regs"][k]:#x}' for k in range(16) if regs[k] != want['regs'][k]))
        if sp != want['sp']:
            why.append(f'sp {sp:#x}, model {want["sp"]:#x}')
        if want['gives_carry'] and want['carry'] is not None and carry != want['carry']:
            why.append(f'carry {carry}, model {want["carry"]}')
        if want['gives_carry'] and want['flags'] is not None and all_four != want['flags'] & 15:
            why.append(f'flags {all_four:04b}, model {want["flags"] & 15:04b}')
        if want['taken'] is not None and taken != want['taken']:
            why.append(f'taken {taken}, model {want["taken"]}')
        if words != want['mem']:
            why.append(f'stores {({hex(a): hex(w) for a, w in words.items()})}, model {({hex(a): hex(w) for a, w in want["mem"].items()})}')
        if why:
            bad.setdefault(want['id'], []).append(f'{want["text"]}  in {[hex(x) for x in want["in"]]} sp {want["sp_in"]:#x} carry {want["carry_in"]}: ' + '; '.join(why))
    tried = {w['id'] for w in wanted}
    print(f'{len(tried)} entries tried on {len(wanted)} cases: {len(tried) - len(bad)} agree with their models, {len(bad)} do not')
    print(f'not tried here: {len(skipped)} ({", ".join(sorted(set(skipped.values())))}); without a rule: {len(no_rule)} {sorted(no_rule)[:8]}')
    for ident in sorted(bad, key=lambda i: -entries[i]['count']):
        print(f'{entries[ident]["count"]:6d} {ident}: {len(bad[ident])} cases, e.g. {bad[ident][0][:520]}')
    (args.out / 'result.json').write_text(json.dumps({'tried': sorted(tried), 'bad': bad, 'skipped': skipped, 'no_rule': no_rule}, indent=1), encoding='utf-8')
    return 1 if bad or no_rule else 0


if __name__ == '__main__':
    raise SystemExit(main())
