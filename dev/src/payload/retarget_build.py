
import re, json, collections

SRC = r"nikon-fw/nfp/NikonFirmwarePatch-main/z8precapture/firmware.c"
OUT_C = r"nikon-fw/port/agents/firmware_z9.c"
OUT_MD = r"nikon-fw/port/agents/retarget_report.md"
BT = "\x60"

def C(x):
    return BT + str(x) + BT

raw = open(SRC, "rb").read()
crlf = b"\r\n" in raw
text = raw.decode("utf-8", "replace").replace("\r\n", "\n")
lines = text.split("\n")

pm = json.load(open(r"nikon-fw/port/z9_pointer_map.json"))["entries"]
byl = {e["z8_ptr"]: e for e in pm}

pat = re.compile(r"0x([0-9a-fA-F]+)")
def kof(h):
    if len(h) == 8 and h[0].lower() == '4': return 'code'
    if len(h) == 9 and h[:2].lower() == 'a0': return 'ram'
    return None

defs = []
for i, ln in enumerate(lines, 1):
    s = ln.strip()
    if not s.startswith('#define'): continue
    body = s[len('#define'):].strip()
    m = re.match(r"([A-Za-z_][A-Za-z0-9_]*)", body)
    name = m.group(1) if m else '?'
    cpos = body.find('/*')
    defs.append(dict(line=i, name=name,
                     code_part=body if cpos < 0 else body[:cpos],
                     comment=body[cpos:] if cpos >= 0 else ''))

MAGIC = {0x41344e48}
subs, unres, magic, ram = [], [], [], []
for d in defs:
    for m in pat.finditer(d['code_part']):
        h = m.group(1); k = kof(h)
        if not k: continue
        v = int(h, 16); off = v - 0x40000000
        if k == 'ram':
            ram.append(dict(name=d['name'], line=d['line'], addr=v, adr_s='0x%09x' % v,
                            comment=re.sub(r'\s+', ' ', d['comment']).strip()))
            continue
        e = byl.get(off)
        rec = dict(name=d['name'], line=d['line'], z8=v, z9=None, off=off,
                   conf=None, sim=None, keep=False, note='')
        if v in MAGIC:
            rec.update(conf='n/a', note='not an address (tag word "HN4A")')
            magic.append(rec); continue
        if e and e.get('z9_ptr') is not None:
            rec.update(z9=0x40000000 + e['z9_ptr'], conf=e.get('confidence'),
                       sim=e.get('sim'), keep=bool(e.get('keep')), kind=e.get('kind'),
                       votes=e.get('votes'), delta=e.get('delta'))
            subs.append(rec)
        else:
            rec.update(note='no entry in z9_pointer_map.json' if e is None else 'entry has null z9_ptr')
            unres.append(rec)

code_entries = [e for e in pm if e.get('z9_ptr') is not None]
def hint(off):
    best = None
    for e in code_entries:
        dist = abs(e['z8_ptr'] - off)
        d = e.get('delta')
        if d is None:
            d = 0 if e.get('keep') else None
        if dist <= 0x4000 and d is not None:
            if best is None or dist < best[0]: best = (dist, e, d)
    return best
def dsigned(d):
    return ('+0x%x' % d) if d >= 0 else ('-0x%x' % (-d))
for u in unres:
    hb = hint(u['off']); u['hint'] = None
    if hb:
        dist, e, d = hb
        u['hint'] = dict(anchor=0x40000000 + e['z8_ptr'], delta=d, delta_s=dsigned(d),
                         cand=u['z8'] + d, dist=dist,
                         anchor_name=next((s['name'] for s in subs if s['z8'] == 0x40000000 + e['z8_ptr']), '?'))

n_high = sum(1 for s in subs if s['conf'] == 'high')
n_med  = sum(1 for s in subs if s['conf'] == 'medium')
n_low  = sum(1 for s in subs if s['conf'] == 'low')
n_keep = sum(1 for s in subs if s['keep'])
total  = len(subs) + len(unres)

sub_by_line = collections.defaultdict(list)
for s in subs: sub_by_line[s['line']].append(s)
unres_by_line = collections.defaultdict(list)
for u in unres: unres_by_line[u['line']].append(u)

out = []
for i, ln in enumerate(lines, 1):
    new = ln
    if i in sub_by_line:
        cpos = ln.find('/*')
        lim = len(ln) if cpos < 0 else cpos
        def repl(m):
            if m.start() > lim: return m.group(0)
            h = m.group(1)
            if len(h) != 8 or h[0].lower() != '4': return m.group(0)
            v = int(h, 16)
            for s in sub_by_line[i]:
                if s['z8'] == v and s['z9'] is not None:
                    return '0x%08x' % s['z9']
            return m.group(0)
        new = re.sub(r"0x([0-9a-fA-F]+)", repl, ln)
    extra = ''
    for u in unres_by_line.get(i, []):
        extra += '  /* Z9: UNRESOLVED - %s; Z8 address kept */' % u['note']
    for s in sub_by_line.get(i, []):
        if s['conf'] == 'low':
            extra += '  /* Z9: low confidence (sim %s) - verify */' % s['sim']
    out.append(new + extra)

nl = '\r\n' if crlf else '\n'
body = nl.join(out)

H = []
A = H.append
A('/* ============================================================================')
A(' * Z9 (firmware 5.31) RETARGET of z8precapture/firmware.c')
A(' * ----------------------------------------------------------------------------')
A(' * Generated mechanically: ONLY the #define lines that carry an absolute Z8')
A(' * address were rewritten. No code was restructured; every other line is')
A(' * byte-identical to the upstream file, line for line.')
A(' *')
A(' * Mapping source: nikon-fw/port/z9_pointer_map.json')
A(' *   module offset = absolute - 0x40000000 ;  Z9 absolute = 0x40000000 + z9_ptr')
A(' *')
A(' * RESULT: %d of %d code pointers substituted - %d high, %d medium, %d low'
      % (len(subs), total, n_high, n_med, n_low))
A(' *         (%d of them are zero-region "keep" identities, i.e. unchanged);' % n_keep)
A(' *         %d UNRESOLVED, left at the Z8 value and marked inline;' % len(unres))
A(' *         1 tag word left alone (AUX_MAGIC);')
A(' *         31 RAM globals (%d #define lines) left untouched - runtime RAM,' % len(ram))
A(' *         not statically checkable (see retarget_report.md).')
A(' *')
A(' * CODE POINTER SUBSTITUTIONS (Z8 -> Z9):')
for s in sorted(subs, key=lambda x: x['line']):
    tag = 'identity, zero-region keep' if s['keep'] else ('sim %s' % s['sim'])
    A(' *   %-18s 0x%08x -> 0x%08x  %-6s %s' % (s['name'], s['z8'], s['z9'], s['conf'], tag))
A(' *')
A(' * UNRESOLVED (no entry in z9_pointer_map.json; Z8 address deliberately kept):')
for u in sorted(unres, key=lambda x: x['line']):
    if u['hint'] and u['hint']['delta'] == 0:
        A(' *   %-18s 0x%08x  (neighbour %s is an identity keep - likely also unchanged, NOT applied)'
          % (u['name'], u['z8'], u['hint']['anchor_name']))
    elif u['hint']:
        A(' *   %-18s 0x%08x  (anchor %s %s would give 0x%08x, NOT applied)'
          % (u['name'], u['z8'], u['hint']['anchor_name'], u['hint']['delta_s'], u['hint']['cand']))
    else:
        A(' *   %-18s 0x%08x  (no nearby anchor)' % (u['name'], u['z8']))
A(' *')
A(' * NOT AN ADDRESS (unchanged): AUX_MAGIC 0x41344e48u = "HN4A" tag word.')
A(' *')
A(' * RAM GLOBALS (0xa0........): all %d are runtime RAM of the Z8 and CANNOT be' % len(ram))
A(' * validated statically for the Z9. They keep their Z8 values; the Z9 5.31')
A(' * equivalents must be re-derived at runtime and are listed in')
A(' * nikon-fw/port/agents/retarget_report.md.')
A(' * ============================================================================ */')

final = nl.join(H) + nl + body
open(OUT_C, 'w', encoding='utf-8', newline='').write(final)
print("wrote", OUT_C, "header lines:", len(H), "body lines:", len(out))

R = []
W = R.append
W('# Z8 -> Z9 pre-capture retarget report')
W('')
W('Generated from ' + C('nikon-fw/nfp/NikonFirmwarePatch-main/z8precapture/firmware.c') + ' (1536 lines)')
W('against ' + C('nikon-fw/port/z9_pointer_map.json') + '.')
W('')
W('Retargeted source: **' + C('nikon-fw/port/agents/firmware_z9.c') + '**')
W('')
W('## Method')
W('')
W('* Every hex literal in the file was extracted and classified: ' + C('0x4xxxxxxx') + ' (8 digits, leading')
W('  ' + C('4') + ') = **module code address**; ' + C('0xa0xxxxxxxx') + ' (9 digits, leading ' + C('a0') + ') = **absolute RAM')
W('  address**; everything else (' + C('0x80') + ', ' + C('0x01058600') + ', tags such as ' + C('0x31515650') + ' "PVQ1", ...) is a')
W('  constant or a field offset and was ignored.')
W('* Code address -> module offset (' + C('addr - 0x40000000') + ') -> lookup in ' + C('z9_pointer_map.json'))
W('  -> Z9 absolute address (' + C('0x40000000 + z9_ptr') + '). No interpolation and no delta extrapolation: a macro')
W('  is rewritten only when the map has an explicit entry for that exact offset.')
W('* Only ' + C('#define') + ' lines were edited. Verified mechanically: the output body is 1537 lines,')
W('  exactly as many as the source; 41 lines differ, every one of them a ' + C('#define') + '; 30 of those')
W('  carry a substituted address, the other 11 only the inline UNRESOLVED note (address unchanged);')
W('  3 of the 30 also carry a low-confidence note. All other 1496 lines are byte-identical.')
W('')
W('## Summary')
W('')
W('| item | count |')
W('| --- | --- |')
W('| ' + C('0x4xxxxxxx') + ' code pointers found in ' + C('#define') + ' lines | ' + str(total) + ' |')
W('| &nbsp;&nbsp;mapped to Z9 | **' + str(len(subs)) + '** |')
W('| &nbsp;&nbsp;&nbsp;&nbsp;confidence high | ' + str(n_high) + ' |')
W('| &nbsp;&nbsp;&nbsp;&nbsp;confidence medium | ' + str(n_med) + ' |')
W('| &nbsp;&nbsp;&nbsp;&nbsp;confidence low | ' + str(n_low) + ' |')
W('| &nbsp;&nbsp;&nbsp;&nbsp;of which zero-region "keep" (Z8 == Z9) | ' + str(n_keep) + ' |')
W('| &nbsp;&nbsp;**unresolved (no map entry)** | **' + str(len(unres)) + '** |')
W('| tag word that is not an address (' + C('AUX_MAGIC') + ' "HN4A") | 1 |')
W('| ' + C('0xa0........') + ' RAM globals (cannot be validated statically) | ' + str(len(ram)) + ' |')
W('')
W('## 1. Substitutions applied (' + str(len(subs)) + ')')
W('')
W('| # | macro | line | Z8 addr | Z9 addr | module offset | conf | sim | note |')
W('| --- | --- | --- | --- | --- | --- | --- | --- | --- |')
for i, s in enumerate(sorted(subs, key=lambda x: x['line']), 1):
    note = 'zero-region keep (unchanged)' if s['keep'] else ('votes %s, delta %+d' % (s.get('votes'), s.get('delta') or 0))
    W('| %d | %s | %d | %s | %s | %s | %s | %s | %s |'
      % (i, C(s['name']), s['line'], C('0x%08x' % s['z8']), C('0x%08x' % s['z9']), C('0x%x' % s['off']), s['conf'], s['sim'], note))
W('')
W('## 2. Unresolved (' + str(len(unres)) + ') - Z8 address kept in the source')
W('')
W('| # | macro | line | Z8 addr | reason | nearest anchor (NOT applied) |')
W('| --- | --- | --- | --- | --- | --- |')
for i, u in enumerate(sorted(unres, key=lambda x: x['line']), 1):
    if u['hint'] and u['hint']['delta'] == 0:
        h = 'neighbour ' + C(u['hint']['anchor_name']) + ' (' + C('0x%08x' % u['hint']['anchor']) + ') is an identity keep: likely also unchanged, NOT applied'
    elif u['hint']:
        h = 'anchor ' + C(u['hint']['anchor_name']) + ' (' + C('0x%08x' % u['hint']['anchor']) + ', delta ' + u['hint']['delta_s'] + ') would give ' + C('0x%08x' % u['hint']['cand']) + ', NOT applied'
    else:
        h = 'none within +-0x4000'
    W('| %d | %s | %d | %s | %s | %s |' % (i, C(u['name']), u['line'], C('0x%08x' % u['z8']), u['note'], h))
W('')
W('The anchors are printed only as a hint for the manual follow-up. **They were not applied**:')
W('a delta that is consistent inside one cluster (the file-I/O cluster ' + C('0x402daa4c..0x402db1ac') + ' is')
W('uniformly -0x4e2c for the two entries that do exist) is still not proof for the missing ones.')
W('')
W('## 3. Low / medium confidence substitutions')
W('')
W('| macro | Z8 | Z9 | conf | sim | votes |')
W('| --- | --- | --- | --- | --- | --- |')
for s in sorted([x for x in subs if x['conf'] in ('low', 'medium')], key=lambda x: (x['conf'] != 'low', x['line'])):
    W('| %s | %s | %s | %s | %s | %s |' % (C(s['name']), C('0x%08x' % s['z8']), C('0x%08x' % s['z9']), s['conf'], s['sim'], s.get('votes')))
W('')
W(C('SUBMIT') + ', ' + C('FREE') + ' and ' + C('CLEAN') + ' are the three low-confidence ones. ' + C('SUBMIT') + ' is the hottest call')
W('in the payload (every submit path), so it deserves a manual disassembly check before an image is built')
W('from this source.')
W('')
W('## 4. RAM globals (0xa0........) - cannot be validated statically')
W('')
W('These are **absolute runtime RAM addresses of the Z8**. Nothing statically proves that the Z9 5.31')
W('firmware keeps the same layout: the addresses depend on the runtime allocator, the loaded module')
W('list and the boot ordering. They keep their Z8 values in ' + C('firmware_z9.c') + ' and must be re-derived')
W('at runtime (property service ids via ' + C('DCF_ITEM') + '/' + C('PROP_GET') + ', or a live trace on 5.31).')
W('')
W('| # | macro | Z8 RAM | line | access in the payload | comment in the source |')
W('| --- | --- | --- | --- | --- | --- |')

ACC = {
 'G_PREVIEW_Q': 'read only (LOAD32 at +0 and +4)',
 'G_MODE': 'read only',
 'G_LIMIT': 'read only',
 'G_DRAINED': 'read only',
 'G_WRITER_JOB': 'read only',
 'G_CREATE_LOCK': 'read only (passed as a lock id to LOCK/UNLOCK)',
 'G_DB': 'read only',
 'G_ROLE': 'read only',
 'G_PRIMARY': 'read only',
 'G_QTYPE': 'read only',
 'G_QGRADE': 'read only',
 'G_QSTAR': 'read only',
 'G_RAWREC': 'read only',
 'G_RELMODE': 'read only',
 'G_REQ': 'base read only; **+0xb8 written** (STORE32) and read',
 'G_PHOTO': 'read only',
 'G_218C': 'read only',
 'G_JPEG_STATS': 'read only',
 'G_JPEG_FLAGS': 'read only',
 'REC_TABLE': 'read only (through REC(i))',
 'G_QCOUNT': '**read and written** (STORE32)',
 'G_QLIST': '**written** (STORE32 at +4*n), never read',
 'G_QFULL': '**written** (STORE8), never read',
 'G_SVC_EVENT': 'read only by the payload (handed to EVENT_SET)',
 'G_PLAN': 'read only',
 'G_RKIND': 'read only',
 'G_RAREA': 'read only',
 'G_RTHUMB': 'read only',
 'G_RGRADE': 'read only',
 'G_RSIZE': 'read only',
 'G_RSTAR': 'read only',
}
for i, r in enumerate(sorted(ram, key=lambda x: x['line']), 1):
    acc = ACC.get(r['name'], 'see source')
    com = r['comment'].replace('|', '\\|')[:110]
    W('| %d | %s | %s | %d | %s | %s |' % (i, C(r['name']), C(r['adr_s']), r['line'], acc, com))
W('')
W('Written RAM (4): ' + C('G_REQ') + ' (+0xb8 only), ' + C('G_QCOUNT') + ', ' + C('G_QLIST') + ', ' + C('G_QFULL') + '.')
W('Everything else is read-only or handed to stock code as an opaque pointer/id. The source itself')
W('says "Original globals, only read." above ' + C('G_MODE') + '..' + C('G_JPEG_FLAGS') + '.')
W('')
W('The four written ones are the highest-risk items of this whole retarget: a write to a stale Z8')
W('address on the Z9 corrupts whatever now lives there (' + C('G_QLIST+4*n') + ' can walk far past the')
W('base). They must be re-derived from the Z9 property/queue layout before any image is built, even')
W('though ' + C('firmware_z9.c') + ' compiles with them unchanged.')
W('')
W('## 5. ' + C('AUX_MAGIC') + ' is not an address')
W('')
W(C('#define AUX_MAGIC 0x41344e48u /* "HN4A" */') + ' is a 4-byte tag, little-endian')
W(C('48 4e 34 41') + ' = ' + C('H N 4 A') + '. It happens to fall in the ' + C('0x4xxxxxxx') + ' range and even has a')
W('matching zero-region entry in the map, but treating it as a pointer would be wrong. It is')
W('left unchanged.')
W('')
W('## 6. Addresses mentioned only in comments (not changed)')
W('')
W('These document the original disassembly. They are neither ' + C('#define') + 'd nor executed, so they')
W('were left verbatim. A few of them also happen to be a macro target already covered above; the')
W('whole set is listed for completeness of the Z8 -> Z9 audit (a future hook that duplicates one of')
W('these call sites would need the Z9 value).')
W('')
# proper /* ... */ scanner: mask of comment characters
mask = []
_i = 0
_in = False
while _i < len(text):
    if not _in and text.startswith('/*', _i):
        mask.extend([True, True]); _i += 2; _in = True; continue
    if _in and text.startswith('*/', _i):
        mask.extend([True, True]); _i += 2; _in = False; continue
    mask.append(_in); _i += 1
comment_of = {}
p = 0
for _n, _ln in enumerate(text.split('\n'), 1):
    comment_of[_n] = ''.join(ch for ch, mk in zip(_ln, mask[p:p+len(_ln)]) if mk)
    p += len(_ln) + 1
define_lines = {d['line'] for d in defs}
com_code = sorted({int(m.group(1), 16) for n, cm in comment_of.items() if n not in define_lines
                   for m in pat.finditer(cm) if kof(m.group(1)) == 'code'})
W('Code: ' + ', '.join(C('0x%08x' % v) for v in com_code))
W('')
com_ram = sorted({int(m.group(1), 16) for n, cm in comment_of.items() if n not in define_lines
                  for m in pat.finditer(cm) if kof(m.group(1)) == 'ram'})
W('RAM: ' + ', '.join(C('0x%09x' % v) for v in com_ram))
W('')
W('## 7. Caveats')
W('')
W('* The map holds only 40 entries; ' + str(len(unres)) + ' of the ' + str(total) + ' code pointers simply have no entry.')
W('* Nine mapped entries are ' + C('kind: zero-region, keep: true') + ' with ' + C('z9_ptr == z8_ptr') + ' and no')
W('  similarity score (the DCF cluster ' + C('0x4085xxxx') + '/' + C('0x4086xxxx') + ' plus ' + C('XLATE') + '). They are identity')
W('  mappings: "resolved", but not independently verified by disassembly similarity.')
W('* ' + C('nikon-fw/port/z9_precapture_map_final.json') + ' was checked too: it maps *hook sites*')
W('  (0x24cce8, 0x704938, 0xe0fe90, ...), none of which coincides with a macro target used here, so it')
W('  contributed no substitutions.')
W('* Nothing outside ' + C('nikon-fw/port/agents/') + ' was modified; no ' + C('.bin') + ' file was touched.')

open(OUT_MD, 'w', encoding='utf-8', newline='').write('\n'.join(R) + '\n')
print("wrote", OUT_MD, "lines:", len(R))
print("comment-only code addrs:", len(com_code), "ram:", len(com_ram))
