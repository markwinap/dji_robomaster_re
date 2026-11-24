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

    def cmp(name, sdk_bytes, our_bytes):
        nonlocal fails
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
    cmp("add_sub 0x48/0x03", p.pack_req(), ours.p_add_sub(0xC9, 1, uids, 10))

    cmp("get_sn 0x00/0x51", protocol.ProtoGetSn().pack_req(), ours.p_sn())

    print("%d checks, %d failures" % (19, fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
