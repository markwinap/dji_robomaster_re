#!/usr/bin/env python3
"""pcap_cmds.py — name every command inside an sw_v2 capture.

Answers "what does the app actually send" instead of guessing.  Reads a pcap,
walks every UDP packet through the sw_v2 header (the same parser as
`sw_v2_client.parse_packet`), pulls the v2 frames out of the control/reliable
bodies, and names each one using the constants in the on-robot Python SDK
(`dji_sdk_src/robomaster/duml_cmdset.py`) — so the labels cannot drift from the
firmware's own vocabulary.

  pcap_cmds.py <capture.pcap>                 summary table, named
  pcap_cmds.py <capture.pcap> --grep 3f       detail for one cmdset or cmd id (hex)
  pcap_cmds.py <capture.pcap> --frames        every frame, one line each
  pcap_cmds.py <capture.pcap> --dump out.json machine-readable inventory
  pcap_cmds.py --list-cmds                    every command the SDK names

THE THREE ID BYTES, because getting them wrong makes every command look unnamed.
A v2 frame is `55 len_lo len_hi crc8 src dst seq16 cmd_type cmd_set cmd_id
payload crc16` — an 11-byte header, per the firmware's own builder in
`duss_event_msg.pack()`.  The byte that only ever shows 00/40/80/c0 is **not** a
cmdset, it is `cmd_type` (REQ / REQ+ack / ACK / ACK+ack).  The cmdset is the byte
after it: 0x01 SPECIAL (the stick), 0x3f RM, 0x48 virtual bus, 0x02 camera,
0x07 wifi, 0x0a vision, 0x00 common.  NOTES/14 and this tool first read the
header as 10 bytes, which is why the app's traffic looked proprietary: what was
called `00/01` is cmd_type REQ + cmd_set SPECIAL, and the cmd_id behind it is
0x04 = DUSS_MB_CMD_SPECIAL_RM_CONTROL, a documented SDK command.

Captures made with `-i any` are SLL/SLL2; `-s 0` is required or bodies are cut
and frames disappear.  Video (type-2) packets carry no v2 frames.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sw_v2_client import (CMD_TYPE_NAMES, CMDSET_PY, cmd_label,  # noqa: E402
                          load_cmd_names, parse_frames, parse_packet)


def udp_payloads(path: str):
    """Yield (ts, src, sport, dst, dport, payload) for every IPv4/UDP packet.

    `ts` is the capture timestamp in seconds, which is what makes a rate
    computable — the difference between a 1 Hz status push and a one-shot
    request is most of what the inventory is for.
    """
    d = open(path, "rb").read()
    if len(d) < 24:
        raise SystemExit(f"{path}: too short for a pcap header")
    magic, = struct.unpack_from("<I", d, 0)
    if magic == 0xa1b2c3d4:
        e = "<"
    elif magic == 0xd4c3b2a1:
        e = ">"
    else:
        raise SystemExit(f"{path}: not a classic pcap (magic {magic:#x}) — "
                         "convert first: capinfos -F / tcpdump -r in -w out")
    linktype, = struct.unpack_from(e + "I", d, 20)

    off = 24
    while off + 16 <= len(d):
        ts_s, ts_u, caplen, _ = struct.unpack_from(e + "IIII", d, off)
        off += 16
        rec = d[off:off + caplen]
        off += caplen
        if len(rec) < 16:
            continue
        if linktype == 113:                      # SLL
            proto, = struct.unpack_from(">H", rec, 14)
            ip = rec[16:]
        elif linktype == 276:                    # SLL2
            proto, = struct.unpack_from(">H", rec, 0)
            ip = rec[20:]
        else:                                    # Ethernet
            proto, = struct.unpack_from(">H", rec, 12)
            ip = rec[14:]
        if proto != 0x0800 or len(ip) < 20:
            continue
        if ip[0] >> 4 != 4 or ip[9] != 17:
            continue
        ihl = (ip[0] & 0x0F) * 4
        sport, dport, ulen = struct.unpack_from(">HHH", ip, ihl)
        yield (ts_s + ts_u / 1e6, ".".join(map(str, ip[12:16])), sport,
               ".".join(map(str, ip[16:20])), dport,
               ip[ihl + 8:ihl + ulen])


def frames_of(path: str):
    """Yield (src, sport, dst, dport, frame-dict) for every v2 frame in the file.

    Each frame dict also carries `ts`, the capture time of the packet it rode in.
    """
    for ts, src, sport, dst, dport, pay in udp_payloads(path):
        pkt = parse_packet(pay)
        if not pkt or not pkt["frames"]:
            continue
        buf = pkt["frames"]
        i = 0
        while i < len(buf):
            got = list(parse_frames(buf[i:]))
            if not got:
                break
            for fr, used in got:
                fr["ts"] = ts
                yield src, sport, dst, dport, fr
                i += used


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pcap", nargs="?")
    ap.add_argument("--grep", metavar="HEX", help="detail for a cmdset or cmd id (hex)")
    ap.add_argument("--frames", action="store_true", help="print every frame on one line")
    ap.add_argument("--dump", metavar="JSON", help="write the full inventory as JSON")
    ap.add_argument("--port", type=int, default=10607, help="the robot's port (default 10607)")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--cmdset-py", default=CMDSET_PY, help="SDK constant file to name from")
    ap.add_argument("--list-cmds", action="store_true", help="print the SDK's whole named table")
    a = ap.parse_args()

    cmdsets, by_id = load_cmd_names(a.cmdset_py)
    if not cmdsets:
        print(f"note: no SDK constants found at {a.cmdset_py} — labels will be numeric")

    if a.list_cmds:
        print(f"{len(cmdsets)} cmdsets, {len(by_id)} named commands "
              f"(from {os.path.relpath(a.cmdset_py)})\n")
        per = collections.defaultdict(list)
        for (cs, ci), n in by_id.items():
            per[cs].append((ci, n))
        for cs in sorted(per, key=lambda c: (len(per[c]), c), reverse=True):
            print(f"== cmdset {cs:02x} {cmdsets.get(cs,'?')} ({len(per[cs])} named)")
            for ci, n in sorted(per[cs]):
                print(f"   {ci:02x}  {n}")
        return

    if not a.pcap:
        ap.error("a capture is required (or --list-cmds)")

    per = collections.defaultdict(lambda: {
        "n": 0, "app_to_robot": 0, "robot_to_app": 0,
        "lens": collections.Counter(), "args": collections.Counter(),
        "crc_bad": 0, "types": collections.Counter(), "src": collections.Counter(),
        "dst": collections.Counter(), "first": None, "last": None,
    })
    total = 0
    span = [None, None]
    for src, sport, dst, dport, fr in frames_of(a.pcap):
        total += 1
        key = (fr["cmd_set"], fr["cmd_id"])
        rec = per[key]
        rec["n"] += 1
        rec["types"][fr["cmd_type"]] += 1
        rec["lens"][len(fr["payload"])] += 1
        rec["args"][fr["payload"].hex()] += 1
        rec["src"][fr["from"]] += 1
        rec["dst"][fr["to"]] += 1
        if rec["first"] is None:
            rec["first"] = fr["ts"]
        rec["last"] = fr["ts"]
        if span[0] is None or fr["ts"] < span[0]:
            span[0] = fr["ts"]
        if span[1] is None or fr["ts"] > span[1]:
            span[1] = fr["ts"]
        if not fr["crc_ok"]:
            rec["crc_bad"] += 1
        if a.port in (sport, dport):
            if sport == a.port:
                rec["robot_to_app"] += 1
            else:
                rec["app_to_robot"] += 1

    # Same id, different cmdset: the SDK reuses ids across sets, so an unnamed
    # command often looks like a named one from somewhere else.  Showing the
    # candidate with its own set spelled out is what stops `3f/77` being called
    # SAVE_PREF when SAVE_PREF is a CAMERA-set id.
    by_cmd = collections.defaultdict(list)
    for (cs, ci), n in by_id.items():
        by_cmd[ci].append((cs, n))

    def rate(rec):
        """Hz across the whole capture window.

        Deliberately not the window between this command's own first and last
        frame: a request/ack pair 3 ms apart would then read as 300 Hz, which is
        a burst, not a rate.  Spread over the capture, a pair lands at 0.03 Hz
        and a real 1 Hz push lands at 1.0.
        """
        if span[1] is None or span[1] <= span[0]:
            return ""
        return f"{rec['n'] / (span[1] - span[0]):6.2f}"

    dur = (span[1] - span[0]) if span[0] is not None else 0.0
    print(f"{total} v2 frames, {len(per)} distinct cmdset/cmd, "
          f"{dur:.1f} s capture window\n")
    print(f"  {'set':>4s} {'cmd':>4s} {'n':>6s} {'app>':>6s} {'>app':>6s} "
          f"{'Hz':>6s}  {'payload':>13s}  name")
    for (cs, ci), rec in sorted(per.items()):
        name = cmd_label(by_id, cs, ci)
        types = ",".join(f"{t:02x}" for t in sorted(rec["types"]))
        tag = name if name != f"cmd{ci:02x}" else "(unnamed)"
        # Payload lengths, most common first.  This is the column that separates
        # two commands sharing one id: `48/08` is 62 B of telemetry *and* 11 B of
        # something else, and a single "63 B" label hid that for a whole note.
        lens = "|".join(str(k) for k, _ in rec["lens"].most_common(3))
        if len(rec["lens"]) > 3:
            lens += f"+{len(rec['lens']) - 3}"
        print(f"  {cs:02x}  {ci:02x}  {rec['n']:6d} {rec['app_to_robot']:6d} "
              f"{rec['robot_to_app']:6d} {rate(rec):>6s}  "
              f"{lens:>13s}  {cmdsets.get(cs, '?')}/{tag}  cmd_type={types}")
        if tag == "(unnamed)":
            same = [f"{cmdsets.get(c, '?')}/{n}" for c, n in sorted(by_cmd.get(ci, []))
                    if c != cs]
            if same:
                shown = ", ".join(same[:5]) + (f"  (+{len(same) - 5} more)"
                                               if len(same) > 5 else "")
                print(f"       {'':27s}same id in other sets: {shown}")
            for ah, n in rec["args"].most_common(3):
                print(f"       {'':41s}arg x{n:<5d} {ah[:110]}")

    if a.frames:
        print("\n-- every frame --")
        for src, sport, dst, dport, fr in list(frames_of(a.pcap))[:600]:
            ctype = CMD_TYPE_NAMES.get(fr["cmd_type"], "0x%02x" % fr["cmd_type"])
            cname = cmd_label(by_id, fr["cmd_set"], fr["cmd_id"])
            sname = cmdsets.get(fr["cmd_set"], "?")
            print(f"  {src}:{sport}->{dst}:{dport} {ctype:9s} {sname}/{cname} "
                  f"src=0x{fr['from']:02x} dst=0x{fr['to']:02x} seq={fr['seq']:5d} "
                  f"{fr['payload'].hex()[:70]}")

    if a.grep:
        w = int(a.grep, 16)
        print(f"\n-- detail for cmdset {w:02x} or cmd {w:02x} --")
        for (cs, ci), rec in sorted(per.items()):
            if cs != w and ci != w:
                continue
            print(f"  {cmdsets.get(cs, '?')}/{cmd_label(by_id, cs, ci)}  n={rec['n']} "
                  f"app>robot={rec['app_to_robot']} >app={rec['robot_to_app']}")
            packids = " ".join(f"0x{p:02x}x{n}" for p, n in rec["src"].most_common(4))
            print(f"     from: {packids}")
            types = " ".join(f"{CMD_TYPE_NAMES.get(t, hex(t))}x{n}"
                             for t, n in rec["types"].most_common())
            print(f"     types: {types}")
            for ah, n in rec["args"].most_common(a.limit):
                print(f"     x{n:<5d} {ah[:120]}")

    if a.dump:
        out = {}
        for (cs, ci), rec in sorted(per.items()):
            out[f"{cs:02x}/{ci:02x}"] = {
                "cmdset": cs, "cmdset_name": cmdsets.get(cs, f"set{cs:02x}"),
                "cmd": ci, "cmd_name": cmd_label(by_id, cs, ci), "n": rec["n"],
                "app_to_robot": rec["app_to_robot"], "robot_to_app": rec["robot_to_app"],
                "cmd_types": {str(t): n for t, n in rec["types"].items()},
                "arg_lens": {str(k): v for k, v in rec["lens"].items()},
                "args": [p for p, _ in rec["args"].most_common(a.limit)],
            }
        json.dump(out, open(a.dump, "w"), indent=1)
        print(f"\nwrote {a.dump}")


if __name__ == "__main__":
    main()
