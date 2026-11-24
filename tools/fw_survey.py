#!/usr/bin/env python3
"""Survey the `*.pro.fw.sig` module images: container fields, inner header,
body entropy, and the AES-ECB fingerprint.

Read-only. Prints the tables that back NOTES/02_module_firmware.md.

  python3 tools/fw_survey.py [module_firmware/00.06.0521]

Important: block alignment for the ECB scan is relative to the *body*
(payload[hdrsize:]), not the payload start. The inner header sizes are not
multiples of 16, so aligning from the payload start hides every repeat.
"""

import collections
import hashlib
import math
import os
import re
import struct
import sys
import time

OUTER_HDR = 0x1E0          # 480-byte IM*H header, RSA blob at 0xe0, sig 256 B


def entropy(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())


def repeated_blocks(b):
    """16-byte blocks that occur more than once, aligned from the start of b."""
    m = collections.defaultdict(list)
    for i in range(0, len(b) // 16 * 16, 16):
        m[b[i:i + 16]].append(i)
    return {k: v for k, v in m.items() if len(v) > 1}


def outer(p):
    u = struct.unpack_from
    return {
        'magic': p[:4],
        'ver': u('<H', p, 4)[0],
        'total': u('<I', p, 8)[0],
        'sig_off': u('<I', p, 0x10)[0],
        'sig_len': u('<I', p, 0x14)[0],
        'pay_len': u('<I', p, 0x18)[0],
        'tag': p[0x28:0x30],
        'blob': p[0x30:0x40],
        'name': p[0x40:0x64].split(b'\0')[0].decode('latin1'),
        'ver_b': p[0x64:0x68],
        'sha': p[0xa0:0xc0],
    }


def inner(p):
    """Return (hdrsize, fields) or (None, None) when the payload is not an
    MCU-style inner header (0805 tar, 0902 bare image, 1100, cfg).

    Layout, verified across all 22 MCU images:

      +0x00 u32  inner header size
      +0x04 u8   01
      +0x05 u32  id/flags -- NOT a reliable version field (0306 carries the
               magic 0x12345678 here, 2300/2401 carry 0). Use the *outer*
               header 0x64:0x68 for the version instead.
      +0x09 u8   01
      +0x0a u32  size-ish: equals the body length for 0400 v02, but is larger
               by 20..387 bytes elsewhere -- unresolved
      +0x0e u16  0
      +0x10 u16  0
      +0x12 u32  Unix build timestamp (matches the filename date)
      +0x16 u8   04
      +0x17 ..   high-entropy blob, length hdrsize - 0x17
    """
    hs = struct.unpack_from('<I', p, 0)[0]
    if not 32 <= hs <= 4096:
        return None, None
    u = struct.unpack_from
    ts = u('<I', p, 0x12)[0]
    return hs, {
        'idflags': u('<I', p, 5)[0],
        'sizeish': u('<I', p, 0x0a)[0],
        'build_ts': ts,
        'build_date': time.strftime('%Y-%m-%d %H:%M', time.gmtime(ts)),
        'marker': p[0x16],
    }


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else 'module_firmware/00.06.0521'
    files = sorted(f for f in os.listdir(d) if f.endswith(('.sig', '.cfg.sig')))

    print('== per-image inventory ==')
    print('%-50s %6s %9s %9s %7s  %s' %
          ('file', 'hdrsz', 'payload', 'body', 'ent', 'md5(body)'))
    bodies = {}
    for f in files:
        raw = open(os.path.join(d, f), 'rb').read()
        o = outer(raw)
        p = raw[OUTER_HDR:]
        hs, fld = inner(p)
        body = p[hs:] if hs else b''
        bodies[f] = body
        print('%-50s %6s %9d %9d %7.3f  %s' % (
            f, hs if hs else '-', len(p), len(body),
            entropy(body) if body else entropy(p),
            hashlib.md5(body).hexdigest() if body else '-'))
        if fld:
            print('    idflags=%#010x sizeish=%d (body=%d, delta=%d) build=%s marker=%#04x' % (
                fld['idflags'], fld['sizeish'], len(body),
                fld['sizeish'] - len(body), fld['build_date'], fld['marker']))
        ver = '.'.join('%02d' % x for x in o['ver_b'][::-1])
        m = re.search(r'_v(\d+)\.(\d+)\.(\d+)\.(\d+)_', f)
        if m and ver != '.'.join('%02d' % int(g) for g in m.groups()):
            print('    !! outer version %s != filename' % ver)
        if o['sha'] != hashlib.sha256(p).digest():
            print('    !! outer sha256(payload) MISMATCH')

    print('\n== AES-ECB fingerprint (blocks aligned to body start) ==')
    for f, body in bodies.items():
        if not body:
            continue
        rep = repeated_blocks(body)
        if not rep:
            continue
        print('%s: %d repeated block values' % (f, len(rep)))
        for k, v in sorted(rep.items(), key=lambda kv: -len(kv[1]))[:4]:
            strides = sorted({v[i + 1] - v[i] for i in range(len(v) - 1)})
            print('    %s x%-4d first=%#x strides=%s%s' % (
                k.hex(), len(v), v[0], strides[:5],
                '...' if len(strides) > 5 else ''))

    print('\n== cross-image shared blocks (non-zero only within one module ID) ==')
    sets = {}
    for f, body in bodies.items():
        if not body:
            continue
        key = f.split('_')[1] + '|' + f.split('_')[2]
        sets[key] = set(body[i:i + 16] for i in range(0, len(body) // 16 * 16, 16))
    keys = sorted(sets)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            n = len(sets[a] & sets[b])
            if n:
                print('    %-28s %-28s %d' % (a, b, n))

    print('\n== ECB position-independence check (0400 v01 vs v02) ==')
    pair = [f for f in files
            if f.startswith('xw607_0400_v00.01') or f.startswith('xw607_0400_v00.02')]
    if len(pair) == 2:
        a, b = bodies[pair[0]], bodies[pair[1]]
        n = min(len(a), len(b)) // 16 * 16
        pos = sum(1 for i in range(0, n, 16) if a[i:i + 16] == b[i:i + 16])
        sa = set(a[i:i + 16] for i in range(0, len(a) // 16 * 16, 16))
        sb = set(b[i:i + 16] for i in range(0, len(b) // 16 * 16, 16))
        inter = sa & sb
        same = sum(1 for k in inter if a.find(k) == b.find(k))
        print('    common aligned blocks : %d' % (n // 16))
        print('    same-offset matches   : %d' % pos)
        print('    shared block values   : %d' % len(inter))
        print('    of which same offset  : %d   <- 0 proves a position-independent codebook' % same)

    print('\n== plaintext payloads (no MCU inner header) ==')
    for f in files:
        raw = open(os.path.join(d, f), 'rb').read()
        p = raw[OUTER_HDR:]
        hs, _ = inner(p)
        if hs:
            continue
        head = p[:16]
        kind = 'unknown'
        if p[:5] == b'dji_v':
            kind = 'ustar tar (dji_vision package)'
        elif p[:5] == b'cnn_m':
            kind = 'tar'
        elif raw[OUTER_HDR:OUTER_HDR + 5] == b'<?xml':
            kind = 'XML config'
        elif p[:4] == b'\x7fELF':
            kind = 'ELF'
        print('    %-50s %-34s %s' % (f, kind, head.hex()))


if __name__ == '__main__':
    main()
