#!/usr/bin/env python3
"""Resolve a symbol and recover its dispatch/table entries in an ARM 32-bit ELF.

Two traps this exists to clear.

**Handler addresses are relocation addends, not words.** DJI's command handlers
are not called directly and their addresses are not stored as plain u32s in the
image: the pointer slots are filled by `R_ARM_RELATIVE` relocations.  ARM 32-bit
uses **SHT_REL** (8-byte entries, no `r_addend` field) -- the addend is the value
already sitting at the target word.  Parsing the file as SHT_RELA (12-byte
entries, which is what AArch64/x86-64 use) finds zero relocations, and a byte
scan for the handler address finds nothing.  This walks the real relocation
sections, finds the slot whose addend is the handler, and prints the table
around it: small integers (cmd set / cmd id) interleaved with relocated pointers.

**Ghidra's `@ address` comments are only trustworthy per-binary.** In
`dji_hdvt_uav` they track file offsets.  In `libduml_frwk.so` they do **not** --
disassembling `SW_Pro_Uav_Entry_Start @ 0x5593c` or `SW_Pro_Gnd_JoyStick_Send @
0x55b04` there lands mid-function in a `std::vector` routine.  Where the comment
is wrong, the ELF symbol table is right: look the name up instead.

    # where is this really?
    python3.10 tools/elf_table_at.py <elf> --sym JoyStick

    # find the table that points at a handler
    python3.10 tools/elf_table_at.py <elf> 0x1fb74 0x80
"""
from __future__ import annotations

import struct
import sys

SHT_REL, SHT_RELA = 9, 4
SHT_SYMTAB, SHT_DYNSYM = 2, 11
SHT_PROGBITS, SHT_INIT_ARRAY, SHT_FINI_ARRAY = 1, 14, 15
SHT_NOTE, SHT_NOBITS = 7, 8
STT_FUNC, STT_OBJECT = 2, 1


class Elf:
    def __init__(self, path: str):
        self.path = path
        self.blob = open(path, "rb").read()
        if self.blob[:4] != b"\x7fELF" or self.blob[4] != 1:
            raise SystemExit(f"{path}: need a 32-bit ELF")
        self.e_type, = struct.unpack_from("<H", self.blob, 0x10)
        # ELF32 header: e_type@0x10 e_machine@0x12 e_version@0x14 e_entry@0x18
        # e_phoff@0x1c e_shoff@0x20 e_flags@0x24 e_ehsize@0x28 e_phentsize@0x2a
        # e_phnum@0x2c e_shentsize@0x2e e_shnum@0x30 e_shstrndx@0x32
        e_shoff, = struct.unpack_from("<I", self.blob, 0x20)
        e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", self.blob, 0x2E)
        shstr = e_shoff + e_shstrndx * e_shentsize
        str_off, = struct.unpack_from("<I", self.blob, shstr + 16)
        self.secs = []
        for i in range(e_shnum):
            o = e_shoff + i * e_shentsize
            # ELF32 section header: sh_name sh_type sh_flags sh_addr sh_offset
            # sh_size sh_link sh_info sh_addralign sh_entsize
            name, typ, _fl, addr, off, size, link, info, _al, ent = \
                struct.unpack_from("<10I", self.blob, o)
            end = self.blob.index(b"\0", str_off + name)
            self.secs.append({"name": self.blob[str_off + name:end].decode("latin1"),
                              "type": typ, "off": off, "addr": addr, "size": size,
                              "ent": ent, "link": link, "info": info})
        self.v2o = {}
        for s in self.secs:
            if s["type"] in (SHT_PROGBITS, SHT_INIT_ARRAY, SHT_FINI_ARRAY,
                             SHT_NOTE, SHT_NOBITS) and s["size"]:
                for k in range(s["size"]):
                    self.v2o[s["addr"] + k] = s["off"] + k

    def at(self, vaddr: int, n: int) -> bytes | None:
        o = self.v2o.get(vaddr)
        return self.blob[o:o + n] if o is not None else None

    def symbols(self) -> list[tuple[str, int, int, int]]:
        """(name, value, size, type) for every function/object symbol."""
        out = []
        for s in self.secs:
            if s["type"] not in (SHT_SYMTAB, SHT_DYNSYM):
                continue
            strtab = self.secs[s["link"]]
            esz = s["ent"] or 16
            for i in range(s["size"] // esz):
                st_name, st_value, st_size, st_info, _other, st_shndx = \
                    struct.unpack_from("<IIIBBH", self.blob, s["off"] + esz * i)
                if not st_name:
                    continue
                end = self.blob.index(b"\0", strtab["off"] + st_name)
                out.append((self.blob[strtab["off"] + st_name:end].decode("latin1"),
                            st_value, st_size, st_info & 0xF))
        return out

    def rels(self) -> list[tuple[int, int, int, str]]:
        """(target_vaddr, type, addend, section) for every relocation."""
        out = []
        for s in self.secs:
            if s["type"] not in (SHT_REL, SHT_RELA):
                continue
            esz = s["ent"] or (12 if s["type"] == SHT_RELA else 8)
            has_add = s["type"] == SHT_RELA
            for i in range(s["size"] // esz):
                base = s["off"] + esz * i
                r_off, r_info = struct.unpack_from("<II", self.blob, base)
                if has_add:
                    r_add, = struct.unpack_from("<I", self.blob, base + 8)
                else:
                    word = self.at(r_off, 4)
                    r_add = struct.unpack("<I", word)[0] if word else 0
                out.append((r_off, r_info & 0xFF, r_add, s["name"]))
        return out


def show_table(e: Elf, want: int, slot: int, window: int, rels) -> None:
    print(f"\nslot {slot:#x} in relocation section, addend={want:#x}")
    lo, hi = slot - window, slot + window
    relmap = {r[0]: r for r in rels if lo <= r[0] <= hi}
    print(f"  table window {lo:#x} .. {hi:#x}   "
          f"({sum(1 for r in relmap if r in relmap)} relocated slots)")
    for addr in range(lo, hi + 4, 4):
        word = e.at(addr, 4)
        if word is None:
            continue
        val = struct.unpack("<I", word)[0]
        r = relmap.get(addr)
        tag = f"  -> {r[2]:#x}" if r else ""
        if val or r:
            mark = "  <<< TARGET" if r and r[2] == want else ""
            print(f"  {addr:#07x}  {val:#010x}{tag}{mark}")


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    path = sys.argv[1]
    e = Elf(path)
    tag = "ET_DYN/PIE" if e.e_type == 3 else "ET_EXEC"
    print(f"{path}  e_type={e.e_type} ({tag})")

    if sys.argv[2] == "--sym":
        pat = sys.argv[3].lower() if len(sys.argv) > 3 else ""
        syms = [(n, v, sz, t) for n, v, sz, t in e.symbols()
                if pat in n.lower() and t in (STT_FUNC, STT_OBJECT)]
        print(f"symbols matching {pat!r}: {len(syms)}")
        for n, v, sz, t in sorted(syms, key=lambda x: x[1]):
            print(f"  {v:#09x} size={sz:<5} {'FUNC' if t == STT_FUNC else 'OBJECT'} {n}")
        return 0 if syms else 1

    want = int(sys.argv[2], 0)
    window = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x80
    syms = e.symbols()
    named = [s for s in syms if s[1] == want]
    if named:
        print(f"symbol at {want:#x}: " + ", ".join(f"{n} (size {sz})" for n, _, sz, _ in named))
    rels = e.rels()
    print(f"relocations: {len(rels)}   symbols: {len(syms)}")
    hits = [r for r in rels if r[2] == want]
    if not hits:
        print(f"no relocation with addend == {want:#x}")
        return 1
    for r_off, r_type, r_add, sec in hits:
        print(f"\nreloc at slot {r_off:#x}  type={r_type} addend={r_add:#x} ({sec})")
        show_table(e, want, r_off, window, rels)
    return 0


if __name__ == "__main__":
    sys.exit(main())
