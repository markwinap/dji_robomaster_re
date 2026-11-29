#!/usr/bin/env python3
"""sw_v2_client.py — DJI RoboMaster S1 `sw_v2_proto` (UDP 10607) codec + client.

The S1's RoboMaster-app control channel is UDP 10607, served by `dji_sw_uav`.
`dji_sw_uav` is only a thin monitor: the transport itself lives in
`libduml_frwk.so`, in the *slide window* (`wl`) module — source path
`dji/duml/framework/wl/wl_sw_v2.c`. Hence the name `sw_v2_proto`: it is DJI's
reliable-UDP sliding-window layer, not an encryption layer.

Wire format (all derived from the live capture and cross-checked against
`libduml_frwk.so`; see NOTES/14 §1.3):

  packet header, 8 bytes
    u8  len_lo                    total packet length, low byte
    u8  len_hi                    (len >> 8) & 0x3f | 0x80
    u8  0x44, 0x1d                constant on every packet in the capture
    u16 LE seq_field              13-bit seq in bits 3..15, 3-bit flags in 0..2
    u8  type                      1..5, see PKT_TYPES
    u8  xor                       XOR of bytes[0:7]   (SW_CheckSum)

  payload, per type
    1  R->P control/ack : 3 x {u16 tx_seq, u16 rx_seq, u32 nak} + u16 duml_len + frames
    4  P->R control/ack : same shape, duml_len usually 0 (keepalive)
    3  R->P reliable    : 1 x {u16 prev_seq, u16 cur_seq, u32 0} + u16 ctr + u16 0 + frames
    5  P->R reliable    : same shape as 3 -- this is where the app's DUML goes
    2  R->P stream      : u16 prev | u16 cur | u32 0 | u16 ctr | u16 x | H.264 bytes.
                          The H.264 is **plaintext Annex-B at 1280x720** and a slice
                          NAL runs straight across packet boundaries, so concatenate
                          body[12:] per link in capture order -- see --video.
                          The encoder has **no IDR frames**: 45-frame rolling intra
                          refresh, and slice geometry varies -- see --analyze.

  DUML v2 frame, 10-byte header (NOT the 11-byte v1 header of NOTES/14 §2)
    u8 0x55 | u8 len | u8 0x04 | u8 flags | u8 from | u8 to
    u16 LE seq | u8 cmd_set | u8 cmd_id | payload | u16 LE crc

  crc = reflected CRC-16/CCITT (poly 0x1021 -> 0x8408), init 0x3692, xorout 0,
        over frame[0:len-2].  Seed confirmed by duss_util_crc16_append(.., 0x3692).

Validated against a 26 336-packet live capture:
  * XOR header checksum: 26336 / 26336 packets, 0 mismatch
  * DUML frame CRC:      1898 / 1898 frames, 0 bad
  * P->R type-5 packets re-encoded byte-for-byte from parsed fields: 62 / 62
  * type-2 payload: 20108 / 20108 bodies parsed, and the concatenation decodes as
    1280x720 H.264 in FFmpeg's decoder

Captures on this transport MUST use `tcpdump -s 0`.  With the default snaplen the
bulk 1472-byte type-2 packets are cut to 470 bytes, and a parser that insists the
declared length match the bytes on disk throws away the whole video stream.  That
is exactly how an earlier revision of this tool concluded the media was encrypted.

-----
  tools/sw_v2_client.py --selftest CAPTURE.pcap      validate the codec offline
  tools/sw_v2_client.py --video CAPTURE.pcap --video-out out   write out_link####.h264
  tools/sw_v2_client.py --host 192.168.1.172 --decode   listen + decode robot traffic
  tools/sw_v2_client.py --host 192.168.1.172 --send 00.01   send a DUML request
  tools/sw_v2_client.py --host 192.168.1.172 --manage --record-video live --seconds 20
                                               live-capture the H.264 to live_link####.h264
"""

from __future__ import annotations

import argparse
import collections
import functools
import operator
import random
import re
import socket
import struct
import sys
import time

# u16 at header offset 2 is a per-link id handed to the header builder as
# param_5 (FUN_0005413c).  The app runs two slide-window sessions on the same
# UDP pair: 0x1d44 carries the DUML control traffic, 0x71ec the media/stream one.
LINK_ID = 0x441D
LINK_ID_MEDIA = 0x71EC
MAGIC = b"\x44\x1d"
SYNC = 0x55
PROTO = 0x04
CRC_POLY_REF = 0x8408
CRC_INIT = 0x3692
HDR_LEN = 8

# Packet types, from the capture: 4116 / 20108 / 18 / 2032 / 62 occurrences.
T_R2P_CONTROL = 1
T_R2P_STREAM = 2
T_R2P_RELIABLE = 3
T_P2R_CONTROL = 4
T_P2R_RELIABLE = 5
PKT_TYPES = {
    T_R2P_CONTROL: "R->P control/ack",
    T_R2P_STREAM: "R->P stream",
    T_R2P_RELIABLE: "R->P reliable",
    T_P2R_CONTROL: "P->R control/ack",
    T_P2R_RELIABLE: "P->R reliable",
}

HOST_IDS = {
    0x01: "air/robot",
    0x02: "mobile",
    0x09: "dji_hdvt_uav",
    0x03: "dji_mw_uav",
    0x04: "dji_came_uav",
}

# H.264 nal_unit_type values seen on the wire.
NAL_TYPES = {1: "non-IDR", 5: "IDR", 6: "SEI", 7: "SPS", 8: "PPS", 9: "AUD",
             10: "EOS", 11: "FILL", 12: "SPSEXT", 13: "SPEXT", 14: "PREFIX",
             15: "SUBSPS", 20: "TCO", 21: "UNV21", 22: "UNV22", 23: "UNV23",
             24: "STAP-A", 25: "STAP-B", 26: "FU-A", 27: "FU-B"}


# ----------------------------------------------------------------------------- CRC
def _crc_table():
    tbl = []
    for b in range(256):
        c = b
        for _ in range(8):
            c = (c >> 1) ^ CRC_POLY_REF if c & 1 else c >> 1
        tbl.append(c)
    return tbl


_CRC_TABLE = _crc_table()


def crc16(data: bytes, init: int = CRC_INIT) -> int:
    """Reflected CRC-16/CCITT used by DUML (poly 0x1021 -> 0x8408, init 0x3692)."""
    crc = init
    for b in data:
        crc = (crc >> 8) ^ _CRC_TABLE[(crc ^ b) & 0xFF]
    return crc


def xor8(data: bytes) -> int:
    """SW_CheckSum @ 0x00053e7c: plain XOR of the bytes."""
    return functools.reduce(operator.xor, data, 0)


# --------------------------------------------------------------- seq_field helpers
def seq_field(seq13: int, flags: int = 0) -> int:
    """The u16 at header offset 4: 13-bit counter in bits 3..15, 3 flag bits below.

    libduml_frwk compares these with `& 0xfff8` and `>> 3` and masks differences
    with `& 0x1fff`, so the counter space is 8192 and it wraps modulo 8192.
    """
    return ((seq13 & 0x1FFF) << 3) | (flags & 0x07)


def seq_of(field: int) -> int:
    return (field >> 3) & 0x1FFF


# ------------------------------------------------------------------- DUML frames
def build_frame(cmd_set: int, cmd_id: int, payload: bytes = b"",
                src: int = 0x02, dst: int = 0x09, seq: int = 0,
                flags: int = 0x20) -> bytes:
    body = bytes([SYNC, 0, PROTO, flags, src, dst]) + struct.pack("<H", seq & 0xFFFF)
    body += bytes([cmd_set, cmd_id]) + payload
    body = body[:1] + bytes([len(body) + 2]) + body[2:]
    return body + struct.pack("<H", crc16(body))


def parse_frames(buf: bytes):
    """Yield (dict, consumed) for every DUML v2 frame at the head of buf."""
    i = 0
    while i + 4 <= len(buf):
        if buf[i] != SYNC:
            return
        ln = buf[i + 1]
        if ln < 10 or i + ln > len(buf):
            return
        frame = buf[i:i + ln]
        want = struct.unpack_from("<H", frame, ln - 2)[0]
        yield {
            "len": ln,
            "proto": frame[2],
            "flags": frame[3],
            "from": frame[4],
            "to": frame[5],
            "seq": struct.unpack_from("<H", frame, 6)[0],
            "cmd_set": frame[8],
            "cmd_id": frame[9],
            "payload": frame[10:ln - 2],
            "crc_ok": crc16(frame[:-2]) == want,
        }, ln
        i += ln


# ------------------------------------------------------------- manage handshake
# The slide-window session is created on the robot only by a *manage request*:
# type byte with & 0x7f == 0, seq_field 0, and a 40-byte parameter block.
# SW_Pro_Uav_Manage_Recv_Deal @ 0x54f28 checks, in order:
#   len >= 8, SW_CheckSum(bytes[0:7]) == bytes[7],
#   (bytes[1] & 0xc0) == 0x80, declared length == received length,
#   (bytes[6] & 0x7f) == 0
# and only then allocates the 0x94-byte peer session.  Packets of any other type
# from a peer with no session are dropped silently -- that is why our earlier
# type-4/type-5 probes produced no reply at all.
#
# Captured from the real app (hs.pcap, 48 B, link id 0x71ec):
#   3080ec71 0000 00 2d | 608f 64006400 c0051400 0064 00 64006400 c0051400 000064 00
#                        6400 c0051400 0064 00 01 01 0401 02
# Layout, from SW_Pro_Gnd_Manage_Send_Req @ 0x54194 (payload = conn+0x72, then
# three 11-byte channel configs at conn+0x24/0x34/0x44, then flags):
#   u16 initial reliable seq_field (random, from SW_Get_Random)
#   3 x { u32, u32, u16, u8 }      per-channel QoS/window config
#                                 (0x64=100, 0x5c0=1472 MTU, 0x14=20 window)
#   u8, u8                        conn+0x4e, conn+0x4f
#   u8 mode                       0 -> header type 0x80, else type 0x00
#   u16, u8                       optional extra (present when mode != 0)
MANAGE_TAIL = bytes.fromhex("64006400c005140000640064006400c005140000640014006400c00514000064000101040102")
T_MANAGE = 0x00
T_MANAGE_ALT = 0x80

# The app's manage request for the *media* link (0x71ec) is byte-identical to the
# control one apart from link_id and the random seq_field — same QoS tail.  Verified
# by --selftest against the capture.

# Type-2 stream bodies start with the same 12-byte reliable-style prefix as a
# type-5 body: {u16 prev_seq_field, u16 cur_seq_field, u32 0, u16 ctr, u16 x}.
# What follows is **plain Annex-B H.264** -- see NOTES/14 1.4.  The
# 00 00 00 01 09 10 sequence that often ends a body is not a framing delimiter,
# it is an AUD NAL (nal_unit_type 9) that happens to sit at the end.
AUD_DELIM = bytes.fromhex("000000010910")
STREAM_HDR_LEN = 12


def parse_stream_body(body: bytes):
    """Split a type-2 stream body into its 12-byte prefix and its H.264 payload.

    Returns None when the body is too short to hold the prefix.
    """
    if len(body) < STREAM_HDR_LEN:
        return None
    prev, cur, zero, ctr, x = struct.unpack_from("<HHIHH", body, 0)
    payload = body[STREAM_HDR_LEN:]
    return {"prev": prev, "cur": cur, "zero": zero, "ctr": ctr, "x": x,
            "payload": payload, "aud_tail": payload.endswith(AUD_DELIM)}


def h264_signature(payload: bytes):
    """Evidence that `payload` is Annex-B H.264 rather than random data.

    A NAL header byte has forbidden_zero_bit as its top bit, which the standard
    requires to be 0.  Random bytes set it about half the time, so a long run of
    start codes whose following byte has the bit clear is a decisive test.
    """
    out = {"start_codes": 0, "forbidden_bit_set": 0, "types": {},
           "emulation_bytes": 0}
    i = 0
    while True:
        j = payload.find(b"\x00\x00\x00\x01", i)
        if j < 0 or j + 4 >= len(payload):
            break
        b = payload[j + 4]
        out["start_codes"] += 1
        if b & 0x80:
            out["forbidden_bit_set"] += 1
        else:
            out["types"][b & 0x1F] = out["types"].get(b & 0x1F, 0) + 1
        i = j + 4
    out["emulation_bytes"] = payload.count(b"\x00\x00\x03")
    return out


def build_manage(link_id: int, seqf: int, tail: bytes = MANAGE_TAIL,
                 ptype: int = T_MANAGE) -> bytes:
    payload = struct.pack("<H", seqf & 0xFFFF) + tail
    total = HDR_LEN + len(payload)
    hdr = bytes([total & 0xFF, ((total >> 8) & 0x3F) | 0x80])
    hdr += struct.pack("<H", link_id & 0xFFFF) + b"\x00\x00" + bytes([ptype])
    return hdr + bytes([xor8(hdr)]) + payload


# ---------------------------------------------------------------- sw_v2 wrapper
def _hdr(total: int, seqf: int, ptype: int, link_id: int = LINK_ID) -> bytes:
    hdr = bytes([total & 0xFF, ((total >> 8) & 0x3F) | 0x80])
    hdr += struct.pack("<H", link_id & 0xFFFF)
    hdr += struct.pack("<H", seqf & 0xFFFF) + bytes([ptype])
    return hdr + bytes([xor8(hdr)])


def build_control(seqf: int, channels=((0, 0, 0), (0, 0, 0), (0, 0, 0)),
                  frames: bytes = b"", ptype: int = T_P2R_CONTROL,
                  link_id: int = LINK_ID) -> bytes:
    """Type 1 / 4: three per-channel {tx_seq, rx_seq, nak} slots, then u16 duml_len."""
    body = b"".join(struct.pack("<HHI", a & 0xFFFF, b_ & 0xFFFF, n & 0xFFFFFFFF)
                    for a, b_, n in channels)
    body += struct.pack("<H", len(frames))
    total = HDR_LEN + len(body) + len(frames)
    return _hdr(total, seqf, ptype, link_id) + body + frames


def build_reliable(seqf: int, prev_seqf: int, ctr: int, frames: bytes,
                   ptype: int = T_P2R_RELIABLE, link_id: int = LINK_ID,
                   rel_x: int = 0) -> bytes:
    """Type 3 / 5: one {prev_seq, cur_seq, 0} slot, then u16 ctr + u16 rel_x, frames.

    In the capture every P->R type-5 packet has cur_seq == header seq and
    prev_seq == header seq - 8 (i.e. the 13-bit counter stepped by one).
    """
    body = struct.pack("<HHI", prev_seqf & 0xFFFF, seqf & 0xFFFF, 0)
    body += struct.pack("<HH", ctr & 0xFFFF, rel_x & 0xFFFF)
    total = HDR_LEN + len(body) + len(frames)
    return _hdr(total, seqf, ptype, link_id) + body + frames


def parse_packet(raw: bytes):
    """Decode one sw_v2 packet, or None if it is not one.

    A capture whose snaplen is below the wire size yields packets whose declared
    length exceeds the bytes on disk.  Those are still sw_v2 packets: the header
    checksum covers only the 8-byte header, so it still validates.  They come
    back with `truncated` set and no `frames`, because the body is cut.

    Rejecting them instead is a real trap -- in hs.pcap 16613 of 20779
    robot->client packets are truncated 1472-byte type-2 packets, and they are
    the entire video stream.  Discarding them makes the transport look like a
    trickle of control traffic and hides 7.5 MB of H.264.
    """
    if len(raw) < HDR_LEN or (raw[1] & 0xC0) != 0x80:
        return None
    total = (raw[0] & 0xFF) | ((raw[1] & 0x3F) << 8)
    if xor8(raw[:7]) != raw[7]:
        return None
    seqf = struct.unpack_from("<H", raw, 4)[0]
    ptype = raw[6]
    body = raw[HDR_LEN:]
    out = {"total": total, "link_id": struct.unpack_from("<H", raw, 2)[0],
           "seq_field": seqf, "seq": seq_of(seqf),
           "seq_flags": seqf & 7, "type": ptype, "body": body,
           "truncated": total != len(raw)}
    if out["truncated"]:
        out["frames"] = b""
        return out
    if ptype in (T_R2P_CONTROL, T_P2R_CONTROL):
        if len(body) < 10:
            return None
        # The channel count is negotiated, not fixed: 3 is the norm, but 4-slot
        # packets exist.  Solve for n from the invariant that the declared
        # duml_len must equal the bytes left after the length field.
        n = next((k for k in range(1, 9)
                  if len(body) >= 8 * k + 2
                  and struct.unpack_from("<H", body, 8 * k)[0] == len(body) - 8 * k - 2), 3)
        out["channels"] = sum((struct.unpack_from("<HHI", body, 8 * i)
                               for i in range(n)), ())
        out["n_channels"] = n
        out["duml_len"] = struct.unpack_from("<H", body, 8 * n)[0]
        out["frames"] = body[8 * n + 2:]
    elif ptype in (T_R2P_RELIABLE, T_P2R_RELIABLE):
        if len(body) < 12:
            return None
        out["prev_seq_field"], out["cur_seq_field"] = struct.unpack_from("<HH", body, 0)
        out["ctr"], out["rel_x"] = struct.unpack_from("<HH", body, 8)
        out["frames"] = body[12:]
    else:
        out["frames"] = b""
    return out


# --------------------------------------------------------------------- selftest
def selftest(pcap: str) -> int:
    try:
        from scapy.all import rdpcap, UDP
    except ImportError:
        print("scapy is required for --selftest (pip install scapy)", file=sys.stderr)
        return 2

    pkts = rdpcap(pcap)
    st = {"udp": 0, "sw": 0, "trunc": 0, "bad_xor": 0,
          "frames": 0, "crc_ok": 0, "crc_bad": 0,
          "stream_ok": 0, "stream_bad": 0, "media_manage": 0}
    types = {}
    shapes = {}
    video = {}          # link_id -> [payload bytes], capture order
    rt_ok = rt_bad = ct_ok = ct_bad = 0
    for p in pkts:
        if UDP not in p:
            continue
        u = p[UDP]
        if 10607 not in (u.sport, u.dport):
            continue
        raw = bytes(u.payload)
        st["udp"] += 1
        if len(raw) >= HDR_LEN and (raw[1] & 0xC0) == 0x80:
            total = (raw[0] & 0xFF) | ((raw[1] & 0x3F) << 8)
            if total != len(raw):
                st["trunc"] += 1
            elif xor8(raw[:7]) != raw[7]:
                st["bad_xor"] += 1
        w = parse_packet(raw)
        if not w:
            continue
        st["sw"] += 1
        types[w["type"]] = types.get(w["type"], 0) + 1

        # stream framing + the H.264 signature (NOTES/14 1.4)
        if w["type"] == T_R2P_STREAM:
            s = parse_stream_body(w["body"])
            if s:
                st["stream_ok"] += 1
                video.setdefault(w["link_id"], []).append(s["payload"])
            else:
                st["stream_bad"] += 1
        if not (w["type"] & 0x7f) and w["link_id"] == LINK_ID_MEDIA \
                and raw[10:] == MANAGE_TAIL:
            st["media_manage"] += 1

        # byte-for-byte re-encode check, P->R only (we control that direction)
        if u.dport == 10607 and not w["truncated"] and w["type"] == T_P2R_RELIABLE:
            rebuilt = build_reliable(w["seq_field"], w["prev_seq_field"], w["ctr"],
                                     w["frames"], link_id=w["link_id"],
                                     rel_x=w["rel_x"])
            if rebuilt == raw:
                rt_ok += 1
            else:
                rt_bad += 1
        if u.dport == 10607 and not w["truncated"] and w["type"] == T_P2R_CONTROL:
            ch = w["channels"]
            n = w["n_channels"]
            rebuilt = build_control(w["seq_field"],
                                    tuple((ch[3 * i], ch[3 * i + 1], ch[3 * i + 2])
                                          for i in range(n)),
                                    w["frames"], link_id=w["link_id"])
            if rebuilt == raw:
                ct_ok += 1
            else:
                ct_bad += 1

        for fr, _ in parse_frames(w.get("frames", b"")):
            if fr["proto"] != PROTO:
                continue
            st["frames"] += 1
            if fr["crc_ok"]:
                st["crc_ok"] += 1
                key = (fr["from"], fr["to"], fr["cmd_set"], fr["cmd_id"])
                shapes[key] = shapes.get(key, 0) + 1
            else:
                st["crc_bad"] += 1

    print(f"UDP packets on 10607   : {st['udp']}")
    print(f"sw_v2 packets decoded  : {st['sw']}")
    print(f"truncated by snaplen   : {st['trunc']}   (declared length > bytes on disk)")
    print(f"header XOR failures    : {st['bad_xor']}")
    print(f"DUML frames            : {st['frames']}   CRC ok: {st['crc_ok']}"
          f"   bad: {st['crc_bad']}")
    print(f"P->R type-5 byte-exact re-encode: {rt_ok} ok, {rt_bad} bad")
    print(f"P->R type-4 byte-exact re-encode: {ct_ok} ok, {ct_bad} bad")
    print(f"type-2 stream bodies: {st['stream_ok']} parsed, {st['stream_bad']} too short")
    print(f"media-link manage requests (link 0x71ec, same QoS tail): "
          f"{st['media_manage']}")
    print("\ntype-2 payload, per link, concatenated in capture order:")
    h264_ok = True
    for lid in sorted(video):
        blob = b"".join(video[lid])
        sig = h264_signature(blob)
        types_ = " ".join(f"{NAL_TYPES.get(t, hex(t))}x{n}"
                          for t, n in sorted(sig["types"].items()))
        print(f"  link 0x{lid:04x}: {len(video[lid]):6d} bodies, {len(blob):9d} B")
        print(f"    start codes {sig['start_codes']}, forbidden_zero_bit set "
              f"{sig['forbidden_bit_set']}, emulation-prevention bytes "
              f"{sig['emulation_bytes']}")
        print(f"    NAL types: {types_}")
        # Random data sets forbidden_zero_bit on ~half of its start codes.  A
        # handful can still appear in a genuine stream when a truncation gap
        # manufactures a false start code, so assert on the ratio, not the count.
        if sig["start_codes"] < 10 or sig["forbidden_bit_set"] * 20 > sig["start_codes"]:
            h264_ok = False
            print("    !! not Annex-B H.264")
    print("\npacket types:")
    for t, n in sorted(types.items()):
        print(f"  type {t} {PKT_TYPES.get(t, '?'):<20s} x{n}")
    print("\ncmd_set/cmd_id seen (from -> to):")
    for (src, dst, cs, cid), n in sorted(shapes.items(), key=lambda x: -x[1])[:20]:
        print(f"  {HOST_IDS.get(src, hex(src)):>14s} -> {HOST_IDS.get(dst, hex(dst)):<14s}"
              f"  set=0x{cs:02x} id=0x{cid:02x}  x{n}")
    good = (st["crc_ok"] and not st["crc_bad"] and not st["bad_xor"]
            and not rt_bad and not ct_bad and st["stream_ok"] and h264_ok)
    return 0 if good else 1


# ------------------------------------------------------------------ video extraction
def extract_video(pcap: str, out_prefix: str | None = None) -> dict:
    """Reassemble the type-2 H.264 streams in a pcap, one stream per link id.

    Packets are concatenated in capture order, which is the sender's order.  A
    capture with a short snaplen holds only the head of each 1472-byte packet,
    so the result is a valid Annex-B stream with holes: a decoder still finds
    the parameter sets and decodes partial frames.  Capture with `tcpdump -s 0`
    for a clean file.  Returns {link_id: (bytes, stats)}.
    """
    try:
        from scapy.all import rdpcap, UDP
    except ImportError:
        print("scapy is required for --video (pip install scapy)", file=sys.stderr)
        return {}
    streams = {}
    for p in rdpcap(pcap):
        if UDP not in p:
            continue
        u = p[UDP]
        if 10607 not in (u.sport, u.dport):
            continue
        w = parse_packet(bytes(u.payload))
        if not w or w["type"] != T_R2P_STREAM:
            continue
        s = parse_stream_body(w["body"])
        if s:
            streams.setdefault(w["link_id"], []).append(s["payload"])
    out = {}
    for lid, parts in sorted(streams.items()):
        blob = b"".join(parts)
        sig = h264_signature(blob)
        out[lid] = (blob, sig)
        print(f"link 0x{lid:04x}: {len(parts)} type-2 bodies, {len(blob)} B, "
              f"{sig['start_codes']} start codes "
              f"({sig['forbidden_bit_set']} with forbidden_zero_bit set), "
              f"SPS x{sig['types'].get(7, 0)} PPS x{sig['types'].get(8, 0)} "
              f"IDR x{sig['types'].get(5, 0)} non-IDR x{sig['types'].get(1, 0)}")
        if out_prefix:
            path = f"{out_prefix}_link{lid:04x}.h264"
            with open(path, "wb") as fh:
                fh.write(blob)
            print(f"  wrote {path}")
    return out


# ------------------------------------------------------- recorded-stream analysis
def _unescape(nal: bytes) -> bytes:
    """Undo emulation_prevention_three_byte so slice headers can be bit-read."""
    out = bytearray()
    i = 0
    while i < len(nal):
        if i + 2 < len(nal) and nal[i] == 0 and nal[i + 1] == 0 and nal[i + 2] == 3:
            out += nal[i:i + 2]
            i += 3
        else:
            out.append(nal[i])
            i += 1
    return bytes(out)


class _BitReader:
    """Big-endian bit cursor, enough for H.264 slice headers."""

    def __init__(self, buf: bytes):
        self.buf, self.pos = buf, 0

    def u(self, n: int) -> int:
        v = 0
        for _ in range(n):
            v = (v << 1) | ((self.buf[self.pos >> 3] >> (7 - (self.pos & 7))) & 1)
            self.pos += 1
        return v

    def ue(self) -> int:
        zeros = 0
        while self.u(1) == 0:
            zeros += 1
        return (1 << zeros) - 1 + self.u(zeros) if zeros else 0


SLICE_TYPES = {0: "P", 1: "B", 2: "I", 3: "SP", 4: "SI",
               7: "P", 8: "B", 9: "I", 10: "SP", 11: "SI"}


def analyze_h264(path: str) -> dict:
    """Report the encoder parameters of a recorded Annex-B stream.

    This is how NOTES/14 1.4.2 was established, and it needs no external decoder.
    Two surprises.  The S1 camera emits **no IDR frames at all**: its 45-frame GOP
    is a rolling intra refresh that walks one of the five slices per frame to
    slice_type=I, so a third-party client can join mid-stream and decode
    immediately, and any error is swept out inside 1.8 s.  The cost is that there
    is no keyframe to synchronise on -- wait for SPS/PPS (re-sent every 45
    frames), never for an IDR.  Second, the slice geometry is not constant: the
    steady-state frames carry 3 slices (first_mb 0/1200/2400) while the 5 frames
    of each refresh carry 5 slices (0/720/1440/2160/2880), so a receiver cannot
    assume a fixed slice count.
    """
    blob = open(path, "rb").read()
    starts = [m.start() for m in re.finditer(b"\x00\x00\x01", blob)]
    nals = []
    for i, p in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(blob)
        nals.append((blob[p + 3] & 0x1F, _unescape(blob[p + 4:end])))
    kinds = collections.Counter(t for t, _ in nals)

    # slice headers: first_mb_in_slice starts a frame, so it also gives the
    # slice count per frame without needing a decoder
    frames: list[list[str]] = []
    frame_geo: list[list[int]] = []
    frame_nums: list[int] = []
    for t, body in nals:
        if t not in (1, 5):
            continue
        br = _BitReader(body)
        first_mb, stype = br.ue(), br.ue()
        br.ue()                      # pic_parameter_set_id
        frame_nums.append(br.u(4))   # frame_num, log2_max_frame_num = 4
        if first_mb == 0:
            frames.append([])
            frame_geo.append([])
        if frames:
            frames[-1].append(SLICE_TYPES.get(stype, str(stype)))
            frame_geo[-1].append(first_mb)
    per_frame = collections.Counter(len(f) for f in frames)
    mb_steps = collections.Counter()
    for t, body in nals:
        if t in (1, 5):
            mb_steps[_BitReader(body).ue()] += 1

    # rolling refresh: which slice index goes intra, and how often
    intra_at = collections.defaultdict(list)
    for fi, f in enumerate(frames):
        for si, st in enumerate(f):
            if st in ("I", "SI"):
                intra_at[si].append(fi)
    cycle = None
    if intra_at:
        first = min(intra_at.values(), key=lambda v: (len(v) < 2, v[0] if v else 0))
        if len(first) > 1:
            cycle = first[1] - first[0]

    sps = next((b for t, b in nals if t == 7), None)
    prof = lvl = None
    if sps:
        # SPS RBSP: profile_idc, constraint_set flags, level_idc, ...
        prof, lvl = sps[0], sps[2]
    # slice geometry is not constant: the 3-slice frames use a different
    # first_mb_in_slice stride from the 5-slice refresh frames
    geom = collections.defaultdict(collections.Counter)
    for fi, f in enumerate(frames):
        geom[len(f)][tuple(frame_geo[fi])] += 1
    stats = {
        "bytes": len(blob), "nals": len(nals), "kinds": dict(kinds),
        "frames": len(frames), "slices_per_frame": dict(per_frame),
        "mb_offsets": dict(mb_steps), "idr": kinds.get(5, 0),
        "intra_slices": sum(len(v) for v in intra_at.values()),
        "refresh_cycle": cycle, "sps_profile": prof, "sps_level": lvl,
        "frame_num_distinct": len(set(frame_nums)),
        "geometry": {k: dict(v) for k, v in geom.items()},
    }
    print(f"{path}: {len(blob):,} B, {len(nals)} NALs, {len(frames)} frames")
    print(f"  SPS profile_idc={prof and hex(prof)} level_idc={lvl and hex(lvl)} "
          f"({'Main' if prof == 0x4D else '?'} @ {lvl / 10 if lvl else '?'}), "
          f"frame_num distinct={stats['frame_num_distinct']}")
    print(f"  slices/frame={dict(per_frame)}")
    for nf in sorted(geom):
        print(f"    {nf} slices -> first_mb_in_slice {sorted(geom[nf])} "
              f"(x{max(geom[nf].values())} frames)")
    print(f"  IDR NALs={stats['idr']}  intra slices={stats['intra_slices']} "
          f"-> {'ROLLING intra refresh' if not stats['idr'] and cycle else 'keyframe GOP'}"
          + (f", cycle={cycle} frames = {cycle / 25:.2f}s" if cycle else ""))
    for si in sorted(intra_at):
        print(f"    slice {si} intra at frames {intra_at[si][:8]}")
    return stats


# ------------------------------------------------------------------ live client
class Client:
    """Minimal slide-window client: fresh session, random initial counters."""

    def __init__(self, host: str, port: int = 10607, sport: int = 0,
                 seq13: int | None = None, ctr: int | None = None,
                 link_id: int = LINK_ID):
        self.host, self.port = host, port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if sport:
            self.sock.bind(("", sport))
        self.sock.settimeout(3.0)
        self.link_id = link_id
        # A brand-new peer starts from zero on the robot, so keep the first
        # counter small and non-zero: the window test rejects a zero delta.
        self.seq13 = seq13 if seq13 is not None else 1
        self.prev_seqf = seq_field(self.seq13)
        self.ctr = ctr if ctr is not None else random.randrange(1, 0x400)
        self.frames_sent = 0
        self.manage_seqf = seq_field(random.randrange(1, 0x2000))
        # media link (0x71ec) keeps its own window, independent of the control link
        self.media_seq13 = random.randrange(1, 0x2000)
        self.media_seqf = seq_field(self.media_seq13)
        self.media_prev = self.media_seqf
        self.media_ctr = (self.media_seq13 >> 3) & 0xFFFF
        # robot's per-channel {tx,rx} counters, echoed back in our acks
        self.robot_channels = [(0, 0, 0), (0, 0, 0), (0, 0, 0)]
        # last type-2 seq_field received per link: this is what the app puts in
        # ack channel slot 0, and it is what keeps the stream flowing (see below)
        self.rx_stream: dict[int, int] = {}
        # set by --record-video: link_id -> [H.264 payload], filled by _show
        self.video_out = None
        self.video = {}
        # set by --pcap: path of a pcap holding every packet we sent and received
        self.pcap_path: str | None = None
        self._pcap: Any = None

    def _pcap_write(self, data: bytes, src: str, dst: str, sport: int, dport: int):
        """Log one datagram to --pcap, rebuilt as IP/UDP so tcpdump can read it."""
        if self.pcap_path is None:
            return
        from scapy.all import IP, PcapWriter, Raw, UDP  # noqa: PLC0415
        if self._pcap is None:
            self._pcap = PcapWriter(self.pcap_path, sync=True)
        self._pcap.write(IP(src=src, dst=dst)
                         / UDP(sport=sport, dport=dport) / Raw(load=data))

    def _tx(self, pkt: bytes):
        """Send one packet on the session socket, logging it if --pcap is set."""
        self.sock.sendto(pkt, (self.host, self.port))
        local = self.sock.getsockname()
        self._pcap_write(pkt, local[0], self.host, local[1], self.port)

    def manage(self, tail: bytes = MANAGE_TAIL, ptype: int = T_MANAGE) -> bytes:
        """Open the session: the robot allocates peer state only for this.

        Confirmed live: the robot answers with a 9-byte type-0 ack whose single
        payload byte is 01, then adopts our seq_field as the starting counter of
        all three channels and begins streaming.  Every later packet must stay
        inside the window of that counter, so seed our state from it.
        """
        pkt = build_manage(self.link_id, self.manage_seqf, tail, ptype)
        self._tx(pkt)
        base = seq_of(self.manage_seqf)
        self.seq13 = (base + 1) & 0x1FFF
        self.prev_seqf = self.manage_seqf
        self.ctr = (base >> 3) & 0xFFFF
        return pkt

    def _ack_channels(self, link_id: int | None = None) -> list:
        """Channel slots to put in our acks.

        This is the flow control, and missing it is why a third-party client
        stalls after ~100 packets.  In hs.pcap the app's slot 0 is not a copy of
        the robot's slot 0: it is the seq_field of the last type-2 packet it has
        received on that link, in both the tx and rx half.  The stream's own
        seq_field advances by exactly 8 per packet.

        Live, the window is 99 packets and the discipline is strict stop-and-wait:
        with no acks at all the robot delivers exactly 99 type-2 packets in 3.8 s
        and then goes silent for the rest of the session.  Across every ack of a
        reference run the sequence numbers it had sent beyond our last ack was
        exactly 0, and each ack advanced slot 0 by a mean of 776 seqs = 97 packets.
        So our ack *rate* is the throttle and the encoder rate-controls to it:
        1 ack/s gives 94 pkt/s and 1.0 Mbit/s, 10 ack/s gives 188 pkt/s and
        2.0 Mbit/s, both at 25 fps -- the robot spends the extra bandwidth on
        bits per frame (4442 B/frame vs 8868 B/frame), not on more frames.
        Echo the robot's own slots instead (as our first clients did) and you get
        one window and then silence.

        Slots 1 and 2 stay the robot's own values, which is what the app does.
        """
        lid = self.link_id if link_id is None else link_id
        ch = [list(t) for t in self.robot_channels]
        rx = self.rx_stream.get(lid)
        if ch and rx is not None:
            ch[0][0] = ch[0][1] = rx
        return [tuple(c) for c in ch]

    def send(self, cmd_set: int, cmd_id: int, payload: bytes = b"",
             dst: int = 0x09, src: int = 0x02, frame_seq: int | None = None,
             reliable: bool = False, flags: int = 0x20,
             link_id: int | None = None) -> bytes:
        """Carry a DUML request to the robot.

        The app puts ordinary requests in **type-4** packets: header seq_field 0,
        the three channel slots echoing the counters it last saw, then the frame.
        Type 5 is rarer (62 of 26 336 packets) and carries the buffer-name traffic.
        `link_id` overrides the session link — the app arms media on 0x71ec while
        its control traffic stays on 0x1d44, over one socket.
        """
        lid = self.link_id if link_id is None else link_id
        frame = build_frame(cmd_set, cmd_id, payload, src=src, dst=dst,
                            seq=self.frames_sent if frame_seq is None else frame_seq,
                            flags=flags)
        self.frames_sent += 1
        if reliable:
            seqf = seq_field(self.seq13)
            pkt = build_reliable(seqf, self.prev_seqf, self.ctr, frame,
                                 link_id=lid)
            self.prev_seqf = seqf
            self.seq13 = (self.seq13 + 1) & 0x1FFF
            self.ctr = (self.ctr + 1) & 0xFFFF
        else:
            pkt = build_control(0, self._ack_channels(lid), frame, link_id=lid)
        self._tx(pkt)
        return pkt

    def media_arm(self) -> list:
        """Replay the app's media-session arm, on the same socket.

        The app opens a second sw_v2 link (0x71ec) with its own manage request — same
        QoS tail as the control link, only link_id and the random seq_field differ —
        then sends two 0x40-cmdset frames to the media host 0x28 on type-5, on that
        link's own counter sequence.  The robot answers each as cmd_set|0x80 on
        type-3, and c0/00 returns the camera model string.  Live, this does NOT arm
        a separate media channel: the manage on 0x71ec creates a *second session
        link* and the robot streams video on it the same way it streams on 0x1d44.
        A bare manage on 0x1d44 already streams, so none of this is needed for the
        camera (NOTES/14 1.4).  The 0x71ec seen in hs.pcap is the app's second
        link, not a media-only link.
        """
        self.media_seq13 = random.randrange(1, 0x2000)
        self.media_seqf = seq_field(self.media_seq13)
        self.media_prev = self.media_seqf
        self.media_ctr = (self.media_seq13 >> 3) & 0xFFFF
        out = [build_manage(LINK_ID_MEDIA, self.media_seqf, MANAGE_TAIL, T_MANAGE)]
        self._tx(out[-1])
        for cmd_id, pay in ((0x00, b"\x01"), (0x3f, b"\xfe\x00")):
            frame = build_frame(0x40, cmd_id, pay, src=0x02, dst=0x28,
                                seq=self.frames_sent, flags=0x20)
            self.frames_sent += 1
            seqf = seq_field(self.media_seq13)
            out.append(build_reliable(seqf, self.media_prev, self.media_ctr,
                                      frame, link_id=LINK_ID_MEDIA))
            self.media_prev = seqf
            self.media_seq13 = (self.media_seq13 + 1) & 0x1FFF
            self.media_ctr = (self.media_ctr + 1) & 0xFFFF
            self._tx(out[-1])
        return out

    def keepalive(self) -> bytes:
        """Type-4 ack packet: our stream rx counter in slot 0, the robot's in 1-2."""
        pkt = build_control(seq_field(self.seq13), self._ack_channels(),
                            link_id=self.link_id)
        self.seq13 = (self.seq13 + 1) & 0x1FFF
        self._tx(pkt)
        return pkt

    def recv(self):
        raw, addr = self.sock.recvfrom(4096)
        local = self.sock.getsockname()
        self._pcap_write(raw, addr[0], local[0], addr[1], local[1])
        if len(raw) >= HDR_LEN and raw[6] == T_R2P_STREAM:
            # track the stream counter here, not only in _show, so a custom pump
            # that calls recv() directly still sends valid flow-control acks
            lid = struct.unpack_from("<H", raw, 2)[0]
            self.rx_stream[lid] = struct.unpack_from("<H", raw, 4)[0]
        return raw, addr

    def _show(self, raw: bytes, addr, show_all: bool = False):
        w = parse_packet(raw)
        if not w:
            if show_all:
                print(f"{addr[0]:<15s} raw[{len(raw)}] {raw[:24].hex()}")
            return
        ch = w.get("channels")
        if ch:
            n = w["n_channels"]
            self.robot_channels = [(ch[3 * i], ch[3 * i + 1], ch[3 * i + 2])
                                   for i in range(n)]
        if w["type"] == T_R2P_STREAM:
            s = parse_stream_body(w["body"])
            if s:
                if self.video_out is not None:
                    self.video.setdefault(w["link_id"], []).append(s["payload"])
                if not show_all:
                    return  # the robot floods 1472 B H.264 packets; skip by default
                print(f"{addr[0]:<15s} len={w['total']:4d} type=2   stream"
                      f"{' (media)' if w['link_id'] == LINK_ID_MEDIA else '':14s}"
                      f" link=0x{w['link_id']:04x} prev={s['prev']:<6d} cur={s['cur']:<6d}"
                      f" ctr={s['ctr']:<6d} x={s['x']:<5d}"
                      f" payload={len(s['payload'])}B h264"
                      f"{' [truncated capture]' if w['truncated'] else ''}")
            return
        print(f"{addr[0]:<15s} len={w['total']:4d} type={w['type']:<3d} "
              f"{PKT_TYPES.get(w['type'], 'manage' if not (w['type'] & 0x7f) else '?'):<20s}"
              f" link=0x{w['link_id']:04x} seq={w['seq']:<5d} "
              f"flags={w['seq_flags']}")
        for fr, _ in parse_frames(w.get("frames", b"")):
            print(f"    frame set=0x{fr['cmd_set']:02x} id=0x{fr['cmd_id']:02x} "
                  f"src=0x{fr['from']:02x} dst=0x{fr['to']:02x} seq={fr['seq']:<5d} "
                  f"crc={'ok' if fr['crc_ok'] else 'BAD'} pay={fr['payload'].hex()}")

    def listen(self, seconds: float = 10.0, show_all: bool = False,
               keepalive: float = 0.0, poll: tuple | None = None):
        """Receive for `seconds`, optionally refreshing the session as we go.

        The app sends a type-4 packet roughly as often as it sends a frame
        (2032 control packets for 1898 frames in the capture), so a silent
        client will probably be aged out.  `keepalive` is the interval in
        seconds; `poll` is a (cmd_set, cmd_id, payload) tuple to re-send.
        """
        end = time.time() + seconds
        next_tx = end
        if keepalive or poll:
            next_tx = time.time() + (keepalive or 0.1)
        while time.time() < end:
            now = time.time()
            if now >= next_tx:
                if poll:
                    self.send(*poll)
                else:
                    self.keepalive()
                next_tx = now + (keepalive or 0.1)
            try:
                raw, addr = self.recv()
            except socket.timeout:
                continue
            self._show(raw, addr, show_all)

    def stop_recording(self):
        """Write the recorded type-2 payloads, one Annex-B file per link."""
        if self.video_out is None:
            return
        for lid, parts in sorted(self.video.items()):
            blob = b"".join(parts)
            sig = h264_signature(blob)
            path = f"{self.video_out}_link{lid:04x}.h264"
            with open(path, "wb") as fh:
                fh.write(blob)
            print(f"recorded link 0x{lid:04x}: {len(parts)} type-2 bodies, "
                  f"{len(blob)} B, {sig['start_codes']} start codes "
                  f"({sig['forbidden_bit_set']} with forbidden_zero_bit set), "
                  f"SPS x{sig['types'].get(7, 0)} PPS x{sig['types'].get(8, 0)} "
                  f"non-IDR x{sig['types'].get(1, 0)} -> {path}")
        if not self.video:
            print("recorded nothing: the robot sent no type-2 stream packets")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", metavar="PCAP", help="validate the codec against a capture")
    ap.add_argument("--video", metavar="PCAP",
                    help="reassemble the type-2 H.264 streams in a capture; "
                         "writes one .h264 per link with --video-out")
    ap.add_argument("--video-out", metavar="PREFIX",
                    help="output prefix for --video (default: no file written)")
    ap.add_argument("--record-video", metavar="PREFIX",
                    help="live: record the type-2 H.264 during the session, "
                         "writing PREFIX_link####.h264 at the end")
    ap.add_argument("--analyze", metavar="H264", nargs="*",
                    help="report the encoder parameters of recorded Annex-B files "
                         "(profile/level, slices per frame, GOP, IDR vs rolling refresh)")
    ap.add_argument("--host", help="robot IP (AP mode 192.168.2.1, STA mode: discover it)")
    ap.add_argument("--port", type=int, default=10607)
    ap.add_argument("--sport", type=int, default=0, help="bind local port (app uses 10608)")
    ap.add_argument("--send", metavar="SET.ID", help="hex pair, e.g. 00.01 = device version")
    ap.add_argument("--payload", default="", help="hex payload for --send")
    ap.add_argument("--dst", type=lambda x: int(x, 0), default=0x09)
    ap.add_argument("--src", type=lambda x: int(x, 0), default=0x02)
    ap.add_argument("--seq13", type=int, default=None, help="initial 13-bit window counter")
    ap.add_argument("--ctr", type=int, default=None, help="initial reliable-message counter")
    ap.add_argument("--link-id", type=lambda x: int(x, 0), default=LINK_ID,
                    help="u16 link id at header offset 2 (0x1d44 control, 0x71ec media)")
    ap.add_argument("--manage", action="store_true",
                    help="send the manage request first: this is what makes the robot "
                         "allocate session state for our ip:port")
    ap.add_argument("--media", action="store_true",
                    help="open a second session link 0x71ec (manage + 40/00 + 40/3f to "
                         "0x28); NOT needed for video -- a bare --manage already streams")
    ap.add_argument("--pcap", metavar="OUT",
                    help="write every packet of the session to OUT (full length, "
                         "unlike a tcpdump capture with a snaplen limit)")
    ap.add_argument("--keepalive", type=float, default=0.0, metavar="SEC",
                    help="during --listen, send a type-4 ack every SEC seconds")
    ap.add_argument("--poll", action="store_true",
                    help="with --send, re-send the request every --keepalive seconds")
    ap.add_argument("--reliable", action="store_true",
                    help="carry the frame in a type-5 reliable packet instead of type-4")
    ap.add_argument("--listen", action="store_true", help="decode traffic for --seconds")
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--show-all", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest(a.selftest)
    if a.analyze:
        for path in a.analyze:
            analyze_h264(path)
        return 0
    if a.video:
        return 0 if extract_video(a.video, a.video_out) else 1
    if not a.host:
        ap.error("--host is required for live modes")

    c = Client(a.host, a.port, a.sport, seq13=a.seq13, ctr=a.ctr, link_id=a.link_id)
    if a.pcap:
        c.pcap_path = a.pcap
    if a.manage:
        pkt = c.manage()
        print(f"tx {len(pkt)}B manage  {pkt.hex()}")
        for _ in range(3):
            try:
                raw, addr = c.recv()
            except socket.timeout:
                print("  (no manage reply)")
                break
            print(f"  rx {len(raw)}B {raw.hex()}")
            c._show(raw, addr, a.show_all)
    if a.media:
        for pkt in c.media_arm():
            print(f"tx {len(pkt)}B media-arm  {pkt.hex()}")
        a.show_all = True
    poll = None
    if a.send:
        cs, cid = (int(x, 16) for x in a.send.lower().split("."))
        pay = bytes.fromhex(a.payload.replace(" ", "")) if a.payload else b""
        pkt = c.send(cs, cid, pay, dst=a.dst, src=a.src)
        print(f"tx {len(pkt)}B -> {a.host}:{a.port}  {pkt.hex()}")
        if a.poll:
            poll = (cs, cid, pay)
    interval = a.keepalive or (1.0 if poll else 0.0)
    if a.record_video:
        c.video_out = a.record_video
    c.listen(a.seconds, a.show_all, keepalive=interval, poll=poll)
    c.stop_recording()
    return 0


if __name__ == "__main__":
    sys.exit(main())
