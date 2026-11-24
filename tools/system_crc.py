#!/usr/bin/env python3
"""DJI `/system.md5` integrity digest - CRC-32, not MD5.

`/sbin/system_check` (ramdisk, `tools/system_check`) digests every file listed in
the manifest `/system.md5` and compares 8 hex chars.  Disassembly of its hash
loop (0xc9a-0xcb2) plus the table at rodata 0x123c shows a plain reflected
CRC-32 code loop:

    ldrb r1,[r2],#1 ; eor r1,r3 ; uxtb ip,r1
    ldr  ip,[table,ip,lsl #2] ; eor r3,ip,r3,lsr #8
    mvns r2,r3

i.e. CRC-32 with poly 0xEDB88320 (reflected table, the standard zlib one),
init 0x00000000, final complement, printed with `%08x`.  The manifest name is a
misnomer - no MD5 is involved.  Verified 623/623 against the stock OTA tree.

Usage:
  python3 tools/system_crc.py file <path> ...        digest single files
  python3 tools/system_crc.py check <manifest> <root>
                                                     verify a tree against a manifest
  python3 tools/system_crc.py gen <root>             emit `hash:/path` tokens for a tree
"""
import os
import re
import sys

POLY = 0xEDB88320


def _table():
    tbl = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ (POLY if c & 1 else 0)
        tbl.append(c)
    return tbl


TABLE = _table()


def dji_crc32(data, crc=0):
    """Reflected CRC-32 over *data*, init 0, before the final complement."""
    for b in data:
        crc = TABLE[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return crc


def digest(data):
    """The 8-hex value stored in `/system.md5` for a file's contents."""
    return "%08x" % (~dji_crc32(data) & 0xFFFFFFFF)


def digest_file(path):
    with open(path, "rb") as fh:
        return digest(fh.read())


def parse_manifest(text):
    """`hash:/path` tokens (one whitespace-separated line) -> {path: hash}."""
    out = {}
    for tok in re.split(r"\s+", text):
        if ":" in tok:
            h, path = tok.split(":", 1)
            if re.fullmatch(r"[0-9a-f]{8}", h):
                out[path.lstrip("/")] = h
    return out


def check(manifest_path, root):
    man = parse_manifest(open(manifest_path, encoding="latin1").read())
    ok, bad, missing = 0, [], []
    for path, want in sorted(man.items()):
        full = os.path.join(root, path)
        if not os.path.exists(full):
            missing.append(path)
            continue
        got = digest_file(full)
        if got == want:
            ok += 1
        else:
            bad.append((path, want, got))
    print("manifest entries : %d" % len(man))
    print("match            : %d" % ok)
    print("mismatch         : %d" % len(bad))
    for path, want, got in bad:
        print("  MISMATCH %-58s manifest=%s actual=%s" % (path, want, got))
    print("missing under root: %d" % len(missing))
    for path in missing:
        print("  MISSING  %s" % path)
    return 0 if not bad and not missing else 1


def gen(root):
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            print("%s:%s" % (digest_file(full), "/" + rel))
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "file":
        for p in argv[2:]:
            print("%s  %s" % (digest_file(p), p))
        return 0
    if cmd == "check":
        return check(argv[2], argv[3])
    if cmd == "gen":
        return gen(argv[2])
    print("unknown command %r" % cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
