#!/tmp/csvenv/bin/python
"""Emulate libdji_sec.so's WAES_encrypt_paek with Unicorn.

The PAEK whitebox tables are static initialiser data in `.data`, so the whole
whitebox AES can be executed straight off the file image: map the PT_LOAD
segments, apply the R_ARM_RELATIVE / R_ARM_GLOB_DAT / R_ARM_JUMP_SLOT
relocations, fill every undefined symbol with a small hand-written ARM stub,
then branch to WAES_encrypt_paek.

    /tmp/csvenv/bin/python tools/waes_emu.py [HEX16]
"""
import argparse
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_ALL, UcError
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12, UC_ARM_REG_SP,
                               UC_ARM_REG_CPSR)

LIB = 'tools/sec/libdji_sec.so'

TEXT_BASE = 0x10000
STUB_AREA = 0x200000
STACK_AREA = 0x300000
IO_AREA = 0x400000

# ---------------------------------------------------------------- ELF view


class So:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        d = self.d
        self.phoff, self.shoff = struct.unpack_from('<II', d, 0x1C)
        self.phnum, self.shnum = struct.unpack_from('<HH', d, 0x2C)
        self.ph = []
        i = 0
        while self.phoff + i * 28 + 28 <= len(d) and i < 64:
            e = struct.unpack_from('<7I', d, self.phoff + i * 28)
            if e[0] > 4:                       # PT_* never exceeds 7
                break
            self.ph.append(e)
            i += 1
        # e_shnum is zeroed/scrambled. The section header table's last record
        # describes .shstrtab and its contents start exactly at e_shoff, so
        # that record sits at shoff + (n-1)*40 with size = n*40.
        self.sh = []
        for n in range(1, 96):
            p = self.shoff + (n - 1) * 40
            if p + 40 > len(d):
                break
            e = rec(p)
            if e[1] == 3 and e[9] == 0 and e[4] == self.shoff and e[7] == n * 40:
                self.sh = [rec(self.shoff + k * 40) for k in range(n)]
                break
        if not self.sh:
            i = 0
            while self.shoff + i * 40 + 40 <= len(d):
                self.sh.append(rec(self.shoff + i * 40))
                i += 1
        self.strtab = next((s for s in self.sh if s[1] == 3 and s[9] == 0
                            and s[4] == self.shoff), self.sh[-1])
        self._str = d[self.strtab[4]:self.strtab[4] + self.strtab[7]]
        self.names = {}
        for s in self.sh:
            b = self._str[s[0]:]
            self.names[s] = b[:b.index(b'\0')].decode() if b'\0' in b else ''
        self.dynsym = next(s for s in self.sh if s[1] == 11)
        self.dynstr = next(s for s in self.sh if s[1] == 3 and s is not self.strtab)

    def sym_name(self, idx):
        off = self.dynsym[4] + idx * 16
        nm = struct.unpack_from('<I', self.d, off)[0]
        b = self.d[self.dynstr[4] + nm:]
        return b[:b.index(b'\0')].decode() if b'\0' in b else ''

    def section(self, name):
        return next(s for s in self.sh if self.names[s] == name)


# ---------------------------------------------------------------- stubs
# Tiny ARM handlers so the whitebox code can call memcpy & friends.

STUB_CODE = {
    # memcpy(r0=dst, r1=src, r2=n) -> r0=dst
    'memcpy': [
        0xe51f0004,             # ldr pc, [pc, #-4]
        0xe3520000,             # cmp r2, #0
        0x0a000004,             # beq +4  -> done
        0xe4d13001,             # ldrb r3, [r1], #1
        0xe4c03001,             # strb r3, [r0], #1
        0xe2522001,             # subs r2, r2, #1
        0x1afffffa,             # bne loop
        0xe1a00000,             # mov r0, r0  (dst already clobbered; fix below)
        0xe12fff1e,             # bx lr
    ],
}


def patch_memcpy():
    """memcpy must return the *original* dst, so save it in r12 first."""
    return [
        0xe1a0c000,             # mov r12, r0
        0xe3520000,             # cmp r2, #0
        0x0a000004,             # beq done
        0xe4d13001,             # ldrb r3, [r1], #1
        0xe4c03001,             # strb r3, [r0], #1
        0xe2522001,             # subs r2, r2, #1
        0x1afffffa,             # bne loop
        0xe1a0000c,             # mov r0, r12
        0xe12fff1e,             # bx lr
    ]


def stub_bytes(insns):
    return b''.join(struct.pack('<I', i) for i in insns)


# ---------------------------------------------------------------- emulator


class SecEmu:
    def __init__(self, path=LIB, verbose=False):
        self.so = So(path)
        self.verbose = verbose
        self.mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.log = []
        self._map_segments()
        self._stubs()
        self._relocs()

    def _map_segments(self):
        """The PT_LOAD table has been scrambled, so rebuild the two mappings
        from the section headers: one R+X span for text/rodata (vaddr == file
        offset) and one R+W span for .data (vaddr = off + 0x1000)."""
        secs = [s for s in self.so.sh if s[1] != 8 and s[4] and s[7]]
        rx = [s for s in secs if s[3] == s[4]]
        rw = [s for s in secs if s[3] - s[4] == 0x1000]
        self.maps = []
        for grp, delta in ((rx, 0), (rw, 0x1000)):
            if not grp:
                continue
            start = min(s[4] for s in grp) & ~0xfff
            end = max(s[4] + s[7] for s in grp)
            self.maps.append((start, end, delta))
        lo = min(m[0] for m in self.maps)
        hi = max(m[1] for m in self.maps)
        bss = [x for x in self.so.sh if x[1] == 8]
        hi = max([hi] + [s[3] + s[7] for s in bss])
        self.base = TEXT_BASE
        self.mu.mem_map(self.base + (lo & ~0xfff), (hi - lo + 0x1000) & ~0xfff,
                        UC_PROT_ALL)
        for start, end, delta in self.maps:
            self.mu.mem_write(self.base + start + delta, self.so.d[start:end])
        for s in bss:
            self.mu.mem_write(self.base + s[3], b'\0' * (s[7] & ~0xfff or 0x1000))

    def _stubs(self):
        self.mu.mem_map(STUB_AREA, 0x20000, UC_PROT_ALL)
        self.stub_addr = {}
        cur = STUB_AREA + 0x100
        impl = {'memcpy': patch_memcpy(),
                'memmove': patch_memcpy(),
                'memset': [0xe1a0c000, 0xe3520000, 0x0a000003, 0xe4c01001,
                           0xe2522001, 0x1afffffc, 0xe1a0000c, 0xe12fff1e],
                'memcmp': [0xe3520000, 0x0a000007, 0xe4d03001, 0xe4d1c001,
                           0xe2522001, 0xe153000c, 0x0afffffa, 0xe1a03303,
                           0xe1a030c3, 0xe1a00203, 0xe1a00fc3, 0xe12fff1e],
                'strlen': [0xe1a0c000, 0xe4d03001, 0xe3530000, 0x1afffffc,
                           0xe2433001, 0xe1a03803, 0xe1a00323, 0xe1a0000c,
                           0xe12fff1e],
        }
        generic = [0xe3e00000, 0xe12fff1e]        # mov r0, #0 ; bx lr
        self.mu.mem_write(STUB_AREA, stub_bytes([0xe51ff004, 0xe12fff1e]))
        self.null_stub = STUB_AREA
        for name in sorted(set(self._undef_syms())):
            code = impl.get(name, generic)
            self.mu.mem_write(cur, stub_bytes(code))
            self.stub_addr[name] = cur | 1        # mark as "callable"
            cur += 0x40
        self.stub_top = cur

    def _undef_syms(self):
        out = []
        for t in (9, 23):
            for s in self.so.sh:
                if s[1] == t:
                    for i in range(s[7] // 8):
                        r_off, r_info = struct.unpack_from(
                            '<2I', self.so.d, s[4] + i * 8)
                        if r_info >> 8:
                            out.append(self.so.sym_name(r_info >> 8))
        return out

    def _relocs(self):
        b = self.base
        d = self.so.d
        for s in self.so.sh:
            if s[1] not in (9, 23):
                continue
            for i in range(s[7] // 8):
                r_off, r_info = struct.unpack_from('<2I', d, s[4] + i * 8)
                sym, typ = r_info >> 8, r_info & 0xff
                if sym == 0:
                    v = struct.unpack_from('<I', d, r_off)[0]
                    self.mu.mem_write(b + r_off, struct.pack('<I', b + v))
                else:
                    nm = self.so.sym_name(sym)
                    a = self.stub_addr.get(nm, self.null_stub)
                    if typ in (2, 6):                       # ABS32 / GLOB_DAT
                        self.mu.mem_write(b + r_off, struct.pack('<I', a))
                    elif typ == 22:                         # JUMP_SLOT
                        self.mu.mem_write(b + r_off, struct.pack('<I', a))

    # -- running

    def call(self, addr, args, count=4_000_000, timeout=120_000_000):
        mu = self.mu
        mu.mem_map(STACK_AREA, 0x100000, UC_PROT_ALL)
        mu.mem_map(IO_AREA, 0x10000, UC_PROT_ALL)
        sp = STACK_AREA + 0x80000
        if len(args) > 4:
            mu.mem_write(sp, b''.join(struct.pack('<I', a) for a in args[4:]))
        regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
        for i, a in enumerate(args[:4]):
            mu.reg_write(regs[i], a)
        ret = sp + 0x100
        mu.mem_write(ret, b'\0' * 8)
        mu.reg_write(UC_ARM_REG_SP, sp)
        mu.reg_write(UC_ARM_REG_LR, ret)
        self.pclog = []

        def hook(mu, a, sz, u):
            self.pclog.append(a)

        def bad_mem(mu, t, a, sz, v, u):
            self.log.append('unmapped %s @%#x pc=%#x' % (t, a, mu.reg_read(UC_ARM_REG_PC)))
            mu.emu_stop()

        h1 = mu.hook_add(Uc.hook_code, hook)
        h2 = mu.hook_add(Uc.hook_mem_unmapped, bad_mem)
        try:
            mu.emu_start(addr | 1, ret, timeout=timeout, count=count)
        except UcError as e:
            self.log.append('UcError %s pc=%#x' % (e, mu.reg_read(UC_ARM_REG_PC)))
        mu.hook_del(h1)
        mu.hook_del(h2)
        return mu.reg_read(UC_ARM_REG_R0)

    def read(self, addr, n):
        return bytes(self.mu.mem_read(addr, n))


def waes_paek(blob, table_vaddr=0xb00a, fn=0x5e44):
    e = SecEmu()
    mu = e.mu
    mu.mem_write(IO_AREA, blob)
    out = IO_AREA + 0x100
    e.call(fn, (IO_AREA, out, e.base + table_vaddr))
    return e.read(out, 16), e.log


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('hex16', nargs='?', default='00' * 16)
    ap.add_argument('--fn', default='0x5e44')
    ap.add_argument('--table', default='0xb00a')
    a = ap.parse_args()
    out, log = waes_paek(bytes.fromhex(a.hex16), int(a.table, 0), int(a.fn, 0))
    print('in  = %s' % a.hex16)
    print('out = %s' % out.hex())
    for l in log[:10]:
        print('  !', l)
