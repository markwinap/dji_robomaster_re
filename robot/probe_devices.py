#!/usr/bin/env python3
# Read-only device discovery over the DUML/DUSS message bus.  Runs ON THE S1
# (python3.6, stdlib only).  On the robot:
#     . /data/rmtools/rmenv && python /data/robotdev/probe_devices.py
#
# Three passes, all non-destructive:
#   1. enumerate @/duss/mb/0xNNN abstract sockets and map each to its owner
#      process (inode -> /proc/<pid>/fd)
#   2. burst-send the two liveness commands the stock SDK itself uses
#      (cmdset 0 COMMON: PING 0x00, GET_DEVICE_VERSION 0x01) to every host id,
#      including the modules that hang off the FC gateway on UART, then collect
#      replies for a couple of seconds
#   3. listen passively for unsolicited pushes
#
# Nothing here moves a motor or changes state: cmdset 0 / id 0x00 and 0x01 are
# pure reads (see dji_sdk_src/robomaster/rm_module.py: Debug.test1).
import os
import select
import socket
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, os.pardir, "tools")):
    if os.path.exists(os.path.join(_p, "duml_codec.py")):
        sys.path.insert(0, _p)
        break
import duml_codec as duml  # noqa: E402

MY_HOSTS = [906, 901, 902, 903, 904]   # 906 = script host (free on the S1)
CMDSET_COMMON = 0x00
CMD_PING = 0x00
CMD_VERSION = 0x01
CMD_MODSTAT = 0x4C          # GET_MODULE_SYS_STATUS (read-only status query)
NEED_ACK = 0x40

# host ids from dji_sdk_src/robomaster/rm_define.py, with the product string and
# owning daemon confirmed by the probe itself (pass 1 + pass 2 output).
KNOWN_HOSTS = {
    0: "mb router",
    100: "camera",
    200: "mobile",
    300: "FC core",
    305: "FC aux",
    306: "chassis",
    400: "gimbal",
    401: "gimbal ESC",
    700: "?700",
    701: "?701",
    801: "main controller",
    803: "scratch system",
    805: "vision (A805)",
    806: "?806",
    900: "FC / hdvt gateway",
    905: "scratch sys host",
    906: "scratch script host",
    907: "?907",
    1002: "?1002",
    1100: "battery",
    1200: "esc 0",
    1201: "esc 1",
    1202: "esc 2",
    1203: "esc 3",
    1707: "vision (mvision)",
    1900: "?1900",
    2200: "sensor adapter",
    2300: "shooter",
    2400: "armor hub",
    2401: "armor 1",
    2402: "armor 2",
    2403: "armor 3",
    2404: "armor 4",
    2405: "armor 5",
    2406: "armor 6",
    2900: "blackbox",
    3100: "?3100",
}
# everything we address: known ids + a small sweep of plausible ones
TARGETS = sorted(set(list(KNOWN_HOSTS) + [
    300, 301, 302, 303, 304, 305, 307, 401, 402, 802, 804, 807,
    1000, 1001, 1003, 1101, 1204, 1205, 2000, 2100, 2500, 2600, 2700, 2800,
    3000, 3101,
]))


def addr(h):
    """mb socket name for a host id.  The names are plain hex() output, not
    zero padded: 900 -> 0x900, 100 -> 0x100, 1707 -> 0x1107, 0 -> 0x0."""
    return "\0/duss/mb/" + hex((h // 100) * 256 + h % 100)


# Direct DUSS routes for the script client, from /system/etc/dji.json
# (scratch_service.mb_route_table.scratch_client): camera, vt_air, mvision,
# ve_air.  Everything else (chassis/gimbal/esc/shooter/armor/battery) is behind
# the FC gateway, so it is addressed by putting the module id in the header
# receiver field and physically sending to the gateway socket - exactly what
# event_client.send() does (default_target_address = @/duss/mb/0x900).
DIRECT_HOSTS = {0: "mb router", 100: "camera", 803: "ve_air", 900: "vt_air",
                1707: "mvision"}
FC_GATEWAY = 900


def target_addr(host, bound):
    """Prefer the host's own bus socket when it has one (the mb router will not
    proxy ids that are locally bound); otherwise go through the FC gateway."""
    if host in bound or host in DIRECT_HOSTS:
        return addr(host)
    return addr(FC_GATEWAY)


def owning_processes():
    """socket inode (int) -> [(pid, comm)] for every open fd on the box."""
    out = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            comm = open("/proc/%s/comm" % pid).read().strip()
        except (IOError, OSError):
            comm = "?"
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
            if link.startswith("socket:["):
                try:
                    ino = int(link[8:-1])
                except ValueError:
                    continue
                out.setdefault(ino, []).append((int(pid), comm))
    return out


def bus_sockets():
    """@/duss/... name -> socket inode (int), from /proc/net/unix.

    Column layout (kernel 3.10, `Num RefCount Protocol Flags Type St Inode
    Path`): field 6 is the decimal inode and field 7 the path.  The inode
    matches the `socket:[NNNN]` links under /proc/*/fd.  Abstract names print
    with a literal '@' where the sun_path NUL would be."""
    out = {}
    for line in open("/proc/net/unix").readlines()[1:]:
        parts = line.split()
        if len(parts) >= 8 and parts[7].lstrip("\0").startswith("@/duss"):
            out[parts[7].lstrip("\0")] = int(parts[6])
    return out


def bind_any():
    last = None
    for h in MY_HOSTS:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            s.bind(addr(h))
            return s, h
        except OSError as e:
            last = e
            s.close()
    raise SystemExit("cannot bind any script host (%s)" % last)


def pass1_sockets():
    """List the bus endpoints and which daemon owns each one.  Returns the set
    of host ids that already have their own socket on this box."""
    print("== pass 1: DUSS bus endpoints ==")
    inodes = owning_processes()
    bound = set()
    for name, inode in sorted(bus_sockets().items()):
        tag = ""
        if name.startswith("@/duss/mb/0x"):
            n = int(name[12:], 16)
            host = (n >> 8) * 100 + (n & 0xFF)
            bound.add(host)
            tag = "host %-5d %s" % (host, KNOWN_HOSTS.get(host, "?"))
        owners = ", ".join("%s(%d)" % (c, p) for p, c in inodes.get(inode, []))
        print("  %-22s %-24s %s" % (name, tag, owners or "?"))
    return bound


def dji_ver(b):
    """4 version bytes -> DJI dotted form; the wire stores them reversed
    (v01.02.01.17 is sent as 11 01 02 01)."""
    return "%d.%d.%d.%d" % (b[3], b[2], b[1], b[0])


def decode_version(data):
    """GET_DEVICE_VERSION reply: u16 prefix, 16-byte ASCII product string, then
    a tail whose bytes [4:8] are the firmware version in the same encoding as
    the outer header 0x64:0x68 of the *.pro.fw.sig containers (verified against
    module_firmware/00.06.0521).  tail[0:4] is boot/hw related, tail[8:] is a
    small trailer - layout not fully pinned down."""
    b = bytes(data)
    if len(b) < 18:
        return None
    name = b[2:18].split(b"\0")[0].decode("ascii", "replace")
    tail = b[18:]
    fw = dji_ver(tail[4:8]) if len(tail) >= 8 else "?"
    return b[:2].hex(), name, fw, " ".join("%02x" % c for c in tail)


def pass2_probes(sock, my_host, hosts, cmds, bound):
    print("\n== pass 2: liveness probes (%s) ==" % ", ".join(
        "cmdset 0x%02x/0x%02x" % (cs, cid) for cs, cid, _lbl in cmds))
    plan = {}
    errors = []
    seq = 0x100
    for host in hosts:
        phys = target_addr(host, bound)
        for cmdset, cmd, label in cmds:
            seq += 1
            plan[seq] = (host, cmd, label)
            pkt = duml.pack(my_host, host, seq, NEED_ACK, cmdset, cmd)
            try:
                sock.sendto(pkt, phys)
            except OSError as e:
                errors.append((host, phys, e))
                continue
            time.sleep(0.005)
    print("  sent %d requests to %d host ids (own socket: %s; via gateway %d: the rest)"
          % (len(plan), len(hosts),
             ", ".join(str(h) for h in sorted(set(hosts) & (set(bound) | set(DIRECT_HOSTS)))),
             FC_GATEWAY))
    if errors:
        for host, phys, e in errors[:5]:
            print("  send error host %d -> %s: %s" % (host, phys.replace("\0", "@"), e))

    hits = {}
    other = {}
    end = time.time() + 3.0
    while time.time() < end:
        r, _, _ = select.select([sock], [], [], 0.3)
        if not r:
            continue
        data, _frm = sock.recvfrom(4096)
        m = duml.unpack(data)
        if not m:
            continue
        src = m["sender"]
        if src == my_host:
            continue                       # our own request echoed back
        key = (src, m["cmd_set"], m["cmd_id"], m["seq"] in plan)
        other[key] = other.get(key, 0) + 1
        if m["seq"] in plan:
            host, cmd, label = plan[m["seq"]]
            hits.setdefault(host, []).append((label, m))
    if not hits:
        print("  no replies to cmdset 0 - the FC does not proxy these ids")
    for host in sorted(hits):
        for label, m in hits[host]:
            base = "  host %-5d %-18s %-4s ack=%-5s" % (
                host, KNOWN_HOSTS.get(host, "?"), label, m["ack"])
            if label == "ver":
                dv = decode_version(m["data"])
                if dv:
                    print("%s product=%-18r fw=%-13s pre=%s tail=%s"
                          % (base, dv[1], dv[2], dv[0], dv[3]))
                else:
                    print("%s data=%s" % (base, bytes(m["data"]).hex()))
            else:
                print("%s data=%s" % (base, bytes(m["data"]).hex()))
    silent = [h for h in hosts if h not in hits]
    if silent:
        print("  no reply from: %s" % ", ".join(str(h) for h in silent))
    return hits


def pass3_listen(sock, seconds=6):
    print("\n== pass 3: passive listen, %d s ==" % seconds)
    seen = {}
    end = time.time() + seconds
    while time.time() < end:
        r, _, _ = select.select([sock], [], [], 0.4)
        if not r:
            continue
        data, _frm = sock.recvfrom(4096)
        m = duml.unpack(data)
        if not m:
            continue
        key = (m["sender"], m["cmd_set"], m["cmd_id"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] <= 2:
            print("  from host %-5d %-18s cmdset 0x%02x id 0x%02x len %d %s"
                  % (m["sender"], KNOWN_HOSTS.get(m["sender"], "?"),
                     m["cmd_set"], m["cmd_id"], len(m["data"]),
                     bytes(m["data"]).hex()[:72]))
    print("  %d frames, %d distinct (host, cmdset, cmd)"
          % (sum(seen.values()), len(seen)))


def main():
    hosts = []
    for a in sys.argv[1:]:
        v = int(a, 0)
        # accept the bus-socket spelling too: 0x900 -> host 900
        if a.lower().startswith("0x") and (v & 0xFF) <= 99:
            v = (v >> 8) * 100 + (v & 0xFF)
        hosts.append(v)
    cmds = [(CMDSET_COMMON, CMD_PING, "ping"),
            (CMDSET_COMMON, CMD_VERSION, "ver"),
            (CMDSET_COMMON, CMD_MODSTAT, "modstat")]
    bound = pass1_sockets()
    sock, my_host = bind_any()
    print("\nbound %s as host %d" % (addr(my_host).replace("\0", "@"), my_host))
    try:
        pass2_probes(sock, my_host, hosts or TARGETS, cmds, bound)
        if not hosts:
            pass3_listen(sock)
    finally:
        sock.close()


if __name__ == "__main__":
    main()
