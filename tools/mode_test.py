#!/usr/bin/env python3
"""Decide the mode of operation of the *.pro.fw.sig body cipher.

Reads the containers in module_firmware/ and prints the two fingerprints that
discriminate ECB from a chained mode (CBC/CFB/CTR/OFB):

  * runs of *consecutive* identical ciphertext blocks - only possible in a
    codebook (ECB) mode, since CBC would need C_i to be a fixed point of
    x -> D_k(x) ^ x (see NOTES/07_cipher_mode.md)
  * identical 256-byte units at stride 256 - a plaintext property, useful as a
    known-plaintext source, not a mode discriminator

Usage: python3 tools/mode_test.py [dir ...]
"""
import glob
import os
import struct
import sys
from collections import Counter, defaultdict

DEFAULT_DIRS = ("module_firmware/00.06.0521", "module_firmware/ondevice_backup")


def load(path):
    """(body, inner_hdr_size) for an encrypted MCU image, or None."""
    data = open(path, "rb").read()
    if data[:4] != b"IM*H":
        return None
    payload = data[0x1E0:]
    hdr = struct.unpack("<I", payload[:4])[0]
    if not 0x100 <= hdr <= 0x1000:
        return None                      # plaintext / no inner header
    return payload[hdr:], hdr


def blocks(body, size=16):
    return [body[i:i + size] for i in range(0, len(body) - size + 1, size)]


def report(path):
    got = load(path)
    if not got:
        return
    body, hdr = got
    b16 = blocks(body, 16)
    counts = Counter(b16)
    repeated = {k: v for k, v in counts.items() if v > 1}

    runs = []                            # (start_block, length) of identical runs
    i = 0
    while i < len(b16):
        j = i
        while j + 1 < len(b16) and b16[j + 1] == b16[i]:
            j += 1
        if j > i:
            runs.append((i, j - i + 1))
        i = j + 1

    b256 = blocks(body, 256)
    units = sum(1 for k in range(len(b256) - 1) if b256[k] == b256[k + 1])

    name = os.path.relpath(path, "module_firmware")
    print("%-58s hdr=%-4d body=%-7d blocks=%-6d" % (name, hdr, len(body), len(b16)))
    print("   repeated block values: %d (total redundant blocks %d)"
          % (len(repeated), sum(v - 1 for v in repeated.values())))
    if runs:
        longest = max(runs, key=lambda r: r[1])
        print("   consecutive-identical runs: %d, longest %d blocks at body+0x%x "
              "(mod 256 = 0x%x)  <-- ECB fingerprint"
              % (len(runs), longest[1], longest[0] * 16, longest[0] * 16 % 256))
    else:
        print("   consecutive-identical runs: none")
    if units:
        first = next(k * 256 for k in range(len(b256) - 1) if b256[k] == b256[k + 1])
        print("   identical 256-byte units at stride 256: %d, first at body+0x%x"
              % (units, first))
    else:
        print("   identical 256-byte units at stride 256: none")

    # known-plaintext harvest: every block of the longest run is one pair if we
    # guess the plaintext (erased flash = ff, zero fill = 00)
    if runs:
        start, length = max(runs, key=lambda r: r[1])
        val = b16[start]
        guess = b"\xff" * 16 if val.count(0) < 16 - val.count(0xFF) else b"\x00" * 16
        print("   candidate pairs from that run: %d (plaintext guess %s)"
              % (length, guess.hex()))
    pos = defaultdict(list)
    for idx, blk in enumerate(b16):
        pos[blk].append(idx)
    for val, idxs in sorted(pos.items(), key=lambda kv: -len(kv[1]))[:3]:
        if len(idxs) < 2:
            break
        print("   value %s x%-4d offsets mod 256: %s"
              % (val.hex()[:16] + "..", len(idxs),
                 sorted({i * 16 % 256 for i in idxs})[:8]))


def main():
    dirs = sys.argv[1:] or list(DEFAULT_DIRS)
    files = []
    for d in dirs:
        files += sorted(glob.glob(os.path.join(d, "*.pro.fw.sig")))
    if not files:
        raise SystemExit("no *.pro.fw.sig under: %s" % ", ".join(dirs))
    for f in files:
        report(f)
    print("\nSee NOTES/07_cipher_mode.md for the interpretation.")


if __name__ == "__main__":
    main()
