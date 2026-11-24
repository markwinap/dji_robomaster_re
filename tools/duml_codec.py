# DUML v1 (DUSS mb) packet codec — standalone, Python 3.6+ (runs on the S1 device).
# Reverse-engineered from /data/dji_scratch/src/robomaster/{duss_event_msg,duml_crc}.py
#
# Packet layout (little-endian):
#   0x00  0x55              SOF
#   0x01  len_lo            total packet length (incl. header+crc), 10 bits
#   0x02  len_hi (2 bits) | reserved
#   0x03  crc8(0x00..0x02, init 0x77, poly 0x31 reflected=0x8c)
#   0x04  sender   packid: cat=(host//100)&0x1f | ((host%100)<<5)
#   0x05  receiver packid (same encoding)
#   0x06  seq_lo
#   0x07  seq_hi
#   0x08  cmd_type: bit7 ACK, bit6 NEED_ACK, bit5 NEED_ACK_NO_FINISH, bits0-2 enc
#   0x09  cmd_set (0x3f = RM)
#   0x0a  cmd_id
#   0x0b.. payload
#   -2,-1 crc16 over bytes 0x00..payload_end, init 0x3692, poly 0x1021 reflected=0x8408, lo,hi

import ast
import re

_HERE = __import__('os').path.dirname(__import__('os').path.abspath(__file__))
_src = open(_HERE + '/duml_crc_tables.py').read()
CRC8_TABLE = ast.literal_eval(re.search(r'crc8_table=(\[.*?\])', _src, re.S).group(1))
CRC16_TABLE = ast.literal_eval(re.search(r'crc16_table=(\[.*?\])', _src, re.S).group(1))

CRCH_INIT = 0x77
CRC_INIT = 0x3692


def crc8(data, init=CRCH_INIT):
    for b in data:
        init = CRC8_TABLE[init ^ b]
    return init


def crc16(data, init=CRC_INIT):
    for b in data:
        init = ((init >> 8) & 0xFF) ^ CRC16_TABLE[(init ^ b) & 0xFF]
    return init


def hostid2packid(h):
    return ((h // 100) & 0x1F) | ((h % 100) << 5) & 0xE0


def packid2hostid(p):
    return int(str(p & 0x1F) + '0' + str((p >> 5) & 0x7))


def pack(sender, receiver, seq, cmd_type, cmd_set, cmd_id, payload=b''):
    ln = len(payload) + 13
    b0 = 0x55
    b1 = ln & 0xFF
    b2 = (1 << 10 | ln) >> 8
    hdr = bytes([b0, b1, b2, crc8(bytes([b0, b1, b2]))])
    body = bytes([hostid2packid(sender), hostid2packid(receiver),
                  seq & 0xFF, (seq >> 8) & 0xFF,
                  cmd_type, cmd_set, cmd_id]) + payload
    c = crc16(hdr + body)
    return hdr + body + bytes([c & 0xFF, (c >> 8) & 0xFF])


def unpack(buf):
    p = list(buf)
    if len(p) < 4 or p[0] != 0x55:
        return None
    if crc8(p[0:3]) != p[3]:
        return None
    if crc16(p[0:len(p) - 2]) != (p[len(p) - 1] << 8 | p[len(p) - 2]):
        return None
    return {
        'len': (p[2] & 0x03) * 256 | p[1],
        'sender': packid2hostid(p[4]),
        'receiver': packid2hostid(p[5]),
        'seq': p[7] * 256 | p[6],
        'cmd_type': p[8],
        'ack': bool(p[8] & 0x80),
        'cmd_set': p[9],
        'cmd_id': p[10],
        'data': p[11:len(p) - 2],
    }


if __name__ == '__main__':
    # round-trip self test: GET_TANK_WORK_MODE (cmdset 0x3f, cmd 0x47) 907 -> 900
    pkt = pack(907, 900, 0x1234, 0x40, 0x3F, 0x47)
    m = unpack(pkt)
    assert m and m['sender'] == 907 and m['receiver'] == 900 and m['seq'] == 0x1234 \
        and m['cmd_set'] == 0x3F and m['cmd_id'] == 0x47 and m['len'] == len(pkt), m
    print('ROUNDTRIP OK  len=%d  hex=%s' % (len(pkt), pkt.hex()))
