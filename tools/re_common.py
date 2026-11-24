#!/usr/bin/env python3
"""Shared helpers for the RoboMaster body-cipher key search.

Provides: signed-image parsing, an encrypted-body locator, and the scoring
oracle that decides whether a candidate 16-byte key actually decrypts a body.

The oracle does not assume a specific padding byte. It scores three independent
signals that any real MCU image would show:
  * long runs of an identical byte (erased flash / zero fill),
  * a plausible ARM Cortex-M vector table at offset 0,
  * printable-string density.
"""
import glob
import math
import os
import struct
from collections import Counter

from Crypto.Cipher import AES


def entropy(b):
    if not b:
        return 0.0
    c = Counter(b)
    return -sum((v / len(b)) * math.log2(v / len(b)) for v in c.values())


def find_body(d, thresh=7.4, chunk=0x1000):
    """Offset and length of the longest run of high-entropy 4 KiB blocks."""
    n = len(d) // chunk
    best_start, best_len, cur_start, cur_len = 0, 0, None, 0
    for i in range(n):
        e = entropy(d[i * chunk:(i + 1) * chunk])
        if e >= thresh:
            if cur_start is None:
                cur_start = i
            cur_len += 1
            if cur_len > best_len:
                best_start, best_len = cur_start, cur_len
        else:
            cur_start, cur_len = None, 0
    return best_start * chunk, best_len * chunk


def tag_of(d):
    return d[0x28:0x30].split(b'\0')[0].decode('latin1')


def keyhash_of(d):
    return d[0x30:0x40]


def name_of(d):
    return d[0x40:0x60].split(b'\0')[0].decode('latin1')


def load_images(pattern='module_firmware/**/*.pro.fw.sig', max_size=8_000_000):
    """Encrypted module images, deduplicated by filename, with bodies located."""
    out, seen = [], set()
    for f in sorted(glob.glob(pattern, recursive=True)):
        b = os.path.basename(f)
        if b in seen or os.path.getsize(f) > max_size:
            continue
        seen.add(b)
        d = open(f, 'rb').read()
        off, size = find_body(d)
        if size < 0x4000:
            continue
        out.append({'path': f, 'name': b, 'data': d, 'tag': tag_of(d),
                    'keyhash': keyhash_of(d), 'body': off, 'bsize': size})
    return out


def top_blocks(d, off, size, n=6):
    """Most repeated aligned 16-byte blocks inside the body."""
    c, pos = Counter(), {}
    end = min(len(d), off + size)
    p = off
    while p + 16 <= end:
        b = d[p:p + 16]
        c[b] += 1
        pos.setdefault(b, p)
        p += 16
    return [(blk, cnt, pos[blk]) for blk, cnt in c.most_common(n)]


def max_run(b):
    """Longest run of a single repeated byte value."""
    best = cur = 1
    for i in range(1, len(b)):
        cur = cur + 1 if b[i] == b[i - 1] else 1
        if cur > best:
            best = cur
    return best


def vector_table(pt):
    """Plausible ARM Cortex-M vector table: SP first, thumb reset handler."""
    if len(pt) < 16:
        return False
    sp, reset = struct.unpack_from('<II', pt, 0)
    sp_ok = (0x2000_0000 <= sp <= 0x2010_0000) or (0x0800_0000 <= sp <= 0x0820_0000) \
        or (0x3000_0000 <= sp <= 0x3010_0000) or (0x0000_0100 <= sp <= 0x0010_0000)
    return sp_ok and bool(reset & 1) and 0x0800_0000 <= (reset & ~1) <= 0x0820_0000 \
        or (sp_ok and bool(reset & 1) and reset < 0x0020_0000)


def printable_ratio(b):
    if not b:
        return 0.0
    return sum(1 for x in b if 0x20 <= x < 0x7F or x in (9, 10, 13)) / len(b)


def score_pt(pt):
    """Score a decrypted sample. Higher is more likely to be real plaintext."""
    return {'run': max_run(pt), 'zeros': pt.count(0), 'ffs': pt.count(0xFF),
            'print': round(printable_ratio(pt), 3),
            'vec': vector_table(pt), 'ent': round(entropy(pt), 3)}


def key_hits(key, images, sample=0x2000):
    """Test one candidate AES-128 key against every image body.

    Returns the list of (image, score) pairs that look like plaintext."""
    hits = []
    try:
        ecb = AES.new(key, AES.MODE_ECB)
    except ValueError:
        return hits
    for im in images:
        d, off = im['data'], im['body']
        blk = d[off:off + (sample & ~15)]
        if len(blk) < 256:
            continue
        pt = ecb.decrypt(blk)
        s = score_pt(pt)
        if s['run'] >= 96 or s['vec'] or (s['print'] > 0.80 and s['ent'] < 5.0):
            hits.append((im['name'], s))
    return hits


def baseline(images, sample=0x2000, trials=40):
    """What the oracle scores for random keys: the false-positive floor."""
    import random
    runs = []
    for _ in range(trials):
        k = bytes(random.getrandbits(8) for _ in range(16))
        ecb = AES.new(k, AES.MODE_ECB)
        for im in images:
            blk = im['data'][im['body']:im['body'] + (sample & ~15)]
            if len(blk) >= 256:
                runs.append(max_run(ecb.decrypt(blk)))
    runs.sort()
    return {'min': runs[0], 'median': runs[len(runs) // 2], 'max': runs[-1],
            'p99': runs[int(len(runs) * 0.99)]} if runs else {}
