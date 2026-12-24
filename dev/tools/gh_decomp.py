#!/usr/bin/env python3
"""Decompile chosen VAs of a Nikon eg payload with Ghidra (raw AARCH64 @ 0x40160000)."""
import argparse, os, sys, time
import pyghidra

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True, help="padded image (payload at file off 0x160000)")
    ap.add_argument("--va", action="append", default=[], help="hex VA, repeatable")
    ap.add_argument("--va-file", help="file with one hex VA per line")
    ap.add_argument("--bytes", type=lambda s: int(s, 0), default=0x400, help="disassemble span per VA")
    ap.add_argument("--out", required=True)
    ap.add_argument("--proj", default="/root/gh/proj")
    a = ap.parse_args()

    vas = [int(v, 16) for v in a.va]
    if a.va_file:
        for line in open(a.va_file):
            line = line.strip()
            if line and not line.startswith("#"):
                vas.append(int(line, 16))
    if not vas:
        sys.exit("no VA given")

    pyghidra.start(verbose=False)
    from ghidra.app.decompiler import DecompInterface
    from ghidra.util.task import ConsoleTaskMonitor
    from ghidra.program.model.address import AddressSet
    from java.lang import Exception as JExc

    t0 = time.time()
    with pyghidra.open_program(a.bin, project_location=a.proj, analyze=False,
                              language="AARCH64:LE:64:v8A", compiler=None,
                              loader="ghidra.app.util.opinion.BinaryLoader",
                              program_name=os.path.basename(a.bin)) as flat:
        prog = flat.getCurrentProgram()
        print("# program %s  blocks=%d  %.1fs" % (prog.getName(), prog.getMemory().getBlocks().__len__(), time.time()-t0), file=sys.stderr)
        dec = DecompInterface()
        dec.openProgram(prog)
        mon = ConsoleTaskMonitor()
        fm = prog.getFunctionManager()
        out = open(a.out, "w")
        for va in vas:
            addr = flat.toAddr(va - 0x40000000)
            f = fm.getFunctionContaining(addr)
            if f is None:
                flat.disassemble(addr)
                try:
                    flat.createFunction(addr, "sub_%X" % va)
                except JExc as e:
                    pass
                f = fm.getFunctionContaining(addr)
            out.write("\n/* ===== VA 0x%X ===== */\n" % va)
            if f is None:
                out.write("/* no function at this address */\n")
                continue
            res = dec.decompileFunction(f, 120, mon)
            if res is None or not res.decompileCompleted():
                out.write("/* decompile failed */\n")
                continue
            out.write(res.getDecompiledFunction().getC())
            out.write("\n")
        out.close()
        dec.dispose()
    print("wrote", a.out)

if __name__ == "__main__":
    main()
