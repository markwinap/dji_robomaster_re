#!/usr/bin/env python3.10
"""dji_network_re.py — symbol/string lookup + ARM32/Thumb2 disassembly for the
robot's `dji_network` daemon (and any ARM32 ELF in robomaster_backup/system/bin).

Why this exists: NOTES/16 §16.4 shows the SDK command server (UDP 20020/30030) is
gone from the route table, but the *discovery* half survives inside `dji_network`.
The binary is ARM 32-bit, NOT stripped, and ships FULL DWARF, so every function in
`net_wifi_config.c` is named and every struct is laid out. This tool turns that
into a readable disassembly with string + port immediates annotated inline, so the
on-air discovery message can be reconstructed from the packer itself.

ELF facts for this binary (verified):
  * ET_DYN, EM_ARM (0x28), Thumb-2 code (symbol st_value bit0 = 1).
  * .text vaddr==file-offset (identity), .rodata likewise -> v2o is identity for
    the loaded segments; we still map through section headers to be safe.
  * full .symtab (not stripped) -> every static function is present.
  * REL relocations (.rel.dyn) use the *implicit addend* convention, so a literal
    pool slot that references .rodata already holds the target vaddr in the file.
    That is what makes string xrefs resolvable without running the loader.

Subcommands
  syms    <elf> [filter]          list .symtab FUNC/OBJECT symbols (name, value, size)
  find    <elf> <substring>       symbols matching a literal
  str     <elf> <substring>       .rodata vaddrs of a literal string
  xref    <elf> <sym|vaddr>       literal-pool slots + ADR/ADD that materialise an addr
  dis     <elf> <sym|vaddr> [-n N]  disassemble a function (annotated)
  hex     <elf> <sym|vaddr> [-n N]  raw bytes at an address
  ports   <elf> [sym]             scan .text (or one fn) for MOVW/MOVT port immediates

Requires capstone (use `python3.10` on this host: capstone 5.0.7).
"""
from __future__ import annotations

import argparse
import struct
import sys

try:
    from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN, Cs
except ImportError:  # pragma: no cover
    Cs = None


class Elf32:
    """ARM32 ELF: sections, full symtab, REL relocations, and a capstone handle."""

    def __init__(self, path: str):
        self.path = path
        self.d = open(path, "rb").read()
        if self.d[:4] != b"\x7fELF" or self.d[4] != 1:
            raise SystemExit(f"{path}: not an ELF32 object")
        e_shoff, = struct.unpack_from("<I", self.d, 32)
        e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", self.d, 46)
        shs = [struct.unpack_from("<10I", self.d, e_shoff + i * e_shentsize)
               for i in range(e_shnum)]
        shstr = shs[e_shstrndx][4]
        # name -> (type, off, addr, size, link, info, entsize)
        self.sections: dict[str, tuple[int, int, int, int, int, int, int]] = {}
        for name, typ, _fl, addr, off, size, link, info, _al, entsz in shs:
            self.sections[self._cstr(shstr + name)] = (typ, off, addr, size, link, info, entsz)
        self.symbols = self._symtab()
        # dji_network is Thumb-2 everywhere except the C-runtime glue (_start,
        # atexit), so a bare numeric target (no st_value bit0 to tell us) still
        # has to disassemble as Thumb.  A defined FUNC symbol whose st_value has
        # bit0 clear is authoritative: that one is ARM.
        self.thumb_default = any(s["type"] == 2 and s["value"] & 1 for s in self.symbols)
        self.arm_funcs = {s["value"] for s in self.symbols
                          if s["type"] == 2 and s["value"] and not s["value"] & 1}
        self.rels = self._rel("rel.dyn")
        self.plt = self._pltmap()
        self.md = None
        if Cs:
            self.md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
            self.md.detail = True

    # ---- low level -------------------------------------------------------
    def _cstr(self, off: int) -> str:
        end = self.d.index(b"\0", off)
        return self.d[off:end].decode("latin1")

    def _sec(self, name: str):
        if name not in self.sections:
            raise SystemExit(f"{self.path}: no section {name}")
        return self.sections[name]

    def _symtab(self) -> list[dict]:
        out = []
        if ".symtab" not in self.sections:
            return out
        _t, off, _a, size, link, _i, entsz = self._sec(".symtab")
        strtab = self._sec(".strtab")[1]
        for k in range(size // entsz):
            st_name, st_value, st_size, st_info, st_other, st_shndx = \
                struct.unpack_from("<IIIBBH", self.d, off + k * entsz)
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

    def _rel(self, sec: str) -> dict[int, tuple[int, int]]:
        """file-offset-of-relocated-word -> (r_info, implicit addend).

        REL entries carry no explicit addend; the addend lives in the target word
        itself, so we read it back from the file.  Keyed by file offset so a
        literal-pool slot can be looked up after v2o.
        """
        out: dict[int, tuple[int, int]] = {}
        if "." + sec not in self.sections:
            return out
        _t, off, _a, size, _l, _i, entsz = self._sec("." + sec)
        for k in range(size // entsz):
            r_offset, r_info = struct.unpack_from("<II", self.d, off + k * entsz)
            fo = self.v2o(r_offset)
            addend, = struct.unpack_from("<I", self.d, fo)
            out[fo] = (r_info, addend)
        return out

    def _dynname(self, idx: int) -> str:
        if ".dynsym" not in self.sections:
            return ""
        _t, off, _a, size, _l, _i, _e = self._sec(".dynsym")
        strtab = self._sec(".dynstr")[1]
        st_name, = struct.unpack_from("<I", self.d, off + idx * 16)
        return self._cstr(strtab + st_name) if st_name else ""

    def _pltmap(self) -> dict[int, str]:
        """PLT stub vaddr -> imported symbol name (stub order == .rel.plt order)."""
        out: dict[int, str] = {}
        if ".rel.plt" not in self.sections or ".plt" not in self.sections:
            return out
        _t, off, _a, size, _l, _i, _e = self._sec(".rel.plt")
        plt = self._sec(".plt")[2]
        for k in range(size // 8):
            _r_off, r_info = struct.unpack_from("<II", self.d, off + k * 8)
            out[plt + 20 + k * 12] = self._dynname(r_info >> 8)
        return out

    # ---- address helpers -------------------------------------------------
    def v2o(self, vaddr: int) -> int:
        for name, (_t, off, addr, size, _l, _i, _e) in self.sections.items():
            if addr and addr <= vaddr < addr + size:
                return off + (vaddr - addr)
        return vaddr

    def in_sec(self, vaddr: int, name: str) -> bool:
        if name not in self.sections:
            return False
        _t, _off, addr, size, _l, _i, _e = self._sec(name)
        return addr <= vaddr < addr + size

    def sym_at(self, name: str) -> dict | None:
        for s in self.symbols:
            if s["name"] == name:
                return s
        return None

    def func_for(self, vaddr: int) -> dict | None:
        cands = [s for s in self.symbols if s["type"] == 2 and s["value"] and s["value"] <= vaddr]
        if not cands:
            return None
        return min(cands, key=lambda s: vaddr - s["value"])

    def strings(self, needle: str) -> list[int]:
        _t, off, addr, size, _l, _i, _e = self._sec(".rodata")
        blob = self.d[off:off + size]
        out, i, want = [], 0, needle.encode()
        while True:
            j = blob.find(want, i)
            if j < 0:
                return out
            out.append(addr + j)
            i = j + 1

    def cstr_at(self, vaddr: int) -> str | None:
        if not self.in_sec(vaddr, ".rodata"):
            return None
        return self._cstr(self.v2o(vaddr))

    # ---- disassembly -----------------------------------------------------
    def code_ranges(self) -> list[tuple[int, int, str]]:
        """Every sized FUNC symbol as (st_value incl. thumb bit, size, name)."""
        rows = [(s["value"], s["size"], s["name"])
                for s in self.symbols if s["type"] == 2 and s["size"]]
        return sorted(rows)

    def disasm(self, vaddr: int, nbytes: int = 0):
        if not self.md:
            raise SystemExit("capstone not available — run with python3.10")
        thumb = bool(vaddr & 1) or (self.thumb_default and vaddr not in self.arm_funcs)
        vaddr &= ~1
        self.md.mode = (CS_MODE_THUMB if thumb else CS_MODE_ARM) | CS_MODE_LITTLE_ENDIAN
        _t, off, addr, size, _l, _i, _e = self._sec(".text")
        fo = self.v2o(vaddr)
        if not nbytes:
            nbytes = (addr + size) - vaddr
        code = self.d[fo:fo + nbytes]
        return list(self.md.disasm(code, vaddr))

    def _lit_val(self, ins) -> int | None:
        """Value loaded by `ldr rX, [pc, #imm]` (relocation addend if present)."""
        op = ins.op_str
        try:
            imm = int(op.rsplit("#", 1)[1].rstrip("]"), 0)
        except (ValueError, IndexError):
            return None
        base = (ins.address + 4) & ~3          # Thumb PC = insn+4, word-aligned
        fo = self.v2o(base + imm)
        val, = struct.unpack_from("<I", self.d, fo)
        rel = self.rels.get(fo)
        if rel:
            val = rel[1]                        # implicit addend is the real target
        return val

    def annotate(self, ins, pending: dict[int, int] | None = None) -> str:
        """Resolve PC-relative literal loads / ADR-style adds to .rodata strings.

        Handles the two dominant PIC idioms in this binary:
          * `ldr rX, [pc, #a]` where the literal already holds a .rodata vaddr
            (absolute reloc) -> annotate directly.
          * `ldr rX, [pc, #a]` (signed page offset) followed by `add rX, pc`
            -> the pair materialises a .rodata address; `pending` carries the
            loaded offset from the ldr to the add.
        """
        notes = []
        op = ins.op_str
        mn = ins.mnemonic.split(".")[0]        # `ldr.w` / `blx.w` -> base mnemonic
        # label call targets: PLT import or local symbol
        if mn in ("bl", "blx") and op.startswith("#"):
            tgt = int(op[1:], 0)
            nm = self.plt.get(tgt)
            if not nm:
                s = self.func_for(tgt & ~1)
                if s and (s["value"] & ~1) == (tgt & ~1):
                    nm = s["name"]
            if nm:
                notes.append(f"call {nm}")
        if mn == "ldr" and "[pc" in op:
            val = self._lit_val(ins)
            if val is not None:
                s = self.cstr_at(val)
                if s:
                    notes.append(f'lit->0x{val:x} "{s[:80]}"')
                else:
                    notes.append(f"lit->0x{val:x}")
                    # remember as a pc-relative page offset for a following `add rX, pc`
                    if pending is not None:
                        rd = op.split(",")[0].strip()
                        pending[rd] = val
        elif mn == "add" and op.replace(" ", "").startswith("pc,") is False \
                and "pc" in op and "#" not in op and pending is not None:
            # `add rX, pc`  (rX was loaded with a signed offset from a prior ldr)
            rd = op.split(",")[0].strip()
            if rd in pending:
                # Thumb: the 16-bit `add rX, pc` reads PC as addr+4, the 32-bit
                # form as (addr+4) with the low two bits cleared.
                base = ins.address + 4 if ins.size == 2 else (ins.address + 4) & ~3
                tgt = (base + pending[rd]) & 0xFFFFFFFF
                s = self.cstr_at(tgt)
                if s:
                    notes.append(f'adr->0x{tgt:x} "{s[:80]}"')
                del pending[rd]
        elif mn == "add" and "pc" in op and "#" in op:
            try:
                imm = int(op.rsplit("#", 1)[1], 0)
            except (ValueError, IndexError):
                imm = None
            if imm is not None:
                base = (ins.address + 4) & ~3
                tgt = base + imm
                s = self.cstr_at(tgt)
                if s:
                    notes.append(f'adr->0x{tgt:x} "{s[:80]}"')
        return "  ; " + " ".join(notes) if notes else ""


def resolve(elf: Elf32, spec: str) -> int:
    s = elf.sym_at(spec)
    if s:
        return s["value"]
    try:
        return int(spec, 0)
    except ValueError:
        raise SystemExit(f"no symbol {spec!r} and not a number")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("elf")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("syms"); p.add_argument("filter", nargs="?", default="")
    p = sub.add_parser("find"); p.add_argument("needle")
    p = sub.add_parser("str"); p.add_argument("needle")
    p = sub.add_parser("xref"); p.add_argument("target")
    num = lambda v: int(v, 0)
    p = sub.add_parser("dis"); p.add_argument("target"); p.add_argument("-n", type=num, default=0)
    p = sub.add_parser("disall")
    p = sub.add_parser("hex"); p.add_argument("target"); p.add_argument("-n", type=num, default=64)
    p = sub.add_parser("ports"); p.add_argument("target", nargs="?", default="")
    a = ap.parse_args()

    elf = Elf32(a.elf)
    if a.cmd == "syms":
        rows = [s for s in elf.symbols if a.filter in s["name"] and s["type"] in (1, 2)]
        print(f"{len(rows)} FUNC/OBJECT symbols match {a.filter!r}")
        for s in sorted(rows, key=lambda x: x["value"])[:600]:
            print(f"  0x{s['value']:08x} size={s['size']:5d} {s['name']}")
    elif a.cmd == "find":
        for s in sorted((s for s in elf.symbols if a.needle in s["name"]), key=lambda x: x["value"]):
            print(f"  0x{s['value']:08x} size={s['size']:5d} type={s['type']} {s['name']}")
    elif a.cmd == "str":
        for v in elf.strings(a.needle):
            print(f"  0x{v:x}  {elf._cstr(elf.v2o(v))[:120]}")
    elif a.cmd == "xref":
        t = resolve(elf, a.target)
        # literal-pool slots whose (relocated) value == t
        hits = []
        for fo, (_info, addend) in elf.rels.items():
            if addend == t:
                hits.append(fo)
        # also raw words equal to t inside .text (literal pools, no reloc needed)
        _t, off, addr, size, _l, _i, _e = elf._sec(".text")
        for k in range(0, size - 3, 4):
            val, = struct.unpack_from("<I", elf.d, off + k)
            if val == t:
                hits.append(off + k)
        print(f"{len(set(hits))} xref(s) to 0x{t:x}")
        for h in sorted(set(hits)):
            va = h  # identity for loaded segments
            owner = elf.func_for(va)
            tag = f"  in {owner['name']} +0x{va-owner['value']:#x}" if owner else ""
            print(f"  0x{va:x}{tag}")
    elif a.cmd == "dis":
        t = resolve(elf, a.target)
        s = elf.sym_at(a.target)
        nbytes = a.n
        if not nbytes and s and s["size"]:
            nbytes = s["size"]
        pending: dict[int, int] = {}
        for ins in elf.disasm(t, nbytes):
            print(f"  {ins.address:08x}  {ins.mnemonic:9s} {ins.op_str}{elf.annotate(ins, pending)}")
    elif a.cmd == "disall":
        for val, size, name in elf.code_ranges():
            print(f"\n; ==== {name} @ 0x{val:x} (size {size}) ====")
            pending: dict[int, int] = {}
            for ins in elf.disasm(val, size):
                print(f"  {ins.address:08x}  {ins.mnemonic:9s} {ins.op_str}"
                      f"{elf.annotate(ins, pending)}")
    elif a.cmd == "hex":
        t = resolve(elf, a.target)
        fo = elf.v2o(t)
        print(elf.d[fo:fo + a.n].hex())
    elif a.cmd == "ports":
        # scan a function (or every sized function) for MOVW/MOVT pairs and immediates
        if a.target:
            t = resolve(elf, a.target)
            s = elf.sym_at(a.target)
            nbytes = s["size"] if s and s["size"] else 0x400
            ranges = [(t, nbytes)]
        else:
            ranges = [(val, size) for val, size, _n in elf.code_ranges()]
        for t, nbytes in ranges:
            for ins in elf.disasm(t, nbytes):
                if ins.mnemonic in ("movw", "movt") or (ins.mnemonic == "mov" and "#" in ins.op_str):
                    print(f"  {ins.address:08x}  {ins.mnemonic:6s} {ins.op_str}")


if __name__ == "__main__":
    main()
