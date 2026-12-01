#!/usr/bin/env bash
# Capture what the official DJI app sends while it *drives* the S1, then answer the
# two questions that decide whether the capture is worth reading at all.
#
#   ./tools/drive_capture.sh [outfile] [packets]        # default: drive.pcap, 20000
#
# Start it, then immediately drive with the app for ~20 s with the robot visibly
# rolling.  ~140 packets/s on the filtered capture, so 20000 packets is about 140 s.
#
# Every part of this shape was forced by a failure (NOTES/14 §1.7):
#
#  * The filter drops video.  A connected app session is 240 782 type-2 (video)
#    packets against 29 360 control packets, and video is what fills the disk.  The
#    sw_v2 packet type is UDP payload byte 6; BPF's udp[N] counts from the UDP
#    header, so the type is udp[14].  `udp[14] == 1` keeps the robot's type-1
#    telemetry, which the motion gate needs.
#  * -c bounds the run rather than a timer: the device has no pkill, and a tcpdump
#    backgrounded inside `adb shell` dies of SIGHUP before it writes anything.
#  * -s 0 always.  The 512-byte default snaplen truncates the 1472-byte packets.
#  * -i any, not -i wlan0: the app switches the robot between STA and AP mode and
#    wlan0 goes down mid-session, which kills the capture.
#  * Free space is checked first.  /data is a 992 MB partition; a 365 MB capture
#    filled it and the next capture came back as 4 KB of one idle second, which
#    read as "the app was idle" when it was really ENOSPC.
set -euo pipefail

out=${1:-drive.pcap}
count=${2:-20000}
dev=/data/local/tmp/drive_cap.pcap
filter='udp dst port 10607 or (udp src port 10607 and udp[14] == 1)'

free=$(adb shell df /data | tail -1 | tr -s ' ' | cut -d' ' -f4)
if [ "${free:-0}" -lt 64 ]; then
    echo "refusing to capture: /data has only ${free} MB free" >&2
    echo "delete something under /data/local/tmp first (old captures)" >&2
    exit 1
fi

echo "capturing $count packets on the robot (/data free: ${free} MB)"
echo ">>> drive with the app NOW: hold both sticks deflected ~20 s, robot must roll"
adb shell "rm -f $dev; /system/bin/tcpdump -s 0 -i any -c $count -w $dev '$filter'"
adb pull "$dev" "$out" >/dev/null

echo
echo "=== motion gate (is this capture worth reading?)"
if python3 tools/sw_v2_client.py --motion "$out"; then
    echo
    echo "=== frame inventory (diff app->robot shapes against the idle baseline)"
    python3 tools/sw_v2_client.py --inventory "$out"
else
    echo
    echo "No motion: the robot did not move, so no actuation frame can be in here."
    echo "Check the app is on the drive-stick screen and the robot actually rolled,"
    echo "then re-run."
    exit 1
fi
