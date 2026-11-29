#!/usr/bin/env python3
"""probe_robot_surface.py - which network doors does this firmware actually open?

Answers one question: given a robot IP, what can a host on the LAN reach *without*
root on the robot?  Three independent probes, run read-only, nothing installed:

  tcp        connect() sweep of every port the firmware or dji.json mentions
  udp        send real DUML frames at every candidate UDP port, report any reply
  broadcast  listen for the STA-mode discovery advertisements

Why each port is in the list is recorded inline; the evidence lives in
NOTES/14_raw_protocol_spec.md §1.2 and NOTES/16_route_table.md §16.2-16.5.

  ./probe_robot_surface.py 192.168.1.172              # everything
  ./probe_robot_surface.py 192.168.1.172 udp          # just the 10607 question
  ./probe_robot_surface.py 192.168.1.172 udp --port 10607 --cmd 00/4f

The UDP probe is the interesting one: it asks whether `dji_sw_uav`'s UDP 10607
(the app's own door, `server: true` in /system/etc/dji.json) will answer a plain
`enc=0` DUML frame from a host that never ran the session handshake.  If it does,
the on-device bridge is unnecessary.  If it does not, the reply (or silence) tells
us where the session gate sits.

Stdlib only, Python 3.6+.
"""

import argparse
import os
import socket
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from duml_codec import hostid2packid, pack, unpack  # noqa: E402

# ---------------------------------------------------------------- port rationale

TCP_PORTS = [
    (21, "busybox ftpd -w /ftp (audio upload for 3f/b3)"),
    (22, "dropbear ssh"),
    (20000, "dji.json download_service ip channel (usb0)"),
    (20001, "dji.json system_service ip channel (usb0)"),
    (20002, "dji.json download_service wl channel, server:true on wlan0"),
    (20212, "README claim, no provenance - falsify or confirm"),
    (22350, "dji.json system_service wl channel, server:true on wlan0, target pc"),
    (40921, "network SDK H.264 video"),
    (40922, "network SDK audio"),
    (40923, "network SDK TCP variant (community reachability test)"),
    (8905, "blackbox dji_monitor"),
    (8906, "blackbox dji_sys"),
    (8907, "blackbox dji_camera"),
    (8909, "blackbox dji_vision"),
    (8910, "blackbox dji_hdvt_uav"),
    (8911, "blackbox dji_mb_ctrl"),
    (8912, "blackbox dji_network"),
    (8913, "blackbox dji_sw_uav"),
    (8916, "blackbox dji_blackbox aggregator"),
]

UDP_PORTS = [
    (10607, "dji.json wl route, server:true - the APP's door (dji_sw_uav)"),
    (9001, "dji.json camera_sdr wl route, server:true, protocol dmp"),
    (20020, "network SDK command channel (gen-B config.py:31)"),
    (30030, "network SDK connection proxy (gen-B config.py:33)"),
    (39393, "robot's own bind port for the two discovery broadcasts"),
]

BROADCAST_PORTS = [
    (40927, "STA discovery: robot SN as a plain string"),
    (45678, "STA discovery: encrypted STAConnInfo blob"),
]

# ------------------------------------------------------------------ duml payloads

def p_product_version(file_type=4):
    """00/4f GetProductVersion: u8 file_type, 3 zero, 4 x 0xff (protocol.py)."""
    return bytes([file_type, 0, 0, 0, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])


def p_sdk_conn(client_ip="0.0.0.0", port=10100, connection=1, protocol=0):
    """3f/d4 SET_SDK_CONNECTION: u8 control, u8 host, u8 connection, u8 protocol,
    u8[4] ip, u16 port  (NOTES/13 §Step 1, gen-B `conn.py:285-328`).

    **Correction:** an earlier pass of this tool put the ip/port first, which is
    not the layout either client implementation sends.  Byte-checked against
    `tools/rm_move.py frames` now: connection 0 / port 10100 must give
    `55170438c9091127403fd4000000000000000074270577`.
    """
    return (b"\x00\x00" + bytes([connection & 0xFF, protocol & 0xFF])
            + socket.inet_aton(client_ip) + struct.pack("<H", port))


# cmd_set, cmd_id, payload, why
PROBE_FRAMES = [
    (0x00, 0x4F, p_product_version(), "GetProductVersion - proxy-side, answers on the bus"),
    (0x00, 0x01, b"", "GET_DEVICE_VERSION - empty payload"),
    (0x3F, 0x47, b"", "GET_TANK_WORK_MODE - the README's live-verified frame"),
    (0x3F, 0xD4, p_sdk_conn(), "SET_SDK_CONNECTION - the 30030 handshake"),
]

ATTRI_ACK_FINISH = 0x40


# --------------------------------------------------------------------------- probes

def probe_tcp(ip, ports, timeout=1.0):
    print("\n== TCP connect sweep ==")
    open_ports = []
    for port, why in ports:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect((ip, port))
            state = "OPEN"
            open_ports.append(port)
        except socket.timeout:
            state = "filtered"
        except ConnectionRefusedError:
            state = "closed"
        except OSError as exc:
            state = "err %s" % exc
        finally:
            s.close()
        print("  %-6d %-9s %s" % (port, state, why))
    return open_ports


def decode(buf):
    pkt = unpack(buf)
    if pkt is None:
        return "non-DUML bytes: %s" % buf[:40].hex()
    return ("DUML %02x/%02x sender=%d receiver=%d seq=%d attri=%02x%ss len=%d data=%s"
            % (pkt["cmd_set"], pkt["cmd_id"], pkt["sender"], pkt["receiver"], pkt["seq"],
               pkt["cmd_type"], " ACK" if pkt["ack"] else "", pkt["len"],
               bytes(bytearray(pkt["data"]))[:32].hex()))


def probe_udp(ip, ports, frames, sender=906, receiver=900, wait=1.5, only_port=None,
              only_cmd=None):
    print("\n== UDP DUML probe (sender %d -> receiver %d) ==" % (sender, receiver))
    answers = {}
    for port, why in ports:
        if only_port and port != only_port:
            continue
        print("  port %d  %s" % (port, why))
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("", 0))
        sock.settimeout(wait)
        for cmd_set, cmd_id, payload, note in frames:
            if only_cmd and (cmd_set, cmd_id) != only_cmd:
                continue
            frame = pack(sender, receiver, 10000 + port % 1000, ATTRI_ACK_FINISH,
                         cmd_set, cmd_id, payload)
            try:
                sock.sendto(frame, (ip, port))
            except OSError as exc:
                print("    %02x/%02x send failed: %s" % (cmd_set, cmd_id, exc))
                continue
            print("    -> %02x/%02x %-28s %s" % (cmd_set, cmd_id, note, frame.hex()))
            seen = []
            deadline = time.time() + wait
            while time.time() < deadline:
                try:
                    data, frm = sock.recvfrom(2048)
                except socket.timeout:
                    break
                seen.append((frm, data))
            if not seen:
                print("       no reply")
            for frm, data in seen:
                print("       <- %s  %s" % (frm, decode(data)))
                answers[(port, (cmd_set, cmd_id))] = seen
        sock.close()
    return answers


def probe_broadcast(ports, seconds=6.0):
    print("\n== discovery broadcast listen (%.0fs) ==" % seconds)
    for port, why in ports:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("", port))
        except OSError as exc:
            print("  %-6d cannot bind (%s) - %s" % (port, exc, why))
            continue
        sock.settimeout(1.0)
        print("  %-6d bound, listening - %s" % (port, why))
        got = 0
        deadline = time.time() + seconds
        while time.time() < deadline:
            try:
                data, frm = sock.recvfrom(4096)
            except socket.timeout:
                continue
            got += 1
            printable = bytes(bytearray(data)).decode("latin1").strip("\x00")
            print("       <- %s  %r" % (frm, printable[:80]))
            print("          hex %s" % data[:48].hex())
        if not got:
            print("       nothing heard")
        sock.close()


# ---------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="S1 network surface probe")
    ap.add_argument("robot", help="robot IPv4, e.g. 192.168.1.172")
    ap.add_argument("what", nargs="?", default="all",
                    choices=["all", "tcp", "udp", "broadcast"])
    ap.add_argument("--port", type=int, help="restrict the udp probe to one port")
    ap.add_argument("--cmd", help="restrict the udp probe to one cmd, e.g. 00/4f")
    ap.add_argument("--sender", type=int, default=906, help="our host slot (default 906)")
    ap.add_argument("--receiver", type=int, default=900, help="target host (default 900)")
    ap.add_argument("--wait", type=float, default=1.5, help="reply window per frame")
    ap.add_argument("--seconds", type=float, default=6.0, help="broadcast listen time")
    args = ap.parse_args()

    only_cmd = None
    if args.cmd:
        hi, lo = args.cmd.split("/")
        only_cmd = (int(hi, 16), int(lo, 16))

    print("probing %s  (our sender packid %02x = host %d)"
          % (args.robot, hostid2packid(args.sender), args.sender))

    if args.what in ("all", "tcp"):
        probe_tcp(args.robot, TCP_PORTS)
    if args.what in ("all", "udp"):
        probe_udp(args.robot, UDP_PORTS, PROBE_FRAMES, args.sender, args.receiver,
                  args.wait, args.port, only_cmd)
    if args.what in ("all", "broadcast"):
        probe_broadcast(BROADCAST_PORTS, args.seconds)


if __name__ == "__main__":
    main()
