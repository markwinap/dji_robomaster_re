#!/usr/bin/env python3
"""Bisect which of the app's connect-time frames carries the actuation enable.

The stick frame is necessary but not always sufficient.  Measured live on 2026-12-01
(NOTES/14 §1.9): after a robot reboot, a burst-less stick run read STILL, replaying
the app's first 3 s of session setup changed nothing, and replaying its first 20 s
made the same command drive (`pos.y` spread 1.36 m, body velocity 0.78 m/s).
Minutes later, with no replay at all from a fresh source port, it drove again.  So
the enable is a **robot-side state**: sticky for the session, set by something in
the app's connect sequence, and cleared by a reboot.

That also retires a contradiction in the old notes.  Earlier burst-less runs drove,
which was read as "the connect burst is not required".  It was not required *by
those runs* because something had already enabled the robot -- the state was set
out of band, and nothing in the capture showed it.

Each probe is one data point, and a probe is only valid from a known-cleared state:

    reboot -> wait for the link -> manage -> replay ONE subset of the connect
    sequence -> short stick command -> read the motion telemetry

STILL means that subset does not contain the enable.  DRIVE means it does.  A
reboot is mandatory between probes because the state is sticky: one successful
probe silently enables every later one, which is how the old notes got misled.

The stick command is deliberately gentle -- 165 counts is 0.25 of full scale, the
travel the live-test safety rule allows -- because the question is yes/no, not how
fast.  Verdict is the position spread inside the phase, the same rule `--motion`
uses: a constant offset is not motion.

Examples
--------
    # one probe: replay only the two game-state frames
    python3 tools/enable_probe.py --probe game:3f/09,3f/0a

    # the bracket: prove reboot clears it, then prove the full sequence sets it
    python3 tools/enable_probe.py --probe control: --probe full:*

    # no reboot (only valid when the robot is already in a known state)
    python3 tools/enable_probe.py --probe x:3f/0a --no-reboot
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sw_v2_client import (  # noqa: E402
    Client, MOTION_FLOOR, drive, filter_setup, parse_frames, parse_packet,
    parse_stick_spec, replay_setup, setup_frames,
)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CAPTURE = os.path.join(REPO, 'captures', 'app_all.pcap')
# 0.25 of full scale: the most deflection the "clear floor ~2 m" rule allows.
SAFE_STICK = "1=+165:3;:1.5"


def flip(spec: str) -> str:
    """Negate every stick offset in a phase spec, so a suite drives both ways.

    Every probe actuates the same channel, so a suite of them walks the robot
    across the room.  Alternating the sign keeps the net displacement near zero
    without changing what the probe measures: either sign is actuation.
    """
    return re.sub(r'=([+-])(\d+)', lambda m: f"={'-' if m.group(1) == '+' else '+'}{m.group(2)}",
                  spec)


def sh(argv: list) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True,
                              timeout=20).stdout.strip()
    except (subprocess.TimeoutExpired, OSError):
        return ""


def robot_uptime(adb: str | None) -> str:
    if not adb:
        return "?"
    out = sh([adb, 'shell', 'cat', '/proc/uptime'])
    return out.split('\n')[0].strip() or "?"


def reboot(adb: str | None, host: str) -> None:
    """Reboot the robot so the enable state is known-cleared for the next probe."""
    if not adb:
        print("  !! no adb: cannot reboot, state is NOT known-cleared")
        return
    print(f"  uptime before reboot: {robot_uptime(adb)}")
    sh([adb, 'shell', 'reboot'])
    # The adb link dies with the robot; the app-side reconnect is not our problem.
    time.sleep(10.0)


def wait_link(host: str, timeout: float, adb: str | None = None) -> bool:
    """Wait until the robot answers ICMP again after a reboot."""
    end = time.time() + timeout
    while time.time() < end:
        if subprocess.run(['ping', '-c', '2', '-t', '3', host],
                          stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0:
            return True
        time.sleep(3.0)
    if adb:
        print(f"  !! {host} unreachable; robot says: {sh([adb, 'shell', 'ifconfig wlan0'])}")
    return False


def open_session(host: str, tries: int = 8) -> Client | None:
    """Manage is the only packet that allocates robot peer state, so retry it.

    Accepting *any* inbound datagram as the manage reply is a trap: a healthy robot
    already has stream packets in flight, so a dead session still "passes" try 1.
    Require the real 9-byte type-0 ack whose payload byte is 01.
    """
    for i in range(tries):
        c = Client(host)
        try:
            pkt = c.manage()
            end = time.time() + 4.0
            while time.time() < end:
                raw, _ = c.recv()
                w = parse_packet(raw)
                if w and w['type'] == 0 and len(raw) == 9 and raw[8] == 1:
                    print(f"  manage ok on try {i + 1} ({len(pkt)}B tx, {len(raw)}B rx)")
                    return c
        except OSError:
            pass
        c.sock.close()
        time.sleep(3.0)
    return None


def link_health(c: Client, secs: float) -> tuple[int, int]:
    """Count 48/08 motion pushes and acked replies (cmd_type & 0x80) over `secs`.

    Both are things a healthy robot does on its own within a couple of seconds.  If
    neither arrives, the robot is not serving us at all and any STILL verdict from a
    drive phase would be meaningless -- see NOTES/14 §1.10.
    """
    c.sock.settimeout(0.2)
    motion = acks = 0
    end = time.time() + secs
    while time.time() < end:
        try:
            raw, _ = c.recv()
        except (BlockingIOError, OSError):
            continue
        w = parse_packet(raw)
        if not w:
            continue
        for fr, _ in parse_frames(w.get('frames', b'')):
            if not fr['len_ok'] or not fr['crc_ok']:
                continue
            if fr['cmd_type'] & 0x80:
                acks += 1
            if (fr['cmd_set'], fr['cmd_id']) == (0x48, 0x08):
                motion += 1
    print(f"  link health over {secs:g}s: telemetry x{motion}, acks x{acks}")
    return motion, acks


def probe(tag: str, ids: str | None, a, stick: str) -> tuple[str, float, str]:
    """One probe.  Returns (verdict, position spread in m, pcap path)."""
    print(f"\n=== probe {tag!r}: setup replay = "
          f"{'NONE' if not ids else ids}, stick = {stick} ===")
    if not a.no_reboot:
        reboot(a.adb, a.host)
    if not wait_link(a.host, a.boot_timeout, a.adb):
        return "NO-LINK", 0.0, ""
    print(f"  uptime at probe start: {robot_uptime(a.adb)}")

    c = open_session(a.host)
    if c is None:
        return "NO-MANAGE", 0.0, ""
    # Let the post-boot services settle and the 720p stream start before writing.
    time.sleep(a.settle)
    motion, acks = link_health(c, a.health_secs)
    if not motion and not acks and not a.force:
        # The robot is not serving us: no telemetry, no acks.  Replaying and driving
        # now produces a STILL that means nothing, which is exactly how the first
        # bisect came back all-STILL.  Bail out instead of burning a reboot.
        print("  ---> NO-SERVICE: robot pushed no telemetry and acked nothing; "
              "skipping (use --force to send anyway)")
        c.pcap_path = os.path.join(a.pcap_dir, f"enable_{tag}_noservice.pcap")
        c.sock.close()
        return "NO-SERVICE", 0.0, c.pcap_path

    if ids:
        frames = setup_frames(a.capture, a.window)
        if ids != '*':
            frames = filter_setup(frames, ids)
        print(f"  replaying {len(frames)} setup frames "
              f"({a.window:g}s window of {os.path.basename(a.capture)})")
        replay_setup(c, frames)
        time.sleep(1.0)

    path = os.path.join(a.pcap_dir, f"enable_{tag}.pcap")
    c.pcap_path = path
    pos = drive(c, parse_stick_spec(stick), hz=a.stick_hz)
    c.sock.close()
    # Zero telemetry is NOT a STILL.  After reboots the robot stopped pushing 48/08
    # and stopped acking altogether, so there was no evidence either way and the whole
    # first bisect read as STILL by accident (NOTES/14 §1.10, retraction).
    if c.motion_total == 0:
        verdict = "NO-DATA"
    else:
        verdict = "DRIVE" if pos > MOTION_FLOOR else "STILL"
    print(f"  ---> {tag}: {verdict}  (position spread {pos:.3f} m, floor {MOTION_FLOOR}, "
          f"telemetry x{c.motion_total}, acks x{c.ack_total})")
    return verdict, pos, path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--host', default='192.168.1.172')
    ap.add_argument('--probe', action='append', default=[], metavar='TAG:IDS',
                    help='repeatable. IDS is a --setup-ids spec, `*` for the whole '
                         'window, empty for no replay at all')
    ap.add_argument('--capture', default=DEFAULT_CAPTURE)
    ap.add_argument('--window', type=float, default=20.0,
                    help='seconds of the capture treated as the connect sequence')
    ap.add_argument('--stick', default=SAFE_STICK)
    ap.add_argument('--alternate', action=argparse.BooleanOptionalAction, default=True,
                    help='flip the stick sign on every other probe so the suite '
                         'does not walk the robot across the room')
    ap.add_argument('--stick-hz', type=float, default=50.0)
    ap.add_argument('--settle', type=float, default=5.0,
                    help='pause after manage, before replaying anything')
    ap.add_argument('--health-secs', type=float, default=6.0,
                    help='listen this long for 48/08 pushes and acks before driving; '
                         '0 disables the check. A probe with no telemetry and no ack '
                         'is skipped as NO-SERVICE rather than reported as STILL')
    ap.add_argument('--force', action='store_true',
                    help='drive even when the robot served nothing in the health check')
    ap.add_argument('--boot-timeout', type=float, default=180.0)
    ap.add_argument('--no-reboot', action='store_true',
                    help='do not reboot first: the probe is only valid if the '
                         'robot is already in a known-cleared state')
    ap.add_argument('--adb', default='adb', help='adb binary, "" to disable')
    ap.add_argument('--pcap-dir', default=os.path.join(
        os.environ.get('TMPDIR', '/tmp'), 'enable_probes'))
    a = ap.parse_args()
    if not a.adb:
        a.adb = None

    probes = []
    for tok in a.probe:
        tag, _, ids = tok.partition(':')
        probes.append((tag, ids.strip() or None))
    if not probes:
        ap.error('no --probe given')
    os.makedirs(a.pcap_dir, exist_ok=True)

    rows = []
    for n, (tag, ids) in enumerate(probes):
        stick = flip(a.stick) if (a.alternate and n % 2) else a.stick
        try:
            rows.append((tag, ids) + probe(tag, ids, a, stick))
        except KeyboardInterrupt:
            print("\ninterrupted")
            break

    print("\n=== summary ===")
    print(f"{'probe':<12} {'setup replay':<34} {'verdict':<11} spread")
    for tag, ids, verdict, pos, path in rows:
        print(f"{tag:<12} {str(ids or '-'):<34} {verdict:<11} {pos:.3f} m  {path}")
    print("\nA probe is only comparable to the others if every one of them started "
          "from a reboot.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
