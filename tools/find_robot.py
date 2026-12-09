#!/usr/bin/env python3
"""find_robot.py - which address is the robot answering from, on *this* interface?

Discovery is half usable on this firmware: the SN advertisement on 40927 runs
at ~2 Hz and IS alive even on a cold boot with no app ever connected
(VERIFIED 2026-12-01, NOTES/14 §1.12, NOTES/16 §16.2) — the `sn` mode below
just listens and reads the source address. What is dead is the 45678 session
blob: the robot has no SDK session to advertise ("connection port is 0" ->
"socket send error Invalid argument", 24k+ times in its own blackbox logs),
NOTES/12_sdk_api_map.md §1. The official app's own LAN broadcast is a third
protocol, app-side, see NOTES/21 when it exists.

Four probes, all read-only, none actuates anything:

  sn    listen on 40927 for the robot's SN advertisement; the datagram's
        source address is the robot. Needs to know NOTHING about the
        network -- but the beacon only runs while the robot's own
        dji_network manages the WiFi (AP mode, or app/QR-paired STA; a
        hand-run wpa_cli join silences it, NOTES/21 section 21.5).
  ping  ask the address the robot always has in AP mode: the AP is .1 of the
        network we were handed, because that is what the SDK hardcodes
        (config.py:157 ROBOT_DEFAULT_WIFI_ADDR = 192.168.2.1, and dji_network
        itself runs `ifconfig wlan0 192.168.2.1 up`). No matching and no
        guessing, so this is the default.
  arp   ping the interface's broadcast address, then match the robot's MAC.
        Useful in STA mode, where the address is a DHCP lease we do not control.
        Unreliable on macOS: with a ping to 192.168.2.1 answering 6/6, plain
        `arp -a` printed nothing and `arp -n -a` printed nothing a moment later,
        so an empty cache here proves nothing -- fall back to ping or udp.
  udp   send a real sw_v2 manage request to every address in the /24 and report
        whoever answers. This is the strongest answer -- it proves 10607 is
        reachable and the manage handshake works from us -- but it is 254
        unicast frames, so run it last.

  ./tools/find_robot.py                    # ping on every non-loopback iface
  ./tools/find_robot.py --iface en0        # one interface
  ./tools/find_robot.py --iface en5 arp    # MAC match (STA mode)
  ./tools/find_robot.py --iface en5 udp    # the 10607 question, whole /24
  ./tools/find_robot.py sn                 # listen on 40927, any interface
  ./tools/find_robot.py --mac 60:60:1f:cd:f8:d5

Stdlib only, Python 3.6+. No interface is ever configured or torn down: this
reads `ifconfig`/`arp` and sends datagrams, nothing else, so a laptop that must
keep its existing default route keeps it.
"""

import argparse
import re
import socket
import struct
import subprocess
import sys
import time

# The S1's own NIC. Same MAC in AP and STA mode; `ip link` on the robot prints it
# and the DHCP leases we have seen agree (NOTES/01_status.md).
DEFAULT_MAC = "60:60:1f:cd:f8:d5"
SWV2_PORT = 10607
SN_PORT = 40927  # robot broadcasts its SN here, ~2 Hz (NOTES/14 §1.12)


def run(cmd: list) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def interfaces() -> dict:
    """iface -> (ipv4, netmask) for every interface with an IPv4 address."""
    out = {}
    current = None
    for line in run(["ifconfig", "-a"]).splitlines():
        if line and not line[0].isspace():
            current = line.split(":")[0].strip()
            continue
        m = re.match(r"\s*inet (\d+\.\d+\.\d+\.\d+) netmask (\w+)", line)
        if m and current:
            out[current] = (m.group(1), int(m.group(2), 16))
    return out


def network(ip: str, mask: int) -> tuple:
    a = struct.unpack("!I", socket.inet_aton(ip))[0]
    base = a & mask
    return base, base | (~mask & 0xFFFFFFFF)


def arp_table(iface=None) -> dict:
    """mac -> set of ipv4, from the kernel's ARP cache.

    macOS needs several invocations: plain `arp -a` printed nothing while a ping
    to the same host answered 6 of 6, and `arp -n -a` printed entries at one
    moment and nothing a moment later. So an empty cache proves nothing here and
    the caller must have a fallback.
    """
    cmds = [["arp", "-n", "-a"], ["arp", "-a"]]
    if iface:
        cmds += [["arp", "-n", "-a", "-i", iface], ["arp", "-a", "-i", iface]]
    out = {}
    for cmd in cmds:
        for line in run(cmd).splitlines():
            m = re.match(r"\S+ \((\d+\.\d+\.\d+\.\d+)\) at ([0-9a-f:]{17})", line)
            if m:
                out.setdefault(m.group(2), set()).add(m.group(1))
    return out


def probe_ping(iface: str, quiet: bool) -> list:
    """The AP-mode answer: the robot is .1 of the network we were handed.

    In AP mode the robot *is* the AP and its address is fixed by the SDK
    (`config.py:157` `ROBOT_DEFAULT_WIFI_ADDR`), so there is nothing to match --
    either .1 answers or this interface is on something else. Verified live: en0
    at 192.168.2.21/24, 192.168.2.1 answered 6 of 6 at 13-140 ms.
    """
    ifs = interfaces()
    if iface not in ifs:
        print(f"[{iface}] no IPv4 address -- is the interface up?")
        return []
    ip, mask = ifs[iface]
    base, _ = network(ip, mask)
    cand = socket.inet_ntoa(struct.pack("!I", base + 1))
    if not quiet:
        print(f"[{iface}] {ip}/{mask:#x}, pinging the AP address {cand}")
    out = run(["ping", "-c", "4", "-t", "3", cand])
    m = re.search(r"([\d.]+)% packet loss", out)
    if m and float(m.group(1)) < 100.0:
        rtt = re.search(r"=\s*[\d.]+/([\d.]+)/", out)
        print(f"[{iface}] PING {cand} answered ({m.group(1)}% loss"
              + (f", avg {rtt.group(1)} ms" if rtt else "") + ")")
        return [cand]
    if not quiet:
        print(f"[{iface}] {cand} did not answer")
    return []


def probe_arp(iface: str, mac: str, quiet: bool) -> list:
    """One broadcast ping, then read the cache. Returns every IP with that MAC."""
    ifs = interfaces()
    if iface not in ifs:
        print(f"[{iface}] no IPv4 address -- is the interface up?")
        return []
    ip, mask = ifs[iface]
    base, bcast = network(ip, mask)
    if not quiet:
        print(f"[{iface}] {ip}/{mask:#x}, probing {mac} on "
              f"{socket.inet_ntoa(struct.pack('!I', bcast))}")
    # No interface flag on macOS ping: the route to the /24 broadcast picks the
    # interface, which is the same thing and cannot be mis-specified.
    run(["ping", "-c", "2", "-t", "2", socket.inet_ntoa(struct.pack("!I", bcast))])
    # The broadcast ping is ignored by some stacks, so also touch the two
    # addresses the robot actually uses in its two WiFi roles.
    for guess in ("192.168.2.1", "192.168.1.172"):
        run(["ping", "-c", "1", "-t", "1", guess])
    found = sorted(arp_table(iface).get(mac, set()))
    for ip4 in found:
        print(f"[{iface}] ARP  {ip4}  is the robot ({mac})")
    if not found and not quiet:
        print(f"[{iface}] no ARP entry for {mac}")
    return found


def manage_packet(seq: int = 0) -> bytes:
    """The sw_v2 manage request: the only packet that allocates peer state.

    Header is len16 | link_id16 | seq_field16 | type | xor8(bytes 0..6); type 0
    with the declared length equal to the received length is what the robot
    accepts from a host that never ran a handshake (NOTES/14 §1.3, §1.7).
    """
    body = b""
    hdr = bytearray(8)
    hdr[0] = (8 + len(body)) & 0xFF
    hdr[1] = ((8 + len(body)) >> 8) & 0xFF
    hdr[2] = 0x1D          # LINK_ID 0x441D, the app's own
    hdr[3] = 0x44
    hdr[4] = seq & 0xFF
    hdr[5] = (seq >> 8) & 0xFF
    hdr[6] = 0x00          # type 0 = manage
    hdr[7] = 0
    for i in range(7):
        hdr[7] ^= hdr[i]
    return bytes(hdr) + body


def probe_udp(iface: str, targets: list, wait: float, quiet: bool) -> list:
    """Manage request to each target; report every address that answers."""
    ifs = interfaces()
    if iface not in ifs:
        print(f"[{iface}] no IPv4 address")
        return []
    local_ip, _ = ifs[iface]
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((local_ip, 0))
    sock.settimeout(wait)
    pkt = manage_packet()
    for ip4 in targets:
        try:
            sock.sendto(pkt, (ip4, SWV2_PORT))
        except OSError:
            continue
    answers = []
    deadline = wait + 0.5
    sock.settimeout(deadline)
    while True:
        try:
            data, peer = sock.recvfrom(2048)
        except socket.timeout:
            break
        except OSError:
            break
        if len(data) >= 8 and data[6] == 0x00:
            answers.append((peer[0], data))
            print(f"[{iface}] 10607 {peer[0]} answered the manage request "
                  f"({len(data)} B): {data[:16].hex()}")
        elif not quiet:
            print(f"[{iface}] {peer[0]} sent {len(data)} B of something else: "
                  f"{data[:12].hex()}")
    sock.close()
    return [a[0] for a in answers]


def probe_sn(wait: float, quiet: bool) -> list:
    """Listen on 40927 for the robot's SN advertisement.

    The payload is the serial as a plain string, NUL padded -- no header
    (NOTES/14 §1.12: `159CG9B00504BN\\0`, ~2 Hz, from source port 56789).
    The source address of the datagram is the robot's current IP, so this
    probe needs no interface, no subnet and no prior knowledge -- as long
    as the beacon runs (see module docstring: a hand-run wpa_cli join
    silences it, NOTES/21). One beat is enough at 2 Hz.
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", SN_PORT))
    except OSError as e:
        print(f"[sn] cannot bind {SN_PORT}: {e} (another listener?)", file=sys.stderr)
        return []
    sock.settimeout(min(wait, 1.0))
    found = []
    deadline = time.time() + max(wait, 2.5)  # cover a missed beat at 2 Hz
    while time.time() < deadline:
        try:
            data, peer = sock.recvfrom(2048)
        except socket.timeout:
            continue
        except OSError:
            break
        sn = data.split(b"\0", 1)[0]
        if (12 <= len(sn) <= 16 and all(32 <= c < 127 for c in sn)
                and any(48 <= c < 58 for c in sn) and any(65 <= c < 91 for c in sn)):
            if not quiet:
                print(f"[sn] {peer[0]} advertises SN {sn.decode()} "
                      f"({len(data)} B from port {peer[1]})")
            found.append(peer[0])
            break
        elif not quiet:
            print(f"[sn] {peer[0]} sent {len(data)} B of something else: "
                  f"{data[:16].hex()}")
    sock.close()
    return found


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--iface", help="interface to probe (default: every IPv4 one)")
    ap.add_argument("--mac", default=DEFAULT_MAC, help=f"robot MAC (default {DEFAULT_MAC})")
    ap.add_argument("what", nargs="?", default="arp",
                    choices=["sn", "arp", "udp", "all"])
    ap.add_argument("--wait", type=float, default=0.4, help="reply window for udp")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    hits = []
    if a.what in ("sn", "all"):
        hits += [("sn-listen", ip) for ip in probe_sn(a.wait, a.quiet)]
        if a.what == "sn":
            if not hits:
                print("\nnothing on 40927 in the listen window: the robot is off, "
                      "on another network, or a stale listener owns the port.")
                return 1
            print("\nrobot at: " + ", ".join(f"{i}={ip}" for i, ip in hits))
            print("use it as:  ./tools/sw_v2_client.py --host <ip> --manage ...")
            return 0

    ifs = interfaces()
    if not ifs:
        if not hits:
            print("no interface with an IPv4 address", file=sys.stderr)
            return 2
        ifs = {}
    names = [a.iface] if a.iface else [k for k in ifs if k != "lo0"]
    for iface in names:
        found = probe_arp(iface, a.mac, a.quiet)
        hits += [(iface, ip) for ip in found]
        if a.what in ("udp", "all"):
            base, bcast = network(ifs[iface][0], ifs[iface][1])
            hosts = [socket.inet_ntoa(struct.pack("!I", i))
                     for i in range(base + 1, bcast)]
            if not a.quiet:
                print(f"[{iface}] manage request to {len(hosts)} addresses on {SWV2_PORT}")
            got = probe_udp(iface, hosts, a.wait, a.quiet)
            hits += [(iface, ip) for ip in got]
    if not hits:
        print("\nnothing answered. Usual causes, in the order they have actually "
              "bit us: the interface is up but has no IPv4; the robot is in AP "
              "mode and this host is not on that SSID; or the robot's WiFi link "
              "has gone flaky, which ping shows before anything else does.")
        return 1
    print("\nrobot at: " + ", ".join(f"{i}={ip}" for i, ip in hits))
    print("use it as:  ./tools/sw_v2_client.py --host <ip> --manage ...")
    return 0


if __name__ == "__main__":
    sys.exit(main())
