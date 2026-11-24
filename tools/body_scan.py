#!/usr/bin/env python3
"""Locate the encrypted body of a `*.pro.fw.sig` and profile its block repetition.

The container has a signature/header region, then a zero-filled gap, then the
encrypted body. Naive aligned-block statistics pick up the zero gap, so this
first maps 4 KiB-block entropy to find the real body, then measures repetition
inside it. Repetition is what proves the position-independent block codebook.

    python3 tools/body_scan.py [FILE ...] [--dir module_firmware] [--json out.json]
"""
import argparse
import collections
import glob
import json
import math
import os
import struct
import sys
from collections import Counter


def entropy(b):
    if not b:
        return 0.0
    c = Counter(b)
    return -sum((v / len(b)) * math.log2(v / len(b)) for v in c.values())


def find_body(d, thresh=7.4, chunk=0x1000):
    """First offset where a long run of high-entropy 4 KiB blocks begins."""
    n = len(d) // chunk
    ent = [entropy(d[i * chunk:(i + 1) * chunk]) for i in range(n)]
    best_start, best_len, cur_start, cur_len = 0, 0, None, 0
    for i, e in enumerate(ent):
        if e >= thresh:
            if cur_start is None:
                cur_start = i
            cur_len += 1
            if cur_len > best_len:
                best_start, best_len = cur_start, cur_len
        else:
            cur_start, cur_len = None, 0
    return best_start * chunk, best_len * chunk, ent


def tag_of(d):
    return d[0x28:0x30].decode('latin1').strip('\0')


def keyhash_of(d):
    return d[0x30:0x40].hex()


def repetition(d, off, size, align=16):
    """Aligned-block repetition inside [off, off+size)."""
    c = collections.Counter()
    pos = collections.defaultdict(list)
    end = min(len(d), off + size)
    for p in range(off, end - align, align):
        b = d[p:p + align]
        c[b] += 1
        pos[b].append(p)
    top = c.most_common(8)
    out = []
    for blk, n in top:
        p = pos[blk]
        stride = 0
        if n > 1:
            d_ = Counter(p[i + 1] - p[i] for i in range(len(p) - 1))
            stride = d_.most_common(1)[0][0]
        out.append({'block': blk.hex(), 'count': n, 'stride': stride,
                    'first': p[0], 'consecutive': _max_run(p)})
    return {'unique': len(c), 'total': sum(c.values()), 'top': out}


def _max_run(positions):
    if not positions:
        return 0
    best = cur = 1
    for i in range(1, len(positions)):
        cur = cur + 1 if positions[i] == positions[i - 1] + 16 else 1
        best = max(best, cur)
    return best


def analyse(path):
    d = open(path, 'rb').read()
    off, size, _ = find_body(d)
    r = {'file': path, 'size': len(d), 'tag': tag_of(d), 'keyhash': keyhash_of(d),
         'body_off': off, 'body_size': size, 'body_entropy': round(entropy(d[off:off + size]), 4)}
    r['align16'] = repetition(d, off, size, 16)
    r['align256'] = repetition(d, off, size, 256)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='*')
    ap.add_argument('--dir', default='module_firmware')
    ap.add_argument('--json', help='write full results to this file')
    a = ap.parse_args()
    files = a.files or sorted(glob.glob(os.path.join(a.dir, '**', '*.pro.fw.sig'),
                                        recursive=True))
    seen, picked = set(), []
    for f in files:
        b = os.path.basename(f)
        if b in seen:
            continue
        seen.add(b)
        picked.append(f)
    results = []
    print('%-62s %-9s %-33s %-9s %-9s %8s %8s' %
          ('file', 'tag', 'keyhash', 'body_off', 'body_size', 'uniq/blk', 'top×'))
    for f in picked:
        r = analyse(f)
        results.append(r)
        top = r['align16']['top'][0] if r['align16']['top'] else None
        print('%-62s %-9s %-33s %-9s %-9s %8s %8s' % (
            os.path.basename(f)[:62], r['tag'], r['keyhash'],
            hex(r['body_off']), hex(r['body_size']),
            '%d/%d' % (r['align16']['unique'], r['align16']['total']),
            '%d (run %d, stride %#x)' % (top['count'], top['consecutive'], top['stride'])
            if top else '-'))
    if a.json:
        json.dump(results, open(a.json, 'w'), indent=1)
        print('\nwrote %s' % a.json)


if __name__ == '__main__':
    main()
