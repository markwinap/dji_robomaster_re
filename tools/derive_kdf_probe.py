#!/usr/bin/env python3
"""derive_kdf_probe.py - identify DJI's `dji_derivekey` KDF by using the tool as an oracle.

`dji_derivekey` refuses to print a derived key ("ERROR: must input check key for
device") but it *does* tell us whether a candidate matches:

    -P <parenthex> -d <param> -c <candidate>   ->  "invalid input key" (rc 253) on mismatch

so we can generate candidate derivations offline and ask the device to confirm one.
Everything on the device is read-only: the tool only derives and compares.

Usage:
    tools/derive_kdf_probe.py gen  [PARENT_HEX] [PARAM]     # print candidate list
    tools/derive_kdf_probe.py run  [PARENT_HEX] [PARAM]     # query the device (tools/rmsh)
    tools/derive_kdf_probe.py show <file>                   # show candidates from a saved list

The candidate space covers the two code paths the binary's own error strings
announce (`digest` + `aes_cbc_encrypt`, plus `aes_ctr`) and the obvious
hash-based KDFs, with/without the board/chip ids mixed in.
"""

import hashlib
import hmac
import itertools
import os
import subprocess
import sys

from Crypto.Cipher import AES

BOARD_SN = "159CG9B00504BN"
CHIP_SN = "52bc7d40"
DEFAULT_PARENT = "00112233445566778899aabbccddeeff"
DEFAULT_PARAM = "test"


def pkcs7(b, bs=16):
    n = bs - len(b) % bs
    return b + bytes([n]) * n


def zero16(b):
    b = b[:16]
    return b + bytes(16 - len(b))


def hashes(data):
    """all digest variants we are willing to use for a param/intermediate"""
    out = {}
    out["none"] = data
    out["md5"] = hashlib.md5(data).digest()
    out["sha1"] = hashlib.sha1(data).digest()
    out["sha256"] = hashlib.sha256(data).digest()
    out["sha512"] = hashlib.sha512(data).digest()
    return out


def aes_modes(key, data, iv=b"\x00" * 16):
    """encrypt `data` with `key` in every mode the tool might use; returns dict"""
    out = {}
    try:
        out["cbc"] = AES.new(key, AES.MODE_CBC, iv).encrypt(data)
    except ValueError:
        pass
    try:
        out["ecb"] = AES.new(key, AES.MODE_ECB).encrypt(data)
    except ValueError:
        pass
    try:
        out["ctr0"] = AES.new(key, AES.MODE_CTR, initial_value=b"\x00" * 16, nonce=b"").encrypt(data)
    except (ValueError, TypeError):
        pass
    try:
        out["cfb"] = AES.new(key, AES.MODE_CFB, iv, segment_size=128).encrypt(data)
    except (ValueError, TypeError):
        pass
    try:
        out["ofb"] = AES.new(key, AES.MODE_OFB, iv).encrypt(data)
    except (ValueError, TypeError):
        return out
    return out


def candidates(parent_hex, param, extra_strings=()):
    P = bytes.fromhex(parent_hex)
    variants = {}

    # param encodings actually accepted by -d/-s/-H
    praw = param.encode()
    encs = {
        "raw": praw,
        "z16": zero16(praw),
        "pkcs7": pkcs7(praw),
        "hex": bytes.fromhex(param) if all(c in "0123456789abcdefABCDEF" for c in param) and len(param) % 2 == 0 else None,
    }
    # ids the tool may mix in (it reads /proc/cmdline for board_sn= and /dev/mem)
    mixes = {
        "": b"",
        "board": BOARD_SN.encode(),
        "chip": CHIP_SN.encode(),
        "board+chip": BOARD_SN.encode() + CHIP_SN.encode(),
    }

    for ename, enc in encs.items():
        if enc is None:
            continue
        for mname, mix in mixes.items():
            p = enc + mix if mix else enc
            for hname, h in hashes(p).items():
                # 1) AES with the parent key over the (optionally digested) param
                for ivname, iv in (("iv0", b"\x00" * 16), ("ivp", zero16(p)),
                                   ("ivmd5p", hashlib.md5(p).digest())):
                    for mname2, ct in aes_modes(P, h[:16] if len(h) >= 16 else pkcs7(h), iv).items():
                        variants["%s|%s|%s|%s|%s|ct[:16]" % (ename, mname, hname, ivname, mname2)] = ct[:16]
                        if len(ct) >= 32:
                            variants["%s|%s|%s|%s|%s|ct[-16:]" % (ename, mname, hname, ivname, mname2)] = ct[-16:]
                # plaintext padded to a full block instead of truncated
                for mname2, ct in aes_modes(P, pkcs7(h)).items():
                    variants["%s|%s|%s|pad|%s|ct[:16]" % (ename, mname, hname, mname2)] = ct[:16]
                # 2) plain hash KDFs
                variants["hash|md5(P||p)"] = hashlib.md5(P + p).digest()[:16]
                variants["hash|md5(p||P)"] = hashlib.md5(p + P).digest()[:16]
                variants["hash|sha256(P||p)"] = hashlib.sha256(P + p).digest()[:16]
                variants["hash|sha256(p||P)"] = hashlib.sha256(p + P).digest()[:16]
                variants["hash|hmac_sha256(P,p)"] = hmac.new(P, p, hashlib.sha256).digest()[:16]
                variants["hash|hmac_md5(P,p)"] = hmac.new(P, p, hashlib.md5).digest()[:16]
                variants["hash|pbkdf2_sha256_1"] = hashlib.pbkdf2_hmac("sha256", P, p, 1, 16)
                variants["hash|pbkdf2_sha256_1000"] = hashlib.pbkdf2_hmac("sha256", P, p, 1000, 16)
                variants["hash|pbkdf2_sha1_1000"] = hashlib.pbkdf2_hmac("sha1", P, p, 1000, 16)
                # 3) digest of the AES output
                for mname2, ct in aes_modes(P, zero16(p)).items():
                    variants["%s|%s|%s|digest-of-ct" % (ename, mname, mname2)] = hashlib.md5(ct).digest()[:16]
                    variants["%s|%s|%s|sha-of-ct" % (ename, mname, mname2)] = hashlib.sha256(ct).digest()[:16]

    # 4) two-step: digest(param) -> key for AES-CBC over param (the "aes_cbc_encrypt" path)
    for hname, h in hashes(praw).items():
        key = h[:16]
        for ivname, iv in (("iv0", b"\x00" * 16), ("ivP", P[:16])):
            for mname, ct in aes_modes(key, pkcs7(praw), iv).items():
                variants["2step|%s|%s|%s|ct[:16]" % (hname, ivname, mname)] = ct[:16]
        # parent as IV, digest as key/plaintext swaps
        for mname, ct in aes_modes(P, pkcs7(h), P[:16]).items():
            variants["swap|%s|%s|ct[:16]" % (hname, mname)] = ct[:16]

    # 5) xor-style combinations
    for hname, h in hashes(praw).items():
        variants["xor|%s" % hname] = bytes(a ^ b for a, b in zip(P, h[:16].ljust(16, b"\0")))

    for k, v in list(variants.items()):
        variants[k + "|hex"] = v  # already hex-friendly
    return variants


def gen(parent, param):
    v = candidates(parent, param)
    seen = {}
    for name, key in v.items():
        hx = key.hex()
        seen.setdefault(hx, []).append(name)
    out = []
    for hx, names in seen.items():
        out.append((hx, names[0]))
    out.sort()
    return out


def run(parent, param):
    cands = gen(parent, param)
    print("candidates: %d distinct keys" % len(cands))
    # batch the oracle queries in one ssh round trip
    script = []
    for hx, name in cands:
        script.append('/system/bin/dji_derivekey -P %s -d %s -c %s >/tmp/dk.out 2>&1; '
                      'rc=$?; if [ $rc -ne 253 ]; then echo "HIT %s rc=$rc"; cat /tmp/dk.out; fi'
                      % (parent, param, hx, name))
    script.append('echo "oracle done"')
    cmd = ["sh", "tools/rmsh", "rm", "; ".join(script)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    lines = [l for l in (r.stdout + r.stderr).splitlines()
             if "post-quantum" not in l and "store now" not in l and "upgraded" not in l]
    hits = [l for l in lines if l.startswith("HIT")]
    print("\n".join(lines[-40:]))
    print("\nHITS:", len(hits))
    for h in hits:
        print(" ", h)
    return hits


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "gen"
    parent = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_PARENT
    param = sys.argv[3] if len(sys.argv) > 3 else DEFAULT_PARAM
    if what == "gen":
        for hx, name in gen(parent, param):
            print("%s  %s" % (hx, name))
    elif what == "run":
        run(parent, param)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
