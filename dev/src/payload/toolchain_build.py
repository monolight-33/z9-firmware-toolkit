"""Compile the upstream pre-capture payload with zig and link it with the repo linker.

    python toolchain_build.py

Produces (under ./build):
    precapture.o / precapture.bin                  recommended recipe (no FP/SIMD codegen)
    precapture_literal.o / precapture_literal.bin  the vendor flag list passed to zig verbatim

Why two: zig 0.13 accepts '-mgeneral-regs-only' but does NOT act on it (see
toolchain_report.md), so the literal vendor flags generate NEON/FP instructions
and a 53,683-byte image.  Replacing the flag with the two -Xclang -target-feature
pairs it stands for reproduces the vendor codegen (33,709 bytes, no FP/SIMD).
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True   # never leave __pycache__ in the upstream tree

HERE = Path(__file__).resolve().parent       # nikon-fw/port/agents
WS = HERE.parents[2]                          # workspace root
UPSTREAM = WS / "nikon-fw/nfp/NikonFirmwarePatch-main"
SRC = UPSTREAM / "z8precapture/firmware.c"
BUILD = HERE / "build"
ZIG = WS / "tools-zig/zig-wheel/ziglang/zig.exe"

CAVE = 0x409F0000
LIMIT = 0x40A00000
ENTRY = "precapture_history_entry"

# z8patch/compiled.py FLAGS, minus -mgeneral-regs-only (see module docstring).
COMMON = [
    "-O2", "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
    "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
    "-mstrict-align", "-Wall", "-Wextra", "-Werror",
]
# zig has no "none" OS; aarch64-freestanding is the accepted spelling and clang
# maps it to aarch64-unknown-unknown-eabi (ELF64, EM_AARCH64=183, no libc).
ZIG_TARGET = ["-target", "aarch64-freestanding", "-Wno-invalid-command-line-argument"]
# What -mgeneral-regs-only actually means to the backend:
NO_FP = ["-Xclang", "-target-feature", "-Xclang", "-fp-armv8",
         "-Xclang", "-target-feature", "-Xclang", "-neon"]

VARIANTS = {
    "precapture": COMMON + NO_FP,
    "precapture_literal": COMMON + ["-mgeneral-regs-only"],
}


def compile_unit(out: Path, extra: list[str]) -> list[str]:
    env = dict(os.environ)
    env["ZIG_GLOBAL_CACHE_DIR"] = str(WS / "tools-zig/cache-global")
    env["ZIG_LOCAL_CACHE_DIR"] = str(WS / "tools-zig/cache-local")
    cmd = [str(ZIG), "cc", *ZIG_TARGET, *extra,
           "-I", str(SRC.parent), "-c", str(SRC), "-o", str(out)]
    res = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if res.returncode != 0:
        raise SystemExit("compile failed:\n" + res.stderr[-4000:])
    return cmd


def main() -> int:
    BUILD.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(UPSTREAM))
    from z8patch.linker import link            # noqa: E402

    ref = json.loads((UPSTREAM / "resources/compiled.json").read_text())["units"]["precapture"]
    summary = {}
    for name, flags in VARIANTS.items():
        obj = BUILD / (name + ".o")
        cmd = compile_unit(obj, flags)
        code, sections, symbols, relocs = link(obj.read_bytes(), CAVE, LIMIT, ENTRY)
        (BUILD / (name + ".bin")).write_bytes(code)
        sha = hashlib.sha256(code).hexdigest()
        summary[name] = dict(cmd=" ".join(cmd), flags=flags, bytes=len(code), sha256=sha,
                             relocations=len(relocs), symbols=len(symbols),
                             entry_va=symbols[ENTRY]["va"], end_va=hex(CAVE + len(code)),
                             sections=sections)
        print(f"{name}: {len(code)} bytes  {sha}")
        print(f"  relocations {len(relocs)}, symbols {len(symbols)}, "
              f"entry {symbols[ENTRY]['va']}, end {hex(CAVE + len(code))} of {hex(LIMIT)}")
        for s in sections:
            print(f"    {s['name']:<16} {s['va']:>12} {s['bytes']:>6} {'X' if s['executable'] else 'r'}")

    best = summary["precapture"]
    prec = json.loads((UPSTREAM / "resources/precapture.json").read_text())
    print(f"\nvs resources/precapture.json code_bytes {prec['code_bytes']}: "
          f"{best['bytes'] - prec['code_bytes']:+d} bytes "
          f"({(best['bytes'] / prec['code_bytes'] - 1) * 100:+.2f}%)")
    print(f"vs resources/compiled.json   bytes {ref['bytes']}: "
          f"{best['bytes'] - ref['bytes']:+d} bytes "
          f"({(best['bytes'] / ref['bytes'] - 1) * 100:+.2f}%)")
    print(f"vendor sha256 (precapture.json): {prec['code_sha256']}")
    print(f"vendor compiler                : {ref['compiler']}")

    summary["reference"] = dict(precapture_json_bytes=prec["code_bytes"],
                                precapture_json_sha256=prec["code_sha256"],
                                compiled_json_bytes=ref["bytes"],
                                compiled_json_compiler=ref["compiler"])
    (HERE / "toolchain_build.json").write_text(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
