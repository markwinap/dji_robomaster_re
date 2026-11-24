#!/tmp/csvenv/bin/python
"""Thumb-2 / ARM static analysis helper for DJI RoboMaster ARM32 binaries.

Lists functions from .ARM.exidx (works even when the ELF header's shnum/phnum
have been zeroed), disassembles them with capstone, resolves PC-relative
literal loads to strings and builds a simple call graph.

    /tmp/csvenv/bin/python tools/arm_re.py <elf> [--list] [--fn ADDR] [--xref STR]
"""
import argparse
import struct
import sys

from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_MODE_BIG_ENDIAN, Cs



def cstr(data, off, maxlen=200):
    if off >= len(data):
        return None
    end = data.find(b"\0", off, off + maxlen)
    if end < 0:
        return None
    s = data[off:end]
    if len(s) < 2 or any(c < 0x20 or c > 0x7E for c in s):
        return None
    return s.decode("ascii")


class ElfArm:
    """Minimal ARM32 ELF view: sections, exidx function list, vaddr<->file."""

    def __init__(self, path):
        self.data = open(path, "rb").read()
        d = self.data
        (self.e_entry, self.e_phoff, self.e_shoff) = struct.unpack_from("<III", d, 0x18)
        self.e_shnum = struct.unpack_from("<H", d, 0x3C)[0]
        if not self.e_shnum:  # header stripped: repair from the raw table
            self.e_shoff = self._find_shoff()
        self.sections = self._sections()

    def _find_shoff(self):
        """ELF header's shnum/shoff were zeroed: recover the table by brute force."""
        d = self.data
        best = (0, 0)
        for cand in range(len(d) - 40, 0x100, -4):
            ents = []
            p = cand
            ok = True
            while p + 40 <= len(d):
                ent = struct.unpack_from("<10I", d, p)
                if ent[1] not in (0, 1, 2, 3, 4, 6, 8, 9, 0x6474E550, 0x6FFFFFFF,
                                  0x70000000, 0x70000001, 0x70000002, 0x70000003):
                    ok = False
                    break
                if ent[4] > len(d) or ent[3] > 0x20000000:
                    ok = False
                    break
                if ents and ent[1] == 0 and ent[4] == 0 and ent[5] == 0:
                    break
                ents.append(ent)
                p += 40
            if not ok or len(ents) < 8 or p != len(d):
                continue
            strtab = next((e for e in ents if e[1] == 3 and e[10] == 0), None)
            if not strtab:
                continue
            names = []
            for ent in ents:
                nb = d[strtab[4] + ent[0]:]
                if b"\0" not in nb:
                    break
                names.append(nb[:nb.index(b"\0")].decode("latin1"))
            if ".text" in names and all(n.isprintable() for n in names):
                return cand
        return best[0]

    def _sections(self):
        d = self.data
        if not self.e_shoff:
            return []
        raw = []
        i = 0
        while self.e_shoff + i * 40 + 40 <= len(d):
            ent = struct.unpack_from("<10I", d, self.e_shoff + i * 40)
            if i and ent[0] == 0 and ent[1] == 0 and ent[4] == 0:
                break
            raw.append(ent)
            i += 1
        if not raw:
            return []
        strtab = raw[-1] if raw[-1][1] == 3 else None
        if strtab is None:
            for ent in raw:
                if ent[1] == 3 and ent[9] == 0:
                    strtab = ent
        out = []
        for ent in raw:
            name = ""
            if strtab:
                nb = d[strtab[4] + ent[0]:]
                name = nb[:nb.index(b"\0")].decode("latin1") if b"\0" in nb else ""
            out.append({"name": name, "type": ent[1], "flags": ent[2], "addr": ent[3],
                        "off": ent[4], "size": ent[5], "link": ent[6], "entsize": ent[9]})
        return out

    def sec(self, name):
        for s in self.sections:
            if s["name"] == name:
                return s
        return None

    def v2f(self, v):
        for s in self.sections:
            if s["type"] == 8:  # NOBITS (.bss) has no file content
                continue
            if s["addr"] <= v < s["addr"] + s["size"] and s["off"]:
                return s["off"] + (v - s["addr"])
        return None

    def read(self, vaddr, size):
        off = self.v2f(vaddr)
        if off is None:
            return b""
        return self.data[off:off + size]

    def functions(self):
        """(addr, thumb) pairs from .ARM.exidx prel31 entries."""
        ex = self.sec(".ARM.exidx")
        if not ex:
            return []
        out = []
        for p in range(ex["off"], ex["off"] + ex["size"], 8):
            a, b = struct.unpack_from("<II", self.data, p)
            def dec(v):
                v &= 0x7FFFFFFF
                if v & 0x40000000:
                    v -= 0x80000000
                return (p + v) & 0xFFFFFFFF
            fa = dec(a)
            if fa & 1:
                out.append((fa & ~1, True))
            else:
                # exidx bit0 may be absent; detect Thumb from the encoding instead
                fb = fa
                out.append((fb, self._looks_thumb(fb)))
        out.sort()
        return out

    def _looks_thumb(self, addr):
        """exidx bit0 is unreliable here: decide from the first instruction."""
        off = self.v2f(addr)
        if off is None or off + 8 > len(self.data):
            return False
        blob = self.data[off:off + 8]
        for mode in (CS_MODE_THUMB, CS_MODE_ARM):
            md = Cs(CS_ARCH_ARM, mode)
            md.detail = True
            ins = list(md.disasm(blob, addr))
            if not ins:
                continue
            m = ins[0].mnemonic
            if m in ("push", "push.w", "stmdb", "sub", "bl", "movw", "mov") and \
               "lr" in ins[0].op_str:
                return mode == CS_MODE_THUMB
            if m in ("push", "push.w", "stmdb", "sub"):
                return mode == CS_MODE_THUMB
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("elf")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--fn", help="disassemble function at vaddr")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--xref", help="find code referencing a string containing TEXT")
    args = ap.parse_args()

    e = ElfArm(args.elf)
    fns = e.functions()
    if args.list or not (args.fn or args.all or args.xref):
        print("%-9s %-6s %s" % ("addr", "thumb", "size"))
        for i, (a, t) in enumerate(fns):
            nxt = fns[i + 1][0] if i + 1 < len(fns) else (e.sec(".text") or {}).get("addr", 0) + \
                  (e.sec(".text") or {}).get("size", 0)
            print("%#09x %-6s %d" % (a, "thumb" if t else "arm", nxt - a))
        return

    text = e.sec(".text")
    targets = [f for f in fns if args.fn is None or f[0] == int(args.fn, 0)]
    for addr, thumb in targets:
        idx = fns.index((addr, thumb))
        end = fns[idx + 1][0] if idx + 1 < len(fns) else text["addr"] + text["size"]
        blob = e.read(addr, end - addr)
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM)
        md.detail = True
        print("\n; ---- func %#x (%s, %d bytes) ----" % (addr, "thumb" if thumb else "arm", len(blob)))
        for ins in md.disasm(blob, addr):
            note = ""
            if ins.mnemonic == "ldr" and "[pc," in ins.op_str:
                # Thumb: literal pool base = (pc + 4) & ~3 ; pc = addr+4 during execute
                base = (ins.address + 4) & ~3
                try:
                    imm = int(ins.op_str.split("#")[-1].rstrip("]"), 0)
                    lit = base + imm
                    off = e.v2f(lit)
                    if off is not None:
                        val = struct.unpack_from("<I", e.data, off)[0]
                        s = cstr(e.data, e.v2f(val) or 0) if e.v2f(val) is not None else None
                        note = "  ; [%#x]=%#x" % (lit, val) + ("  %r" % s if s else "")
                except Exception:
                    pass
            elif ins.mnemonic == "bl":
                note = "  ; -> %s" % ins.op_str
            print("  %#08x  %-10s %-28s%s" % (ins.address, ins.mnemonic, ins.op_str, note))


if __name__ == "__main__":
    main()
