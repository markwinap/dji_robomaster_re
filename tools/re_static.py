#!/usr/bin/env python3
"""Phase 1: static recon of the S1 security binaries + boot-image KPA attempt.

Answers two questions offline:
  1. Does any S1-side binary contain a real AES *decrypt* path or a module body
     key, or only the white-box encrypt? (i.e. is the module key MCU-side?)
  2. Can a byte-exact ciphertext/plaintext pair be recovered for the boot
     images, which would turn the key search into an exact verifier?

    python3 tools/re_static.py [--out out]
"""
import glob
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import re_common as C                                   # noqa: E402
from waes_emu import So                                 # noqa: E402

def _gf_mul(a, b):
    """Multiply two bytes in GF(2^8) with the AES polynomial x^8+x^4+x^3+x+1."""
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        b >>= 1
        a <<= 1
        if a & 0x100:
            a ^= 0x11B
    return r & 0xFF


def _gf_inv_table():
    """GF(2^8) multiplicative inverses, used to derive the AES S-box exactly."""
    inv = [0] * 256
    for a in range(1, 256):
        # a^(254) = a^-1 by Fermat in GF(2^8)
        r = a
        for _ in range(6):          # square 6 times => a^64 ... build a^254
            r = _gf_mul(r, r)
            r = _gf_mul(r, a)
        r = _gf_mul(r, r)
        inv[a] = r
    return inv


def _sbox():
    inv = _gf_inv_table()
    s = []
    for a in range(256):
        b = inv[a]
        out = b
        for k in (1, 2, 3, 4):
            out ^= ((b << k) | (b >> (8 - k))) & 0xFF
        s.append((out ^ 0x63) & 0xFF)
    return bytes(s)


AES_SBOX = _sbox()
AES_INV_SBOX = bytes(AES_SBOX.index(i) for i in range(256))


def find_all(hay, needle):
    out, i = [], 0
    while True:
        j = hay.find(needle, i)
        if j < 0:
            return out
        out.append(j)
        i = j + 1


def aes_artefacts(d):
    """Locate standard AES constants; their presence/absence is diagnostic."""
    r = {}
    r['sbox'] = find_all(d, AES_SBOX[:24])
    r['inv_sbox'] = find_all(d, AES_INV_SBOX[:24])
    # T0[0] = 0xc66363a5 little-endian, the classic encryption T-table marker
    r['t0_enc'] = find_all(d, bytes([0xa5, 0x63, 0x63, 0xc6]))
    r['t0_dec'] = find_all(d, bytes([0x51, 0xf3, 0x7a, 0x52]))
    r['te_mix'] = find_all(d, b'\x02\x03\x01\x01' * 2)
    r['td_mix'] = find_all(d, b'\x0e\x09\x0d\x0b' * 2)
    return {k: [hex(x) for x in v] for k, v in r.items()}


def elf_recon(path):
    so = So(path)
    d = so.d
    imports = sorted({so.sym_name(i >> 8)
                      for s in so.sh if s[1] in (9, 23)
                      for i in (struct.unpack_from('<2I', d, s[4] + k * (s[9] or 8))[1]
                                for k in range(s[5] // (s[9] or 8)))
                      if i >> 8})
    exports = []
    for s in so.sh:
        if s[1] == 11:
            for k in range(s[5] // 16):
                nm, val, size, info, other, shndx = struct.unpack_from(
                    '<IIIHBB', d, s[4] + k * 16)
                if shndx and (info >> 4) == 1:      # STB_GLOBAL
                    exports.append({'name': so.sym_name(k), 'val': hex(val),
                                    'size': size, 'type': info & 0xf})
    return {'file': path, 'size': len(d), 'shnum_real': len(so.sh),
            'shnum_claimed': so.shnum, 'phnum_real': len(so.ph),
            'phnum_claimed': so.phnum,
            'sections': [{'name': so.names[s], 'type': s[1], 'addr': hex(s[3]),
                          'off': hex(s[4]), 'size': hex(s[5])} for s in so.sh],
            'imports': imports, 'exports': exports,
            'aes': aes_artefacts(d),
            'crypto_names': sorted({e['name'] for e in exports
                                    if re.search(r'aes|waes|crypt|key|cipher|paek|upek|param',
                                                 e['name'], re.I)}),
            'strings': sorted({s.decode() for s in re.findall(rb'[ -~]{6,}', d)})[:400]}


def imgh_segments(path):
    """Parse an `IM*H` boot container's segment table (stride 0x20 from 0xc0)."""
    d = open(path, 'rb').read()
    segs = []
    for p in range(0xc0, min(len(d), 0x400) - 20, 0x20):
        tag = d[p:p + 4]
        if tag in (b'KERN', b'LRFS', b'TZOS', b'INIT', b'RAMD', b'ROOT'):
            foff, fsz, lsz, load = struct.unpack_from('<4I', d, p + 4)
            segs.append({'tag': tag.decode(), 'file_off': hex(foff),
                         'file_size': hex(fsz), 'load': hex(load),
                         'live_size': hex(lsz), 'tag_off': hex(p)})
    return d, segs


def kpa_attempt(path, kernel_ram, out_dir):
    """Test whether the stored KERN segment is encrypted or merely compressed.

    If the stored segment decompresses to the live kernel dumped from RAM, the
    boot body is NOT body-encrypted (compression only) and an exact ct/pt pair
    is available for free. If it does not, the body is encrypted and we have no
    plaintext source -> the KPA is blocked, as documented.
    """
    d, segs = imgh_segments(path)
    kern = next((s for s in segs if s['tag'] == 'KERN'), None)
    res = {'segments': segs, 'decompress': {}, 'notes': []}
    if not kern:
        res['notes'].append('no KERN segment found')
        return res
    off, size = int(kern['file_off'], 16), int(kern['file_size'], 16)
    blob = d[off:off + size]
    res['stored_off'] = kern['file_off']
    res['stored_len'] = hex(len(blob))
    res['stored_entropy'] = round(C.entropy(blob), 4)
    res['stored_head'] = blob[:32].hex()

    kr = b''
    if os.path.exists(kernel_ram):
        kr = open(kernel_ram, 'rb').read()
        res['kernel_ram_len'] = hex(len(kr))
        res['kernel_head'] = kr[:32].hex()
        res['kernel_entropy'] = round(C.entropy(kr[:min(len(kr), len(blob))]), 4)
    else:
        res['notes'].append('kernel_ram.bin not present')

    # Try every common kernel compression on the stored segment.
    import bz2
    import lzma
    import zlib
    dec = {'zlib': lambda b: zlib.decompress(b),
           'zlib-raw': lambda b: zlib.decompressobj(-15).decompress(b),
           'zlib-gzip': lambda b: zlib.decompress(b, 31),
           'bz2': bz2.decompress, 'lzma': lzma.decompress,
           'xz': lambda b: lzma.decompress(b, lzma.FORMAT_XZ)}
    for name, fn in dec.items():
        try:
            out = fn(blob)
            ok = bool(kr) and out[:64] == kr[:64]
            res['decompress'][name] = {'ok': True, 'out_len': hex(len(out)),
                                       'matches_live': ok,
                                       'out_head': out[:32].hex()}
            if ok:
                res['notes'].append('*** stored KERN decompresses (%s) to the live '
                                    'kernel: boot body is NOT encrypted' % name)
        except Exception:
            res['decompress'][name] = {'ok': False}
    if not any(v.get('ok') for v in res['decompress'].values()):
        res['notes'].append('stored KERN matches no standard codec -> body is '
                            'encrypted (or a nonstandard codec). Exact ct/pt pair '
                            'NOT available; KPA blocked as documented.')
    if kr and len(blob) != len(kr):
        res['notes'].append('stored %s vs live %s: sizes differ, stored is '
                            'transformed (enc and/or compression)'
                            % (hex(len(blob)), hex(len(kr))))
    return res


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='out')
    ap.add_argument('--sec', default='tools/sec')
    ap.add_argument('--normal', default='firmware_dump/dump/normal.img')
    ap.add_argument('--kernel', default='firmware_dump/ram_plaintext/kernel_ram.bin')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    print('== phase static: ELF recon ==', flush=True)
    recon = {}
    for f in sorted(glob.glob(os.path.join(a.sec, '*'))) + ['tools/dji_verify']:
        if not os.path.isfile(f):
            continue
        try:
            recon[os.path.basename(f)] = elf_recon(f)
            r = recon[os.path.basename(f)]
            print('%-22s size=%-8d shnum=%-3d(claim %d) imports=%-4d exports=%-4d '
                  'sbox=%d inv=%d Tenc=%d Tdec=%d'
                  % (os.path.basename(f), r['size'], r['shnum_real'],
                     r['shnum_claimed'], len(r['imports']), len(r['exports']),
                     len(r['aes']['sbox']), len(r['aes']['inv_sbox']),
                     len(r['aes']['t0_enc']), len(r['aes']['t0_dec'])), flush=True)
        except Exception as e:
            print('%-22s FAILED %s' % (os.path.basename(f), e), flush=True)
    json.dump(recon, open(os.path.join(a.out, 'static_recon.json'), 'w'), indent=1)

    print('\n== crypto-related exports ==', flush=True)
    for k, v in recon.items():
        if v.get('crypto_names'):
            print('%s:' % k)
            for n in v['crypto_names']:
                print('   ', n)

    print('\n== phase kpa: boot-image ct/pt pair ==', flush=True)
    if os.path.exists(a.normal):
        k = kpa_attempt(a.normal, a.kernel, a.out)
        json.dump(k, open(os.path.join(a.out, 'kpa.json'), 'w'), indent=1)
        for s in k['segments']:
            print('  %-5s file=%-10s size=%-10s live=%-10s load=%s'
                  % (s['tag'], s['file_off'], s['file_size'], s['live_size'], s['load']))
        print('  decompress:', {n: v.get('ok') for n, v in k['decompress'].items()})
        for n in k['notes']:
            print('  note:', n)
    else:
        print('  %s not present' % a.normal)
    print('\nstatic phase complete', flush=True)


if __name__ == '__main__':
    main()
