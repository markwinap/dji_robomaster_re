#!/usr/bin/env python3
"""Send named DUML commands over the reliable channel and report what comes back.

Built for the questions NOTES/18 leaves open: which of the app's unnamed ids answer,
and what does `3f/77` actually acknowledge.  It never actuates -- `01/04 RM_CONTROL`
is refused on purpose, because a probe that moves the robot cannot be run next to a
charging dock and cannot be repeated safely.

Acks only ever come back on a **type-3** packet with `cmd_type = request | 0x80`
(NOTES/14 §9), so every request here is sent with `reliable=True`.  A request sent in
a type-4 packet is silently ignored, which is the single easiest way to get a false
"the robot does not answer" result.

Commands are given as `SET/ID[:HEXPAYLOAD]`, so `3f/77:010301` is `RM/0x77` with
payload `01 03 01`.  `--repeat N` re-sends each command N times, which matters for
ids the app sends in bursts of three (`3f/77` is `010300`, `010400`, `010200`).

Examples
--------
    # the app's 3f/77 burst, exactly as seen in app_drive2_ap.pcap
    python3 tools/cmd_probe.py --host 127.0.0.1 3f/77:010300 3f/77:010400 3f/77:010200

    # sanity-check the ack path with a command we know is answered
    python3 tools/cmd_probe.py --host 127.0.0.1 00/01

    # the eight unnamed ids NOTES/04 wants probed, one second apart
    python3 tools/cmd_probe.py --host 127.0.0.1 3f/77 3f/5b:01 3f/59:02 3f/1f
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sw_v2_client import (  # noqa: E402
    Client, cmd_label, load_cmd_names, parse_frames, parse_packet,
)

# 01/04 is actuation.  Refuse it here so this tool stays safe next to a dock.
ACTUATION = (0x01, 0x04)


def parse_cmd(tok: str) -> tuple[int, int, bytes]:
    spec, _, hexpay = tok.partition(':')
    if '/' not in spec:
        raise SystemExit(f'{tok!r}: expected SET/ID[:HEX]')
    set_s, _, id_s = spec.partition('/')
    try:
        cmd_set, cmd_id = int(set_s, 16), int(id_s, 16)
    except ValueError:
        raise SystemExit(f'{tok!r}: SET and ID must be hex')
    if (cmd_set, cmd_id) == ACTUATION:
        raise SystemExit('01/04 RM_CONTROL is actuation -- use --stick in sw_v2_client')
    pay = bytes.fromhex(hexpay) if hexpay else b''
    return cmd_set, cmd_id, pay


def drain(c: Client, secs: float, want: set, rx: Counter, log: list) -> None:
    """Read for `secs`, counting every valid frame and logging replies to `want`."""
    c.sock.settimeout(0.2)
    end = time.time() + secs
    while time.time() < end:
        try:
            raw, _addr = c.recv()
        except (BlockingIOError, socket.timeout):
            continue
        except OSError:
            break
        w = parse_packet(raw)
        if not w:
            continue
        for fr, _ in parse_frames(w.get('frames', b'')):
            if not fr['len_ok'] or not fr['crc_ok']:
                continue
            key = (fr['cmd_type'], fr['cmd_set'], fr['cmd_id'])
            rx[key] += 1
            if (fr['cmd_set'], fr['cmd_id']) in want and fr['cmd_type'] & 0x80:
                log.append((w['type'], key, fr['payload'], fr['from'], fr['to']))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument('cmds', nargs='+', metavar='SET/ID[:HEX]')
    ap.add_argument('--host', default='127.0.0.1',
                    help='robot address; 127.0.0.1 means the usb_udp_bridge shim')
    ap.add_argument('--listen', type=float, default=2.0,
                    help='seconds to listen for replies after each command')
    ap.add_argument('--gap', type=float, default=0.4,
                    help='seconds between commands')
    ap.add_argument('--repeat', type=int, default=1)
    ap.add_argument('--idle', type=float, default=4.0,
                    help='seconds of pure listening before sending anything, to '
                         'prove the robot is serving us at all')
    ap.add_argument('--pcap', default='', help='write the session to this pcap')
    a = ap.parse_args()

    cmds = [parse_cmd(t) for t in a.cmds]
    _, names = load_cmd_names()

    c = Client(a.host)
    if a.pcap:
        c.pcap_path = a.pcap
    pkt = c.manage()
    end = time.time() + 4.0
    manage_ok = False
    while time.time() < end:
        try:
            raw, _ = c.recv()
        except OSError:
            break
        w = parse_packet(raw)
        if w and w['type'] == 0 and len(raw) == 9 and raw[8] == 1:
            manage_ok = True
            break
    print(f'manage: {"ok" if manage_ok else "NO ACK"} '
          f'({len(pkt)}B tx, link_id 0x{c.link_id:04x})')
    if not manage_ok:
        print('The robot did not ack manage. Nothing below this line is meaningful.')
        c.sock.close()
        return 1

    rx: Counter = Counter()
    print(f'\nlistening {a.idle:g}s with nothing sent ...')
    drain(c, a.idle, set(), rx, [])
    motion = rx[(0x40, 0x48, 0x08)]
    print(f'  unsolicited: 48/08 x{motion}, '
          f'{sum(v for k, v in rx.items() if not k[0] & 0x80)} push frames total')
    if not motion:
        print('  WARNING: no motion telemetry -- the robot may not be serving us '
              '(NOTES/14 §1.10). Acks are still valid evidence.')

    want = {(s, i) for s, i, _p in cmds}
    for _n in range(a.repeat):
        for cmd_set, cmd_id, pay in cmds:
            before = len(rx)
            c.send(cmd_set, cmd_id, pay, reliable=True)
            label = cmd_label(names, cmd_set, cmd_id)
            print(f'\n--> {cmd_set:02x}/{cmd_id:02x} {label} '
                  f'pay={pay.hex() or "-"}')
            log: list = []
            drain(c, a.listen, want, rx, log)
            if not log:
                print('    <-- no reply')
            for ptype, key, rpay, frm, to in log:
                print(f'    <-- pkt={ptype} {key[0]:02x}@{key[1]:02x}/{key[2]:02x} '
                      f'pay={rpay.hex() or "-"} {frm:02x}->{to:02x} '
                      f'({len(rpay)}B)')
            if len(rx) == before:
                pass
            else:
                other = sum(v for k, v in rx.items()
                            if (k[1], k[2]) not in want and not k[0] & 0x80)
                print(f'    (other traffic during the window: {other} push frames)')
            time.sleep(a.gap)

    print('\n=== all frames seen this session ===')
    for (ct, cs, cid), n in sorted(rx.items(), key=lambda kv: -kv[1]):
        kind = 'reply' if ct & 0x80 else 'push '
        print(f'  x{n:<5} {ct:02x}@{cs:02x}/{cid:02x} {kind} '
              f'{cmd_label(names, cs, cid)}')
    c.sock.close()
    if a.pcap:
        print(f'\npcap: {a.pcap}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
