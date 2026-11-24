#!/usr/bin/env python3
"""Phase: white-box battery + body-key oracle (Route A sweep).

Loads the recovered white-box once, runs it over a large battery of inputs, and
tests every output (and simple transforms of it) as an AES-128-ECB key against
the encrypted module bodies. Also runs the forward test: does WAES(00*16) or
WAES(ff*16) equal a body's most-repeated block (i.e. is this white-box itself
the body cipher)?

It is time-boxed: it keeps drawing inputs until the budget is spent, logging
progress so a later reader can see coverage.

    python3 tools/re_waes.py [--out out] [--budget 3600] [--images module_firmware]
"""
import argparse
import hashlib
import itertools
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from Crypto.Cipher import AES                       # noqa: E402
import re_common as C                               # noqa: E402
import waes_emu as W                                # noqa: E402


def transforms(k16):
    """Candidate AES keys derived from one 16-byte white-box output."""
    yield 'raw', k16
    yield 'rev', k16[::-1]
    yield 'swap8', k16[8:16] + k16[0:8]
    yield 'sha256', hashlib.sha256(k16).digest()[:16]
    yield 'md5', hashlib.md5(k16).digest()


def input_battery(images):
    """Yield (label, 16-byte input) pairs to feed the white-box.

    Mixes fixed probes, the per-image key identifiers, and a counter space so
    the sweep is reproducible and covers the documented candidates first.
    """
    fixed = [(b'\x00' * 16, 'zero'), (b'\xff' * 16, 'ff'),
             (bytes(range(16)), 'range'), (b'\x00' * 15 + b'\x01', 'one')]
    for inp, lab in fixed:
        yield lab, inp
    for im in images:
        yield 'keyhash:' + im['name'], im['keyhash']
    # counter space: low byte then low two bytes walking
    for n in itertools.count():
        yield 'ctr:%d' % n, n.to_bytes(16, 'little')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='out')
    ap.add_argument('--budget', type=int, default=3600)
    ap.add_argument('--images', default='module_firmware')
    ap.add_argument('--lib', default=W.LIB)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    images = C.load_images(os.path.join(a.images, '**', '*.pro.fw.sig'))
    print('images with located bodies: %d' % len(images), flush=True)
    for im in images[:6]:
        print('  %-58s body=%s size=%s keyhash=%s'
              % (im['name'][:58], hex(im['body']), hex(im['bsize']),
                 im['keyhash'].hex()), flush=True)

    # Precompute each image's most-repeated body block for the forward test.
    for im in images:
        im['top'] = C.top_blocks(im['data'], im['body'], im['bsize'], n=4)

    print('\nbaseline oracle floor (random keys):', flush=True)
    print('  ', C.baseline(images, trials=30), flush=True)

    w = W.Waes(a.lib)
    t0 = time.time()
    results = []
    hits = []
    n = 0
    for label, inp in input_battery(images):
        if time.time() - t0 > a.budget:
            print('budget spent after %d inputs' % n, flush=True)
            break
        ct, fault = w.enc(inp)
        n += 1
        rec = {'label': label, 'in': inp.hex(), 'out': ct.hex(),
               'fault': str(fault) if fault else None}
        # forward: is the white-box itself the body cipher?
        for im in images:
            for blk, cnt, _ in im['top']:
                if ct == blk:
                    rec['forward_hit'] = (im['name'], cnt)
                    hits.append(('forward', label, im['name'], cnt))
        # reverse: white-box output as an AES-ECB key
        for vn, key in transforms(ct):
            h = C.key_hits(key, images)
            if h:
                rec.setdefault('key_hits', []).append([vn] + h)
                for nm, sc in h:
                    hits.append(('key:' + vn, label, nm, sc))
        results.append(rec)
        if n % 200 == 0:
            print('  %d inputs, %d hits, %.0fs'
                  % (n, len(hits), time.time() - t0), flush=True)
        if n >= 20000:
            print('cap reached (%d inputs)' % n, flush=True)
            break

    json.dump({'inputs': n, 'hits': hits, 'results': results[:5000]},
              open(os.path.join(a.out, 'waes_battery.json'), 'w'), indent=1)
    print('\n== summary ==', flush=True)
    print('inputs run: %d   hits: %d   elapsed %.0fs'
          % (n, len(hits), time.time() - t0), flush=True)
    for h in hits[:50]:
        print('  ', h, flush=True)
    if not hits:
        print('no body-key hit from the white-box battery (expected if the S1 '
              'white-box is not the module body cipher).', flush=True)


if __name__ == '__main__':
    main()
