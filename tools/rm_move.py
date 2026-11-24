#!/usr/bin/env python3
# Raw-socket DUML driver for the RoboMaster S1 — no DJI SDK, no ROS, stdlib only.
#
# Drives the robot straight from DUML frames built by tools/duml_codec.py. Two transports:
#
#   --robot 192.168.2.1   network mode: UDP to the robot (20020 commands, 30030 handshake)
#   --unix                on-device mode: abstract unix message bus @/duss/mb/0x906 -> 0x900
#
# Every payload builder below is a byte-for-byte transcription of the SDK packers; see
# NOTES/13_wire_driver_guide.md for the sources and the byte-level walkthrough.
#
#   ./rm_move.py --robot 192.168.2.1 handshake          # connect + SDK mode on
#   ./rm_move.py --robot 192.168.2.1 move 0.3 0 0       # drive forward 0.3 m/s
#   ./rm_move.py --robot 192.168.2.1 led 255 0 128      # chassis LEDs magenta
#   ./rm_move.py --robot 192.168.2.1 stop               # all zero
#   ./rm_move.py --unix enable                          # same, from inside the robot
#
# --dry-run prints the frames instead of sending them (used to verify byte layouts offline).

import argparse
import socket
import struct
import sys
import threading
import time

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from duml_codec import hostid2packid, pack, unpack  # noqa: E402

# ----------------------------------------------------------------------------- constants

ROBOT_CMD_PORT = 20020       # DUSS command channel (gen-B config.py:31, sim src/robomaster.cpp:36)
ROBOT_PROXY_PORT = 30030     # SDK connection handshake (gen-B config.py:33, sim src/robomaster.cpp:35)
ROBOT_BROADCAST_PORT = 40927  # robot discovery broadcast (gen-B config.py:36)

MB_TARGET = 900              # dji_hdvt_uav: the SDK's default_target_address on-device
SCRIPT_SLOT = 906            # scratch_script host slot — a free, ACK-able one

ATTRI_REQ = 0x00             # request, no ack wanted
ATTRI_ACK_FINISH = 0x40      # request, ack when finished  (NEED_ACK_TYPE)
ATTRI_ACK_NOW = 0x20         # request, ack immediately    (NEED_ACK_NO_FINISH_TYPE)
ATTRI_PUSH = 0x00            # push: same byte as a plain request
ATTRI_IS_ACK = 0x80          # set on replies

SEQ_FIRST, SEQ_LAST = 10000, 20000  # gen-B protocol.py:48-49

# virtual-bus subject UUIDs (gen-B dds.py:61-80 == sim include/command_subjects.hpp)
UIDS = {
    "velocity": 0x0002000949A4009C,
    "position": 0x00020009EEB7CECE,
    "attitude": 0x000200096B986306,
    "imu": 0x00020009A7985B8D,
    "battery": 0x000200096862229F,
    "esc": 0x00020009C14CB7C5,
    "chassis_mode": 0x000200094FCB1146,
    "gimbal_base": 0x00020009F5882874,
    "gimbal_pos": 0x00020009F79B3C97,
    "stick": 0x0002000955E9A0FA,
    "move_mode": 0x00020009784C7BFD,
    "tof": 0x0002000986E4C05A,
    "sa_status": 0x000200094A2C6D55,
    "sbus": 0x0002000988223568,
    "servo": 0x000200095F0059E7,
    "arm": 0x0002000926ABD64D,
    "gripper": 0x00020009124D156A,
    "pinboard": 0x00020009EEBB9FFC,
}

# The sim only registers 15 of these 18 uuids (`rmsim/src/command.cpp:92-107`); the other three
# appear only in the comment block at `rmsim/include/command_subjects.hpp:14-31`, so subscribing
# to them logs "Unknown subject uid" and pushes nothing (`rmsim/src/command.cpp:161-170`).
SIM_SUBJECTS = {
    "velocity", "position", "attitude", "imu", "esc", "battery", "chassis_mode", "sbus",
    "servo", "arm", "gripper", "gimbal_pos", "tof", "pinboard", "sa_status",
}
DEAD_SUBJECTS = {"gimbal_base", "stick", "move_mode"}


# ------------------------------------------------------------------------ payload builders
# Each mirrors one SDK pack_req(); the class and file:line is cited so a change upstream
# can be traced here.

def p_speed(x, y, z):
    """0x3f/0x21 RM_SPEED_SET — gen-B ProtoChassisSpeedMode (protocol.py:1499-1512).
    x,y m/s (+-3.5), z **deg/s** (+-600, not rad/s)."""
    return struct.pack("<fff", x, y, z)


def p_wheels(w1, w2, w3, w4):
    """0x3f/0x20 RM_WHEEL_SPEED_SET — gen-B ProtoSetWheelSpeed (protocol.py:1453-1467).
    rpm +-1000, order RF, LF, LR, RR. The SDK negates w2/w3 (chassis.py:373-374) and the
    sim negates them again (command_messages.hpp:219-220); a raw driver applies exactly one."""
    return struct.pack("<hhhh", w1, -w2, -w3, w4)


def p_pos(x_m, y_m, yaw_deg, vel_xy=0.5, agl_omg=30.0, action_id=0, action_ctrl=0,
          freq=2, ctrl_mode=0, axis_mode=0):
    """0x3f/0x25 RM_POSITION_SET — gen-B ProtoPositionMove (protocol.py:1384-1410) encoded
    by ChassisMoveAction.encode (chassis.py:49-65). Position hold, not a velocity command:
    x/y m -> wire cm, yaw deg -> wire 0.1 deg, and the two speed caps are *encoded*:
      vel_xy_max (u8) = 160*v - 70   for v in [0.5, 2] m/s   (sim: (raw+70)/160, action.hpp)
      agl_omg_max(i16)= 10*w         for w in [10, 540] deg/s (sim: raw/10 deg/s)"""
    vel_xy = min(max(vel_xy, 0.5), 2.0)
    agl_omg = min(max(agl_omg, 10.0), 540.0)
    buf = bytearray(13)
    buf[0] = action_id
    buf[1] = action_ctrl | (freq << 2)
    buf[2] = ctrl_mode
    buf[3] = axis_mode
    struct.pack_into("<hhh", buf, 4, int(round(x_m * 100)), int(round(y_m * 100)),
                     int(round(yaw_deg * 10)))
    buf[10] = int(160 * vel_xy - 70)
    struct.pack_into("<h", buf, 11, int(agl_omg * 10))
    return bytes(buf)


def p_gimbal(pitch_deg, yaw_deg, speed=30, action_id=0, action_ctrl=0, freq=2,
             coordinate=3, roll_deg=0.0):
    """0x3f/0xb0 RM_GIMBAL_DEGREE_SET — gen-B ProtoGimbalRotate (protocol.py:1237-1275).
    angles 0.1 deg; limits pitch [-20,35], yaw [-250,250] deg, speed 0-540 deg/s."""
    buf = bytearray(17)
    buf[0] = action_id
    buf[1] = action_ctrl | (freq << 2)
    # yaw_valid | roll_valid<<1 | pitch_valid<<2 | coordinate<<3
    buf[2] = 1 | (0 << 1) | (1 << 2) | (coordinate << 3)
    struct.pack_into("<hhh", buf, 3, int(round(yaw_deg * 10)), int(round(roll_deg * 10)),
                     int(round(pitch_deg * 10)))
    struct.pack_into("<HHHH", buf, 9, 0, speed, 0, speed)
    return bytes(buf)


def p_gimbal_recenter(speed=100, action_id=0, action_ctrl=0, freq=2):
    """0x3f/0xb2 RM_GIMBAL_RESET_POSITION_SET — gen-B ProtoGimbalRecenter (protocol.py:1307-1339)."""
    buf = bytearray(9)
    buf[0] = action_id
    buf[1] = action_ctrl | (freq << 2)
    buf[2] = 1 | (0 << 1) | (1 << 2)
    struct.pack_into("<HHH", buf, 3, speed, 0, speed)
    return bytes(buf)


ACTION_STATE = {0: "running", 1: "succeed", 2: "failed", 3: "started",
                4: "undefined", 5: "rejected", 6: "stopped"}


def unpack_action_push(data, gimbal=False, offset=0):
    """Decode a 0x3f/0x2a or 0x3f/0xb1 action-progress push (9 bytes).

    Layout is gen-B's unpacker — protocol.py:1438-1443 (chassis), :1292-1297 (gimbal) — which
    matches the sim's encoder (rmsim/include/action.hpp:63-72, :234-243). These arrive as plain
    frames with `is_ack = 0`, *not* as 0x48/0x08 vbus pushes. `gimbal=True` reproduces gen-B's
    `& 0x3` mask on the state byte, which turns the sim's 6 (stopped) into 2 (failed); the
    chassis path does not mask. `offset` is honoured like gen-B's `unpack_resp`; note that
    gen-B's `unpack_req` for this proto ignores it (`buf[0]`, `:1439`)."""
    state = data[offset + 2] & 0x3 if gimbal else data[offset + 2]
    a, b, c = struct.unpack_from("<hhh", data, offset + 3)
    return {"action_id": data[offset], "percent": data[offset + 1], "action_state": state,
            "state": ACTION_STATE.get(state, "unknown"), "fields": (a, b, c)}


# ------------------------------------------------------- vbus subject payloads (0x48/0x08 body)
# Each unpacker mirrors the gen-B subject's decode() and returns the raw wire values: the SDK's
# UnitChecker scaling/clamping is deliberately left out, because it is the SDK's own policy and
# in two cases (position z, velocity z) it disagrees with what the sim actually writes. The sim's
# encoder is cited next to each one; where the two disagree the note says so.

def unpack_velocity(d, o=0):
    """Velocity — gen-B chassis.py:206 `<ffffff`, sim command_subjects.hpp:58-67 (24 B).
    g* = world frame at power-on, b* = body frame now. gen-B clamps these to +-3.5 m/s and
    rounds vgz to whole deg/s (chassis.py:207-212), so read the wire, not the SDK."""
    return dict(zip(("vgx", "vgy", "vgz", "vbx", "vby", "vbz"), struct.unpack_from("<ffffff", d, o)))


def unpack_position(d, o=0):
    """Position — gen-B chassis.py:118 `<fff`, sim :89-97 (12 B). x/y metres, but the third
    float is yaw and the units disagree: the sim writes radians (`position_z = pose_odom.theta`,
    :101) while gen-B divides it by 10 (CHASSIS_POS_Z_SUB_CHECKER scale 10, chassis.py:129),
    i.e. it expects 0.1 deg. Treat it as radians off the wire."""
    x, y, z = struct.unpack_from("<fff", d, o)
    return {"x": x, "y": y, "yaw": z}


def unpack_attitude(d, o=0):
    """AttiInfo — gen-B chassis.py:138 `<fff`, sim :112-118 (12 B). yaw/pitch/roll in degrees."""
    y, p, r = struct.unpack_from("<fff", d, o)
    return {"yaw": y, "pitch": p, "roll": r}


def unpack_imu(d, o=0):
    """Imu — gen-B chassis.py:260 `<ffffff`, sim :226-235 (24 B). The sim divides acceleration by
    9.81 (`acc()`, :220) so acc is in g, and writes gyro in rad/s despite the `[deg/s]` comment at
    :223 (`// CHANGED: now in radians`, :242)."""
    return dict(zip(("acc_x", "acc_y", "acc_z", "gyro_x", "gyro_y", "gyro_z"),
                    struct.unpack_from("<ffffff", d, o)))


def unpack_esc(d, o=0):
    """Esc — gen-B chassis.py:237 `<hhhhhhhhIIIIBBBB`, sim :174-190 (36 B). Four int16 rpm, four
    int16 angle (0..32767 ~ 0..2pi), four u32 timestamp (600 units ~ 1 s), four u8 state. Order is
    RF, LF, LR, RR and the sim negates LF/LR (:199-201), the same double negation as 0x3f/0x20."""
    v = struct.unpack_from("<8h4I4B", d, o)
    return {"speed": v[0:4], "angle": v[4:8], "timestamp": v[8:12], "state": v[12:16]}


def unpack_battery(d, o=0):
    """Battery — gen-B battery.py:82 `<HhiBB`, sim :321-329 (10 B). The 10th byte is a constant 1
    in the sim (`buffer[9] = 1`); gen-B calls it `recv` and ignores it. The sim's values are
    hard-coded dummy telemetry (adc 10987, temp 321, current -1234, percent 88, :333-336)."""
    adc, temp, cur, pct, recv = struct.unpack_from("<HhiBB", d, o)
    return {"adc_value": adc, "temperature": temp, "current": cur, "percent": pct, "recv": recv}


def unpack_chassis_mode(d, o=0):
    """ChassisMode — gen-B chassis.py:160 `<BB`, sim :136 (2 B). The sim keeps mis_cur_type at 0
    and puts Robot::Mode in sdk_cur_type, whose own comment says "8 when stopped, 5 when moving"
    (:132-133)."""
    mis, sdk = struct.unpack_from("<BB", d, o)
    return {"mis_cur_type": mis, "sdk_cur_type": sdk}


def unpack_sbus(d, o=0):
    """Sbus — gen-B chassis.py:183 `<B` + 16×int16, sim :300-305 (33 B). The sim only ever sets
    connect_status = 0 and never touches its `subs_channel` array, so those 32 bytes are
    uninitialised memory (:295-310)."""
    v = struct.unpack_from("<B16h", d, o)
    return {"connect_status": v[0], "channels": list(v[1:])}


def unpack_servo(d, o=0):
    """Servo — gen-B servo.py:49 `<Bhhhhhhhh`, sim :381-390 (17 B). byte0 bit i = servo i valid,
    then 4×u16 speed, then 4×u16 angle. gen-B reads the 16-bit fields signed, the sim writes them
    unsigned; the sim only drives servos 0-1 (:393-400)."""
    v = struct.unpack_from("<B8h", d, o)
    return {"valid": [(v[0] >> i) & 1 for i in range(4)], "speed": v[1:5], "angle": v[5:9],
            "flags": v[0]}


def unpack_arm(d, o=0):
    """Arm — gen-B robotic_arm.py:33 `struct.unpack('<II', buf[1:])`, sim :355-360 (9 B). Byte 0 is
    skipped by both sides: the sim allocates 9 bytes and writes at offsets 1 and 5, leaving byte 0
    zero. mm (1000 * metres)."""
    x, y = struct.unpack_from("<II", d, o + 1)
    return {"pos_x": x, "pos_y": y}


def unpack_gripper(d, o=0):
    """Gripper — gen-B gripper.py:49 `buf[0]`, sim :345 (1 B). 0 normal, 1 opened, 2 closed
    (gen-B's own mapping, gripper.py:36-45)."""
    return {"status": d[o]}


def unpack_gimbal_pos(d, o=0):
    """GimbalPos — gen-B gimbal.py:154 `<hhhhB`, sim :460-468 (9 B). All four angles are 0.1 deg
    (the sim writes `-round(rad2deg(10 * attitude))`, :472-476); byte 8 packs
    `(return_center << 2) | option_mode`."""
    yg, pg, y, p, res = struct.unpack_from("<4hB", d, o)
    return {"yaw_ground_angle": yg, "pitch_ground_angle": pg, "yaw_angle": y, "pitch_angle": p,
            "option_mode": res & 0x2, "return_center": (res >> 2) & 1}


def unpack_tof(d, o=0):
    """ToF — gen-B sensor.py:44-49, sim :416-428. Four records of
    `u8 cmd_id, u8 direct, u8 flag, then the u16 distance BIG-endian` (20 B used). The big-endian
    pair is the only such field in the whole protocol and both sides do it the same way
    (`buf[i*5+3]*256 + buf[i*5+4]` vs `(distance >> 8) & 0xFF`). The sim's payload is 21 bytes:
    `NUMBER_OF_TOF * 5 + 1` with the extra byte never written."""
    out = []
    for i in range(4):
        b = o + i * 5
        out.append({"cmd_id": d[b], "direct": d[b + 1], "flag": d[b + 2],
                    "distance": d[b + 3] * 256 + d[b + 4]})
    return {"tof": out}


def unpack_pinboard(d, o=0):
    """Pinboard / SensorAdapter — gen-B sensor.py:69-74, sim :483-498 (36 B). Six records of
    `u8 io0, u8 io1, le16 ad0, le16 ad1`, read unsigned like gen-B does
    (`buf[i*6+2] + buf[i*6+3]*256`) even though the sim writes them with `write<int16_t>`. The sim
    warns "AdapterSubject has dummy values" and writes io 0 and adc 548 for all twelve ports."""
    out = []
    for i in range(6):
        v = struct.unpack_from("<BBHH", d, o + i * 6)
        out.append((v[0], v[1], v[2], v[3]))
    return {"io_value": [x for i in range(6) for x in out[i][0:2]],
            "ad_value": [x for i in range(6) for x in out[i][2:4]]}


def unpack_sa_status(d, o=0):
    """SaStatus — gen-B chassis.py:270-280, sim :269-274 (2 B). Bit flags: byte0 static, up_hill,
    down_hill, on_slope, is_pick_up, slip, impact_x, impact_y; byte1 impact_z, roll_over,
    hill_static. gen-B reads the same bits in the same order."""
    names = ("static_flag", "up_hill", "down_hill", "on_slope", "is_pick_up", "slip_flag",
             "impact_x", "impact_y", "impact_z", "roll_over", "hill_static")
    bits = [(d[o] >> i) & 1 for i in range(8)] + [(d[o + 1] >> i) & 1 for i in range(3)]
    return dict(zip(names, bits))


SUBJECT_UNPACKERS = {
    "velocity": unpack_velocity,
    "position": unpack_position,
    "attitude": unpack_attitude,
    "imu": unpack_imu,
    "esc": unpack_esc,
    "battery": unpack_battery,
    "chassis_mode": unpack_chassis_mode,
    "sbus": unpack_sbus,
    "servo": unpack_servo,
    "arm": unpack_arm,
    "gripper": unpack_gripper,
    "gimbal_pos": unpack_gimbal_pos,
    "tof": unpack_tof,
    "pinboard": unpack_pinboard,
    "sa_status": unpack_sa_status,
}

# Payload length the sim's encode() produces, used to sanity-check a push before unpacking.
SUBJECT_LEN = {"velocity": 24, "position": 12, "attitude": 12, "imu": 24, "esc": 36,
               "battery": 10, "chassis_mode": 2, "sbus": 33, "servo": 17, "arm": 9,
               "gripper": 1, "gimbal_pos": 9, "tof": 21, "pinboard": 36, "sa_status": 2}


def unpack_subject(name, data, offset=0):
    """Decode the subject body of a 0x48/0x08 push. `name` is a key of UIDS."""
    fn = SUBJECT_UNPACKERS.get(name)
    if fn is None:
        return None
    return fn(data, offset)


def fmt_fields(fields):
    """One-line rendering of an unpacked payload, for `watch`."""
    return " ".join("%s=%s" % (k, "%g" % v if isinstance(v, float) else v)
                    for k, v in fields.items() if k != "valid")


def p_led(r, g, b, comp_mask=0x3F, led_mask=0xFF, ctrl_mode=0, effect_mode=0, loop=0,
          t1=100, t2=100):
    """0x3f/0x33 RM_SYSTEM_LED_SET — gen-B ProtoSetSystemLed (protocol.py:795-831)."""
    buf = bytearray(15)
    struct.pack_into("<I", buf, 0, comp_mask)
    struct.pack_into("<h", buf, 4, led_mask)
    buf[6] = ctrl_mode << 4 | effect_mode
    buf[7], buf[8], buf[9] = r & 0xFF, g & 0xFF, b & 0xFF
    buf[10] = loop
    struct.pack_into("<hh", buf, 11, t1, t2)
    return bytes(buf)


def p_fire(times=1, kind=0):
    """0x3f/0x51 RM_SHOOT_CMD — gen-B ProtoBlasterFire (protocol.py:872-893).

    kind: 0 = gel/water ball, 1 = IR — both SDK generations agree and neither has a third
    value (`blaster.py:49-52`, `rm_ctrl.py:1278-1281`). The sim decodes `times = byte & 0xF`
    and `type = byte >> 4` (`command_messages.hpp:1659-1660`)."""
    return bytes([kind << 4 | times])


def p_sdk_mode(enable=True):
    """0x3f/0xd1 RM_SDK_MODE_SET — gen-B ProtoSetSdkMode (protocol.py:928-947)."""
    return bytes([1 if enable else 0])


def p_stream_ctrl(state=True, conn_type=0, resolution=0, ctrl=1):
    """0x3f/0xd2 — gen-B ProtoStreamCtrl (protocol.py:949-973). conn_type 0 = TCP."""
    return bytes([ctrl, conn_type << 4 | (1 if state else 0), resolution])


def p_sdk_conn(ip="0.0.0.0", port=10010, control=0, host=0, connection=0, protocol=0):
    """0x3f/0xd4 — gen-B ProtoSetSdkConnection (protocol.py:975-1008).
    connection 0 = wifi AP, 1 = wifi STA, 2 = rndis; protocol 0 = udp, 1 = tcp."""
    buf = bytearray(10)
    buf[0], buf[1], buf[2], buf[3] = control, host, connection, protocol
    buf[4:8] = bytes(int(x) for x in ip.split("."))
    struct.pack_into("<H", buf, 8, port)
    return bytes(buf)


def p_add_node(node_id, sub_vision=0x03000000):
    """0x48/0x01 VBUS_ADD_NODE — gen-B ProtoSubscribeAddNode (protocol.py:1724-1747)."""
    return struct.pack("<BI", node_id, sub_vision)


def p_reset_node(node_id):
    """0x48/0x02 — gen-B ProtoSubNodeReset (protocol.py:1749-1772)."""
    return bytes([node_id])


def p_add_sub(node_id, msg_id, uids, freq=10, timestamp=0, stop_when_disconnect=0,
              sub_mode=0):
    """0x48/0x03 VBUS_ADD_MSG — gen-B ProtoAddSubMsg (protocol.py:1795-1840).

    Trap: the wire format carries a uid *count* and list, but nobody honours more than one. gen-B
    always sends `sub_data_num = 1` with a fresh msg_id per subject (dds.py:274-278), and the sim
    loops the list calling create_publisher once per uid under the *same* key
    `msg_id + 256*node_id` (command.cpp:24-28, :161-170, utils.hpp:386) and then `emplace`s, which
    cannot replace an existing key — so only the first uid ever publishes and the reply still says
    retcode 0. Send one 0x48/0x03 per subject with a distinct msg_id.
    """
    buf = bytearray(7 + 8 * len(uids))
    buf[0] = node_id
    buf[1] = msg_id
    buf[2] = (timestamp & 0x1) | (stop_when_disconnect & 0x2)
    buf[3] = sub_mode
    buf[4] = len(uids)
    for i, uid in enumerate(uids):
        struct.pack_into("<Q", buf, 5 + 8 * i, uid)
    struct.pack_into("<H", buf, 5 + 8 * len(uids), freq)
    return bytes(buf)


def p_del_sub(node_id, msg_id, sub_mode=0):
    """0x48/0x04 VBUS_DEL_MSG — gen-B ProtoDelMsg (protocol.py:1770-1793).

    Trap: `sub_mode` comes FIRST here, whereas 0x48/0x03 starts with `node_id`. The sim
    decodes the same order (`subscriber_messages.hpp:68-79`), so a 2-byte
    `[node_id, msg_id]` payload is wrong on both.
    """
    return bytes([sub_mode, node_id, msg_id])


def p_sn(kind=1):
    """0x00/0x51 GET_SN — gen-B ProtoGetSn (protocol.py:472-494)."""
    return bytes([kind])


# --------------------------------------------------------------------------------- client

class DumlClient(object):
    """Minimal request/ACK client over UDP (network) or the on-device message bus."""

    def __init__(self, sender=SCRIPT_SLOT, robot=None, unix=False, timeout=2.0,
                 dry_run=False, verbose=False):
        self.sender = sender
        self.robot = robot
        self.unix = unix
        self.dry_run = dry_run
        self.verbose = verbose
        self.seq = SEQ_FIRST
        # vbus node id is the wire packid byte, not the host id (gen-B dds.py:272 uses
        # client.hostbyte == host2byte(9,6) == 0xc9)
        self.node_id = hostid2packid(sender)
        self.sock = None
        self._hb = None
        self._hb_stop = None
        if not dry_run:
            self._open(timeout)

    # -- transport

    def _open(self, timeout):
        if self.unix:
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.sock.bind(mb_addr(self.sender))
        else:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.bind(("", 0))
        self.sock.settimeout(timeout)

    def _dst(self, port):
        if self.unix:
            return mb_addr(MB_TARGET)
        return (self.robot, port)

    def next_seq(self):
        if self.seq >= SEQ_LAST:
            self.seq = SEQ_FIRST
        else:
            self.seq += 1
        return self.seq

    # -- io

    def send(self, cmd_set, cmd_id, payload=b"", attri=ATTRI_ACK_FINISH, port=ROBOT_CMD_PORT,
             receiver=None):
        seq = self.next_seq()
        frame = pack(self.sender, receiver if receiver is not None else self._receiver_id(),
                     seq, attri, cmd_set, cmd_id, payload)
        tag = "TX %02x/%02x seq %d" % (cmd_set, cmd_id, seq)
        if self.dry_run:
            print("%-34s %s" % (tag, frame.hex()))
            return seq
        if self.verbose:
            print("%-34s %s" % (tag, frame.hex()))
        self.sock.sendto(frame, self._dst(port))
        return seq

    def _receiver_id(self):
        return MB_TARGET if self.unix else 900

    def recv(self, timeout=None):
        if self.dry_run:
            return None
        if timeout is not None:
            self.sock.settimeout(timeout)
        try:
            data, _frm = self.sock.recvfrom(2048)
        except socket.timeout:
            return None
        return unpack(data)

    def request(self, cmd_set, cmd_id, payload=b"", port=ROBOT_CMD_PORT, want_ack=True,
                label=None):
        """Send one request and wait for its ACK. Returns the decoded ACK or None."""
        attri = ATTRI_ACK_FINISH if want_ack else ATTRI_REQ
        seq = self.send(cmd_set, cmd_id, payload, attri, port)
        if self.dry_run or not want_ack:
            return None
        deadline = time.time() + self.sock.gettimeout()
        while time.time() < deadline:
            m = self.recv(deadline - time.time())
            if m is None:
                return None
            if m["seq"] == seq and (m["cmd_type"] & ATTRI_IS_ACK):
                if self.verbose:
                    print("RX %02x/%02x seq %d ack data %s"
                          % (m["cmd_set"], m["cmd_id"], m["seq"],
                             bytes(bytearray(m["data"])).hex()))
                return m
            if self.verbose:
                print("   (unrelated %02x/%02x)" % (m["cmd_set"], m["cmd_id"]))
        return None

    # -- handshake

    def handshake(self, conn_type=0, proto=0, local_port=None):
        """0x3f/0xd4 on 30030, then 0x48/0x01 on 20020. Network mode only."""
        if self.unix:
            print("   (unix transport: no handshake needed, the mb router relays directly)")
            return True
        port = local_port or 10100
        ack = self.request(0x3F, 0xD4, p_sdk_conn("0.0.0.0", port, connection=conn_type,
                                                  protocol=proto),
                           port=ROBOT_PROXY_PORT, label="connect")
        if ack is None:
            if not self.dry_run:
                print("!! no reply on %d — is SDK mode reachable?" % ROBOT_PROXY_PORT)
            return False
        d = bytes(bytearray(ack["data"]))
        print("   connect retcode=%d state=%d robot sees us at %s"
              % (d[0], d[1] if len(d) > 1 else -1,
               ".".join(str(b) for b in d[2:6]) if len(d) >= 6 else "?"))
        ack = self.request(0x48, 0x01, p_add_node(self.node_id))
        if ack is None:
            if not self.dry_run:
                print("!! no reply to VBUS_ADD_NODE on %d" % ROBOT_CMD_PORT)
            return False
        d = bytes(bytearray(ack["data"]))
        print("   add_node retcode=%d pub_node_id=%d" % (d[0], d[1] if len(d) > 1 else -1))
        return True

    def frames(self):
        """Print the canonical frame sequence quoted in NOTES/13_wire_driver_guide.md.

        Builds the frames but never sends them, so the note's hex can be regenerated and
        diffed without a robot or the sim. Uses host 906 -> 900 and seq from 10000.
        """
        out = []

        def emit(cmd_set, cmd_id, payload, attri=ATTRI_ACK_FINISH):
            seq = self.next_seq()
            frame = pack(self.sender, self._receiver_id(), seq, attri, cmd_set, cmd_id, payload)
            out.append("%02x/%02x %5d %s" % (cmd_set, cmd_id, seq, frame.hex()))

        emit(0x3F, 0xD4, p_sdk_conn("0.0.0.0", 10100))          # -> 30030
        emit(0x48, 0x01, p_add_node(self.node_id))
        emit(0x3F, 0xD5, b"", ATTRI_ACK_NOW)
        emit(0x3F, 0xD1, p_sdk_mode(True))
        emit(0x3F, 0x21, p_speed(0.5, 0.0, -90.0))
        emit(0x3F, 0x20, p_wheels(200, 200, 200, 200))
        emit(0x3F, 0x25, p_pos(1.0, 0.0, 90.0, 1.0, 60.0))
        emit(0x3F, 0xB0, p_gimbal(-10.0, 45.0, 120))
        emit(0x3F, 0x33, p_led(255, 0, 128))
        emit(0x3F, 0x51, p_fire(3))
        # one 0x48/0x03 per subject, distinct msg_id: the sim cannot handle a multi-uid request
        for mid, name in ((1, "velocity"), (2, "position"), (3, "attitude")):
            emit(0x48, 0x03, p_add_sub(self.node_id, mid, [UIDS[name]], 10))
        print("\n".join(out))
        return out

    def subscribe(self, names, hz=10, first_msg_id=1):
        """Send one 0x48/0x03 per subject and return {msg_id: name} for push routing.

        The per-subject msg_id is not cosmetic: the sim keys publishers by
        `msg_id + 256*node_id` and `emplace`s, so reusing a msg_id silently drops every subject
        after the first (`command.cpp:161-170`)."""
        mapping = {}
        if hz <= 0:
            print("!! sub_freq is a divisor on both sides (topic.cpp:12 `1.0f/request.sub_freq`), "
                  "so %d means no pushes at all; gen-B uses 1/5/10/20/50" % hz)
        for i, name in enumerate(names):
            if name not in UIDS:
                print("!! unknown subject %r (known: %s)" % (name, " ".join(sorted(UIDS))))
                continue
            if name in DEAD_SUBJECTS:
                print("   (%s: uuid is known but neither SDK decodes it and the sim has no "
                      "struct, so the push never arrives)" % name)
                continue
            mid = first_msg_id + i
            self.request(0x48, 0x03, p_add_sub(self.node_id, mid, [UIDS[name]], hz))
            mapping[mid] = name
        return mapping

    def start_heartbeat(self, period=1.0):
        """0x3f/0xd5 forever. The sim drops a silent client after 3.0 s (command.cpp:18)."""
        self._hb_stop = threading.Event()

        def loop():
            while not self._hb_stop.wait(period):
                self.send(0x3F, 0xD5, b"", ATTRI_ACK_NOW)

        self._hb = threading.Thread(target=loop)
        self._hb.daemon = True
        self._hb.start()

    def stop_heartbeat(self):
        if self._hb_stop:
            self._hb_stop.set()

    def close(self):
        self.stop_heartbeat()
        if self.sock:
            self.sock.close()


def mb_addr(host):
    """mb socket name: (id//100)<<8 | id%100, abstract namespace (leading NUL)."""
    return "\0/duss/mb/" + hex((host // 100) * 256 + host % 100)


# ------------------------------------------------------------------------------------ cli

def main():
    ap = argparse.ArgumentParser(description="Raw DUML driver for the RoboMaster S1")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--robot", metavar="IP", help="robot address (192.168.2.1 in AP mode)")
    g.add_argument("--unix", action="store_true", help="on-device message bus instead of UDP")
    ap.add_argument("--sender", type=int, default=SCRIPT_SLOT, help="our host id (default 906)")
    ap.add_argument("--timeout", type=float, default=2.0)
    ap.add_argument("--dry-run", action="store_true", help="print frames, do not send")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("handshake")
    sub.add_parser("frames", help="print the canonical frame sequence from NOTES/13, send nothing")
    sub.add_parser("enable")
    sub.add_parser("disable")
    sub.add_parser("info")
    p = sub.add_parser("move"); p.add_argument("x", type=float); p.add_argument("y", type=float)
    p.add_argument("z", type=float)
    p = sub.add_parser("wheels")
    for i in "1234":
        p.add_argument("w" + i, type=int)
    p = sub.add_parser("pos")
    p.add_argument("x", type=float); p.add_argument("y", type=float); p.add_argument("yaw", type=float)
    p.add_argument("--xy-speed", type=float, default=0.5, help="m/s, 0.5-2")
    p.add_argument("--z-speed", type=float, default=30.0, help="deg/s, 10-540")
    p = sub.add_parser("gimbal")
    p.add_argument("pitch", type=float); p.add_argument("yaw", type=float)
    p.add_argument("--speed", type=int, default=30)
    sub.add_parser("recenter")
    p = sub.add_parser("led")
    p.add_argument("r", type=int); p.add_argument("g", type=int); p.add_argument("b", type=int)
    p.add_argument("--effect", type=int, default=0)
    p = sub.add_parser("fire"); p.add_argument("--times", type=int, default=1)
    p.add_argument("--kind", type=int, choices=[0, 1], default=0,
                   help="0 gel/water ball (default), 1 IR")
    p = sub.add_parser("subscribe")
    p.add_argument("subjects", nargs="?", default="velocity,position,attitude",
                   help="comma-separated: " + ",".join(sorted(UIDS)))
    p.add_argument("--hz", type=int, default=10)
    p = sub.add_parser("watch")
    p.add_argument("secs", type=float, default=5.0)
    p.add_argument("--subjects", default="velocity,position,attitude,imu,battery")
    p.add_argument("--hz", type=int, default=10)
    p = sub.add_parser("drive")
    p.add_argument("x", type=float); p.add_argument("y", type=float); p.add_argument("z", type=float)
    p.add_argument("--secs", type=float, default=2.0)
    sub.add_parser("stop")

    a = ap.parse_args()
    if a.cmd != "frames" and not (a.robot or a.unix):
        ap.error("--robot IP or --unix is required (only `frames` needs neither)")
    # `frames` only builds and prints, so it never needs an address or a socket
    dry = a.dry_run or a.cmd == "frames"
    c = DumlClient(a.sender, a.robot, a.unix, a.timeout, dry, a.verbose)

    def need_handshake():
        if not a.unix and not a.dry_run:
            c.handshake()

    if a.cmd in ("frames",):
        c.frames()
        return 0
    if a.cmd in ("handshake",):
        ok = c.handshake()
        return 0 if ok else 1
    if a.cmd in ("enable", "disable"):
        ack = c.request(0x3F, 0xD1, p_sdk_mode(a.cmd == "enable"))
        print("sdk mode %s: %s" % (a.cmd, "ok" if ack else "no ack"))
        return 0
    if a.cmd == "info":
        need_handshake()
        for setid, cid, payload, name in ((0x00, 0x01, b"", "version"),
                                          (0x00, 0x51, p_sn(), "sn")):
            ack = c.request(setid, cid, payload)
            print("%-8s %s" % (name, bytes(bytearray(ack["data"])).hex() if ack else "no ack"))
        return 0

    # everything below actuates: SDK mode must be on first
    need_handshake()
    c.request(0x3F, 0xD1, p_sdk_mode(True))
    c.start_heartbeat()

    if a.cmd == "move":
        c.request(0x3F, 0x21, p_speed(a.x, a.y, a.z))
    elif a.cmd == "wheels":
        c.request(0x3F, 0x20, p_wheels(a.w1, a.w2, a.w3, a.w4))
    elif a.cmd == "pos":
        c.request(0x3F, 0x25, p_pos(a.x, a.y, a.yaw, a.xy_speed, a.z_speed))
    elif a.cmd == "gimbal":
        c.request(0x3F, 0xB0, p_gimbal(a.pitch, a.yaw, a.speed))
    elif a.cmd == "recenter":
        c.request(0x3F, 0xB2, p_gimbal_recenter())
    elif a.cmd == "led":
        c.request(0x3F, 0x33, p_led(a.r, a.g, a.b, effect_mode=a.effect))
    elif a.cmd == "fire":
        c.request(0x3F, 0x51, p_fire(a.times, a.kind))
    elif a.cmd == "subscribe":
        names = [s.strip() for s in a.subjects.split(",") if s.strip()]
        got = c.subscribe(names, a.hz)
        print("subscribed %d subjects @ %d Hz: %s"
              % (len(got), a.hz, ", ".join("%d=%s" % kv for kv in sorted(got.items()))))
    elif a.cmd == "watch":
        names = [s.strip() for s in a.subjects.split(",") if s.strip()]
        got = c.subscribe(names, a.hz)
        end = time.time() + a.secs
        while time.time() < end:
            m = c.recv(a.secs)
            if m is None:
                print("no traffic"); break
            key = (m["cmd_set"], m["cmd_id"])
            d = bytes(bytearray(m["data"]))
            if key == (0x48, 0x08):
                name = got.get(d[1])
                body = d[2:]
                if name and len(body) >= SUBJECT_LEN.get(name, 0) - 1:
                    print("push %-12s msg_id=%d %s"
                          % (name, d[1], fmt_fields(unpack_subject(name, body))))
                else:
                    print("push msg_id=%d sub_mode=%d payload=%s" % (d[1], d[0], body.hex()))
            elif key in ((0x3F, 0x2A), (0x3F, 0xB1)):
                # action progress: plain frames, not vbus pushes (NOTES/13 §6)
                p = unpack_action_push(d, gimbal=key == (0x3F, 0xB1))
                print("action %d %s%% state=%d(%s) fields=%s" %
                      (p["action_id"], p["percent"], p["action_state"], p["state"],
                       p["fields"]))
    elif a.cmd == "drive":
        end = time.time() + a.secs
        while time.time() < end:
            c.send(0x3F, 0x21, p_speed(a.x, a.y, a.z), ATTRI_REQ)
            time.sleep(0.1)
        c.send(0x3F, 0x21, p_speed(0, 0, 0), ATTRI_REQ)
    elif a.cmd == "stop":
        c.request(0x3F, 0x21, p_speed(0, 0, 0))
        c.request(0x3F, 0x20, p_wheels(0, 0, 0, 0))

    time.sleep(0.2)  # let the last ACK land before we close the socket
    c.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
