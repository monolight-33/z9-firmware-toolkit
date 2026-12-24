#!/usr/bin/env python3
"""asmcave -- assemble cave stubs with a real toolchain (clang + ld + objcopy).

Why this module exists
----------------------
The previous revision of port/og_slots emitted instruction words from a tiny
hand-rolled encoder (hand-computed imm26/imm19).  Hand-computing a branch
immediate is the exact failure mode that killed the earlier cold boots, and it
is impossible to review: a wrong immediate still looks like a plausible hex
word.  Everything under port/og_slots now goes through here instead:

  * the instruction text is assembled by clang (--target=aarch64-linux-gnu);
  * the block is *linked* at its real VA (ld -Ttext=VA), so every relative
    branch is computed by ld, and ld refuses ("relocation truncated to fit")
    when a target is not representable -- an out-of-range branch cannot be
    written silently;
  * targets outside the block are passed as --defsym symbols, never as a
    literal immediate inside the source;
  * the objdump of the linked ELF is kept next to the bytes, and that is what
    the delivery report quotes.

Interface
---------
    code = asmcave.assemble(src, base_va, {"stock_tail": 0x40D2096C})
    code.bytes    # bytes to place at base_va (len is a multiple of 4)
    code.words    # same as a little-endian u32 list
    code.syms     # {label: absolute VA}
    code.disasm   # objdump -d text of the linked block
    code.at(off)  # VA of byte offset off

source is plain GNU-as aarch64 syntax; local labels 1:/2: and 1f/2f are fine,
and so are comments (// and /* */).
"""
import os
import re
import shutil
import struct
import subprocess
import tempfile

CLANG = "clang"
LD = "aarch64-linux-gnu-ld"
OBJCOPY = "aarch64-linux-gnu-objcopy"
NM = "aarch64-linux-gnu-nm"
OBJDUMP = "aarch64-linux-gnu-objdump"

_cache = {}


class Code(object):
    def __init__(self, raw, base_va, syms, disasm):
        self.bytes = raw
        self.base_va = base_va
        self.syms = syms
        self.disasm = disasm

    @property
    def words(self):
        return list(struct.unpack("<%dI" % (len(self.bytes) // 4), self.bytes))

    def at(self, off):
        return self.base_va + off


def _run(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError("%s failed (rc=%d):\n%s\n%s" % (
            " ".join(cmd), p.returncode,
            p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")))
    return p.stdout


def _ld_symbols(defs):
    out = []
    for name, va in dict(defs or {}).items():
        if not re.fullmatch(r"[A-Za-z_.$][A-Za-z0-9_.$]*", name):
            raise ValueError("bad defsym name %r" % (name,))
        out.append("--defsym=%s=0x%X" % (name, int(va)))
    return out


def parse_disasm(disasm):
    """objdump -d text -> [(va, hexword, mnemonic, operands-text)]."""
    out = []
    for line in disasm.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\s+([0-9a-f]{8})\s+(\S+)(?:\s+(\S.*?))?\s*$", line)
        if m:
            out.append((int(m.group(1), 16), m.group(2),
                        m.group(3), (m.group(4) or "").strip()))
    return out


def assemble(source, base_va, defs=None, label="cave"):
    """Assemble + link source at base_va.  Returns a Code object."""
    base_va = int(base_va)
    defs = dict(defs or {})
    key = (source, base_va, tuple(sorted((k, int(v)) for k, v in defs.items())))
    if key in _cache:
        return _cache[key]

    td = tempfile.mkdtemp(prefix="asmcave_")
    try:
        body = []
        for ln in source.strip("\n").splitlines():
            body.append("    " + ln.rstrip() if ln.strip() else "")
        with open(os.path.join(td, "a.s"), "w") as f:
            f.write(".text\n" + "\n".join(body) + "\n")
        _run([CLANG, "--target=aarch64-linux-gnu", "-c", "-o", "a.o", "a.s"], td)
        link = [LD, "-Ttext=0x%X" % base_va, "-e", "0", "-o", "a.elf", "a.o"] + _ld_symbols(defs)
        _run(link, td)
        _run([OBJCOPY, "-O", "binary", "--only-section=.text", "a.elf", "a.bin"], td)
        with open(os.path.join(td, "a.bin"), "rb") as f:
            raw = f.read()
        symtxt = _run([NM, "-n", "a.elf"], td).decode("utf-8", "replace")
        disasm = _run([OBJDUMP, "-d", "a.elf"], td).decode("utf-8", "replace")
    finally:
        shutil.rmtree(td, ignore_errors=True)

    syms = {}
    for line in symtxt.splitlines():
        parts = line.split()
        if len(parts) == 3 and re.fullmatch(r"[0-9a-f]+", parts[0]):
            syms[parts[2]] = int(parts[0], 16)
    if len(raw) % 4:
        raise RuntimeError("%s: assembled %d B is not a word multiple" % (label, len(raw)))
    code = Code(raw, base_va, {k: v for k, v in syms.items() if not k.startswith("__")},
                disasm)
    _cache[key] = code
    return code


def disasm_binary(raw, base_va):
    """objdump -D of a raw blob placed at base_va (used by the audit script)."""
    td = tempfile.mkdtemp(prefix="asmcave_dis_")
    try:
        p = os.path.join(td, "x.bin")
        with open(p, "wb") as f:
            f.write(raw)
        txt = _run([OBJDUMP, "-D", "-b", "binary", "-m", "aarch64",
                    "--adjust-vma=%d" % int(base_va), p], td).decode("utf-8", "replace")
        return txt
    finally:
        shutil.rmtree(td, ignore_errors=True)


def abs_text(reg, value):
    """movz/movk sequence that materialises a 64-bit constant into reg."""
    value = int(value) & 0xFFFFFFFFFFFFFFFF
    parts = [(value >> (16 * i)) & 0xFFFF for i in range(4)]
    first = min(i for i, p in enumerate(parts) if p) if any(parts) else 0
    out = ["movz %s, #0x%X, lsl #%d" % (reg, parts[first], 16 * first)]
    for i in range(first + 1, 4):
        if parts[i]:
            out.append("movk %s, #0x%X, lsl #%d" % (reg, parts[i], 16 * i))
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    code = assemble(open(sys.argv[1]).read(), int(sys.argv[2], 0),
                    dict(a.split("=", 1) for a in sys.argv[3:]))
    print(code.bytes.hex())
    print(code.syms)
    print(code.disasm)
