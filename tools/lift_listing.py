"""Whole functions of the pedal's application as C, from a built firmware's program.

    python -B tools/lift_listing.py BUILD/link/app.elf OUT_FOLDER FUNCTION [FUNCTION ...] [--no-callees]

Writes OUT_FOLDER/lifted.c (one C function `void f_NAME(struct hr_cpu *c)` for each function asked for and, unless --no-callees,
for everything they call by name), lifted.h, and image.bin (the program's bytes at their addresses, for the pedal's memory).
The functions that are called but not translated are listed as `missing`.

How a function is read: from its first instruction along its branches, never by sweeping, as tables and numbers lie between
instructions. What each instruction is in C comes from tools/lift_rules.py, whose rules tools/lift_check_rules.py proves against
upstream's models; what is the translator's own is here: labels, the pair of two instructions that are issued together, if
blocks, repeat loops, table branches, calls and returns. It follows upstream's simulator (upstream/pi32v2-isa/tools/llvm/sim.py)
and tools/mini_sim.py step for step.

Registers are local variables of a C function. They are written to the shared `struct hr_cpu` before a call and at a return,
and read from it after a call: the application was compiled with every function knowing which registers its callees leave
alone, so every register is part of every call. The carry is given by additions and subtractions only; a function in which a
form that takes the carry could meet one from anything else is refused. HyperRig code; the C it writes is the application's."""
from __future__ import annotations

import argparse
import re
import struct
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
for path in ('upstream/pi32v2-isa/tools/hwtest', 'upstream/pi32v2-isa'):
    sys.path.insert(0, str(ROOT / path))
import check  # noqa: E402
import lift_rules as rules  # noqa: E402
from pi32v2isa import asm, objdump, table  # noqa: E402

CARRY_GIVERS = ('add', 'sub', 'rsub', 'addc', 'subc')          # the families whose rule gives the carry
CARRY_TAKERS = ('addc', 'subc')
try:                                                     # the entries whose model was seen to change the carry (tools/lift_census.py)
    import json as _json
    WRITES_CARRY = {i for i, e in _json.loads((ROOT / 'build/base-census.json').read_text(encoding='utf-8'))['entries'].items()
                    if (e.get('flag_bits_seen_written') or 0) & 2 and i.split('.')[0] not in CARRY_GIVERS}
    WRITES_FLAGS = {i for i, e in _json.loads((ROOT / 'build/base-census.json').read_text(encoding='utf-8'))['entries'].items()
                    if (e.get('flag_bits_seen_written') or 0) and i.split('.')[0] not in CARRY_GIVERS}
except OSError:
    WRITES_CARRY = WRITES_FLAGS = set()
OUT = 'c->r[0] = r0; c->r[1] = r1; c->r[2] = r2; c->r[3] = r3; c->r[4] = r4; c->r[5] = r5; c->r[6] = r6; c->r[7] = r7; c->r[8] = r8; c->r[9] = r9; ' \
      'c->r[10] = r10; c->r[11] = r11; c->r[12] = r12; c->r[13] = r13; c->r[14] = r14; c->r[15] = r15; c->sp = sp; c->fc = fc; c->fz = fz; c->rets = rets;'
IN = 'r0 = c->r[0]; r1 = c->r[1]; r2 = c->r[2]; r3 = c->r[3]; r4 = c->r[4]; r5 = c->r[5]; r6 = c->r[6]; r7 = c->r[7]; r8 = c->r[8]; r9 = c->r[9]; ' \
     'r10 = c->r[10]; r11 = c->r[11]; r12 = c->r[12]; r13 = c->r[13]; r14 = c->r[14]; r15 = c->r[15]; sp = c->sp; fc = c->fc; fz = c->fz; rets = c->rets;'


class Refused(Exception):
    pass


class Program:
    def __init__(self, path):
        with open(path, 'rb') as f:
            elf = ELFFile(f)
            self.sections = [(s['sh_addr'], s.data()) for s in elf.iter_sections() if s['sh_type'] == 'SHT_PROGBITS' and s['sh_addr'] and s['sh_size']]
            symbols = [(s['st_value'], s.name, s['st_info']['type']) for s in elf.get_section_by_name('.symtab').iter_symbols() if s.name and s['st_value']]
        self.functions = {name: address for address, name, kind in symbols if kind == 'STT_FUNC'}
        self.named = {}
        for address, name, kind in sorted(symbols, key=lambda x: (x[2] != 'STT_FUNC', x[1])):
            self.named.setdefault(address, name)
        # every function's address: two of one name (file-local ones of the product's C) are two functions
        self.starts = sorted({address for address, name, kind in symbols if kind == 'STT_FUNC'})
        places = {}
        for address, name, kind in symbols:
            if kind == 'STT_FUNC':
                places.setdefault(name, set()).add(address)
        self.twice = {name for name, where in places.items() if len(where) > 1}
        self.start_set = set(self.starts)
        self.tab = table.load()
        self.decoder = objdump.Decoder(self.tab)

    def bytes_at(self, address, size):
        for base, data in self.sections:
            if base <= address and address + size <= base + len(data):
                return data[address - base:address - base + size]
        return None

    def c_name_of(self, address):
        """The C name of what is at an address: its name, with the address where two functions have that name."""
        name = self.named.get(address, f'{address:#x}')
        return c_name(name) + (f'_{address:x}' if name in self.twice else '')

    def end_of(self, start):
        """The first address that is another function's, or the section's end."""
        later = [a for a in self.starts if a > start]
        for base, data in self.sections:
            if base <= start < base + len(data):
                return min(later[0] if later else 1 << 32, base + len(data))
        raise Refused(f'{start:#x} is in no section')

    def decode(self, address):
        data = self.bytes_at(address, 2)
        if data is None:
            raise Refused(f'{address:#x}: no bytes')
        word = data[0] | data[1] << 8
        size = self.decoder.length_of(word)
        got = self.decoder.decode(self.bytes_at(address, size), 0)
        if got is None:
            raise Refused(f'{address:#x}: no instruction decodes here')
        insn, raw, size, text = got
        return insn, raw, size, text.strip()


def c_name(name):
    return 'f_' + re.sub(r'\W', '_', name)


class Function:
    """One function, read along its branches."""

    def __init__(self, program, name, start):
        self.p, self.name, self.start, self.end = program, name, start, program.end_of(start)
        self.items, self.labels, self.calls, self.tail = {}, set(), set(), set()
        self.taken = set()                               # functions whose address it has as a number: they are called through registers
        todo = [start]
        while todo:
            at = todo.pop()
            while at is not None and at not in self.items:
                if not self.start <= at < self.end:
                    raise Refused(f'{name}: runs out of itself at {at:#x}')
                item = self.item(at)
                self.items[at] = item
                at = None
                for target in item['to']:
                    if target is not None:
                        todo.append(target)

    def one(self, at):
        """One instruction, or a pair: (what, after, texts). what: the rule of the single one, or ('pair', first, second)."""
        insn, raw, size, text = self.p.decode(at)
        op = check.operands(insn, raw)
        for number in re.findall(r'(?<![\w.])\d{8}(?![\w.])', text):
            if int(number) & ~1 in self.p.start_set:
                self.taken.add(int(number) & ~1)
        if insn.id.endswith('.p'):
            base = self.p.tab.by_id(insn.id[:-2])
            first = rules.rule(base.id, text)
            if first[0] not in ('set', 'set64'):
                raise Refused(f'{self.name}: {at:#x}: the first of a pair is `{text}`')
            what, after, texts, ops = self.one(at + size)
            if what[0] == 'pair':
                raise Refused(f'{self.name}: {at:#x}: a pair in a pair')
            return ('pair', first, what, insn.id), after, [text + '  #'] + texts, ops
        return rules.rule(insn.id, text) + (insn.id,), at + size, [text], (insn, op, at, size)

    def item(self, at):
        """An instruction (or a pair, a whole if block, a whole repeat loop) with where it goes on: `to`, the first of which is
        the address that follows when it does not jump (None when nothing follows)."""
        what, after, texts, (insn, op, where, size) = self.one(at)
        kind = what[2] if what[0] == 'pair' else what
        item = {'at': at, 'what': what, 'texts': texts, 'after': after, 'to': [after]}
        k = kind[0]
        if k == 'branch':
            target = where + size + op[asm.branch_field(insn)]
            item['target'] = target
            if not self.start <= target < self.end:
                if kind[1] is not None:
                    raise Refused(f'{self.name}: {at:#x}: a conditional jump out of the function')
                self.tail.add(target)
                item['to'] = []
            else:
                self.labels.add(target)
                item['to'] = [after, target] if kind[1] is not None else [target]
        elif k == 'call':
            target = where + size + op[asm.branch_field(insn)]
            item['target'] = target
            self.calls.add(target)
        elif k in ('return', 'rts', 'gotor'):
            item['to'] = []
        elif k == 'if':
            parts, cursor = [], after
            for count in (op['t'], op['e']):
                part = []
                for _ in range(count):
                    inner = self.item(cursor)
                    if inner['what'][0] in ('if', 'rep', 'table') or (inner['what'][0] == 'pair' and inner['what'][2][0] in ('if', 'rep', 'table')):
                        raise Refused(f'{self.name}: {cursor:#x}: a block in a block')
                    part.append(inner)
                    cursor = inner['after']
                parts.append(part)
            item['then'], item['else'], item['after'] = parts[0], parts[1], cursor
            leaves = [t for part in parts for inner in part for t in inner['to'][1:]]
            last = [part[-1] for part in parts if part]
            item['to'] = ([cursor] if not last or any(x['to'] and x['to'][0] == x['after'] for x in last) or not parts[1] else []) + leaves
            if cursor not in item['to']:
                item['to'].insert(0, cursor) if any(not part or (part[-1]['to'] and part[-1]['to'][0] == part[-1]['after']) for part in parts) else None
        elif k == 'rep':
            length = op['b'] if insn.id == 'rep.i' else op['n']
            body, cursor = [], after
            while cursor < after + length:
                inner = self.item(cursor)
                if inner['what'][0] not in ('set', 'set64', 'do', 'nothing', 'pair'):
                    raise Refused(f'{self.name}: {cursor:#x}: `{inner["texts"][0]}` in a repeat loop')
                body.append(inner)
                cursor = inner['after']
            if cursor != after + length:
                raise Refused(f'{self.name}: {at:#x}: the repeat loop does not end with an instruction')
            item['body'], item['after'], item['to'] = body, cursor, [cursor]
        elif k == 'table':
            width, end = kind[2], where + size
            targets, n, least = [], 0, None
            while least is None or end + n * width < least:
                entry = int.from_bytes(self.p.bytes_at(end + n * width, width), 'little')
                target = end + 2 * entry
                if not self.start <= target < self.end or target < end + (n + 1) * width:
                    break                                # no way of the table: the byte that fills up to the code behind it
                targets.append(target)
                least = target if least is None else min(least, target)
                n += 1
            if not targets:
                raise Refused(f'{self.name}: {at:#x}: a table branch without a table')
            item['targets'] = targets
            self.labels.update(targets)
            item['to'] = [None] + targets
        if at != self.start and False:
            pass
        return item

    # --- writing the C ---
    def statement(self, what):
        """C of a rule that falls through."""
        k = what[0]
        if k == 'set':
            pairs, carry = what[1], what[2]
            if len(pairs) == 1 and carry is None:
                return f'{pairs[0][0]} = {pairs[0][1]};'
            lines = [f'uint32_t t{n} = {expr};' for n, (_, expr) in enumerate(pairs)]
            lines += [f'fv = {carry.replace("ADD_C", "ADD_V", 1)}; fc = {carry}; fr = t0;'] if carry is not None else []
            lines += [f'{name} = t{n};' for n, (name, _) in enumerate(pairs)]
            return '{ ' + ' '.join(lines) + ' }'
        if k == 'set64':
            return f'{{ uint64_t t = {what[3]}; {what[1]} = (uint32_t)(t >> 32); {what[2]} = (uint32_t)t; }}'
        if k == 'do':
            return what[1]
        if k == 'nothing':
            return ';'
        if k == 'system':
            return f'{OUT} hr_system(c, "{what[1]}"); {IN}'
        raise Refused(f'{self.name}: no statement for {what}')

    def control(self, item, what, lines, pad):
        """C of what ends or leaves: after anything a pair has done first."""
        k = what[0]
        if k == 'branch':
            target = item['target']
            jump = f'goto L_{target:x};' if target in self.labels else f'{{ {OUT} HR_TAIL({self.p.c_name_of(target)})(c); return; }}'
            lines.append(f'{pad}{"if (" + what[1] + ") " if what[1] is not None else ""}{jump}')
        elif k == 'call':
            target = item['target']
            lines.append(f'{pad}{OUT} c->rets = {item["after"]:#x}u; {self.p.c_name_of(target)}(c); {IN}')
        elif k == 'callr':
            lines.append(f'{pad}{OUT} c->rets = {item["after"]:#x}u; hr_call(c, {what[1]}); {IN}')
        elif k == 'gotor':
            lines.append(f'{pad}{OUT} hr_call(c, {what[1]}); return;')
        elif k == 'return':
            lines.append(f'{pad}{what[1]} {OUT} return;')
        elif k == 'rts':
            lines.append(f'{pad}{OUT} return;')
        elif k == 'table':
            cases = ' '.join(f'case {n * (2 if what[2] == 2 else 1)}u: goto L_{t:x};' for n, t in enumerate(item['targets']))
            lines.append(f'{pad}switch ({what[1]}) {{ {cases} default: hr_fault(c, "{self.name}: a table branch beyond its table"); return; }}')
        else:
            raise Refused(f'{self.name}: no control for {what}')

    watched = False                                       # every instruction says the registers before it (hr_watch)
    hooked = frozenset()                                  # addresses before whose instruction the running program is asked (hr_hook)
    yields = False                                        # where a function begins, the running program may let something else go first (hr_due, hr_yield)

    def write(self, item, lines, pad='    '):
        what = item['what']
        lines.append(f'{pad}/* {item["at"]:x}: {" | ".join(item["texts"])} */')
        if self.watched:
            lines.append(f'{pad}{OUT} hr_watch(c, {item["at"]:#x}u);')
        if item['at'] in self.hooked:                    # the program that runs the C is asked before this instruction, and may change memory
            lines.append(f'{pad}{OUT} hr_hook(c, {item["at"]:#x}u); {IN}')
        k = what[0]
        if k == 'pair':
            first, second = what[1], what[2]
            temps = [f'uint32_t p{n} = {expr};' for n, (_, expr) in enumerate(first[1])] if first[0] == 'set' else [f'uint64_t p = {first[3]};']
            carry = [f'uint32_t pc_ = {first[2]}, pv_ = {first[2].replace("ADD_C", "ADD_V", 1)};'] if first[0] == 'set' and first[2] is not None else []
            done = [f'{name} = p{n};' for n, (name, _) in enumerate(first[1])] if first[0] == 'set' else [f'{first[1]} = (uint32_t)(p >> 32); {first[2]} = (uint32_t)p;']
            done += ['fc = pc_; fv = pv_; fr = p0;'] if carry else []
            lines.append(f'{pad}{{ {" ".join(temps + carry)}')
            if second[0] in ('set', 'set64', 'do', 'nothing', 'system'):
                lines.append(f'{pad}  {self.statement(second)} {" ".join(done)} }}')
            elif second[0] == 'branch' and second[1] is not None:
                lines.append(f'{pad}  int taken_ = {second[1]}; {" ".join(done)}')
                self.control(item, ('branch', 'taken_'), lines, pad + '  ')
                lines.append(f'{pad}}}')
            elif second[0] == 'return':
                lines.append(f'{pad}  {second[1]} {" ".join(done)} {OUT} return; }}')
            else:
                lines.append(f'{pad}  {" ".join(done)}')
                self.control(item, second, lines, pad + '  ')
                lines.append(f'{pad}}}')
        elif k == 'if':
            lines.append(f'{pad}if ({what[1]}) {{')
            for inner in item['then']:
                self.write(inner, lines, pad + '    ')
            if item['else']:
                lines.append(f'{pad}}} else {{')
                for inner in item['else']:
                    self.write(inner, lines, pad + '    ')
            lines.append(f'{pad}}}')
        elif k == 'rep':
            lines.append(f'{pad}for (uint32_t n_ = {what[1]}; n_; --n_) {{')
            for inner in item['body']:
                self.write(inner, lines, pad + '    ')
            lines.append(f'{pad}}}' + (f' {what[2]} = 0u;' if what[2] else ''))
        elif k in ('set', 'set64', 'do', 'nothing', 'system'):
            lines.append(f'{pad}{self.statement(what)}')
        else:
            self.control(item, what, lines, pad)

    def carry_is_sound(self):
        """Every form that takes the carry is reached, along the straight way, by a carry that an addition or a subtraction gave:
        nothing that writes the carry otherwise (the census has which entries do) and no label, call or block stands between. And
        where psr is read as a number, all four flags are that addition's or subtraction's: nothing that writes any flag between."""
        carry = whole = False
        for at in sorted(self.items):
            item = self.items[at]
            what = item['what']
            if at in self.labels:
                carry = whole = False
            ids = [what[-1]] if what[0] != 'pair' else [what[3][:-2], what[2][-1]]
            reads_psr = [' = psr' in text for text in item['texts']]
            if what[0] == 'pair' and (what[2][-1].split('.')[0] in CARRY_TAKERS or reads_psr[-1]):
                ids, reads_psr = [what[2][-1], what[3][:-2]], reads_psr[::-1]     # the second of a pair reads what was before the first
            for ident, psr in zip(ids, reads_psr):
                family = ident.split('.')[0]
                if family in CARRY_TAKERS and not carry:
                    return f'{at:#x}: `{item["texts"][-1]}` takes a carry that no addition or subtraction gave on the way to it'
                if psr and not whole:
                    return f'{at:#x}: `{item["texts"][-1]}` reads flags that no addition or subtraction gave just before it'
                if family in CARRY_GIVERS:
                    carry = whole = True
                else:
                    if ident in WRITES_CARRY or family == 'testset':
                        carry = False
                    if ident in WRITES_FLAGS or family == 'testset':
                        whole = False
            if what[0] in ('if', 'rep', 'table', 'call', 'callr', 'gotor', 'return', 'rts') or (what[0] == 'pair' and what[2][0] in ('call', 'callr')):
                carry = whole = False
        return None

    def c(self):
        fault = self.carry_is_sound()
        if fault:
            raise Refused(f'{self.name}: {fault}')
        lines = [f'void {self.p.c_name_of(self.start)}(struct hr_cpu *c)', '{',
                 '    uint32_t r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, r13, r14, r15, sp, fc, fz, rets, fv = 0u, fr = 1u;', f'    {IN}', '    (void)fv; (void)fr;']
        if self.yields:
            # where a function begins, the program that runs the C may let something more urgent go first: a look at one word. Not where a
            # loop goes round: the sound's inner loops, which call nothing, stay as they are (a look there doubled a block's time)
            lines.insert(3, '    if (__builtin_expect(hr_due != 0, 0)) hr_yield(c);')
        covered = set()

        def cover(item):
            covered.add(item['at'])
            for part in ('then', 'else', 'body'):
                for inner in item.get(part, ()):
                    cover(inner)

        previous = None
        for at in sorted(self.items):
            if at in covered:
                continue
            item = self.items[at]
            if previous is not None and previous['to'] and previous['to'][0] is not None and previous['to'][0] != at and previous['what'][0] not in ('table',):
                if previous['to'][0] == previous['after']:
                    lines.append(f'    goto L_{previous["after"]:x};')
                    self.labels.add(previous['after'])
            if at in self.labels:
                lines.append(f'L_{at:x}: ;')
            self.write(item, lines)
            cover(item)
            previous = item
        missing = [f'{t:#x}' for t in self.labels if t not in self.items]
        if missing:
            raise Refused(f'{self.name}: a jump into the middle of a block or a pair: {missing}')
        lines.append(f'    hr_fault(c, "{self.name}: fell off its end");')
        lines.append('}')
        return '\n'.join(lines)


HEADER = '''/* Written by tools/lift_listing.py from {source}: do not edit. The application's code in another form: its licence and notice
 * are the application's (third_party/ultrarig/LICENSE.md, NOTICE.md). */
#ifndef HYPERRIG_LIFTED_H
#define HYPERRIG_LIFTED_H
#include <stdint.h>
struct hr_cpu {{ uint32_t r[16], sp, fc, fz, rets; }};
void hr_call(struct hr_cpu *c, uint32_t address);          /* a call through a register: by the table below, or the harness's own */
void hr_fault(struct hr_cpu *c, const char *why);
void hr_hook(struct hr_cpu *c, uint32_t address);           /* with --hook: a service that the program which runs this does itself */
extern volatile int hr_due;                                 /* with --yield: set by that program when something more urgent is due */
void hr_yield(struct hr_cpu *c);                            /* with --yield: called where a function begins while hr_due is set */
void hr_system(struct hr_cpu *c, const char *what);         /* the processor's own instructions */
void hr_trace(struct hr_cpu *c, uint32_t address, int out);  /* with --trace: a function begins (0) or ends (1) */
void hr_watch(struct hr_cpu *c, uint32_t at);                /* with --watch: the registers before the instruction at this address */
{declarations}
struct hr_function {{ uint32_t address; void (*function)(struct hr_cpu *); const char *name; }};
struct hr_stub {{ uint32_t address, value; }};               /* an address that is called through a register and only answers a number */
extern const struct hr_stub hr_stubs[];
extern const unsigned hr_stub_count;
extern const struct hr_function hr_functions[];
extern const unsigned hr_function_count;
#endif
'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('elf', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('functions', nargs='+')
    parser.add_argument('--no-callees', action='store_true')
    parser.add_argument('--trace', action='store_true', help='every call says its registers going in and coming out (hr_trace)')
    parser.add_argument('--watch', action='append', default=[], help='a function whose every instruction says the registers before it (hr_watch)')
    parser.add_argument('--stub', action='append', default=[], help='NAME=VALUE: a function that is not translated and answers VALUE in r0')
    parser.add_argument('--stub-address', action='append', default=[], help='ADDRESS=VALUE: the same for an address that is no function')
    parser.add_argument('--hook', action='append', default=[], help='NAME: a function, or a label that is called, which the program that runs the C does itself (hr_hook)')
    parser.add_argument('--native', action='append', default=[],
                        help="NAME: a function that the program which runs the C has in a form of its own, under the function's name; the translated one is written as NAME_translated, to compare with")
    parser.add_argument('--hook-at', action='append', default=[], help='ADDRESS: the program that runs the C is asked before the instruction there (hr_hook), as a place where a task waits for another')
    parser.add_argument('--yield', dest='yields', action='store_true',
                        help='where a function begins, the C looks at hr_due and calls hr_yield when it is set: a line of the console can be interrupted by the sound')
    parser.add_argument('--follow-data', action='store_true', help='also translate the functions whose address stands as a word in the image: tables of callbacks')
    parser.add_argument('--follow-addresses', action='store_true', help='also translate the functions whose address a translated function has as a number: callbacks')
    args = parser.parse_args(argv)
    program = Program(args.elf)
    todo, done, refused, missing = [], {}, {}, set()
    labels = {name: address for address, name in program.named.items()}          # a service of the pedal's system has a label and is no function of the table
    place = lambda n: program.functions.get(n, labels.get(n))
    stubs = {place(n): int(v, 0) for n, v in (s.split('=') for s in args.stub) if place(n) is not None}
    hooks = {place(n) for n in args.hook if place(n) is not None}
    natives = {place(n) for n in args.native if place(n) is not None}
    hook_ats = frozenset(int(a, 0) for a in args.hook_at)
    stub_addresses = {int(a, 0): int(v, 0) for a, v in (s.split('=') for s in args.stub_address)}
    for name in args.functions:
        if name not in program.functions:
            raise SystemExit(f'{name} is no function of {args.elf}')
        todo.append(program.functions[name])
    def reach(todo):
        while todo:
            start = todo.pop()
            if start in done or start in refused or start in stubs or start in hooks:
                continue
            name = program.named.get(start, f'{start:#x}')
            try:
                function = Function(program, name, start)
                function.watched = name in args.watch
                function.hooked = hook_ats
                function.yields = args.yields
                done[start] = (function, function.c())
            except (Refused, rules.NoRule) as error:
                refused[start] = f'{name}: {error}'
                continue
            for target in sorted(function.calls | function.tail | (function.taken if args.follow_addresses else set())):
                if target in program.starts or program.bytes_at(target, 2) is not None:
                    if args.no_callees:
                        missing.add(target)
                    else:
                        todo.append(target)
                else:
                    missing.add(target)                 # a call to where the image has nothing (a function that was left out of the build): it says so when it is called

    reach(todo)
    asked = set(refused)                                # refused among what the entries reach: the caller is told
    tabled = set()
    if args.follow_data:
        # A function whose address stands as a word in the image is called through a table (an effect's description, a list of
        # callbacks): it is taken in too. Such a word may be chance, and such a function may be one of the lowest layer that
        # has no rule: one that is refused here stays a function that says so when it is called, and the run is not failed.
        for base, data in program.sections:
            for k in range((-base) % 4, len(data) - 3, 4):
                address = int.from_bytes(data[k:k + 4], 'little') & ~1
                if address in program.start_set:
                    tabled.add(address)
        tabled -= set(done) | set(refused) | set(stubs) | hooks
        reach(sorted(tabled))
    wanted = sorted(set(done) | set(refused) | missing | set(stubs) | hooks)
    names = {a: program.c_name_of(a) for a in wanted}
    args.out.mkdir(parents=True, exist_ok=True)
    # for each function of the running program's own form: its translation's name, and a word that says the build has it
    declarations = '\n'.join([f'void {names[a]}(struct hr_cpu *c);' for a in wanted]
                             + [f'void {names[a]}_translated(struct hr_cpu *c);\n#define HR_NATIVE_{names[a][2:]} 1' for a in sorted(natives & set(done))])
    (args.out / 'lifted.h').write_bytes(HEADER.format(source=args.elf.as_posix(), declarations=declarations).encode('utf-8'))
    body = ['/* Written by tools/lift_listing.py: do not edit. */', '#include "hr_lift.h"', '#include "lifted.h"', '']
    if args.trace:
        # a function is its body under another name, between two lines of the trace; a jump into another function goes to that body
        body += ['#define HR_TAIL(f) b##f'] + [f'void b{names[a]}(struct hr_cpu *c);' for a in sorted(done)] + ['']
        for a, (_, code) in sorted(done.items()):
            head = f'void {names[a]}(struct hr_cpu *c)\n{{'
            assert code.startswith(head)
            body.append(f'void b{names[a]}(struct hr_cpu *c)\n{{' + code[len(head):] + '\n')
            body.append(f'void {names[a]}(struct hr_cpu *c) {{ hr_trace(c, {a:#x}u, 0); b{names[a]}(c); hr_trace(c, {a:#x}u, 1); }}\n')
    else:
        body += ['#define HR_TAIL(f) f', '']
        for a, (_, code) in sorted(done.items()):
            if a in natives:                            # the running program's own form has the name; this one is what it is compared with
                head = f'void {names[a]}(struct hr_cpu *c)\n{{'
                assert code.startswith(head)
                code = f'void {names[a]}_translated(struct hr_cpu *c)\n{{' + code[len(head):]
            body.append(code + '\n')
    for a in sorted((set(refused) | missing) - set(stubs) - hooks):
        body.append(f'void {names[a]}(struct hr_cpu *c) {{ hr_fault(c, "{names[a]} is not translated"); }}')
    for a in sorted(hooks - set(stubs)):
        body.append(f'void {names[a]}(struct hr_cpu *c) {{ hr_hook(c, {a:#x}u); }}        /* a service of the pedal\'s system: the program that runs this does it */')
    for a, value in sorted(stubs.items()):
        marks = (f'hr_trace(c, {a:#x}u, 0); ', f' hr_trace(c, {a:#x}u, 1);') if args.trace else ('', '')
        body.append(f'void {names[a]}(struct hr_cpu *c) {{ {marks[0]}c->r[0] = {value & 0xFFFFFFFF}u;{marks[1]} }}        /* a service of the pedal: answered, not run */')
    if args.trace:                                      # a jump into a function that is only answered goes to its answer
        body += [f'void b{names[a]}(struct hr_cpu *c) {{ {names[a]}(c); }}' for a in sorted(set(wanted) - set(done))]
    body.append('const struct hr_stub hr_stubs[] = {')
    body += [f'    {{ {a:#x}u, {value & 0xFFFFFFFF}u }},' for a, value in sorted(stub_addresses.items())] + ['    { 0u, 0u }', '};']
    body.append(f'const unsigned hr_stub_count = {len(stub_addresses)};')
    body.append('const struct hr_function hr_functions[] = {')
    body += [f'    {{ {a:#x}u, {names[a]}, "{program.named.get(a, hex(a))}" }},' for a in wanted]
    body += ['};', 'const unsigned hr_function_count = sizeof hr_functions / sizeof *hr_functions;', '']
    (args.out / 'lifted.c').write_bytes('\n'.join(body).encode('utf-8'))
    image = b''.join(struct.pack('<II', base, len(data)) + data for base, data in program.sections)
    (args.out / 'image.bin').write_bytes(image)
    print(f'{len(done)} functions translated, {sum(len(f.items) for f, _ in done.values())} instructions read; refused {len(asked)}; called but left out {len(missing)}'
          + (f'; {len(tabled)} more were taken in for their address in the image\'s data, {len(set(refused) - asked)} of those refused' if args.follow_data else ''))
    for why in [refused[a] for a in sorted(asked)][:20]:
        print('  refused:', why[:300])
    main.last = {'done': sorted(done), 'refused': dict(refused), 'names': names}
    return 0 if not asked else 1


if __name__ == '__main__':
    raise SystemExit(main())
