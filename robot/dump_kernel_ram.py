#!/usr/bin/env python3
# Dump the live decrypted kernel (KERN segment of normal.img) from System RAM.
# /proc/iomem: 06408000-0698c68f Kernel code, 069c6000-06b8eda7 Kernel data.
import mmap, sys

fd = open("/dev/mem", "rb")
out = open("/tmp/kernel_ram.bin", "wb")
total = 0
for lo, hi in ((0x06408000, 0x0698c690), (0x069c6000, 0x06b8eda8)):
    pg = lo & ~0xfff
    extra = lo - pg
    ln = (hi - lo) + extra
    m = mmap.mmap(fd.fileno(), ln, mmap.MAP_SHARED, mmap.PROT_READ, offset=pg)
    out.write(m[extra:extra + (hi - lo)])
    total += hi - lo
    m.close()
out.close()
print("wrote /tmp/kernel_ram.bin (%d bytes)" % total)
fd.close()
