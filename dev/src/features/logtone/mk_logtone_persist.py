#!/usr/bin/env python3
"""mk_logtone_persist.py -- log_tone with the log selector packed into setting 0x06000F0D.

State cell = 0xA03F31B18 (setting 0x06000F0D):
  bits 0..2 : ProRes grade selector (0..4; owned by prores_lt7p)
  bits 4..5 : log state 0=stock/off 1=N-Log 2=S-Log3 3=Log3G10
Stock Tone mode option handlers (SDR/N-Log/HLG) are re-pointed at tone_* stubs that
update the packed state and then call the stock setter for 0x06000F32.
"""
import argparse, hashlib, json, os, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BASE = 0x40160000
DATA = 0x408E5000
CODE = 0x408E6600
SETSEL = 0x408E2000
STUB_VA = [0x408E1500, 0x408E1540, 0x408E1580]
TEXTW_SITE = [0x40564A58, 0x40564ACC, 0x40564B48, 0x40564BC4]
SRC_JSON = os.path.join(ROOT, 'port', 'logz9', 'log_colour_z9.json')
BASEPATH = os.path.join(ROOT, 'port', 'base', 'v3.bin')

SITES = [
    dict(key='tone_force', site=0x4111C454, tail=0x4111C458, replay_last=True),
    dict(key='rgb',        site=0x41123148, tail=0x4112314C, replay_last=False),
    dict(key='nlg',        site=0x41123314, tail=0x41123318, replay_last=False),
    dict(key='m2',         site=0x4111F8EC, tail=0x4111F8F0, replay_last=True),
    dict(key='m1',         site=0x4111EC4C, tail=0x4111EC50, replay_last=True),
]
TONE_UI = [('sdr', 0x4056F970, 0, 0), ('nlog', 0x4056F980, 1, 1), ('hlg', 0x4056F990, 0, 2)]
TONE_MODE_SID = 0x06000F32
GRADE_SID = 0x06000F0D
GETTER = 0x403E74A8
SETTER = 0x403E74AC
LIFT = [(0x1029CA0, 0xD29F2008, 0xD2800008),
        (0x1029CA4, 0xF2A81188, 0xF2A81808)]
TBL = dict(rgb1=DATA + 0x000, rgb2=DATA + 0x600,
           nlg1=DATA + 0xC00, nlg2=DATA + 0xE00,
           m2_1=DATA + 0x1000, m2_2=DATA + 0x1020,
           m1_1=DATA + 0x1040, m1_2=DATA + 0x1060)
TMP = tempfile.mkdtemp(prefix='mklogpersist')


def asm(src, tag):
    s, o, b = (os.path.join(TMP, tag + e) for e in ('.s', '.o', '.bin'))
    open(s, 'w').write('.text\n' + src + '\n')
    cmd = ('clang --target=aarch64-linux-gnu -c -o %s %s && '
           'aarch64-linux-gnu-objcopy -O binary %s %s && '
           'aarch64-linux-gnu-nm -n %s' % (o, s, o, b, o))
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('asm failed:\n' + r.stdout + r.stderr + '\n' + src)
    syms = {}
    for line in r.stdout.splitlines():
        p = line.split()
        if len(p) == 3 and p[1] in 'tT':
            syms[p[2]] = int(p[0], 16)
    return open(b, 'rb').read(), syms


def ld64(reg, addr):
    return ('    movz %s, #0x%X\n    movk %s, #0x%X, lsl #16\n'
            '    movk %s, #0x%X, lsl #32\n'
            % (reg, addr & 0xFFFF, reg, (addr >> 16) & 0xFFFF, reg, (addr >> 32) & 0xFFFF))


def eg_payload(path):
    sys.path.insert(0, os.path.join(ROOT, 'tool'))
    import decrypt_firmware as fw
    key = fw.load_key(os.path.join(ROOT, 'nikon_key.json'))
    plain = fw.decrypt(open(path, 'rb').read(), *key)
    body = plain[0x20:]
    mods = fw.validate_firmware(memoryview(body))
    eg = [m for m in mods if m[0].startswith('eg')][0]
    return bytes(body[eg[1]:eg[1] + eg[2] - 2])


def stock_word(eg, va):
    return struct.unpack_from('<I', eg, va - BASE)[0]


STATE_RD = lambda reg, tmp: (ld64(tmp, 0xA03F31B18) + '    ldr w%s, [%s]\n    lsr w%s, w%s, #4\n    and w%s, w%s, #3\n'
                             % (reg, tmp, reg, reg, reg, reg))

TEXT_W = """    .balign 16
text_w:
""" + ld64('x9', 0) + """    ldr w10, [x9]
    lsr w10, w10, #4
    and w10, w10, #3
    cmp w10, #2
    b.eq 2f
    cmp w10, #3
    b.eq 3f
    movz w9, #0x2D4E
    movk w9, #0x6F4C, lsl #16
    str w9, [x0]
    mov w10, #0x67
    str w10, [x0, #4]
    ret
2:  movz w9, #0x2D53
    movk w9, #0x6F4C, lsl #16
    str w9, [x0]
    movz w10, #0x3367
    str w10, [x0, #4]
    ret
3:  movz w9, #0x6F4C
    movk w9, #0x3367, lsl #16
    str w9, [x0]
    movz w10, #0x3147
    movk w10, #0x0030, lsl #16
    str w10, [x0, #4]
    ret
"""

SET_COMMON = """    .balign 16
set_common:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    stp x19, x20, [sp, #-16]!
    mov w19, w8
    movz w0, #0xF0D
    movk w0, #0x600, lsl #16
sc_get: bl .+0
    and w0, w0, #7
    orr w1, w0, w19, lsl #4
    movz w0, #0xF0D
    movk w0, #0x600, lsl #16
sc_set1: bl .+0
    mov w1, #1
    movz w0, #0xF32
    movk w0, #0x600, lsl #16
sc_set2: bl .+0
    mov w0, #0
    ldp x19, x20, [sp], #16
    ldp x29, x30, [sp], #16
    ret
"""

TONE_UI_SRC = """    .balign 16
tone_sdr:
    mov w19, #0
    mov w20, #0
    b tone_common
tone_nlog:
    mov w19, #1
    mov w20, #1
    b tone_common
tone_hlg:
    mov w19, #0
    mov w20, #2
    b tone_common
tone_common:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    stp x19, x20, [sp, #-16]!
    movz w0, #0xF0D
    movk w0, #0x600, lsl #16
tu_get: bl .+0
    and w0, w0, #7
    orr w1, w0, w19, lsl #4
    movz w0, #0xF0D
    movk w0, #0x600, lsl #16
tu_set1: bl .+0
    mov w1, w20
    movz w0, #0xF32
    movk w0, #0x600, lsl #16
tu_set2: bl .+0
    ldp x19, x20, [sp], #16
    ldp x29, x30, [sp], #16
    ret
"""


def hook_sources(eg):
    out = []
    for spec in SITES:
        k = spec['key']
        w = stock_word(eg, spec['site'])
        pre = ''
        post = ''
        if k == 'tone_force':
            pre = '    stp x9, x10, [sp, #-0x10]!\n'
            post = STATE_RD('10', 'x10') + """    sub w10, w10, #2
    cmp w10, #1
    b.hi 8f
    mov w16, #1
8:  ldp x9, x10, [sp], #0x10
"""
        elif k == 'rgb':
            post = '    stp x10, x11, [sp, #-0x10]!\n    cmp x9, #3\n    b.ne 8f\n' + STATE_RD('10', 'x10') + """    cmp w10, #2
    b.eq 2f
    cmp w10, #3
    b.ne 8f
""" + ld64('x8', TBL['rgb2']) + """    b 8f
2:
""" + ld64('x8', TBL['rgb1']) + """8:  ldp x10, x11, [sp], #0x10
"""
        elif k == 'nlg':
            post = """    stp x10, x11, [sp, #-0x10]!
    ldr x10, [x19, #0x98]
    ldrb w10, [x10, #0x31]
    cmp w10, #1
    b.ne 8f
""" + STATE_RD('11', 'x11') + """    cmp w11, #2
    b.eq 2f
    cmp w11, #3
    b.ne 8f
""" + ld64('x1', TBL['nlg2']) + """    b 8f
2:
""" + ld64('x1', TBL['nlg1']) + """8:  ldp x10, x11, [sp], #0x10
"""
        elif k == 'm2':
            pre = """    stp x12, x13, [sp, #-0x20]!
    mrs x13, nzcv
""" + STATE_RD('12', 'x12') + """    cmp w12, #2
    b.eq 2f
    cmp w12, #3
    b.ne 8f
""" + ld64('x12', TBL['m2_2']) + """    b 7f
2:
""" + ld64('x12', TBL['m2_1']) + """7:  mov x14, #0x12
    msub x9, x8, x14, x12
8:  msr nzcv, x13
    ldp x12, x13, [sp], #0x20
"""
        elif k == 'm1':
            pre = """    stp x15, x16, [sp, #-0x10]!
    mrs x16, nzcv
""" + STATE_RD('15', 'x15') + """    cmp w15, #2
    b.eq 2f
    cmp w15, #3
    b.ne 8f
""" + ld64('x15', TBL['m1_2']) + """    b 7f
2:
""" + ld64('x15', TBL['m1_1']) + """7:  msub x14, x13, x12, x15
8:  msr nzcv, x16
    ldp x15, x16, [sp], #0x10
"""
        word = '    .word 0x%08X\n' % w
        src = '    .balign 16\nlg_%s_hook:\n' % k
        src += (pre + post + word) if spec['replay_last'] else (word + pre + post)
        src += '    b_%s: b .+0\n' % k
        out.append((spec, src, w))
    return out


def resolve_calls(src, sy, base, mapping):
    for label, target in mapping.items():
        old = '%s: bl .+0' % label
        assert src.count(old) == 1, (label, src.count(old))
        src = src.replace(old, '%s: bl .+%d' % (label, target - (base + sy[label])))
    return src


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=BASEPATH)
    ap.add_argument('--out', default=os.path.join(HERE, 'features', 'log_tone_persist.json'))
    a = ap.parse_args()

    eg = eg_payload(a.base)
    src = json.load(open(SRC_JSON))
    sp = src['patch']
    by = {int(p['eg_offset'], 16): p for p in sp}
    blob = bytes.fromhex(by[DATA - BASE]['new'])
    assert len(blob) == 5396, len(blob)
    assert hashlib.sha256(blob).hexdigest().startswith('a809cba37b4cc3f3'), 'blob changed'

    out = []
    for i in range(0, 11):
        p = dict(sp[i])
        p['name'] = 'menu: ' + sp[i].get('name', '')
        out.append(p)

    for n in range(3):
        b, sy = asm('    mov w8, #%d\n    b .+%d\n' % (n + 1, SETSEL - (STUB_VA[n] + 4)),
                    'stub%d' % n)
        assert len(b) == 8 and not sy, (n, len(b), sy)
        out.append({'eg_offset': '0x%X' % (STUB_VA[n] - BASE),
                    'new': (b + b'\x1f\x20\x03\xd5' * 6).hex(),
                    'name': 'option %d stub: w8=%d -> set_common' % (n, n + 1)})

    sc_src = SET_COMMON
    sc, sy = asm(sc_src, 'sc0')
    sc_src = resolve_calls(sc_src, sy, SETSEL, {'sc_get': GETTER, 'sc_set1': SETTER, 'sc_set2': SETTER})
    sc2, sy2 = asm(sc_src, 'sc1')
    assert sy == sy2 and len(sc) <= 0x80, (len(sc), sy, sy2)
    out.append({'eg_offset': '0x%X' % (SETSEL - BASE), 'new': sc2.hex(),
                'name': 'set_common @0x%X: pack state into 0x%X, set tone, ret 0'
                        % (SETSEL, GRADE_SID)})

    for s in TEXTW_SITE:
        imm = (CODE - (s + 4)) >> 2
        assert imm * 4 == CODE - (s + 4)
        blk = struct.pack('<5I', 0x910003E0, 0x94000000 | (imm & 0x3FFFFFF),
                          0xD503201F, 0xD503201F, 0xD503201F)
        out.append({'eg_offset': '0x%X' % (s - BASE), 'new': blk.hex(),
                    'name': 'value text @0x%X -> text_w' % s})

    hooks = hook_sources(eg)
    txt = TEXT_W
    srcs = txt + ''.join(h[1] for h in hooks) + TONE_UI_SRC
    code, sy = asm(srcs, 'c0')
    srcs2 = srcs
    for spec, _s, _w in hooks:
        k = spec['key']
        x = 'b_%s: b .+0' % k
        y = 'b_%s: b .+%d' % (k, spec['tail'] - (CODE + sy['b_' + k]))
        assert srcs2.count(x) == 1, x
        srcs2 = srcs2.replace(x, y)
    srcs2 = resolve_calls(srcs2, sy, CODE, {'tu_get': GETTER, 'tu_set1': SETTER, 'tu_set2': SETTER})
    code2, sy2 = asm(srcs2, 'c1')
    assert sy == sy2
    assert CODE + len(code2) <= 0x408EFFFC + 4, len(code2)
    out.append({'eg_offset': '0x%X' % (CODE - BASE), 'new': code2.hex(),
                'name': 'cave: text_w + 5 imaging hooks + 3 tone stubs (%d B)' % len(code2)})
    out.append({'eg_offset': '0x%X' % (DATA - BASE), 'new': blob.hex(),
                'name': 'cave: log colour data blob (%d B)' % len(blob)})

    for spec, _s, w in hooks:
        va = spec['site']
        hook = CODE + sy['lg_%s_hook' % spec['key']]
        imm = (hook - va) >> 2
        assert imm * 4 == hook - va
        out.append({'eg_offset': '0x%X' % (va - BASE),
                    'new': struct.pack('<I', 0x14000000 | (imm & 0x3FFFFFF)).hex(),
                    'name': 'hook %s @0x%X (stock %08X) -> 0x%X, tail 0x%X'
                            % (spec['key'], va, w, hook, spec['tail'])})

    for name, va, state, tone in TONE_UI:
        w = stock_word(eg, va)
        tgt = CODE + sy['tone_' + name]
        imm = (tgt - va) >> 2
        assert imm * 4 == tgt - va
        out.append({'eg_offset': '0x%X' % (va - BASE),
                    'new': struct.pack('<I', 0x14000000 | (imm & 0x3FFFFFF)).hex(),
                    'name': 'tone ui %s @0x%X (stock %08X) -> 0x%X state=%d tone=%d'
                            % (name, va, w, tgt, state, tone)})

    for off, old, new in LIFT:
        cur = struct.unpack_from('<I', eg, off)[0]
        if cur == new:
            print('lift eg+0x%06X already applied' % off)
            continue
        assert cur == old, 'lift site mismatch eg+0x%06X: %08X' % (off, cur)
        out.append({'eg_offset': '0x%X' % off, 'new': struct.pack('<I', new).hex(),
                    'name': 'copy bound lift eg+0x%06X: %08X -> %08X' % (off, old, new)})

    iv = []
    for p in out:
        o = int(p['eg_offset'], 16)
        n = len(p['new']) // 2
        assert n and n % 4 == 0, (p['name'], n)
        iv.append((o, o + n, p['name']))
    iv.sort()
    for x, y in zip(iv, iv[1:]):
        assert x[1] <= y[0], ('OVERLAP', x, y)

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    doc = {'name': 'log_tone_persist',
           'supersedes': ['log_tone', 'log_colour_z9_ram', 'log_colour_z9_ram_nohook',
                          'log_settings', 'log_settings_valuedisp', 'log_data'],
           'patch': out}
    json.dump(doc, open(a.out, 'w'), ensure_ascii=True, indent=1)
    print('log_tone_persist.json: %d patches, %d bytes -> %s'
          % (len(out), sum(len(p['new']) // 2 for p in out), a.out))
    print('  text_w@0x%X set_common@0x%X code=%d B'
          % (CODE, SETSEL, len(code2)))
    for spec, _s, w in hooks:
        print('  hook %-10s site 0x%08X stock %08X -> 0x%08X tail 0x%08X'
              % (spec['key'], spec['site'], w,
                 CODE + sy['lg_%s_hook' % spec['key']], spec['tail']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
