"""Rewrite the Z8 address #defines of firmware.c to the Z9 (0x40160000-based) addresses.

Inputs : port/z9_ptr_map_rebase.json (Z8 code ptr -> Z9 code ptr), port/z9_ram_map.json (by name)
Output : agents/src_vs_bin/firmware_z9_local.c   (line-for-line, only #define bodies touched)

Every substitution is logged; anything without a mapping keeps the Z8 value and is marked
UNRESOLVED so a bad pointer can never hide.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WS = HERE.parents[2]
PORT = WS / "nikon-fw/port"
UP = WS / "nikon-fw/nfp/NikonFirmwarePatch-main"
SRC = UP / "z8precapture/firmware.c"
OUT = HERE / "src_vs_bin/firmware_z9_local.c"

CODE_LO, CODE_HI = 0x40000000, 0x42000000
RAM_LO, RAM_HI = 0xA00000000, 0xB00000000


def main() -> int:
    ptr = {int(k, 16): v for k, v in json.loads((PORT / "z9_ptr_map_rebase.json").read_text()).items()}
    ram = {e["name"]: e for e in json.loads((PORT / "z9_ram_map.json").read_text())}
    lines = SRC.read_text().splitlines()
    subs, unresolved = [], []

    out = []
    for i, line in enumerate(lines, 1):
        m = re.match(r"(\s*#define\s+)([A-Za-z0-9_]+)(\s+)(.*)$", line)
        if not m:
            out.append(line)
            continue
        pre, name, gap, body = m.groups()
        h = re.search(r"0x([0-9a-fA-F]+)", body)
        if not h:
            out.append(line)
            continue
        z8 = int(h.group(1), 16)
        new, why = None, None
        if CODE_LO <= z8 < CODE_HI:
            e = ptr.get(z8)
            new = e["z9"] if e else None
            why = "code"
        elif RAM_LO <= z8 < RAM_HI:
            e = ram.get(name)
            new = e["z9"] if e else None
            why = "ram"
        if new is None:
            if why:
                reason = "no map entry" if (why == "code" and z8 not in ptr) else "mapped to null"
                unresolved.append((i, name, hex(z8), why, reason))
                out.append(f"{line}  /* Z9 UNRESOLVED: {reason} */")
            else:
                out.append(line)
            continue
        newbody = body[:h.start(1)] + f"{new:x}" + body[h.end(1):]
        subs.append((i, name, hex(z8), hex(new), why))
        out.append(f"{pre}{name}{gap}{newbody}  /* was {hex(z8)} */")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(out) + "\n")
    print(f"wrote {OUT}  ({len(subs)} substitutions, {len(unresolved)} unresolved)")
    for i, n, a, b, k in subs:
        print(f"  L{i:<5} {n:<16} {k:<4} {a:>13} -> {b}")
    for i, n, a, k, r in unresolved:
        print(f"  UNRESOLVED L{i:<5} {n:<16} {k:<4} {a:>13}  {r}")
    json.dump(dict(substitutions=[dict(line=i, name=n, z8=a, z9=b, kind=k) for i, n, a, b, k in subs],
                   unresolved=[dict(line=i, name=n, z8=a, kind=k, reason=r) for i, n, a, k, r in unresolved]),
              open(HERE / "src_vs_bin/substitutions.json", "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    raise SystemExit(main())
