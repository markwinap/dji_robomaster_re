#!/usr/bin/env python3
"""arm64_lib.py — symbol/string lookup + disassembly for a stripped-ish Android .so.

Built for the RoboMaster app's `libunitybridge.so`, which ships a full `.dynsym`
(28 108 symbols) but no `.symtab`: the protocol functions are named there, so a
capture-free read of the app's own encoder is possible. Same layout works for any
Android ELF64 shared object.

Why this exists: NOTES/14 §1.9 decoded the `00/01` stick payload *from the wire* —
seven 11-bit channels, centre 1024, a 2-bit mask, bit 93. Three channels (ch2, ch3,
ch5) never move in any capture, so their meaning is a GUESS. The app contains the
encoder (`SW_Pro_Gnd_JoyStick_Send`), so the packing code settles it.

Subcommands
  syms   <lib> [filter]        list dynamic symbols (name, value, size)
  find   <lib> <substring>    symbols matching a literal
  str    <lib> <substring>    .rodata offsets of a literal string
  xref   <lib> <vaddr>         ADRP/ADD pairs that materialise an address
  dis    <lib> <sym|vaddr> [-n N]   disassemble around a symbol
  hex    <lib> <vaddr> [-n N]  raw bytes at a vaddr

Requires capstone (use `python3.10` on this host: unicorn 2.1.4 + capstone 5.0.7).
"""
from __future__ import annotations

import argparse
import struct
import sys

try:
    from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
except ImportError:  # pragma: no cover
    Cs = None


class Lib:
    """ELF64 shared object: sections, dynamic symbols, and a capstone handle."""

    def __init__(self, path: str):
        self.path = path
        self.d = open(path, "rb").read()
        if self.d[:4] != b"\x7fELF" or self.d[4] != 2:
            raise SystemExit(f"{path}: not an ELF64 object")
        e_shoff, = struct.unpack_from("<Q", self.d, 40)
        e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", self.d, 58)
        self.shdrs = [
            struct.unpack_from("<IIQQQQIIQQ", self.d, e_shoff + i * e_shentsize)
            for i in range(e_shnum)
        ]
        shstr = self.shdrs[e_shstrndx][4]
        self.sections: dict[str, tuple[int, int, int, int]] = {}
        for name, typ, _fl, addr, off, size, link, _info, _al, entsz in self.shdrs:
            self.sections[self._cstr(shstr + name)] = (typ, off, addr, size, link, entsz)
        self.symbols = self._dynsym()
        self.md = Cs(CS_ARCH_ARM64, CS_MODE_ARM) if Cs else None
        if self.md:
            self.md.detail = True

    def _cstr(self, off: int) -> str:
        end = self.d.index(b"\0", off)
        return self.d[off:end].decode("latin1")

    def _sec(self, name: str):
        if name not in self.sections:
            raise SystemExit(f"{self.path}: no section {name}")
        return self.sections[name]

    def _dynsym(self) -> list[dict]:
        out = []
        if ".dynsym" not in self.sections:
            return out
        _t, off, _a, size, link, entsz = self._sec(".dynsym")
        strtab = self._sec(".dynstr")[1]
        for i in range(size // 24):
            st_name, st_info, _other, st_shndx = struct.unpack_from("<IBBH", self.d, off + i * 24)
            st_value, st_size = struct.unpack_from("<QQ", self.d, off + i * 24 + 8)
            if not st_name:
                continue
            out.append({
                "name": self._cstr(strtab + st_name),
                "value": st_value,
                "size": st_size,
                "type": st_info & 0xF,
                "bind": st_info >> 4,
                "shndx": st_shndx,
            })
        return out

    def v2o(self, vaddr: int) -> int:
        """virtual address -> file offset"""
        for name, (_t, off, addr, size, _l, _e) in self.sections.items():
            if addr and addr <= vaddr < addr + size:
                return off + (vaddr - addr)
        return vaddr  # some libs map file offsets 1:1

    def sym_at(self, name: str) -> dict | None:
        for s in self.symbols:
            if s["name"] == name:
                return s
        return None

    def strings(self, needle: str) -> list[int]:
        """vaddrs in .rodata where `needle` occurs"""
        _t, off, addr, size, _l, _e = self._sec(".rodata")
        blob = self.d[off:off + size]
        out, i = [], 0
        want = needle.encode()
        while True:
            j = blob.find(want, i)
            if j < 0:
                return out
            out.append(addr + j)
            i = j + 1

    def xrefs_to(self, target: int, lo: int = 0, hi: int | None = None) -> list[int]:
        """vaddrs of ADRP/ADD (or ADRP/LDR) pairs that materialise `target`.

        Brute force over .text: 13 MB of ARM64 scans in a couple of seconds and
        needs no relocation table, which this lib does not carry for .text.
        """
        _t, off, addr, size, _l, _e = self._sec(".text")
        lo = max(lo, addr)
        hi = hi or addr + size
        pcrel = []
        for pc in range(lo, hi, 4):
            w = struct.unpack_from("<I", self.d, off + (pc - addr))[0]
            if w & 0x9F000000 != 0x10000000:      # not ADRP
                continue
            imm = ((w >> 29 & 3) << 12) | (w >> 5 & 0x7FFFF)
            if w & 0x400000:
                imm |= ~0x1FFFFF
            page = ((pc >> 12) + imm) << 12
            pcrel.append((pc, page, w & 0x1F))
            continue
        hits = []
        by_page: dict[int, list[tuple[int, int]]] = {}
        for pc, page, rd in pcrel:
            by_page.setdefault(page, []).append((pc, rd))
        for pc, page, rd in pcrel:
            for nxt in (pc + 4,):
                w2 = struct.unpack_from("<I", self.d, off + (nxt - addr))[0]
                # ADD (immediate) 64-bit: sf=1 op=0 100010
                if w2 & 0x7F000000 == 0x11000000 and (w2 >> 5 & 0x1F) == rd:
                    sh = (w2 >> 22) & 1
                    imm12 = (w2 >> 10) & 0xFFF
                    if page + (imm12 << sh) == target:
                        hits.append(pc)
                # LDR (unsigned immediate) 64-bit
                elif w2 & 0xFFC00000 == 0xF9400000 and (w2 >> 5 & 0x1F) == rd:
                    imm12 = (w2 >> 10) & 0xFFF
                    if page + imm12 * 8 == target:
                        hits.append(pc)
        return hits

    def disasm(self, vaddr: int, count: int = 80):
        if not self.md:
            raise SystemExit("capstone not available — run with python3.10")
        _t, off, addr, size, _l, _e = self._sec(".text")
        fo = self.v2o(vaddr)
        code = self.d[fo:fo + count * 4]
        return list(self.md.disasm(code, vaddr))


def resolve(lib: Lib, spec: str) -> int:
    s = lib.sym_at(spec)
    if s:
        return s["value"]
    try:
        return int(spec, 0)
    except ValueError:
        raise SystemExit(f"no symbol {spec!r} and not a number")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("lib")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("syms"); p.add_argument("filter", nargs="?", default="")
    p = sub.add_parser("find"); p.add_argument("needle")
    p = sub.add_parser("str"); p.add_argument("needle")
    p = sub.add_parser("xref"); p.add_argument("target")
    p = sub.add_parser("dis"); p.add_argument("target"); p.add_argument("-n", type=int, default=80)
    p = sub.add_parser("hex"); p.add_argument("target"); p.add_argument("-n", type=int, default=64)
    a = ap.parse_args()

    lib = Lib(a.lib)
    if a.cmd == "syms":
        rows = [s for s in lib.symbols if a.filter in s["name"]]
        print(f"{len(rows)} symbols match {a.filter!r}")
        for s in sorted(rows, key=lambda x: x["value"])[:400]:
            print(f"  0x{s['value']:08x} size={s['size']:5d} {s['name']}")
    elif a.cmd == "find":
        for s in sorted((s for s in lib.symbols if a.needle in s["name"]), key=lambda x: x["value"]):
            print(f"  0x{s['value']:08x} size={s['size']:5d} {s['name']}")
    elif a.cmd == "str":
        for v in lib.strings(a.needle):
            print(f"  0x{v:x}  {lib._cstr(lib.v2o(v))[:120]}")
    elif a.cmd == "xref":
        t = resolve(lib, a.target)
        hits = lib.xrefs_to(t)
        print(f"{len(hits)} xref(s) to 0x{t:x}")
        for h in hits:
            owner = min((s for s in lib.symbols if s["value"] <= h),
                        key=lambda s: h - s["value"], default=None)
            tag = f"  in {owner['name']} +0x{h-owner['value']:#x}" if owner else ""
            print(f"  0x{h:x}{tag}")
    elif a.cmd == "dis":
        t = resolve(lib, a.target)
        s = lib.sym_at(a.target)
        n = a.n if s is None or not s["size"] else min(a.n, s["size"] // 4 + 2)
        for ins in lib.disasm(t, n):
            print(f"  {ins.address:08x}  {ins.mnemonic:8s} {ins.op_str}")
    elif a.cmd == "hex":
        t = resolve(lib, a.target)
        fo = lib.v2o(t)
        print(lib.d[fo:fo + a.n].hex())


if __name__ == "__main__":
    main()
