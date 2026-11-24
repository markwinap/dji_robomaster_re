#!/usr/bin/env python3
"""Body-cipher oracle for the DJI RoboMaster signed images.

Two independent tests, both driven by the recovered white-box:

  forward  WAES(00*16) / WAES(ff*16) == the image's repeated ciphertext block?
           (true if the white-box *is* the body cipher)
  reverse  treat the WAES output as an AES-128-ECB key and decrypt the repeated
           block; a hit yields a boring plaintext run (00*16 / ff*16 / ...)

It also reports each image's own repeated-block statistics so the test targets
are derived from the files, not from stale notes.

    python3 tools/waes_run.py [--dir module_firmware] [--quick]
"""
import argparse
import collections
import glob
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from Crypto.Cipher import AES                       # noqa: E402
import waes_emu as W                                # noqa: E402

BODY_CANDIDATES = (0x1c0, 0x1e0, 0x200, 0x180, 0x140, 0x100, 0xc0, 0x240, 0x280)


def boring(pt):
    """Plaintext that a padded/erased MCU image would produce."""
    if len(pt) != 16:
        return False
    if len(set(pt)) == 1:
        return True
    if pt == bytes(range(16)) or pt == bytes(range(15, -1, -1)):
        return True
    q = pt[:4]
    return q * 4 == pt and len(set(q)) < 4


def block_stats(blob, off, limit=0x400000):
    """Most common 16-byte aligned blocks in the body at `off`."""
    end = min(len(blob), off + limit)
    c = collections.Counter()
    pos = collections.defaultdict(list)
    for p in range(off, end - 16, 16):
        b = blob[p:p + 16]
        c[b] += 1
        pos[b].append(p)
    return c, pos


def pick_body(blob):
    """Choose the body offset whose aligned blocks show the most repetition."""
    best = None
    for off in BODY_CANDIDATES:
        if off >= len(blob):
            continue
        c, pos = block_stats(blob, off)
        if not c:
            continue
        blk, n = c.most_common(1)[0]
        stride = 16
        if len(pos[blk]) > 1:
            d = [pos[blk][i + 1] - pos[blk][i] for i in range(len(pos[blk]) - 1)]
            stride = collections.Counter(d).most_common(1)[0][0]
        score = n
        if best is None or score > best[2]:
            best = (off, blk, n, stride, c, pos)
    return best


def key_hash(blob):
    """The container outer-header +0x30 16-byte key identifier."""
    return blob[0x30:0x40]


def inner_blobs(blob):
    """16-byte blobs from the inner header region (per-family key material)."""
    return [blob[p:p + 16] for p in range(0x40, min(len(blob), 0x1c0) - 16, 16)]


def variants(k16):
    """Candidate AES keys derivable from a 16-byte WAES output."""
    yield 'raw', k16
    yield 'rev', k16[::-1]
    yield 'sha256[:16]', hashlib.sha256(k16).digest()[:16]
    yield 'swap8', k16[8:16] + k16[0:8]


def try_key(key, ct):
    pt = AES.new(key, AES.MODE_ECB).decrypt(ct)
    return pt if boring(pt) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='module_firmware')
    ap.add_argument('--quick', action='store_true', help='one image per module id')
    ap.add_argument('--lib', default=W.LIB)
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(a.dir, '**', '*.pro.fw.sig'), recursive=True))
    seen = set()
    picked = []
    for f in files:
        mid = os.path.basename(f).split('_')[1] if len(os.path.basename(f).split('_')) > 1 else '?'
        if a.quick and mid in seen:
            continue
        seen.add(mid)
        picked.append(f)

    print('== white-box sanity ==')
    waes0 = W.waes_paek(b'\x00' * 16, path=a.lib)[0]
    waesf = W.waes_paek(b'\xff' * 16, path=a.lib)[0]
    print('WAES(00*16) = %s' % waes0.hex())
    print('WAES(ff*16) = %s' % waesf.hex())

    print('\n== per-image repeated blocks ==')
    hits = []
    for f in picked:
        blob = open(f, 'rb').read()
        r = pick_body(blob)
        if not r:
            print('%-60s  (no body)' % os.path.basename(f))
            continue
        off, blk, n, stride, c, pos = r
        print('%-62s body=%-5s top=%s x%-4d stride=%#x'
              % (os.path.basename(f)[:62], hex(off), blk.hex(), n, stride))
        # forward test: is the white-box itself the body cipher?
        for name, w in (('00*16', waes0), ('ff*16', waesf)):
            if w == blk:
                print('   *** FORWARD HIT: WAES(%s) == repeated block' % name)
                hits.append((f, 'forward:' + name, blk))
        # reverse test: WAES output as an AES-ECB key
        for iname, inp in (('00*16', b'\x00' * 16), ('ff*16', b'\xff' * 16),
                           ('keyhash', key_hash(blob))):
            out = W.waes_paek(inp, path=a.lib)[0]
            for vname, key in variants(out):
                pt = try_key(key, blk)
                if pt:
                    print('   *** REVERSE HIT: WAES(%s) %s = key -> pt=%s'
                          % (iname, vname, pt.hex()))
                    hits.append((f, 'reverse:%s/%s' % (iname, vname), blk))
    print('\n== summary ==')
    print('images tested: %d   hits: %d' % (len(picked), len(hits)))
    for h in hits:
        print('  %s  %s' % (os.path.basename(h[0]), h[1]))


if __name__ == '__main__':
    main()
