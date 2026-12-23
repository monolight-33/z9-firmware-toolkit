#!/usr/bin/env python3
"""静态门禁：多 feature 合包前的冲突/串id/登记/底座一致性检查 + 版本戳。

用法:
  python gate.py features/a.json features/b.json ...                        # 只查
  python gate.py --stamp --out x.bin f1.json f2.json                        # 出包（自动打版本戳+改名）
  python gate.py --base fw/Z_9_0531.bin --stamp --out x.bin f1.json ...

检查项:
  A 串 id 重复（跨 feature）与登记表核对 (port/STRING_IDS.md)
  B build_all dry-run（越界 / 写零区 / 同字节冲突）
  C 出包后底座断言：版本串 3 次 Ver.05.32.00、模块名 eg/li _053200.bi、header SHA-1、模块 CRC
  D 若含 opengate_3254：N-RAW 表 6 行 h=5512 且码率符合预期
"""
import sys, os, io, json, subprocess, struct, re, hashlib, tempfile
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tool"))
import decrypt_firmware as fw
import repack_firmware as rp

fails, warns = [], []
def ok(m): print("  PASS  " + m)
def bad(m): fails.append(m); print("  FAIL  " + m)
def warn(m): warns.append(m); print("  WARN  " + m)

args = sys.argv[1:]
base = out = None
stamp = False
feats = []
i = 0
while i < len(args):
    a = args[i]
    if a == "--base": base = args[i+1]; i += 2
    elif a == "--out": out = args[i+1]; i += 2
    elif a == "--stamp": stamp = True; i += 1
    else: feats.append(a); i += 1
base = os.path.abspath(base or os.path.join(ROOT, "fw", "Z_9_0531.bin"))
feats = [os.path.abspath(f) for f in feats]
print("base: %s" % base)
print("features: %d  stamp=%s" % (len(feats), stamp))

KEY = fw.load_key(os.path.join(ROOT, "nikon_key.json"))
def load_eg(path):
    raw = open(path, "rb").read()
    plain = fw.decrypt(raw, *KEY)
    body = plain[0x20:]
    mods = fw.validate_firmware(memoryview(body))
    eg = [m for m in mods if m[0].startswith("eg")][0]
    return raw, plain, body, mods, eg, bytes(body[eg[1]:eg[1] + eg[2] - 2])

# ---------- 版本戳 feature（若 --stamp） ----------
tmpfeat = None
if stamp:
    _, _, _, _, _, e = load_eg(base)
    pat, rep = b"Ver.05.31.00", b"Ver.05.32.00"
    offs, start = [], 0
    while True:
        k = e.find(pat, start)
        if k < 0: break
        offs.append(k); start = k + 1
    if len(offs) != 3: bad("底座版本串命中 %d 处（expect 3）" % len(offs)); sys.exit(1)
    tmpfeat = os.path.join(tempfile.gettempdir(), "_gate_stamp.json")
    json.dump({"name": "version_stamp",
               "patch": [{"eg_offset": "0x%X" % o, "new": rep.hex(), "name": "version"} for o in offs]},
              open(tmpfeat, "w"))
    feats.append(tmpfeat)
    print("[S] 版本戳 3 处: %s" % ["eg+0x%X" % o for o in offs])

# ---------- A string ids ----------
print("[A] 字符串 id")
ids_owner = {}
for f in feats:
    d = json.load(open(f, encoding="utf-8"))
    for name, lst in (d.get("ids") or {}).items():
        for n in lst:
            if n in ids_owner and ids_owner[n][0] != os.path.basename(f):
                bad("id %d 被 %s 与 %s 同时使用" % (n, ids_owner[n][0], os.path.basename(f)))
            ids_owner.setdefault(n, (os.path.basename(f), name))
if ids_owner:
    used = sorted(ids_owner)
    print("  ids 占用 %d 个: %s" % (len(used), used if len(used) < 40 else str(used[:20]) + " ... %s" % used[-5:]))
    reg = os.path.join(HERE, "STRING_IDS.md")
    if os.path.exists(reg):
        txt = open(reg, encoding="utf-8").read()
        reserved = set(int(m) for m in re.findall(r"^\|\s*(\d{4})\s*\|", txt, re.M))
        clash = [n for n in used if n in reserved]
        if clash: warn("id %s 落在登记表预留区（确认归属）" % clash)
        else: ok("无 id 落在登记表预留区")
    else: warn("缺 port/STRING_IDS.md")
else:
    ok("本批 feature 不含字符串追加")

# ---------- B build_all dry-run ----------
print("[B] 合包 dry-run")
ba = os.path.join(HERE, "build_all.py")
os.makedirs(os.path.join(HERE, "out_gate"), exist_ok=True)
cmd = [sys.executable, ba, "--base", base, "--features"] + feats
cmd += ["--out", os.path.join(HERE, "out_gate", "_dry.bin"), "--dry-run"]
p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
tail = ((p.stdout or "") + (p.stderr or "")).strip()
if p.returncode != 0:
    bad("dry-run 失败: " + (tail.splitlines() or ["?"])[-1][:200])
else:
    ok("dry-run 0 冲突")
print("  " + "\n  ".join(tail.splitlines()[-5:]))

if not out:
    print("\nRESULT: %s  (fail %d, warn %d)" % ("PASS" if not fails else "FAIL", len(fails), len(warns)))
    sys.exit(0 if not fails else 1)

# ---------- C 出包 → 改名 → 重签 ----------
print("[C] 出包 %s" % out)
cmd = [sys.executable, ba, "--base", base, "--features"] + feats
cmd += ["--out", out, "--report", os.path.join(HERE, "out_gate", "gate_report.json")]
p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
if p.returncode != 0:
    bad("出包失败: " + (((p.stdout or "") + (p.stderr or "")).strip().splitlines() or ["?"])[-1][:200])
    print("\nRESULT: FAIL  (fail %d)" % len(fails)); sys.exit(1)

raw, plain, body, mods, eg, e = load_eg(out)
k8 = rp.load_sig(os.path.join(ROOT, "sig_z9.json"))
body = bytearray(body)
renamed = []
if stamp:
    for old in (b"eg1990_053100.", b"li1990_053100."):
        k = body.find(old)
        if k < 0: bad("找不到模块名 %s" % old.decode()); continue
        new = old.replace(b"_053100.", b"_053200.")
        body[k:k + 16] = new.ljust(16, b"\x00")
        renamed.append((old.rstrip(b".").decode(), new.rstrip(b".").decode()))
    print("  renamed: %s" % renamed)
    digest = rp.reseal(body, mods, k8)
    tmp = digest + plain[20:fw.HDR] + bytes(body)
    cipher = fw.decrypt(tmp, *KEY)
    open(out, "wb").write(cipher)
    raw, plain, body, mods, eg, e = load_eg(out)

print("  size %d  container sha256 %s" % (len(raw), hashlib.sha256(raw).hexdigest()))
print("  eg payload sha256 %s" % hashlib.sha256(e).hexdigest())
if mods is None: bad("模块 CRC 校验失败")
else: ok("模块 CRC 全通过 (%d 模块)" % len(mods))
names = [m[0] for m in mods]
n = e.count(b"Ver.05.32.00")
ok("版本串 Ver.05.32.00 x%d" % n) if n == 3 else bad("版本串 x%d (expect 3)" % n)
if stamp:
    if any(x.startswith("eg") and "_053200" in x for x in names): ok("eg 模块名 _053200")
    else: bad("eg 模块名未改名: %s" % [x for x in names if x.startswith("eg")])
    if any(x.startswith("li") and "_053200" in x for x in names): ok("li 模块名 _053200")
    else: bad("li 模块名未改名: %s" % [x for x in names if x.startswith("li")])
exp = hashlib.sha1(bytes(body) + k8).hexdigest()
got = raw[:20].hex()
ok("header SHA-1 %s" % got) if exp == got else bad("header SHA-1 %s != %s" % (got, exp))

# ---------- D N-RAW OG rows ----------
if any("opengate_3254" in f for f in feats):
    print("[D] N-RAW 3:2 表")
    want = {0x1E301F0: (4145, 30000), 0x1E30208: (3458, 25000), 0x1E30220: (3328, 24000),
            0x1E303E8: (2095, 30000), 0x1E30400: (1752, 25000), 0x1E30418: (1681, 24000)}
    for off, (mbps, num) in want.items():
        w, h, nu, de, res, bps = struct.unpack_from("<HHIIIQ", e, off)
        good = (h == 5512 and bps == mbps * 10**6 and nu == num)
        (ok if good else bad)("eg+0x%X %dx%d %d/%d %d Mbps" % (off, w, h, nu, de, bps // 10**6))

print()
print("RESULT: %s  (fail %d, warn %d)" % ("PASS" if not fails else "FAIL", len(fails), len(warns)))
sys.exit(0 if not fails else 1)
