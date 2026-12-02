#!/usr/bin/env python3
"""Reach the robot's UDP 10607 over USB ADB, with no WiFi change.

The robot is in AP mode (wlan0 = 192.168.2.1) and the laptop's only route to the
model API is its own WiFi, so joining the robot's AP kills the session mid-run.
ADB cannot forward UDP, but it does forward TCP, so bridge it in two hops:

    client UDP 127.0.0.1:10607
      -> mac shim (this file, --role mac)
      -> TCP 127.0.0.1:22333  (adb forward tcp:22333 tcp:22333)
      -> robot relay (this file, --role robot, run under python3.6 on the device)
      -> UDP 127.0.0.1:10607  on the robot

Datagram boundaries do not survive TCP, so every datagram is framed as u16 length
+ bytes on both hops.  One client connection at a time: the robot allocates peer
state per manage request anyway, and a probe suite is strictly sequential.

The robot-side half is deliberately **python3.6 compatible** -- the interpreter on
the device is `/data/python_files/bin/python3.6m`, so no f-strings, no `|` type
unions, no walrus.

Usage
-----
    # 1. relay on the robot (pushed, then run in the device background)
    adb push tools/usb_udp_bridge.py /data/local/tmp/bridge.py
    adb forward tcp:22333 tcp:22333
    adb shell '/data/python_files/bin/python3.6m /data/local/tmp/bridge.py --role robot &'

    # 2. shim on the host
    python3 tools/usb_udp_bridge.py --role mac

    # 3. point any tool at the laptop instead of the robot
    python3 tools/enable_probe.py --host 127.0.0.1 --no-reboot --probe control:
"""

import argparse
import socket
import struct
import sys
import threading

ROBOT_PORT = 10607
DEFAULT_TCP = 22333
DEFAULT_MAC_UDP = 10607


def _send_frame(sock: socket.socket, data: bytes) -> None:
    sock.sendall(struct.pack(">H", len(data)) + data)


def _recv_frames(sock: socket.socket, fn) -> None:
    """Read length-prefixed frames until the peer closes, calling fn(bytes)."""
    buf = b""
    while True:
        try:
            chunk = sock.recv(65535)
        except OSError:
            break
        if not chunk:
            break
        buf += chunk
        while len(buf) >= 2:
            n = struct.unpack_from(">H", buf, 0)[0]
            if len(buf) < 2 + n:
                break
            fn(buf[2:2 + n])
            buf = buf[2 + n:]


def role_robot(tcp_port: int, udp_port: int) -> int:
    """Run on the robot: TCP from adb forward  <->  UDP to the local sw_v2 port."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", tcp_port))
    srv.listen(1)
    print("robot relay: tcp %d -> udp 127.0.0.1:%d" % (tcp_port, udp_port))
    sys.stdout.flush()
    while True:
        conn, addr = srv.accept()
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        print("client %s connected" % (addr,))
        sys.stdout.flush()
        stop = threading.Event()

        def tcp_to_udp():
            _recv_frames(conn, lambda d: udp.sendto(d, ("127.0.0.1", udp_port)))

        def udp_to_tcp():
            udp.settimeout(0.5)
            while not stop.is_set():
                try:
                    data, _peer = udp.recvfrom(65535)
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    _send_frame(conn, data)
                except OSError:
                    break

        t1 = threading.Thread(target=tcp_to_udp)
        t2 = threading.Thread(target=udp_to_tcp)
        t1.start()
        t2.start()
        t1.join()
        stop.set()
        t2.join(timeout=2.0)
        conn.close()
        udp.close()
        print("client gone; waiting for the next connection")
        sys.stdout.flush()


def role_mac(tcp_port: int, udp_port: int, quiet: bool) -> int:
    """Run on the laptop: UDP from the client  <->  TCP through `adb forward`."""
    shim = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    shim.bind(("127.0.0.1", udp_port))
    try:
        up = socket.create_connection(("127.0.0.1", tcp_port), timeout=5.0)
    except OSError as exc:
        print("cannot reach the adb forward on tcp %d: %s\n"
              "  did you run: adb forward tcp:%d tcp:%d  and start --role robot?"
              % (tcp_port, exc, tcp_port, tcp_port), file=sys.stderr)
        return 2
    print("mac shim: udp 127.0.0.1:%d -> tcp 127.0.0.1:%d" % (udp_port, tcp_port))
    sys.stdout.flush()

    state = {"peer": None, "n": 0}

    def tcp_to_udp():
        _recv_frames(up, lambda d: shim.sendto(d, state["peer"]))

    t = threading.Thread(target=tcp_to_udp, daemon=True)
    t.start()
    try:
        while True:
            data, peer = shim.recvfrom(65535)
            if state["peer"] is not None and peer != state["peer"]:
                # A second client would silently steal the robot's replies.
                print("warning: new client %s replaces %s" % (peer, state["peer"]))
            state["peer"] = peer
            _send_frame(up, data)
            state["n"] += 1
            if not quiet and state["n"] % 200 == 0:
                print("  %d datagrams forwarded" % state["n"])
                sys.stdout.flush()
    except KeyboardInterrupt:
        print("\n%d datagrams forwarded" % state["n"])
    finally:
        up.close()
        shim.close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument('--role', choices=('mac', 'robot'), required=True)
    ap.add_argument('--tcp-port', type=int, default=DEFAULT_TCP)
    ap.add_argument('--udp-port', type=int, default=None,
                    help='mac: the UDP port to answer on (default 10607); '
                         'robot: the local sw_v2 port to relay to (default 10607)')
    ap.add_argument('--quiet', action='store_true')
    a = ap.parse_args()
    if a.role == 'robot':
        role_robot(a.tcp_port, a.udp_port or ROBOT_PORT)
        return 0
    return role_mac(a.tcp_port, a.udp_port or DEFAULT_MAC_UDP, a.quiet)


if __name__ == '__main__':
    sys.exit(main())
