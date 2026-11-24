#!/usr/bin/env python3
# Search physical memory via /dev/mem for the known OTP PUEK value, to relocate
# the OTP fusebox blob now that the efuse MMIO controller (0xa0820000) SIGBUSes.
# Read-only: mmap PROT_READ only.
import mmap, struct, sys

PUEK = bytes.fromhex("8120ca7f6cc9cb7f908a377ea0646c12")
WAEK = bytes.fromhex("aa75e2b2")

fd = open("/dev/mem", "rb")
CHUNK = 1 << 20
found = []
# (start, end, label) - comip-modem carve-out (untouched after boot) + System RAM
regions = [
    (0x00000000, 0x06400000, "comip-modem"),
    (0x06400000, 0x17800000, "System RAM"),
]
for base, end, label in regions:
    off = base
    while off < end:
        ln = min(CHUNK, end - off)
        try:
            m = mmap.mmap(fd.fileno(), ln, mmap.MAP_SHARED, mmap.PROT_READ, offset=off)
        except OSError as e:
            sys.stderr.write("mmap %08x: %s\n" % (off, e))
            off += ln
            continue
        b = m[:]
        m.close()
        p = 0
        while True:
            i = b.find(PUEK, p)
            if i < 0:
                break
            pa = off + i
            print("PUEK hit @ %08x (%s)" % (pa, label))
            found.append(pa)
            # dump surrounding 0x200 bytes for TLV inspection
            lo = max(0, i - 0x40)
            hi = min(len(b), i + 0x1c0)
            seg = b[lo:hi]
            for r in range(0, len(seg), 16):
                row = seg[r:r + 16]
                print("  %08x  %s" % (off + lo + r,
                      " ".join("%02x" % c for c in row)))
            p = i + 1
        off += ln
if not found:
    print("PUEK not found in scanned regions")
fd.close()
