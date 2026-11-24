#!/usr/bin/env python3
"""Unpack the plaintext ustar package carried by an `0805` (`dji_vision`)
`*.pro.fw.sig` image.

The `0805` payload is signed and MD5'd but **not encrypted** -- it is a plain
ustar archive with no inner header. See README.md, "`0805` is not an MCU image".

  python3 tools/extract_0805.py \
      module_firmware/00.06.0521/xw607_0805_v01.01.02.01_20220209.pro.fw.sig \
      module_firmware/extracted/0805_v01.01.02.01
"""

import io
import os
import sys
import tarfile

OUTER_HDR = 0x1E0


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else (
        'module_firmware/00.06.0521/'
        'xw607_0805_v01.01.02.01_20220209.pro.fw.sig')
    dst = sys.argv[2] if len(sys.argv) > 2 else (
        'module_firmware/extracted/0805_v01.01.02.01')

    payload = open(src, 'rb').read()[OUTER_HDR:]
    if payload[:10] != b'dji_vision':
        sys.exit('not an 0805 package: payload starts %r' % payload[:16])

    os.makedirs(dst, exist_ok=True)
    t = tarfile.open(fileobj=io.BytesIO(payload))
    for m in t.getmembers():
        print('%-16s %9d  %s  uid=%d uname=%s  mtime=%d' % (
            m.name, m.size, oct(m.mode), m.uid, m.uname, m.mtime))
    t.extractall(dst)
    print('-> %s' % dst)


if __name__ == '__main__':
    main()
