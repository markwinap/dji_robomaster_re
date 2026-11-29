#!/usr/bin/env python3
"""
sw_v2_client.py -- third-party client for the DJI RoboMaster S1 WiFi control channel.

Purpose
-------
Prove what a third-party client actually needs in order to talk to an S1 over
WiFi (UDP 10607, "sw_v2_proto"):  the control channel carries *plaintext*
DUML v2 frames, so no session key is required to send commands.  The
SAAK-rooted session-key ladder (see tools/sdr_sec_ladder.py) is a separate
mechanism and is not used to protect this channel.

Wire format (validated against a live capture of the official DJI app: 807/807
phone->robot frames decode and re-CRC byte-for-byte)
--------------------------------------------------------------------------------
sw_v2_proto packet:
    u16 LE   total packet length, with bit 15 set        (0x8000 | len)
    u16      magic 0x1d44  ("D\\x1d")
    u32 BE   packet counter (per direction)
    N * {    u16 LE seq, u16 LE ack, u32 zero }          per-channel state (3 seen)
    u16 LE   DUML byte length (0 == keepalive, no frames)
    ...      DUML v2 frames

DUML v2 frame:
    0x55                 sync
    u8   len             total frame length, sync + length byte + CRC included
    0x04                 protocol version
    u8   flags           0x20 phone->robot, 0x89 robot->phone (observed)
    u8   from            sender host id   (0x02 = mobile, 0x01 = air/robot)
    u8   to              destination host id (0x09 = dji_hdvt_uav)
    u16 LE seq           per-direction frame counter
    u8   cmd_set
    u8   cmd_id
    ...  payload (len - 10 bytes)
    u16 LE crc           reflected CRC-16/CCITT: poly 0x1021 (reflected 0x8408),
                         init 0x3692, xorout 0x0000, over frame[0 : len-2].
                         Seed confirmed on device by duss_util_crc16_append(buf,len,0x3692).

Usage
-----
  tools/sw_v2_client.py --selftest CAPTURE.pcap      validate the codec offline
  tools/sw_v2_client.py --host 192.168.2.1 --decode   listen + decode robot traffic
  tools/sw_v2_client.py --host 192.168.2.1 --send 00.01   send a DUML request
"""

from __future__ import annotations

import argparse
import socket
import struct
import sys
import time

MAGIC = b"\x44\x1d"
SYNC = 0x55
PROTO = 0x04
CRC_POLY_REF = 0x8408
CRC_INIT = 0x3692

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


# ------------------------------------------------------------------- DUML frames
def build_frame(cmd_set: int, cmd_id: int, payload: bytes = b"",
                src: int = 0x02, dst: int = 0x09, seq: int = 0,
                flags: int = 0x20) -> bytes:
    body = bytes([SYNC, 0, PROTO, flags, src, dst]) + struct.pack("<H", seq & 0xFFFF)
    body += bytes([cmd_set, cmd_id]) + payload
    body = body[:1] + bytes([len(body) + 2]) + body[2:]
    crc = crc16(body)
    return body + struct.pack("<H", crc)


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
    if i != len(buf):
        return


# ---------------------------------------------------------------- sw_v2 wrapper
def build_packet(frames: bytes, counter: int = 0,
                 channels=((0, 0, 0), (0, 0, 0), (0, 0, 0))) -> bytes:
    hdr = struct.pack("<H", 0x8000) + MAGIC + struct.pack(">I", counter & 0xFFFFFFFF)
    for seq, ack, pad in channels:
        hdr += struct.pack("<HHI", seq & 0xFFFF, ack & 0xFFFF, pad)
    hdr += struct.pack("<H", len(frames))
    total = len(hdr) + len(frames)
    return struct.pack("<H", 0x8000 | total) + hdr[2:] + frames


def parse_packet(raw: bytes):
    """Return dict or None. Only control-plane packets (bit pattern 0x80xx) decode."""
    if len(raw) < 12 or raw[2:4] != MAGIC:
        return None
    total = struct.unpack_from("<H", raw, 0)[0]
    if (total & 0x1FFF) != len(raw):
        return None
    counter = struct.unpack_from(">I", raw, 4)[0]
    i = 8
    channels = []
    body = None
    while i + 10 <= len(raw):
        flen = struct.unpack_from("<H", raw, i)[0]
        if flen and i + 2 + flen == len(raw):
            body = raw[i + 2:]
            break
        seq, ack, pad = struct.unpack_from("<HHI", raw, i)
        channels.append((seq, ack, pad))
        i += 8
    if body is None:
        flen = struct.unpack_from("<H", raw, len(raw) - 2)[0] if len(raw) >= 10 else 0
        if flen:
            return None
        body = b""
    return {"counter": counter, "channels": channels, "duml_len": len(body), "body": body}


# --------------------------------------------------------------------- selftest
def selftest(pcap: str) -> int:
    try:
        from scapy.all import rdpcap, UDP
    except ImportError:
        print("scapy is required for --selftest (pip install scapy)", file=sys.stderr)
        return 2

    pkts = rdpcap(pcap)
    stats = {"packets": 0, "wrapper_ok": 0, "frames": 0, "crc_ok": 0, "crc_bad": 0}
    shapes = {}
    for p in pkts:
        if UDP not in p:
            continue
        u = p[UDP]
        if 10607 not in (u.sport, u.dport):
            continue
        raw = bytes(u.payload)
        stats["packets"] += 1
        w = parse_packet(raw)
        if not w:
            continue
        stats["wrapper_ok"] += 1
        for fr, _ in parse_frames(w["body"]):
            if fr["proto"] != PROTO:
                continue
            stats["frames"] += 1
            if fr["crc_ok"]:
                stats["crc_ok"] += 1
                key = (fr["from"], fr["to"], fr["cmd_set"], fr["cmd_id"])
                shapes[key] = shapes.get(key, 0) + 1
            else:
                stats["crc_bad"] += 1

    print(f"packets on 10607 : {stats['packets']}")
    print(f"wrapper decoded  : {stats['wrapper_ok']}")
    print(f"DUML frames      : {stats['frames']}")
    print(f"CRC verified     : {stats['crc_ok']}   bad: {stats['crc_bad']}")
    print("\ncmd_set/cmd_id seen (from -> to):")
    for (src, dst, cs, cid), n in sorted(shapes.items(), key=lambda x: -x[1])[:20]:
        print(f"  {HOST_IDS.get(src, hex(src)):>14s} -> {HOST_IDS.get(dst, hex(dst)):<14s}"
              f"  set=0x{cs:02x} id=0x{cid:02x}  x{n}")
    return 0 if stats["crc_ok"] and not stats["crc_bad"] else 1


# ------------------------------------------------------------------ live client
class Client:
    def __init__(self, host: str, port: int = 10607, sport: int = 0):
        self.host, self.port = host, port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if sport:
            self.sock.bind(("", sport))
        self.sock.settimeout(3.0)
        self.counter = 0
        self.seq = 0
        self.channels = [(0, 0, 0), (0, 0, 0), (0, 0, 0)]

    def send(self, cmd_set: int, cmd_id: int, payload: bytes = b"",
             dst: int = 0x09, src: int = 0x02) -> bytes:
        frame = build_frame(cmd_set, cmd_id, payload, src=src, dst=dst, seq=self.seq)
        self.seq = (self.seq + 1) & 0xFFFF
        self.channels[0] = (self.seq, self.channels[0][1], 0)
        pkt = build_packet(frame, counter=self.counter, channels=self.channels)
        self.counter = (self.counter + 1) & 0xFFFFFFFF
        self.sock.sendto(pkt, (self.host, self.port))
        return pkt

    def recv(self):
        raw, addr = self.sock.recvfrom(4096)
        return raw, addr

    def listen(self, seconds: float = 10.0, show_all: bool = False):
        end = time.time() + seconds
        while time.time() < end:
            try:
                raw, addr = self.recv()
            except socket.timeout:
                return
            w = parse_packet(raw)
            if not w:
                if show_all:
                    print(f"{addr[0]:<15s} raw[{len(raw)}] {raw[:24].hex()}")
                continue
            kind = "control" if (struct.unpack_from("<H", raw, 0)[0] >> 8) == 0x80 else "stream"
            frames = list(parse_frames(w["body"]))
            if not frames and not show_all:
                continue
            print(f"{addr[0]:<15s} len={len(raw):4d} {kind:11s} counter={w['counter']:<10d} "
                  f"ch={w['channels']} duml={w['duml_len']}")
            for fr, _ in frames:
                print(f"    frame set=0x{fr['cmd_set']:02x} id=0x{fr['cmd_id']:02x} "
                      f"src=0x{fr['from']:02x} dst=0x{fr['to']:02x} seq={fr['seq']:<5d} "
                      f"crc={'ok' if fr['crc_ok'] else 'BAD'} pay={fr['payload'].hex()}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", metavar="PCAP", help="validate the codec against a capture")
    ap.add_argument("--host", help="robot IP (its AP hands out 192.168.2.x; robot is .1)")
    ap.add_argument("--port", type=int, default=10607)
    ap.add_argument("--sport", type=int, default=0, help="bind local port (app uses 10608)")
    ap.add_argument("--send", metavar="SET.ID", help="hex pair, e.g. 00.01 = device version")
    ap.add_argument("--payload", default="", help="hex payload for --send")
    ap.add_argument("--dst", type=lambda x: int(x, 0), default=0x09)
    ap.add_argument("--src", type=lambda x: int(x, 0), default=0x02)
    ap.add_argument("--listen", action="store_true", help="decode traffic for --seconds")
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--show-all", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest(a.selftest)
    if not a.host:
        ap.error("--host is required for live modes")

    c = Client(a.host, a.port, a.sport)
    if a.send:
        cs, cid = (int(x, 16) for x in a.send.lower().split("."))
        pay = bytes.fromhex(a.payload.replace(" ", "")) if a.payload else b""
        pkt = c.send(cs, cid, pay, dst=a.dst, src=a.src)
        print(f"tx {len(pkt)}B -> {a.host}:{a.port}  {pkt.hex()}")
        for _ in range(4):
            try:
                raw, addr = c.recv()
            except socket.timeout:
                print("rx timeout")
                break
            print(f"rx {len(raw)}B from {addr[0]}:{addr[1]}  {raw.hex()}")
            w = parse_packet(raw)
            if w:
                for fr, _ in parse_frames(w["body"]):
                    print(f"    set=0x{fr['cmd_set']:02x} id=0x{fr['cmd_id']:02x} "
                          f"crc={'ok' if fr['crc_ok'] else 'BAD'} pay={fr['payload'].hex()}")
        return 0
    c.listen(a.seconds, a.show_all)
    return 0


if __name__ == "__main__":
    sys.exit(main())
