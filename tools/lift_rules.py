"""What one instruction of the pedal's processor is in C: the rules of the translator (tools/lift_listing.py).

An instruction comes as its table entry's id and its canonical text, as upstream's decoder prints it (`r0 = r5 + 3748`,
`r1 = b[r1+0] (u)`, `if (r0 != 7) goto 24`). `rule(ident, text)` gives what it does:

    ('set', [(register, C expression), ...], carry or None)
        registers that get new values, every expression read before any register is written; and the carry afterwards
    ('do', C statement)
        anything else that falls through: stores, loads that move their address, multiply-accumulate from memory
    ('branch', C condition or None, operand)      a jump to the instruction's end plus the operand, when the condition holds
    ('call', operand) ('callr', register) ('gotor', register) ('return', C statement) ('rts',)
    ('if', C condition) ('rep', C count, register to clear or None) ('table', register, 1 or 2)
    ('nothing',)                                   csync, ssync, nop: nothing that a program sees
    ('system', name)                               the processor's own: left to the harness as a named hook

The C reads and writes the registers as variables r0..r15 and sp, the carry as fc, the flag of `testset` as fz, and the pedal's
memory through LD8U LD8S LD16U LD16S LD32 LD64 and ST8 ST16 ST32 ST64 (tools/lift/hr_lift.h). Nothing here is believed for itself:
tools/lift_check_rules.py runs every rule against the upstream model of its entry."""
from __future__ import annotations

import re

R = r'(r\d+)'
P = r'(r\d+)_(r\d+)'
N = r'(-?(?:0x[0-9A-Fa-f]+|\d+))'
X = r'(r\d+|-?(?:0x[0-9A-Fa-f]+|\d+))'                 # a register or a number


class NoRule(Exception):
    pass


def num(text):
    return f'{int(text, 0) & 0xFFFFFFFF}u'


def val(text):
    """A register's name, or a number as an unsigned constant."""
    return text if text.startswith('r') or text == 'sp' else num(text)


def pair(high, low):
    return f'PAIR({high}, {low})'


def set_pair(high, low, expr):
    """Both words of a pair from one 64-bit expression, read before either is written."""
    return ('set64', high, low, expr)


SIZES = {'': 4, 'b': 1, 'h': 2, 'd': 8}
MEM = r'([bhd]?)\[\s*([^\]]+?)\s*\]'


def address(inside):
    """(C address, statement before the access, statement after it) of what stands between the brackets."""
    inside = inside.replace(' ', '')
    m = re.fullmatch(r'(r\d+|sp)(?:\+(-?(?:0x[0-9A-Fa-f]+|\d+)))?', inside)
    if m:
        return (f'{m[1]} + {num(m[2])}' if m[2] else m[1]), '', ''
    m = re.fullmatch(r'(r\d+)\+(r\d+)(?:<<(\d))?', inside)
    if m:
        return (f'{m[1]} + ({m[2]} << {m[3]})' if m[3] else f'{m[1]} + {m[2]}'), '', ''
    m = re.fullmatch(r'(r\d+)\+\+=(r\d+|-?(?:0x[0-9A-Fa-f]+|\d+))', inside)             # the access, then the address moves
    if m:
        return m[1], '', f'{m[1]} += {val(m[2])};'
    m = re.fullmatch(r'\+\+(r\d+)=(r\d+|-?(?:0x[0-9A-Fa-f]+|\d+))', inside)             # the address moves, then the access
    if m:
        return m[1], f'{m[1]} += {val(m[2])};', ''
    raise NoRule(f'address {inside}')


def load(size, signed, where):
    return {1: 'LD8S' if signed else 'LD8U', 2: 'LD16S' if signed else 'LD16U', 4: 'LD32', 8: 'LD64'}[size] + f'({where})'


def store(size, where, value):
    return {1: 'ST8', 2: 'ST16', 4: 'ST32', 8: 'ST64'}[size] + f'({where}, {value});'


CARRY_ADD = 'ADD_C({a}, {b}, {c})'
CARRY_SUB = 'ADD_C({a}, ~({b}), {c})'
BINARY = {'+': '{a} + {b}', '-': '{a} - {b}', '*': '{a} * {b}', '&': '{a} & {b}', '|': '{a} | {b}', '^': '{a} ^ {b}'}
SHIFT = {'<<': 'SHL', '>>': 'SHR', '>>>': 'SAR', '<>': 'ROR'}
COMPARE = {'==': '==', '!=': '!=', '<': '<', '<=': '<=', '>': '>', '>=': '>='}
FLOAT = {'+': 'F_ADD', '-': 'F_SUB', '*': 'F_MUL', '/': 'F_DIV'}
FCOMPARE = {'==': 'F_EQ', '<': 'F_LT', '<=': 'F_LE', '>': 'F_GT', '>=': 'F_GE', 'u<': 'F_ULT', 'u<=': 'F_ULE', 'u>': 'F_UGT', 'u>=': 'F_UGE', 'u!=': 'F_UNE'}


def binary(op, a, b):
    """(C expression, carry or None) of `a op b` on 32 bits."""
    if op in SHIFT:
        return f'{SHIFT[op]}({a}, {b})', None
    if op == '+':
        return f'{a} + {b}', CARRY_ADD.format(a=a, b=b, c='0u')
    if op == '-':
        return f'{a} - {b}', CARRY_SUB.format(a=a, b=b, c='1u')
    return BINARY[op].format(a=a, b=b), None


def condition(prefix, a, op, b):
    """if: unsigned; ifs: signed; iff: single-precision floating point."""
    if prefix == 'iff':
        return f'{FCOMPARE[op]}({a}, {b})'
    if prefix == 'ifs':
        return f'(int32_t){a} {COMPARE[op]} (int32_t){b}'
    return f'{a} {COMPARE[op]} {b}'


def rule(ident, text):
    text = re.sub(r'\s+#$', '', text.strip())
    family = ident.split('.')[0]

    # --- nothing, and the processor's own ---
    if family in ('csync', 'ssync', 'nop', 'pfetch'):
        return ('nothing',)
    m = re.fullmatch(rf'{R} = psr', text)
    if m:                                               # the flags as a number: of the addition or subtraction that came last
        return ('set', [(m[1], 'HR_FLAGS(fr, fc, fv)')], None)
    m = re.fullmatch(rf'{R} = rets', text)
    if m:                                               # where the function goes back to, as its caller left it: the pedal's address
        return ('set', [(m[1], 'rets')], None)
    if family in ('cli', 'sti', 'lockset', 'lockclr', 'rti', 'flush', 'flushinv', 'iflush', 'btbclr', 'trigger', 'sevg') or re.search(r'\b(psr|icfg|cnum|reti|rete|retx|usp|ssp)\b', text):
        return ('system', text)

    # --- calls, jumps, returns ---
    m = re.fullmatch(rf'call {N}', text)
    if m:
        return ('call', int(m[1], 0))
    m = re.fullmatch(rf'call {R}', text)
    if m:
        return ('callr', m[1])
    m = re.fullmatch(rf'goto {N}', text)
    if m:
        return ('branch', None, int(m[1], 0))
    m = re.fullmatch(rf'goto {R}', text)
    if m:
        return ('gotor', m[1])
    if text == 'rts':
        return ('rts',)
    m = re.fullmatch(r'(ifs?) \((r\d+) (==|!=|<=|>=|<|>) (r\d+|-?(?:0x[0-9A-Fa-f]+|\d+))\) goto ' + N, text)
    if m:
        return ('branch', condition(m[1], m[2], m[3], val(m[4])), int(m[5], 0))
    m = re.fullmatch(r'iff \((r\d+) (u?(?:==|!=|<=|>=|<|>)) (r\d+)\) goto ' + N, text)
    if m:
        return ('branch', condition('iff', m[1], m[2], m[3]), int(m[4], 0))
    m = re.fullmatch(r'if \(\((r\d+) & (r\d+|-?(?:0x[0-9A-Fa-f]+|\d+))\) (==|!=) 0\) goto ' + N, text)
    if m:
        return ('branch', f'({m[1]} & {val(m[2])}) {m[3]} 0u', int(m[4], 0))
    m = re.fullmatch(rf'if \(--{R} != 0\) goto {N}', text)
    if m:
        return ('branch', f'--{m[1]} != 0u', int(m[2], 0))
    m = re.fullmatch(rf'ifeq goto {N}', text)
    if m:
        return ('branch', 'fz', int(m[1], 0))
    m = re.fullmatch(r'(ifs?) \((r\d+) (==|!=|<=|>=|<|>) (r\d+|-?(?:0x[0-9A-Fa-f]+|\d+))\) \{', text)
    if m:
        return ('if', condition(m[1], m[2], m[3], val(m[4])))
    m = re.fullmatch(r'iff \((r\d+) (u?(?:==|!=|<=|>=|<|>)) (r\d+)\) \{', text)
    if m:
        return ('if', condition('iff', m[1], m[2], m[3]))
    m = re.fullmatch(r'if \(\((r\d+) & (r\d+|-?(?:0x[0-9A-Fa-f]+|\d+))\) (==|!=) 0\) \{', text)
    if m:
        return ('if', f'({m[1]} & {val(m[2])}) {m[3]} 0u')
    m = re.fullmatch(rf'rep \S+ {R} \{{', text) if ident == 'rep' else None
    if m:
        return ('rep', m[1], m[1])
    m = re.fullmatch(rf'rep {N} {N} \{{', text) if ident == 'rep.i' else None
    if m:
        return ('rep', num(m[2]), None)
    m = re.fullmatch(rf'sp = {R}', text)
    if m:                                               # the stack goes where a register says: a call that wants it aligned, and its way back
        return ('do', f'sp = {m[1]};')
    if re.fullmatch(rf'sp = (?:{R}|{N})', text):
        return ('system', text)
    m = re.fullmatch(rf'{R} = rev8\({R}\)', text)
    if m:
        return ('set', [(m[1], f'REV8({m[2]})')], None)
    m = re.fullmatch(rf'tb([bh]) \[{R}\]', text)
    if m:
        return ('table', m[2], 1 if m[1] == 'b' else 2)

    # --- the stack: what a function keeps, and its return ---
    m = re.fullmatch(r'\[--sp\] = \{(.+)\}', text)
    if m:
        names = registers(m[1])
        lines = [f'sp -= {4 * len(names)}u;'] + [f'ST32(sp + {4 * k}u, {n});' for k, n in enumerate(names)]
        return ('do', ' '.join(lines))
    if text == '[--sp] = rets':
        return ('do', 'sp -= 4u; ST32(sp, rets);')
    m = re.fullmatch(r'\{(.+)\} = \[sp\+\+\]', text)
    if m:
        names = registers(m[1])
        lines = [f'{n} = LD32(sp + {4 * k}u);' for k, n in enumerate(names) if n != 'pc'] + [f'sp += {4 * len(names)}u;']
        return ('return' if 'pc' in names else 'do', ' '.join(lines))
    if text == 'pc = [sp++]':
        return ('return', 'sp += 4u;')
    m = re.fullmatch(rf'sp \+= {N}', text)
    if m:
        return ('do', f'sp += {num(m[1])};')
    m = re.fullmatch(rf'{R} = sp \+ {N}', text)
    if m:
        return ('set', [(m[1], f'sp + {num(m[2])}')], None)
    m = re.fullmatch(rf'{R} = sp', text)
    if m:
        return ('set', [(m[1], 'sp')], None)

    # --- memory: several registers at once ---
    m = re.fullmatch(rf'\[{R}\+\] = \{{(.+)\}}', text)
    if m:
        names = registers(m[2])
        return ('do', ' '.join(f'ST32({m[1]} + {4 * k}u, {n});' for k, n in enumerate(names)))
    m = re.fullmatch(rf'\{{(.+)\}} = \[{R}\+\]', text)
    if m:
        names = registers(m[1])
        return ('set', [(n, f'LD32({m[2]} + {4 * k}u)') for k, n in enumerate(names)], None)

    # --- multiply-accumulate into a pair, from registers or from memory ---
    m = re.fullmatch(rf'{P} (=|\+=|-=) (.+?)\s?\*\s?(.+?) \(([su])\)', text)
    if m:
        high, low, how, left, right, sign = m.groups()
        before, after, factors = [], [], []
        for side in (left, right):
            g = re.fullmatch(MEM, side.strip())
            if g:
                where, pre, post = address(g[2])
                before.append(pre)
                after.append(post)
                factors.append(load(SIZES[g[1]], sign == 's' if SIZES[g[1]] < 4 else False, where))
            else:
                factors.append(side.strip())
        wide = 'SMUL64' if sign == 's' else 'UMUL64'
        product = f'{wide}({factors[0]}, {factors[1]})'
        total = product if how == '=' else f'{pair(high, low)} {how[0]} {product}'
        if not any(before + after):
            return set_pair(high, low, total)
        return ('do', ' '.join(filter(None, before)) + f' {{ uint64_t t = {total}; {high} = (uint32_t)(t >> 32); {low} = (uint32_t)t; }} ' + ' '.join(filter(None, after)))

    # --- pairs ---
    m = re.fullmatch(rf'{P} = {P}', text)
    if m:
        return ('set', [(m[1], m[3]), (m[2], m[4])], None)
    m = re.fullmatch(rf'{P} = {N}', text)
    if m:
        return ('set', [(m[1], '0u' if int(m[3], 0) >= 0 else '0xFFFFFFFFu'), (m[2], num(m[3]))], None)
    m = re.fullmatch(rf'{P} (>>>|>>|<<|<>)= {X}', text)
    if m:
        return set_pair(m[1], m[2], f'{SHIFT[m[3]]}64({pair(m[1], m[2])}, {val(m[4])})')
    m = re.fullmatch(rf'{P} = {P} / {R} \(([su])\)', text)
    if m:
        return set_pair(m[1], m[2], f'{"SDIV64" if m[6] == "s" else "UDIV64"}({pair(m[3], m[4])}, {m[5]})')
    m = re.fullmatch(rf'{P} = d\[(.+)\]', text)
    if m:
        where, pre, post = address(m[3])
        if pre or post:
            return ('do', f'{pre} {{ uint64_t t = LD64({where}); {m[1]} = (uint32_t)(t >> 32); {m[2]} = (uint32_t)t; }} {post}')
        return set_pair(m[1], m[2], f'LD64({where})')
    m = re.fullmatch(rf'd\[(.+)\] = {P}', text)
    if m:
        where, pre, post = address(m[1])
        if pre:
            return ('do', f'{{ uint64_t v = {pair(m[2], m[3])}; {pre} ST64({where}, v); }}')
        return ('do', f'{pre} ST64({where}, {pair(m[2], m[3])}); {post}'.strip())

    # --- loads ---
    m = re.fullmatch(rf'{R} = {MEM}\s*(?:\(([us])\))?', text)
    if m:
        where, pre, post = address(m[3])
        value = load(SIZES[m[2]], m[4] == 's', where)
        if pre or post:
            return ('do', f'{pre} {{ uint32_t t = {value}; {post} {m[1]} = t; }}'.strip())
        return ('set', [(m[1], value)], None)

    # --- stores, and memory changed in place ---
    m = re.fullmatch(rf'{MEM} = {X}', text)
    if m:
        where, pre, post = address(m[2])
        if pre:                                         # what is stored is what the register held before the address moved: `[++r0=8] = r0`
            return ('do', f'{{ uint32_t v = {val(m[3])}; {pre} {store(SIZES[m[1]], where, "v")} }}')
        return ('do', f'{pre} {store(SIZES[m[1]], where, val(m[3]))} {post}'.strip())
    m = re.fullmatch(rf'{MEM} (\+|-|&|\||\^|>>>|>>|<<)= (~?)(?:\(?{N} << {R}\)?|{X})', text)
    if m:
        size, inside, op, invert, bit, by, plain = m.groups()
        where, pre, post = address(inside)
        operand = f'({num(bit)} << ({by} & 31u))' if by else val(plain)
        operand = f'~{operand}' if invert else operand
        if pre:
            expr, _ = binary(op, load(SIZES[size], False, where), 'v')
            return ('do', f'{{ uint32_t v = {operand}; {pre} {store(SIZES[size], where, expr)} }}')
        expr, _ = binary(op, load(SIZES[size], False, where), operand)
        return ('do', f'{pre} {store(SIZES[size], where, expr)} {post}'.strip())

    # --- one register from others ---
    m = re.fullmatch(rf'{R} = {X}', text)
    if m:
        return ('set', [(m[1], val(m[2]))], None)
    m = re.fullmatch(rf'{R} = (s|u)(max|min)\({R}, {R}\)', text)
    if m:
        return ('set', [(m[1], f'{m[2].upper()}{m[3].upper()}({m[4]}, {m[5]})')], None)
    m = re.fullmatch(rf'{R} = f(max|min)\({R}, {R}\)', text)
    if m:
        return ('set', [(m[1], f'F_{m[2].upper()}({m[3]}, {m[4]})')], None)
    m = re.fullmatch(rf'{R} = (abs|clz|itof|utof)\({R}\)', text)
    if m:
        return ('set', [(m[1], f'{m[2].upper()}({m[3]})')], None)
    m = re.fullmatch(rf'{R} = (ftoi|ftou)\({R}\) \(trunc\)', text)
    if m:
        return ('set', [(m[1], f'{m[2].upper()}({m[3]})')], None)
    m = re.fullmatch(rf'{R} = (u|s)extra\({R}, p:{N}, l:{N}\)', text)
    if m:
        return ('set', [(m[1], f'{m[2].upper()}EXTRA({m[3]}, {int(m[4], 0)}, {int(m[5], 0)})')], None)
    m = re.fullmatch(rf'{R} <= insert\({R}, p:{N}, l:{N}\)', text)
    if m:
        return ('set', [(m[1], f'INSERT({m[1]}, {m[2]}, {int(m[3], 0)}, {int(m[4], 0)})')], None)
    m = re.fullmatch(rf'{R} = {R}\.(b0|l) \(([us])\)', text)
    if m:
        bits = 8 if m[3] == 'b0' else 16
        return ('set', [(m[1], f'(uint32_t)(int32_t)(int{bits}_t){m[2]}' if m[4] == 's' else f'{m[2]} & {(1 << bits) - 1}u')], None)
    m = re.fullmatch(rf'{R} = ~{R}', text)
    if m:
        return ('set', [(m[1], f'~{m[2]}')], None)
    m = re.fullmatch(rf'{R} = -{R}', text)
    if m:
        return ('set', [(m[1], f'0u - {m[2]}')], CARRY_SUB.format(a='0u', b=m[2], c='1u'))
    m = re.fullmatch(rf'{R} = {R} \+ {R} \+ c', text)
    if m:
        return ('set', [(m[1], f'{m[2]} + {m[3]} + fc')], CARRY_ADD.format(a=m[2], b=m[3], c='fc'))
    m = re.fullmatch(rf'{R} = {R} - {R} - !c', text)
    if m:
        return ('set', [(m[1], f'{m[2]} - {m[3]} - (1u - fc)')], CARRY_SUB.format(a=m[2], b=m[3], c='fc'))
    m = re.fullmatch(rf'{R} = {X} (\+|-|\*|/) {X} \(f\)', text)
    if m:
        return ('set', [(m[1], f'{FLOAT[m[3]]}({val(m[2])}, {val(m[4])})')], None)
    m = re.fullmatch(rf'{R} = {R} / {R} \(([su])\)', text)
    if m:
        return ('set', [(m[1], f'{"SDIV" if m[4] == "s" else "UDIV"}({m[2]}, {m[3]})')], None)
    m = re.fullmatch(rf'{R} = {X} (>>>|>>|<<|<>|\+|-|\*|&|\||\^) (~?)(?:\({N} << {R}\)|{X})', text)
    if m:
        dest, a, op, invert, bit, by, b = m.groups()
        operand = f'({num(bit)} << ({by} & 31u))' if by else val(b)
        operand = f'~{operand}' if invert else operand
        expr, carry = binary(op, val(a), operand)
        return ('set', [(dest, expr)], carry)
    m = re.fullmatch(rf'{R} (>>>|>>|<<|<>|\+|-|\*|&|\||\^)= {X}', text)
    if m:
        expr, carry = binary(m[2], m[1], val(m[3]))
        return ('set', [(m[1], expr)], carry)
    m = re.fullmatch(rf'testset b\[{R}\]', text)
    if m:
        return ('do', f'fz = LD8U({m[1]}) >> 2 & 1u; ST8({m[1]}, 0xFFu);')      # the flags are the old byte's low bits: ifeq reads bit 2
    raise NoRule(f'{ident}: {text}')


def registers(text):
    """The registers of a list in braces, at rising addresses: the lowest register lowest, the special ones behind them."""
    names = []
    for part in text.replace(' ', '').split(','):
        m = re.fullmatch(r'r(\d+)-r(\d+)', part)
        if m:
            lo, hi = sorted((int(m[1]), int(m[2])))
            names += [f'r{k}' for k in range(lo, hi + 1)]
        else:
            names.append(part)
    plain = sorted((n for n in names if re.fullmatch(r'r\d+', n)), key=lambda n: int(n[1:]))
    return plain + [n for n in names if not re.fullmatch(r'r\d+', n)]
