#!/usr/bin/env python3
"""Emulate libdji_sec.so's white-box AES (WAES_encrypt_paek) with Unicorn.

The white-box tables are static initialiser data in `.data`, so the whole
white-box can be executed straight off the file image: rebuild the two PT_LOAD
mappings from the section headers (the program-header table is scrambled),
apply the R_ARM_RELATIVE / GLOB_DAT / JUMP_SLOT relocations, service every
undefined import with a Python-side libc (memcpy, malloc, strcmp, ...), then
branch to WAES_encrypt_paek.

Both DJI binaries lie about `e_shnum` (anti-RE): the header says 40, which
overruns the file. The loader reads the section table up to EOF instead.

    python3 tools/waes_emu.py [HEX16] [--fn 0x5e44] [--table 0xb00a]
"""
import argparse
import struct
import sys

from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_ALL, UcError,
                     UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED)
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
                               UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
                               UC_ARM_REG_SP, UC_ARM_REG_CPSR)

LIB = 'tools/sec/libdji_sec.so'

TEXT_BASE = 0x10000
STUB_AREA = 0x200000
STACK_AREA = 0x300000
HEAP_AREA = 0x400000
IO_AREA = 0x800000
RET_ADDR = STACK_AREA + 0x1000

REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)


def rec(d, p):
    """One 40-byte ELF section header record."""
    return struct.unpack_from('<10I', d, p)


# ---------------------------------------------------------------- ELF view


class So:
    """Minimal ARM32 ELF view that tolerates the scrambled e_shnum/e_phnum."""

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
        # e_shnum is scrambled (claims 40 for a 24-section file). Read the
        # table up to EOF, then stop at the first all-zero record after [0].
        self.sh = []
        i = 0
        while self.shoff + i * 40 + 40 <= len(d):
            e = rec(d, self.shoff + i * 40)
            if i and e[0] == 0 and e[1] == 0 and e[4] == 0:
                break
            self.sh.append(e)
            i += 1
        # .shstrtab is the last section and its content ends where the table
        # begins; prefer a SHT_STRTAB with sh_addr == 0 whose data abuts shoff.
        self.strtab = next((s for s in reversed(self.sh)
                            if s[1] == 3 and s[3] == 0 and s[4] + s[5] <= self.shoff),
                           self.sh[-1])
        self._str = d[self.strtab[4]:self.strtab[4] + self.strtab[5]]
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


# ---------------------------------------------------------------- libc (Python side)


class LibcError(Exception):
    pass


class MemFS:
    """Tiny in-memory filesystem so fopen/fread work without touching the host."""

    def __init__(self, files=None):
        self.files = {k: bytearray(v) for k, v in (files or {}).items()}
        self.handles = {}
        self.next_fd = 100

    def open(self, path, mode):
        if path not in self.files:
            self.files[path] = bytearray()
        self.next_fd += 1
        self.handles[self.next_fd] = [path, 0]
        return self.next_fd


class SecEmu:
    """Loads the .so and services its imports from Python."""

    def __init__(self, path=LIB, verbose=False, files=None):
        self.so = So(path)
        self.verbose = verbose
        self.log = []
        self.trace = []
        self.mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.fs = MemFS(files)
        self.heap_ptr = HEAP_AREA + 0x100
        self.data_sym = {}
        self._map_segments()
        for area, size in ((STACK_AREA, 0x100000), (HEAP_AREA, 0x400000),
                           (IO_AREA, 0x100000)):
            self.mu.mem_map(area, size, UC_PROT_ALL)
        self._libc = self._libc_table()
        self._stubs()
        self._relocs()

    # -- loading

    def _map_segments(self):
        """Rebuild the two PT_LOAD mappings from the section headers: one R+X
        span for text/rodata (vaddr == file offset) and one R+W span for .data
        (vaddr = off + 0x1000)."""
        secs = [s for s in self.so.sh if s[1] != 8 and s[4] and s[5]]
        rx = [s for s in secs if s[3] == s[4]]
        rw = [s for s in secs if s[3] - s[4] == 0x1000]
        self.maps = []
        for grp, delta in ((rx, 0), (rw, 0x1000)):
            if not grp:
                continue
            start = min(s[4] for s in grp) & ~0xfff
            end = max(s[4] + s[5] for s in grp)
            self.maps.append((start, end, delta))
        lo = min(m[0] for m in self.maps)
        hi = max(m[1] for m in self.maps)
        bss = [x for x in self.so.sh if x[1] == 8]
        hi = max([hi] + [s[3] + s[5] for s in bss])
        self.base = TEXT_BASE
        self.mu.mem_map(self.base + (lo & ~0xfff), (hi - lo + 0x1000) & ~0xfff,
                        UC_PROT_ALL)
        for start, end, delta in self.maps:
            self.mu.mem_write(self.base + start + delta, self.so.d[start:end])
        for s in bss:
            self.mu.mem_write(self.base + s[3], b'\0' * (s[5] & ~0xfff or 0x1000))

    def _undef_syms(self):
        out = []
        for s in self.so.sh:
            if s[1] in (9, 23):
                esz = s[9] or 8
                for i in range(s[5] // esz):
                    r_off, r_info = struct.unpack_from('<2I', self.so.d, s[4] + i * esz)
                    if r_info >> 8:
                        out.append(self.so.sym_name(r_info >> 8))
        return out

    def _stubs(self):
        """One Thumb `bx lr` per import; the real work happens in the code hook."""
        self.mu.mem_map(STUB_AREA, 0x20000, UC_PROT_ALL)
        self.stub_addr = {}
        self.stub_of = {}
        cur = STUB_AREA + 0x100
        for name in sorted(set(self._undef_syms())):
            self.mu.mem_write(cur, struct.pack('<I', 0xe12fff1e))   # bx lr
            self.stub_addr[name] = cur | 1
            self.stub_of[cur] = name
            cur += 0x20
        self.stub_top = cur

    def _sym_info(self):
        """idx -> (name, st_value, st_shndx, st_type) for every dynsym entry."""
        d = self.so.d
        off, cnt = self.so.dynsym[4], self.so.dynsym[5] // 16
        out = {}
        for i in range(cnt):
            nm, val, size, info, other, shndx = struct.unpack_from('<IIIHBB', d, off + i * 16)
            b = d[self.so.dynstr[4] + nm:]
            out[i] = (b[:b.index(b'\0')].decode() if b'\0' in b else '',
                      val, shndx, info & 0xf)
        return out

    def _defined_sections(self):
        """Sections that actually live in the mapped image, for local symbols."""
        keep = []
        for s in self.so.sh:
            if s[1] in (1, 7, 11, 14, 15, 0x6474E551) and s[5] and s[3]:
                keep.append(s)
        return keep

    def _stub_for(self, name):
        """Lazily create a callable trampoline for an import."""
        if name in self.stub_addr:
            return self.stub_addr[name]
        cur = self.stub_top
        self.mu.mem_write(cur, struct.pack('<I', 0xe12fff1e))
        self.stub_addr[name] = cur | 1
        self.stub_of[cur] = name
        self.stub_top = cur + 0x20
        return self.stub_addr[name]

    def _sym_value(self, idx, info=None):
        """Resolve a defined symbol to its runtime address, else None.

        Both mappings are built so the runtime address is always
        `base + link-time vaddr`, so no per-section delta is needed."""
        name, val, shndx, stype = (info or self._sym_info())[idx]
        if shndx == 0 or shndx >= len(self.so.sh):
            return None
        s = self.so.sh[shndx]
        if not s[5] or s[1] == 8:
            return None
        return self.base + val

    def _data_sym(self, name):
        """Zeroed scratch object standing in for an imported data symbol."""
        if name not in self.data_sym:
            p = self.alloc(0x40)
            self.wr(p, b'\0' * 0x40)
            self.data_sym[name] = p
        return self.data_sym[name]

    def _relocs(self):
        b = self.base
        d = self.so.d
        sinfo = self._sym_info()
        for s in self.so.sh:
            if s[1] not in (9, 23):
                continue
            esz = s[9] or 8
            for i in range(s[5] // esz):
                r_off, r_info = struct.unpack_from('<2I', d, s[4] + i * esz)
                sym, typ = r_info >> 8, r_info & 0xff
                if sym == 0:
                    # R_ARM_RELATIVE: the addend is already in the mapped image.
                    v = struct.unpack_from('<I', self.mu.mem_read(b + r_off, 4))[0]
                    self.mu.mem_write(b + r_off, struct.pack('<I', b + v))
                    continue
                name, val, shndx, stype = sinfo[sym]
                loc = self._sym_value(sym, sinfo)
                if loc is not None:
                    a = loc
                elif name in self.stub_addr:
                    a = self.stub_addr[name]
                elif typ == 22:                       # JUMP_SLOT: must be callable
                    a = self._stub_for(name)
                else:                                 # GOT_BREL / ABS32 of data
                    a = self._data_sym(name)
                if typ in (2, 6, 21, 22):      # ABS32 / GOT / GOT_BREL / JUMP_SLOT
                    self.mu.mem_write(b + r_off, struct.pack('<I', a))
                elif typ == 3:                        # REL32 (section-relative)
                    pass
                else:
                    self.log.append('unhandled reloc type %d for %s @%#x' % (typ, name, r_off))

    # -- memory helpers

    def rd(self, addr, n):
        return bytes(self.mu.mem_read(addr, n))

    def wr(self, addr, data):
        self.mu.mem_write(addr, bytes(data))

    def cstr(self, addr, maxlen=512):
        out = bytearray()
        while len(out) < maxlen:
            c = self.rd(addr + len(out), 1)
            if c == b'\0':
                break
            out += c
        return out.decode('latin1')

    def wstr(self, s):
        p = self.alloc(len(s) + 1)
        self.wr(p, s.encode('latin1') + b'\0')
        return p

    def alloc(self, n):
        n = (n + 7) & ~7
        p = self.heap_ptr
        self.heap_ptr += n
        if self.heap_ptr >= IO_AREA:
            raise LibcError('heap exhausted')
        return p

    # -- running

    def call(self, addr, args, count=20_000_000, timeout=300_000_000, trace=False):
        mu = self.mu
        try:
            mu.mem_map(STACK_AREA, 0x100000, UC_PROT_ALL)
        except UcError:
            pass
        try:
            mu.mem_map(HEAP_AREA, 0x400000, UC_PROT_ALL)
        except UcError:
            pass
        try:
            mu.mem_map(IO_AREA, 0x100000, UC_PROT_ALL)
        except UcError:
            pass
        mu.reg_write(UC_ARM_REG_CPSR, 0x40)
        sp = STACK_AREA + 0x80000
        if len(args) > 4:
            mu.mem_write(sp, b''.join(struct.pack('<I', a) for a in args[4:]))
        for i, a in enumerate(args[:4]):
            mu.reg_write(REGS[i], a & 0xFFFFFFFF)
        mu.mem_write(RET_ADDR, b'\0' * 8)
        mu.reg_write(UC_ARM_REG_SP, sp)
        mu.reg_write(UC_ARM_REG_LR, RET_ADDR | 1)
        self.trace = []
        self.fault = None

        def code_hook(mu, a, sz, u):
            if a in self.stub_of:
                self._dispatch(a)

        def trace_hook(mu, a, sz, u):
            self.trace.append(a)

        def bad_mem(mu, t, a, sz, v, u):
            pc = mu.reg_read(UC_ARM_REG_PC)
            self.fault = 'unmapped %s @%#x sz=%d pc=%#x' % (
                t, a, sz, pc)
            self.log.append(self.fault)
            mu.emu_stop()
            return False

        # Range-limited hook: Unicorn only intercepts the stub window, so the
        # white-box body itself runs at native speed.
        h1 = mu.hook_add(UC_HOOK_CODE, code_hook, begin=STUB_AREA, end=self.stub_top)
        hooks = [h1]
        if trace:
            hooks.append(mu.hook_add(UC_HOOK_CODE, trace_hook,
                                     begin=self.base, end=self.base + 0x20000))
        h3 = mu.hook_add(UC_HOOK_MEM_UNMAPPED, bad_mem)
        try:
            mu.emu_start(addr | 1, RET_ADDR, timeout=timeout, count=count)
        except UcError as e:
            self.fault = 'UcError %s pc=%#x lr=%#x' % (
                e, mu.reg_read(UC_ARM_REG_PC), mu.reg_read(UC_ARM_REG_LR))
            self.log.append(self.fault)
        for h in hooks + [h3]:
            mu.hook_del(h)
        return mu.reg_read(UC_ARM_REG_R0)

    # -- import dispatch

    def _dispatch(self, pc):
        name = self.stub_of.get(pc)
        if name is None:
            return
        mu = self.mu
        r = [mu.reg_read(x) for x in REGS]
        fn = self._libc.get(name)
        if fn is None:
            self.log.append('stub %s(%s)' % (name, [hex(x) for x in r]))
            mu.reg_write(UC_ARM_REG_R0, 0)
        else:
            rv = fn(*r)
            if isinstance(rv, tuple):          # multi-register return
                for i, v in enumerate(rv):
                    mu.reg_write(REGS[i], v & 0xFFFFFFFF)
            else:
                mu.reg_write(UC_ARM_REG_R0, (rv or 0) & 0xFFFFFFFF)
        mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR) & ~1)

    def _libc_table(self):
        E = self

        def memcpy(dst, src, n, *a):
            if n:
                E.wr(dst, E.rd(src, n))
            return dst

        def memmove(dst, src, n, *a):
            if n:
                E.wr(dst, E.rd(src, n))
            return dst

        def memset(dst, c, n, *a):
            if n:
                E.wr(dst, bytes([c & 0xFF]) * n)
            return dst

        def memcmp(p, q, n, *a):
            a1, b1 = E.rd(p, n), E.rd(q, n)
            return 0 if a1 == b1 else (1 if a1 > b1 else -1)

        def strlen(p):
            return len(E.cstr(p).encode('latin1'))

        def strcpy(d, s):
            t = E.cstr(s)
            E.wr(d, t.encode('latin1') + b'\0')
            return d

        def strncpy(d, s, n):
            t = E.cstr(s)[:n]
            E.wr(d, t.encode('latin1') + b'\0' * (n - len(t)))
            return d

        def strcmp(p, q):
            a, b = E.cstr(p), E.cstr(q)
            return 0 if a == b else (1 if a > b else -1)

        def strncmp(p, q, n):
            a, b = E.cstr(p)[:n], E.cstr(q)[:n]
            return 0 if a == b else (1 if a > b else -1)

        def strstr(h, n):
            hay, nee = E.cstr(h), E.cstr(n)
            i = hay.find(nee)
            return 0 if i < 0 else h + i

        def malloc(n):
            return E.alloc(n or 1)

        def calloc(a, b):
            p = E.alloc((a or 1) * (b or 1))
            E.wr(p, b'\0' * ((a or 1) * (b or 1)))
            return p

        def realloc(p, n):
            q = E.alloc(n)
            if p:
                E.wr(q, E.rd(p, n))
            return q

        def free(p):
            return 0

        def exit_(code):
            E.log.append('exit(%d)' % code)
            E.fault = 'exit(%d)' % code
            E.mu.emu_stop()
            return 0

        def abort_():
            E.log.append('abort()')
            E.fault = 'abort()'
            E.mu.emu_stop()
            return 0

        def stack_chk_fail():
            E.log.append('__stack_chk_fail')
            E.fault = '__stack_chk_fail'
            E.mu.emu_stop()
            return 0

        def llsr(lo, hi, sh):
            v = ((hi << 32) | lo) >> (sh & 63)
            return (v & 0xFFFFFFFF, v >> 32)

        def llsl(lo, hi, sh):
            v = (((hi << 32) | lo) << (sh & 63)) & 0xFFFFFFFFFFFFFFFF
            return (v & 0xFFFFFFFF, v >> 32)

        def noop(*a):
            return 0

        def fopen(p, m):
            return E.fs.open(E.cstr(p), E.cstr(m))

        def fread(buf, sz, nmemb, fd):
            h = E.fs.handles.get(fd)
            if not h:
                return 0
            path, pos = h
            data = E.fs.files.get(path, b'')
            n = min(sz * nmemb, len(data) - pos)
            if n > 0:
                E.wr(buf, data[pos:pos + n])
                h[1] = pos + n
            return n // sz if sz else 0

        def ftell(fd):
            return E.fs.handles.get(fd, [0, 0])[1]

        def fseek(fd, off, whence):
            h = E.fs.handles.get(fd)
            if not h:
                return 0
            h[1] = off
            return 0

        def puts(s):
            E.log.append('puts: %s' % E.cstr(s))
            return 0

        def putchar(c):
            return c

        def snprintf(buf, n, fmt, a3):
            return _printf(buf, n, fmt)

        def sprintf(buf, fmt, a3, a4):
            return _printf(buf, 0x1000, fmt)

        def _printf(buf, n, fmt):
            # The security tools only use printf for diagnostics; render the
            # format literally so control flow, not output, is what matters.
            s = E.cstr(fmt)
            if buf:
                E.wr(buf, s.encode('latin1')[:n or 0x1000] + b'\0')
            return len(s)

        def sscanf(s, fmt, a3, a4):
            return 0

        def strtoll(p, e, base):
            t = E.cstr(p).strip()
            try:
                v = int(t, base or 0)
            except ValueError:
                return 0
            return v & 0xFFFFFFFFFFFFFFFF

        def qsort(a, n, sz, cmp_):
            return 0

        def mmap(a, l, p, f, fd, off):
            return E.alloc(l)

        return {
            'memcpy': memcpy, '__memcpy_chk': memcpy,
            'memmove': memmove, '__memmove_chk': memmove,
            'memset': memset, '__memset_chk': memset,
            'memcmp': memcmp, '__memcmp_chk': memcmp,
            'strlen': strlen, '__strlen_chk': strlen,
            'strcpy': strcpy, '__strcpy_chk': strcpy,
            'strncpy': strncpy, '__strncpy_chk': strncpy,
            'strcmp': strcmp, 'strncmp': strncmp, 'strstr': strstr,
            'strtok': noop, 'strdup': noop,
            'malloc': malloc, 'calloc': calloc, 'realloc': realloc, 'free': free,
            'exit': exit_, '_exit': exit_, 'abort': abort_,
            '__stack_chk_fail': stack_chk_fail,
            '__aeabi_llsr': llsr, '__aeabi_llsl': llsl,
            '__aeabi_uidivmod': lambda a, b: (a // b if b else 0, a % b if b else 0),
            '__aeabi_idivmod': lambda a, b: (a // b if b else 0, a % b if b else 0),
            'printf': lambda *a: 0, 'fprintf': lambda *a: 0,
            'puts': puts, 'putchar': putchar, 'fputs': lambda *a: 0,
            'snprintf': snprintf, 'vsnprintf': snprintf,
            'sprintf': sprintf, 'vsprintf': sprintf,
            '__sprintf_chk': lambda *a: _printf(a[0], a[2], a[3]),
            '__vsnprintf_chk': snprintf,
            'sscanf': sscanf, 'strtoll': strtoll, 'strtoul': strtoll,
            'atoi': lambda p: int(E.cstr(p) or 0) & 0xFFFFFFFF,
            'qsort': qsort,
            'fopen': fopen, 'fclose': lambda fd: 0, 'fflush': lambda fd: 0,
            'fread': fread, 'fwrite': lambda *a: 0, 'fseek': fseek,
            'ftell': ftell, 'feof': lambda fd: 1, 'fgetc': lambda fd: -1,
            'open': lambda *a: 3, 'close': lambda fd: 0, 'read': lambda *a: 0,
            'write': lambda *a: 0, 'lseek': lambda *a: 0,
            'mmap': mmap, 'munmap': lambda *a: 0, 'mprotect': lambda *a: 0,
            'time': lambda *a: 0, 'localtime': lambda *a: 0, 'clock': lambda *a: 0,
            'getopt_long': lambda *a: -1, 'getopt': lambda *a: -1,
            '__cxa_atexit': noop, '__cxa_finalize': noop,
            '__aeabi_atexit': noop, '__register_atexit': noop,
            '__assert_fail': lambda *a: abort_(),
        }


# ---------------------------------------------------------------- driver

# Table pointer the thunk at 0x5e44 actually passes to WAES_encrypt_real:
# ldr r2,[pc,#4] (literal 0x51be @0x5e4c) + add r2,pc  =>  0xb00a (file 0xa00a).
# Via the thunk r2 is recomputed, so this value only matters when calling
# WAES_encrypt_real (0x41d4) directly.
TABLE_VADDR = 0xb00a


def waes_paek(blob, table_vaddr=TABLE_VADDR, fn=0x5e44, path=LIB):
    w = Waes(path, table_vaddr, fn)
    out, fault = w.enc(blob)
    return out, w.e.log, fault


class Waes:
    """Reusable white-box: load the .so once, snapshot the writable image, and
    restore it before every call so each encryption starts from the same state."""

    def __init__(self, path=LIB, table_vaddr=TABLE_VADDR, fn=0x5e44):
        self.e = SecEmu(path)
        self.table = table_vaddr
        self.fn = fn
        lo, hi = self.e.maps[1][0], self.e.maps[1][1]
        self._rw_addr = self.e.base + lo + 0x1000
        self._rw_len = hi - lo
        self._rw_save = self.e.rd(self._rw_addr, self._rw_len)
        bss = [s for s in self.e.so.sh if s[1] == 8]
        self._bss = [(self.e.base + s[3], s[5]) for s in bss]
        self.n = 0

    def enc(self, block, table=None, fn=None):
        e = self.e
        e.wr(self._rw_addr, self._rw_save)
        for addr, size in self._bss:
            e.wr(addr, b'\0' * size)
        e.heap_ptr = HEAP_AREA + 0x100
        e.log = []
        e.fault = None
        e.wr(IO_AREA, block)
        out = IO_AREA + 0x2000
        e.call((fn if fn is not None else self.fn) + e.base,
               (IO_AREA, out, e.base + (table if table is not None else self.table)))
        self.n += 1
        return e.rd(out, 16), e.fault


def waes_many(blocks, path=LIB, table_vaddr=TABLE_VADDR, fn=0x5e44, progress=None):
    w = Waes(path, table_vaddr, fn)
    out = []
    for i, b in enumerate(blocks):
        ct, fault = w.enc(b)
        out.append((b, ct, fault))
        if progress and (i + 1) % progress == 0:
            print('  ... %d/%d' % (i + 1, len(blocks)), file=sys.stderr)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('hex16', nargs='?', default='00' * 16)
    ap.add_argument('--fn', default='0x5e44')
    ap.add_argument('--table', default='0xb00a')
    ap.add_argument('--lib', default=LIB)
    ap.add_argument('--trace', action='store_true')
    a = ap.parse_args()
    out, log, fault = waes_paek(bytes.fromhex(a.hex16), int(a.table, 0), int(a.fn, 0), a.lib)
    print('in  = %s' % a.hex16)
    print('out = %s' % out.hex())
    print('fault = %s' % fault)
    for l in log[:20]:
        print('  !', l)
