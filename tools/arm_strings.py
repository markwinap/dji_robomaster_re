#!/tmp/csvenv/bin/python
"""Disassemble an ARM32 (Thumb-2) DJI binary and show, per function, the
strings, constants and calls it references.  Handles the compiler's
"ldr rN,[pc,#lit]; add rN,pc; ldr/add rX,[rN,#imm]" .rodata-base idiom.

    /tmp/csvenv/bin/python tools/arm_strings.py <elf> [--grep TEXT] [--fn ADDR]
"""
import argparse
import re
import struct
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from arm_re import ElfArm, cstr
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_ARM

IMM = re.compile(r"#(-?0x[0-9a-fA-F]+|-?\d+)")


def disasm_all(md, blob, addr):
    """Linear sweep that keeps going past literal pools / bad bytes."""
    i = 0
    while i < len(blob):
        try:
            got = next(md.disasm(blob[i:], addr + i))
        except StopIteration:
            break
        if got.mnemonic == "invalid":
            i += 2
            continue
        yield got
        i += got.size


def rd(e, vaddr):
    off = e.v2f(vaddr)
    if off is None or off + 4 > len(e.data):
        return None
    return struct.unpack_from("<I", e.data, off)[0]


def strat(e, vaddr):
    off = e.v2f(vaddr)
    return cstr(e.data, off) if off is not None else None


def analyse(e, verbose=True, grep=None, only=None):
    text = e.sec(".text")
    fns = e.functions()
    out = []
    for i, (addr, thumb) in enumerate(fns):
        end = fns[i + 1][0] if i + 1 < len(fns) else text["addr"] + text["size"]
        if only is not None and addr != only:
            continue
        blob = e.read(addr, end - addr)
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM)
        md.detail = True
        base = {}                       # reg -> absolute .rodata/.got address
        strs, consts, calls = [], [], []
        for ins in disasm_all(md, blob, addr):
            m, ops = ins.mnemonic, ins.op_str
            if m == "bl":
                try:
                    calls.append(int(ops.split("#")[-1], 0))
                except Exception:
                    calls.append(ops)
                continue
            if m in ("ldr", "ldr.w"):
                dst = ops.split(",")[0].strip()
                if "[pc," in ops:
                    mm = IMM.search(ops)
                    if not mm:
                        continue
                    lit = ((ins.address + 4) & ~3) + int(mm.group(1), 0)
                    val = rd(e, lit)
                    if val is None:
                        continue
                    base[dst] = val
                    s = strat(e, val)
                    if s:
                        strs.append((ins.address, val, s))
                    continue
                if "[" in ops:
                    inner = ops[ops.index("[") + 1:]
                    ip = [p.strip() for p in inner.split(",")]
                    mm = IMM.search(inner)
                    if ip and ip[0] in base and mm:
                        tgt = (base[ip[0]] + int(mm.group(1), 0)) & 0xFFFFFFFF
                        off = e.v2f(tgt)
                        if off is None:
                            continue
                        val = struct.unpack_from("<I", e.data, off)[0]
                        s = strat(e, val)
                        s2 = cstr(e.data, off)
                        if s:
                            strs.append((ins.address, val, s))
                            base[dst] = val
                        elif s2:
                            strs.append((ins.address, tgt, s2))
                            base[dst] = tgt
                        else:
                            consts.append((ins.address, tgt, val))
                continue
            if m in ("add", "add.w"):
                parts = [p.strip() for p in ops.split(",")]
                if len(parts) == 2 and parts[1] == "pc" and parts[0] in base:
                    base[parts[0]] = (base[parts[0]] + ins.address + 4) & 0xFFFFFFFF
                elif len(parts) == 3 and parts[1] in base:
                    mm = IMM.search(parts[2])
                    if mm:
                        tgt = (base[parts[1]] + int(mm.group(1), 0)) & 0xFFFFFFFF
                        s = strat(e, tgt)
                        if s:
                            strs.append((ins.address, tgt, s))
                            base[parts[0]] = tgt
                continue
        if grep and not any(grep.lower() in s.lower() for _, _, s in strs):
            continue
        out.append((addr, end - addr, thumb, calls, strs, consts))
        if verbose:
            print("\n=== func %#07x  size=%d  %s" % (addr, end - addr,
                  "thumb" if thumb else "arm"))
            if calls:
                print("   calls: %s" % " ".join(
                    ("#%x" % c) if isinstance(c, int) else str(c) for c in calls))
            for a, v, s in strs:
                print("   str  %#08x -> %#x  %r" % (a, v, s))
            for a, t, v in consts:
                print("   cst  %#08x -> [%#x] = %#x" % (a, t, v))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("elf")
    ap.add_argument("--grep")
    ap.add_argument("--fn")
    a = ap.parse_args()
    analyse(ElfArm(a.elf), grep=a.grep, only=int(a.fn, 0) if a.fn else None)


if __name__ == "__main__":
    main()
