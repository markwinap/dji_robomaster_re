#!/usr/bin/env python3
# Byte-level conformance check: every payload builder in tools/rm_move.py must be
# identical to the pack_req() of the equivalent DJI SDK protocol class.
#
#   ./check_rm_payloads.py --sdk /path/to/dji-robomaster-python-sdk/src
#
# The SDK clone is not vendored here; point --sdk at any checkout of the network
# ("gen-B") SDK, e.g. github.com/dji-sdk/RoboMaster-SDK at src/. Exit code 0 = all match.

import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sdk", required=True, help="path to the SDK's src/ directory")
    a = ap.parse_args()
    sys.path.insert(0, os.path.abspath(a.sdk))
    sys.path.insert(0, HERE)

    try:
        from robomaster import chassis, protocol  # noqa: F401
    except ImportError as e:
        print("cannot import the SDK from %s: %s" % (a.sdk, e))
        return 2
    import rm_move as ours

    fails = 0
    total = 0

    def cmp(name, sdk_bytes, our_bytes):
        nonlocal fails, total
        total += 1
        ok = bytes(sdk_bytes) == bytes(our_bytes)
        if not ok:
            fails += 1
        print("%-18s %-4s sdk=%-44s ours=%s"
              % (name, "ok" if ok else "FAIL", bytes(sdk_bytes).hex(), bytes(our_bytes).hex()))

    p = protocol.ProtoChassisSpeedMode()
    p._x_spd, p._y_spd, p._z_spd = 0.3, -1.2, -45.0
    cmp("speed 0x3f/0x21", p.pack_req(), ours.p_speed(0.3, -1.2, -45.0))

    p = protocol.ProtoSetWheelSpeed()
    p._w1_spd, p._w2_spd, p._w3_spd, p._w4_spd = 100, -100, -100, 100
    cmp("wheels 0x3f/0x20", p.pack_req(), ours.p_wheels(100, 100, 100, 100))
    p = protocol.ProtoSetWheelSpeed()
    p._w1_spd, p._w2_spd, p._w3_spd, p._w4_spd = -250, 300, -400, 500
    cmp("wheels 0x3f/0x20b", p.pack_req(), ours.p_wheels(-250, -300, 400, 500))

    for args in ((1.2, -0.5, 90, 0.5, 30), (-5.0, 5.0, -180.0, 2.0, 540.0),
                 (0.0, 0.0, 0.0, 0.5, 10.0)):
        act = chassis.ChassisMoveAction(*args)
        cmp("pos 0x3f/0x25 %s" % (args,), act.encode().pack_req(),
            ours.p_pos(args[0], args[1], args[2], args[3], args[4]))

    p = protocol.ProtoGimbalRotate()
    p._pitch, p._yaw, p._yaw_speed, p._pitch_speed = -100, 450, 120, 120
    cmp("gimbal 0x3f/0xb0", p.pack_req(), ours.p_gimbal(-10.0, 45.0, 120))
    p = protocol.ProtoGimbalRotate()
    p._pitch, p._yaw, p._yaw_speed, p._pitch_speed = -200, -2500, 540, 540
    cmp("gimbal 0x3f/0xb0b", p.pack_req(), ours.p_gimbal(-20.0, -250.0, 540))

    cmp("recenter 0x3f/0xb2", protocol.ProtoGimbalRecenter().pack_req(),
        ours.p_gimbal_recenter())

    p = protocol.ProtoSetSystemLed()
    p._r, p._g, p._b = 255, 0, 128
    cmp("led 0x3f/0x33", p.pack_req(), ours.p_led(255, 0, 128))

    p = protocol.ProtoBlasterFire()
    p._times = 3
    cmp("fire 0x3f/0x51", p.pack_req(), ours.p_fire(3))
    p._type, p._times = 1, 5
    cmp("fire ir", p.pack_req(), ours.p_fire(5, kind=1))

    cmp("sdkmode 0x3f/0xd1", protocol.ProtoSetSdkMode().pack_req(), ours.p_sdk_mode(True))
    p = protocol.ProtoSetSdkMode()
    p._enable = 0
    cmp("sdkmode off", p.pack_req(), ours.p_sdk_mode(False))

    cmp("stream 0x3f/0xd2", protocol.ProtoStreamCtrl().pack_req(), ours.p_stream_ctrl())

    p = protocol.ProtoSetSdkConnection()
    p._ip, p._port = "192.168.42.10", 10443
    cmp("conn 0x3f/0xd4", p.pack_req(), ours.p_sdk_conn("192.168.42.10", 10443))

    p = protocol.ProtoSubscribeAddNode()
    p._node_id = 0xC9
    cmp("add_node 0x48/0x01", p.pack_req(), ours.p_add_node(0xC9))

    p = protocol.ProtoSubNodeReset()
    p._node_id = 0xC9
    cmp("reset 0x48/0x02", p.pack_req(), ours.p_reset_node(0xC9))

    uids = [ours.UIDS["velocity"], ours.UIDS["position"], ours.UIDS["attitude"]]
    p = protocol.ProtoAddSubMsg()
    p._node_id, p._msg_id = 0xC9, 1
    p._sub_uid_list, p._sub_data_num, p._sub_freq = uids, 3, 10
    cmp("add_sub x3 0x48/0x03", p.pack_req(), ours.p_add_sub(0xC9, 1, uids, 10))
    # ...but the driver only ever sends one uid per request, because the sim keys publishers by
    # (node_id, msg_id) and emplaces (command.cpp:161-170), so a 3-uid request yields one
    # publisher. Pin the single-uid form we actually put on the wire too.
    p = protocol.ProtoAddSubMsg()
    p._node_id, p._msg_id = 0xC9, 2
    p._sub_uid_list, p._sub_data_num, p._sub_freq = uids[:1], 1, 5
    cmp("add_sub x1", p.pack_req(), ours.p_add_sub(0xC9, 2, uids[:1], 5))

    p = protocol.ProtoDelMsg()
    p._node_id, p._msg_id = 0xC9, 1
    cmp("del_sub 0x48/0x04", p.pack_req(), ours.p_del_sub(0xC9, 1))

    cmp("get_sn 0x00/0x51", protocol.ProtoGetSn().pack_req(), ours.p_sn())

    # Action-progress pushes are receive-only in both SDKs (their pack_req() returns b''), so
    # compare *unpackers* on a buffer built the way the sim's encoder does
    # (rmsim/include/action.hpp:63-72, :234-243).
    raw = struct.pack("<BBBhhh", 1, 55, 6, -1234, 32767, -350)
    for cls, gimbal, tag in ((protocol.ProtoPositionPush, False, "push 0x3f/0x2a"),
                             (protocol.ProtoGimbalActionPush, True, "push 0x3f/0xb1")):
        p = cls()
        p.unpack_req(raw)
        coords = ((p._pos_x, p._pos_y, p._pos_z) if not gimbal
                  else (p._yaw, p._roll, p._pitch))
        sdk = struct.pack("<BBBhhh", p._action_id, p._percent, p._action_state, *coords)
        o = ours.unpack_action_push(raw, gimbal=gimbal)
        cmp(tag, sdk, struct.pack("<BBBhhh", o["action_id"], o["percent"],
                                  o["action_state"], *o["fields"]))
    # gen-B masks the gimbal path's state byte & 0x3 (protocol.py:1295) but not the chassis
    # path (:1441), while the sim sends 6 = stopped. Our default keeps the raw byte, which is
    # what a driver should match on.
    o = ours.unpack_action_push(raw)
    cmp("state unmasked", bytes([raw[2]]), bytes([o["action_state"]]))
    # gen-B's ProtoPositionPush.unpack_req ignores its offset argument (buf[0], :1439) while
    # unpack_resp honours it (:1446). Our decoder slices, so it matches the offset-aware one.
    p = protocol.ProtoPositionPush()
    p.unpack_resp(b"\x00" * 4 + raw, 4)
    o = ours.unpack_action_push(b"\x00" * 4 + raw, offset=4)
    cmp("push offset", struct.pack("<BBBhhh", p._action_id, p._percent, p._action_state,
                                   p._pos_x, p._pos_y, p._pos_z),
        struct.pack("<BBBhhh", o["action_id"], o["percent"], o["action_state"], *o["fields"]))

    # ---- vbus subject payloads: our unpacker vs the SDK subject's decode()
    # Each buffer is built the way the sim's encode() does (rmsim/include/command_subjects.hpp),
    # then decoded by both sides. `scale` models the UnitChecker the SDK applies *inside* decode
    # (attitude/velocity/imu round, gimbal divides by 10); subjects with no checker in decode use
    # None, which is also how the raw wire value should look.
    def cmp_sub(tag, name, cls, buf, keys, sdk_attrs, scale=None, ctor=None):
        """Decode `buf` with the SDK's subject class and with our unpacker, field by field.
        `keys` selects the fields of our dict, in the order `sdk_attrs` lists the SDK's."""
        nonlocal fails, total
        total += 1
        p = cls() if ctor is None else ctor(cls)
        p.decode(buf)

        def flat(seq):
            out = []
            for v in seq:
                if isinstance(v, dict):
                    out.extend(flat(v.values()))
                elif isinstance(v, (tuple, list)):
                    out.extend(flat(v))
                else:
                    out.append(v)
            return tuple(out)

        def attr(obj, spec):
            if "[" in spec:
                base, idx = spec.split("[", 1)
                return getattr(obj, base)[int(idx.rstrip("]"))]
            return getattr(obj, spec)

        sdk = flat([attr(p, a) for a in sdk_attrs])
        mine = flat([ours.unpack_subject(name, buf)[k] for k in keys])
        if scale:
            mine = tuple(x * f for x, f in zip(mine, scale))
        ok = len(sdk) == len(mine) and all(
            abs(a - b) < 1e-4 if isinstance(a, float) or isinstance(b, float) else a == b
            for a, b in zip(sdk, mine))
        if not ok:
            fails += 1
        print("%-18s %-4s sdk=%s ours=%s" % (tag, "ok" if ok else "FAIL", list(sdk), list(mine)))

    from robomaster import battery, chassis, gimbal, gripper, robotic_arm, sensor, servo

    cmp_sub("sub velocity", "velocity", chassis.VelocitySubject,
            struct.pack("<ffffff", 0.5, -0.25, 45.0, 1.5, -2.0, -90.0),
            ("vgx", "vgy", "vgz", "vbx", "vby", "vbz"),
            ("_vgx", "_vgy", "_vgz", "_vbx", "_vby", "_vbz"))
    # position z: the sim writes radians, the SDK expects 0.1 deg and divides by 10 in data_info
    # (chassis.py:129), so this pins the raw float as decode() leaves it
    cmp_sub("sub position", "position", chassis.PositionSubject,
            struct.pack("<fff", 1.25, -3.5, 0.7853982), ("x", "y", "yaw"),
            ("_position_x", "_position_y", "_position_z"), ctor=lambda c: c(0))
    cmp_sub("sub attitude", "attitude", chassis.AttiInfoSubject,
            struct.pack("<fff", -12.5, 3.25, -1.75), ("yaw", "pitch", "roll"),
            ("_yaw", "_pitch", "_roll"))
    cmp_sub("sub imu", "imu", chassis.ImuSubject,
            struct.pack("<ffffff", 0.1, 0.2, 1.00001, 0.5, -1.5, 12.25),
            ("acc_x", "acc_y", "acc_z", "gyro_x", "gyro_y", "gyro_z"),
            ("_acc_x", "_acc_y", "_acc_z", "_gyro_x", "_gyro_y", "_gyro_z"))
    cmp_sub("sub esc", "esc", chassis.EscSubject,
            struct.pack("<8h4I4B", 1000, -1000, -2000, 2000, 100, 200, 300, 400,
                        600, 1200, 1800, 2400, 0, 1, 2, 3),
            ("speed", "angle", "timestamp", "state"),
            ("_speed", "_angle", "_timestamp", "_state"))
    cmp_sub("sub sbus", "sbus", chassis.SbusSubject,
            struct.pack("<B16h", 0, *[1500 + 10 * i if i % 3 else -1500 - i for i in range(16)]),
            ("connect_status", "channels"),
            ("_connect_status",) + tuple("_subs_channel[%d]" % i for i in range(16)))
    cmp_sub("sub chassis_mode", "chassis_mode", chassis.ChassisModeSubject, bytes([0, 8]),
            ("mis_cur_type", "sdk_cur_type"), ("_mis_cur_type", "_sdk_cur_type"))
    cmp_sub("sub sa_status", "sa_status", chassis.SaStatusSubject, bytes([0b10110011, 0b101]),
            ("static_flag", "up_hill", "down_hill", "on_slope", "is_pick_up", "slip_flag",
             "impact_x", "impact_y", "impact_z", "roll_over", "hill_static"),
            ("_static_flag", "_up_hill", "_down_hill", "_on_slope", "_is_pick_up", "_slip_flag",
             "_impact_x", "_impact_y", "_impact_z", "_roll_over", "_hill_static"))
    # gen-B decodes the 10th byte into a *local* named `recv` and throws it away (battery.py:82),
    # so only the first four fields can be compared against the SDK.
    cmp_sub("sub battery", "battery", battery.BatterySubject,
            struct.pack("<HhiBB", 10987, 321, -1234, 88, 1),
            ("adc_value", "temperature", "current", "percent"),
            ("_adc_value", "_temperature", "_current", "_percent"))
    cmp_sub("sub servo", "servo", servo.ServoSubject,
            struct.pack("<B8h", 0x03, 10, 20, 0, 0, 300, 600, 0, 0),
            ("valid", "speed", "angle"),
            tuple("_valid[%d]" % i for i in range(4)) + tuple("_speed[%d]" % i for i in range(4))
            + tuple("_angle[%d]" % i for i in range(4)))
    cmp_sub("sub arm", "arm", robotic_arm.ArmSubject, b"\x00" + struct.pack("<II", 1000, 2000),
            ("pos_x", "pos_y"), ("_pos_x", "_pos_y"))
    cmp_sub("sub gripper", "gripper", gripper.GripperSubject, bytes([2]), ("status",), ("_status",))
    # gimbal atti: the SDK divides the 0.1 deg wire value by 10 inside decode (gimbal.py:156-159)
    cmp_sub("sub gimbal_pos", "gimbal_pos", gimbal.GimbalPosSubject,
            struct.pack("<4hB", -1250, 300, -450, 200, 0x05),
            ("yaw_ground_angle", "pitch_ground_angle", "yaw_angle", "pitch_angle", "option_mode",
             "return_center"),
            ("_yaw_ground_angle", "_pitch_ground_angle", "_yaw_angle", "_pitch_angle",
             "_option_mode", "_return_center"), scale=(0.1, 0.1, 0.1, 0.1, 1, 1))
    tof = b"".join(bytes([cid, drc, flg, (dist >> 8) & 0xFF, dist & 0xFF]) for cid, drc, flg, dist
                   in ((20, 65, 0xFF, 1234), (0, 0, 0, 0), (20, 65, 0, 65534), (20, 65, 0xFF, 7)))
    cmp_sub("sub tof", "tof", sensor.TofSubject, tof + b"\x00", ("tof",),
            tuple(spec for i in range(4) for spec in
                  ("_cmd_id[%d]" % i, "_direct[%d]" % i, "_flag[%d]" % i, "_distance[%d]" % i)))
    pins = b"".join(struct.pack("<BBHH", i % 2, (i + 1) % 2, 548, 1096 + i) for i in range(6))
    cmp_sub("sub pinboard", "pinboard", sensor.AdapterSubject, pins, ("io_value", "ad_value"),
            tuple("_io_value[%d]" % i for i in range(12))
            + tuple("_ad_value[%d]" % i for i in range(12)))

    # the sim's ToF encoder emits 21 bytes (`NUMBER_OF_TOF * 5 + 1`, command_subjects.hpp:417)
    # while both decoders read 20, so a driver must not length-check this subject exactly
    total += 1
    tol = ours.SUBJECT_LEN["tof"] == len(tof) + 1 and ours.unpack_tof(tof) == ours.unpack_tof(tof + b"\x00")
    if not tol:
        fails += 1
    print("%-18s %-4s sim=%d ours_len=%d"
          % ("tof len 21", "ok" if tol else "FAIL", len(tof) + 1, ours.SUBJECT_LEN["tof"]))
    # and the dead uuids have no decoder on either side
    for name in sorted(ours.DEAD_SUBJECTS):
        total += 1
        if name in ours.SUBJECT_UNPACKERS or name not in ours.UIDS:
            fails += 1
        print("%-18s %-4s" % ("dead " + name, "ok" if name not in ours.SUBJECT_UNPACKERS else "FAIL"))

    print("%d checks, %d failures" % (total, fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
