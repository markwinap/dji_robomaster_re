# DUML live probe — run ON the S1 device with python3.6.
# Sends DUSS_MB_CMD_RM_GET_TANK_WORK_MODE (0x3f/0x47, read-only, no payload)
# over the abstract unix message bus and prints the ACK.
import socket
import sys
import time

sys.path.insert(0, '/data/local/tmp')
from duml_codec import pack, unpack

MY_HOST = 906          # script host id: responders only ack known senders
SEQ = 0x0001


def addr(h):
    # mb socket names are (id//100)<<8 | id%100, e.g. 900 -> 0x900, 1707 -> 0x1107
    return '\0/duss/mb/' + hex((h // 100) * 256 + h % 100)


s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
s.bind(addr(MY_HOST))
s.settimeout(2.0)

pkt = pack(MY_HOST, 900, SEQ, 0x40, 0x3F, 0x47)  # REQ|NEED_ACK -> vt_air(900)
print('TX %d: %s' % (len(pkt), pkt.hex()))

for target in (900, 0):  # vt_air host (SDK default target), then mb router 0x0
    try:
        s.sendto(pkt, addr(target))
        print('sent to', addr(target))
        data, frm = s.recvfrom(1024)
        m = unpack(data)
        print('RX from %r: %s' % (frm, data.hex()))
        print('decoded:', m)
        break
    except Exception as e:
        print('  fail:', repr(e))

s.close()
