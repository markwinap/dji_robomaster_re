#!/usr/bin/env python3
"""Proxy-box video transcoder: robot 720p -> 3DS-friendly stream.

Scenario 2 of the robomaster_3ds video pivot (NOTES/14 §1.4.12): the MVD
frame store on the 3DS is fixed at init at pristine 720x576, so a 1280x720
stream has no frame slot and faults the service (run 9, dump-proven).  The
proven-safe ceiling is 864x480 = 414,720 px.  This process runs on a
companion box: it joins the robot's 10607 sw_v2 session like the official
app does (a bare manage already streams -- NOTES/14 §1.4), decodes the
robot's H.264 with ffmpeg, re-encodes at <= 864x480, and pushes the result
as Annex-B UDP datagrams to the 3DS, which only listens (RM3DS_VIDEO_PORT,
default 41621 -- src/net.h).  The 3DS's streambuf reassembles NALs across
datagram boundaries, so chunking is arbitrary below ~1400 B.

Flow control is the app's own rule: ack slot 0 must echo the seq_field of
the last type-2 packet received on our link, and the ack *rate* is the
throttle (sw_v2_client.Client._ack_channels; ~10 acks/s ~ 2 Mbit/s at 25 fps).
Client.keepalive() does exactly that, so we just call it on an interval.

Usage:
  python3 tools/video_proxy.py --host 192.168.2.1 --3ds 192.168.2.2
Defaults: 864x480 @ 25 fps, 1500 kbit/s, 3DS port 41621, 10 acks/s.
"""
import argparse
import os
import queue
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sw_v2_client import (Client, HDR_LEN, LINK_ID, T_R2P_STREAM,
                          parse_packet, parse_stream_body)

DATAGRAM_MAX = 1400          # stay under the robot's own 1472 B packets
DEFAULT_W, DEFAULT_H = 864, 480
DEFAULT_PORT_3DS = 41621     # RM3DS_VIDEO_PORT in robomaster_3ds/src/net.h


class Stats:
    def __init__(self):
        self.lock = threading.Lock()
        self.rx_pkts = 0
        self.rx_bytes = 0
        self.tx_chunks = 0
        self.tx_bytes = 0
        self.acks = 0
        self.started = time.time()

    def line(self):
        with self.lock:
            dt = max(time.time() - self.started, 1e-6)
            return (f"rx {self.rx_pkts} pkt/{self.rx_bytes/1e6:.2f} MB "
                    f"({self.rx_bytes/dt/1e3:.0f} kbit/s) | "
                    f"tx {self.tx_chunks} chunk/{self.tx_bytes/1e6:.2f} MB | "
                    f"acks {self.acks} ({self.acks/dt:.1f}/s)")


def ffmpeg_cmd(width, height, bitrate_kbps, fps):
    """Decode raw Annex-B from stdin, re-encode at width x height to stdout.

    repeat-headers=1 makes x264 emit SPS/PPS before every keyframe-ish point;
    the 3DS gate needs an SPS before any picture, and the robot's own stream
    repeats them periodically, so the output must too for a mid-stream join.
    """
    return [
        "ffmpeg", "-hide_banner", "-loglevel", "warning",
        "-f", "h264", "-i", "-",
        "-vf", f"scale={width}:{height}",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
        "-b:v", f"{bitrate_kbps}k", "-maxrate", f"{bitrate_kbps}k",
        "-bufsize", f"{bitrate_kbps * 2}k", "-g", str(fps * 2),
        "-x264-params", "repeat-headers=1:annexb=1",
        "-f", "h264", "-",
    ]


def reader(c: Client, link_id: int, q: queue.Queue, stats: Stats,
           stop: threading.Event):
    """Pull type-2 stream payloads off the session socket into the queue.

    Only our own managed link's video is taken (the robot may stream on more
    than one link_id); recv() already records rx_stream per link, which is
    what the acks echo.
    """
    while not stop.is_set():
        try:
            raw, _addr = c.recv()
        except socket.timeout:
            continue
        except OSError:
            if not stop.is_set():
                print("session socket closed", file=sys.stderr)
            return
        if len(raw) < HDR_LEN or raw[6] != T_R2P_STREAM:
            continue
        w = parse_packet(raw)
        if not w or w["link_id"] != link_id:
            continue
        s = parse_stream_body(w["body"])
        if not s or not s["payload"]:
            continue
        with stats.lock:
            stats.rx_pkts += 1
            stats.rx_bytes += len(s["payload"])
        try:
            q.put(s["payload"], timeout=2.0)
        except queue.Full:
            pass  # ffmpeg is behind; dropping beats stalling the session


def writer(q: queue.Queue, proc: subprocess.Popen, stop: threading.Event):
    """Feed the queue into ffmpeg's stdin; exit when the queue is drained."""
    while not stop.is_set():
        try:
            chunk = q.get(timeout=0.5)
        except queue.Empty:
            if proc.poll() is not None:
                return
            continue
        try:
            proc.stdin.write(chunk)
        except (OSError, ValueError):
            return  # ffmpeg died or closed the pipe


def pump_out(proc: subprocess.Popen, dst, stats: Stats,
             stop: threading.Event):
    """Chunk ffmpeg's stdout into UDP datagrams for the 3DS."""
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    tail = b""
    try:
        while not stop.is_set():
            data = proc.stdout.read(DATAGRAM_MAX - len(tail) or 1)
            if not data:
                if proc.poll() is not None:
                    print("ffmpeg exited", file=sys.stderr)
                return
            buf = tail + data
            while len(buf) >= DATAGRAM_MAX:
                udp.sendto(buf[:DATAGRAM_MAX], dst)
                with stats.lock:
                    stats.tx_chunks += 1
                    stats.tx_bytes += DATAGRAM_MAX
                buf = buf[DATAGRAM_MAX:]
            tail = buf
    finally:
        udp.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", required=True, help="robot IP (192.168.2.1 on its AP)")
    ap.add_argument("--port", type=int, default=10607)
    ap.add_argument("--3ds", required=True, help="3DS IP to push video to")
    ap.add_argument("--dst-port", type=int, default=DEFAULT_PORT_3DS)
    ap.add_argument("--width", type=int, default=DEFAULT_W)
    ap.add_argument("--height", type=int, default=DEFAULT_H)
    ap.add_argument("--bitrate", type=int, default=1500, help="kbit/s")
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("--ack-hz", type=float, default=10.0,
                    help="flow-control ack rate; this is the video throttle")
    ap.add_argument("--seconds", type=float, default=0.0,
                    help="run for N seconds then stop (0 = forever)")
    a = ap.parse_args()

    if a.width * a.height > 414720:
        sys.exit(f"{a.width}x{a.height} = {a.width*a.height} px exceeds the "
                 f"3DS MVD budget of 414720 px (run 9); pick <= 864x480")

    c = Client(a.host, a.port)
    c.manage()
    print(f"managed link 0x{c.link_id:04x} on {a.host}:{a.port}")

    cmd = ffmpeg_cmd(a.width, a.height, a.bitrate, a.fps)
    print("ffmpeg:", " ".join(cmd))
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    q = queue.Queue(maxsize=64)
    stop = threading.Event()
    stats = Stats()
    dst = (a._3ds, a.dst_port)
    threads = [
        threading.Thread(target=reader, args=(c, c.link_id, q, stats, stop),
                         daemon=True),
        threading.Thread(target=writer, args=(q, proc, stop), daemon=True),
        threading.Thread(target=pump_out, args=(proc, dst, stats, stop),
                         daemon=True),
    ]
    for t in threads:
        t.start()

    print(f"pushing to {dst[0]}:{dst[1]} -- Ctrl-C to stop")
    next_ack = time.time()
    next_stat = time.time() + 5.0
    end = time.time() + a.seconds if a.seconds > 0 else None
    try:
        while not stop.is_set():
            now = time.time()
            if now >= next_ack:
                c.keepalive()          # slot-0 echo + window keep-alive
                with stats.lock:
                    stats.acks += 1
                next_ack = now + 1.0 / a.ack_hz
            if now >= next_stat:
                print(stats.line())
                next_stat = now + 5.0
            if end is not None and now >= end:
                break
            if proc.poll() is not None and q.empty():
                break
            time.sleep(0.01)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        print(stats.line())


if __name__ == "__main__":
    main()