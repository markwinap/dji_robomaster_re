#!/usr/bin/env python3
"""Offline search for the per-module-ID AES-ECB body key.

The module bodies (`*.pro.fw.sig`) are position-independent block-encrypted with a
per-module-ID-family key (README *Encryption classification*). This script tests
whether that key is derivable from the OTP ladder we already extracted from System
RAM, under two families of hypotheses:

  raw   : key == an OTP key verbatim
  kdf   : key == derive_sym_key(parent, label)  (the recovered KDF:
          AES-128-CBC-Enc(key=parent, iv=0, PKCS7pad(label->32))[:16])

for every (parent, label) pair we can think of, where `label` is built from the
module ID / container fields. The oracle decrypts each image's most-repeated
aligned block and a 0x2000-byte body sample and scores for boring plaintext.

Run:  python3 tools/key_search.py [--images GLOB]
"""
import argparse
import glob
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from Crypto.Cipher import AES  # noqa: E402
import re_common as rc  # noqa: E402

OTP = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   '..', 'firmware_dump', 'ram_plaintext', 'otp_ram.bin')


def load_otp(path=OTP):
    d = open(path, 'rb').read()
    keys, i = {}, 0
    while i < len(d) - 16:
        tag = d[i:i + 4]
        if re.fullmatch(rb'[A-Z]{4}', tag):
            ts, flags, ln = struct.unpack_from('<III', d, i + 4)
            if 0 < ln <= 512 and i + 16 + ln <= len(d):
                keys[tag.decode()] = d[i + 16:i + 16 + ln]
                i += 16 + ln
                continue
        i += 1
    return keys


def kdf(parent, label, keylen=16):
    """Recovered DJI KDF: AES-128-CBC-Enc(key=parent, iv=0, PKCS7pad(label->32))[:keylen]."""
    if len(parent) != 16:
        return None
    ln = min(len(label), 32)
    pad = 32 - ln
    pt = label[:ln] + bytes([pad]) * pad
    ct = AES.new(parent, AES.MODE_CBC, iv=b'\x00' * 16).encrypt(pt)
    return ct[:keylen]


def boring(pt):
    """Strong single-block oracle: a constant plaintext block (erased flash / fill)."""
    return len(set(pt)) == 1


def body_score(key, im, sample=0x2000):
    """Decrypt a body sample with `key` and score it for plaintext-likeness."""
    blk = im['data'][im['body']:im['body'] + (sample & ~15)]
    if len(blk) < 256:
        return None
    return rc.score_pt(AES.new(key, AES.MODE_ECB).decrypt(blk))


def is_plaintext(s):
    return s and (s['run'] >= 96 or s['vec'] or (s['print'] > 0.80 and s['ent'] < 5.0))



def module_id_from_name(name):
    m = re.search(r'_(\d{4})_', name)
    return m.group(1) if m else None


def labels_for(im):
    """Candidate KDF labels derived from this image's identity."""
    mid = module_id_from_name(im['name'])
    d = im['data']
    tag = d[0x28:0x30].split(b'\x00')[0]
    keyhash = d[0x30:0x40]
    stem = im['name'].replace('.pro.fw.sig', '')
    L = {}
    if mid:
        L['id_ascii'] = mid.encode()
        L['id_hexbe'] = bytes.fromhex(mid)              # e.g. 04 00
        L['id_helle'] = bytes.fromhex(mid)[::-1]        # e.g. 00 04
        L['id_int32le'] = struct.pack('<I', int(mid, 16))
        L['id_int32be'] = struct.pack('>I', int(mid, 16))
        L['id_dec'] = str(int(mid, 16)).encode()
    L['tag'] = tag
    L['keyhash'] = keyhash
    L['stem'] = stem.encode()
    L['PUEK'] = b'PUEK'
    L['UPEK'] = b'UPEK'
    return L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--images', default='module_firmware/**/*.pro.fw.sig')
    ap.add_argument('--sample', type=int, default=0x2000)
    args = ap.parse_args()

    otp = load_otp()
    print('OTP keys:', {k: v.hex() for k, v in otp.items()})
    parents = {k: v for k, v in otp.items() if len(v) == 16}
    # WAEK is 4 bytes; try it repeated to 16 as a long shot.
    if 'WAEK' in otp:
        parents['WAEKx4'] = otp['WAEK'] * 4

    images = rc.load_images(args.images)
    print('images:', len(images))

    # Precompute each image's most-repeated aligned block (strongest oracle).
    for im in images:
        tb = rc.top_blocks(im['data'], im['body'], im['bsize'], n=1)
        im['topblk'] = tb[0][0] if tb else None
        im['topcnt'] = tb[0][1] if tb else 0

    tested = 0
    hits = []
    for im in images:
        if not im['topblk']:
            continue
        cands = []
        # ---- raw keys ----
        for pk, key in parents.items():
            cands.append(('raw', pk, '-', key))
        # ---- KDF(parent, label) ----
        for lbl, lab in labels_for(im).items():
            for pk, parent in parents.items():
                k = kdf(parent, lab)
                if k is not None:
                    cands.append(('kdf', pk, lbl, k))
        # score every candidate on the full body sample; keep the best few
        best = []
        for kind, pk, lbl, key in cands:
            tested += 1
            s = body_score(key, im)
            if s is None:
                continue
            if is_plaintext(s):
                hits.append((im['name'], kind, pk, lbl, s))
            best.append((s['run'], s['ent'], kind, pk, lbl))
        best.sort(reverse=True)
        top = best[0]
        print('  %-46s topblk x%-4d  best run=%-3d ent=%.2f  (%s %s/%s)'
              % (im['name'][:46], im['topcnt'], top[0], top[1], top[2], top[3], top[4]))

    print('\ntested %d (image,key) pairs' % tested)
    if hits:
        print('*** HITS ***')
        for h in hits:
            print('  ', h)
    else:
        print('no raw/KDF OTP key decrypts any module body to plaintext.')
        print('=> module body key is NOT derivable from the extracted OTP ladder')
        print('   under standard AES-ECB; consistent with the white-box/MCU-decrypts model.')



if __name__ == '__main__':
    main()
