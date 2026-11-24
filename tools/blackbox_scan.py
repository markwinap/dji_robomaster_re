#!/usr/bin/env python3
"""blackbox_scan.py - analyzer for the S1's /blackbox log corpus.

The robot writes one rolling directory per subsystem under /blackbox (see
NOTES/09_blackbox_logs.md). The files are NOT one uniform format:

  * text logs      - dji_system, scratch_sys, network, gamesystem, camera,
                     armor*, plus CSV-style data in stick/ and gun/
  * binary         - gimbal (sample/telemetry records, not DUML frames)

Subcommands
  summary [root]           classify every .DAT, show line counts + top log tags
  duml    [root]           pull the plain-text DUML records the Python SDK logs
                           (`msg is :{'len':..,'sender':..}`) and decode them
  sn      [root]           module serial numbers + activation state (SYSTEM logs)
  mask    [root]           module online-status bitmasks seen in SYSTEM logs
  grep    PATTERN [root]   regex over all text files, with file:line context
  hex     FILE [off]       hexdump helper for the binary channels

Read-only by design: it only reads files that were pulled off the robot with
tools/blackbox_pull.sh.
"""

import ast
import collections
import os
import re
import string
import sys

PRINTABLE = set(bytes(string.printable, "ascii")) | {9, 10, 13}
_DELETE_PRINTABLE = bytes(sorted(PRINTABLE))

# `msg is :{'len': 17, 'sender': 300, 'receiver': 900, ...}` - the SDK's own
# unpack() dict, logged verbatim by rm_ctrl / event_client.
DUML_LINE = re.compile(r"msg is :(\{.*\})")
# fallback: the SDK also logs `CMD_SETID = 0x3f12` style registrations
CMDREG = re.compile(r"CMD_SETID = 0x([0-9a-fA-F]{1,6})")

SN_LINE = re.compile(
    r"module = 0x([0-9a-fA-F]{1,4});SN:([^\s;]+);sn_len = (\d+);active state = (\d+)"
)
ACTIVE_TIME = re.compile(
    r"active_time module = 0x([0-9a-fA-F]{1,4}), year = (\d+), month = (\d+), "
    r"day = (\d+), hour = (\d+), min\S* = (\d+)"
)
MASK_LINE = re.compile(r"(module online status|online mask) = 0x([0-9a-fA-F]+)")


def iter_files(root, ext=".DAT"):
    for dirpath, _, files in os.walk(root):
        for f in sorted(files):
            if f.endswith(ext):
                yield os.path.join(dirpath, f)


def is_text(d, thresh=0.85):
    if not d:
        return True
    # C-speed version of "fraction of printable bytes"
    sample = d[:65536]
    rest = sample.translate(None, _DELETE_PRINTABLE)
    return 1 - len(rest) / len(sample) >= thresh


def lines_of(d):
    return [l for l in re.split(rb"[\r\n\x00]+", d) if l.strip()]


def cmd_summary(args):
    root = args[0] if args else "blackbox_logs"
    tot = collections.Counter()
    for p in iter_files(root):
        d = open(p, "rb").read()
        if not is_text(d):
            print("%-46s %9d  BINARY (%d distinct bytes)"
                  % (p, len(d), len(set(d))))
            tot["binary"] += 1
            continue
        ls = lines_of(d)
        tags = collections.Counter()
        for l in ls:
            for t in re.findall(rb"\[([a-zA-Z_][a-zA-Z_0-9.]{2,40})\]", l):
                tags[t.decode("utf-8", "replace")] += 1
        print("%-46s %9d  text %5d lines  %s"
              % (p, len(d), len(ls),
                 " ".join(t for t, _ in tags.most_common(6))))
        tot["text"] += 1
    print("\ntotals:", dict(tot))


def cmd_duml(args):
    root = args[0] if args else "blackbox_logs"
    frames = []
    regs = collections.Counter()
    for p in iter_files(root):
        d = open(p, "rb").read()
        if not is_text(d):
            continue
        for l in lines_of(d):
            m = DUML_LINE.search(l.decode("utf-8", "replace"))
            if m:
                try:
                    frames.append((p, ast.literal_eval(m.group(1))))
                except Exception:
                    pass
            for r in CMDREG.finditer(l.decode("utf-8", "replace")):
                regs[r.group(1)] += 1
    print("decoded DUML records logged by the SDK:", len(frames))
    by_cmd = collections.Counter()
    for p, f in frames:
        by_cmd[(f.get("cmd_set"), f.get("cmd_id"), f.get("sender"),
                f.get("receiver"))] += 1
    for (cs, cid, s, r), n in by_cmd.most_common(40):
        print("   %-28s x%-4d" % ("cmdset %s cmd %s  %s->%s" % (cs, cid, s, r), n))
    print("\nasync CMD_SETID registrations:", dict(regs))
    for p, f in frames[:25]:
        print("   %s\n      %s" % (p, f))


def cmd_sn(args):
    root = args[0] if args else "blackbox_logs"
    sn = {}
    act = {}
    for p in iter_files(root):
        d = open(p, "rb").read()
        if not is_text(d):
            continue
        txt = d.decode("utf-8", "replace")
        for m in SN_LINE.finditer(txt):
            sn["0x" + m.group(1).lower()] = (m.group(2), int(m.group(3)),
                                             int(m.group(4)))
        for m in ACTIVE_TIME.finditer(txt):
            act["0x" + m.group(1).lower()] = "%s-%02d-%02d %02d:%02d" % (
                m.group(2), int(m.group(3)), int(m.group(4)), int(m.group(5)),
                int(m.group(6)))
    print("module activation records (%d modules)" % len(sn))
    for k in sorted(sn):
        s = sn[k]
        print("   %-8s SN=%-16s sn_len=%-3d active=%s  activated=%s"
              % (k, s[0], s[1], s[2], act.get(k, "-")))


def cmd_mask(args):
    root = args[0] if args else "blackbox_logs"
    seen = collections.Counter()
    for p in iter_files(root):
        d = open(p, "rb").read()
        if not is_text(d):
            continue
        for m in MASK_LINE.finditer(d.decode("utf-8", "replace")):
            seen[(m.group(1), m.group(2))] += 1
    for (label, v), n in seen.most_common(40):
        bits = [i for i in range(32) if int(v, 16) >> i & 1]
        print("   %-20s 0x%-9s x%-4d set bits: %s" % (label, v, n, bits))


def cmd_grep(args):
    if not args:
        print("need a pattern")
        return
    pat = re.compile(args[0], re.I)
    root = args[1] if len(args) > 1 else "blackbox_logs"
    n = 0
    for p in iter_files(root):
        d = open(p, "rb").read()
        if not is_text(d):
            continue
        for i, l in enumerate(lines_of(d)):
            s = l.decode("utf-8", "replace")
            if pat.search(s):
                print("%s:%d: %s" % (p, i, s[:200]))
                n += 1
                if n > 400:
                    print("... (truncated at 400 hits)")
                    return
    print("-- %d hits" % n)


def cmd_hex(args):
    if not args:
        print("need a file")
        return
    d = open(args[0], "rb").read()
    off = int(args[1], 0) if len(args) > 1 else 0
    n = int(args[2], 0) if len(args) > 2 else 256
    for i in range(off, min(off + n, len(d)), 16):
        chunk = d[i:i + 16]
        print("%08x  %-47s  %s" % (
            i, " ".join("%02x" % b for b in chunk),
            "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    name = sys.argv[1]
    fn = {"summary": cmd_summary, "duml": cmd_duml, "sn": cmd_sn,
          "mask": cmd_mask, "grep": cmd_grep, "hex": cmd_hex}.get(name)
    if fn is None:
        print("unknown subcommand %r" % name)
        print(__doc__)
        return
    fn(sys.argv[2:])


if __name__ == "__main__":
    main()
