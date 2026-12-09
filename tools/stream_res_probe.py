#!/usr/bin/env python3
"""Ask the S1 encoder for a different picture, on the stock 10607 link.

Why this is worth running
-------------------------
The robot streams 1280x720 H.264 in **3 slices per frame** (NOTES/14 §1.4.2).
That geometry is the single property that locks the stream out of the New 3DS
MVD hardware decoder, which cannot take multi-slice H.264, and it makes software
decoding on a 268 MHz ARM11 hopeless.  But the app's own media config write,
`3f/09`, carries a parameter table whose L1 key **1004 = 1200** is exactly
3600/3 -- the macroblock count of one of the three 720p slices.  That reads as a
slice-size setting, and a single-slice 720p encode is the one change that would
make the stream decodable with no transcoder at all.

The same table carries two more candidates: 1009=3000 and 1010=1500 bracket the
measured 1.0-2.0 Mbit/s, so they read as max/target bitrate in kbit/s, and the
3DS WiFi link has a proven ceiling near 1.5 Mbit/s.  No width or height value
appears anywhere in the blob, and NOTES/14 §1.4.5 now says why: the encoder is a
Hantro H1 whose coding control exposes `sliceSize` **in macroblocks** (which is
the unit 1004 is in) plus rate control, while the picture size is a `dji_camera`
service setting -- that binary takes `-r width*height` on its command line and is
started by init with no arguments at all.  So this probe can legitimately change
the slice geometry and the rate, and must **not** be expected to change the
resolution: that knob is on-device, not on the wire.

What the probe does
-------------------
For each variant it opens a fresh session (manage, `3f/09` with edited values,
subscribe), records the type-2 stream for `--seconds`, and reports the SPS it
actually got -- width, height, macroblocks, profile/level -- next to the slice
geometry.  A changed SPS mid-recording is reported separately, because the
encoder re-sends SPS+PPS every 45 frames and a new record is the evidence that a
write took effect.

Ack rate is held constant across every variant.  That is not cosmetic: our ack
rate *is* the encoder's rate control (NOTES/14 §1.4.1), so comparing bitrates
between variants with different ack rates measures the throttle, not the config.

Safety: this writes a parameter table to hdvt and never actuates.  NOTES/14 §1.9
warns the write may be persisted, so the baseline runs twice -- first, and again
after the battery -- and a difference between the two baselines means a variant
stuck.

Examples
--------
    # offline: prove the table parse round-trips, no robot needed
    python3 tools/stream_res_probe.py --selftest

    # the default battery against a live robot
    python3 tools/stream_res_probe.py --host 192.168.2.1 --seconds 8

    # one hand-picked variant
    python3 tools/stream_res_probe.py --host 192.168.2.1 --variant 'slice3600:1004=3600'
"""

from __future__ import annotations

import argparse
import collections
import struct
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sw_v2_client import (  # noqa: E402
    ARM_CMD_ID, ARM_CMD_SET, ARM_PAYLOAD, Client, SUBSCRIBE, analyze_blob,
    sps_line,
)

# ---------------------------------------------------------------- table parse
# 236 bytes = three back-to-back parameter lists (NOTES/14 §1.9, VERIFIED):
#   L1  u32 count, then count x (u32 id, u32 value)          4 + 13*8  = 108
#   L2  u32 count, then count x (u32 id, u32 value)          4 +  5*8  =  44
#   L3  u32 count, then count x (u32 id, u32 value, u32 flag, u32 ref)
#                                                        4 +  5*16 =  84
# L3's `ref` is an id into L2, so the lists are cross-referenced: editing a
# *value* in place is safe, dropping a *record* is not.

ARM_LISTS = (
    ("L1", 8),
    ("L2", 8),
    ("L3", 16),
)


def parse_arm(payload: bytes) -> list[list[tuple]]:
    """Split a `3f/09` parameter write into its lists."""
    lists, off = [], 0
    for name, rec in ARM_LISTS:
        (count,) = struct.unpack_from("<I", payload, off)
        off += 4
        rows = []
        for _ in range(count):
            fields = struct.unpack_from(f"<{rec // 4}I", payload, off)
            off += rec
            rows.append(fields)
        lists.append(list(rows))
    if off != len(payload):
        raise ValueError(f"parsed {off} B of {len(payload)} B -- layout changed")
    return lists


def build_arm(lists: list[list[tuple]]) -> bytes:
    """Inverse of parse_arm()."""
    out = bytearray()
    for rows, (_name, rec) in zip(lists, ARM_LISTS):
        out += struct.pack("<I", len(rows))
        for row in rows:
            if len(row) * 4 != rec:
                raise ValueError(f"record {row} does not fit a {rec} B slot")
            out += struct.pack(f"<{rec // 4}I", *row)
    return bytes(out)


def edit_arm(lists: list[list[tuple]], edits: dict[int, int]) -> list[list[tuple]]:
    """Return a copy with `edits` applied by id, in every list that holds the id.

    Ids are unique inside a list but the two 8-byte lists use disjoint ranges, so
    applying to every match is both simpler and the honest reading of "set this
    parameter".  An id that matches nothing anywhere is an error, not a no-op:
    a typo in a probe reads as "the change did nothing" otherwise.
    """
    hit = set()
    out = []
    for rows in lists:
        new = []
        for row in rows:
            if row[0] in edits:
                hit.add(row[0])
                new.append((row[0], edits[row[0]]) + row[2:])
            else:
                new.append(tuple(row))
        out.append(new)
    missing = set(edits) - hit
    if missing:
        raise KeyError(f"no such parameter id(s) in the arm table: "
                       f"{sorted(hex(m) for m in missing)}")
    return out


# ------------------------------------------------------------------- variants
# Each variant is a name plus the edits it applies.  The set is ordered by how
# directly the parameter is implicated by the numbers in the table.
DEFAULT_VARIANTS = [
    ("baseline", {}),
    # 1004=1200 is 3600/3, the observed 720p slice size.  Ask for the whole
    # picture in one slice: this is the MVD-relevant experiment.
    ("slice_full", {1004: 3600}),
    # and the other direction, to confirm the field is really slice size --
    # 900 MB would predict 4 slices, 400 would predict 9.
    ("slice_900", {1004: 900}),
    # 1009/1010 bracket the measured 1.0-2.0 Mbit/s: read as max/target kbit/s.
    # 3DS WiFi video has a proven ceiling near 1.5 Mbit/s.
    ("bitrate_600k", {1009: 800, 1010: 600}),
    # 1003=180000 is the largest L1 value with an obvious unit-free reading;
    # halving it tests whether it is a rate or a buffer.
    ("halve_1003", {1003: 90000}),
    # 1005=100 and 1007=10 read as a period and a count (GOP-ish).  1007=1 is
    # the cheap way to ask for an intra-heavy stream.
    ("intra_heavy", {1007: 1}),
    ("baseline_again", {}),
]


def parse_variant(spec: str) -> tuple[str, dict[int, int]]:
    """`name:1004=3600,1010=600` -> (name, {1004: 3600, 1010: 600})."""
    name, _, body = spec.partition(":")
    edits: dict[int, int] = {}
    for item in filter(None, body.split(",")):
        key, sep, val = item.partition("=")
        if not sep:
            raise ValueError(f"edit {item!r} needs NAME=VALUE")
        edits[int(key, 0)] = int(val, 0)
    return name, edits


# ----------------------------------------------------------------------- probe
def run_variant(host: str, port: int, name: str, edits: dict, seconds: float,
                ack_hz: float, prefix: str) -> dict:
    """One session, one config write, one recorded stream, analysed."""
    lists = parse_arm(ARM_PAYLOAD)
    payload = build_arm(edit_arm(lists, edits)) if edits else ARM_PAYLOAD
    c = Client(host, port)
    c.video_out = f"{prefix}_{name}"
    c.manage()
    # The app sends this on type 5, the only channel the robot acks (NOTES/14
    # §1.9), and it is the write that carries the encoder parameters.
    c.send(ARM_CMD_SET, ARM_CMD_ID, payload, dst=0x09, src=0x02,
           cmd_type=0x40, reliable=True)
    for cs, cid, pay in SUBSCRIBE:
        c.send(cs, cid, pay, dst=0x09, src=0x02, cmd_type=0x40, reliable=True)
    c.sock.settimeout(0.5)
    try:
        c.listen(seconds, keepalive=1.0 / ack_hz)
    except KeyboardInterrupt:
        pass
    c.stop_recording()
    blob = b"".join(b for parts in c.video.values() for b in parts)
    n_pkt = sum(len(parts) for parts in c.video.values())
    stats = analyze_blob(blob) if blob else {}
    stats["_packets"] = n_pkt
    stats["_seconds"] = seconds
    stats["_name"] = name
    stats["_edits"] = edits
    return stats


def report(s: dict) -> None:
    sps_list = s.get("sps_records") or []
    sec = s.get("_seconds") or 0
    pkt = s.get("_packets", 0)
    kb = (s.get("bytes", 0) * 8 / 1000) / sec if sec else 0
    print(f"\n== {_name_of(s)}  edits={s.get('_edits') or '-'}")
    if not pkt:
        print("   no type-2 packets at all -- the session produced no stream")
        return
    print(f"   {pkt} pkts, {s['bytes']:,} B, {kb:.0f} kbit/s, {s['frames']} frames")
    for sps in sps_list:
        print("   " + sps_line(sps))
    if len(sps_list) > 1:
        print(f"   ** picture changed mid-run: {len(sps_list)} distinct SPS **")
    print(f"   slices/frame={s['slices_per_frame']}  IDR={s['idr']}")
    for nf in sorted(s["geometry"]):
        print(f"      {nf} slice(s) -> first_mb {sorted(s['geometry'][nf])}")


def _name_of(s: dict) -> str:
    return s.get("_name", "?")


# --------------------------------------------------------------------- selftest
def selftest() -> int:
    """Prove the parse/build round-trip and show what the probe would change."""
    lists = parse_arm(ARM_PAYLOAD)
    back = build_arm(lists)
    ok = back == ARM_PAYLOAD
    print(f"arm payload: {len(ARM_PAYLOAD)} B, lists="
          f"{[len(l) for l in lists]}, round-trip {'OK' if ok else 'MISMATCH'}")
    if not ok:
        print("  re-encoded differs -- the list layout in this file is wrong")
        return 1
    for tag, rows in zip(("L1", "L2", "L3"), lists):
        for row in rows:
            print(f"  {tag} {row[0]:>5d} = " + " ".join(str(v) for v in row[1:]))
    print("\nvariants this probe would run:")
    for name, edits in DEFAULT_VARIANTS:
        try:
            p = build_arm(edit_arm(lists, edits))
        except KeyError as exc:
            print(f"  {name:<15s} REJECTED {exc}")
            return 1
        delta = sum(1 for a, b in zip(p, ARM_PAYLOAD) if a != b)
        print(f"  {name:<15s} {len(p)} B, {delta} byte(s) differ  {edits or ''}")
    # an unknown id must be an error, not a silent no-op
    try:
        edit_arm(lists, {9999: 1})
    except KeyError:
        print("\nunknown id correctly rejected")
        return 0
    print("\nunknown id was silently accepted -- bug")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true",
                    help="validate the table parse and print the variant set")
    ap.add_argument("--host", help="robot IP (AP mode 192.168.2.1)")
    ap.add_argument("--port", type=int, default=10607)
    ap.add_argument("--seconds", type=float, default=8.0,
                    help="record window per variant (needs >45 frames to see a "
                         "second SPS, so >=2 s; default 8)")
    ap.add_argument("--ack-hz", type=float, default=10.0,
                    help="keepalive/ack rate, held constant across variants "
                         "because it is the encoder's rate control (default 10)")
    ap.add_argument("--variant", action="append", metavar="NAME:ID=VAL[,ID=VAL]",
                    help="replace the default battery with this variant; "
                         "repeatable")
    ap.add_argument("--prefix", default="out/resprobe",
                    help="record prefix for the Annex-B dumps (default out/resprobe)")
    a = ap.parse_args()

    if a.selftest:
        return selftest()
    if not a.host:
        ap.error("--host is required (or --selftest)")

    variants = ([parse_variant(v) for v in a.variant] if a.variant
                else DEFAULT_VARIANTS)
    results = []
    for name, edits in variants:
        print(f"\n--- {name} @ {a.host}:{a.port} for {a.seconds:g} s "
              f"at {a.ack_hz:g} ack/s ---")
        results.append(run_variant(a.host, a.port, name, edits, a.seconds,
                                   a.ack_hz, a.prefix))
    for s in results:
        report(s)

    print(f"\n{'variant':<16s} {'picture':>12s}  {'MB/frame':>8s}  "
          f"{'slices':>20s}  {'kbit/s':>7s}  {'SPS':>4s}")
    for s in results:
        sps = s.get("sps") or {}
        pic = f"{sps['width']}x{sps['height']}" if sps else "no stream"
        sl = ",".join(f"{k}x{v}" for k, v in sorted(s.get("slices_per_frame",
                                                          {}).items()))
        kb = (s.get("bytes", 0) * 8 / 1000) / (s.get("_seconds") or 1)
        print(f"{_name_of(s):<16s} {pic:>12s}  {sps.get('mbs', 0):>8d}  "
              f"{sl:>20s}  {kb:>7.0f}  {len(s.get('sps_records', [])):>4d}")
    base = [s for s in results if not s.get("_edits")]
    if len(base) == 2:
        same = (base[0].get("sps") or {}).get("mbs") == \
               (base[1].get("sps") or {}).get("mbs")
        verdict = ("same picture both times" if same
                   else "DIFFERENT -- a variant persisted")
        print(f"\nbaseline repeatability: {verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
