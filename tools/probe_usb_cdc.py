#!/usr/bin/env python3
"""probe_usb_cdc.py - talk DUML to the S1 over its USB gadget serial port.

Why: /system/etc/dji.json declares the USB gadget serial as a *DUML channel*
(`system_service.mb_route_table.system.28/29`: target `pc`, channel `uart`,
interface `/dev/ttyGS0`, baudrate 8000000, **protocol `v1`** = plain unencrypted
DUML framing, **status 1** = enabled as shipped).  So a USB **host** plugged into
the S1's USB port may get a plain DUML pipe to the same bus our on-device bridge
joins - with nothing installed on the robot.  That is the only bridge-free path
that stock firmware itself enables.  See NOTES/16_route_table.md §16.5.

The gadget function list is `rndis,mass_storage,bulk,acm` (init.usb.rc, which also
sets idVendor **2ca3** idProduct **001f** for that config), so the ACM function is
present and the node appears on the host as a CDC-ACM serial port.  Until a host
attaches, `android0/state` is DISCONNECTED and no process on the robot holds
/dev/ttyGS0 - which is why the port looks unused.

This tool is the experiment that decides whether that path is real.  It is
read-only apart from the DUML frames it sends, and `--dry-run` prints frames
without touching a device.

  ./probe_usb_cdc.py scan                     # nodes + confirm 2ca3:001f
  ./probe_usb_cdc.py watch 10 --dev auto      # plug in, see if the robot pushes
  ./probe_usb_cdc.py info                     # 00/4f GetProductVersion
  ./probe_usb_cdc.py handshake                # 3f/d4 -> 48/01 -> 3f/d5 -> 3f/d1
  ./probe_usb_cdc.py sweep                    # which sender host ids get an answer
  ./probe_usb_cdc.py cmd 3f/47                # any cmdset/cmdid
  ./probe_usb_cdc.py raw 550d0433c9090100403f4750ef
  ./probe_usb_cdc.py info --dry-run           # frames only, no device

`--dev auto` (the default) waits for a new /dev/cu.* node to appear, so you can
start the command and then plug the cable in.  Run order that answers the most
per step: `watch` (is the channel live at all?) -> `info` (does the router answer
a plain read?) -> `sweep` (which host id does it accept?) -> `handshake`.

Cable note: the S1's port is the **device** side of the gadget, so use a normal
host cable into the Mac.  The active config also carries rndis + mass_storage, so
macOS may offer to mount storage - decline it; the DUML channel is the ACM one.

Stdlib only, Python 3.6+.  No pyserial.
"""

import argparse
import glob
import os
import re
import select
import socket
import struct
import subprocess
import sys
import termios
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from duml_codec import crc8, crc16, hostid2packid, pack, unpack  # noqa: E402

# The robot's own gadget identity, from init.usb.rc's `rndis,mass_storage,bulk,acm`
# block (idVendor 2ca3, idProduct 1f).  Used only to label the right /dev/cu.* node.
DJI_USB = (0x2CA3, 0x001F)

ATTRI_ACK_FINISH = 0x40
MAX_FRAME = 4096


# ------------------------------------------------------------------ payloads ---

def p_product_version(file_type=4):
    """00/4f GetProductVersion: u8 file_type, 3 zero, 4 x 0xff (protocol.py)."""
    return bytes([file_type, 0, 0, 0, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])


def p_sdk_conn(client_ip='0.0.0.0', port=10100, connection=2, protocol=0):
    """3f/d4 SET_SDK_CONNECTION: u8 control, u8 host, u8 connection, u8 protocol,
    u8[4] ip, u16 port  (NOTES/13 §Step 1, gen-B `conn.py:285-328`).

    `connection`: 0 = WiFi AP, 1 = WiFi STA, 2 = RNDIS.  Over USB, RNDIS (2) is
    the closest match to a USB-attached host.  The ip/port fields advertise a UDP
    endpoint, which USB does not have - send them as zeros and see what answers.
    """
    return (b'\x00\x00' + bytes([connection & 0xFF, protocol & 0xFF])
            + socket.inet_aton(client_ip) + struct.pack('<H', port))


def p_vbus_add_node(node_packid):
    """48/01 VBUS_ADD_NODE: u8 node_id (a packid) + u32 0x03000000.

    On the network this is what pins the push endpoint to the sender's source
    address; over USB it is what registers our host slot on the vbus.
    """
    return struct.pack('<B', node_packid) + struct.pack('<I', 0x03000000)


def p_vbus_subscribe(node_packid, msg_id, uuid, freq_hz):
    """48/03 VBUS_SUBSCRIBE: node, msg_id, flags 0b10, sub_mode 0, num 1, u64 uuid, u16 Hz."""
    return (struct.pack('<BBB', node_packid, msg_id, 0x02) + b'\x00\x01'
            + struct.pack('<QH', uuid, freq_hz))


# Subject uuids, copied from robomaster_web packages/core/src/telemetry.ts (the
# values DJI's own client subscribes with).
SUBJECTS = {
    'velocity': 0x0002000949A4009C,
    'position': 0x00020009EEB7CECE,
    'attitude': 0x000200096B986306,
    'imu': 0x00020009A7985B8D,
    'esc': 0x00020009C14CB7C5,
    'battery': 0x000200096862229F,
    'chassisMode': 0x000200094FCB1146,
    'gimbalPos': 0x00020009F79B3C97,
    'tof': 0x0002000986E4C05A,
}


# Reference frames, every one produced by tools/rm_move.py `frames` (the 3f/47
# pair is also the README's live bus capture).  The selfcheck asserts this tool
# reproduces them byte for byte, so a payload-layout slip cannot ship silently.
REF_VECTORS = [
    # GET_TANK_WORK_MODE 906 -> 900
    (906, 900, 1, 0x3F, 0x47, b'', '550d0433c9090100403f4750ef'),
    # SET_SDK_CONNECTION (connection 0, port 10100)
    (906, 900, 10001, 0x3F, 0xD4, p_sdk_conn(connection=0),
     '55170438c9091127403fd4000000000000000074270577'),
    # VBUS_ADD_NODE
    (906, 900, 10002, 0x48, 0x01, p_vbus_add_node(0xC9),
     '551204c7c9091227404801c9000000036070'),
]


# ------------------------------------------------------------------ framing ---

class Deframer(object):
    """Byte stream -> DUML frames, resyncing on 0x55 after any desync.

    Serial is a stream (datagram boundaries are gone), so length comes from the
    header: len = (b2 & 0x03) << 8 | b1, and it is the *whole* frame length.
    """

    def __init__(self):
        self.buf = bytearray()
        self.dropped = bytearray()
        self.synced = False

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            if not self.buf:
                break
            if self.buf[0] != 0x55:
                self.dropped.append(self.buf.pop(0))
                continue
            if len(self.buf) < 4:
                break
            if crc8(bytes(self.buf[0:3])) != self.buf[3]:
                self.dropped.append(self.buf.pop(0))
                continue
            ln = (self.buf[2] & 0x03) * 256 | self.buf[1]
            if ln < 5 or ln > MAX_FRAME:
                self.dropped.append(self.buf.pop(0))
                continue
            if len(self.buf) < ln:
                break
            frame = bytes(self.buf[:ln])
            del self.buf[:ln]
            if crc16(frame[:-2]) != (frame[-1] << 8 | frame[-2]):
                self.dropped.append(frame[0])
                continue
            self.synced = True
            out.append(frame)
        return out


def describe(buf):
    pkt = unpack(buf)
    if pkt is None:
        return 'non-DUML: %s' % buf[:40].hex()
    return ('%02x/%02x sender=%d receiver=%d seq=%d attri=%02x%s len=%d data=%s'
            % (pkt['cmd_set'], pkt['cmd_id'], pkt['sender'], pkt['receiver'], pkt['seq'],
               pkt['cmd_type'], ' ACK' if pkt['ack'] else '', pkt['len'],
               bytes(bytearray(pkt['data']))[:40].hex()))


# ------------------------------------------------------------------- serial ---

def baud_const(name):
    for cand in name:
        v = getattr(termios, cand, None)
        if v is not None:
            return cand, v
    raise SystemExit('no usable baud constant')


def open_serial(path, baud_names):
    """Raw 8N1, non-blocking open (a CDC node can block on DCD otherwise)."""
    baud_name, baud = baud_const(baud_names)
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        a = termios.tcgetattr(fd)
        iflag, oflag, cflag, lflag, _is, _os, cc = a
        cflag &= ~(termios.PARENB | termios.CSTOPB | termios.CSIZE)
        cflag |= termios.CS8 | termios.CREAD | termios.CLOCAL
        iflag &= ~(getattr(termios, 'BRKINT', 0) | termios.ICRNL | termios.INPCK
                   | termios.ISTRIP | termios.IXON)
        lflag &= ~(termios.ECHO | termios.ICANON | termios.ISIG | termios.IEXTEN
                   | termios.OPOST)
        cc[termios.VMIN] = 0
        cc[termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW,
                          [iflag, oflag, cflag, lflag, baud, baud, cc])
        termios.tcflush(fd, termios.TCIOFLUSH)
    except termios.error as exc:
        os.close(fd)
        raise SystemExit('tcsetattr on %s failed: %s' % (path, exc))
    # Assert modem lines where the platform exposes them; CDC-ACM usually ignores
    # this, but some gadget drivers only start the IN pipe once DTR is up.  Linux
    # spells these TCM_*, macOS spells them TIOCM_*.
    dtr = getattr(termios, 'TCM_DTR', None) or getattr(termios, 'TIOCM_DTR', None)
    rts = getattr(termios, 'TCM_RTS', None) or getattr(termios, 'TIOCM_RTS', None)
    bis = getattr(termios, 'TIOCMBIS', None)
    if dtr and rts and bis is not None:
        try:
            import fcntl
            fcntl.ioctl(fd, bis, dtr | rts)
        except (OSError, ImportError):
            pass
    try:
        actual = termios.tcgetattr(fd)
        print('opened %s raw 8N1, line coding %s (nominal - CDC-ACM line coding '
              'is advisory; the robot side is 8000000)' % (path, baud_name))
        del actual
    except termios.error:
        print('opened %s raw 8N1 %s' % (path, baud_name))
    return fd


def read_some(fd, seconds):
    """Up to `seconds` of waiting; returns b'' on timeout."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        r, _, _ = select.select([fd], [], [], max(0.0, deadline - time.time()))
        if r:
            try:
                data = os.read(fd, 4096)
            except OSError:
                return b''
            if data:
                return data
    return b''


# ------------------------------------------------------------------ session ---

class Link(object):
    def __init__(self, fd, sender, receiver, seq_start=1, verbose=True):
        self.fd = fd
        self.sender = sender
        self.receiver = receiver
        self.seq = seq_start
        self.fr = Deframer()
        self.verbose = verbose

    def send(self, cmd_set, cmd_id, payload=b'', receiver=None, sender=None,
             label=None):
        f = pack(sender if sender is not None else self.sender,
                 receiver if receiver is not None else self.receiver,
                 self.seq, ATTRI_ACK_FINISH, cmd_set, cmd_id, payload)
        self.seq += 1
        print('  -> %02x/%02x %-22s %s' % (cmd_set, cmd_id, label or '', f.hex()))
        if self.fd is not None:
            os.write(self.fd, f)
        return f

    def listen(self, seconds, want_seq=None):
        """Collect frames for `seconds`.  Returns (frames, raw_bytes)."""
        got, raw = [], bytearray()
        if self.fd is None:
            return got, bytes(raw)
        self.fr.dropped = bytearray()
        deadline = time.time() + seconds
        while time.time() < deadline:
            data = read_some(self.fd, max(0.001, deadline - time.time()))
            if not data:
                break
            raw += data
            for f in self.fr.feed(data):
                got.append(f)
                if self.verbose:
                    print('  <- %s' % describe(f))
        if self.fr.dropped:
            # The gadget pushes continuously, so the port always opens with one
            # frame in flight: the first discarded run is that frame's tail, not
            # corruption.  Verified offline - 175 consecutive frames, zero CRC
            # failures, once the stream is entered at a boundary.
            note = ('partial frame in flight at open' if not self.fr.synced
                    else 'UNSYNCED - stream problem')
            print('  (%d bytes skipped, %s: %s)'
                  % (len(self.fr.dropped), note, bytes(self.fr.dropped)[:48].hex()))
        if want_seq is not None:
            got = [f for f in got if unpack(f) and unpack(f)['seq'] == want_seq]
        return got, bytes(raw)

    def ask(self, cmd_set, cmd_id, payload=b'', receiver=None, sender=None,
            label=None, wait=2.0):
        f = self.send(cmd_set, cmd_id, payload, receiver, sender, label)
        seq = unpack(f)['seq']
        got, raw = self.listen(wait, want_seq=seq)
        if not got and raw and self.verbose:
            print('     (bytes but no matching frame)')
        if not got:
            print('     no reply')
        return got


# ------------------------------------------------------------------ commands ---

# Nodes that exist on every Mac and are never the robot.
BUILTIN_NODES = ('/dev/cu.Bluetooth-Incoming-Port', '/dev/cu.debug-console')


def cmd_scan(args):
    print('serial nodes (USB-ish ones marked):')
    nodes = sorted(glob.glob('/dev/cu.*'))
    for n in nodes:
        tag = ''
        if n in BUILTIN_NODES:
            tag = '   (built in)'
        elif 'usb' in os.path.basename(n):
            tag = '   <== looks like a USB CDC node'
        print('  %s%s' % (n, tag))
    if not nodes:
        print('  (none)')
    print('\nUSB devices (looking for %04x:%04x = the S1 gadget):' % DJI_USB)
    found = usb_identity()
    if not found:
        print('  (ioreg and system_profiler both gave nothing - they are often '
              'blocked in\n   sandboxes; the node list above is enough)')
    for vid, pid, name in found:
        tag = '  <== S1 gadget' if (vid, pid) == DJI_USB else ''
        print('  %04x:%04x  %s%s' % (vid, pid, name, tag))
    print('\nIf the S1 enumerates but no new /dev/cu.* node appears, the ACM '
          'function is not\nin the active config.  Robot side, both must hold:\n'
          '  getprop sys.usb.config      -> rndis,mass_storage,bulk,acm\n'
          '  cat /sys/class/android_usb/android0/f_acm/instances -> 1')


def usb_identity():
    """Best-effort USB inventory: ioreg first, then system_profiler."""
    out = []
    try:
        txt = subprocess.check_output(['ioreg', '-r', '-c', 'IOUSBHostDevice',
                                       '-l', '-w', '0'], timeout=20).decode('utf-8', 'replace')
        for blob in re.split(r'\n  \+-o', txt):
            name = re.search(r'\+-o\s+([^\s,]+)', blob)
            vid = re.search(r'"idVendor"\s*=\s*"?(0x[0-9a-fA-F]+|\d+)', blob)
            pid = re.search(r'"idProduct"\s*=\s*"?(0x[0-9a-fA-F]+|\d+)', blob)
            if name and vid and pid:
                out.append((int(vid.group(1), 0), int(pid.group(1), 0), name.group(1)))
        if out:
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        txt = subprocess.check_output(['system_profiler', '-xml', 'SPUSBDataType'],
                                      timeout=30).decode('utf-8', 'replace')
        for blob in re.findall(r'<dict>.*?</dict>', txt, re.S):
            name = re.search(r'<key>_name</key><string>(.*?)</string>', blob)
            vid = re.search(r'<key>vendor_id</key><(?:integer|string)>(.*?)<', blob)
            pid = re.search(r'<key>product_id</key><(?:integer|string)>(.*?)<', blob)
            if name and vid and pid:
                out.append((int(vid.group(1), 0), int(pid.group(1), 0), name.group(1)))
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def resolve_dev(args):
    """Turn --dev auto into a real node: the first new /dev/cu.* that appears.

    The gadget only enumerates once a host attaches, and macOS names the node
    unpredictably (usbmodemNNNN, usbserial-…), so waiting for a *new* node beats
    guessing a name.
    """
    if args.dev and args.dev != 'auto':
        return args.dev
    usb = sorted(n for n in glob.glob('/dev/cu.*')
                 if '/cu.usb' in n)
    if usb:
        print('using existing USB node: %s' % usb[0])
        return usb[0]
    before = set(glob.glob('/dev/cu.*'))
    print('waiting up to %.0fs for the S1 to enumerate a serial node - plug the '
          'cable in now' % args.appear)
    deadline = time.time() + args.appear
    while time.time() < deadline:
        new = sorted(set(glob.glob('/dev/cu.*')) - before)
        if new:
            print('  appeared: %s' % ', '.join(new))
            return new[0]
        time.sleep(0.4)
    print('  nothing appeared.  Candidates already present: %s'
          % (', '.join(sorted(set(glob.glob('/dev/cu.*')) - set(BUILTIN_NODES))) or 'none'))
    raise SystemExit('no node; pass --dev /dev/cu.… explicitly, or check the '
                     'robot-side checks in `scan`')


def cmd_watch(args):
    fd = require_dev(args)
    link = Link(fd, args.sender, args.receiver)
    print('listening %ds, sending nothing first - does the robot push unsolicited\n'
          'DUML on attach?  (If it does, the channel is live before any handshake.)'
          % args.wait)
    got, raw = link.listen(args.wait)
    if not raw:
        print('  silence on attach')
    print('\nnow asking 00/4f GetProductVersion (receiver %d):' % args.receiver)
    link.ask(0x00, 0x4F, p_product_version(), label='GetProductVersion', wait=args.wait)


def cmd_info(args):
    fd = require_dev(args)
    link = Link(fd, args.sender, args.receiver)
    link.ask(0x00, 0x4F, p_product_version(), label='GetProductVersion', wait=args.wait)
    link.ask(0x00, 0x01, b'', label='GET_DEVICE_VERSION', wait=args.wait)
    link.ask(0x3F, 0x47, b'', label='GET_TANK_WORK_MODE', wait=args.wait)


def cmd_handshake(args):
    fd = require_dev(args)
    link = Link(fd, args.sender, args.receiver)
    print('documented network order is 3f/d4 (proxy 30030) -> 48/01 (cmd 20020) ->\n'
          '3f/d5 heartbeat -> 3f/d1.  Over USB there are no ports, so the receiver\n'
          'byte does the dispatch: proxy-side commands belong to host 900 (0x09).\n')
    steps = [
        (0x3F, 0xD4, p_sdk_conn(connection=args.connection), 'SET_SDK_CONNECTION'),
        (0x48, 0x01, p_vbus_add_node(hostid2packid(link.sender)), 'VBUS_ADD_NODE'),
        (0x3F, 0xD5, b'', 'HEARTBEAT'),
        (0x3F, 0xD1, b'\x01', 'RM_SDK_MODE_SET on'),
    ]
    for cs, cid, pl, label in steps:
        got = link.ask(cs, cid, pl, label=label, wait=args.wait)
        if not got and fd is not None:
            print('     ^^ first unanswered step - vary --sender / --receiver before\n'
                  '     going further (see `sweep`)')
            return 1
    if fd is None:
        print('\n(dry run: frames only, nothing was sent)')
        return 0
    print('\nAll four answered.  Now proving the session *sticks*: 3f/d5 at 1 Hz for\n'
          '%.0fs.  A gap over 3 s drops the session, so if replies stop, the channel\n'
          'is one-way and the session state machine is not what the network is.'
          % (3 * args.wait))
    alive = 0
    end = time.time() + 3 * args.wait
    while time.time() < end:
        got = link.ask(0x3F, 0xD5, b'', label='HEARTBEAT', wait=args.wait)
        if got:
            alive += 1
    print('\nheartbeats answered: %d' % alive)
    if alive:
        print('USB CDC handshake holds - the bridge-free path is real.')
    return 0


def cmd_sweep(args):
    """Which sender host ids does the router accept on this channel?

    On the raw bus, 906 is ACK-able and an unknown 902 is silently dropped
    (README §Behavioral findings).  The `pc` route item declares target `pc`
    index 0/1, so the router may rewrite or validate the sender - this decides
    what host id a USB-attached client must claim.
    """
    fd = require_dev(args)
    link = Link(fd, args.sender, args.receiver, verbose=False)
    cands = ([int(x) for x in args.senders.split(',')] if args.senders
             else [906, 900, 901, 902, 903, 904, 905, 907, 100, 200, 300, 400,
                   500, 600, 700, 800, 1000, 1100, 1200])
    print('probing 00/4f GetProductVersion from %d sender host ids:' % len(cands))
    answered = []
    for h in cands:
        got = link.ask(0x00, 0x4F, p_product_version(), sender=h,
                       label='from %d (packid %02x)' % (h, hostid2packid(h)),
                       wait=args.wait)
        mark = 'ANSWER' if got else 'silence'
        print('     sender %-5d packid %02x  %s' % (h, hostid2packid(h), mark))
        if got:
            answered.append(h)
            for f in got:
                print('        %s' % describe(f))
    print('\nanswered by: %s' % (answered or 'none - try --receiver variations'))
    return 0


def cmd_talkers(args):
    """Passive inventory: who talks to whom on this channel, and how often."""
    fd = require_dev(args)
    link = Link(fd, args.sender, args.receiver, verbose=False)
    print('listening %.0fs, sending nothing' % args.wait)
    got, raw = link.listen(args.wait)
    tally = {}
    for f in got:
        p = unpack(f)
        if p:
            key = ('%02x/%02x' % (p['cmd_set'], p['cmd_id']),
                   '%d -> %d' % (p['sender'], p['receiver']))
            tally[key] = tally.get(key, 0) + 1
    print('\n%d frames, %d distinct streams:' % (len(got), len(tally)))
    for (cmd, path), n in sorted(tally.items(), key=lambda kv: -kv[1]):
        print('  %-9s %-14s %d' % (cmd, path, n))
    print('\nThe receiver ids in these pushes are the host slots this channel is\n'
          'wired to - claim one of them as --sender and the router should answer.')


def cmd_probe(args):
    """Read-only requests from our host slot to each device on the bus.

    The passive capture shows the robot pushing to host 1000, so that is the
    default sender.  Receivers are the devices seen broadcasting: 306 FC,
    400 gimbal, 2300 gun, 2401 ARM, plus 900 (the mb router host we used on the
    on-device bridge) as a control.
    """
    fd = require_dev(args)
    link = Link(fd, args.sender, args.receiver, verbose=False)
    receivers = [int(x) for x in args.receivers.split(',')]
    reads = [
        (0x00, 0x01, b'', 'GET_DEVICE_VERSION'),
        (0x3F, 0x47, b'', 'GET_TANK_WORK_MODE'),
        (0x00, 0x4F, p_product_version(), 'GetProductVersion'),
    ]
    answered = []
    for r in receivers:
        for cs, cid, pl, label in reads:
            got = link.ask(cs, cid, pl, receiver=r,
                           label='%s -> %d' % (label, r), wait=args.wait)
            if got:
                answered.append((r, '%02x/%02x' % (cs, cid)))
                for f in got:
                    print('     %s' % describe(f))
            else:
                print('     sender %d -> receiver %-5d %02x/%02x %-19s silence'
                      % (args.sender, r, cs, cid, label))
    print('\nanswered: %s' % (answered or 'none'))
    return 0 if answered else 1


def cmd_telem(args):
    """Prove telemetry flows: 48/01 add node, 48/03 subscribe, then count 48/08 pushes.

    This is the read half of the bridge-free path.  If pushes arrive, a gateway
    can close the loop - command an action and read the resulting state change -
    with nothing installed on the robot.

    vbus lives on the mb router (host 900), not on the FC: sending 48/01 to 306
    gets retcode 2 and no pushes.
    """
    fd = require_dev(args)
    link = Link(fd, args.sender, args.proxy, verbose=False)
    node = hostid2packid(link.sender)
    got = link.ask(0x48, 0x01, p_vbus_add_node(node), label='48/01 VBUS_ADD_NODE',
                   wait=args.wait)
    if got and unpack(got[0])['data'][0] not in (0, 0x50):
        print('     48/01 rejected (retcode %d)' % unpack(got[0])['data'][0])
    clear_subscriptions(link, node)
    link.send(0x3F, 0xD5, b'', label='3f/d5 HEARTBEAT')
    names = [n.strip() for n in args.subjects.split(',') if n.strip() in SUBJECTS]
    msg_names = {}
    for i, n in enumerate(names, start=1):
        msg_names[i] = n
        subscribe(link, node, i, n, args.hz)
    print('\nlistening %.0fs for 48/08 pushes (heartbeat kept at 1 Hz)' % args.seconds)
    counts = {}
    end = time.time() + args.seconds
    while time.time() < end:
        for f in link.listen(1.0)[0]:
            p = unpack(f)
            if p and p['cmd_set'] == 0x48 and p['cmd_id'] == 0x08:
                mid = p['data'][1] if len(p['data']) > 1 else -1
                key = msg_names.get(mid, 'msg%d' % mid)
                counts[key] = counts.get(key, 0) + 1
        link.send(0x3F, 0xD5, b'', label='3f/d5 HEARTBEAT')
    print('\npushes received:')
    for k, n in sorted(counts.items()):
        print('  %-12s %d  (%.1f Hz)' % (k, n, n / args.seconds))
    if not counts:
        print('  none - the subscription was accepted but nothing was pushed')
    # Teardown: subscriptions outlive the link, so leave no pushes running.
    for i in range(1, len(names) + 1):
        link.send(0x48, 0x04, bytes([0, node, i]))
        link.listen(0.1)
    return 0 if counts else 1


def clear_subscriptions(link, node, count=16):
    """48/04 for msg ids 1..count.

    Measured on the S1: subscriptions survive the host disconnecting, and a
    SUB onto an id that is still occupied answers retcode 0x23 and is silently
    ignored - the client then reads whatever the previous run left there under
    its own id.  Deleting the whole range first makes a run reproducible.  A
    delete for an id that is not bound answers retcode 0x05, which is benign.
    """
    for mid in range(1, count + 1):
        link.send(0x48, 0x04, bytes([0, node, mid]))
        link.listen(0.12)


def subscribe(link, node, msg_id, name, hz=10):
    """48/04 then 48/03 - subscriptions survive the host disconnecting.

    Measured: after unplugging and re-plugging (and after a fresh 48/01), the
    robot kept pushing the previous run's subjects.  Re-subscribing a msg_id
    that is already taken is silently ignored, so a client that does not delete
    first ends up reading the wrong subject under its own id.
    """
    link.send(0x48, 0x04, bytes([0, node, msg_id]), label='48/04 DEL msg %d' % msg_id)
    return link.ask(0x48, 0x03, p_vbus_subscribe(node, msg_id, SUBJECTS[name], hz),
                    label='48/03 SUB %s as msg %d @%dHz' % (name, msg_id, hz))


def p_gimbal_goto(yaw=None, pitch=None, speed=60, action_id=0):
    """3f/b0 GIMBAL_MOVE_TO (17-byte payload, NOTES/14 s6.5).

    coordinate 4 (YCPN, absolute) = what DJI's SDK `moveto` sends; 0 (NED) makes
    the gimbal refuse to move (NOTES/13 s7.1).  Angles are degrees * 10.  Byte 1
    is ctrl | pushFreq<<2, ctrl 0 = start, 1 = cancel.

    action_id is a *task handle*, not padding: the FC keys its gimbal task on it
    and reports progress out-of-band as 3f/b1.  Reusing an id whose task the FC
    still considers running gets an ack of 0000 and no motion.  Measured on the
    S1, so a driver must increment it.
    """
    valid = 0
    if yaw is not None:
        valid |= 0b001
    if pitch is not None:
        valid |= 0b100
    return (bytes([action_id & 0xFF, 0x04]) + bytes([valid | (4 << 3)])
            + struct.pack('<hhhHHHH', int(round((yaw or 0) * 10)), 0,
                          int(round((pitch or 0) * 10)), 0, speed, 0, speed))


def p_gimbal_recenter(speed=60, action_id=0, cancel=False):
    """3f/b2 GIMBAL_RESET_POSITION (9-byte payload).

    cancel=True sends ctrl 1, which measured as the only call that clears the
    return_center bit (gimbal_pos flags bit 2) that 3f/b2 itself latches.
    """
    return (bytes([action_id & 0xFF, 0x05 if cancel else 0x04, 0x01])
            + struct.pack('<HHH', speed, 0, speed))


def parse_action_push(data):
    """3f/b1 RM_GIMBAL_POSITION_TASK_PUSH: id, percent, state, then i16 yaw/roll/pitch."""
    data = bytes(data)
    if len(data) < 9:
        return None
    yaw, roll, pitch = struct.unpack_from('<hhh', data, 3)
    return {'action_id': data[0], 'percent': data[1], 'state': data[2],
            'yaw': yaw / 10.0, 'roll': roll / 10.0, 'pitch': pitch / 10.0}



def parse_gimbal_pos(data):
    """48/08 gimbalPos body: sub_mode, msg_id, then i16 deg*10 x4 + flags.

    flags = (return_center << 2) | option_mode.  return_center latches to 1 after
    a 3f/b2 recenter (measured).
    """
    data = bytes(data)
    if len(data) < 10:
        return None
    return {'yaw_ground': struct.unpack_from('<h', data, 2)[0] / 10.0,
            'pitch_ground': struct.unpack_from('<h', data, 4)[0] / 10.0,
            'yaw': struct.unpack_from('<h', data, 6)[0] / 10.0,
            'pitch': struct.unpack_from('<h', data, 8)[0] / 10.0,
            'flags': data[10] if len(data) > 10 else 0}


def cmd_move(args):
    """Closed loop over one cable: command the gimbal, read the angle back.

    Nothing is installed on the robot, so this is the proof that the USB CDC
    channel is a real control path and not just a telemetry tap.  The gimbal is
    the safe actuator to test - it cannot drive the robot into anything.
    """
    fd = require_dev(args)
    link = Link(fd, args.sender, args.proxy, verbose=False)
    node = hostid2packid(link.sender)
    # SDK mode is a hard prerequisite for actuation on hardware (NOTES/13 s4).
    link.ask(0x3F, 0xD1, b'\x01', receiver=args.proxy, label='3f/d1 SDK mode on')
    link.ask(0x3F, 0x19, b'\x01', receiver=306, label='3f/19 chassis work mode')
    link.ask(0x48, 0x01, p_vbus_add_node(node), label='48/01 VBUS_ADD_NODE')
    clear_subscriptions(link, node)
    subscribe(link, node, 1, 'gimbalPos', 10)

    def sample(seconds):
        seen = []
        pushes = []
        end = time.time() + seconds
        while time.time() < end:
            for f in link.listen(0.5)[0]:
                p = unpack(f)
                if (p and p['cmd_set'] == 0x48 and p['cmd_id'] == 0x08
                        and len(p['data']) > 1 and p['data'][1] == 1):
                    g = parse_gimbal_pos(p['data'])
                    if g:
                        g['flags'] = p['data'][10] if len(p['data']) > 10 else 0
                        seen.append(g)
                elif p and p['cmd_set'] == 0x3F and p['cmd_id'] == 0xB1:
                    a = parse_action_push(p['data'])
                    if a:
                        pushes.append(a)
        link.send(0x3F, 0xD5, b'', label='3f/d5 HEARTBEAT')
        return seen, pushes

    before, _ = sample(1.5)
    if not before:
        print('no gimbalPos telemetry - cannot verify movement')
        return 1
    start = before[-1]
    print('\nstart  yaw=%7.1f  pitch=%7.1f  flags=0x%02x  (%d samples)'
          % (start['yaw'], start['pitch'], start['flags'], len(before)))

    # action_id is a task handle: the FC keys the gimbal task on it, so a driver
    # that reuses an id gets an ack and no motion (measured, see NOTES/13 s6).
    target = max(-150.0, min(150.0, start['yaw'] + args.degrees))
    got = link.ask(0x3F, 0xB0, p_gimbal_goto(yaw=target, action_id=1), receiver=400,
                   label='3f/b0 GIMBAL_MOVE_TO yaw=%.1f' % target)
    for f in got:
        print('     %s' % describe(f))
    after, pushes = sample(2.5)
    if pushes:
        last = pushes[-1]
        print('     %d x 3f/b1 task push, last: percent=%d state=%d yaw=%.1f'
              % (len(pushes), last['percent'], last['state'], last['yaw']))
    else:
        print('     no 3f/b1 task push - the FC accepted the request but started no task')
    if after:
        end = after[-1]
        print('after  yaw=%7.1f  pitch=%7.1f  flags=0x%02x  (%d samples)'
              % (end['yaw'], end['pitch'], end['flags'], len(after)))
        swing = max(a['yaw'] for a in after) - min(a['yaw'] for a in after)
        print('delta  yaw=%+.1f deg, peak-to-peak during move=%.1f deg'
              % (end['yaw'] - start['yaw'], swing))
        moved = abs(end['yaw'] - start['yaw']) > 5 or swing > 5
    else:
        moved = False
        print('no telemetry after the command')

    got = link.ask(0x3F, 0xB2, p_gimbal_recenter(action_id=2), receiver=400,
                   label='3f/b2 GIMBAL_RESET_POSITION')
    for f in got:
        print('     %s' % describe(f))
    rest, _ = sample(2.0)
    if rest:
        print('rest   yaw=%7.1f  pitch=%7.1f  flags=0x%02x'
              % (rest[-1]['yaw'], rest[-1]['pitch'], rest[-1]['flags']))
    # 3f/b2 latches gimbal_pos flags bit 2 (return_center); sending it again with
    # ctrl=1 clears it, which is what leaves the gimbal accepting new moves.
    link.send(0x3F, 0xB2, p_gimbal_recenter(action_id=3, cancel=True), receiver=400,
              label='3f/b2 cancel (clears return_center)')
    link.send(0x48, 0x04, bytes([0, node, 1]), label='48/04 DEL msg 1 (teardown)')
    print('\n%s' % ('ACTUATION VERIFIED over USB CDC, nothing installed on the robot'
                    if moved else 'no measurable gimbal movement'))
    return 0 if moved else 1


def cmd_cmd(args):
    cs, cid = (int(x, 16) for x in args.arg.split('/'))
    fd = require_dev(args)
    link = Link(fd, args.sender, args.receiver)
    pl = bytes.fromhex(args.payload) if args.payload else b''
    link.ask(cs, cid, pl, label='user frame', wait=args.wait)


def cmd_raw(args):
    blob = bytes.fromhex(args.arg.replace(' ', ''))
    fd = require_dev(args)
    print('  -> raw %s' % blob.hex())
    if fd is not None:
        os.write(fd, blob)
    Link(fd, args.sender, args.receiver).listen(args.wait)


def require_dev(args):
    if args.dry_run:
        print('DRY RUN - no device touched')
        return None
    return open_serial(resolve_dev(args), args.baud.split(','))


# --------------------------------------------------------------------- main ---

def selfcheck():
    for sender, receiver, seq, cs, cid, pl, want in REF_VECTORS:
        got = pack(sender, receiver, seq, ATTRI_ACK_FINISH, cs, cid, pl)
        assert got.hex() == want, ('%02x/%02x' % (cs, cid), got.hex(), want)
    d = Deframer()
    junk = b'\x00\xff\x10'
    first = bytes.fromhex(REF_VECTORS[0][6])
    assert d.feed(junk + first + first[:5]) == [first]
    assert d.feed(first[5:]) == [first]
    print('selfcheck OK: %d reference frames + stream resync' % len(REF_VECTORS))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('what', choices=['scan', 'watch', 'info', 'handshake', 'sweep',
                                     'talkers', 'probe', 'telem', 'move', 'cmd', 'raw'])
    ap.add_argument('arg', nargs='?', help='cmd spec (3f/47) or raw hex')
    ap.add_argument('--dev', default='auto',
                    help='serial node; `auto` waits for the S1 node to appear '
                         '(default)')
    ap.add_argument('--appear', type=float, default=25.0,
                    help='seconds `--dev auto` waits for the node')
    ap.add_argument('--baud', default='B921600,B460800,B230400,B115200',
                    help='termios constants to try, in order (advisory on CDC-ACM)')
    ap.add_argument('--sender', type=int, default=1000,
                    help='sender host id to claim.  1000 is the slot the robot '
                         'already pushes to on this channel (906 = the on-device '
                         'bridge slot, which this channel ignores)')
    ap.add_argument('--receiver', type=int, default=306,
                    help='receiver host id; 306 = FC, 400 = gimbal, 2300 = gun')
    ap.add_argument('--proxy', type=int, default=900,
                    help='receiver for vbus/proxy cmds (48/xx, 3f/d1, 3f/33): '
                         '900 = the mb router host running dji_hdvt_uav')
    ap.add_argument('--receivers', default='306,400,2300,2401,900',
                    help='comma list for `probe`')
    ap.add_argument('--subjects', default='attitude,gimbalPos,esc,battery',
                    help='comma list for `telem` (see SUBJECTS in this file)')
    ap.add_argument('--hz', type=int, default=10, help='subscribe rate for `telem`')
    ap.add_argument('--seconds', type=float, default=6.0,
                    help='seconds `telem` counts pushes')
    ap.add_argument('--degrees', type=float, default=20.0,
                    help='yaw step for `move` (absolute YCPN target = start + this)')
    ap.add_argument('--connection', type=int, default=2,
                    help='3f/d4 connection byte: 0 AP, 1 STA, 2 RNDIS (default 2)')
    ap.add_argument('--payload', default='', help='hex payload for `cmd`')
    ap.add_argument('--senders', default='', help='comma list for `sweep`')
    ap.add_argument('--wait', type=float, default=2.5, help='seconds to wait per step')
    ap.add_argument('--dry-run', action='store_true', help='print frames, open nothing')
    args = ap.parse_args()

    selfcheck()
    if args.what == 'scan':
        return cmd_scan(args)
    if args.what == 'watch':
        args.wait = float(args.arg) if args.arg else args.wait
        return cmd_watch(args)
    if args.what == 'handshake':
        return cmd_handshake(args)
    if args.what == 'sweep':
        return cmd_sweep(args)
    if args.what == 'talkers':
        args.wait = float(args.arg) if args.arg else args.wait
        return cmd_talkers(args)
    if args.what == 'probe':
        return cmd_probe(args)
    if args.what == 'telem':
        return cmd_telem(args)
    if args.what == 'move':
        return cmd_move(args)
    if args.what == 'info':
        return cmd_info(args)
    if args.what == 'cmd':
        if not args.arg or not re.match(r'^[0-9a-fA-F]{2}/[0-9a-fA-F]{2}$', args.arg):
            raise SystemExit('cmd wants a spec like 3f/47')
        return cmd_cmd(args)
    if args.what == 'raw':
        if not args.arg:
            raise SystemExit('raw wants hex')
        return cmd_raw(args)


if __name__ == '__main__':
    sys.exit(main() or 0)
