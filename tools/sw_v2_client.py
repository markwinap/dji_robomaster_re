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
    2  R->P stream      : video/OSD, opaque here (and IP-fragmented, 470 B on the wire)

  DUML v2 frame, 10-byte header (NOT the 11-byte v1 header of NOTES/14 §2)
    u8 0x55 | u8 len | u8 0x04 | u8 flags | u8 from | u8 to
    u16 LE seq | u8 cmd_set | u8 cmd_id | payload | u16 LE crc

  crc = reflected CRC-16/CCITT (poly 0x1021 -> 0x8408), init 0x3692, xorout 0,
        over frame[0:len-2].  Seed confirmed by duss_util_crc16_append(.., 0x3692).

Validated against a 26 336-packet live capture:
  * XOR header checksum: 26336 / 26336 packets, 0 mismatch
  * DUML frame CRC:      1817 / 1817 frames, 0 bad
  * P->R type-5 packets re-encoded byte-for-byte from parsed fields: 62 / 62

-----
  tools/sw_v2_client.py --selftest CAPTURE.pcap      validate the codec offline
  tools/sw_v2_client.py --host 192.168.1.172 --decode   listen + decode robot traffic
  tools/sw_v2_client.py --host 192.168.1.172 --send 00.01   send a DUML request
"""

from __future__ import annotations

import argparse
import functools
import operator
import random
import socket
import struct
import sys
import time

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


# ---------------------------------------------------------------- sw_v2 wrapper
def _hdr(total: int, seqf: int, ptype: int) -> bytes:
    hdr = bytes([total & 0xFF, ((total >> 8) & 0x3F) | 0x80]) + MAGIC
    hdr += struct.pack("<H", seqf & 0xFFFF) + bytes([ptype])
    return hdr + bytes([xor8(hdr)])


def build_control(seqf: int, channels=((0, 0, 0), (0, 0, 0), (0, 0, 0)),
                  frames: bytes = b"", ptype: int = T_P2R_CONTROL) -> bytes:
    """Type 1 / 4: three per-channel {tx_seq, rx_seq, nak} slots, then u16 duml_len."""
    body = b"".join(struct.pack("<HHI", a & 0xFFFF, b_ & 0xFFFF, n & 0xFFFFFFFF)
                    for a, b_, n in channels)
    body += struct.pack("<H", len(frames))
    total = HDR_LEN + len(body) + len(frames)
    return _hdr(total, seqf, ptype) + body + frames


def build_reliable(seqf: int, prev_seqf: int, ctr: int, frames: bytes,
                   ptype: int = T_P2R_RELIABLE) -> bytes:
    """Type 3 / 5: one {prev_seq, cur_seq, 0} slot, then u16 ctr + u16 0, then frames.

    In the capture every P->R type-5 packet has cur_seq == header seq and
    prev_seq == header seq - 8 (i.e. the 13-bit counter stepped by one).
    """
    body = struct.pack("<HHI", prev_seqf & 0xFFFF, seqf & 0xFFFF, 0)
    body += struct.pack("<HH", ctr & 0xFFFF, 0)
    total = HDR_LEN + len(body) + len(frames)
    return _hdr(total, seqf, ptype) + body + frames


def parse_packet(raw: bytes):
    """Decode one sw_v2 packet, or None if it is not one."""
    if len(raw) < HDR_LEN or raw[2:4] != MAGIC:
        return None
    total = (raw[0] & 0xFF) | ((raw[1] & 0x3F) << 8)
    if total != len(raw):
        return None  # IP fragment, or not sw_v2
    if xor8(raw[:7]) != raw[7]:
        return None
    seqf = struct.unpack_from("<H", raw, 4)[0]
    ptype = raw[6]
    body = raw[HDR_LEN:]
    out = {"total": total, "seq_field": seqf, "seq": seq_of(seqf),
           "seq_flags": seqf & 7, "type": ptype, "body": body}
    if ptype in (T_R2P_CONTROL, T_P2R_CONTROL):
        n = len(body)
        if n < 26:
            return None
        out["channels"] = struct.unpack_from("<6H", body, 0)
        out["duml_len"] = struct.unpack_from("<H", body, 24)[0]
        out["frames"] = body[26:]
    elif ptype in (T_R2P_RELIABLE, T_P2R_RELIABLE):
        if len(body) < 12:
            return None
        out["prev_seq_field"], out["cur_seq_field"] = struct.unpack_from("<HH", body, 0)
        out["ctr"] = struct.unpack_from("<H", body, 8)[0]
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
    st = {"udp": 0, "sw": 0, "frag": 0, "bad_xor": 0, "bad_len": 0,
          "frames": 0, "crc_ok": 0, "crc_bad": 0}
    types = {}
    shapes = {}
    rt_ok = rt_bad = 0
    for p in pkts:
        if UDP not in p:
            continue
        u = p[UDP]
        if 10607 not in (u.sport, u.dport):
            continue
        raw = bytes(u.payload)
        st["udp"] += 1
        if len(raw) >= HDR_LEN and raw[2:4] == MAGIC:
            total = (raw[0] & 0xFF) | ((raw[1] & 0x3F) << 8)
            if total != len(raw):
                st["frag"] += 1
            elif xor8(raw[:7]) != raw[7]:
                st["bad_xor"] += 1
        w = parse_packet(raw)
        if not w:
            continue
        st["sw"] += 1
        types[w["type"]] = types.get(w["type"], 0) + 1

        # byte-for-byte re-encode check, P->R only (we control that direction)
        if u.dport == 10607 and w["type"] == T_P2R_RELIABLE:
            rebuilt = build_reliable(w["seq_field"], w["prev_seq_field"], w["ctr"],
                                     w["frames"])
            if rebuilt == raw:
                rt_ok += 1
            else:
                rt_bad += 1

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
    print(f"IP fragments (skipped) : {st['frag']}")
    print(f"header XOR failures    : {st['bad_xor']}   length failures: {st['bad_len']}")
    print(f"DUML frames            : {st['frames']}   CRC ok: {st['crc_ok']}"
          f"   bad: {st['crc_bad']}")
    print(f"P->R type-5 byte-exact re-encode: {rt_ok} ok, {rt_bad} bad")
    print("\npacket types:")
    for t, n in sorted(types.items()):
        print(f"  type {t} {PKT_TYPES.get(t, '?'):<20s} x{n}")
    print("\ncmd_set/cmd_id seen (from -> to):")
    for (src, dst, cs, cid), n in sorted(shapes.items(), key=lambda x: -x[1])[:20]:
        print(f"  {HOST_IDS.get(src, hex(src)):>14s} -> {HOST_IDS.get(dst, hex(dst)):<14s}"
              f"  set=0x{cs:02x} id=0x{cid:02x}  x{n}")
    good = st["crc_ok"] and not st["crc_bad"] and not st["bad_xor"] and not rt_bad
    return 0 if good else 1


# ------------------------------------------------------------------ live client
class Client:
    """Minimal slide-window client: fresh session, random initial counters."""

    def __init__(self, host: str, port: int = 10607, sport: int = 0,
                 seq13: int | None = None, ctr: int | None = None):
        self.host, self.port = host, port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if sport:
            self.sock.bind(("", sport))
        self.sock.settimeout(3.0)
        # A brand-new peer starts from zero on the robot, so keep the first
        # counter small and non-zero: the window test rejects a zero delta.
        self.seq13 = seq13 if seq13 is not None else 1
        self.prev_seqf = seq_field(self.seq13)
        self.ctr = ctr if ctr is not None else random.randrange(1, 0x400)
        self.frames_sent = 0

    def send(self, cmd_set: int, cmd_id: int, payload: bytes = b"",
             dst: int = 0x09, src: int = 0x02, frame_seq: int | None = None) -> bytes:
        frame = build_frame(cmd_set, cmd_id, payload, src=src, dst=dst,
                            seq=self.frames_sent if frame_seq is None else frame_seq,
                            flags=0x56)
        self.frames_sent += 1
        seqf = seq_field(self.seq13)
        pkt = build_reliable(seqf, self.prev_seqf, self.ctr, frame)
        self.prev_seqf = seqf
        self.seq13 = (self.seq13 + 1) & 0x1FFF
        self.ctr = (self.ctr + 1) & 0xFFFF
        self.sock.sendto(pkt, (self.host, self.port))
        return pkt

    def keepalive(self) -> bytes:
        pkt = build_control(seq_field(0), ((0, 0, 0), (0, 0, 0), (0, 0, 0)))
        self.sock.sendto(pkt, (self.host, self.port))
        return pkt

    def recv(self):
        return self.sock.recvfrom(4096)

    def _show(self, raw: bytes, addr, show_all: bool = False):
        w = parse_packet(raw)
        if not w:
            if show_all:
                print(f"{addr[0]:<15s} raw[{len(raw)}] {raw[:24].hex()}")
            return
        print(f"{addr[0]:<15s} len={w['total']:4d} type={w['type']} "
              f"{PKT_TYPES.get(w['type'], '?'):<20s} seq={w['seq']:<5d} "
              f"flags={w['seq_flags']}")
        for fr, _ in parse_frames(w.get("frames", b"")):
            print(f"    frame set=0x{fr['cmd_set']:02x} id=0x{fr['cmd_id']:02x} "
                  f"src=0x{fr['from']:02x} dst=0x{fr['to']:02x} seq={fr['seq']:<5d} "
                  f"crc={'ok' if fr['crc_ok'] else 'BAD'} pay={fr['payload'].hex()}")

    def listen(self, seconds: float = 10.0, show_all: bool = False):
        end = time.time() + seconds
        while time.time() < end:
            try:
                raw, addr = self.recv()
            except socket.timeout:
                return
            self._show(raw, addr, show_all)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", metavar="PCAP", help="validate the codec against a capture")
    ap.add_argument("--host", help="robot IP (AP mode 192.168.2.1, STA mode: discover it)")
    ap.add_argument("--port", type=int, default=10607)
    ap.add_argument("--sport", type=int, default=0, help="bind local port (app uses 10608)")
    ap.add_argument("--send", metavar="SET.ID", help="hex pair, e.g. 00.01 = device version")
    ap.add_argument("--payload", default="", help="hex payload for --send")
    ap.add_argument("--dst", type=lambda x: int(x, 0), default=0x09)
    ap.add_argument("--src", type=lambda x: int(x, 0), default=0x02)
    ap.add_argument("--seq13", type=int, default=None, help="initial 13-bit window counter")
    ap.add_argument("--ctr", type=int, default=None, help="initial reliable-message counter")
    ap.add_argument("--keepalive", action="store_true", help="send a type-4 keepalive first")
    ap.add_argument("--listen", action="store_true", help="decode traffic for --seconds")
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--show-all", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest(a.selftest)
    if not a.host:
        ap.error("--host is required for live modes")

    c = Client(a.host, a.port, a.sport, seq13=a.seq13, ctr=a.ctr)
    if a.send:
        cs, cid = (int(x, 16) for x in a.send.lower().split("."))
        pay = bytes.fromhex(a.payload.replace(" ", "")) if a.payload else b""
        if a.keepalive:
            pkt = c.keepalive()
            print(f"tx {len(pkt)}B keepalive  {pkt.hex()}")
        pkt = c.send(cs, cid, pay, dst=a.dst, src=a.src)
        print(f"tx {len(pkt)}B -> {a.host}:{a.port}  {pkt.hex()}")
        for _ in range(4):
            try:
                raw, addr = c.recv()
            except socket.timeout:
                print("rx timeout")
                break
            c._show(raw, addr, a.show_all)
        return 0
    c.listen(a.seconds, a.show_all)
    return 0


if __name__ == "__main__":
    sys.exit(main())
