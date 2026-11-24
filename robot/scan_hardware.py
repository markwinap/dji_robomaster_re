#!/usr/bin/env python3
# Hardware / peripheral inventory for the DJI RoboMaster S1.  Runs ON the robot
# (python3.6, stdlib only):  . /data/rmtools/rmenv && python /data/robotdev/robot/scan_hardware.py
#
# Read-only: everything comes from /proc and /sys.  The point is to answer
# "what is physically attached to the A805 and who talks to it".
import os
import sys

DEV_COMM = {}


def read(path, default=""):
    try:
        with open(path, "rb") as f:
            return f.read().decode("utf-8", "replace").strip()
    except (IOError, OSError):
        return default


def section(title):
    print("\n== %s ==" % title)


def dev_users():
    """/dev node -> set of (comm, pid) that have it open."""
    users = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        comm = read("/proc/%s/comm" % pid, "?")
        fd_dir = "/proc/%s/fd" % pid
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in fds:
            try:
                link = os.readlink(os.path.join(fd_dir, fd))
            except OSError:
                continue
            if link.startswith("/dev/") and not link.startswith(
                    ("/dev/null", "/dev/zero", "/dev/urandom", "/dev/random",
                     "/dev/pts", "/dev/ashmem", "/dev/log", "/dev/ion",
                     "/dev/__properties", "/dev/socket")):
                users.setdefault(link, set()).add("%s(%s)" % (comm, pid))
    return users


def cmdline(pid):
    raw = read("/proc/%s/cmdline" % pid, "")
    return raw.replace("\0", " ").strip()


def main():
    print("== identity ==")
    for key in ("model name", "Processor", "CPU architecture", "Features",
                "CPU part", "Hardware", "Revision"):
        for line in read("/proc/cpuinfo").splitlines():
            if line.startswith(key):
                print("  cpuinfo %-16s %s" % (key, line.split(":", 1)[1].strip()))
                break
    print("  kernel          %s" % read("/proc/sys/kernel/osrelease"))
    print("  hostname        %s" % read("/proc/sys/kernel/hostname"))
    print("  cmdline         %s" % read("/proc/cmdline"))

    section("mounted filesystems (rw first)")
    for line in read("/proc/mounts").splitlines():
        p = line.split()
        if len(p) >= 4 and p[3].startswith("rw"):
            print("  rw   %-22s %-14s %s" % (p[1], p[0], p[2]))

    section("/dev nodes and their users")
    users = dev_users()
    for node in sorted(users):
        print("  %-26s %s" % (node, ", ".join(sorted(users[node]))))

    section("i2c buses / devices")
    for base in ("/sys/bus/i2c/devices", "/sys/class/i2c-dev"):
        if not os.path.isdir(base):
            continue
        for d in sorted(os.listdir(base)):
            p = os.path.join(base, d)
            name = read(os.path.join(p, "name"))
            print("  %-16s %-28s %s" % (d, name, os.path.realpath(p)))

    section("spi devices")
    for base in ("/sys/bus/spi/devices", "/sys/class/spi_master"):
        if not os.path.isdir(base):
            continue
        for d in sorted(os.listdir(base)):
            print("  %-12s %s" % (d, os.path.realpath(os.path.join(base, d))))

    section("serial ports (kernel driver map)")
    drv = read("/proc/tty/drivers")
    for line in drv.splitlines():
        if "serial" in line or "ttyS" in line:
            print("  driver %s" % line.strip())
    stat = read("/proc/tty/ltq_serial") or read("/proc/tty/driver/serial")
    if stat:
        for line in stat.splitlines():
            print("  %s" % line)
    for t in sorted(os.listdir("/sys/class/tty")):
        if not t.startswith("ttyS"):
            continue
        print("  %-8s %s" % (t, os.path.realpath("/sys/class/tty/%s/device" % t)))

    section("open serial ports (which service owns which uart)")
    import termios
    speeds = {}
    for nm in ("B0", "B50", "B75", "B110", "B134", "B150", "B200", "B300", "B600",
               "B1200", "B1800", "B2400", "B4800", "B9600", "B19200", "B38400",
               "B57600", "B115200", "B230400", "B460800", "B500000", "B576000",
               "B921600", "B1000000", "B1152000", "B1500000", "B2000000",
               "B2500000", "B3000000", "B3500000", "B4000000"):
        con = getattr(termios, nm, None)
        if con is not None:
            speeds[con] = nm[1:]
    for node in sorted(users):
        if not node.startswith("/dev/tty"):
            continue
        info = ""
        try:
            fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
            try:
                a = termios.tcgetattr(fd)
                info = "ispeed=%s cflag=%08x oflag=%08x lflag=%08x" % (
                    speeds.get(a[4], hex(a[4])), a[0], a[1], a[3])
            finally:
                os.close(fd)
        except Exception as exc:                      # busy / no carrier
            info = "(%s)" % exc
        print("  %-16s %-34s %s" % (node, ", ".join(sorted(users[node])), info))

    section("gpio")
    g = "/sys/class/gpio"
    if os.path.isdir(g):
        for d in sorted(os.listdir(g)):
            if not d.startswith("gpio"):
                continue
            label = read(os.path.join(g, d, "label"))
            val = read(os.path.join(g, d, "value"))
            print("  %-12s label=%-20s value=%s" % (d, label, val))

    section("net interfaces")
    for d in sorted(os.listdir("/sys/class/net")):
        state = read("/sys/class/net/%s/operstate", "?")
        mac = read("/sys/class/net/%s/address")
        print("  %-10s state=%-6s mac=%s" % (d, state, mac))

    section("loaded kernel modules")
    for line in read("/proc/modules").splitlines():
        p = line.split()
        print("  %-16s size=%-8s used_by=%s" % (p[0], p[1], p[3]))

    section("input devices")
    for line in read("/proc/bus/input/devices").splitlines():
        if line.startswith(("I:", "N:")):
            print("  %s" % line.strip())

    section("v4l2")
    for base in ("/sys/class/video4linux", "/sys/class/media"):
        if not os.path.isdir(base):
            continue
        for d in sorted(os.listdir(base)):
            p = os.path.join(base, d)
            print("  %-12s name=%-18s %s" % (d, read(os.path.join(p, "name")),
                                             os.path.realpath(p)))

    section("sound")
    for line in read("/proc/asound/cards").splitlines():
        print("  %s" % line.strip())

    section("usb")
    for base in ("/sys/bus/usb/devices",):
        if not os.path.isdir(base):
            continue
        for d in sorted(os.listdir(base)):
            p = os.path.join(base, d)
            man = read(os.path.join(p, "manufacturer"))
            prod = read(os.path.join(p, "product"))
            if man or prod:
                print("  %-8s %s %s" % (d, man, prod))

    section("service processes")
    for pid in sorted((p for p in os.listdir("/proc") if p.isdigit()), key=int):
        comm = read("/proc/%s/comm" % pid)
        if comm.startswith("dji_") or comm in ("start_dji_system", "sdrs"):
            print("  %-18s pid=%-6s %s" % (comm, pid, cmdline(pid)[:80]))


if __name__ == "__main__":
    main()
