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
import os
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
LEN_MARKER = 0x04        # frame byte 2: bit 10 of the 10-bit length, always set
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


CRC8_POLY_REF = 0x8C          # normal 0x31 -- same reflected family as the crc16
CRC8_INIT = 0x77              # DUSS_MB_PACKAGE_V1_CRCH_INIT


def _crc8_table():
    t = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ (CRC8_POLY_REF if c & 1 else 0)
        t.append(c)
    return bytes(t)


_CRC8_TABLE = _crc8_table()


def crc8(data: bytes, init: int = CRC8_INIT) -> int:
    """Header checksum over the first three frame bytes.

    Matches the firmware's table in dji_sdk_src/robomaster/duml_crc.py byte for
    byte, and 4122/4122 frames of a real app session carry it at offset 3.
    """
    crc = init
    for b in data:
        crc = _CRC8_TABLE[crc ^ b]
    return crc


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
#
# THE HEADER IS 11 BYTES, AND THE THREE BYTES AFTER THE SEQUENCE NUMBER ARE THE
# EASY PART TO GET WRONG.  From the firmware's own builder, `pack()` in
# dji_sdk_src/robomaster/duss_event_msg.py:113:
#
#   55 | len_lo | len_hi | crc8 | src | dst | seq16 | cmd_type | cmd_set | cmd_id | payload | crc16
#    0     1        2        3     4     5    6  7       8          9        10
#
#   byte 2  is not a protocol field: the length is 10 bits and bit 10 is always
#           set, so byte 2 == 0x04 for any frame under 256 bytes.  It looked like
#           a `proto` constant because it always was one.
#   byte 3  is crc8 over bytes 0..2 (init 0x77), NOT a flags byte.
#   byte 8  cmd_type: REQ 0x00, REQ+ack 0x40, ACK 0x80, ACK+ack 0xc0 -- this is
#           the byte that only ever showed 00/40/80/c0 in captures.
#   byte 9  cmd_set: 0x01 SPECIAL (the stick), 0x3f RM, 0x48 virtual bus,
#           0x02 camera, 0x07 wifi, 0x0a vision, 0x00 common.
#   byte 10 cmd_id: the command inside the set.
#
# This tool read the header as 10 bytes (cmd_set at 8, cmd_id at 9) and so did
# NOTES/14, which is why every command in a capture looked unnamed and why the
# stick frame seemed app-proprietary.  Read correctly, 00/01 is cmd_type REQ +
# cmd_set SPECIAL and the cmd_id behind it is 0x04 =
# DUSS_MB_CMD_SPECIAL_RM_CONTROL -- the stick frame is a documented SDK command.
# Verified on 4122/4122 frames of a real app session: byte 3 equals the crc8 in
# every frame, and the 10-bit length equals the frame length in every frame.
# packages/core/src/frame.ts and the 3DS port already had this right; this file
# did not.
CMD_TYPE_REQ = 0x00
CMD_TYPE_REQ_ACK = 0x40
CMD_TYPE_ACK = 0x80
CMD_TYPE_ACK_ACK = 0xC0
CMD_TYPE_NAMES = {CMD_TYPE_REQ: "REQ", CMD_TYPE_REQ_ACK: "REQ+ack",
                  CMD_TYPE_ACK: "ACK", CMD_TYPE_ACK_ACK: "ACK+ack"}
FRAME_HDR_LEN = 11


# The firmware's own vocabulary, read straight out of the Python SDK that ships on
# the robot.  Naming commands from these constants means a note can never drift from
# what the firmware calls them.
CMDSET_PY = os.path.join(os.path.dirname(__file__), "..",
                         "dji_sdk_src", "robomaster", "duml_cmdset.py")
# cmdset constant name -> prefix of its cmd constants, where they differ
CMD_PREFIX_ALIAS = {"VIRTUAL_BUS": "VBUS", "ROBOTIC_ARM": "ROBOTIC"}


def load_cmd_names(path: str = CMDSET_PY):
    """Parse the SDK constants into (number -> cmdset name, (set, id) -> cmd name)."""
    if not os.path.exists(path):
        return {}, {}
    text = open(path, encoding="utf-8", errors="replace").read()
    consts = {}
    for name, val in re.findall(r"^([A-Z][A-Z0-9_]*)\s*=\s*(0[xX][0-9a-fA-F]+|\d+)\s*$",
                                text, re.M):
        consts[name] = int(val, 0)
    cmdsets, prefixes = {}, {}
    for name, val in consts.items():
        if not name.startswith("DUSS_MB_CMDSET_"):
            continue
        short = name[len("DUSS_MB_CMDSET_"):]
        cmdsets[val] = short
        prefixes[val] = CMD_PREFIX_ALIAS.get(short, short)
    # The SDK file groups commands under `""" ... """` headers, and most of them do
    # NOT carry the cmdset name: the Common block defines `DUSS_MB_CMD_SAVE_PREF`,
    # the Camera block defines `DUSS_MB_CMD_HEARTBEAT`.  Matching on the set name
    # alone therefore named only 517 of 748 pairs, and the unnamed ids were exactly
    # the interesting ones (heartbeats, SAVE_PREF, TEST_MODE).  So work per block:
    # a block belongs to the set its unambiguously-prefixed names all agree on, or
    # else to the set named in its header ("WIFI command set").
    blocks = []                      # each: (header_text, [(rest, val), ...])
    cur = None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('"""'):
            cur = []
            blocks.append((s.strip('"').strip(), cur))
            continue
        m = re.match(r"^DUSS_MB_CMD_(\w+)\s*=\s*(0[xX][0-9a-fA-F]+|\d+)\s*$", s)
        if m and cur is not None:
            cur.append((m.group(1), int(m.group(2), 0)))

    def owner_sets(rest: str):
        """Sets whose prefix this name starts with, across the whole file."""
        return {num for num, pfx in prefixes.items() if pfx and rest.startswith(pfx + "_")}

    def header_set(header: str):
        """Set named in a block header, e.g. 'WIFI command set' -> WIFI."""
        h = header.upper()
        hits = {num for num, short in cmdsets.items()
                if len(short) > 2 and re.search(r"\b" + short + r"\b", h)}
        return next(iter(hits)) if len(hits) == 1 else None

    by_id = {}
    block_set = {}                   # block index -> set number, when identified
    for i, (header, blk) in enumerate(blocks):
        own = set()
        for rest, _ in blk:
            cand = owner_sets(rest)
            if len(cand) == 1:
                own |= cand
        if len(own) == 1:
            block_set[i] = next(iter(own))
        elif header_set(header) is not None:
            block_set[i] = header_set(header)
    # A block whose names carry no set prefix and whose header names no set is a
    # *continuation* of the block above it -- the SDK writes "below 3 defines added by
    # martin.wei" right after the set it extends.  Adopt the nearest preceding identified
    # block only when the set numbers ascend through the gap: the file lists RM (63) first
    # even though the enum order is ascending, so `"""Command ID code defination"""`
    # (DUSS_MB_CMD_INVALID) sits between RM and Common with a backwards step on both sides
    # and is left unnamed rather than guessed.  The one position-only guess this leaves is
    # `"""A9"""` (SET_CAM_FORMAT_MODE), which adopts DM368 -- nothing on the wire confirms
    # it, so treat that single name as inference, not fact.
    for i, (header, blk) in enumerate(blocks):
        if i in block_set or not blk:
            continue
        prev = next((block_set[j] for j in range(i - 1, -1, -1) if j in block_set), None)
        nxt = next((block_set[j] for j in range(i + 1, len(blocks)) if j in block_set), None)
        if prev is not None and (nxt is None or nxt > prev):
            block_set[i] = prev
    for i, (_header, blk) in enumerate(blocks):
        num = block_set.get(i)
        if num is None:
            continue
        for rest, val in blk:
            cand = owner_sets(rest)
            if len(cand) == 1:
                num2 = next(iter(cand))
            elif not cand:
                num2 = num
            else:
                continue             # prefix matches several sets: do not guess
            # Drop the block's own prefix so the label reads `RM/SHOOT_EVENT`, not
            # `RM/RM_SHOOT_EVENT` -- the old prefix-matching path did this, and the
            # doubled form is what the app-session table used to print.
            pfx = prefixes.get(num2, "")
            short = rest[len(pfx) + 1:] if pfx and rest.startswith(pfx + "_") else rest
            by_id.setdefault((num2, val), short)
    return cmdsets, by_id


def cmd_label(by_id: dict, cmd_set: int, cmd_id: int) -> str:
    return by_id.get((cmd_set, cmd_id)) or f"cmd{cmd_id:02x}"


def build_frame(cmd_set: int, cmd_id: int, payload: bytes = b"",
                src: int = 0x02, dst: int = 0x09, seq: int = 0,
                cmd_type: int = CMD_TYPE_REQ_ACK) -> bytes:
    body = bytes([SYNC, 0, 0, 0, src, dst]) + struct.pack("<H", seq & 0xFFFF)
    body += bytes([cmd_type, cmd_set, cmd_id]) + payload
    total = len(body) + 2                       # + crc16
    body = (body[:1] + bytes([total & 0xFF, 0x04 | (total >> 8)]) + body[3:])
    body = body[:3] + bytes([crc8(body[:3])]) + body[4:]
    return body + struct.pack("<H", crc16(body))


def parse_frames(buf: bytes):
    """Yield (dict, consumed) for every DUML v2 frame at the head of buf."""
    i = 0
    while i + FRAME_HDR_LEN <= len(buf):
        if buf[i] != SYNC:
            return
        ln = buf[i + 1] | ((buf[i + 2] & 0x03) << 8)
        if ln < FRAME_HDR_LEN + 2 or i + ln > len(buf):
            return
        frame = buf[i:i + ln]
        want = struct.unpack_from("<H", frame, ln - 2)[0]
        yield {
            "len": ln,
            "len_ok": bool(buf[i + 2] & 0x04),   # the always-set bit-10 marker
            "crc8_ok": crc8(frame[:3]) == frame[3],
            "from": frame[4],
            "to": frame[5],
            "seq": struct.unpack_from("<H", frame, 6)[0],
            "cmd_type": frame[8],
            "cmd_set": frame[9],
            "cmd_id": frame[10],
            "payload": frame[FRAME_HDR_LEN:ln - 2],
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

# ------------------------------------- the actuation frame: SPECIAL / RM_CONTROL
# Captured on the robot while the official app drove it (NOTES/14 §1.9): cmd_type
# REQ (0x00), cmd_set SPECIAL (0x01), cmd_id 0x04 =
# DUSS_MB_CMD_SPECIAL_RM_CONTROL, from 0x02 (mobile) to 0x09 (dji_hdvt_uav),
# carried in a **type-4** packet, one frame per stick sample at ~50 Hz while
# driving (11 Hz when idle).  It is a documented SDK command, not an app-private
# one: duml_cmdset.py:278 names it.  The payload is exactly 11 bytes:
#
#   bit 0..1    2-bit stick-engaged mask (see STICK_MASK_A/B below)
#   bit 8+11k   channel k, 11 bits, LSB-first, k = 0..6, centre 1024
#   bit 85      fire trigger: set only while the app's fire button is held
#   bit 86..87  always zero
#
# 2 + 6 spare + 7*11 = 88 bits, so the payload is exactly 11 bytes and the channel
# stride is visible directly in the idle constant 0000042000010840000210: its set
# bits are 18, 29, 40, 51, 62, 73, 84 — an arithmetic progression step 11, each one
# the bit-10 (value 1024) of a channel.  That is SBUS channel packing, and it
# matches hdvt's own packer (`FUN_00035e68` builds `(v & 0x7ff) << 0xb` words), so
# the app sends a compact RC frame and hdvt converts it to chassis/gimbal motion.
#
# Earlier notes wrote this as a 12-byte payload with a u16 header whose bit 2 was
# always set.  That byte was the cmd_id: the header is 11 bytes, so `04` is
# RM_CONTROL's id and the payload starts after it.  Same bytes on the wire.
#
# In the capture only channels 0, 1, 4 and 6 ever leave centre, and they move in
# two co-deflected pairs -- (0,1) and (4,6) -- which is the two on-screen sticks.
# Full app travel measured as 1024 +- 660 (min 364, max 1684).
#
# BIT 85 IS THE FIRE BUTTON, which is how the app shoots without any shoot command.
# Across the two app captures: 323 stick frames with no firing contain zero bit-85
# frames and zero RM/SHOOT_EVENT; the 2322-frame capture that fired contains 155
# bit-85 frames in 9 contiguous runs (longest 72 frames), and 16 RM/SHOOT_EVENT
# (0x3f/0x50, payload 0000803f0100)
# pushed back by the robot.  141 of the 155 sit on mask 2 -- the right stick, which
# is where the app's fire button is -- and 101 of them have every channel centred,
# i.e. the button pressed without any stick deflection.  RM/SHOOT_CMD (0x3f/0x51),
# the SDK's own shoot command, is sent **zero** times by the app: shooting is a
# stick-frame flag.  Treat bit 85 as VERIFIED-correlated-with-firing and still
# worth one live test before depending on it.
STICK_CMD_SET = 0x01        # DUSS_MB_CMDSET_SPECIAL
STICK_CMD_ID = 0x04         # DUSS_MB_CMD_SPECIAL_RM_CONTROL
STICK_IDLE = bytes.fromhex("0000042000010840000210")

# THE ACTUATION ENABLE: hdvt refuses to move on `01/04` until this config write has
# been made, and the write is cleared by a power cycle (NOTES/14 1.9, VERIFIED live
# 2026-12-01, four boots).  Same boot, same byte-perfect stick frame:
#   fresh boot, app never connected  -> no motion, and no 48/08 telemetry either
#   after this frame from our socket -> pos.x 0.000 -> +0.408 m, yaw_cur -> +35.3 deg
#   connect burst without it         -> telemetry armed, position frozen at 0.000
# So the enable and the telemetry subscription are separate states, and this frame
# alone is sufficient for the enable: `3f/59`, `3f/0a`, `3f/57`, `3f/b3` and the
# rest of the app's late burst were each replayed without it and did nothing.
#
# It is `40/3f/09` to hdvt (0x09) on a type-5 reliable packet, 236 bytes: u32 count
# 13, then 13 `key u32 / value u32` records (keys 1001..1010, 1030..1033 -> 0, 1,
# 180000, 1200, 100, 10, 0, 3000, 1500, 1, 0, 1, 1), then 5 16-byte range records.
# Same shape as the `3f/21` parameter reads, i.e. a parameter-table write.  Which of
# the 13 keys carries the enable is NOT YET KNOWN -- 1030/1032/1033 = 1 are the
# candidates -- so the whole blob is replayed verbatim from this robot's own app
# session rather than invented.  Whether it is robot-specific is likewise unproven.
ARM_CMD_SET, ARM_CMD_ID = 0x3F, 0x09
ARM_PAYLOAD = bytes.fromhex(
    "0d000000"
    "e903000000000000" "ea03000001000000" "eb03000020bf0200" "ec030000b0040000"
    "ed03000064000000" "ef0300000a000000" "f003000000000000" "f1030000b80b0000"
    "f2030000dc050000" "0604000001000000" "0704000000000000" "0804000001000000"
    "0904000001000000"
    "05000000"
    "dd050000dc050000de050000c4090000" "df050000b80b0000e0050000b80b0000"
    "4006000000879303" "050000004d0400003075000001000000"
    "de0500004e0400001027000001000000" "dd0500004f0400003075000001000000"
    "df050000500400001027000001000000" "e0050000b00400000000000001000000"
    "40060000")

# The app's telemetry subscription, for the `48/08` push (1 Hz motion + 10 Hz
# gimbal_pos).  Also per-boot: a cold boot delivers none of it until something
# subscribes.  Captured verbatim; the 47-byte frame carries five (msg_id, uuid)
# triples, the 15-byte one the gimbal_pos uuid 0x00020009f79b3c97 with msg_id 0x0a.
SUBSCRIBE = [
    (0x48, 0x01, bytes.fromhex("0200000003")),
    (0x48, 0x03, bytes.fromhex("02010000059f22626809000200c49ac5c409000200"
                               "fd7b4c7809000200ceceb7ee090002009c00a449090002000100")),
    (0x48, 0x03, bytes.fromhex("020a000001973c9bf7090002000a00")),
    (0x48, 0x04, bytes.fromhex("000201")),
]
STICK_CENTRE = 1024
STICK_TRAVEL = 660
STICK_CHANNELS = 7
STICK_PAYLOAD_LEN = 11
# Payload byte 0 bits 0-1 are a 2-bit **stick-engaged mask**, not a mode or counter
# (NOTES/14 1.9, cross-tabbed over 6131 captured frames): bit0 = the ch0/ch1 stick
# is being held, bit1 = the ch4/ch6 stick is.  It leads the deflection -- the app
# sets it the moment a finger touches, and clears it a few frames after release, so
# mask!=0 with centred channels is normal.  What never happens is a deflected
# channel with its mask bit clear: 3146/3146 mask-0 frames have ch0 and ch1 at
# centre.  hdvt reads the mask, which is why replaying deflected channels at mask 0
# reaches the robot, gets answered, and does not actuate.
STICK_MASK_A = 1        # ch0 / ch1
STICK_MASK_B = 2        # ch4 / ch6
# One axis at a time, neutral in between, so the telemetry peak printed per phase
# attributes each motion to one channel.  ~30 s end to end.
DEMO_STICK = ("0=+660:2;:1.5;0=-660:2;:1.5;"
              "1=+660:2;:1.5;1=-660:2;:1.5;"
              "4=+660:2;:1.5;4=-660:2;:1.5;"
              "6=+660:2;:1.5;6=-660:2;:2")
# Slower, longer, and announced: for a calibration where a person is watching the
# robot rather than the terminal.  4 s per phase, 4 s of settle, so each phase is
# unmistakable and the phase boundaries are obvious from the robot alone.
CALIB_STICK = ("1=+250:4;:4;1=-250:4;:4;"
               "0=+250:4;:4;0=-250:4;:4;"
               "6=+250:4;:4;6=-250:4;:4;"
               "4=+250:4;:4;4=-250:4;:3")


def stick_mask(channels: dict) -> int:
    """The engaged-stick bits implied by a set of channel offsets."""
    m = 0
    if channels.get(0) or channels.get(1):
        m |= STICK_MASK_A
    if channels.get(4) or channels.get(6):
        m |= STICK_MASK_B
    return m


def build_stick_payload(channels: dict, mask: int | None = None,
                        fire: bool = False) -> bytes:
    """Encode the 11-byte RM_CONTROL stick payload.

    `channels` maps channel index to a **signed offset from centre**, so
    {0: +660} is ch0 at the app's full forward travel.  Channels not listed sit at
    centre.  `mask` defaults to whatever the offsets imply, which is what the app
    sends (stick_mask()).  `fire` is bit 85 and defaults to False: the app only
    sets it while the fire button is held.
    """
    if mask is None:
        mask = stick_mask(channels)
    v = mask & 3
    for k in range(STICK_CHANNELS):
        off = int(channels.get(k, 0))
        v |= ((STICK_CENTRE + off) & 0x7FF) << (8 + 11 * k)
    if fire:
        v |= 1 << 85
    return v.to_bytes(STICK_PAYLOAD_LEN, "little")


def parse_stick_payload(payload: bytes) -> dict:
    """Decode an 11-byte RM_CONTROL payload back into channels + flags."""
    if len(payload) != STICK_PAYLOAD_LEN:
        return {}
    v = int.from_bytes(payload, "little")
    return {
        "mask": v & 3,
        "fire": bool(v >> 85 & 1),
        "spare": (v >> 86) & 3,
        "offsets": {k: ((v >> (8 + 11 * k)) & 0x7FF) - STICK_CENTRE
                    for k in range(STICK_CHANNELS)},
    }


def parse_stick_spec(spec: str) -> list:
    """'0=+660:2;:1.5;4=-660:2' -> [(label, {0: 660}, 2.0), (label, {}, 1.5), ...]

    Each phase is `ch=offset[,ch=offset...]` and an optional `:seconds` (default
    2).  An empty channel list means neutral sticks, which is how you separate
    phases so the motion you see can be attributed to one channel.
    """
    phases = []
    for chunk in spec.split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        body, _, dur = chunk.partition(":")
        try:
            secs = float(dur) if dur.strip() else 2.0
        except ValueError:
            raise SystemExit(f"bad duration in stick phase {chunk!r}")
        chans = {}
        for term in body.split(","):
            term = term.strip()
            if not term:
                continue
            key, _, val = term.partition("=")
            try:
                chans[int(key)] = int(val, 0)
            except ValueError:
                raise SystemExit(f"bad channel term {term!r} in {chunk!r}")
        label = ",".join(f"ch{k}{v:+d}" for k, v in sorted(chans.items()) if v) or "neutral"
        phases.append((label, chans, secs))
    return phases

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
    st = {"udp": 0, "sw": 0, "trunc": 0, "bad_xor": 0,
          "frames": 0, "crc_ok": 0, "crc_bad": 0,
          "stream_ok": 0, "stream_bad": 0, "media_manage": 0}
    types = {}
    shapes = {}
    video = {}          # link_id -> [payload bytes], capture order
    rt_ok = rt_bad = ct_ok = ct_bad = ct_odd = 0
    ct_why: collections.Counter = collections.Counter()
    for _, sport, dport, raw in iter_datagrams(pcap):
        if 10607 not in (sport, dport):
            continue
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
        if dport == 10607 and not w["truncated"] and w["type"] == T_P2R_RELIABLE:
            rebuilt = build_reliable(w["seq_field"], w["prev_seq_field"], w["ctr"],
                                     w["frames"], link_id=w["link_id"],
                                     rel_x=w["rel_x"])
            if rebuilt == raw:
                rt_ok += 1
            else:
                rt_bad += 1
        if dport == 10607 and not w["truncated"] and w["type"] == T_P2R_CONTROL:
            ch = w["channels"]
            n = w["n_channels"]
            rebuilt = build_control(w["seq_field"],
                                    tuple((ch[3 * i], ch[3 * i + 1], ch[3 * i + 2])
                                          for i in range(n)),
                                    w["frames"], link_id=w["link_id"])
            if rebuilt == raw:
                ct_ok += 1
            elif w.get("duml_len", 0) != len(w.get("frames", b"")):
                # The app's own duml_len disagrees with the bytes it sent, so no
                # encoder working from parsed fields could reproduce it.  These
                # are the two malformed flow-control packets described in
                # NOTES/14 §1.3, not a codec failure: counted separately.
                ct_odd += 1
                ct_why[f"duml_len {w['duml_len']} != "
                       f"{len(w.get('frames', b''))} bytes present"] += 1
            else:
                ct_bad += 1
                off = next((i for i in range(min(len(rebuilt), len(raw)))
                            if rebuilt[i] != raw[i]), -1)
                ct_why[f"first diff at body offset {off}"] += 1

        for fr, _ in parse_frames(w.get("frames", b"")):
            if not fr["len_ok"]:
                continue
            st["frames"] += 1
            if fr["crc_ok"]:
                st["crc_ok"] += 1
                key = (fr["from"], fr["to"], fr["cmd_type"], fr["cmd_set"], fr["cmd_id"])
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
    print(f"P->R type-4 byte-exact re-encode: {ct_ok} ok, {ct_bad} bad"
          + (f", {ct_odd} app-malformed (see below)" if ct_odd else ""))
    for why, n in ct_why.most_common():
        print(f"      {n:4d} x  {why}")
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
    cmdsets, cmds = load_cmd_names()
    print("\ncommands seen (from -> to):")
    for (src, dst, ct, cs, cid), n in sorted(shapes.items(), key=lambda x: -x[1])[:20]:
        print(f"  {HOST_IDS.get(src, hex(src)):>14s} -> {HOST_IDS.get(dst, hex(dst)):<14s}"
              f"  {CMD_TYPE_NAMES.get(ct, hex(ct)):<8s}"
              f"  {cmdsets.get(cs, hex(cs))}/{cmd_label(cmds, cs, cid)}  x{n}")
    # A capture taken with the video-free filter (NOTES/14 §1.10) holds no type-2
    # bodies at all, so the H.264 assertions only apply when some were captured.
    if not video:
        print("\nno type-2 stream bodies: this capture used a video-free filter, "
              "so the H.264 checks are skipped")
    # ct_odd is deliberately not a failure: those packets are self-inconsistent
    # on the wire, so no encoder could reproduce them from parsed fields.
    good = (st["crc_ok"] and not st["crc_bad"] and not st["bad_xor"]
            and not rt_bad and not ct_bad
            and (not video or (st["stream_ok"] and h264_ok)))
    return 0 if good else 1

# ----------------------------------------------------------------- frame inventory
def inventory(pcap: str) -> int:
    """Inventory the DUML frames in a capture, aimed at finding *actuation* traffic.

    Payload uniqueness is the discriminator.  Announcements repeat byte-for-byte
    (`unique=1`, see NOTES/14 §1.4.4); a shape that fires many times with many
    distinct payloads is a live stream — telemetry in one direction, a driver's
    input in the other.  Client -> robot shapes with unique payloads are exactly
    what a third-party driver has to reproduce, so they are listed first.

    Feed this a capture taken while the official app drives the robot: the stick
    frames have never been observed (NOTES/14 §1.6) and this is what finds them.
    """
    t0 = t1 = None
    groups: dict[tuple, dict] = {}
    n_sw = n_frames = 0
    for ts, sport, dport, raw in iter_datagrams(pcap):
        if 10607 not in (sport, dport):
            continue
        t0 = ts if t0 is None else min(t0, ts)
        t1 = ts if t1 is None else max(t1, ts)
        w = parse_packet(raw)
        if not w:
            continue
        n_sw += 1
        for fr, _ in parse_frames(w.get("frames", b"")):
            if not fr["len_ok"] or not fr["crc_ok"]:
                continue
            n_frames += 1
            key = (fr["from"], fr["to"], fr["cmd_type"], fr["cmd_set"], fr["cmd_id"])
            g = groups.setdefault(key, {"n": 0, "plens": set(), "pl": set(),
                                        "types": set(), "first": fr["payload"],
                                        "capped": False})
            g["n"] += 1
            g["plens"].add(len(fr["payload"]))
            if len(g["pl"]) < 512:
                g["pl"].add(fr["payload"])
            else:
                g["capped"] = True          # count is a floor, not the truth
            g["types"].add(w["type"])

    span = (t1 - t0) if t0 is not None and t1 is not None else 0.0
    print(f"capture window      : {span:.1f} s")
    print(f"sw_v2 packets       : {n_sw}")
    print(f"DUML v2 frames (CRC ok): {n_frames}   shapes: {len(groups)}")
    if not groups:
        print("\nno DUML v2 frames — check the capture's snaplen "
              "(tcpdump -s 0) and that it held port 10607")
        return 1

    def row(key, g):
        src, dst, ctype, cs, cid = key
        to_app = dst == 0x02
        lens = sorted(g["plens"])
        span_s = f"{lens[0]}..{lens[-1]}" if len(lens) > 1 else str(lens[0])
        # `unique=1` on a shape with n in the thousands is the headline result: it
        # means every payload was byte-identical, i.e. the app sent no live input.
        # Only report a floor once the sample set actually hit its cap.
        uniq = f">={len(g['pl'])}" if g["capped"] else str(len(g["pl"]))
        sample = g["first"][:24].hex()
        return (f"{'app->robot' if not to_app else 'robot->app':<11s} "
                f"{HOST_IDS.get(src, hex(src)):>13s} -> {HOST_IDS.get(dst, hex(dst)):<13s} "
                f"{cs:02x}/{cid:02x}  ct={ctype:02x} "
                f"t={''.join(str(t) for t in sorted(g['types'])):<4s} "
                f"n={g['n']:<6d} {g['n'] / span if span else 0:6.1f}Hz  "
                f"len={span_s:<8s} unique={uniq:<6s} {sample}")

    def sort_key(item):
        (src, dst, _ct, _cs, _cid), g = item
        return (dst != 0x02, -(len(g["pl"]) > 1), -g["n"])

    print("\napp -> robot (what a driver must reproduce; unique payloads first):")
    shown = 0
    for key, g in sorted(groups.items(), key=sort_key):
        if key[1] == 0x02:
            continue
        print("  " + row(key, g))
        shown += 1
    if not shown:
        print("  none — this capture holds no client-originated DUML frames")
    print("\nrobot -> app:")
    for key, g in sorted(groups.items(), key=sort_key):
        if key[1] != 0x02:
            continue
        print("  " + row(key, g))
    return 0


# ------------------------------------------------------ motion gate for a capture
# The 62-byte `40/48` telemetry payload carries three float32 triples.  They are now
# named: the push is the on-robot SDK's own gimbal+chassis subscription, so the
# records sit in subscription order and give ns_pos at 26 and ns_vel at 38 and 50
# (NOTES/14 §1.10).  Their *behaviour* is what made them useful first: a robot
# sitting still keeps every one of them inside ~0.01 for the whole capture, and a
# robot being driven does not.  That makes them a cheap, independent check on
# whether a capture actually contains driving -- which matters, because two captures
# in a row looked like app sessions and turned out to be app-connected-but-idle
# (NOTES/14 §1.7).
#
# The offsets here used to read 27/31/35/... -- one byte late, because the cmd_id was
# counted as payload byte 0.  That was not a cosmetic error: the late table decodes
# to 1e16-scale garbage, which would have made this gate report motion in an idle
# capture instead of refusing.  The zero components (34/46/58) are the structural
# signature that pins the alignment.
TELEMETRY_FLOATS = (26, 30, 34, 38, 42, 46, 50, 54, 58)
TELEMETRY_PAYLOAD_LEN = 62
MOTION_FLOOR = 0.05
# Rotation floor for the gimbal_pos judge, in deg/s.  A still robot's ground-frame
# angles wander by well under 1 deg/s, while a commanded spin at 25% travel is
# ~130 deg/s (NOTES/14 §1.11), so this only has to clear noise.
GIMBAL_RATE_FLOOR = 10.0
# The 40/48 floats that actually separate idle from driving, measured on drive3.pcap
# (idle spread < 0.002, driving swings to +-0.8): position 26/30 and velocity
# 38/42/50/54.  The third component of each triple reads exactly 0.0.  These are an
# odometry-style estimate, so a tilted-but-still robot can sit at a constant value:
# judge motion by the **spread inside a phase**, never by absolute magnitude.
MOTION_FIELDS = (26, 30, 38, 42, 50, 54)
# Live calibration (NOTES/14 §1.9, re-measured on axis_map2.pcap with these offsets)
# says which is which: position x tracks ch0, position y tracks ch1, the velocity set
# responds to ch6 while position stays flat, and a gimbal-only command (ch4) moves
# none of them.
POSITION_FIELDS = (26, 30)
VELOCITY_FIELDS = (38, 42, 50, 54)
# Names for the printed tables, from the SDK's own subject records (NOTES/14 §1.10).
FIELD_LABELS = {26: "pos.x", 30: "pos.y", 34: "pos.z",
                38: "vgnd.x", 42: "vgnd.y", 46: "vgnd.z",
                50: "vbody.x", 54: "vbody.y", 58: "vbody.z"}

# The other `40/48/08` push: same triple, 11-byte payload, ~10 Hz instead of 1 Hz
# (NOTES/14 §1.10).  Layout is u8 sub_mode, u8 msg_id, 4 x i16 LE at 0.1 deg, u8
# flags.  It is the **reliable** pose feedback: the 62 B motion push is
# condition-gated and frequently absent (NOTES/14 §1.10), so a calibration run has
# to read these angles or it reports zeros while the robot is visibly moving.
GIMBAL_PAYLOAD_LEN = 11
GIMBAL_FIELDS = ((2, "yaw_gnd"), (4, "pitch_cur"), (6, "yaw_cur"), (8, "pitch_gnd"))


def parse_gimbal_pos(payload: bytes) -> dict:
    """Decode an 11-byte gimbal_pos push into degrees."""
    out = {"sub_mode": payload[0], "msg_id": payload[1], "flags": payload[10]}
    for off, name in GIMBAL_FIELDS:
        out[name] = struct.unpack_from("<h", payload, off)[0] / 10.0
    return out


def unwrap_deg(vals: list) -> list:
    """Undo the ±180 deg wrap on a sequence of ground-frame angles, in degrees.

    `yaw_ground` is an i16 at 0.1 deg that wraps, and a 4 s spin crosses the
    boundary many times, so a raw first-to-last delta under-reports by whole
    revolutions -- that is how a 129 deg/s spin once read as 39.5 deg/s here
    (NOTES/14 §1.11 retraction).  Assumes consecutive samples are < 180 deg apart,
    which 10 Hz sampling satisfies up to ~1800 deg/s.
    """
    out = list(vals)
    for i in range(1, len(out)):
        d = vals[i] - vals[i - 1]
        while d > 180.0:
            d -= 360.0
        while d < -180.0:
            d += 360.0
        out[i] = out[i - 1] + d
    return out


def motion(pcap: str) -> int:
    """Report whether the robot was physically moving during a capture.

    Read this before believing any `--inventory` result: an inventory with no
    varying app->robot shape is only evidence of anything once the robot is known
    to have moved.
    """
    per: dict[int, list[float]] = {o: [] for o in TELEMETRY_FLOATS}
    ntel = 0
    for ts, sport, dport, raw in iter_datagrams(pcap):
        if sport != 10607:                      # robot -> app, whatever port the client bound
            continue
        w = parse_packet(raw)
        if not w:
            continue
        for fr, _ in parse_frames(w.get("frames", b"")):
            if not fr["len_ok"] or not fr["crc_ok"]:
                continue
            if (fr["cmd_type"], fr["cmd_set"]) != (CMD_TYPE_REQ_ACK, 0x48):
                continue
            p = fr["payload"]
            if len(p) != TELEMETRY_PAYLOAD_LEN:
                continue
            ntel += 1
            for o in TELEMETRY_FLOATS:
                per[o].append(struct.unpack_from("<f", p, o)[0])
    if not ntel:
        print(f"no {TELEMETRY_PAYLOAD_LEN}-byte 40/48 telemetry frames — cannot judge motion "
              "(capture the robot->app direction, and note --inventory needs the "
              "full packet, so use -s 0)")
        return 1
    print(f"{TELEMETRY_PAYLOAD_LEN}-byte 40/48 telemetry frames: {ntel}")
    # Structural alignment check: the third component of each vector is exactly 0.0
    # in every frame of every capture, which is what pins the offset table.  If this
    # ever stops holding, the table is wrong, not the robot.
    for o in (34, 46, 58):
        v = per[o]
        if any(x != 0.0 for x in v):
            print(f"  WARNING off {o} ({FIELD_LABELS[o]}) is not all-zero "
                  f"— offset table no longer matches this capture")
    moved = 0
    spread = {}
    for o in TELEMETRY_FLOATS:
        v = per[o]
        a = [abs(x) for x in v]
        spread[o] = max(v) - min(v)
        hits = sum(1 for x in a if x > MOTION_FLOOR)
        moved = max(moved, hits)
        print(f"  off {o:>3} {FIELD_LABELS[o]:<7}  max={max(a):8.4f}  "
              f"spread={spread[o]:8.4f}  n>|{MOTION_FLOOR}|={hits:>5}/{len(a)}")
    # Judge by spread, not magnitude.  Position is an odometry-style estimate that
    # wanders while the robot sits still (§6.8: a tilted-but-still robot held a
    # constant 0.817), so a large |value| with a flat window is not driving.
    pos_spread = max(spread[o] for o in POSITION_FIELDS)
    vel_spread = max(spread[o] for o in VELOCITY_FIELDS)
    print(f"\nsamples: {ntel} at the 1 Hz the subscription asks for, so this window "
          f"spans roughly {ntel:g} s")
    if pos_spread > MOTION_FLOOR or vel_spread > MOTION_FLOOR:
        print(f"\nVERDICT: robot MOVED — position spread {pos_spread:.3f} m, "
              f"velocity spread {vel_spread:.3f} m/s (floor {MOTION_FLOOR})")
        return 0
    if moved:
        print(f"\nVERDICT: ambiguous — {moved} samples exceed {MOTION_FLOOR} in "
              f"magnitude but nothing moved by more than {MOTION_FLOOR} across the "
              "window.  A constant offset is not motion; treat this capture as idle.")
        return 1
    print("\nVERDICT: robot was STILL — every float stayed inside "
          f"{MOTION_FLOOR}, so this capture contains no driving. Re-capture with "
          "the sticks actually deflected.")
    return 1


# ---------------------------------------------------------------------- pcap reader
# Offline analysis (--selftest, --video, --inventory) needs only *reading* a capture,
# so it does not depend on scapy: this walks the pcap records and pulls the UDP
# payloads out itself.  Handles the classic pcap that `tcpdump -w` and our own
# --pcap writer produce.  pcapng (what a Wireshark live capture writes) is rejected
# with a conversion hint rather than silently mis-parsed.
PCAP_MAGICS = {
    b"\xd4\xc3\xb2\xa1": ("<", 4), b"\xa1\xb2\xc3\xd4": (">", 4),   # microsecond
    b"\x4d\x3c\xb2\xa1": ("<", 8), b"\xa1\xb2\x3c\x4d": (">", 8),   # nanosecond
    b"\x35\xcd\xb2\xa1": ("<", 8), b"\xa1\xb2\xcd\x35": (">", 8),   # FSM
}


def iter_datagrams(path: str):
    """Yield (ts, sport, dport, payload) for every UDP datagram in a pcap file."""
    with open(path, "rb") as fh:
        blob = fh.read()
    if len(blob) < 24:
        raise ValueError(f"{path}: too short to be a pcap")
    if blob[:4] in (b"\x0a\x0d\x0b\x0a", b"\x0a\x0d\x0d\x0a"):
        raise ValueError(f"{path}: pcapng, re-capture with `tcpdump -w` "
                         f"or convert with `editcap in.pcapng out.pcap`")
    head = PCAP_MAGICS.get(blob[:4])
    if head is None:
        raise ValueError(f"{path}: not a pcap (magic {blob[:4].hex()})")
    endian, unit = head
    scale = 1e-6 if unit == 4 else 1e-9
    # global header after the magic: u16 ver, u16 ver, i32 zone, u32 sigfigs,
    # u32 snaplen, u32 network (the DLT value we need)
    _, _, _, _, _, linktype = struct.unpack_from(endian + "HHiIII", blob, 4)
    off = 24
    while off + 16 <= len(blob):
        ts_s, ts_us, caplen, _orig = struct.unpack_from(endian + "IIII", blob, off)
        off += 16
        frame = blob[off:off + caplen]
        off += caplen
        dgram = _link_payload(frame, linktype)
        if dgram is None:
            continue
        udp = _udp_payload(dgram)
        if udp is None:
            continue
        sport, dport, payload = udp
        yield ts_s + ts_us * scale, sport, dport, payload


def _link_payload(frame: bytes, linktype: int) -> bytes | None:
    """Strip the link-layer header for the common DLT values."""
    if linktype == 1:                                   # EN10MB (Ethernet)
        if len(frame) < 14:
            return None
        eth_type = struct.unpack_from(">H", frame, 12)[0]
        off = 14
        while eth_type in (0x8100, 0x88a8, 0x8847):     # VLAN / QinQ / MPLS
            if len(frame) < off + 4:
                return None
            eth_type = struct.unpack_from(">H", frame, off + 2)[0]
            off += 4
        return frame[off:] if eth_type == 0x0800 else None
    if linktype == 113:                                 # Linux cooked v1 (tcpdump -i any)
        # 16-byte header: pkttype, arphrd, hatlen, addr[8], proto.  The proto
        # field is at offset 14, so the network header starts at 16 -- not 22.
        if len(frame) < 16:
            return None
        return frame[16:] if struct.unpack_from(">H", frame, 14)[0] == 0x0800 else None
    if linktype == 101:                                 # raw IP (DLT_RAW)
        return frame
    if linktype == 276:                                 # Linux cooked v2
        proto = struct.unpack_from(">H", frame, 0)[0]
        return frame[20:] if len(frame) > 20 and proto == 0x0800 else None
    if linktype in (0, 108):                            # BSD loopback (4 B AF)
        return frame[4:] if len(frame) > 4 else None
    if linktype in (12, 14, 110):                       # raw IP
        return frame
    return None


def _udp_payload(dgram: bytes) -> bytes | None:
    """Return the UDP payload of an IPv4 datagram, or None."""
    if not dgram or dgram[0] >> 4 != 4:
        return None
    ihl = (dgram[0] & 0x0F) * 4
    total = struct.unpack_from(">H", dgram, 2)[0]
    if len(dgram) < 20 or dgram[9] != 17:               # not UDP
        return None
    if struct.unpack_from(">H", dgram, 6)[0] & 0x1FFF:  # fragmented: skip
        return None
    dgram = dgram[:total] if total <= len(dgram) else dgram
    udp = dgram[ihl:]
    if len(udp) < 8:
        return None
    sport, dport, ulen = struct.unpack_from(">HHH", udp, 0)
    end = min(len(udp), ulen) if ulen >= 8 else len(udp)
    return sport, dport, udp[8:end]


def _ip_csum(hdr: bytes) -> int:
    ones = functools.reduce(operator.add,
                            struct.unpack(">" + "H" * (len(hdr) // 2), hdr))
    while ones >> 16:
        ones = (ones & 0xFFFF) + (ones >> 16)
    return (~ones) & 0xFFFF


class _PcapWriter:
    """Minimal classic-pcap writer (DLT_EN10MB) so --pcap needs no scapy.

    The output is what `iter_datagrams` and `tcpdump -r` read, so a session we
    record is analyzable by the same code that reads a robot-side capture.
    """

    def __init__(self, path: str):
        self.fh = open(path, "wb")
        self.fh.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 0xFFFF, 1))
        self.fh.flush()
        self.ip_id = 0

    def write(self, payload: bytes, src: str, dst: str, sport: int, dport: int):
        udp = struct.pack(">HHHH", sport, dport, 8 + len(payload), 0) + payload
        self.ip_id = (self.ip_id + 1) & 0xFFFF
        head = struct.pack(">BBHHHBBH", 0x45, 0, 20 + len(udp), self.ip_id, 0, 64, 17, 0)
        src4 = socket.inet_aton(src) if src.count(".") == 3 else b"\x00" * 4
        dst4 = socket.inet_aton(dst)
        ip = head + src4 + dst4
        ip = ip[:10] + struct.pack(">H", _ip_csum(ip)) + ip[12:]
        frame = b"\x00" * 12 + b"\x08\x00" + ip + udp
        ts = time.time()
        self.fh.write(struct.pack("<IIII", int(ts), int((ts % 1) * 1e6),
                                  len(frame), len(frame)))
        self.fh.write(frame)
        self.fh.flush()

    def close(self):
        self.fh.close()


# ------------------------------------------------------------------ video extraction
def extract_video(pcap: str, out_prefix: str | None = None) -> dict:
    """Reassemble the type-2 H.264 streams in a pcap, one stream per link id.

    Packets are concatenated in capture order, which is the sender's order.  A
    capture with a short snaplen holds only the head of each 1472-byte packet,
    so the result is a valid Annex-B stream with holes: a decoder still finds
    the parameter sets and decodes partial frames.  Capture with `tcpdump -s 0`
    for a clean file.  Returns {link_id: (bytes, stats)}.
    """
    streams = {}
    for _, sport, dport, raw in iter_datagrams(pcap):
        if 10607 not in (sport, dport):
            continue
        w = parse_packet(raw)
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

    def se(self) -> int:
        k = self.ue()
        return -(k >> 1) if k & 1 == 0 else (k + 1) >> 1


# H.264 7.4.3 / Table 7-7.  The 5..9 family means "every slice of this picture
# is this type", and it is NOT a continuation of 0..4 -- 7 is I, 9 is SI.  An
# earlier version of this table shifted that family by one, which reported every
# x264 IDR (slice_type 7) as a P slice.
SLICE_TYPES = {0: "P", 1: "B", 2: "I", 3: "SP", 4: "SI",
               5: "P", 6: "B", 7: "I", 8: "SP", 9: "SI"}

# profile_idc values that carry the extra SPS fields (chroma_format_idc & co).
# Only the High family does: 66 (Baseline), 77 (Main) and 88 (Extended) imply
# 4:2:0 8-bit with no scaling matrices and carry none of these fields, so
# reading them there walks the bit cursor off the end.  The robot encodes
# Main @ 4.1 (NOTES/14 §1.4), so this is the difference between parsing its SPS
# and garbling it.
PROFILES_WITH_EXTRA = (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139,
                       134, 135)
PROFILE_NAMES = {66: "Baseline", 77: "Main", 88: "Extended", 100: "High",
                 110: "High10", 122: "High422", 244: "High444"}


def _skip_scaling_list(br: _BitReader, size: int) -> None:
    """scaling_list(): we only need the bit count, not the matrix.

    The `nextScale == 0` case repeats `lastScale` and leaves it unchanged --
    setting last = 0 there desynchronises the whole rest of the SPS, which is
    how a scaling matrix turns a correct parse into garbage.
    """
    last, nxt = 8, 8
    for _ in range(size):
        if nxt != 0:
            nxt = (last + br.se() + 256) & 0xFF
        if nxt != 0:
            last = nxt


def sps_parse(sps: bytes) -> dict:
    """Decode an SPS RBSP (the NAL header byte already stripped) into the
    numbers that decide whether a decoder can take the stream.

    Width and height alone are not enough for that question. A hardware
    decoder's working buffer scales with macroblocks per frame times the
    reference-frame count, and its level ceiling is a macroblock *rate*, so
    `mbs`, `mbs_per_s` and `max_num_ref_frames` are reported next to the
    picture size. This is also the only way to see a resolution change: the
    robot re-sends SPS+PPS every 45 frames (NOTES/14 §1.4.2), so a new SPS
    mid-stream is the evidence, not a guess.
    """
    br = _BitReader(sps)
    out: dict[str, Any] = {
        "profile_idc": sps[0],
        "constraint_flags": sps[1],
        "level_idc": sps[2],
    }
    br.u(24)
    out["sps_id"] = br.ue()
    prof = out["profile_idc"]
    if prof in PROFILES_WITH_EXTRA:
        out["chroma_format_idc"] = br.ue()
        if out["chroma_format_idc"] == 3:
            br.u(1)                      # separate_colour_plane_flag
        out["bit_depth_luma_minus8"] = br.ue()
        out["bit_depth_chroma_minus8"] = br.ue()
        br.u(1)                          # qpprime_y_zero_transform_bypass_flag
        if br.u(1):                      # seq_scaling_matrix_present_flag
            for i in range(8):
                if br.u(1):              # seq_scaling_list_present_flag[i]
                    _skip_scaling_list(br, 16 if i < 6 else 64)
    out["log2_max_frame_num_minus4"] = br.ue()
    out["pic_order_cnt_type"] = br.ue()
    if out["pic_order_cnt_type"] == 0:
        br.ue()                          # log2_max_pic_order_cnt_lsb_minus4
    elif out["pic_order_cnt_type"] == 1:
        br.u(1)                          # delta_pic_order_always_zero_flag
        br.se()                          # offset_for_non_ref_pic
        br.se()                          # offset_for_top_to_bottom_field
        for _ in range(br.ue()):         # num_ref_frames_in_pic_order_cnt_cycle
            br.se()
    out["max_num_ref_frames"] = br.ue()
    br.u(1)                              # gaps_in_frame_num_value_allowed_flag
    out["mbs_w"] = br.ue() + 1           # pic_width_in_mbs_minus1
    out["mbs_h"] = br.ue() + 1           # pic_height_in_map_units_minus1
    out["frame_mbs_only_flag"] = br.u(1)
    if not out["frame_mbs_only_flag"]:
        br.u(1)                          # mb_adaptive_frame_field_flag
    br.u(1)                              # direct_8x8_inference_flag
    crop = [0, 0, 0, 0]
    if br.u(1):                          # frame_cropping_flag
        crop = [br.ue(), br.ue(), br.ue(), br.ue()]   # left right top bottom
    out["crop"] = crop
    out["width"] = out["mbs_w"] * 16 - crop[0] - crop[1]
    out["height"] = (2 - out["frame_mbs_only_flag"]) * out["mbs_h"] * 16 \
        - crop[2] - crop[3]
    out["mbs"] = out["mbs_w"] * out["mbs_h"]
    return out


def sps_line(s: dict) -> str:
    """One readable line for an sps_parse() result."""
    if not s:
        return "SPS: none seen"
    prof = PROFILE_NAMES.get(s["profile_idc"], hex(s["profile_idc"]))
    lvl = s["level_idc"] / 10
    return (f"SPS {s['width']}x{s['height']} ({s['mbs_w']}x{s['mbs_h']} MB = "
            f"{s['mbs']} MB/frame), {prof}@{lvl:g}, refs={s['max_num_ref_frames']}, "
            f"log2_max_frame_num={s['log2_max_frame_num_minus4'] + 4}, "
            f"poc={s['pic_order_cnt_type']}, "
            f"chroma={s.get('chroma_format_idc', '-')}, "
            f"progressive={s['frame_mbs_only_flag']}")


# Golden SPS records, taken from the public conformance streams in openh264's
# res/ directory whose *filenames state the picture size*.  The expectations
# below therefore come from the encoder that produced the bytes, not from this
# parser, which is what makes them a regression test -- and they need neither a
# robot capture nor a decoder to run.
#
# Each row covers a different SPS code path:
#   4d..  Main      -- no chroma/scaling fields at all.  This is the robot's
#                      profile (NOTES/14 §1.4), so it is the path that matters.
#   42..  Baseline  -- also field-free, plus an unusual 15-bit frame_num
#   64..  High      -- chroma_format_idc and real 8x8 scaling matrices
#   1080p cropped   -- frame_cropping_flag, so height != mbs_h * 16
SPS_GOLDEN = [
    ("Cisco_Men_whisper_640x320_CABAC_Bframe_9", "4d0034e8c05014c800",
     dict(width=640, height=320, mbs=800, profile_idc=77, level_idc=52,
          max_num_ref_frames=5)),
    ("test_cif_I_CABAC_slice", "4d0028e7202c12c800",
     dict(width=352, height=288, mbs=396, profile_idc=77, level_idc=40,
          max_num_ref_frames=3)),
    ("Zhling_1280x720", "42c01f8c8d240a00b6403c22119200",
     dict(width=1280, height=720, mbs=3600, profile_idc=66, level_idc=31,
          max_num_ref_frames=3)),
    ("jm_1080p_allslice", "420034f300f0044fca8000",
     dict(width=1920, height=1084, mbs=8160, profile_idc=66, level_idc=52,
          max_num_ref_frames=5)),
    ("VID_1280x720_cabac_temporal_direct",
     "64001facd9405005bb011000000010000003c0f183196000",
     dict(width=1280, height=720, mbs=3600, profile_idc=100, level_idc=31,
          max_num_ref_frames=4)),
    ("test_scalinglist_jm",
     "640028ad84b7dd3fca323b1dc5622225191d8ee2b1115096fba7ee11a11159b9b3673028332000",
     dict(width=320, height=192, mbs=240, profile_idc=100, level_idc=40,
          max_num_ref_frames=5)),
]


def sps_golden() -> int:
    """Check sps_parse() against the golden records; returns a shell status."""
    bad = 0
    for name, hexsps, want in SPS_GOLDEN:
        try:
            got = sps_parse(bytes.fromhex(hexsps))
        except (IndexError, ValueError) as exc:
            print(f"FAIL {name}: sps_parse raised {exc!r}")
            bad += 1
            continue
        diff = {k: (want[k], got.get(k)) for k in want if got.get(k) != want[k]}
        if diff:
            print(f"FAIL {name}: {diff}")
            print(f"     {sps_line(got)}")
            bad += 1
        else:
            print(f"ok   {name}: {sps_line(got)}")
    print(f"sps_golden: {len(SPS_GOLDEN) - bad}/{len(SPS_GOLDEN)} records match")
    return 1 if bad else 0


def analyze_blob(blob: bytes) -> dict:
    """Encoder parameters of an Annex-B stream, no external decoder needed.

    This is how NOTES/14 §1.4.2 was established.  Two surprises.  The S1 camera
    emits **no IDR frames at all**: its 45-frame GOP is a rolling intra refresh
    that walks one of the five slices per frame to slice_type=I, so a
    third-party client can join mid-stream and decode immediately, and any error
    is swept out inside 1.8 s.  The cost is that there is no keyframe to
    synchronise on -- wait for SPS/PPS (re-sent every 45 frames), never for an
    IDR.  Second, the slice geometry is not constant: the steady-state frames
    carry 3 slices (first_mb 0/1200/2400) while the 5 frames of each refresh
    carry 5 slices (0/720/1440/2160/2880), so a receiver cannot assume a fixed
    slice count.
    """
    starts = [m.start() for m in re.finditer(b"\x00\x00\x01", blob)]
    nals = []
    for i, p in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(blob)
        nals.append((blob[p + 3] & 0x1F, _unescape(blob[p + 4:end])))
    kinds = collections.Counter(t for t, _ in nals)

    # Every distinct SPS, in order of first appearance.  One entry is the normal
    # case (the same record re-sent every 45 frames); two means the encoder
    # changed the picture mid-recording, which is what a resolution probe looks
    # for.  Keyed by the raw bytes so a re-sent set counts once.
    #
    # Parsed first because the slice header's frame_num is
    # log2_max_frame_num_minus4 + 4 bits wide, and reading a fixed 4 bits there
    # desynchronises every slice in a stream that uses a wider frame_num.
    sps_records: dict[bytes, dict] = {}
    sps_order: list[bytes] = []
    for t, body in nals:
        if t != 7 or body in sps_records:
            continue
        try:
            sps_records[body] = sps_parse(body)
        except (IndexError, ValueError) as exc:
            sps_records[body] = {"error": repr(exc), "profile_idc": body[0],
                                 "level_idc": body[2] if len(body) > 2 else 0,
                                 "width": 0, "height": 0, "mbs_w": 0, "mbs_h": 0,
                                 "mbs": 0, "max_num_ref_frames": 0,
                                 "log2_max_frame_num_minus4": 0,
                                 "pic_order_cnt_type": 0,
                                 "frame_mbs_only_flag": 0}
        sps_order.append(body)
    sps = sps_records[sps_order[0]] if sps_order else None
    fn_bits = (sps.get("log2_max_frame_num_minus4", 0) + 4) if sps else 4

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
        frame_nums.append(br.u(fn_bits))   # frame_num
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
        "intra_at": {k: v for k, v in intra_at.items()},
        "refresh_cycle": cycle,
        "sps": sps, "sps_records": [sps_records[k] for k in sps_order],
        "frame_num_distinct": len(set(frame_nums)),
        "geometry": {k: dict(v) for k, v in geom.items()},
    }
    if sps:
        stats["sps_profile"], stats["sps_level"] = sps["profile_idc"], sps["level_idc"]
    else:
        stats["sps_profile"] = stats["sps_level"] = None
    return stats


def analyze_h264(path: str) -> dict:
    """analyze_blob() on a file, printed."""
    stats = analyze_blob(open(path, "rb").read())
    sps = stats["sps"]
    print(f"{path}: {stats['bytes']:,} B, {stats['nals']} NALs, "
          f"{stats['frames']} frames")
    print(f"  {sps_line(sps)}")
    if len(stats["sps_records"]) > 1:
        print(f"  ** {len(stats['sps_records'])} distinct SPS records -- the picture "
              f"changed mid-recording **")
        for s in stats["sps_records"]:
            print(f"    {sps_line(s)}")
    prof, lvl = stats["sps_profile"], stats["sps_level"]
    print(f"  slices/frame={stats['slices_per_frame']}")
    for nf in sorted(stats["geometry"]):
        print(f"    {nf} slices -> first_mb_in_slice {sorted(stats['geometry'][nf])} "
              f"(x{max(stats['geometry'][nf].values())} frames)")
    print(f"  IDR NALs={stats['idr']}  intra slices={stats['intra_slices']} "
          f"-> {'ROLLING intra refresh' if not stats['idr'] and stats['refresh_cycle'] else 'keyframe GOP'}"
          + (f", cycle={stats['refresh_cycle']} frames = {stats['refresh_cycle'] / 25:.2f}s"
             if stats["refresh_cycle"] else ""))
    for si, at in sorted(stats["intra_at"].items()):
        print(f"      slice {si} intra at frames {at[:8]}")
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
        # filled by drive(): how many 48/08 motion pushes and how many acked
        # replies (cmd_type & 0x80) the robot actually sent us.  A drive() with
        # motion_total == 0 has no evidence either way -- see NOTES/14 §1.10.
        self.motion_total = 0
        self.ack_total = 0
        self.video = {}
        # set by --pcap: path of a pcap holding every packet we sent and received
        self.pcap_path: str | None = None
        self._pcap: Any = None

    def _pcap_write(self, data: bytes, src: str, dst: str, sport: int, dport: int):
        """Log one datagram to --pcap, rebuilt as IP/UDP so tcpdump can read it."""
        if self.pcap_path is None:
            return
        if self._pcap is None:
            self._pcap = _PcapWriter(self.pcap_path)
        self._pcap.write(data, src, dst, sport, dport)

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
             reliable: bool = False, cmd_type: int = CMD_TYPE_REQ_ACK,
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
                            cmd_type=cmd_type)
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
        # The app's two arm frames, read correctly: COMMON/0x01 with no payload, and
        # RM/0xfe (PRODUCT_ATTRIBUTE_GET) with payload 00.  Both REQ+ack on type 5.
        for cmd_set, cmd_id, pay in ((0x00, 0x01, b""), (0x3f, 0xfe, b"\x00")):
            frame = build_frame(cmd_set, cmd_id, pay, src=0x02, dst=0x28,
                                seq=self.frames_sent, cmd_type=CMD_TYPE_REQ_ACK)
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

    def stick(self, channels: dict, dst: int = 0x09, mask: int | None = None,
              fire: bool = False) -> bytes:
        """One stick sample, in the shape the official app uses.

        SPECIAL / RM_CONTROL, cmd_type REQ, in a type-4 packet.  `fire` is the
        bit-85 fire trigger.
        """
        return self.send(STICK_CMD_SET, STICK_CMD_ID,
                         build_stick_payload(channels, mask, fire), dst=dst,
                         cmd_type=CMD_TYPE_REQ)

    def stick_keepalive(self, dst: int = 0x09) -> bytes:
        """The app's 1 Hz RM/0x04 keepalive, payload 010101.

        RM cmd 0x04 is named twice in duml_cmdset.py -- RM_SPECIAL_CONTROL and
        RM_GET_PARAM -- and the app sends it once a second while driving.
        """
        return self.send(0x3f, 0x04, bytes.fromhex("010101"), dst=dst,
                         cmd_type=CMD_TYPE_REQ)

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
            print(f"    frame type=0x{fr['cmd_type']:02x} set=0x{fr['cmd_set']:02x} "
                  f"id=0x{fr['cmd_id']:02x} "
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


def setup_frames(pcap: str, window: float = 3.0) -> list:
    """The app's session-setup burst: every app->robot frame in the first `window`
    seconds of a capture except the 00/01 stick frame, exact repeats dropped.

    Captured live (NOTES/14 §1.9): the app spends its first ~1.8 s writing config to
    hdvt (0x09) — `40/48` sets, `40/3f` buffer registrations, `40/07`, and a `40/02`
    time sync to the FC (0x01) — all on **type 5**, while its stick frames ride type
    4 on the same link.  Replaying the sticks without this burst reaches hdvt and is
    answered, but does not actuate, so if anything carries a control-enable, it is here.
    """
    out = []
    t0 = None
    for ts, _sp, dp, raw in iter_datagrams(pcap):
        if dp != 10607:
            continue
        w = parse_packet(raw)
        if not w:
            continue
        t0 = ts if t0 is None else min(t0, ts)
        if ts - t0 > window:
            continue
        for fr, _ in parse_frames(w.get("frames", b"")):
            if not fr["len_ok"] or not fr["crc_ok"]:
                continue
            if (fr["cmd_type"], fr["cmd_set"], fr["cmd_id"]) == (
                    CMD_TYPE_REQ, STICK_CMD_SET, STICK_CMD_ID):
                continue
            out.append((w["type"], fr))
    seen, uniq = set(), []
    for pt, fr in out:
        key = (fr["cmd_type"], fr["cmd_set"], fr["cmd_id"], fr["to"], fr["payload"])
        if key not in seen:
            seen.add(key)
            uniq.append((pt, fr))
    return uniq


def filter_setup(frames: list, spec: str) -> list:
    """Keep only the setup frames whose (cmd_set, cmd_id) match `spec`.

    Comma-separated `set/id` in hex, either half optionally `*`: `3f/09,3f/0a`,
    or `3f/*`. A leading `-` excludes instead: `*/20,-3f/09` keeps every id 0x20
    except the RM one. This exists to bisect *which* captured frame carries a
    robot-side enable — a whole-burst replay proves one does, and nothing else in
    the note pins down which.
    """
    inc, exc = [], []
    for tok in spec.split(','):
        tok = tok.strip()
        if not tok:
            continue
        neg = tok.startswith('-')
        tok = tok.lstrip('-').strip()
        s, _, i = tok.partition('/')
        pats = (inc, exc)[neg]
        pats.append((None if s == '*' else int(s, 16),
                     None if i == '*' else int(i, 16)))

    def hit(pats, fr):
        return any(s in (None, fr["cmd_set"]) and i in (None, fr["cmd_id"])
                   for s, i in pats)

    return [(pt, fr) for pt, fr in frames
            if (not inc or hit(inc, fr)) and not hit(exc, fr)]


def replay_setup(c: Client, frames: list) -> int:
    """Send the captured setup burst on our own session, same cmdset/cmd_id/dst."""
    for pt, fr in frames:
        c.send(fr["cmd_set"], fr["cmd_id"], fr["payload"], dst=fr["to"], src=0x02,
               cmd_type=fr["cmd_type"], reliable=(pt == 5))
    return len(frames)


def arm_session(c: Client, arm: bool, subscribe: bool) -> int:
    """Send the app's per-boot session state from our own socket.

    Two independent states, both cleared by a power cycle, both set by the app and
    therefore settable by us (NOTES/14 1.9, VERIFIED live):

      arm       `40/3f/09` + the 236-byte parameter write.  Without it hdvt answers
                `01/04` and never moves; with it the same frame drives the robot.
      subscribe `48/01`/`48/03`/`48/04`.  Without it no `48/08` push arrives, so a
                drive run has no feedback at all and must be judged by eye.

    Both ride type 5 like the app's.  Returns the number of frames sent.
    """
    n = 0
    if subscribe:
        for cs, cid, pay in SUBSCRIBE:
            c.send(cs, cid, pay, dst=0x09, src=0x02, cmd_type=0x40, reliable=True)
            n += 1
    if arm:
        c.send(ARM_CMD_SET, ARM_CMD_ID, ARM_PAYLOAD, dst=0x09, src=0x02,
               cmd_type=0x40, reliable=True)
        n += 1
    return n


def drive(c: Client, phases: list, hz: float = 50.0, dst: int = 0x09,
          mask: int | None = None, fire: bool = False,
          keepalive: float = 1.0) -> float:
    """Stream the app's stick frame through a phase script, and prove what moved.

    Returns the largest position spread seen in any phase, in metres: the same
    number the `DRIVE`/`still` verdict is decided on, so a caller can assert on
    it instead of reading the printout.

    Each phase prints the payload it is sending and then the **peak telemetry
    deviation seen during that phase**, using the same float offsets the --motion
    gate uses.  That is what makes this a calibration run rather than a blind
    send: if ch0 forward makes the robot roll, the peak shows up on that phase and
    not on the neutral one between it and the next.

    A second line reports the 10 Hz `gimbal_pos` angles -- unwrapped `yaw_ground`
    and `pitch_ground`, with deg/s -- and flags `TURN` when either rate clears
    GIMBAL_RATE_FLOOR.  Trust that line: the 62 B motion push that drives the
    `DRIVE`/`still` verdict is condition-gated and often never arrives
    (NOTES/14 §1.10), so a run can print `still` on every phase while the robot
    spins at 130 deg/s.  Ground-frame angles wrap at ±180 deg, so they are
    unwrapped here before differencing -- the raw delta under-reports a spin by
    whole revolutions (NOTES/14 §1.11).

    Rate matters.  The app runs 00/01 at ~50 Hz while driving and drops to 11 Hz
    when idle, and hdvt holds a stick state that expires, so a slow send reads as
    "not driving".  The socket goes non-blocking so the robot's telemetry and video
    are drained without costing stick rate.
    """
    c.sock.settimeout(0)
    rx = collections.Counter()
    t0 = time.time()
    nxt = t0
    next_ka = t0 + keepalive
    sent = 0
    best_pos = 0.0
    for i, (label, chans, secs) in enumerate(phases, 1):
        pay = build_stick_payload(chans, mask, fire)
        # Bell + a wide marker: a calibration where someone is watching the robot
        # needs the phase boundary to be obvious without looking at the terminal.
        sys.stdout.write("\a")
        sys.stdout.flush()
        print(f">>> {i}/{len(phases)}  {label:<16} {secs:g}s   "
              f"[{time.time()-t0:6.2f}s] {pay.hex()}")
        vals = [[] for _ in MOTION_FIELDS]
        ang = []
        ntel = 0
        ngim = 0
        end = time.time() + secs
        while time.time() < end:
            c.stick(chans, dst=dst, mask=mask, fire=fire)
            sent += 1
            if time.time() >= next_ka:
                c.stick_keepalive(dst=dst)
                next_ka += keepalive
            while True:
                try:
                    raw, _addr = c.recv()
                except (BlockingIOError, socket.timeout):
                    break
                w = parse_packet(raw)
                if not w:
                    continue
                for fr, _ in parse_frames(w.get("frames", b"")):
                    if not fr["len_ok"] or not fr["crc_ok"]:
                        continue
                    rx[(fr["cmd_type"], fr["cmd_set"], fr["cmd_id"])] += 1
                    if fr["cmd_type"] & 0x80:
                        c.ack_total += 1
                    if (fr["cmd_type"], fr["cmd_set"]) == (CMD_TYPE_REQ_ACK, 0x48) \
                            and len(fr["payload"]) == TELEMETRY_PAYLOAD_LEN:
                        ntel += 1
                        c.motion_total += 1
                        for k, off in enumerate(MOTION_FIELDS):
                            vals[k].append(
                                struct.unpack_from("<f", fr["payload"], off)[0])
                    elif (fr["cmd_type"], fr["cmd_set"], fr["cmd_id"]) == (
                            CMD_TYPE_REQ_ACK, 0x48, 0x08) \
                            and len(fr["payload"]) == GIMBAL_PAYLOAD_LEN:
                        ngim += 1
                        g = parse_gimbal_pos(fr["payload"])
                        g["t"] = time.time()
                        ang.append(g)
            nxt += 1.0 / hz
            delay = nxt - time.time()
            if delay < 0:
                nxt = time.time()
                delay = 0.0
            time.sleep(delay)
        # Spread, not magnitude: a tilted robot sits at a constant value and a level
        # one at 0.0, and neither is moving.  Motion is the value *changing*.
        spread = [(max(v) - min(v)) if len(v) > 1 else 0.0 for v in vals]
        # Position is the trustworthy verdict.  Measured live, pos.x/pos.y stay under
        # 0.03 at neutral and move 0.4-0.9 m under a stick command, while the velocity
        # set keeps drifting for seconds after the robot stops.  And the push arrives
        # at the 1 Hz the subscription asks for (NOTES/14 §1.10), so a short phase
        # holds only a sample or two — hold each phase >=4 s to measure anything.
        pos = max(spread[:2])
        vel = max(spread[2:])
        best_pos = max(best_pos, pos)
        delta = [(v[-1] - v[0]) if len(v) > 1 else 0.0 for v in vals]
        # Rotation read from the 10 Hz angles, unwrapped.  This is the fallback
        # judge when the 62 B push is absent (NOTES/14 §1.10: it is condition-gated,
        # and in several sessions it never arrives at all while the robot drives).
        spin = 0.0
        rates = {}
        span = 0.0
        seq = {}
        if ngim >= 4:
            span = ang[-1]["t"] - ang[0]["t"]
            for key in ("yaw_gnd", "pitch_gnd"):
                seq[key] = unwrap_deg([a[key] for a in ang])
                rates[key] = (seq[key][-1] - seq[key][0]) / span if span > 0.5 else 0.0
                spin = max(spin, abs(rates[key]))
        print(f"[{time.time()-t0:6.2f}s]   telemetry x{ntel:3d}  "
              + "  ".join(f"{FIELD_LABELS[off]} d{delta[i]:+6.2f} "
                          f"spread {spread[i]:5.2f}"
                          for i, off in enumerate(MOTION_FIELDS))
              + f"   {'DRIVE' if pos > MOTION_FLOOR else 'still'}"
              + (f"  (vel {vel:.2f})" if vel > MOTION_FLOOR else ""))
        if ngim >= 4:
            print(f"           gimbal x{ngim:3d} ({ngim/max(1e-9,span):4.1f} Hz)  "
                  + "  ".join(
                      f"{k} {seq[k][0]:+7.1f} -> {seq[k][-1]:+7.1f} deg "
                      f"({rates[k]:+6.1f} deg/s)"
                      for k in ("yaw_gnd", "pitch_gnd"))
                  + ("   TURN" if spin > GIMBAL_RATE_FLOOR else ""))
        if 0 < ntel < 3:
            print("           note: fewer than 3 telemetry samples in this phase — the "
                  "push is 1 Hz, so hold phases >=4 s before trusting a number here")
    el = time.time() - t0
    print(f"\n{sent} stick frames in {el:.1f}s = {sent/el:.1f} Hz")
    # rx is keyed by the full (cmd_type, cmd_set, cmd_id) triple: keying it by
    # (set, id) only used to merge the app's acked requests into the same row as
    # its unacked ones, and the unpack here had not caught up with that.
    print("robot replies: " + (", ".join(
        f"{ct:02x}@{cs:02x}/{cid:02x} x{n}"
        for (ct, cs, cid), n in rx.most_common(8)) or "none"))
    return best_pos


def stick_decode(pcap: str) -> int:
    """Decode every RM_CONTROL stick frame in a capture, and check the codec."""
    n = bad = 0
    seen = collections.Counter()
    for ts, sp, dp, raw in iter_datagrams(pcap):
        if dp != 10607:
            continue
        w = parse_packet(raw)
        if not w:
            continue
        for fr, _ in parse_frames(w.get("frames", b"")):
            if (not fr["len_ok"] or not fr["crc_ok"]
                    or (fr["cmd_type"], fr["cmd_set"], fr["cmd_id"])
                    != (CMD_TYPE_REQ, STICK_CMD_SET, STICK_CMD_ID)
                    or len(fr["payload"]) != STICK_PAYLOAD_LEN):
                continue
            n += 1
            d = parse_stick_payload(fr["payload"])
            if build_stick_payload(d["offsets"], d["mask"], d["fire"]) != fr["payload"]:
                bad += 1
            for k, v in d["offsets"].items():
                if v:
                    seen[k] += 1
    print(f"{n} stick frames, round-trip failures: {bad}")
    print("channels that ever moved:", dict(sorted(seen.items())))
    print(f"idle constant reproduces: "
          f"{build_stick_payload({}) == STICK_IDLE}")
    return 0 if not bad else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", metavar="PCAP", help="validate the codec against a capture")
    ap.add_argument("--inventory", metavar="PCAP",
                    help="per-shape frame inventory of a capture, payload uniqueness "
                         "first: this is what finds an app session's actuation frames")
    ap.add_argument("--motion", metavar="PCAP",
                    help="did the robot actually move during this capture? gate on this "
                         "before trusting --inventory")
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
    ap.add_argument("--sps-golden", action="store_true",
                    help="check the SPS parser against public conformance streams "
                         "(offline, no capture or decoder needed)")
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
    ap.add_argument("--stick", metavar="SPEC",
                    help="drive: '0=+660:2;:1.5;4=-660:2' phases of ch=offset:seconds")
    ap.add_argument("--stick-demo", action="store_true",
                    help="run the built-in axis-calibration sequence on ch0/1/4/6")
    ap.add_argument("--stick-calib", action="store_true",
                    help="slow, long, announced phases for a person watching the robot")
    ap.add_argument("--stick-decode", metavar="PCAP",
                    help="decode 00/01 stick frames in a capture, check the codec")
    ap.add_argument("--stick-hz", type=float, default=50.0,
                    help="stick rate (app measured ~50 Hz while driving)")
    ap.add_argument("--stick-mask", type=int, default=None,
                    help="override byte1's engaged-stick mask "
                         "(1=ch0/ch1 held, 2=ch4/ch6 held, 3=both; default: derived)")
    ap.add_argument("--stick-dst", type=lambda x: int(x, 0), default=0x09,
                    help="stick frame destination packid (app uses 0x09 dji_hdvt_uav)")
    ap.add_argument("--stick-fire", action="store_true",
                    help="set bit 85, the app's fire-button flag, on every stick "
                         "frame (the app only sets it while the button is held)")
    ap.add_argument("--stick-setup", metavar="PCAP",
                    help="replay the app's session-setup burst from this capture "
                         "before driving (sticks alone reach hdvt but do not actuate)")
    ap.add_argument("--arm", action=argparse.BooleanOptionalAction, default=None,
                    help="send the actuation enable (`40/3f/09` + the 236-byte "
                         "parameter write) before driving. Default: on with "
                         "--stick, off otherwise. A power cycle clears it, so a "
                         "fresh boot needs it; --no-arm tests the unarmed case")
    ap.add_argument("--subscribe", action="store_true",
                    help="send the app's `48/01`/`48/03`/`48/04` telemetry "
                         "subscription so the `48/08` push reaches our socket; "
                         "without it a drive run has no feedback and is eye-witness only")
    ap.add_argument("--stick-setup-window", type=float, default=3.0,
                    help="how many seconds of the capture to treat as setup")
    ap.add_argument("--setup-ids", default=None,
                    help="with --stick-setup, replay only these set/id pairs "
                         "(hex, '*' ok, '-' excludes): '3f/09,3f/0a', '3f/*'. "
                         "Bisects which setup frame carries the enable.")
    ap.add_argument("--listen", action="store_true", help="decode traffic for --seconds")
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--show-all", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest(a.selftest)
    if a.inventory:
        return inventory(a.inventory)
    if a.motion:
        return motion(a.motion)
    if a.stick_decode:
        return stick_decode(a.stick_decode)
    if a.analyze:
        for path in a.analyze:
            analyze_h264(path)
        return 0
    if a.sps_golden:
        return sps_golden()
    if a.video:
        return 0 if extract_video(a.video, a.video_out) else 1
    if not a.host:
        ap.error("--host is required for live modes")

    c = Client(a.host, a.port, a.sport, seq13=a.seq13, ctr=a.ctr, link_id=a.link_id)
    if a.pcap:
        c.pcap_path = a.pcap
    if (a.stick or a.stick_demo or a.stick_calib) and not a.manage:
        # No manage, no peer state on the robot: every later packet is dropped
        # silently (SW_Pro_Uav_Manage_Recv_Deal, see the manage section above).
        a.manage = True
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
    arm = (a.arm if a.arm is not None
           else bool(a.stick or a.stick_demo or a.stick_calib))
    if arm or a.subscribe:
        n = arm_session(c, arm, a.subscribe)
        print(f"tx {n} session frame(s): "
              + ("actuation enable `3f/09` " if arm else "")
              + ("telemetry `48/01`+`48/03`+`48/04`" if a.subscribe else ""))
        time.sleep(0.5)
    if a.media:
        for pkt in c.media_arm():
            print(f"tx {len(pkt)}B media-arm  {pkt.hex()}")
        a.show_all = True
    if a.stick or a.stick_demo or a.stick_calib:
        spec = (CALIB_STICK if a.stick_calib
                else DEMO_STICK if a.stick_demo else a.stick)
        phases = parse_stick_spec(spec)
        if a.stick_setup:
            frames = setup_frames(a.stick_setup, a.stick_setup_window)
            if a.setup_ids:
                frames = filter_setup(frames, a.setup_ids)
            print(f"replaying {len(frames)} setup frames from {a.stick_setup}"
                  + (f" matching {a.setup_ids}" if a.setup_ids else ""))
            replay_setup(c, frames)
            time.sleep(1.0)
        print(f"driving {a.host}:{a.port} dst 0x{a.stick_dst:02x} "
              f"at {a.stick_hz:g} Hz, {len(phases)} phases, "
              f"mask={'auto' if a.stick_mask is None else a.stick_mask}, "
              f"fire={'set' if a.stick_fire else 'clear'}")
        drive(c, phases, hz=a.stick_hz, dst=a.stick_dst,
              mask=a.stick_mask, fire=a.stick_fire)
        return 0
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
