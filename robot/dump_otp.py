#!/usr/bin/env python3
# Parse the OTP fusebox TLV blob cached in System RAM.
# Record: 4-byte ASCII tag | 4-byte timestamp(LE) | u32 length | value.
import mmap, struct, sys

fd = open("/dev/mem", "rb")
PUEK = bytes.fromhex("8120ca7f6cc9cb7f908a377ea0646c12")

def read(pa, ln):
    pg = pa & ~0xfff
    extra = pa - pg
    m = mmap.mmap(fd.fileno(), ln + extra, mmap.MAP_SHARED, mmap.PROT_READ, offset=pg)
    b = m[extra:extra+ln]
    m.close()
    return b

# First copy of the blob was found with PUEK value at phys 0x09e37538.
# Read a wide window so the whole stream + trailing block is captured.
WIN = 0x1000
base = 0x09e37000
blob = read(base, WIN)
pi = blob.find(PUEK)
print("PUEK value at blob+%03x (phys %08x)" % (pi, base+pi))

# The stream starts at the first 4-ASCII-uppercase tag that begins a valid TLV.
# Walk back from PUEK's tag (pi-12) while a prior valid TLV exists.
def valid_at(b, o):
    if o + 16 > len(b):
        return None
    tag = b[o:o+4]
    if not all(65 <= c <= 90 for c in tag):
        return None
    flags = struct.unpack_from("<I", b, o+8)[0]
    ln = struct.unpack_from("<I", b, o+12)[0]
    if flags == 1 and 0 < ln <= 0x400 and o+16+ln <= len(b):
        return ln
    return None

# find start: scan forward from 0 for the first tag whose chain reaches PUEK
start = None
for o in range(0, pi):
    ln = valid_at(blob, o)
    if ln and blob[o:o+4] in (b"DAAK", b"DAEK", b"DRAK"):
        start = o
        break
if start is None:
    start = pi - 16
    while valid_at(blob, start-16):
        start -= 16
print("stream starts at blob+%03x (phys %08x)" % (start, base+start))

print("\nOTP TLV records:")
o = start
while True:
    ln = valid_at(blob, o)
    if not ln:
        break
    tag = blob[o:o+4].decode()
    ts = struct.unpack_from("<I", blob, o+4)[0]
    val = blob[o+16:o+16+ln]
    print("  %03x  %-5s ts=%08x flags=1 len=%3d  %s" % (o, tag, ts, ln, val.hex()))
    o += 16 + ln

# trailing high-entropy block after last TLV
print("\ntrailing bytes after last TLV (blob+%03x..):" % o)
tail = blob[o:o+0x110]
for r in range(0, len(tail), 16):
    print("  %08x  %s" % (base+o+r, " ".join("%02x" % c for c in tail[r:r+16])))

out = open("/tmp/otp_ram.bin", "wb")
out.write(blob[start:o])
out.close()
print("\nwrote /tmp/otp_ram.bin (%d bytes, stream only)" % (o-start))
fd.close()
