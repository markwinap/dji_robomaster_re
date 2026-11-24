#!/usr/bin/env python3
# Frame-citation check for NOTES/13_wire_driver_guide.md.
#
#   ./check_note_frames.py            # exit 0 = every frame in the note is regenerable
#
# The note quotes whole DUML frames as hex so that a reader can diff its own client
# against them. That only holds if each quoted frame is reproducible offline, so this
# script collects every frame-shaped hex string in the note and requires it to come from
# one of two sources:
#
#   * `rm_move.py frames` — the fixed sequence the tool prints without sending anything;
#   * `README.md` — the two frames captured on-device over the message bus.
#
# Anything else is a hand-written or stale frame: fix the tool, or fix the note.
# Run it after changing a payload builder, a frame example, or the note's §4-§9 tables.

import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NOTE = os.path.join(ROOT, "NOTES", "13_wire_driver_guide.md")
README = os.path.join(ROOT, "README.md")

# a full frame: sync byte 0x55, then at least 19 more hex chars (header + CRC16)
FRAME = re.compile(r"\b55[0-9a-f]{19,}\b")


def main():
    for path in (NOTE, README):
        if not os.path.exists(path):
            print("missing %s" % os.path.relpath(path, ROOT))
            return 2

    proc = subprocess.run([sys.executable, os.path.join(HERE, "rm_move.py"), "frames"],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        print("rm_move.py frames failed: %s" % proc.stderr.strip())
        return 2

    generated = set(FRAME.findall(proc.stdout))
    live = set(FRAME.findall(open(README, encoding="utf-8").read()))
    quoted = FRAME.findall(open(NOTE, encoding="utf-8").read())

    print("regenerable frames: %d   live-capture frames: %d   quoted in note: %d"
          % (len(generated), len(live), len(quoted)))

    fails = 0
    for i, hexstr in enumerate(quoted, 1):
        if hexstr in generated:
            where = "rm_move.py frames"
        elif hexstr in live:
            where = "README.md capture"
        else:
            fails += 1
            where = "NOT FOUND - hand-written or stale"
        print("  %2d  %s  %s" % (i, hexstr[:32] + ("…" if len(hexstr) > 32 else ""), where))

    unused = sorted(generated - set(quoted))
    if unused:
        print("frames the tool emits but the note no longer quotes: %s" % ", ".join(unused))
        fails += len(unused)

    print("%d quoted frames, %d problems" % (len(quoted), fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
