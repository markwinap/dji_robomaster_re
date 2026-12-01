#!/usr/bin/env python3
"""Disassemble a span of an ARM ELF by virtual address.

Ghidra only emits functions it *found*, and a routine that is only ever
referenced as a pointer (a `pthread_create` start routine, a vtable slot) often
stays folded into its neighbour.  Two such bodies in `libduml_frwk.so` are the
10607 link threads created by `SW_Pro_Uav_Entry_Start` (`0x55a12`, `0x55a38`),
so the receive path of the app's transport is only readable as raw code.

Both ARM and Thumb are decoded and printed side by side: the mode is not always
recoverable from the pointer (Ghidra may show an addend with the thumb bit
cleared), so the sensible prologue wins by inspection.

Run it in the RE image, which is where capstone lives:

    docker run --rm -v "$PWD:/work" -w /work rmdev:1 \\
        python3 tools/disasm_at.py robomaster_backup/system/lib/libduml_frwk.so 0x55a12 0x55a70
"""
from __future__ import annotations

import struct
import sys

from capstone import (CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_BIG_ENDIAN,
                      CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, Cs)


def load_segments(path: str) -> list[tuple[int, int, int, int]]:
    """Return (file_off, vaddr, filesz, memsz) for every PT_LOAD."""
    with open(path, "rb") as fh:
        blob = fh.read()
    if blob[:4] != b"\x7fELF" or blob[4] != 1:
        raise SystemExit(f"{path}: not a 32-bit ELF")
    e_phoff, = struct.unpack_from("<I", blob, 0x1C)
    e_phentsize, e_phnum = struct.unpack_from("<HH", blob, 0x2A)
    segs = []
    for i in range(e_phnum):
        o = e_phoff + i * e_phentsize
        p_type, p_offset, p_vaddr, _paddr, p_filesz, p_memsz, _fl, _al = \
            struct.unpack_from("<8I", blob, o)
        if p_type == 1:
            segs.append((p_offset, p_vaddr, p_filesz, p_memsz))
    return blob, segs


def vaddr_to_off(segs, vaddr: int) -> int | None:
    for off, va, fsz, msz in segs:
        if va <= vaddr < va + max(fsz, msz):
            return off + (vaddr - va)
    return None


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__)
        print("usage: disasm_at.py <elf> <lo-hex> <hi-hex>")
        return 2
    path, lo, hi = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    blob, segs = load_segments(path)
    print(f"{path}")
    print("PT_LOAD " + "  ".join(f"v=0x{va:x}+0x{max(f, m):x}"
                                 for _o, va, f, m in segs))
    off = vaddr_to_off(segs, lo)
    if off is None:
        print(f"0x{lo:x} is not inside any PT_LOAD")
        return 1
    print(f"vaddr 0x{lo:x} -> file 0x{off:x}   (delta 0x{off - lo:x})")
    code = blob[off:off + (hi - lo)]
    for mode, name in ((CS_MODE_ARM, "ARM"), (CS_MODE_THUMB, "THUMB")):
        md = Cs(CS_ARCH_ARM, mode | CS_MODE_LITTLE_ENDIAN)
        print(f"\n===== {name} =====")
        n = 0
        for ins in md.disasm(code, lo):
            print(f"  0x{ins.address:05x}  {ins.bytes.hex():<8s} "
                  f"{ins.mnemonic}\t{ins.op_str}")
            n += 1
        if not n:
            print("  (no valid instruction)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
