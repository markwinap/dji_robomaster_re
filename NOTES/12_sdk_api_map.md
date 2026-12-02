# SDK API → DUML command map

Maps the **public Python SDK surface** (movement, gimbal, shooter, LEDs, camera/video,
audio, sensors, arm/gripper/servo, serial, telemetry subscriptions) onto the **DUML
cmdset/opcode** that actually goes on the wire, and records which of those commands the
open-source simulator implements.

This is the **reference** half of the pair. For the operational half — which socket to open,
which frames to send in what order, the exact bytes for each step and the traps in a
hand-rolled driver — see [`13_wire_driver_guide.md`](13_wire_driver_guide.md), whose payload
builders in [`../tools/rm_move.py`](../tools/rm_move.py) are checked against the SDK's own
packers by [`../tools/check_rm_payloads.py`](../tools/check_rm_payloads.py). For the
**language-neutral contract** — the same information restated as raw ports, opcodes and
payload structs with no Python class names, for implementing an SDK in another language —
see [`14_raw_protocol_spec.md`](14_raw_protocol_spec.md).

This closes [`03_duml_protocol.md`](03_duml_protocol.md) open item **4** ("virtual bus
telemetry schema … the uuid → signal map is not enumerated").

Sources, all read locally rather than fetched:

| Tag | What | Where | Version |
|---|---|---|---|
| **gen-A** | the SDK *deployed on the robot* (`/data/dji_scratch/src/robomaster`) — direct DUML, no DDS layer | [`../dji_sdk_src/robomaster/`](../dji_sdk_src/robomaster/) (`rm_ctrl.py` → `rm_module.py` → `duml_cmdset.py`) | pulled from the device |
| **gen-B** | the SDK DJI publishes on PyPI / GitHub master — DDS-style pub/sub over a "virtual bus" cmdset | `dji-sdk/RoboMaster-SDK` | `ff6646e1` (2022-11-10); its `version.py` still reports `0.1.1.68` |
| **sim** | `jeguzzi/robomaster_sim` — emulator of the firmware + remote-API server (CoppeliaSim plugin, plus a standalone dummy-physics binary) | `jeguzzi/robomaster_sim` | `7df9b554` (2026-03-11) |

Both upstream repos were shallow-cloned into the scratch dir; §9 holds the extraction
scripts so every table here is regenerable.

Everything below is **VERIFIED by reading source**, not by live capture. Nothing in this
note was observed on the wire — the actuation path is still unexercised on the real robot
([`03_duml_protocol.md`](03_duml_protocol.md) open item 1).

---

## 1. Two SDK generations, one protocol

The robot ships an older SDK than the one on PyPI. They speak the **same DUML frames**
with the **same cmdsets and opcodes**, and differ mainly in how telemetry is structured:

| | gen-A (on-robot) | gen-B (PyPI / GitHub master) |
|---|---|---|
| User API | `rm_ctrl.py`: `RobotCtrl`, `ChassisCtrl`, `GimbalCtrl`, `GunCtrl`, `LedCtrl`, `ArmorCtrl`, `VisionCtrl`, `MediaCtrl`, `MobileCtrl`, `SensorAdapterCtrl`, `IrDistanceSensorCtrl`, `RoboticGripperCtrl`, `ServoCtrl`, `RoboticArmCtrl`, `SerialCtrl` | `robot.py`: `Robot()` facade exposing `chassis`, `gimbal`, `blaster`, `led`, `vision`, `battery`, `camera`, `robotic_arm`, `servo`, `sensor`, `sensor_adaptor`, `gripper`, `armor`, `uart`, `ai_module` |
| Protocol layer | `rm_module.py` builds payloads field-by-field (`msg_buff.append('name', 'type', v)`) | `protocol.py`: 64 self-contained `Proto<cmdset,cmdid>` classes with `pack_req`/`unpack_resp` |
| Telemetry | per-cmdset subscribe opcodes (`0x03/0x14`, `0x04/0x1e`, `0x3f/0xab`, `0x24/0x20`) **and** the virtual bus | virtual bus only (cmdset `0x48`) |
| Command socket | on-device abstract Unix socket `@/duss/mb/0x906` (see `README.md` §"DUML protocol") | TCP/UDP to the robot over the network |
| Heartbeat | none | `0x3f/0xd5` every 1 s, mandatory |

The **simulator implements gen-B**, not gen-A. That matters for this repo: the on-device
SDK is gen-A, so anything exercised through `dji_sdk_src/` uses the older subscription
opcodes, while `robomaster_sim` only answers the newer set.

### Cmdset inventory (VERIFIED, `duml_cmdset.py`)

| Cmdset | Value | Name | Used for |
|---|---|---|---|
| `0x00` | 0 | `COMMON` | version, SN |
| `0x02` | 2 | `CAMERA` | photo, record, zoom, white balance |
| `0x03` | 3 | `FC` | flight-controller push subscription (gen-A only) |
| `0x04` | 4 | `GIMBAL` | gimbal speed / suspend / work mode (gen-A default for `Gimbal`) |
| `0x0a` | 10 | `VISION` | colour/robot detection |
| `0x24` | 36 | `PERCEPTION` | IR distance (TOF) sensors — gen-A only |
| `0x33` | 51 | `ROBOTIC_ARM_SUB` | gripper / servo / arm position queries |
| `0x3f` | 63 | `RM` | the RoboMaster-specific catch-all: chassis, blaster, LEDs, sound, SDK mode, stream, serial, sensors |
| `0x48` | 72 | `VIRTUAL_BUS` | DDS-style subscribe / publish |

Default cmdset per `rm_module.py` class (`set_default_cmdset` in each `__init__`):
`Chassis`/`Gun`/`Led`/`Armor`/`Debug`/`Mobile`/`Tank`/`SysTime`/`SDKModule`/
`SensorAdapter`/`Serial` → `0x3f`; `Gimbal` → `0x04`; `Vision` → `0x0a`; `Media` → `0x02`;
`IrDistanceSensor` → `0x24`; `RoboticGripper`/`Servo`/`RoboticArm` → `0x33`. `Debug.test1`
overrides to `0x00`, and the `Tank` sub-node helpers override to `0x48`. **A method that
forgets to set `cmd_set` silently inherits its class default** — that is the cause of two
real bugs, see §8 items 9 and 10.

### Addressing: host IDs and the packid byte

Every DUML header carries a sender and receiver **packid** byte. Both SDK generations encode
a `(module, instance)` pair into it with the same formula:

```
packid = (module & 0x1f) | ((instance << 5) & 0xe0)
  gen-A  duss_event_msg.hostid2packid(id)       # module = id // 100, instance = id % 100
  gen-B  protocol.host2byte(module, instance)   # == instance * 32 + module
```

gen-A keeps the pair in a **decimal** host ID `module*100 + instance` (`rm_define.py:660-683`)
and decodes the byte back the same way (`duss_event_msg.py:189-190`); gen-B passes the two
numbers separately. The conventions line up exactly.

gen-A has a second, **hex** spelling of the same host, used for the DUSS socket names:
`rm_define.py:3-4` defines `system_host_id = 0x905` / `script_host_id = 0x906`, and
`EventClient` binds `'\0/duss/mb/' + hex(host_id)` (`event_client.py:32`). The bridge is
`tools.hostid2senderid` (`tools.py:398-399`), which reads the hex digits as two decimal
fields: `0x906 → 9*100 + 6 = 906`. So the SDK script process is socket `@/duss/mb/0x906`,
host ID 906, packid `0xc9` — the same byte as gen-B's
`ROBOT_DEFAULT_HOST = host2byte(9, 6)`. gen-A's `Tank.set_sub_node` hard-codes it:
`node_id = (9 & 0x1f) | ((6 << 5) & 0xe0)` (`rm_module.py:1197`, `:1207`).

| Module / role | gen-A host ID (`rm_define.py:660-683`) | gen-B `host2byte(m, i)` | packid |
|---|---|---|---|
| camera | `camera_id = 100` | `(1, 0)` `camera.py:246` | `0x01` |
| mobile app | `mobile_id = 200` | — | `0x02` |
| chassis | `chassis_id = 306` | `(3, 6)` `chassis.py:331` | `0xc3` |
| chassis serial | — | `(3, 0)` `uart.py:31` | `0x03` |
| servo module's own host | — | `(3, 5)` `servo.py:87` | `0xa5` |
| gimbal | `gimbal_id = 400` | `(4, 0)` `gimbal.py:166` | `0x04` |
| FC / system | `system_id = 801` | `(8, 1)` `robot.py:1465`, `:1484` | `0x28` |
| HDVT / air unit — also gen-B's default receiver | `hdvt_uav_id = 900` | `(9, 0)` (`robot.py:118` and ~15 more sites) | `0x09` |
| scratch system | `scratch_sys_id = 905` | — | `0xa9` |
| **SDK script process (the client)** | `scratch_script_id = 906` | `ROBOT_DEFAULT_HOST` = `(9, 6)` `robot.py:112` | `0xc9` |
| battery | `battery_id = 1100` | `(11, 0)` `battery.py:145` | `0x0b` |
| ESCs | `esc0_id = 1200` … `esc3_id = 1203` | — | `0x0c`, `0x2c`, `0x4c`, `0x6c` |
| vision | `vision_id = 1707` | `(17, 7)` `vision.py:68` | `0xf1` |
| IR distance (TOF) | `tof_id = 1800` … `tof4_id = 1804` | `(18, 1)` `sensor.py:82` | `0x12` … `0x92` |
| sensor adapter | `sensor_adapter_id = 2200` … `sensor_adapter7_id = 2207` | `(22, 0)` `sensor.py:114`, `(22, id)` `:128` | `0x16 + (id << 5)` |
| blaster / gun | `gun_id = 2300` | `(23, 0)` `blaster.py:36` | `0x17` |
| armor / on-board LEDs | `armor_id = 2400` … `armor6_id = 2406` | `(24, 1)` armor `armor.py:122`; `(24, 0)` LED `led.py:64` | `0x18 + (i << 5)` |
| servos | `servo_id = 2500` … `servo4_id = 2504` | `(25, id)` — encoded *inside* the `0x3f/0xb7` payload, `protocol.py:2034` | `0x19 + (id << 5)` |
| gripper | `robotic_gripper_id = 2701` | `(27, 1)` `gripper.py:57` | `0x3b` |
| robotic arm | `robotic_arm_id = 2702` | `(27, 2)` `robotic_arm.py:96` | `0x5b` |
| AI module | — | `(15, 1)` `ai_module.py:47`; relay `(9, 2)` `:54` | `0x2f`, `0x49` |
| blackbox | `blackbox_id = 2900` | — | `0x1d` |

Only `module ≤ 31` and `instance ≤ 7` fit the two bit fields, which is why the host-ID lists
stop at `sensor_adapter7_id = 2207` and `armor6_id = 2406`. The decimal form is a label, not
the encoding: `vision_id = 1707` is module 17 / instance 7 (`0xf1`) and `gun_id = 2300` is
module 23 / instance 0 (`0x17`). The socket name `@/duss/mb/0x906` and the ACK sender
`0x900` recorded in `README.md` §"DUML protocol" are the **hex** convention of this table's
rows `scratch_script_id` and `hdvt_uav_id`.

gen-A also **re-targets packets** rather than relying on a fixed receiver: `Led`, `Debug` and
`Tank` call `set_default_receiver(rm_define.hdvt_uav_id)` in their constructors
(`rm_module.py:579`, `:1080`, `:1169`), and `Gun` (`:350`), `Armor` (`:787`), `Vision`
(`:888`) and `Media` (`:938`, `:1006`, `:1034`, `:1064`) override it per call. So `0x09` is
the normal destination for both generations — gen-B just reaches it as `host2byte(9, 0)`
instead of by name.

---

## 2. Session lifecycle — what has to happen before anything works

Ordering is taken from `rmsdk/src/robomaster/robot.py::Robot.initialize` (1288-1440) and
the sim's handlers. For the exact frame bytes of each step, and the reasoning about which
socket carries them, see [`13_wire_driver_guide.md`](13_wire_driver_guide.md) §4.

| Step | DUML | Notes |
|---|---|---|
| 1. Discover the robot | UDP broadcast | sim broadcasts the SN on **40927** and an encrypted `STAConnInfo` blob on **45678**, from a socket bound to **39393** (`rmsim/src/discovery.cpp:25-26`). The SDK listens on 45678 (`ConnectionHelper.wait_for_connection`, checks `sof == 0x5a5b` + `app_id`) and on 40927 (`scan_robot_ip`, matches the SN string). |
| 2. Ask for a command port | `0x3f/0xd4` `SET_SDK_CONNECTION` | Sent to the **proxy port 30030**. Payload: `control`, `host`, `connection` (0 = WiFi AP, 1 = WiFi STA, 2 = RNDIS), `protocol` (tcp/udp), 4-byte `ip`; the SDK picks a random listen port in **10100–10500** (`conn.py:292`,
`ROBOT_SDK_PORT_MIN`/`_MAX` at `config.py:148-149`). The robot replies with its own `ip`. Sim implements this in `rmsim/src/connection.cpp:12`. |
| 3. Talk DUML on the command port | — | **20020** is the fixed device port (`ROBOT_DEVICE_PORT`); the sim's command server binds **20020** and its connection/proxy server binds **30030** (`rmsim/src/robomaster.cpp:35-36`). |
| 4. Enter SDK mode | `0x3f/0xd1` `RM_SDK_MODE_SET`, req = 1 byte `enable` | `Robot.initialize` → `_enable_sdk(1)`, addressed to host `host2byte(9,0)`. On the real robot this is a **hard prerequisite for actuation** (`README.md` §"DUML protocol", open item 1). gen-A equivalent: `Tank.set_sdk_mode` (`rm_module.py:1186`), driven by `RobotCtrl.enable_sdk_mode` (`rm_ctrl.py:4163`). |
| 5. Register a subscription node | `0x48/0x01` `VBUS_ADD_NODE`, req = `uint8 node_id` + `uint32` | gen-A sends `version = 0x03000000` in that 4-byte slot; gen-B calls it `sub_vision`; the sim stores it as `sub_vision` and ignores the value. `node_id` encodes the SDK's own host: `(9 & 0x1f) \| ((6 << 5) & 0xe0)`. |
| 6. Subscribe to signals | `0x48/0x03` `VBUS_ADD_MSG` | see §3 |
| 7. Heartbeat | `0x3f/0xd5` `SDK_HEART_BEAT`, **empty payload** | gen-B re-arms a `threading.Timer(1, …)` (`robot.py:1127-1144`). The sim drops the client if nothing arrives for **3.0 s** (`MAX_HEARTBEAT_DELAY`, `rmsim/src/command.cpp:18,194-197`) and on drop calls `unconnect()`: stops streaming, stops actions, stops the video streamer, clears hit/vision events and all publishers (`command.cpp:207-217`). **gen-A has no heartbeat at all.** |
| 8. Teardown | `0x48/0x02` `VBUS_NODE_RESET` | sim treats this as `unconnect()`. |

Steps 1-3 are **gen-B only**. gen-A never touches UDP: the script runs *on the robot* and
talks to the local DUSS daemon over **abstract Unix datagram sockets**
(`socket.AF_UNIX, socket.SOCK_DGRAM`, `event_client.py:60-63`). It binds its own address
`'\0/duss/mb/0x906'` and sends to a target looked up in a route table read from
`/system/etc/dji.json` (`EventClient.DEFAULT_ROUTE_FILE`, `event_client.py:27`, `:149`). So
the whole discovery/connection handshake is a gen-B concept — a gen-A client on a real robot
has no network to fake, and a fake robot for gen-A has to be a local daemon on the same
machine.

**On real hardware step 1 is half-broken (VERIFIED live + on-robot logs, 2026-12-01).** With the
robot joined to a home WiFi (STA mode, `192.168.1.172`), a listener on that LAN saw the SN
advertisement on **40927 at ~2 Hz** and **nothing at all on 45678** — no `STAConnInfo` blob ever
arrives, so `ConnectionHelper.wait_for_connection` cannot complete. The robot's own blackbox logs
(`blackbox_logs/network/NETWORK0*.DAT`) show why, at exactly the same 2 Hz cadence (median interval
between attempts 0.500 s, 1 088 attempts in one log, 24 000+ across the set):

```
I/DUSS&5c [  net_broadcast_session:1433]: connection port is 0
E/DUSS&5c [              pack_rbi:1384]: Can not get dev_id and dev_index from , ret = -1
I/DUSS&5c [              pack_rbi:1393]: 2 pair 0, connected 0, ip 192.168.1.58, mac 60:60:1f:cd:f8:d5, session_id
I/DUSS&5c [              pack_rbi:1397]: session_id data = 0x0 0 0 0 0 0 0 0
E/DUSS&5c [  net_broadcast_session:1470]: socket send error Invalid argument, 1
E/DUSS&5c [  net_broadcast_session:1509]: broadcast session info fail 0x55
```

`connection port is 0` on **every** attempt in every log, and not one success line anywhere. So the
session half of the advertisement is not mis-routed or filtered — the robot has no session to
advertise and the send is never attempted with a valid destination. The honest reading is that
**45678 requires an existing SDK session**, which stock firmware never has (no patched `dji.json`,
no SDK service), so discovery cannot be the entry point here and a client must be handed the
robot's address explicitly. The link to the DJI app showing a QR-code / connect-manually prompt in
STA mode instead of listing the robot is **INFERENCE**.

The sim does **not** gate actuation on SDK mode — `Commands::set_enable_sdk(false)` only
clears hit/vision events and publishers (`command.cpp:147-157`). So a script that works
against the sim can silently depend on state the real robot would refuse.

---

## 3. The virtual bus (cmdset `0x48`) and the uuid → signal map

Wire format of `0x48/0x03` `VBUS_ADD_MSG` request, identical in gen-A
(`rm_module.py::Tank.add_gimbal_and_chassis_sub_msg`) and gen-B
(`protocol.ProtoAddSubMsg.pack_req`):

```
0  uint8   node_id
1  uint8   msg_id                       (SDK-side handle, 0 in gen-A)
2  uint8   flags: bit0 timestamp, bit1 stop_when_disconnect
3  uint8   sub_mode                     (0 = periodic)
4  uint8   uuid_num
5  uint64[] uuid_list, little-endian    (gen-A packs it as uint32 lo + uint32 hi=0x20009)
…  uint16  sub_freq  [Hz]
```

Reply carries an `err_uid` (`ProtoSubMsg.ack_err_uid_data`) so the caller can tell *which*
uuid was rejected.

`0x48/0x04` `VBUS_DEL_MSG` request: `sub_mode`, `node_id`, `msg_id`.
`0x48/0x08` `VBUS_DATA_ANALYSIS` / `PUSH_PERIOD_MSG` is **server → client**: `sub_mode`,
`msg_id`, then the raw subject bytes. gen-B filters it into the DDS layer with
`dds_cmd_filter = {(0x48, 0x08)}` (`dds.py`), and the sim emits it from
`Topic::publish()` (`rmsim/src/topic.cpp`).

### uuid → signal

The 64-bit uuids are shared verbatim between gen-B (`dds.py:62-79`) and the sim
(`rmsim/include/command_subjects.hpp:14-31`). gen-A's `RobotCtrl.init()`
(`rm_ctrl.py:4186-4200`) lists the same values as 32-bit low halves with the high word
`0x20009` added later — i.e. **all three agree**.

| uuid | topic name | signal | SDK subscription API | sim subject |
|---|---|---|---|---|
| `0x000200096862229f` | `battery` | percent, plus adc / temperature / current that gen-B decodes but never exposes | `battery.sub_battery_info(freq)` | `BatterySubject` |
| `0x00020009f5882874` | `gimbal_base` | gimbal base IMU | *(no SDK API)* | **not registered** |
| `0x0002000949a4009c` | `velocity` | `vgx,vgy,vgz` + `vbx,vby,vbz` (m/s; z terms deg/s, and the sim forces them to 0 and negates y) | `chassis.sub_velocity(freq)` | `VelocitySubject` |
| `0x00020009c14cb7c5` | `esc` | 4× rpm (i16) + 4× wheel angle + 4× timestamp + 4× state byte | `chassis.sub_esc(freq)` | `EscSubject` |
| `0x000200096b986306` | `attitude` | yaw / pitch / roll, degrees (the sim negates yaw and pitch) | `chassis.sub_attitude(freq)` | `AttiInfoSubject` |
| `0x00020009a7985b8d` | `imu` | 6 floats: accel (g) + gyro (rad/s in the sim); no magnetometer | `chassis.sub_imu(freq)` | `ImuSubject` |
| `0x00020009eeb7cece` | `position` | `x,y` metres + a third float gen-B treats as 0.1° (`util.py:130`, applied in `data_info` only) while the sim fills it with the pose's angular term, hard-coded to 0 (`command_subjects.hpp:36-37`, `:97-102`); `cs=0` re-bases on current, `cs=1` on power-on | `chassis.sub_position(cs, freq)` | `PositionSubject` |
| `0x000200094a2c6d55` | `sa_status` | 11 bit-packed flags in 2 bytes: static, up/down hill, slope, pick-up, slip, impact x/y/z, roll-over, hill-static | `chassis.sub_status(freq)` | `SaStatusSubject` |
| `0x000200094fcb1146` | `chassis_mode` | chassis work mode enum | `chassis.sub_mode(freq)` | `ChassisModeSubject` |
| `0x0002000988223568` | `sbus` | connect byte + 16 i16 channels (never filled by the sim) | *(no SDK API)* | `SbusSubject` |
| `0x000200095f0059e7` | `servo` | valid bitmap + 4× speed + 4× angle (u16 on the wire, signed in gen-B) | `servo.sub_servo_info(freq)` | `ServoSubject` |
| `0x0002000926abd64d` | `arm` | byte 0 unused, then 2× u32 in mm (the sim fills the second from the arm's z) | `robotic_arm.sub_position(freq)` | `ArmSubject` |
| `0x00020009124d156a` | `gripper` | gripper state | `gripper.sub_status(freq)` | `GripperSubject` |
| `0x00020009f79b3c97` | `gimbal_pos` | 4× i16 at 0.1°: yaw/pitch, ground-referenced + body, then a flag byte | `gimbal.sub_angle(freq)` | `GimbalPosSubject` |
| `0x0002000955e9a0fa` | `stick` | RC stick overlay state | *(no SDK API)* | **not registered** |
| `0x00020009784c7bfd` | `move_mode` | chassis move mode | *(no SDK API)* | **not registered** |
| `0x0002000986e4c05a` | `tof` | 4× (cmd_id, direct, flag, **big-endian** u16) in mm, 21 bytes | `sensor.sub_distance(freq)` | `TofSubject` |
| `0x00020009eebb9ffc` | `pinboard` | 6× (io0, io1, ad0, ad1): 12 GPIO bytes + 6 ADC words | `sensor_adaptor.sub_adapter(freq)` | `AdapterSubject` |

The `*`-marked subjects in the sim's own header comment (`command_subjects.hpp:14-31`)
match the 15 `register_subject<>` calls at `rmsim/src/command.cpp:92-106`; `gimbal_base`,
`stick` and `move_mode` are the three lines there without a `*`, have no struct anywhere in
the header, and are **not** available in simulation — the request is accepted, then
`create_publisher` logs `Unknown subject uid` and returns (`command.cpp:163-165`), so no push
ever arrives (§8 item 26).
The `tello_*` topics in `dds.py` are drone-only and irrelevant to S1/EP.

Nothing validates the subscription rate. The docstrings advertise `1, 5, 10, 20, 50` Hz, but
`Subject.freq` is a plain class attribute (`rmsdk/src/robomaster/dds.py:110`) that is copied
straight into `proto._sub_freq` (`:273`), and the sim reads it as `uint16_t sub_freq`
(`rmsim/include/subscriber_messages.hpp:25`) and uses it directly as
`deadline += 1.0f / request.sub_freq` in `Topic::do_step` (`rmsim/src/topic.cpp:12`). A rate of
`0` therefore publishes exactly once and then goes quiet — the interval becomes `inf` — with no
error on either side.

**gen-A's other telemetry path.** gen-A uses the virtual bus for exactly one push opcode,
`0x48/0x08`, and gets the rest of its telemetry as bare DUML packets matched by
`event_client.async_req_register(cmd_set << 8 | cmd_id, cb)` (`event_client.py:167`). There are 15 such registrations in `rm_module.py`, and for ten
opcodes they are the only place gen-A names them at all: `03/c1`, `04/05`, `24/21`, `3f/12`,
`3f/29`, `3f/ac`, `3f/c2`, `3f/d6`, `3f/e4`, `3f/f3`. §5 marks those cells `(push handler)`
and §6.1 lists them as sim gaps. Three more (`3f/02` armor hit, `3f/10` IR hit, `0a/a4`
vision detection) are the same events gen-B receives as push structs, `3f/c1` is the inbound
serial channel, and `48/08` is the virtual bus itself. So a fake robot that implements only
the virtual bus answers gen-A's chassis, gimbal and IMU subscriptions and silently drops the
other ten channels — and the sim has no producer for any of them.

---

## 4. Subsystem-by-subsystem map

Legend for the **sim** column:

* **S** — the sim registers a request handler (`register_message<>`, `rmsim/src/command.cpp:43-88`, or `src/connection.cpp:12`)
* **P** — the sim only *emits* it (push / event struct, no request handler)
* **—** — no struct for that opcode anywhere in `rmsim/include`

`gen-A` cells name the `rm_module.py` method that issues the opcode; `gen-B` cells name the
public `robot.<module>.<method>` entry point. For the byte-level payload tables and worked
hex frames of the commands a driver actually sends, see
[`13_wire_driver_guide.md`](13_wire_driver_guide.md) §5-§8.

**Task mode and its push channel.** The action-style commands (`0x3f/0x25`, `0x3f/0xb0`,
`0x3f/0xb2`, `0x3f/0xb3`, `0x3f/0xb5`, `0x3f/0xb7`) are sent twice by gen-A: once to start,
and once through `send_task_stop` with `task_ctrl = TASK_CTRL_STOP` to cancel. gen-B has **no
cancel on the wire at all** — `Action._abort()` (`rmsdk/src/robomaster/action.py:200-202`)
only flips the local state machine and sets the wait event, so an aborted gen-B action keeps
running on the robot until it finishes by itself.

The start call also registers a **push** opcode — gen-A via
`event_task['cmd_set']/['cmd_id']`, gen-B via the action class's `_push_proto_cls` — and
that push is the only completion signal, which is what `action.wait_for_completed()` blocks
on. Those push opcodes (`0x3f/0x2a`, `0xb1`, `0xb4`, `0xb6`, `0xb8`) are marked **P** in the
sim column: the sim defines and emits them, but they have no request handler. They are **not**
vbus pushes: each one is a plain DUML frame with `is_ack = 0` sent to the endpoint pinned by
`0x48/0x01` (`rmsim/include/action.hpp:26`, `command_messages.hpp:417-418`), and gen-B routes
`is_ack == 0` frames to the request handler keyed on `(cmdset, cmdid)` (`client.py:249-263`).
The two movement pushes are 9 bytes — `u8 action_id`, `u8 percent`, `u8 action_state`, then
`int16 ×3` position or angles; layout table and citations in `13_wire_driver_guide.md` §6.

### 4.1 Chassis / movement

| SDK API (gen-B) | DUML | payload (little-endian) | gen-A | sim |
|---|---|---|---|---|
| `chassis.drive_wheels(w1,w2,w3,w4)` | `0x3f/0x20` `RM_WHEEL_SPEED_SET` | `int16 ×4` rpm | `Chassis.set_wheel_speed` | **S** |
| `chassis.drive_speed(vx,vy,vz)` | `0x3f/0x21` `RM_SPEED_SET` | `float ×3` — m/s, m/s, **deg/s** (bounds ±3.5, ±3.5, ±600; `chassis.py:398-400`) | `Chassis.set_move_speed` | **S** |
| `chassis.move(x,y,z,xy_speed,z_speed)` → `ChassisMoveAction` | `0x3f/0x25` `RM_POSITION_SET` | `u8 action_id`, `u8 action_ctrl\|freq<<2`, `u8 ctrl_mode`, `u8 axis_mode`, `int16 ×3 pos_x/y/z`, `u8 vel_xy_max`, `int16 agl_omg_max` | `Chassis.set_position_cmd` | **S** |
| `chassis.stop()` | reuses `0x3f/0x21` with zeros | — | `Chassis.set_wheel_speed(0,0,0,0)` | **S** |
| `chassis.stick_overlay(fusion_mode)` | `0x3f/0x28` `RM_SPEED_MODE_SET` | `u8 mode` | `Chassis.set_stick_overlay` | **—** |
| `chassis.set_pwm_value(...)` | `0x3f/0x3c` `RM_SET_CHASSIS_PWM_VALUE` | PWM percent per channel | `Chassis.set_pwm_value` | **S** |
| `chassis.set_pwm_freq(...)` | `0x3f/0x2b` `RM_SET_CHASSIS_PWM_FREQ` | PWM frequency | `Chassis.set_pwm_freq` | **S** |
| *(no gen-B API)* | `0x3f/0x19` `RM_WORK_MODE_SET` | work mode | `Chassis.set_work_mode` | **S** (sim comment: "currently not used by the robomaster Python library") |
| *(no gen-B API)* | `0x3f/0x22` `RM_FOLLOW_MODE_SET` | gimbal-lead follow speed | `Chassis.set_follow_speed` | **—** |
| *(no gen-B API)* | `0x3f/0x24` `RM_GROUND_MODE_SET` | ground-relativity mode | `Chassis.set_ground_mode` | **—** |
| *(dead)* | `0x3f/0x26` | — | — | struct exists, `register_message<ChassisWheelSpeed>()` is **commented out** (`command.cpp:90`) |
| push | `0x3f/0x2a` `RM_CHASSIS_POSITION_TASK_PUSH` | position-move progress feedback | `Chassis.set_position_cmd` (task mode) | **P** (`rmsim/include/action.hpp`) |

Sign and scale conventions worth recording:

* **Wheel speeds, double negation.** The sim's `SetWheelSpeed::Request` reads
  `w1 = +raw`, `w2 = -raw`, `w3 = -raw`, `w4 = +raw` (`command_messages.hpp:204-227`) and
  gen-B's `Chassis.drive_wheels` *also* negates `w2`/`w3` before packing
  (`chassis.py:371-375`). The two flips cancel, so the user-facing convention is what the
  docstring says: all four wheels positive = forward. Anyone implementing the **other** end
  (a fake robot, or a raw-socket driver) must apply exactly one of those negations.
  Range is `±1000` rpm (`WHEEL_SPD_CHECKER`), order is right-front, left-front, left-rear,
  right-rear.
* **`0x3f/0x21` yaw units are degrees/s**, not rad/s — the sim's field comment says
  `[-600,600] theta-velocity degrees/s` and `CHASSIS_SPD_Z_CHECKER` is `±600`, while `x`/`y`
  are `float` m/s limited to `±3.5`.
* **`0x3f/0x25` is a position hold**, not a velocity command: `pos_x`/`pos_y` are `int16` in
  **cm** (`CHASSIS_POS_[XY]_SET_CHECKER`, `scale=100`, `±5.0 m`), `pos_z` is the yaw target in
  **0.1°** (`scale=10`, `±1800`), and the two speed caps are **affine-encoded, not raw units**:
  `vel_xy_max` (u8) is `int(160 * spd_xy - 70)` for `spd_xy` clamped to `[0.5, 2]` m/s
  (`chassis.py:59`; the sim decodes `(raw + 70) / 160`, `command_messages.hpp:397`) and
  `agl_omg_max` (int16) is `int(spd_z * 10)` for `spd_z` clamped to `[10, 540]` °/s
  (`chassis.py:67`; the sim decodes `raw / 10`, `:399`). `action_ctrl`, `ctrl_mode` and
  `axis_mode` are all constant `0` from the Python client. Byte-level worked example:
  [`13_wire_driver_guide.md`](13_wire_driver_guide.md) §5.3.
* `0x3f/0x20` is the opcode already identified in `README.md` as the actuation path that
  requires SDK mode.

### 4.2 Gimbal

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `gimbal.moveto(pitch,yaw,…)` / `gimbal.move(...)` → `GimbalMoveAction` | `0x3f/0xb0` `RM_GIMBAL_DEGREE_SET` | `u8 action_id`, `u8 action_ctrl\|push_freq<<2`, `u8 yaw_valid\|roll_valid<<1\|pitch_valid<<2\|coordinate<<3`, `int16 ×3 yaw/roll/pitch` in **0.1°**, `u16 ×4 error/yaw_speed/roll_speed/pitch_speed` (°/s) | `Gimbal.set_degree_ctrl` | **S** |
| `gimbal.recenter(pitch_speed,yaw_speed)` → `GimbalRecenterAction` | `0x3f/0xb2` `RM_GIMBAL_RESET_POSITION_SET` | `u8 action_id`, `u8 action_ctrl\|freq<<2`, `u8 yaw/roll/pitch_valid`, `u16 ×3 yaw/roll/pitch_speed` | `Gimbal.return_middle` | **S** |
| `gimbal.suspend()` / `gimbal.resume()` | `0x04/0x0d` `GIMBAL_SUSPEND_RESUME` | `u16 order_code` — magic `0x2ab5` = suspend, `0x7ef2` = resume | `Gimbal.set_suspend_resume` | **S** |
| `gimbal.drive_speed(yaw,roll,pitch,ctrl)` | `0x04/0x0c` `GIMBAL_EXT_CTRL_ACCEL` | `int16 ×3` speeds + `u8 ctrl_byte` (sim comment: constant `0xdc`) | `Gimbal.set_accel_ctrl` | **S** |
| *(no gen-B API)* | `0x04/0x4c` `GIMBAL_SET_MODE` | work mode | `Gimbal.set_work_mode` | **S** |
| push | `0x3f/0xb1` `RM_GIMBAL_POSITION_TASK_PUSH` | action progress | `Gimbal.set_degree_ctrl`, `Gimbal.return_middle` (task mode) | **P** |
| *(gen-A only)* | `0x04/0x1e` `GIMBAL_DEGREE_INFO_SUBSCRIPTION` | gimbal attitude push subscribe/unsubscribe (push opcode `0x04/0x05`) | `Gimbal.sub_attitude_info`, `unsub_attitude_info` | **—** |
| *(gen-A only)* | `0x04/0x68` `GIMBAL_ROTATE_EXP_CMD` | compound motion control | `Gimbal.set_compound_motion_ctrl` | **—** |

Both `GimbalMoveAction` and `GimbalRecenterAction` declare
`_push_proto_cls = ProtoGimbalActionPush`, and the SDK's action dispatcher matches on
`cmdset`/`cmdid` (`rmsdk/src/robomaster/action.py:213-214`) — so `0x3f/0xb1` is the single
progress channel for both, and it is what makes `action.wait_for_completed()` return.

Angle limits enforced client-side by `util.py` (`scale=10`, i.e. the same 0.1° proto unit):
absolute targets are pitch `[-20, 35]°`, yaw `[-250, 250]°`; *relative* moves are pitch
`[-55, 55]°`, yaw `[-500, 500]°`; move speeds `0-540°/s`.

### 4.3 Shooter / blaster

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `blaster.fire(type, times)` | `0x3f/0x51` `RM_SHOOT_CMD` | `buf[0] = type << 4 \| times` — `type`: 0 = gel/water ball, 1 = IR | `Gun.set_cmd_fire` | **S** |
| `blaster.set_led(r,g,b, effect, …)` | `0x3f/0x55` `RM_GUN_LED_SET` | `u8 mode<<4\|effect`, `u8 r,g,b`, `u8 times`, `u16 t1,t2` | `Gun.set_led` | **S** |

The `type` mapping is **the same in both SDK generations** and has no third value: the
deployed code maps `type='gel'` → 0 and `type='ir'` → 1 (`rm_ctrl.py:1270,1278-1281`) and
packs `((mode << 4) & 0xf0) + (count & 0x0f)` (`rm_module.py:345`); gen-B maps
`WATER_FIRE` → 0, `INFRARED_FIRE` → 1 and **warns and refuses** on anything else
(`blaster.py:41-56`). The sim decodes `times = byte & 0xF`, `type = byte >> 4`
(`command_messages.hpp:1651-1661`) and then does nothing with it — `BlasterFire::answer`
logs `Ignoring …` and returns an empty (one-byte) response (`:1673-1676`).

The S1's trigger/pellet-hopper motors are not reachable through the SDK at all — only the
fire command and the trigger LED.

### 4.4 LEDs

One opcode covers every RGB LED on the robot; the `comp_mask` selects which.

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `led.set_led(comp, r,g,b, effect, freq)` | `0x3f/0x33` `RM_SYSTEM_LED_SET` | `u32 comp_mask`, `int16 led_mask`, `u8 ctrl_mode<<4\|effect_mode`, `u8 r,g,b`, `u8 loop`, `int16 t1,t2` (ms) | `Led._send_led_cmd`, `Led.set_gun_led` | **S** |
| `led.set_gimbal_led(comp, r,g,b, led_list, effect)` | `0x3f/0x33` (same) | same; `led_mask` picks individual gimbal LEDs | `Led.set_gun_led` | **S** |

`comp_mask` bits (`rmsdk/src/robomaster/led.py:53-59`):

| bit | component |
|---|---|
| `0x01` | bottom back |
| `0x02` | bottom front |
| `0x04` | bottom left |
| `0x08` | bottom right |
| `0x10` | top left |
| `0x20` | top right |

so `bottom_all = 0x0f`, `top_all = 0x30`, `all = 0x3f`. `effect_mode` is the enum
`off/on/pulse/flash/breath/scrolling` (`EFFECT_*`), and `t1`/`t2` are the two half-periods
in ms. The sim implements all six effects, including a `scrolling` period of
`0.175 + t1 + 7.5·t2` s (`rmsim/src/robot/led.cpp:20-26,44`). Both the real robot and the
sim **ignore `loop` and force it true** (`command_messages.hpp:286-291`).

### 4.5 Camera, video and audio

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `camera.take_photo()` | `0x02/0x01` `CAPTURE` | — | `Media.capture` | **S** |
| `camera._set_zoom(z)` (private) | `0x02/0x34` `SET_ZOOM_PARAM` | zoom factor | `Media.set_camera_zv` | **S** |
| *(class exists, never called)* | `0x02/0x35` `GetZoom` † | — | — | **S** |
| *(class exists, never called)* | `0x02/0x2c` `SetWhiteBalance` † | mode | — | **S** |
| `camera.start_video_stream()` | `0x3f/0xd2` `RM_STREAM_CTRL` ×2, then a **separate** TCP socket | see below | `SDKModule.stream_on` | **S** (video only) |
| `camera.start_audio_stream()` | `0x3f/0xd2` `RM_STREAM_CTRL` ×2, then TCP | see below | `SDKModule.audio_on` | **S** (struct) / **not honoured** |
| `camera.record_audio(file, seconds, rate)` | same, then `wave` + `audioop` locally | 48 kHz mono s16 | — | n/a |
| `robot.play_sound(id, times)` → `RobotPlaySoundAction` | `0x3f/0xb3` `RM_PLAY_SOUND_TASK` | `u8 action_id`, `u8 task_ctrl\|push_freq<<2`, `u32 sound_id`, `u8 play_ctrl`, `u16 interval`, `u8 play_times` | `Media.play_sound_task` | **S** |
| `robot.play_audio(file)` | **FTP** upload to `/python/sdk_audio_N.wav` (port 21), then `0x3f/0xb3` with `sound_id = 0xE0 + n` | — | — | **—** for the FTP part (the sim has no FTP server; the fork's `examples/patch_ftp.py` stubs the upload out); the `0x3f/0xb3` tail is **S** |
| push | `0x3f/0xb4` `RM_PLAY_SOUND_TASK_PUSH` | playback progress | `Media.play_sound_task` (task mode) | **P** |
| *(gen-A only)* | `0x02/0x02`, `0x02/0x10`, `0x02/0x20`, `0x3f/0x1a`, `0x3f/0x57`, `0x3f/0xe3`, `0x3f/0xe5` | record, camera mode, EV, play sound (non-task), sight-bead position, sound recognition, brightness | `Media.*` | **—** |

`STREAM_CTRL` (`0x3f/0xd2`) request is 3 bytes: `ctrl` (1 = camera-SDK mode, 2 = video,
3 = audio), `buf[1] = conn_type << 4 | state` (conn 0 = WiFi, 1 = RNDIS; state 0 = stop,
1 = start), `resolution` (0 = 720p, 1 = 360p, 2 = 540p). The SDK's sequence is
`_stream_sdk(1)` → `_video_stream(1, res)` → connect a **separate** socket to
`video_stream_addr` (`config.py:143-146`: EP video **40921**, audio **40922**, both TCP),
then decode H.264 through `libmedia_codec` + OpenCV (`media.py`).

The sim's `StreamCtrl::answer` only acts on `ctrl == 2`: it calls
`robot->start_streaming(1280,720 / 960,540 / 640,360)` and starts a `VideoStreamer` pointed
at the *command sender's* address — `cmd->sender_endpoint()`, i.e. the source of the most
recent datagram on the command socket (`command_messages.hpp:927-950`, `src/server.cpp:53`),
**not** the IP announced in `0x3f/0xd4` and not the pinned push endpoint (§7). `ctrl == 1` and
`ctrl == 3` are ignored, so **audio capture does not work in simulation**. The streamer
binds port **40921** and supports TCP (default) or UDP (`rmsim/src/streamer.cpp:6-8`),
re-encoding the robot's rendered frame with an ffmpeg `Encoder` at `DEFAULT_BITRATE`. In TCP
mode the address is ignored entirely: `start_socket` arms **one** `async_accept` and only then
sets `active` (`src/streamer.cpp:100-108`), so the client must connect *after* sending
`0x3f/0xd2`, and reconnecting needs another `0x3f/0xd2` because nothing re-arms the acceptor.

### 4.6 Vision (colour / robot detection)

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `vision.reset()` | `0x0a/0xa3` `VISION_ENABLE_SDK_FUNC` (disable path) | `u16 type` — detection-class bitmask | `Vision.vision_sdk_enable` | **S** |
| `vision.sub_detect_info(callback)` | `0x0a/0xa3` enable + `0x0a/0xa4` push | push `0x0a/0xa4`: `u8 type`, `u8 status`, 4 pad, `u16 errcode` @6, `u8 count` @8, then `count` × 20-byte records (`f32 x y w h` + `u32 info` for rect classes; `f32 x y theta C` + `u32` for line; marker swaps `info`/`distance` to `u16 u16`) — `ProtoVisionDetectInfo.unpack_req`, `protocol.py:1664-1723` | `Vision.vision_sdk_enable` | **S** for `0a/a3`, **P** for `0a/a4` |
| `vision.get_status()` | `0x0a/0xa5` `VISION_GET_SDK_FUNC` | which detections are on | `Vision.vision_get_sdk_func` | **S** |
| `vision.set_color_id(...)` | `0x0a/0xab` `VISION_LINE_DETECTION_ATTR_SET` | `u8 type`, `u8 colour` — one reference colour per call (`ProtoVisionSetColor`, 2 bytes) | `Vision.detection_attr_set` | **S** |
| *(gen-A only)* | `0x0a/0xa8`, `0x0a/0xa9`, `0x0a/0xaa` `VISION_[CTRL\|CHASSIS_CTRL\|GIMBAL_CTRL]_PARAM_SET` | vision / chassis / gimbal PID control params | `Vision.ctrl_param_set`, `chassis_ctrl_param_set`, `gimbal_ctrl_param_set` | **—** |

Enabling detection also arms the sim's `VisionEvent`, which then pushes `0x0a/0xa4` frames
(`command.cpp:203-205`). The `type` bitmask is the same field in all three codebases, so the
detection-class constants are interchangeable between the on-device SDK and the sim.

### 4.7 Sensors: sensor adapter and IR distance (TOF)

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `sensor_adaptor.get_adc(id, port)` | `0x3f/0xf0` `RM_GET_SENSOR_ADAPTER_DATA` | req `u8 port`; resp `u8 retcode, u8 port, u16 adc, u8 io, u32 time` | `SensorAdapter.get_sensor_adapter_data` | **S** (buggy, §8 item 17) |
| `sensor_adaptor.get_io(id, port)` | `0x3f/0xf0` (same) | same | same | **S** (buggy) |
| `sensor_adaptor.get_pulse_period(id, port)` | `0x3f/0xf0` (same) | same | same | **S** (buggy) |
| `sensor_adaptor.sub_adapter(freq)` | `0x48/0x03` uuid `pinboard` | — | — | **S** (`AdapterSubject`) |
| `sensor.sub_distance(freq)` | `0x48/0x03` uuid `tof` | — | `0x24/0x20` `PER_TOF_DATA_SET` + push `0x24/0x21` | **S** for the `48/03` subscription (`TofSubject`); **—** for gen-A's `24/20` and `24/21` |
| *(gen-A only)* | `0x24/0x20` `PER_TOF_DATA_SET` measure ctrl | TOF ranging on/off | `IrDistanceSensor.measure_ctrl` | **—** |
| *(gen-A only)* | `0x3f/0xf1`, `0x3f/0xf2` | set / get sensor-adapter params | `SensorAdapter.set_sensor_adapter_param`, `get_sensor_adapter_param` | **—** |

All three `get_*` calls take `id` in 1-8 and `port` in 1-2, but **only `port` goes in the
payload** — `id` selects the receiver host (`protocol.host2byte(22, id)`, `sensor.py:127`,
`:147`, `:167`). Eight boards, one opcode, distinguished only by the header packid. The
accessor names are `robot.sensor` (→ `DistanceSensor`) and `robot.sensor_adaptor`
(→ `SensorAdaptor`), `robot.py:1216-1221`.

Note the generational split: gen-A polls TOF on cmdset `0x24` (`PERCEPTION`), gen-B gets it
as a virtual-bus subject. The sim takes the gen-B route, and takes the TOF port list from
`--tof=<port>` on its `test` binary (`rmsim/src/test.cpp:74-75`).

### 4.8 Robotic arm, gripper, servos

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `robotic_arm.move(x,y)` / `moveto(x,y)` → `RoboticArmMoveAction` | `0x3f/0xb5` `RM_ROBOTIC_ARM_POSITION_TASK_SET` | `u8 action_id`, `u8 action_ctrl\|freq<<2`, `u8 id`, `u8 mode` (0 = relative, 1 = absolute), `u8 mask` (client always `0x3`), `int32 ×3 x/y/z` in **mm** — x = front, y = up, z always 0 | `RoboticArm.robotic_arm_move_ctrl` (task mode) | **S** |
| `robotic_arm.recenter()` | `0x3f/0xb5` with `x=y=0` | — | — | **S** |
| `robotic_arm.sub_position(freq)` | `0x48/0x03` uuid `arm` | — | — | **S** (`ArmSubject`) |
| push | `0x3f/0xb6` `RM_ROBOTIC_ARM_POSITION_TASK_PUSH` | action progress | `RoboticArm.robotic_arm_move_ctrl` (task mode) | **P** |
| *(gen-B class, never called)* | `0x33/0x13` `ROBOTIC_ARM_MOVE_CTRL` | the **non-task** branch of `robotic_arm_move_ctrl`: same payload minus `task_id`/`task_ctrl`. gen-A reaches it because that branch never assigns `cmd_set`, so the class default `0x33` survives (§8 item 10); gen-B declares `ProtoRoboticArmMove` for it but no API calls it | `RoboticArm.robotic_arm_move_ctrl` | **—** |
| *(gen-A only)* | `0x33/0x18` `ROBOTIC_ARM_MOVE_STOP` | `u8 id` | `RoboticArm.robotic_arm_stop` | **—** |
| `robotic_arm.get_position()` | `0x33/0x14` `ROBOTIC_ARM_POSITION_GET` | joint angles | `RoboticArm.get_robotic_arm_pos` | **S** |
| `gripper.open()/close()/pause(power)` | `0x33/0x11` `ROBOTIC_GRIPPER_CTRL_SET` | `u8 id`, `u8 control`, `u16 power` | `RoboticGripper.robotic_gripper_ctrl` | **S** |
| `gripper.sub_status(freq)` | `0x48/0x03` uuid `gripper` | — | — | **S** (`GripperSubject`) |
| *(gen-A only)* | `0x33/0x12` `ROBOTIC_GRIPPER_STATUS_GET` | `u8 id` | `RoboticGripper.get_robotic_gripper_status` | **—** |
| `servo.moveto(index, angle)` → `ServoSetAngleAction` | `0x3f/0xb7` `RM_SERVO_ANGLE_TASK_SET` | `u8 action_id`, `u8 action_ctrl\|freq<<2`, `u8 host2byte(25, id)`, `int32 value` | `Servo.set_servo_angle_task` | **S** |
| `servo.drive_speed(index, speed, mode)` | `0x33/0x17` `ROBOTIC_SERVO_DATA_SET` + `0x33/0x16` `ROBOTIC_SERVO_MODE_SET` | speed + mode | `Servo.set_servo_data`, `set_servo_mode` | **S** |
| `servo.pause(index)` | `0x33/0x17` | speed 0 | `Servo.set_servo_data` | **S** |
| `servo.get_angle(index)` | `0x33/0x15` `ROBOTIC_SERVO_ANGLE_GET` | — | `Servo.get_servo_angle` | **S** |
| `servo.sub_servo_info(freq)` | `0x48/0x03` uuid `servo` | — | — | **S** (`ServoSubject`) |
| push | `0x3f/0xb8` `RM_SERVO_ANGLE_TASK_PUSH` | action progress | `Servo.set_servo_angle_task` (task mode) | **P** |
| *(gen-A only, broken)* | `0x33/0xb7` | stop-servo-angle task — same opcode as `0x3f/0xb7` but the method never sets `cmd_set`, so it goes to the class default cmdset `0x33` (§8 item 9) | `Servo.set_servo_angle_task_stop` | **—** |

`ServoCtrlSet` is the one place the SDK encodes a **host byte inside a payload**:
`host2byte(25, id)` — module 25 is the servo board family (`README.md` §"DUML protocol",
host-ID list).

### 4.9 Armor and hit events

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `armor.set_hit_sensitivity(s)` | `0x3f/0x07` `RM_ARMOR_VOICE_PARAMS_SET` | 19 bytes: `u8 armor_mask` + 9 × `u16` voice params | `Armor.set_hit_sensitivity` | **S** |
| `armor.sub_hit_event(cb)` | `0x3f/0x02` `ArmorHitEventMsg` † (push) | `u8 armor_index<<4 \| hit_type`, `u16 mic_value`, `u16 mic_len` (`ProtoArmorHitEvent.unpack_req`) | `0x3f/0xa9` `hit_event_query` (poll) | **P** for `3f/02`, gated on `enable_armor_hits`; **—** for the `3f/a9` poll |
| `armor.sub_ir_event(cb)` | `0x3f/0x10` `IRHitEventMsg` † (push) | `u8 role_id<<4 \| skill_id`, `u8 recv_dev`, `u8 recv_ir_pin` | — | **P**, gated on `enable_ir_hits` |
| *(gen-A only)* | `0x3f/0xa9` | armor hit query + system time | `Armor.hit_event_query`, `SysTime.get_latest_sys_time` | **—** |

The sim only arms these events inside `add_subscriber_node()`, and only when the
`Commands` constructor was given `enable_armor_hits` / `enable_ir_hits`
(`command.cpp:120-129`). The `Commands` constructor defaults both to `false`
(`include/command.hpp:26`), so hit events are opt-in per build.

### 4.10 Chassis serial (USART passthrough)

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `uart.serial_param_set(...)` | `0x3f/0xc0` `RM_UART_CONFIG` | `buf[0] = stop_bit<<7 \| odd_even<<5 \| data_bit<<3 \| baud_rate`, `buf[1] = 0xff`, `u16 rx_size`, `u16 tx_size` | `Serial.set_serial_param` | **S** |
| `uart.serial_send_msg(type, data)` | `0x3f/0xc1` `RM_UART_MSG` | `u8 msg_type`, `u16 msg_len`, then raw bytes | `Serial.send_msg` | **S** |
| `uart.sub_serial_msg(cb)` / `serial_read_data()` | `0x3f/0xc1` inbound push | raw bytes | `Serial.recv_msg_register` (local callback, no packet) | **S** for the send direction (`ChassisSerialMsgSend`, `command.cpp:70`); the inbound struct exists (`event.hpp:212`) but its producer `UARTEvent` is commented out (`command.cpp:131`), so nothing is delivered — and gen-B's own receive path is unusable anyway (§8 item 6) |
| *(gen-A only)* | `0x3f/0xc2` `RM_UART_STATUS_PUSH` | UART status push | `Serial.status_msg_register` | **—** |

### 4.11 Robot-level: mode, identity, game

| SDK API (gen-B) | DUML | payload | gen-A | sim |
|---|---|---|---|---|
| `robot.set_robot_mode(FREE\|GIMBAL_LEAD\|CHASSIS_LEAD)` | `0x3f/0x46` `RM_SET_TANK_WORK_MODE` | `u8 mode` 0/1/2 | `Tank.set_work_mode` | **S** |
| `robot.get_robot_mode()` | `0x3f/0x47` `RM_GET_TANK_WORK_MODE` | — | `Tank.get_work_mode` | **S** |
| `robot.get_version()` | `0x00/0x4f` `GetProductVersion` † | req: 9 bytes, `u8 file_type=4`, 3 zero, 4 × `0xff`; resp: `u8 retcode`, then `u16 cc` + `u8 bb` + `u8 aa` @9 → `aa.bb.cccc` | — | **S** |
| `robot.get_sn()` | `0x00/0x51` `GetSn` † | req: `u8 type=1`; resp: `u8 retcode`, `u8 length`, pad, `length` bytes SN | — | **S** |
| `get_module(...)` / `Module.get_version` | `0x00/0x01` `GET_DEVICE_VERSION` | per-module firmware version | `Debug.test1` | **S** |
| `robot.initialize()` | `0x3f/0xd1` SDK mode on | `u8 enable` | `Tank.set_sdk_mode` | **S** |
| heartbeat | `0x3f/0xd5` | empty | — | **S** |
| `robot.reset()` | `0x48/0x02` + `0x48/0x01` + `0x3f/0x46(0)` + `0x0a/0xa3(0)` | — | — | **S** |
| *(gen-B class, never called)* | `0x3f/0xd6`, `0x3f/0xdb` (`ProtoGameMsgEvent`, `ProtoUwbModuleEvent`) | RoboMaster competition-system / UWB pushes. gen-A binds a callback for the first (`SDKModule.game_push_on`, `rm_module.py:1319-1322`) but sends nothing to ask for it, and has no constant at all for `0xdb` | — | **—** |
| *(gen-A only)* | `0x3f/0xa4`, `0x3f/0xab` | mobile-app custom message / app push | `Mobile.custom_msg_send`, `Mobile.sub_info` | **—** |
| *(gen-B class, never called)* | `0x03/0x14` `FC_SUB_SERVICE_REQ` | FC push subscription | `Chassis.sub_attitude_speed_position_info` | **—** |
| *(gen-A only)* | `0x03/0x15`, `0x03/0x16` | FC unsubscribe | `Chassis.unsub_all_info`, `unsub_attitude_speed_position_info` | **—** |
| *(gen-B only)* | `0x3f/0xe9`, `0x3f/0xea` | AI module init / events | — | **—** |

## 5. Full opcode cross-reference

Every opcode touched by any of the three codebases, sorted by cmdset. `opcode` is the
gen-A constant in `duml_cmdset.py` (with `DUSS_MB_CMD_` stripped) when a
`rm_module.py` method references it, otherwise the simulator struct name (marked †).
A row with neither — the three gen-B-only opcodes `3f/db`, `3f/e9`, `3f/ea` — shows
`—`. Sim column: **S** = request handler registered, **P** = push/event struct only,
**—** = absent.

gen-A attribution replays each method body: `msg_buff.init()` restores the class
default cmdset, and the opcode recorded is the `(cmd_set, cmd_id)` pair in effect at
each `send_*` call. That is what separates `33/13` (non-task branch, class default)
from `3f/b5` (task branch) in `RoboticArm.robotic_arm_move_ctrl`, and `33/b7` from
`3f/b7` in the two servo-task methods (§8 items 9 and 10). Cells marked
`(push reg)` come from `event_task['cmd_set']/['cmd_id']` — the **push** opcode the
SDK asks the event client to watch while a task runs; gen-A never sends those
opcodes, it only receives them. Cells marked `(push handler)` come from
`event_client.async_req_register(cmd_set << 8 | cmd_id, cb)`, gen-A's other receive
path: a callback bound to an inbound push opcode, with no packet sent. Those 15
registrations are the only place gen-A names telemetry such as `3f/29` attitude or
`24/21` TOF, so they belong in the matrix even though nothing is transmitted.

| cmdset/id | opcode | gen-A module method | gen-B `Proto*` | sim |
|---|---|---|---|---|
| `00/01` | `GET_DEVICE_VERSION` | `Debug.test1` | `ProtoGetVersion` | **S** `GetVersionRM` |
| `00/4f` | `GetProductVersion` † | — | `ProtoGetProductVersion` | **S** `GetProductVersion` |
| `00/51` | `GetSn` † | — | `ProtoGetSn` | **S** `GetSn` |
| `02/01` | `CAPTURE` | `Media.capture` | `ProtoTakePhoto` | **S** `TakePhoto` |
| `02/02` | `RECORD` | `Media.record` | — | — |
| `02/10` | `SET_WORKMODE` | `Media.set_camera_mode` | — | — |
| `02/20` | `SET_SCENE_MODE` | `Media.set_camera_ev` | — | — |
| `02/2c` | `SetWhiteBalance` † | — | `ProtoSetWhiteBalance` | **S** `SetWhiteBalance` |
| `02/34` | `SET_ZOOM_PARAM` | `Media.set_camera_zv` | `ProtoSetZoom` | **S** `SetZoom` |
| `02/35` | `GetZoom` † | — | `ProtoGetZoom` | **S** `GetZoom` |
| `03/14` | `FC_SUB_SERVICE_REQ` | `Chassis.sub_attitude_speed_position_info` | `ProtoFcSubInfoReq` | — |
| `03/15` | `FC_SUB_RESET_SERVICE_REQ` | `Chassis.unsub_all_info` | — | — |
| `03/16` | `FC_SUB_REMOVE_SERVICE_REQ` | `Chassis.unsub_attitude_speed_position_info` | — | — |
| `03/c1` | `FC_SUB_SERVICE_RSP` | `Chassis.sub_attitude_speed_position_info (push handler)` | — | — |
| `04/05` | `GIMBAL_PUSH_POSITION` | `Gimbal.sub_attitude_info (push handler)` | — | — |
| `04/0c` | `GIMBAL_EXT_CTRL_ACCEL` | `Gimbal.set_accel_ctrl` | `ProtoGimbalCtrlSpeed` | **S** `GimbalCtrlSpeed` |
| `04/0d` | `GIMBAL_SUSPEND_RESUME` | `Gimbal.set_suspend_resume` | `ProtoGimbalCtrl` | **S** `GimbalCtrl` |
| `04/1e` | `GIMBAL_DEGREE_INFO_SUBSCRIPTION` | `Gimbal.sub_attitude_info`, `Gimbal.unsub_attitude_info` | — | — |
| `04/4c` | `GIMBAL_SET_MODE` | `Gimbal.set_work_mode` | `ProtoGimbalSetWorkMode` | **S** `GimbalSetWorkMode` |
| `04/68` | `GIMBAL_ROTATE_EXP_CMD` | `Gimbal.set_compound_motion_ctrl` | — | — |
| `0a/a3` | `VISION_ENABLE_SDK_FUNC` | `Vision.vision_sdk_enable` | `ProtoVisionDetectEnable` | **S** `VisionDetectEnable` |
| `0a/a4` | `VISION_DETECTION_MSG_PUSH` | `Vision.recognition_event_register (push handler)` | `ProtoVisionDetectInfo` | **P** `VisionDetectInfo` |
| `0a/a5` | `VISION_GET_SDK_FUNC` | `Vision.vision_get_sdk_func` | `ProtoVisionDetectStatus` | **S** `VisionDetectStatus` |
| `0a/a8` | `VISION_CTRL_PARAM_SET` | `Vision.ctrl_param_set` | — | — |
| `0a/a9` | `VISION_CHASSIS_CTRL_PARAM_SET` | `Vision.chassis_ctrl_param_set` | — | — |
| `0a/aa` | `VISION_GIMBAL_CTRL_PARAM_SET` | `Vision.gimbal_ctrl_param_set` | — | — |
| `0a/ab` | `VISION_LINE_DETECTION_ATTR_SET` | `Vision.detection_attr_set` | `ProtoVisionSetColor` | **S** `VisionSetColor` |
| `24/20` | `PER_TOF_DATA_SET` | `IrDistanceSensor.measure_ctrl`, `IrDistanceSensor.sub_tof_data_info_push`, `IrDistanceSensor.unsub_tof_data_info_push` | — | — |
| `24/21` | `PER_TOF_DATA_PUSH` | `IrDistanceSensor.sub_tof_data_info_push (push handler)` | — | — |
| `33/11` | `ROBOTIC_GRIPPER_CTRL_SET` | `RoboticGripper.robotic_gripper_ctrl` | `ProtoGripperCtrl` | **S** `GripperCtrl` |
| `33/12` | `ROBOTIC_GRIPPER_STATUS_GET` | `RoboticGripper.get_robotic_gripper_status` | — | — |
| `33/13` | `ROBOTIC_ARM_MOVE_CTRL` | `RoboticArm.robotic_arm_move_ctrl` | `ProtoRoboticArmMove` | — |
| `33/14` | `ROBOTIC_ARM_POSITION_GET` | `RoboticArm.get_robotic_arm_pos` | `ProtoRoboticArmGetPostion` | **S** `RoboticArmGetPostion` |
| `33/15` | `ROBOTIC_SERVO_ANGLE_GET` | `Servo.get_servo_angle` | `ProtoServoGetAngle` | **S** `ServoGetAngle` |
| `33/16` | `ROBOTIC_SERVO_MODE_SET` | `Servo.set_servo_mode` | `ProtoServoModeSet` | **S** `ServoModeSet` |
| `33/17` | `ROBOTIC_SERVO_DATA_SET` | `Servo.set_servo_data` | `ProtoServoControl` | **S** `ServoControl` |
| `33/18` | `ROBOTIC_ARM_MOVE_STOP` | `RoboticArm.robotic_arm_stop` | — | — |
| `33/b7` | `RM_SERVO_ANGLE_TASK_SET` | `Servo.set_servo_angle_task_stop` | — | — |
| `3f/02` | `RM_HIT_EVENT` | `Armor.hit_event_register (push handler)` | `ProtoArmorHitEvent` | **P** `ArmorHitEventMsg` |
| `3f/07` | `RM_ARMOR_VOICE_PARAMS_SET` | `Armor.set_hit_sensitivity` | `ProtoSetArmorParam` | **S** `SetArmorParam` |
| `3f/10` | `RM_IR_EVENT` | `Armor.ir_event_register (push handler)` | `ProtoIrHitEvent` | **P** `IRHitEventMsg` |
| `3f/12` | `RM_MODULE_STATUS_PUSH` | `ModulesStatus.sub_module_status_info (push handler)` | — | — |
| `3f/19` | `RM_WORK_MODE_SET` | `Chassis.set_work_mode` | `ProtoChassisSetWorkMode` | **S** `ChassisSetWorkMode` |
| `3f/1a` | `RM_PLAY_SOUND` | `Media.play_sound` | — | — |
| `3f/20` | `RM_WHEEL_SPEED_SET` | `Chassis.set_wheel_speed` | `ProtoSetWheelSpeed` | **S** `SetWheelSpeed` |
| `3f/21` | `RM_SPEED_SET` | `Chassis.set_move_speed` | `ProtoChassisSpeedMode` | **S** `ChassisSpeedMode` |
| `3f/22` | `RM_FOLLOW_MODE_SET` | `Chassis.set_follow_speed` | — | — |
| `3f/24` | `RM_GROUND_MODE_SET` | `Chassis.set_ground_mode` | — | — |
| `3f/25` | `RM_POSITION_SET` | `Chassis.set_position_cmd`, `Chassis.set_position_cmd_stop` | `ProtoPositionMove` | **S** `PositionMove` |
| `3f/26` | `ChassisWheelSpeed` † | — | `ProtoChassisWheelSpeed` | **—** (`ChassisWheelSpeed` commented out) |
| `3f/28` | `RM_SPEED_MODE_SET` | `Chassis.set_stick_overlay` | `ProtoChassisStickOverlay` | — |
| `3f/29` | `RM_ATTITUDE_EVENT` | `Chassis.attitude_event_register (push handler)` | — | — |
| `3f/2a` | `RM_CHASSIS_POSITION_TASK_PUSH` | `Chassis.set_position_cmd (push reg)` | `ProtoPositionPush` | **P** `PositionPush` |
| `3f/2b` | `RM_SET_CHASSIS_PWM_FREQ` | `Chassis.set_pwm_freq` | `ProtoChassisPwmFreq` | **S** `ChassisPwmFreq` |
| `3f/33` | `RM_SYSTEM_LED_SET` | `Led._send_led_cmd`, `Led.set_gun_led` | `ProtoSetSystemLed` | **S** `SetSystemLed` |
| `3f/3c` | `RM_SET_CHASSIS_PWM_VALUE` | `Chassis.set_pwm_value` | `ProtoChassisPwmPercent` | **S** `ChassisPwmPercent` |
| `3f/46` | `RM_SET_TANK_WORK_MODE` | `Tank.set_work_mode` | `ProtoSetRobotMode` | **S** `SetRobotMode` |
| `3f/47` | `RM_GET_TANK_WORK_MODE` | `Tank.get_work_mode` | `ProtoGetRobotMode` | **S** `GetRobotMode` |
| `3f/51` | `RM_SHOOT_CMD` | `Gun.set_cmd_fire` | `ProtoBlasterFire` | **S** `BlasterFire` |
| `3f/55` | `RM_GUN_LED_SET` | `Gun.set_led` | `ProtoBlasterSetLed` | **S** `BlasterSetLed` |
| `3f/57` | `RM_GET_SIGHT_BEAD_POSITION` | `Media.get_sight_bead_position` | — | — |
| `3f/a4` | `RM_SCRIPT_CUSTOM_INFO_PUSH` | `Mobile.custom_msg_send` | — | — |
| `3f/a9` | `RM_SCRIPT_LOCAL_SUB_SERVICE` | `Armor.hit_event_query`, `SysTime.get_latest_sys_time` | — | — |
| `3f/ab` | `RM_SUB_MOBILE_INFO` | `Mobile.sub_info`, `Mobile.unsub_all_info` | — | — |
| `3f/ac` | `RM_MOBILE_INFO_PUSH` | `Mobile.sub_info (push handler)` | — | — |
| `3f/b0` | `RM_GIMBAL_DEGREE_SET` | `Gimbal.set_degree_ctrl`, `Gimbal.set_degree_ctrl_stop` | `ProtoGimbalRotate` | **S** `GimbalRotate` |
| `3f/b1` | `RM_GIMBAL_POSITION_TASK_PUSH` | `Gimbal.return_middle (push reg)`, `Gimbal.set_degree_ctrl (push reg)` | `ProtoGimbalActionPush` | **P** `GimbalActionPush` |
| `3f/b2` | `RM_GIMBAL_RESET_POSITION_SET` | `Gimbal.return_middle`, `Gimbal.return_middle_stop` | `ProtoGimbalRecenter` | **S** `GimbalRecenter` |
| `3f/b3` | `RM_PLAY_SOUND_TASK` | `Media.play_sound_task`, `Media.play_sound_task_stop` | `ProtoPlaySound` | **S** `PlaySound` |
| `3f/b4` | `RM_PLAY_SOUND_TASK_PUSH` | `Media.play_sound_task (push reg)` | `ProtoSoundPush` | **P** `PlaySoundPush` |
| `3f/b5` | `RM_ROBOTIC_ARM_POSITION_TASK_SET` | `RoboticArm.robotic_arm_move_ctrl` | `ProtoRoboticArmMoveCtrl` | **S** `RoboticArmMoveCtrl` |
| `3f/b6` | `RM_ROBOTIC_ARM_POSITION_TASK_PUSH` | `RoboticArm.robotic_arm_move_ctrl (push reg)` | `ProtoRoboticArmMovePush` | **P** `RoboticArmMovePush` |
| `3f/b7` | `RM_SERVO_ANGLE_TASK_SET` | `Servo.set_servo_angle_task` | `ProtoServoCtrlSet` | **S** `ServoCtrlSet` |
| `3f/b8` | `RM_SERVO_ANGLE_TASK_PUSH` | `Servo.set_servo_angle_task (push reg)` | `ProtoServoCtrlPush` | **P** `ServoCtrlPush` |
| `3f/c0` | `RM_UART_CONFIG` | `Serial.set_serial_param` | `ProtoChassisSerialSet` | **S** `ChassisSerialSet` |
| `3f/c1` | `RM_UART_MSG` | `Serial.recv_msg_register (push handler)`, `Serial.send_msg` | `ProtoChassisSerialMsgSend` | **S** `ChassisSerialMsgSend` |
| `3f/c2` | `RM_UART_STATUS_PUSH` | `Serial.status_msg_register (push handler)` | — | — |
| `3f/d1` | `RM_SDK_MODE_SET` | `Tank.set_sdk_mode` | `ProtoSetSdkMode` | **S** `SetSdkMode` |
| `3f/d2` | `RM_STREAM_CTRL` | `SDKModule.audio_off`, `SDKModule.audio_on`, `SDKModule.sdk_off`, `SDKModule.sdk_on`, `SDKModule.stream_off`, `SDKModule.stream_on` | `ProtoStreamCtrl` | **S** `StreamCtrl` |
| `3f/d4` | `SetSdkConnection` † | — | `ProtoSetSdkConnection` | **S** `SetSdkConnection` |
| `3f/d5` | `SdkHeartBeat` † | — | `ProtoSdkHeartBeat` | **S** `SdkHeartBeat` |
| `3f/d6` | `RM_YOUTH_COMPETITION_DATA_PUSH` | `SDKModule.game_push_on (push handler)` | `ProtoGameMsgEvent` | — |
| `3f/db` | — | — | `ProtoUwbModuleEvent` | — |
| `3f/e3` | `RM_MEDIA_SOUND_RECOGNIZE_SET` | `Media.enable_sound_recognition` | — | — |
| `3f/e4` | `RM_MEDIA_SOUND_RECOGNIZE_PUSH` | `Media.recognition_push_register (push handler)` | — | — |
| `3f/e5` | `RM_MEDIA_CAMERA_BRIGHTNESS_GET` | `Media.get_camera_brightness` | — | — |
| `3f/e9` | — | — | `ProtoRoboticAiInit` | — |
| `3f/ea` | — | — | `ProtoAiModuleEvent` | — |
| `3f/f0` | `RM_GET_SENSOR_ADAPTER_DATA` | `SensorAdapter.get_sensor_adapter_data` | `ProtoSensorGetData` | **S** `SensorGetData` |
| `3f/f1` | `RM_SET_SENSOR_ADAPTER_PARAM` | `SensorAdapter.set_sensor_adapter_param` | — | — |
| `3f/f2` | `RM_GET_SENSOR_ADAPTER_PARAM` | `SensorAdapter.get_sensor_adapter_param` | — | — |
| `3f/f3` | `RM_PUSH_SENSOR_ADAPTER_IO_EVENT` | `SensorAdapter.pulse_event_register (push handler)` | — | — |
| `48/01` | `VBUS_ADD_NODE` | `Tank.set_sub_node` | `ProtoSubscribeAddNode` | **S** `SubscribeAddNode` |
| `48/02` | `VBUS_NODE_RESET` | `Tank.del_sub_node` | `ProtoSubNodeReset` | **S** `SubNodeReset` |
| `48/03` | `VBUS_ADD_MSG` | `Tank.add_gimbal_and_chassis_sub_msg` | `ProtoAddSubMsg` | **S** `AddSubMsg` |
| `48/04` | `VBUS_DEL_MSG` | `Tank.del_gimbal_and_chassis_sub_msg` | `ProtoDelMsg` | **S** `DelMsg` |
| `48/08` | `VBUS_DATA_ANALYSIS` | `Tank.add_gimbal_and_chassis_sub_msg (push handler)` | `ProtoPushPeriodMsg` | **P** `PushPeriodMsg` |

---

## 6. Coverage gaps

### 6.1 gen-A opcodes the simulator does not implement at all

These are reachable from the on-device SDK but invisible to `robomaster_sim`, so a
gen-A-based tool cannot be validated against the sim:

| cmdset/id | gen-A constant | gen-A method |
|---|---|---|
| `02/02` | `RECORD` | `Media.record` |
| `02/10` | `SET_WORKMODE` | `Media.set_camera_mode` |
| `02/20` | `SET_SCENE_MODE` | `Media.set_camera_ev` |
| `03/14`, `03/15`, `03/16` | `FC_SUB_SERVICE_REQ`, `FC_SUB_RESET_SERVICE_REQ`, `FC_SUB_REMOVE_SERVICE_REQ` | `Chassis.sub_attitude_speed_position_info`, `unsub_all_info`, `unsub_attitude_speed_position_info` |
| `03/c1` | `FC_SUB_SERVICE_RSP` | `Chassis.sub_attitude_speed_position_info` — the push those three subscribe to |
| `04/05` | `GIMBAL_PUSH_POSITION` | `Gimbal.sub_attitude_info` — push |
| `04/1e` | `GIMBAL_DEGREE_INFO_SUBSCRIPTION` | `Gimbal.sub_attitude_info`, `unsub_attitude_info` |
| `04/68` | `GIMBAL_ROTATE_EXP_CMD` | `Gimbal.set_compound_motion_ctrl` |
| `0a/a8`, `0a/a9`, `0a/aa` | `VISION_CTRL_PARAM_SET`, `VISION_CHASSIS_CTRL_PARAM_SET`, `VISION_GIMBAL_CTRL_PARAM_SET` | `Vision.ctrl_param_set`, `chassis_ctrl_param_set`, `gimbal_ctrl_param_set` |
| `24/20` | `PER_TOF_DATA_SET` | `IrDistanceSensor.measure_ctrl` |
| `24/21` | `PER_TOF_DATA_PUSH` | `IrDistanceSensor.sub_tof_data_info_push` — push |
| `33/12` | `ROBOTIC_GRIPPER_STATUS_GET` | `RoboticGripper.get_robotic_gripper_status` |
| `33/13` | `ROBOTIC_ARM_MOVE_CTRL` | `RoboticArm.robotic_arm_move_ctrl` (non-task branch, see §8 item 10) |
| `33/18` | `ROBOTIC_ARM_MOVE_STOP` | `RoboticArm.robotic_arm_stop` |
| `33/b7` | `RM_SERVO_ANGLE_TASK_SET` | `Servo.set_servo_angle_task_stop` — same constant as `3f/b7`, wrong cmdset, see §8 item 9 |
| `3f/12` | `RM_MODULE_STATUS_PUSH` | `ModulesStatus.sub_module_status_info` — push |
| `3f/1a` | `RM_PLAY_SOUND` | `Media.play_sound` (non-task variant) |
| `3f/22` | `RM_FOLLOW_MODE_SET` | `Chassis.set_follow_speed` |
| `3f/24` | `RM_GROUND_MODE_SET` | `Chassis.set_ground_mode` |
| `3f/28` | `RM_SPEED_MODE_SET` | `Chassis.set_stick_overlay` — gen-B has `ProtoChassisStickOverlay`, the sim has neither |
| `3f/29` | `RM_ATTITUDE_EVENT` | `Chassis.attitude_event_register` — push |
| `3f/57` | `RM_GET_SIGHT_BEAD_POSITION` | `Media.get_sight_bead_position` |
| `3f/a4` | `RM_SCRIPT_CUSTOM_INFO_PUSH` | `Mobile.custom_msg_send` |
| `3f/a9` | `RM_SCRIPT_LOCAL_SUB_SERVICE` | `Armor.hit_event_query`, `SysTime.get_latest_sys_time` |
| `3f/ab` | `RM_SUB_MOBILE_INFO` | `Mobile.sub_info`, `Mobile.unsub_all_info` |
| `3f/ac` | `RM_MOBILE_INFO_PUSH` | `Mobile.sub_info` — push |
| `3f/c2` | `RM_UART_STATUS_PUSH` | `Serial.status_msg_register` — push |
| `3f/d6` | `RM_YOUTH_COMPETITION_DATA_PUSH` | `SDKModule.game_push_on` — push |
| `3f/e3` | `RM_MEDIA_SOUND_RECOGNIZE_SET` | `Media.enable_sound_recognition` |
| `3f/e4` | `RM_MEDIA_SOUND_RECOGNIZE_PUSH` | `Media.recognition_push_register` — push |
| `3f/e5` | `RM_MEDIA_CAMERA_BRIGHTNESS_GET` | `Media.get_camera_brightness` |
| `3f/f1`, `3f/f2` | `RM_SET_SENSOR_ADAPTER_PARAM`, `RM_GET_SENSOR_ADAPTER_PARAM` | `SensorAdapter.set_sensor_adapter_param`, `get_sensor_adapter_param` |
| `3f/f3` | `RM_PUSH_SENSOR_ADAPTER_IO_EVENT` | `SensorAdapter.pulse_event_register` — push |

Ten of these are **receive-only**: the gen-A method just calls
`event_client.async_req_register(cmd_set << 8 | cmd_id, cb)` and never sends anything, so
the sim has neither a request to answer nor a producer for the push. They are the gen-A
equivalents of the gen-B virtual-bus subjects in §3, and they are the reason gen-A telemetry
still works on a robot that was never asked for it.

Two near-misses to watch for when regenerating this list. `3f/25` looks like a task-mode
command the sim lacks, but it is **not** a gap: `RM_POSITION_SET` = gen-B `ProtoPositionMove`
= sim `PositionMove`, all three agree. And `04/1e` is a genuine gap that a regex written as
`0x[0-9a-f]+` mis-keys as `04/00`, because its constant is spelled `0X1E` — see §8 item 13.

### 6.2 gen-B `Proto*` classes that are defined but never used

Eleven `Proto*` classes in `protocol.py` are unreachable from the gen-B public API —
verified by counting every reference to each class name across `rmsdk/src/robomaster/*.py`:

| `Proto*` | opcode | why it is dead |
|---|---|---|
| `ProtoSetWhiteBalance` | `02/2c` | no `camera`/`media` method mentions it |
| `ProtoGetZoom` | `02/35` | same |
| `ProtoSetZoom` | `02/34` | only `EPCamera._set_zoom` (`camera.py:472`) — and that private method is itself never called |
| `ProtoChassisSetWorkMode` | `3f/19` | only `Chassis._set_mode` (`chassis.py:344`), never called |
| `ProtoChassisGetWorkMode` | — | only `Chassis._get_mode` (`chassis.py:348`), never called — and **the class does not exist in `protocol.py`**, so that method would raise `AttributeError` if anything called it |
| `ProtoGimbalSetWorkMode` | `04/4c` | only `Gimbal._set_work_mode` (`gimbal.py:229`), never called |
| `ProtoRoboticArmMove` | `33/13` | gen-B drives the arm only through `ProtoRoboticArmMoveCtrl` (`3f/b5`) |
| `ProtoRoboticArmGetPostion` | `33/14` | sic, DJI's spelling; no `robotic_arm` method uses it |
| `ProtoChassisWheelSpeed` | `3f/26` | the sim has the matching handler commented out too (`command.cpp:90`) |
| `ProtoFcSubInfoReq` | `03/14` | its only other "references" are its own log strings (`protocol.py:602`, `:610`) |
| `ProtoGameMsgEvent`, `ProtoUwbModuleEvent` | `3f/d6`, `3f/db` | event classes, never registered with a handler |

Consequence for the sim: its handlers for `SetWhiteBalance`, `GetZoom`, `SetZoom`,
`ChassisSetWorkMode`, `GimbalSetWorkMode` and `RoboticArmGetPostion` can only be reached
from third-party code. The sim says as much itself — `// Currently not used by the
robomaster Python library` at `command.cpp:82` — but that comment covers
`register_message<TakePhoto>()` as well (`command.cpp:86`), and gen-B's
`camera.take_photo()` does send `02/01`, so it is stale.

The same scan finds dead subscription helpers: `Chassis._sub_sbus` / `_unsub_sbus`
(`chassis.py:696`, `:714`) and `Robot._sub_drone_all_status` / `_unsub_drone_all_status`
(`robot.py:1065`, `:1079`). The `sbus` subject is real on both sides (uuid
`0x0002000988223568`, `SbusSubject` registered at `command.cpp:100`) but gen-B never
exposes it publicly; the `tello_*` helpers are Tello-drone leftovers.

### 6.3 gen-B features with no sim support

`chassis.stick_overlay`, `robot.play_audio` (FTP), audio streaming (`STREAM_CTRL ctrl=3`),
`ai_module` (`3f/e9`/`3f/ea`), competition-system and UWB events, the `gimbal_base` /
`stick` / `move_mode` subjects, and inbound chassis-serial data (`UARTEvent` commented out
at `command.cpp:130-131`).

---

## 7. Simulator implementation notes

Ports (VERIFIED in `rmsim/src/robomaster.cpp:35-36`, `src/discovery.cpp:25-26`,
`src/streamer.cpp:7`):

| Port | Proto | Role |
|---|---|---|
| 20020 | UDP | DUML command server (`Commands`) |
| 30030 | UDP | connection / proxy server (`Connection`, `Server`), answers `0x3f/0xd4` |
| 39393 | UDP | discovery sender's bind port |
| 40927 | UDP broadcast | SN advertisement, consumed by `scan_robot_ip(sn=…)` |
| 45678 | UDP broadcast | encrypted `STAConnInfo` blob, consumed by `ConnectionHelper.wait_for_connection` |
| 40921 | TCP by default | H.264 video stream, pointed at the command sender's address. `create_video_streamer(..., bool udp = false)` (`include/streamer.hpp:19-22`, `src/streamer.cpp:36-42`) and `udp_video_stream = false` (`include/robomaster.hpp:21`), so the default is a TCP acceptor bound at `src/streamer.cpp:88-90` (`PORT`, `:6`) with a single one-shot `async_accept` (`:100-108`). In UDP mode the streamer binds **local 11111** (`UDP_PORT`, `:7`; ctor `:112-121`) and sends *to* `client:40921` (`:127-130`) — the client must listen, not connect. |
| 40922 | TCP | audio — **the SDK expects it, the sim never opens it** |

Behaviour worth remembering when using the sim as a test bed:

* **The command channel is UDP-only.** `Server` holds a `boost::asio::ip::udp::socket`
  (`include/server.hpp:70`, constructed UDP at `src/server.cpp:16-21`) and both `Commands`
  (20020) and `Connection` (30030) derive from it (`include/command.hpp:23`,
  `include/connection.hpp:10`). `proto_type='tcp'` can therefore never attach to the sim, so
  a client that passes here has never exercised gen-B's TCP branch (`conn.py:153-168`).
* **The sim never checks the payload CRC.** `decode_request` verifies SOF and the header
  crc8 over bytes 0-2 only (`src/protocol.cpp:133-161`); crc16 is computed on encode but not
  validated on decode. A frame with a garbage crc16 still actuates the simulated robot, so
  the sim cannot be used to test a CRC implementation.
* **`connected` becomes true only via `0x48/0x01`.** `SubscribeAddNode::answer`
  (`include/command_messages.hpp:682-685`) calls `Commands::add_subscriber_node`
  (`src/command.cpp:113-135`), which clears publishers, calls `update_client_endpoint()`
  (`include/server.hpp:43-45`, copies the current sender endpoint into `client_endpoint_`)
  and sets `connected = true`. Every push is sent to that pinned endpoint, so a client that
  changes its source port between the subscription and the pushes stops seeing telemetry.
  `MAX_HEARTBEAT_DELAY = 3.0` (`src/command.cpp:18`, checked at `:194`) then `unconnect()`s a
  silent client.
* **Telemetry pushes are cheap and stateless.** `Topic::start()` sets `deadline = 0.0f`
  (`src/topic.cpp:18-24`), so the first push goes out on the next `do_step` rather than one
  period later, and `do_step` then runs
  `while (deadline <= 0) { deadline += 1.0f/request.sub_freq; publish(); }` (`:6-16`) — a
  catch-up burst after any stall, and a topic that never publishes at all if `sub_freq` is 0. Teardown is implicit on both sides: `0x3f/0xd1 = 0` runs
  `set_enable_sdk(false)`, which calls `publishers.clear()` (`src/command.cpp:147-158`), and so
  does `unconnect()` (`:207-216`), while `0x48/0x04` erases one entry (`:173-176`). Each push
  re-echoes the request's `sub_mode` and `msg_id`
  (`include/subscriber_messages.hpp:111-112`) and inherits the request's `seq_id` from
  `ResponseT(request)` (`include/protocol.hpp:36-42`), so all pushes of one subscription share a
  sequence number and `msg_id` is the only field naming the subject (§8 item 27).
* **Frame convention flips.** The sim's internal model is ROS-style (CCW positive); the
  DUML subjects are CW-positive. `command_subjects.hpp:34-45` implements
  `Twist2D → {x, -y, 0}`, `Pose2D → {x, -y, 0}`, `Attitude → {-yaw, -pitch, roll}` (degrees
  out). The angular component of twist/pose is hard-coded to 0 — matching the real
  firmware, per the comment there.
* **Wheel sign flip** on `0x3f/0x20` (§4.1).
* **Actions are simulated as timed ramps**, not physics: `MoveAction`, `MoveArmAction`,
  `PlaySoundAction`, `MoveServoAction`, `MoveGimbalAction` (`include/robot/action.hpp:76-150`)
  each count down a `remaining_duration` (`src/robot/action.cpp:84`) and the matching
  `*_PUSH` opcode carries it, which is what makes `wait_for_completed()` return. Both
  `Commands::add_subscriber_node` (`src/command.cpp:116`) and `Commands::unconnect`
  (`src/command.cpp:210`) call `robot->stop_actions()`, so a new client subscription or a
  disconnect cancels whatever was moving.
* **Robot mode enum** matches the SDK exactly: `Robot::Mode { FREE = 0, GIMBAL_LEAD = 1,
  CHASSIS_LEAD = 2 }` (`include/robot/robot.hpp:39`).
* **Hardware is opt-in per robot instance**: `Robot(has_arm, has_gripper, has_servo,
  has_gimbal, has_camera, has_tof)`, but the gating lives in the physics step rather
  than in the command handler: `GripperCtrl::answer` sets the target and returns `true`
  unconditionally (`command_messages.hpp:740-745`) and `Robot::step()` then skips the
  actuation (`src/robot/robot.cpp:218`), so a sim built without a gripper still **ACKs**
  `0x33/0x11` and simply never moves anything — an ACK is not evidence the hardware is there.
* **Hit events are opt-in per server**: `Commands(..., enable_armor_hits = false,
  enable_ir_hits = false)` (`include/command.hpp:26`).
* The sim's own examples (`rmsim/examples/`) drive the **gen-B** API with
  `conn_type="sta"`, and all nine client examples (`camera`, `chassis`, `client`,
  `discover`, `led`, `move`, `showoff_ep`, `showoff_s1`, `tof`) import `patch_ftp` first.
  That module monkey-patches `robomaster.conn.FtpConnection` with a variant whose
  `connect()` swallows the failure (`examples/patch_ftp.py:44`), because gen-B's
  `Client.initialize()` always tries FTP to port 21 and the sim serves none. `connect.py`
  is the exception: it only exercises `ConnectionHelper.wait_for_connection`, so it needs
  no patch.

---

## 8. Oddities and dead code found

1. **`Chassis.set_data_mode` is broken in the on-device SDK.** `rm_module.py:241-247` sets
   `cmd_id = duml_cmdset.DUSS_MB_CMD_RM_MODE_SET`, but that constant does not exist in
   `duml_cmdset.py` (0 matches). Calling it raises `AttributeError`. Treat it as dead code,
   not as an unknown opcode.
2. **`0x3f/0x26` is dead on both sides.** The sim defines `ChassisWheelSpeed` but its
   `register_message<>` is commented out (`command.cpp:90`), and gen-B's
   `ProtoChassisWheelSpeed` is never referenced.
3. **Two opcodes for one feature.** gen-A plays sounds via `0x3f/0x1a` (immediate) *and*
   `0x3f/0xb3` (task-based); gen-B and the sim only know `0x3f/0xb3`.
4. **One opcode, two unrelated uses in gen-A.** `0x3f/0xa9` is both
   `Armor.hit_event_query` and `SysTime.get_latest_sys_time`;
   `RoboticArm.robotic_arm_move_ctrl` picks `0x33/0x13` or `0x3f/0xb5` depending on a
   branch in the same method (item 10).
5. **Copy-paste bug in the sim's logging**: `PlaySound::Request::operator<<` prints the
   label `SetSystemLed::Request` (`command_messages.hpp:317`). Cosmetic, but it makes the
   sim's debug log misleading around `0x3f/0xb3`.
6. **gen-B's chassis-serial receive path is live but unusable.** `Uart` is the one module
   that bypasses the virtual bus: `Robot._scan_modules` calls `_uart.start()`
   (`rmsdk/src/robomaster/robot.py:1259-1260`), which registers a raw message handler and
   starts a dispatcher thread (`uart.py:47-50`). `Dispatcher.dispatch` hands *every* inbound
   packet to every handler (`event.py:42-45`), and `Uart._msg_recv` keeps only
   `cmdset == 0x3f and cmdid == 0xc1` (`uart.py:60-64`); `_dispatch_task` then decodes
   `msg._buf[1] == 1`, `len = buf[2]<<8 | buf[3]`, payload `buf[4:]` and fires the callback
   (`:66-83`, `:85-88`, `:99`). Two things break it: `sub_serial_msg(callback, *args)` reads
   `args[0]` and `args[1]` as extra positional and keyword arguments
   (`:90-93`), so the documented one-argument call raises `IndexError` before anything can be
   delivered, and `serial_read_data(msg_len)` is a bare `pass` (`:102-103`). The sim never
   feeds that path anyway — its `UARTEvent` producer is commented out
   (`rmsim/src/command.cpp:131`) — while the send direction, `uart.serial_send_msg`
   (`uart.py:133-158` → `ProtoChassisSerialMsgSend`), works normally.
7. **The version string is not a discriminator.** GitHub master's
   `src/robomaster/version.py` still reports `0.1.1.68`. Tell the generations apart by the
   presence of `dds.py` / `protocol.py` (gen-B) versus `rm_module.py` / `rm_ctrl.py`
   (gen-A).
8. **Port 20020 vs 20212 — closed.** `README.md` used to record **20212** as "RoboMaster
   SDK TCP (not listening)" with no provenance; a `connect()` sweep on fw 00.06.0521 shows
   20212 **closed** and the row has been removed. More importantly **20020 and 30030 are
   also closed**, because `dji.json` contains no route item for either — the network SDK
   server is absent from this build's config, not merely unstarted
   (`16_route_table.md` §16.3–16.4). Both gen-B (`ROBOT_DEVICE_PORT`) and the sim use
   20020, so a stock-firmware client must join the on-device bus instead
   (`13_wire_driver_guide.md` §2.1).
9. **`Servo.set_servo_angle_task_stop` sends the wrong cmdset.** It assigns
   `cmd_id = DUSS_MB_CMD_RM_SERVO_ANGLE_TASK_SET` but never assigns `cmd_set`, so the
   class default `0x33` (`DUSS_MB_CMDSET_ROBOTIC_ARM`, set in `Servo.__init__`
   `rm_module.py:1479`) survives and the packet goes out as
   `0x33/0xb7` instead of `0x3f/0xb7` used by `set_servo_angle_task`. Same constant, two
   cmdsets — a bug, not a distinct opcode. The method is also unconditionally broken: it
   takes no `id` parameter yet evaluates `self.id_to_host_id[id]`, where `id` resolves to
   the Python builtin, so it raises `KeyError` before it can send anything
   (`rm_module.py:1522-1534`).
10. **`RoboticArm.robotic_arm_move_ctrl` does the same thing on its non-task branch.**
    The `cmd_id = ROBOTIC_ARM_MOVE_CTRL` assignment sits before the `if cmd_type == TASK:`
    split, and only the TASK branch sets `cmd_set = DUSS_MB_CMDSET_RM`. So the `NO_TASK`
    call sends `0x33/0x13` while the `TASK` call sends `0x3f/0xb5` — the only method in
    `rm_module.py` that reaches two different opcodes.
11. **`msg_buff.init()` resets `cmd_set` but not `cmd_id`.** `duss_event_msg.py:73-80`
    restores `default_cmdset`, `cmd_type`, `receiver` and `module_id`, and clears the data
    buffer, but leaves `cmd_id` at whatever the last packet used. Any method that forgets
    to set `cmd_id` would silently re-send the previous opcode. No method in
    `rm_module.py` currently does this, but it is why the §5 extractor snapshots
    `(cmd_set, cmd_id)` at each `send_*` call rather than pairing assignments by line order.
12. **Sixteen gen-A sends do not go through `send_sync`.** `event_client.send_msg()` carries
    five fire-and-forget setters (`Chassis.set_move_speed` `rm_module.py:148`,
    `Chassis.set_follow_speed:196`, `Gimbal.set_accel_ctrl:479`,
    `Armor.set_hit_sensitivity:790`, `Mobile.custom_msg_send:1121`), `send_task_stop()` the
    five `*_stop` methods (`:269`, `:556`, `:571`, `:1069`, `:1533`), and `send_task_async()`
    the six task starts (`Chassis.set_position_cmd:233`, `Gimbal.return_middle:419`,
    `Gimbal.set_degree_ctrl:453`, `Media.play_sound_task:1045`,
    `Servo.set_servo_angle_task:1519`, `RoboticArm.robotic_arm_move_ctrl:1597`). The other 73
    sends are `send_sync`. An extractor that greps only `send_sync` loses 16 of the 89 send
    sites — every task-mode command among them.
13. **Two capital-`X` hex literals in `duml_cmdset.py`.**
    `DUSS_MB_CMD_RM_POSITION_SET = 0X25` (line 84) and
    `DUSS_MB_CMD_GIMBAL_DEGREE_INFO_SUBSCRIPTION = 0X1E` (line 567). Valid Python, but a
    regex written as `0x[0-9a-f]+` silently skips them and yields bogus `cmdset/00` keys —
    that is how `3f/00` and `04/00` first appeared in these tables. Use `0[xX]`.
14. **gen-B cannot cancel a running action.** gen-A has five `*_stop` methods that re-send
    the task opcode with `task_ctrl = TASK_CTRL_STOP` through `event_client.send_task_stop()`;
    gen-B has no cancel on the wire at all. Its `Action._abort()`
    (`rmsdk/src/robomaster/action.py:200-202`) sends nothing either — it only flips the local
    state to `ACTION_ABORTED` and releases the wait event — and `_abort` is **never called
    from anywhere in the package** (`_is_aborting`, `:124`, is dead for the same reason), so
    even the local transition never happens. A fake-robot implementation therefore only has
    to handle the stop variant for gen-A clients.
15. **gen-B refuses to overlap actions on the same target.**
    `ActionDispatcher.send_action` (`action.py:344-374`) walks `self._in_progress` and raises
    `Exception("Robot is already performing N action(s)")` when the new action's `target`
    matches an in-progress one (`action.py:349-358`), before putting anything on the wire.
    gen-A has no such guard — it just overwrites `self.task_id`. Anything that drives two
    modules at once through gen-B must wait.
16. **`Chassis._get_mode` names a class that does not exist.** `chassis.py:348-350` builds
    `protocol.ProtoChassisGetWorkMode()`, but `protocol.py` defines no such class, so the call
    would raise `AttributeError`. It is unreachable today because nothing calls `_get_mode` —
    it is one of eight never-invoked private wrappers gen-B carries
    (`Chassis._set_mode`/`_get_mode`, `Gimbal._set_work_mode`, `EPCamera._set_zoom`,
    `Chassis._sub_sbus`/`_unsub_sbus`, `Robot._sub_drone_all_status`/`_unsub_drone_all_status`),
    which is also why the sim's handlers for `3f/19`, `04/4c`, `02/34` and `02/2c` sit unused.
    See §6.2.
17. **The sim's `0x3f/0xf0` response is one byte short of what the SDK reads.**
    `SensorGetData::Response::encode` (`rmsim/include/command_messages.hpp:1085-1092`) does
    `buffer[1] = port;` and then `write<uint16_t>(buffer, 1, adc);` — the second call
    overwrites byte 1, so the wire payload is `retcode, adc_lo, adc_hi, io, time[0..3]` with
    **no `port` byte**, while gen-B's `ProtoSensorGetData.unpack_resp` (`protocol.py:1951-1954`)
    reads `retcode, port, adc(u16 @2), io(u8 @4), time(u32 @5)`. Against the sim the SDK
    therefore reports `get_adc() == 2` instead of the sim's `548`, `get_io() == 159` instead of
    `0`, and `get_pulse_period() == 3100` instead of `793503` (values from `answer()`,
    `command_messages.hpp:1097-1104`). Every other sim response checked follows the
    `retcode`-at-0 convention correctly (`VisionDetectStatus` `:970-973`, `GetVersionRM`
    `:67-72` where `aa` doubles as the retcode, the angle getter `:1207-1211`), so this is an
    isolated bug — but it is exactly the kind of thing a fake-robot implementation would copy.
18. **`VIDEO_STREAMER_ALLOW_TCP` is a dead macro.** Defined as `false` at
    `rmsim/src/streamer.cpp:8` and never referenced anywhere else in the repo, so it gates
    nothing — the TCP/UDP choice is made solely by the `udp` argument of
    `create_video_streamer` (`src/streamer.cpp:36-42`). Reading it as "the sim disables TCP
    video" is a misreading.
19. **The sim's action-cancel branch replies with an uninitialised byte.**
    `PositionMove::answer` (`include/command_messages.hpp:409-429`) sets `response.accept`
    only in the `action_ctrl == 0` branch; the cancel branch (`:425-428`) logs "Cancel action
    not implemented yet" and returns `true`, so `Response::encode`'s `{0, accept}` emits an
    indeterminate second byte. A driver must not read meaning into the `accept` byte of a
    cancel reply.
20. **gen-B discovery mutates a config global, so port choice is order-dependent.**
    `scan_robot_ip`'s no-SN branch (`conn.py:98`) and `ConnectionHelper.wait_for_connection`
    (`conn.py:448`) both execute `config.ROBOT_BROADCAST_PORT = 45678`, permanently changing
    the module-level default that was `40927` (`config.py:152`). Anything that binds that
    constant afterwards — `scan_robot_ip`'s SN branch at `conn.py:84`, `scan_robot_ip_list`
    at `conn.py:120` — listens on 45678 instead. The comment says "for compatibility with
    previous versions". The sim does send the SN on 40927 and the encrypted `STAConnInfo` on
    45678 (`rmsim/src/discovery.cpp:25-26`, and its `:16-24` comment describes exactly this
    client-side split), so the behaviour is real — but a driver that calls the two functions
    in the wrong order silently listens on the wrong port.
21. **The sim's ACK byte is not the firmware's.** The only live-verified reply on record
    (`README.md`: `RX 550f04a209c90100c03f470011cc95`) has `attri 0xc0` = `is_ack`
    **plus** `need_ack = 2` — the firmware's ack itself carries a need-ack request (or
    DJI encodes something else in bits 6:5 of an ack; nothing observed shows the robot
    expecting a reply to it). The request that produced it asked `attri 0x40`
    (`README.md`: `TX 550d0433c9090100403f4750ef`), so the simplest reading is that
    the firmware keeps the request's need-ack field and just sets bit 7. The sim
    derives its reply from `ResponseT(request)`, which sets `is_ack = request.need_ack()`
    and `need_ack = !is_ack` (`include/protocol.hpp:26-33`), so the same request is
    answered with `attri 0x80`. A driver that compares the whole
    `attri` byte instead of just bit 7 therefore behaves differently against sim and
    hardware. The sim also answers commands that never asked for an ack
    (`include/server.hpp:49-62`), and its own packer asks out loud whether the no-ack
    case should be special-cased (`src/protocol.cpp:108-111`). gen-A also sends
    several RM commands with `attri 0x00` (`rm_module.py:147,195,478,720`), so requests
    that ask for no ack are normal traffic — their sim reply simply arrives unflagged
    (`0x20`).
22. **gen-B's per-send need-ack logic is dead code.** `Msg.pack` assigns `self._neek_ack`
    (a typo'd attribute, two e's) at `protocol.py:248` (the ack path) and `:251`
    (the request path, `_cmdtype == DUSS_MB_TYPE_REQ`), while the header byte is built
    from `self._need_ack` at `:266`. Nothing ever reads `_neek_ack`, so the only thing
    that shapes the wire byte is the constructor: `_need_ack = 2` by default (`:196`,
    "0 for no need, 1 for ack now, 2 for need when finish") and `0` for the four
    protos marked `_cmdtype = DUSS_MB_TYPE_PUSH` (`:206-207`; the marks sit at `:640`
    `0x04/0x0c`, `:898` `0x3f/0x55`, `:1279` `0x3f/0xb1`, `:1503` `0x3f/0x21`). Every
    gen-B request is therefore `attri 0x40` or `0x00`, and its own replies are `0x80`
    because `Client.resp_msg` sets `_is_ack = True` and `_need_ack = 0`
    (`client.py:191-194`).
23. **gen-B's action-push protos are unpack-only, and one of them ignores its `offset`.**
    `ProtoPositionPush.pack_req()` and `ProtoGimbalActionPush.pack_req()` both `return b''`
    (`protocol.py:1434-1435`, `:1289-1290`) — DJI never sends these, only reads them, so there
    is no SDK packer to compare a driver's encoder against. Worse, `ProtoPositionPush.unpack_req`
    indexes `buf[0]`, `buf[1]`, `buf[2]` and `unpack_from(buf, 3)` while **ignoring** the
    `offset` parameter its own signature declares and its `unpack_resp` honours
    (`:1438-1442` vs `:1445-1449`). `Client` happens to call it with a zero-offset payload, so
    the bug is invisible in DJI's own stack, but any driver that reuses that pattern on a
    framed buffer reads the header instead of the payload. `tools/check_rm_payloads.py` pins
    our decoder against `unpack_resp`'s offset-aware behaviour (45 checks).
24. **The sim's `accept` byte is a `bool` for five of its six action replies, so
    `accept_code`'s third value never reaches the wire.** `accept_code()` returns a
    `uint8_t` of 0 (running/started), 1 (failed/undefined/rejected) or 2
    (succeed/stopped) (`command_messages.hpp:21-35`), but the reply field it is assigned to is
    `bool accept` in `PlaySound` `0x3f/0xb3` (`:329`, `:344`), `PositionMove` `0x3f/0x25`
    (`:403`, `:423`), `ServoCtrlSet` `0x3f/0xb7` (`:1355`, `:1376`), `GimbalRotate`
    `0x3f/0xb0` (`:1559`, `:1576`) and `GimbalRecenter` `0x3f/0xb2` (`:1627`, `:1642`); only
    `RoboticArmMoveCtrl` `0x3f/0xb5` declares `uint8_t accept` (`:814`, `:835`). Since every
    reply encodes as `{0, accept}` (`:331`, `:405`, `:816`, `:1357`, `:1561`, `:1629`), the
    2 collapses to 1 — "the action was already finished" and "the action was refused" are the
    same byte on every movement opcode a driver uses. Read `accept` as
    "0 = will run, non-zero = something went wrong", and use the progress push (§6) to tell
    success from failure.
25. **`AddSubMsg` carries a count and a list of subject uuids, but only the first entry is ever
    published.** `Commands::add_subscriber_node` loops `sub_uid_list` and calls
    `create_publisher(uid, request)` once per uid (`src/command.cpp:22-28`), yet
    `create_publisher` keys the publisher map with `key_from(request.node_id, request.msg_id)` =
    `msg_id + 256*node_id` (`include/utils.hpp:386`) and inserts with `emplace`, which never
    replaces an existing key (`src/command.cpp:169`). The second and later `Topic` objects are
    constructed and immediately discarded, and the following line, `publishers[key]->start()`
    (`:170`), restarts the topic that already owned the key, resetting its deadline. The reply
    still carries `retcode 0` (`include/subscriber_messages.hpp:59-61`), so the loss is silent.
    gen-B never hits this because `add_subject_info` always packs `sub_data_num = 1` with a fresh
    `get_next_subject_id()` (`dds.py:271-278`; ids count 20..255 at `dds.py:28-29`, `:157-162`).
26. **Three of the 18 subscription uuids lead nowhere in both implementations.** `SUB_UID_MAP`
    (`dds.py:61-80`) and the sim's uuid comment (`include/command_subjects.hpp:14-31`) both list
    `gimbal_base` `0x00020009f5882874`, `stick` `0x0002000955e9a0fa` and `move_mode`
    `0x00020009784c7bfd`, but gen-B ships 15 subject classes and none of them is one of those
    three, and the sim registers 15 structs (`src/command.cpp:92-106`). The request is accepted,
    then `create_publisher` logs `Unknown subject uid` and returns
    (`src/command.cpp:163-165`): no push, no error code, and gen-B has no decoder class to
    instantiate either.
27. **Every push of one subscription carries the subscribe request's sequence number.**
    `PushPeriodMsg::Response` is built from the stored `AddSubMsg::Request`
    (`include/subscriber_messages.hpp:97-101`) and its base `ResponseT(request)` copies `seq_id`
    while swapping sender and receiver (`include/protocol.hpp:36-42`), then sets `is_ack = 0` and
    `need_ack = 0` (`:104-105`). So a driver cannot de-duplicate pushes by `seq`, and `msg_id` —
    echoed at `:111-112` — is the only field that identifies the subject, which is exactly what
    gen-B dispatches on (`dds.py:201-206`).
28. **gen-B rewrites decoded subject values, inconsistently.** `UnitChecker.proto2val` divides by
    `scale`, rounds to `decimal` and clamps to `[start, end]` (`util.py:82-86`), and it runs
    inside `decode()` for atti (`chassis.py:137-141`), velocity (`:205-212`), imu (`:259-266`) and
    gimbal atti (`gimbal.py:157-160`) — but `PositionSubject` applies its checkers only in
    `data_info` (`chassis.py:112-119`), and the battery, gripper, sbus, esc, chassis-mode, tof,
    adapter, arm and servo subjects do no scaling at all. Reading SDK properties therefore yields
    clamped and rounded numbers for some subjects and raw ones for others, and the clamps are
    sometimes narrower than the wire range: velocity x/y at ±3.5 m/s, atti at ±180, velocity z at
    ±600 rounded to whole deg/s (`util.py:116-154`).
29. **The sim's subject payloads mix dummies with uninitialised memory.** `BatterySubject` pushes
    `adc 10987, temp 321, current -1234, percent 88` and a constant 10th byte
    (`include/command_subjects.hpp:327`, `:331-337`); `AdapterSubject` logs "AdapterSubject has
    dummy values" on every update and writes io 0 / adc 548 (`:483-498`, log at `:500-502`); `SbusSubject::encode`
    `reinterpret_cast`s an uninitialised `int16_t[16]` into the buffer while `update()` only sets
    `connect_status = 0` (`:300-310`); five `SaStatusSubject` flags (`is_pick_up`, `slip_flag`,
    `impact_x/y/z`) and `GimbalPosSubject`'s `option_mode`/`return_center` byte are never assigned
    (`:255-274`, `:276-292`, `:470-477`); `TofSubject::encode` allocates `4*5+1` bytes and never
    writes the last one (`:417`). Fixtures recorded from the sim therefore contain fields that
    change for no reason.
30. **ToF is the protocol's only big-endian field, and its payload is 21 bytes, not 20.** Both
    sides hand-assemble the distance as `buf[i*5+3]*256 + buf[i*5+4]`
    (`include/command_subjects.hpp:419-424` vs `sensor.py:45-50`), and the sim's buffer is
    `4*5+1` bytes (`:417`). Active sensors get `cmd_id 20`, `direct 65`, `flag 0xFF`, and a
    negative reading is written as `flag 0x0` with distance 65534 (`:436-441`).
31. **ESC, servo and adapter fields disagree with their readers on signedness and order.** The sim
    writes ESC as `i16` rpm in -8192..8191, `i16` angle in 0..32767 (≈ 0..2π), `u32` timestamp at
    600 units per second and a `u8` state that is always 0, in the order RF, LF, LR, RR with LF and
    LR negated for speed *and* angle (`include/command_subjects.hpp:145-172`, `:198-211`) — the same double negation as
    `0x3f/0x20` (§4.1). `ServoSubject` writes `u16` speed and angle unsigned (`:381-390`) while
    gen-B unpacks them signed and re-reads byte 0 as a throwaway `_recv` (`servo.py:43-49`), and
    the sim only drives servos 0 and 1 (`:392-401`). `AdapterSubject` writes its ADC words as
    `int16_t` (`:493-497`) while gen-B reads them unsigned (`sensor.py:71-76`).


---

## 9. Reproducing these tables

The two upstream repos were shallow-cloned into the scratch dir
(`…/T/opencode/rmsdk`, `…/T/opencode/rmsim`). The tables were produced by regex-driven
extractors kept in the same scratch dir:

| Script | Output |
|---|---|
| `genmatrix.py` | §5 rendered as Markdown and spliced into this file |
| `difftable.py` | the §5 matrix as plain text, plus the "A-only / B-only / sim-only" gap lists of §6 |
| `checkgaps.py` | diffs §6.1 against §5's sim-absent rows — the check that §6.1 has not drifted |
| `checksec4.py` | every opcode cited in a §4 table exists in §5 and carries the same sim status |
| `asyncreq.py` | the 15 `async_req_register` push handlers of §3, diffed against §5 |
| `protouse.py` | the §6.2 list of declared-but-unreachable `Proto*` classes |
| `deadmethods.py` | gen-B methods with no call site (noisy: property getters and `Timer` callbacks are false positives, so §8 item 16 was checked by hand) |
| `hostids.py` | §1's host-ID / packid table, recomputed from `rm_define.py` and the `_host` attributes |
| `apibindings.py` | gen-B `module.method → Proto*` bindings (§4 tables) |
| `subtable.py` | gen-B `sub_*`/`unsub_*` → subject class → `DDS_*` name, plus the `SUB_UID_MAP` block |
| `fixnames.py` | rewrites §4's opcode-name cells to match §5 after §5 is regenerated |
| `lintdoc.py` | structural check: heading order, table cell counts, `§n` and "§8 item *n*" cross-references, script names in §9 |

The extraction logic is the same in each: walk `rm_module.py` method-by-method, replaying
`msg_buff.cmd_set = duml_cmdset.X` / `msg_buff.cmd_id = duml_cmdset.Y` assignments and
snapshotting the pair at every `send_*` call (`send_sync`, `send_task_async`,
`send_task_stop`, `send_msg`), with `msg_buff.init()` restoring the enclosing class's
`set_default_cmdset(...)` and dedents restoring the branch state; also collect the two
**receive** paths that never put a packet on the wire — `event_task['cmd_set']/['cmd_id']`
and `cmd_set_id = X << 8 | Y` followed by `async_req_register`; walk `protocol.py`
class-by-class collecting `_cmdset` / `_cmdid`; walk `rmsim/include/**/*.hpp` for
`struct Name : Proto<0xCS, 0xID>`; then intersect with the `register_message<Name>` list in
`rmsim/src/command.cpp`. `genmatrix.py` prints its own diagnostics — the methods that reach
more than one opcode, and any send with no `cmd_id` in scope — and rewrites §5 in place
between the `## 5.` and `## 6.` headings, so §5 can be regenerated rather than hand-edited.
§6.1 comes from the same matrix, and `checkgaps.py` reports any row that appears in one and
not the other; `checksec4.py` does the equivalent for the opcodes quoted in §4. Regenerating
§5 also invalidates the opcode names quoted in §4, which is what `fixnames.py` repairs.

Two regex traps worth repeating, both of which produced wrong rows on the first pass:
constant values must be matched with `0[xX][0-9a-fA-F]+` (§8 item 13), and the opcode
pair must be taken at the send site rather than by line order within the method
(§8 items 9-12). Because the extraction is regex-based rather than AST-based, spot-check
any row before acting on it.


