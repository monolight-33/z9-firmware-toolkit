#!/usr/bin/env python3
"""log_tone_check.py -- static verification of port/logtone/features/log_tone.json.

No qemu, no emulator of the firmware: bytes + capstone only.
  A  feature file is pure ASCII, patches 4-byte aligned, inside the payload, no
     overlap, and no write into the all-zero part of the 2nd copy buffer
     (build_all.py's "injecting into forbidden window" rule)
  B  the cold-start copy bound is lifted 0x408CF900 -> 0x40C00000
  C  each of the 5 hook sites carries a single B to a 16-aligned cave address
  D  each hook: ends with "b site+4"; replays the PRISTINE stock word exactly
     (first for rgb/nlg, last for tone_force/m2/m1); saves/restores every
     register the tail instruction still reads (+ nzcv where flags cross the
     site); m2/m1 pin the row stride with msub; the only absolute addresses
     materialised inside the cave are the expected RAM byte / colour tables
  E  set_common: strb w8 -> state byte, set(0x06000F32, 1), mov w0,#0, ret
  F  text_w: instruction-level emulation with the state byte = 1/2/3 must yield
     "N-Log" / "S-Log3" / "Log3G10"
  G  the three option stubs branch to set_common with w8 = 1/2/3
  H  the four value-column sites call text_w with x0 = sp
"""
import json, os, struct, sys

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from capstone.arm64 import (ARM64_OP_IMM, ARM64_OP_REG, ARM64_OP_MEM,
                            ARM64_SFT_LSL)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BASE = 0x40160000
DATA = 0x408E5000
CODE = 0x408E6600
SETSEL = 0x408E2000
STUB_VA = [0x408E1500, 0x408E1540, 0x408E1580]
TEXTW_SITE = [0x40564A58, 0x40564ACC, 0x40564B48, 0x40564BC4]
TONE_MODE_SID = 0x06000F32
SETTER = 0x403E74AC
DEF_RAM = 0xA0FFFD300
FORBID = (0x40C00000, 0x412A817C)
CAVE_OK = (0x408CF900, 0x40C00000)
LIFT = [(0x1029CA0, 0xD2800008), (0x1029CA4, 0xF2A81808)]
TBL = dict(RGB1=DATA + 0x000, RGB2=DATA + 0x600,
           NLG1=DATA + 0xC00, NLG2=DATA + 0xE00,
           M2_1=DATA + 0x1000, M2_2=DATA + 0x1020,
           M1_1=DATA + 0x1040, M1_2=DATA + 0x1060)
HOOKS = [
    dict(key='tone_force', site=0x4111C454, tail=0x4111C458, last=True,
         stp=('x9', 'x10'), nzcv=None, tables=(), stride=False),
    dict(key='rgb', site=0x41123148, tail=0x4112314C, last=False,
         stp=('x10', 'x11'), nzcv=None,
         tables=(TBL['RGB1'], TBL['RGB2']), stride=False),
    dict(key='nlg', site=0x41123314, tail=0x41123318, last=False,
         stp=('x10', 'x11'), nzcv=None,
         tables=(TBL['NLG1'], TBL['NLG2']), stride=False),
    dict(key='m2', site=0x4111F8EC, tail=0x4111F8F0, last=True,
         stp=('x12', 'x13'), nzcv='x13',
         tables=(TBL['M2_1'], TBL['M2_2']), stride=True),
    dict(key='m1', site=0x4111EC4C, tail=0x4111EC50, last=True,
         stp=('x15', 'x16'), nzcv='x16',
         tables=(TBL['M1_1'], TBL['M1_2']), stride=True),
]
MD = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
MD.detail = True
FAIL = []


def bad(tag, msg):
    FAIL.append('%-11s %s' % (tag, msg))
    print('  FAIL %-11s %s' % (tag, msg))


def ok(tag, msg):
    print('  PASS %-11s %s' % (tag, msg))


def regname(ins, i=0):
    if i >= len(ins.operands):
        return None
    if ins.operands[i].type != ARM64_OP_REG:
        return None
    return ins.reg_name(ins.operands[i].reg)


def imm_of(ins, i=1):
    if i >= len(ins.operands) or ins.operands[i].type != ARM64_OP_IMM:
        return None
    return ins.operands[i].imm


def shift_of(ins):
    """capstone keeps "lsl #16" on the immediate operand, not as a 3rd operand"""
    if len(ins.operands) >= 2 and ins.operands[1].type == ARM64_OP_IMM:
        sh = ins.operands[1].shift
        if sh.type == ARM64_SFT_LSL:
            return sh.value
    return 0


def mem_of(ins):
    for op in ins.operands:
        if op.type == ARM64_OP_MEM:
            return ins.reg_name(op.mem.base), op.mem.disp
    return None, None


def branch_target(ins):
    for op in ins.operands:
        if op.type == ARM64_OP_IMM:
            return op.imm
    return None


def const_apply(ins, consts, made=None):
    """track movz/movk (also the 'mov #imm' alias); True if the insn was consumed.
    "made" collects every complete (>= 17 bit) constant as it is materialised, so
    a register reused for table-A / table-B keeps both entries."""
    r = regname(ins)
    if r is None:
        return False
    if ins.mnemonic in ('mov', 'movz'):
        v = imm_of(ins)
        if v is None:
            return False
        consts[r] = v
    elif ins.mnemonic == 'movk':
        v = imm_of(ins)
        if v is None:
            return False
        sh = shift_of(ins)
        consts[r] = (consts.get(r, 0) & ~(0xFFFF << sh)) | (v << sh)
    else:
        return False
    if made is not None and consts[r] > 0xFFFF:
        made.add(consts[r])
    return True


def scan_consts(body):
    """collect completed movz/movk constant groups (partials are dropped)"""
    consts, made, pend = {}, set(), None
    for x in body:
        if const_apply(x, consts):
            r = regname(x)
            if pend and pend[0] != r and pend[1] > 0xFFFF:
                made.add(pend[1])
            pend = (r, consts[r])
            continue
        if pend and pend[1] > 0xFFFF:
            made.add(pend[1])
        pend = None
    if pend and pend[1] > 0xFFFF:
        made.add(pend[1])
    return consts, made


def dis(eg, va, n):
    return list(MD.disasm(bytes(eg[va - BASE:va - BASE + 4 * n]), va))


def eg_payload(path):
    sys.path.insert(0, os.path.join(ROOT, 'tool'))
    import decrypt_firmware as fw
    key = fw.load_key(os.path.join(ROOT, 'nikon_key.json'))
    plain = fw.decrypt(open(path, 'rb').read(), *key)
    body = plain[0x20:]
    mods = fw.validate_firmware(memoryview(body))
    eg = [m for m in mods if m[0].startswith('eg')][0]
    return bytearray(body[eg[1]:eg[1] + eg[2] - 2])


def check_file(patch, stock):
    raw = open(os.path.join(HERE, 'features', 'log_tone.json'), 'rb').read()
    try:
        raw.decode('ascii')
    except UnicodeDecodeError:
        bad('ASCII', 'features/log_tone.json is not pure ASCII')
    else:
        ok('ASCII', 'features/log_tone.json is pure ASCII (%d B, %d patches)'
           % (len(raw), len(patch)))
    ivs = []
    for p in patch:
        off = int(p['eg_offset'], 16)
        h = p['new']
        n = len(h) // 2
        if len(h) % 2 or n % 4:
            bad('LAYOUT', '%s: %d hex chars / %d B not 4-byte aligned' % (p['name'], len(h), n))
            continue
        va = BASE + off
        if not (BASE <= va < BASE + len(stock)) or va + n > BASE + len(stock):
            bad('LAYOUT', '%s: VA 0x%X outside the payload' % (p['name'], va))
            continue
        old = stock[off:off + n]
        if not (va + n - 1 < FORBID[0] or va > FORBID[1]) and not any(old):
            bad('FORBID', '%s: 0x%X lands in the all-zero 2nd buffer' % (p['name'], va))
        ivs.append((va, va + n, p['name']))
    ivs.sort()
    for a, b in zip(ivs, ivs[1:]):
        if a[1] > b[0]:
            bad('OVERLAP', '%s / %s share byte 0x%X' % (a[2], b[2], a[1] - 1))
    if not any(f.startswith(('LAYOUT', 'OVERLAP', 'FORBID')) for f in FAIL):
        ok('LAYOUT', '%d patches inside the payload, 4-byte aligned, no overlap'
           % len(patch))


def check_lift(stock, eg):
    w0 = struct.unpack_from('<I', stock, LIFT[0][0])[0]
    w1 = struct.unpack_from('<I', stock, LIFT[1][0])[0]
    a = struct.unpack_from('<I', eg, LIFT[0][0])[0]
    b = struct.unpack_from('<I', eg, LIFT[1][0])[0]
    if (a, b) != (LIFT[0][1], LIFT[1][1]):
        bad('LIFT', 'eg+0x%X/%X = %08X/%08X, want %08X/%08X'
            % (LIFT[0][0], LIFT[1][0], a, b, LIFT[0][1], LIFT[1][1]))
        return
    old_bound = ((w0 >> 5) & 0xFFFF) | (((w1 >> 5) & 0xFFFF) << 16)
    new_bound = ((a >> 5) & 0xFFFF) | (((b >> 5) & 0xFFFF) << 16)
    if new_bound != 0x40C00000:
        bad('LIFT', 'assembled bound 0x%X != 0x40C00000' % new_bound)
    elif old_bound != 0x408CF900:
        bad('LIFT', 'stock bound was 0x%X, expected 0x408CF900' % old_bound)
    else:
        ok('LIFT', 'copy bound 0x%X -> 0x%X (eg+0x%X/0x%X)'
           % (old_bound, new_bound, LIFT[0][0], LIFT[1][0]))


def check_hooks(eg, stock):
    addr = {}
    for spec in HOOKS:
        w = struct.unpack_from('<I', eg, spec['site'] - BASE)[0]
        ins = dis(eg, spec['site'], 1)[0]
        if ins.mnemonic != 'b':
            bad('SITE', '%s @0x%X = %s %s, expected b' % (spec['key'], spec['site'],
                                                          ins.mnemonic, ins.op_str))
            continue
        t = branch_target(ins)
        if not (CAVE_OK[0] <= t < CAVE_OK[1]):
            bad('SITE', '%s: b -> 0x%X outside cave window [0x%X,0x%X)'
                % (spec['key'], t, CAVE_OK[0], CAVE_OK[1]))
        if t & 0xF:
            bad('SITE', '%s: hook 0x%X not 16-aligned' % (spec['key'], t))
        addr[spec['key']] = t
        ok('SITE', '%s site 0x%X word %08X -> hook 0x%X'
           % (spec['key'], spec['site'], w, t))

    allowed = set([DEF_RAM, SETTER, CODE]) | set(TBL.values())
    allowed |= set(TEXTW_SITE) | set(STUB_VA) | set(addr.values())
    allowed |= set(s['tail'] for s in HOOKS)

    for spec in HOOKS:
        tag = spec['key']
        t = addr.get(tag)
        if t is None:
            continue
        ins = dis(eg, t, 0x40)
        body, end = [], None
        for i, x in enumerate(ins):
            if x.mnemonic == 'b' and branch_target(x) == spec['tail']:
                end = i
                break
            body.append(x)
        if end is None:
            bad('TAIL', '%s: no "b 0x%X" inside 0x100 bytes of 0x%X'
                % (tag, spec['tail'], t))
            continue
        ok('TAIL', '%s: %d insns, last is b 0x%X == site+4 (0x%X)'
           % (tag, end, branch_target(ins[end]), spec['tail']))

        words = [struct.unpack_from('<I', bytes(eg[ins[i].address - BASE:
                                                   ins[i].address - BASE + 4]))[0]
                 for i in range(end)]
        sw = struct.unpack_from('<I', stock, spec['site'] - BASE)[0]
        hits = [i for i, w in enumerate(words) if w == sw]
        want = end - 1 if spec['last'] else 0
        if hits == [want]:
            ok('REPLAY', '%s: stock %08X (%s) replayed at insn %d/%d (%s)'
               % (tag, sw, dis(stock, spec['site'], 1)[0].mnemonic, want, end - 1,
                  'first' if not spec['last'] else 'last'))
        else:
            bad('REPLAY', '%s: stock word %08X at %s, expected [%d]'
                % (tag, sw, hits, want))

        consts, seen = scan_consts(body)
        want_set = set(spec['tables']) | set([DEF_RAM])
        if seen - allowed:
            bad('LITERAL', '%s: unexpected absolute %s'
                % (tag, sorted('0x%X' % v for v in seen - allowed)))
        elif want_set - seen:
            bad('LITERAL', '%s: missing %s'
                % (tag, sorted('0x%X' % v for v in want_set - seen)))
        else:
            ok('LITERAL', '%s: %s' % (tag, ', '.join('0x%X' % v for v in sorted(seen))))

        txt = ['%s %s' % (x.mnemonic, x.op_str) for x in body]
        a, b = spec['stp']
        stp = [s for s in txt if s.startswith('stp ') and (' %s, %s,' % (a, b)) in s]
        ldp = [s for s in txt if s.startswith('ldp ') and (' %s, %s,' % (a, b)) in s]
        if not (stp and ldp):
            bad('SAVE', '%s: missing stp/ldp %s,%s' % (tag, a, b))
        elif spec['nzcv']:
            if not [s for s in txt if s.startswith('mrs %s, nzcv' % spec['nzcv'])] or \
               not [s for s in txt if s.startswith('msr nzcv, %s' % spec['nzcv'])]:
                bad('SAVE', '%s: nzcv not carried in %s' % (tag, spec['nzcv']))
            else:
                ok('SAVE', '%s: %s+%s and nzcv saved/restored' % (tag, a, b))
        else:
            ok('SAVE', '%s: %s+%s saved/restored' % (tag, a, b))
        if spec['stride']:
            ms = [x for x in body if x.mnemonic == 'msub']
            if not ms:
                bad('STRIDE', '%s: no msub row-stride fixup' % tag)
            else:
                ok('STRIDE', '%s: %s %s' % (tag, ms[0].mnemonic, ms[0].op_str))


def check_set_common(eg):
    ins = dis(eg, SETSEL, 24)
    body = []
    for x in ins:
        body.append(x)
        if x.mnemonic == 'ret':
            break
    consts, made = scan_consts(body)
    txt = ['%s %s' % (x.mnemonic, x.op_str) for x in body]
    sid = [v for v in made if v == TONE_MODE_SID]
    ram = [v for v in made if v == DEF_RAM]
    val = [s for s in txt if s in ('mov w1, #1', 'mov w1, #0x1')]
    if sid and ram and val:
        ok('SETCOMMON', 'writes RAM 0x%X = w8 then set(0x%X, 1)' % (DEF_RAM, TONE_MODE_SID))
    else:
        bad('SETCOMMON', 'missing pieces (sid=%s ram=%s val=%s): %s'
            % (bool(sid), bool(ram), bool(val), txt))
    bl = [x for x in body if x.mnemonic == 'bl']
    if len(bl) == 1 and branch_target(bl[0]) == SETTER:
        ok('SETCOMMON', 'bl 0x%X == stock setting setter(id, value)' % SETTER)
    else:
        bad('SETCOMMON', 'bl targets %s, want [0x%X]'
            % ([hex(branch_target(x)) for x in bl], SETTER))
    sb = [x for x in body if x.mnemonic == 'strb']
    if sb:
        rb, disp = mem_of(sb[0])
        if consts.get(rb, 0) + (disp or 0) == DEF_RAM:
            ok('SETCOMMON', 'strb %s -> 0x%X (state byte)' % (regname(sb[0]), DEF_RAM))
        else:
            bad('SETCOMMON', 'strb base %s = 0x%X (+%d), want 0x%X'
                % (rb, consts.get(rb, 0), disp or 0, DEF_RAM))
    else:
        bad('SETCOMMON', 'no strb: the option value is never stored')
    if txt[-1] == 'ret ' or txt[-1] == 'ret':
        z = [s for s in txt if s in ('mov w0, #0', 'mov w0, #0x0')]
        if z:
            ok('SETCOMMON', 'returns 0 -> sub page closes (ret0)')
        else:
            bad('SETCOMMON', 'ret without mov w0,#0: %s' % txt[-4:])
    else:
        bad('SETCOMMON', 'does not end in ret: %s' % txt[-4:])


def emu_text_w(eg):
    base = CODE
    ins = dis(eg, base, 0x40)
    got = {}
    for val in (0, 1, 2, 3):
        regs, mem, buf, pc, steps = {'x0': 0}, {DEF_RAM: val}, bytearray(16), 0, 0
        while pc < len(ins) and steps < 300:
            steps += 1
            x = ins[pc]
            m, ops = x.mnemonic, x.op_str
            if const_apply(x, regs):
                pass
            elif m == 'ldrb':
                rb, disp = mem_of(x)
                if rb not in regs:
                    bad('TEXTW', 'ldrb base %s unknown' % rb)
                    return
                regs[regname(x)] = mem.get(regs[rb] + (disp or 0), 0)
            elif m == 'str':
                rb, disp = mem_of(x)
                rs = regname(x)
                if rb not in regs or rs not in regs:
                    bad('TEXTW', 'str with unknown operand: %s %s' % (m, ops))
                    return
                if regs[rb] != 0:
                    bad('TEXTW', 'str to 0x%X: expected to write through x0=sp'
                        % regs[rb])
                    return
                struct.pack_into('<I', buf, disp or 0, regs[rs] & 0xFFFFFFFF)
            elif m in ('cmp', 'subs', 'sub'):
                rn = regname(x)
                rv = regs.get(rn)
                if rv is None:
                    bad('TEXTW', 'cmp on unknown reg %s' % rn)
                    return
                sv = imm_of(x)
                sv = regs.get(regname(x, 1), 0) if sv is None else sv
                regs['_z'] = (rv - sv) & 0xFFFFFFFF
            elif m == 'b.eq':
                pc = (branch_target(x) - base) // 4 if regs.get('_z', 1) == 0 else pc + 1
                continue
            elif m == 'b.ne':
                pc = (branch_target(x) - base) // 4 if regs.get('_z', 0) != 0 else pc + 1
                continue
            elif m == 'ret':
                got[val] = bytes(buf).split(b'\x00')[0].decode('ascii', 'replace')
                break
            else:
                bad('TEXTW', 'unsupported insn %s %s' % (m, ops))
                return
            pc += 1
        else:
            bad('TEXTW', 'did not return for RAM=%d' % val)
            return
    want = {0: 'N-Log', 1: 'N-Log', 2: 'S-Log3', 3: 'Log3G10'}
    for v, w in want.items():
        if got.get(v) == w:
            ok('TEXTW', 'state %d -> "%s"' % (v, got[v]))
        else:
            bad('TEXTW', 'state %d -> %r, want %r' % (v, got.get(v), w))


def check_stubs(eg):
    for n, va in enumerate(STUB_VA):
        a, b = dis(eg, va, 2)
        t = branch_target(b)
        if a.mnemonic == 'mov' and regname(a) == 'w8' and imm_of(a) == n + 1 \
           and b.mnemonic == 'b' and t == SETSEL:
            ok('STUB', 'option %d stub 0x%X: w8=%d, b 0x%X (set_common)'
               % (n, va, n + 1, t))
        else:
            bad('STUB', 'option %d stub 0x%X: "%s %s" / "%s %s"'
                % (n, va, a.mnemonic, a.op_str, b.mnemonic, b.op_str))


def check_value_sites(eg):
    for va in TEXTW_SITE:
        w = struct.unpack_from('<5I', eg, va - BASE)
        a, b = dis(eg, va, 2)
        t = branch_target(b)
        if w[0] == 0x910003E0 and b.mnemonic == 'bl' and t == CODE \
           and w[2] == w[3] == w[4] == 0xD503201F:
            ok('VALUESITE', '0x%X: mov x0,sp / bl 0x%X / nop x3' % (va, t))
        else:
            bad('VALUESITE', '0x%X: %08X %08X.., bl->%s' % (va, w[0], w[1], t))


def main():
    doc = json.load(open(os.path.join(HERE, 'features', 'log_tone.json')))
    patch = doc['patch']
    print('log_tone.json: name=%s supersedes=%s'
          % (doc.get('name'), ','.join(doc.get('supersedes', []))))
    stock = eg_payload(os.path.join(ROOT, 'port', 'base', 'v3.bin'))
    check_file(patch, stock)
    eg = bytearray(stock)
    for p in patch:
        off = int(p['eg_offset'], 16)
        n = len(p['new']) // 2
        eg[off:off + n] = bytes.fromhex(p['new'])
    check_lift(stock, eg)
    print('-- 5 imaging hooks')
    check_hooks(eg, stock)
    print('-- menu plumbing')
    check_set_common(eg)
    check_stubs(eg)
    check_value_sites(eg)
    print('-- value column text')
    emu_text_w(eg)
    print()
    if FAIL:
        print('%d CHECK(S) FAILED' % len(FAIL))
        return 1
    print('ALL %s' % 'CHECKS PASSED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
