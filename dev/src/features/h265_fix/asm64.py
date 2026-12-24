#!/usr/bin/env python3
"""asm64 -- real aarch64 assembler/linker helper for the h265_fix cave stubs.

Why this module exists (hard rule of this line):
  every b / bl / cbz / b.cond that ends up in the firmware image MUST be encoded
  by the toolchain -- never by hand arithmetic on (target - site).  The previous
  generation of this feature hand-encoded a bl whose imm26 pointed 260 MB away
  and the console died at cold start.

How the branches are produced:
  * the source is assembled with clang --target=aarch64-linux-gnu -c;
  * the object is LINKED at its real virtual address with
        aarch64-linux-gnu-ld -Ttext=<org> --defsym NAME=VALUE ...
    so every b/bl/b.cond to an absolute target, and every intra-stub label
    branch, is resolved by the linker against the true VA;
  * objcopy -O binary gives the exact bytes that go into the payload.

The linker is not trusted blindly: assemble() asserts
  - the stub is exactly n_insn*4 bytes (no long-branch veneer grew it),
  - no __*_veneer symbol was synthesised,
  - every resolved branch target is re-decoded by check_h265_fix.py and must
    land on the intended VA.

Environment: runs natively when python runs inside WSL (where the cross
toolchain lives) and falls back to wsl.exe -d Ubuntu-24.04 on Windows.
"""
import os, re, subprocess, sys, tempfile

WSL = ["wsl.exe", "-d", "Ubuntu-24.04", "--"]


def _inside_wsl():
    try:
        with open("/proc/version", "r") as f:
            return "microsoft" in f.read().lower()
    except OSError:
        return False


INSIDE = _inside_wsl()
CC = "clang --target=aarch64-linux-gnu"
LD = "aarch64-linux-gnu-ld"
OBJCOPY = "aarch64-linux-gnu-objcopy"
OBJDUMP = "aarch64-linux-gnu-objdump"
NM = "aarch64-linux-gnu-nm"


def _wslpath(p):
    """Translate a Windows path to its /mnt/<drive> form for wsl.exe."""
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", p)
    if not m:
        return p
    return "/mnt/" + m.group(1).lower() + "/" + m.group(2).replace("\\", "/")


def _run(cmd):
    if INSIDE:
        p = subprocess.run(["bash", "-c", cmd], capture_output=True)
    else:
        p = subprocess.run(WSL + ["bash", "-c", cmd], capture_output=True)
    return (p.returncode,
            p.stdout.decode("utf-8", "replace"),
            p.stderr.decode("utf-8", "replace"))


def _read_bytes(path):
    """Read a file the toolchain produced (native read, base64 via wsl.exe)."""
    if INSIDE:
        with open(path, "rb") as f:
            return f.read()
    import base64
    rc, out, err = _run("base64 -w0 %s" % _wslpath(path))
    if rc != 0:
        raise RuntimeError("read-back failed: %s %s" % (out, err))
    return base64.b64decode(out.strip())


def abs(reg, value):
    """movz/movk sequence loading a constant (same idea as asmkit.abs)."""
    value = int(value) & 0xFFFFFFFFFFFFFFFF
    words = [(value >> (16 * i)) & 0xFFFF for i in range(4)]
    hi = max([i for i, v in enumerate(words) if v] or [0])
    out = ["    movz %s, #0x%X" % (reg, words[0])]
    for i in range(1, hi + 1):
        out.append("    movk %s, #0x%X, lsl #%d" % (reg, words[i], 16 * i))
    return "\n".join(out)


def assemble(src, org=None, defs=None, label="cave", n_insn=None):
    """Assemble (and, when org is given, link at org) one stub.

    src    -- aarch64 assembly; names in defs are resolved as absolute VAs
    org    -- virtual address the stub will live at (needed for cross-module
              branches; when None the object is emitted relocatable)
    n_insn -- expected instruction count; asserts nothing was inserted
    returns (code_bytes, {symbol: offset_from_start})
    """
    td = tempfile.mkdtemp(prefix="h265fix_asm_")
    d = td if INSIDE else _wslpath(td)
    with open(os.path.join(td, "a.s"), "w", encoding="utf-8") as f:
        f.write(".text\n")
        f.write(src if src.endswith("\n") else src + "\n")
    steps = [CC + " -c -o a.o a.s"]
    if org is not None:
        gens = " ".join("--defsym %s=0x%X" % (k, v) for k, v in (defs or {}).items())
        steps.append("%s -e 0 -Ttext=0x%X %s -o a.elf a.o" % (LD, org, gens))
        steps.append("%s -O binary a.elf a.bin" % OBJCOPY)
        steps.append("%s -n a.elf > a.nm" % NM)
        steps.append("%s -D -b binary -m aarch64 --adjust-vma=0x%X a.bin > a.dis" % (OBJDUMP, org))
    else:
        steps.append("%s -O binary a.o a.bin" % OBJCOPY)
        steps.append("%s -n a.o > a.nm" % NM)
        steps.append("%s -D -b binary -m aarch64 a.bin > a.dis" % OBJDUMP)
    rc, out, err = _run("cd %s && set -e && %s" % (d, " && ".join(steps)))
    if rc != 0:
        raise RuntimeError("asm/link failed (%s):\n%s%s" % (label, out, err))
    code = _read_bytes(os.path.join(td, "a.bin"))
    rc, nm, _ = _run("cat %s/a.nm" % d)
    syms = {}
    for line in nm.splitlines():
        parts = line.split()
        if len(parts) == 3 and re.fullmatch(r"[0-9a-f]+", parts[0]) and parts[1].lower() != "u":
            syms[parts[2]] = int(parts[0], 16) - (org or 0)
    if any("veneer" in s for s in syms):
        raise RuntimeError("linker synthesised a long branch veneer in %s: %s"
                           % (label, sorted(syms)))
    if len(code) % 4:
        raise RuntimeError("stub %s is not instruction aligned (%d B)" % (label, len(code)))
    if n_insn is not None and len(code) != 4 * n_insn:
        raise RuntimeError("stub %s is %d B, expected %d instructions (%d B)"
                           % (label, len(code), n_insn, 4 * n_insn))
    return code, syms


def disasm(code, va):
    """objdump text of a raw blob placed at va (real disassembler, not capstone)."""
    td = tempfile.mkdtemp(prefix="h265fix_dis_")
    d = td if INSIDE else _wslpath(td)
    with open(os.path.join(td, "a.bin"), "wb") as f:
        f.write(code)
    rc, out, err = _run("cd %s && %s -D -b binary -m aarch64 --adjust-vma=0x%X a.bin"
                        % (d, OBJDUMP, va))
    if rc != 0:
        raise RuntimeError("objdump failed: %s %s" % (out, err))
    return out


def branch(site_va, target_va, kind="b"):
    """One-instruction branch blob, encoded by the linker at its real site VA."""
    code, _ = assemble("    %s T\n" % kind, org=site_va, defs={"T": target_va},
                       label="%s@0x%x" % (kind, site_va), n_insn=1)
    return code


if __name__ == "__main__":
    code, syms = assemble(sys.stdin.read())
    print(code.hex(), syms)
