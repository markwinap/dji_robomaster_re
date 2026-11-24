#!/usr/bin/env python3
"""Deflate-KPA sweep: the most promising boot-image lead.

stored KERN (0x2f44a8) is smaller than the live kernel (0x74d438), so the
pipeline is compress-then-encrypt. zlib-9 on the live kernel lands within 2% of
the stored size, so the compressor is deflate. This sweeps zlib settings to find
the exact compressed stream, then tests whether the white-box maps compressed
blocks to the stored ciphertext blocks (which would confirm both the compressor
and that this white-box is the boot body cipher).

    python3 tools/re_kpa.py [--out out] [--budget 1800]
"""
import argparse
import itertools
import json
import os
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import re_common as C                               # noqa: E402
import waes_emu as W                                # noqa: E402

NORMAL = 'firmware_dump/dump/normal.img'
KERNEL = 'firmware_dump/ram_plaintext/kernel_ram.bin'
KERN_OFF, KERN_SIZE = 0x58c60, 0x2f44a8


def deflate_variants(kr):
    """Yield (label, compressed_bytes) over a grid of zlib settings."""
    for level in (9, 8, 7, 6, 1):
        for wbits in (15, -15, 9, 11, 13, 31):
            for mem in (8, 9, 7):
                for strat in (zlib.Z_DEFAULT_STRATEGY, zlib.Z_FILTERED,
                              zlib.Z_HUFFMAN_ONLY, zlib.Z_RLE, zlib.Z_FIXED):
                    co = zlib.compressobj(level, zlib.DEFLATED, wbits, mem, strat)
                    out = co.compress(kr) + co.flush()
                    yield ('L%d_w%d_m%d_s%d' % (level, wbits, mem, strat), out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='out')
    ap.add_argument('--budget', type=int, default=1800)
    ap.add_argument('--normal', default=NORMAL)
    ap.add_argument('--kernel', default=KERNEL)
    ap.add_argument('--lib', default=W.LIB)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    img = open(a.normal, 'rb').read()
    C_ = img[KERN_OFF:KERN_OFF + KERN_SIZE]
    kr = open(a.kernel, 'rb').read()
    print('stored KERN %s  live kernel %s' % (hex(len(C_)), hex(len(kr))), flush=True)

    w = W.Waes(a.lib)
    t0 = time.time()
    best = []
    exact = []
    n = 0
    for label, comp in deflate_variants(kr):
        if time.time() - t0 > a.budget:
            print('budget spent after %d variants' % n, flush=True)
            break
        n += 1
        size_delta = len(comp) - KERN_SIZE
        # size-proximity is itself evidence the compressor/level is right
        rec = {'label': label, 'comp_len': hex(len(comp)),
               'delta': size_delta, 'head': comp[:16].hex()}
        # block test: WAES(compressed block) == stored block?
        p0 = comp[:16]
        ct0, _ = w.enc(p0)
        rec['waes_p0'] = ct0.hex()
        rec['stored0'] = C_[:16].hex()
        rec['block0_match'] = (ct0 == C_[:16])
        if abs(size_delta) <= 0x40:
            exact.append(rec)
        best.append((abs(size_delta), rec))
        if rec['block0_match']:
            print('*** BLOCK0 MATCH label=%s' % label, flush=True)
        if n % 100 == 0:
            print('  %d variants, closest delta=%d, %.0fs'
                  % (n, best[0][0], time.time() - t0), flush=True)

    best.sort(key=lambda x: x[0])
    json.dump({'variants': n, 'closest': [r for _, r in best[:20]],
               'exact_size': exact},
              open(os.path.join(a.out, 'kpa_deflate.json'), 'w'), indent=1)
    print('\n== closest size matches ==', flush=True)
    for d, r in best[:10]:
        print('  %-16s len=%s delta=%d block0=%s'
              % (r['label'], r['comp_len'], r['delta'], r['block0_match']), flush=True)
    print('\nvariants tried: %d   block0 matches: %d'
          % (n, sum(1 for _, r in best if r['block0_match'])), flush=True)
    if not any(r['block0_match'] for _, r in best):
        print('no deflate variant maps to the stored first block -> either the '
              'boot body uses a different white-box instance, or the live RAM '
              'kernel differs from the on-disk pre-compression plaintext.', flush=True)


if __name__ == '__main__':
    main()
