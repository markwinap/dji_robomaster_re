# 13. Driving the robot from a raw socket

Operational companion to [`12_sdk_api_map.md`](12_sdk_api_map.md). That note is the
**reference** (API → opcode → sim support); this one is the **how-to**: which socket to
open, which frames to send, in what order, with the exact bytes for each step, and what
goes wrong.

Legend is the repo-wide one:

* **VERIFIED** — read off DJI's own code, or run on hardware / reproduced by a tool here.
* **INFERENCE** — derived from source, never seen on the wire.
* **GUESS** — plausible, untested.

Every payload builder in [`../tools/rm_move.py`](../tools/rm_move.py) is checked
byte-for-byte against the SDK's own packers by
[`../tools/check_rm_payloads.py`](../tools/check_rm_payloads.py): 25/25 identical.

---

## 1. Which implementation is the ground truth

| | runs where | transport | use it as evidence for |
|---|---|---|---|
| **gen-A** — `dji_sdk_src/robomaster/` (`rm_ctrl.py` → `rm_module.py` → `duml_cmdset.py`) | on the robot | abstract `AF_UNIX` DGRAM | frame format, opcode table, what the deployed firmware speaks |
| **gen-B** — GitHub-master `robomaster/` (`protocol.py`, `dds.py`, `conn.py`) | a PC on the robot's LAN | UDP (optionally TCP) to 20020 | network handshake, ports, payload layouts, unit conversions |
| **sim** — `jeguzzi/robomaster_sim` | a PC | UDP 20020 / 30030 | an independent second reading of every payload layout |

Two independent implementations agreeing on a byte layout (gen-B packer vs sim decoder) is
the strongest evidence available without hardware — those are **VERIFIED**. Anything only
one side implements is **INFERENCE**.

**The network handshake has never been observed on the wire in this session.** The only
DUML traffic captured live is on-device over the message bus (`README.md`
§"Live-verified exchanges"). So §4 is INFERENCE about ordering and semantics even though
each individual frame is VERIFIED at byte level. `README.md` line 217 lists TCP 20212 as
"RoboMaster SDK TCP (not listening — SDK mode off)", and `12_sdk_api_map.md` §8 item 8
still has the **20020 vs 20212** question open.

---

## 2. Pick a transport

### 2.1 On-device message bus — the path that is known to work (VERIFIED)

Run *on* the robot. Bind an abstract Unix datagram socket in a free host slot and send to
the SDK's default target, `dji_hdvt_uav` (900):

```python
s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
s.bind('\0/duss/mb/0x906')          # scratch_script slot; x00-x07 of any category
s.sendto(frame, '\0/duss/mb/0x900')
```

* No handshake, no heartbeat, no SDK-mode negotiation — the mb router relays directly
  (`README.md` §"Transport", `12_sdk_api_map.md` §2).
* The responder only ACKs senders it recognises; 906 works, unknown 902 is silently
  dropped (`README.md` §"Behavioral findings").
* This is what [`../tools/duml_probe.py`](../tools/duml_probe.py) does today, and it is the
  only DUML exchange ever run live in this session.
* `tools/rm_move.py --unix` uses this path.

### 2.2 Network UDP — the path the public SDK uses (INFERENCE end-to-end)

```python
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(('', 0))                     # gen-B binds 10100-10500 instead
s.sendto(frame, ('192.168.2.1', 20020))
```

| port | role | evidence |
|---|---|---|
| **20020** | DUML command channel | gen-B `config.py:150` `ROBOT_DEVICE_PORT`; sim `src/robomaster.cpp:36` |
| **30030** | connection proxy — answers `0x3f/0xd4` | gen-B `config.py:151` `ROBOT_PROXY_PORT`; sim `src/robomaster.cpp:35`, `src/connection.cpp:12` |
| 10100–10500 | the client's bound port, announced in `0x3f/0xd4` | gen-B `config.py:148-149`, `conn.py:292` |
| 40927 | robot SN broadcast (STA discovery) | gen-B `config.py:152`, `conn.py:84`; sim `src/discovery.cpp:25` |
| 45678 | encrypted `STAConnInfo` broadcast | sim `src/discovery.cpp:26`; gen-B `conn.py:98`/`:448` re-bind `ROBOT_BROADCAST_PORT` to it, `wait_for_connection` at `conn.py:446` |
| 40921 / 40922 | H.264 video / audio | gen-B `config.py:142-146` (`ep_conf`, both `tcp`); sim `src/streamer.cpp` |
| 20212 | seen listening on the real robot, **not** the SDK port — unresolved | `README.md:217`, `12_sdk_api_map.md` §8 item 8 |

Robot addresses: **AP mode** `192.168.2.1` (`config.py:157` `ROBOT_DEFAULT_WIFI_ADDR`),
**RNDIS/USB** `192.168.42.2` (`config.py:156` `ROBOT_DEFAULT_RNDIS_ADDR`), **STA** —
discovered on the LAN (`scan_robot_ip`, `conn.py:65-110`).

**The sim's command channel is UDP-only** (VERIFIED): `Server` holds a
`boost::asio::ip::udp::socket` (`rmsim/include/server.hpp:70`, constructed UDP at
`src/server.cpp:16-21`) and both `Commands` (20020) and `Connection` (30030) derive from it
(`include/command.hpp:23`, `include/connection.hpp:10`). So `proto_type='tcp'` can *never*
attach to the sim — a client that works against the sim has never exercised the TCP branch
of gen-B's `BaseConnection.create()` (`conn.py:153-168`).

### 2.3 Addressing

The wire carries a **packid** byte, not the host id: `packid(h) = (h//100 & 0x1f) | (h%100 << 5)`.
Our client uses host **906** → `0xc9`; the target is **900** → `0x09`. Only `x00–x07`
survive a round-trip (3-bit index), so 908 silently becomes 900 (`README.md` §"Host IDs").
The vbus `node_id` field is this same packid byte, not 906 — gen-B passes
`client.hostbyte` (`dds.py:272`), which is `host2byte(9,6) = 0xc9`.

---

## 3. Frame anatomy

```
0x00  0x55              SOF
0x01  len_lo       \    total frame length incl. header + crc16 (10 bits)
0x02  len_hi(2b)  /     bit10 always set
0x03  crc8(0x00..0x02)  init 0x77, table in tools/duml_crc_tables.py
0x04  sender packid
0x05  receiver packid
0x06  seq_lo
0x07  seq_hi            gen-B counts 10000..20000 (protocol.py:48-49)
0x08  attri / cmd_type
0x09  cmd_set           0x3f = RM, 0x00 = common, 0x48 = virtual bus, 0x04 = gimbal
0x0a  cmd_id
0x0b… payload
-2,-1 crc16 over everything before, init 0x3692, lo byte first
```

`attri` bits (`duml_cmdset.py:1-9`, sim `include/protocol.hpp:18-19,51-57`):

| bit | meaning | note |
|---|---|---|
| 7 | `is_ack` | set on replies |
| 6:5 | `need_ack` | `01` (0x40) = ack when finished, `10` (0x20) = ack immediately, `11` (0x60) = both |
| 4:3 | — | unused |
| 2:0 | encryption | 0 = none; every observed frame uses 0 |

The live-verified pair from `README.md`, decoded:

```
TX 550d0433c9090100403f4750ef
   len 13  906 -> 900  seq 1  attri 0x40 (need ack on finish)  0x3f/0x47 GET_TANK_WORK_MODE
RX 550f04a209c90100c03f470011cc95
   len 15  900 -> 906  seq 1  attri 0xc0 (is_ack | need_ack)   payload [0x00, 0x11]
```

That `0xc0` is worth noticing: the firmware's ack still has `need_ack = 2` set. The sim would
have answered the same request with `0x80`, because `ResponseT(request)` forces
`need_ack = !is_ack` — so match on bit 7, never on the whole byte
(`12_sdk_api_map.md` §8 item 21).

Three frame-level facts that matter to a hand-rolled driver:

* **The sim does not check the payload CRC.** `decode_request` verifies SOF and the header
  crc8 only, never crc16 (`rmsim/src/protocol.cpp:133-161`). A frame with a garbage crc16
  still moves the simulated robot. Whether the real firmware checks it is **INFERENCE: yes**
  — gen-A computes it on every send and the header CRC exists separately.
* **The length field is 10 bits** and includes the CRC bytes; `len = 13 + len(payload)`.
* **`attri` only labels the reply, it does not gate it.** The deployed gen-A SDK asks for no
  ack at all on several RM commands — `attri 0x00` for `RM_SPEED_SET` (`rm_module.py:147`),
  `RM_FOLLOW_MODE_SET` (`:195`), `GIMBAL_EXT_CTRL_ACCEL` (`:478`), `RM_SYSTEM_LED_SET`
  (`:720`) — and uses `0x20` for task-style commands (`:509`). gen-B's default is `0x40`:
  `Msg.__init__` sets `_need_ack = 2` (`protocol.py:196`, "0 for no need, 1 for ack now,
  2 for need when finish") and only the four protos marked `_cmdtype = DUSS_MB_TYPE_PUSH`
  clear it (`:206-207`; the marks sit at `:640` `0x04/0x0c`, `:898` `0x3f/0x55`, `:1279`
  `0x3f/0xb1`, `:1503` `0x3f/0x21`). Its per-send need-ack logic is **dead code**: `Msg.pack`
  assigns `_neek_ack` — a typo'd attribute — at `:248` and `:251`, while the header byte is
  built from `_need_ack` at `:266` (`12_sdk_api_map.md` §8 item 22). Both styles are accepted:
  the sim answers **any**
  registered command whether or not an ack was requested (`include/server.hpp:49-62`), and
  its own packer asks out loud whether the no-ack case should be special-cased
  (`ResponseT::encode_msg`, `src/protocol.cpp:108-111`). What changes is the reply's own
  `attri`: `ResponseT(request)` sets `is_ack = request.need_ack()` and
  `need_ack = !is_ack` (`include/protocol.hpp:26-33`), so a no-ack request gets a reply that
  is **not flagged `is_ack`** (`0x20`). A driver that matches acks on that bit — as
  `rm_move.py` and gen-B's client both do (`client.py:234`) — will wait for a frame that did
  in fact arrive. Send `0x40` when you want to correlate.

---

## 4. Connecting over the network

The whole sequence, with the frames as `tools/rm_move.py` emits them (host 906 → 900,
seq starting at 10000). Each frame is VERIFIED byte-level; the *ordering* is INFERENCE
taken from `Robot.initialize` (`robot.py:1288-1440`) and `SdkConnection.request_connection`
(`conn.py:278-345`).

```
1  55170438c9091127403fd4000000000000000074270577   0x3f/0xd4 -> :30030   set up connection
2  551204c7c9091227404801c9000000036070             0x48/0x01 -> :20020   add vbus node
3  550d0433c9091327203fd53c27                       0x3f/0xd5 -> :20020   heartbeat (every 1 s)
4  550e0466c9091427403fd101489d                     0x3f/0xd1 -> :20020   SDK mode on
```

Every frame quoted in this note comes from one run of `tools/rm_move.py --robot <ip> frames`
(host 906 → 900, seq from 10000, nothing sent), so the hex above and in §5-§8 can be
regenerated and diffed rather than trusted. Frame 1 announces local port **10100** —
`rm_move.py` pins it, whereas gen-B randomises in 10100–10500 (`conn.py:292`), which is the
only reason that frame's trailing bytes differ from a gen-B capture.

### Step 0 (optional) — find the robot

STA mode only. Listen on **40927** and match the SN string (`scan_robot_ip`,
`conn.py:65-110`), or on **45678** for the encrypted `STAConnInfo` blob — `unpack` checks
`sof == 0x5a5b` with a big-endian `>HI` header (`protocol.py:2348-2351`) and then the
`app_id` (`conn.py:446-469`). The sim sends both, from one socket bound to **39393**
(`src/discovery.cpp:6`, `:25-26`), and its comment there (`:16-24`) spells out the same
pairing this note derives from gen-B. In AP mode the address is fixed: `192.168.2.1`.

One gen-B quirk to know before copying its discovery code: both `scan_robot_ip` (no-SN
branch) and `wait_for_connection` **reassign the module global**
`config.ROBOT_BROADCAST_PORT = 45678` (`conn.py:98`, `:448`), so after either runs,
`scan_robot_ip_list` binds 45678 instead of 40927 (`conn.py:120`). Order-dependent, and the
comment calls it "compatibility with previous versions" (`12_sdk_api_map.md` §8 item 20).

### Step 1 — `0x3f/0xd4` `SET_SDK_CONNECTION`, sent to **30030**

```
0  u8   control          gen-B always 0
1  u8   host             gen-B always 0 (the packid is in the header, not here)
2  u8   connection       0 = WiFi AP, 1 = WiFi STA, 2 = RNDIS   (conn.py:285/297/317)
3  u8   protocol         0 = udp, 1 = tcp                       (conn.py:325-328)
4  u8[4] ip              our address; 0.0.0.0 = "use whatever you see"
8  u16  port             our listen port, random in 10100-10500
```

Reply payload: `u8 retcode`, `u8 state`, then 4 bytes of IP when `state == 2`
(`protocol.py:995-1008`; sim `include/connection_messages.hpp:44-63` returns
`{0, 2, ip…}` — the *source address of the datagram it just received*, i.e. the robot
echoes back where it thinks we are). gen-B's interpretation of `state`
(`conn.py:263-271`): `0` accept, `1` **reject — service busy**, `2` got config IP.

Note the subtlety: the handshake is sent from a **separate, unbound** UDP socket
(`SdkConnection.__init__`, `conn.py:240-242`) so its reply comes back to an ephemeral port,
while the *command* socket then binds the port announced in the request
(`BaseConnection.create()`, `conn.py:153-168`). The sim ignores the announced port entirely
— pushes follow the endpoint pinned by frame 2 (§4 step 2, §8.2).

### Step 2 — `0x48/0x01` `VBUS_ADD_NODE`, on **20020**

Payload `u8 node_id` (= our packid, `0xc9`) + `u32` = `0x03000000` (gen-A calls it
`version`, gen-B calls it `sub_vision`, the sim ignores the value). Reply: `u8 retcode`,
`u8 pub_node_id` — and gen-B also accepts retcode `0x50` as success
(`protocol.py:1737-1746`).

On the sim this is the step that **arms the session**: `SubscribeAddNode::answer` calls
`Commands::add_subscriber_node(node_id)` (`include/command_messages.hpp:682-685`), which
clears previous publishers, calls `update_client_endpoint()` and sets `connected = true`
(`src/command.cpp:113-135`). `update_client_endpoint()` copies the current sender endpoint
into `client_endpoint_` (`include/server.hpp:43-45`) — that is the address all later pushes
are sent *to* (`Server::send(…, to_client = true)`, `src/server.cpp:62-67`; telemetry
`src/topic.cpp:36`, events `include/event.hpp:28`, action progress
`include/action.hpp:26`). It is the **only** call site of `update_client_endpoint()`, so the
pin is set once, by this frame, and never refreshed by later commands. Without it the sim has
no usable client endpoint.

### Step 3 — `0x3f/0xd5` `SDK_HEART_BEAT`, forever

Empty payload. gen-B re-arms a `threading.Timer(1, …)` (`robot.py:1127-1144`). The sim
drops a silent client after **3.0 s** (`MAX_HEARTBEAT_DELAY`, `src/command.cpp:18,194-197`)
and `unconnect()` then stops streaming, stops actions, kills the video streamer and clears
every publisher (`src/command.cpp:207-217`). So a raw driver that pauses >3 s mid-script
silently loses its telemetry subscriptions and any running action.

gen-A has **no heartbeat at all** — another reason the on-device path is simpler.

### Step 4 — `0x3f/0xd1` `RM_SDK_MODE_SET`, payload `0x01`

Reply `u8 retcode`. On the real robot this is a **hard prerequisite for actuation**
(`README.md` §"Live-verified exchanges", open item: "`WHEEL_SPEED_SET 0x20` additionally
requires SDK mode — not exercised"). The sim does **not** gate on it
(`12_sdk_api_map.md` §2, last paragraph), so a script that passes against the sim can still
be refused by hardware.

---

## 5. Making it move

Three different commands, three different control modes. All three require SDK mode (§4
step 4). Payload layouts are **VERIFIED** — each is confirmed by a gen-B packer *and* a sim
decoder.

### 5.1 Velocity mode — `0x3f/0x21` `RM_SPEED_SET` (the usual one)

```
0  float x_spd   m/s, +-3.5    forward +
4  float y_spd   m/s, +-3.5    left +
8  float z_spd   deg/s, +-600  CCW +      <-- degrees, NOT rad/s
```

```
551904e4c9091527403f210000003f000000000000b4c21ef5   x=0.5  y=0.0  z=-90.0
```

* `z` is **degrees per second**. `CHASSIS_SPD_Z_CHECKER` is `±600` (`util.py:142`) and the
  sim's field comment says `[-600,600] theta-velocity degrees/s`
  (`rmsim/include/command_messages.hpp:585`). Sending rad/s gives a robot that barely turns.
* The sim internally negates `y` and `z` when applying the twist
  (`command_messages.hpp:604`) — that is its ROS-style internal frame, not a wire difference.
* gen-B declares this proto `_cmdtype = DUSS_MB_TYPE_PUSH` (`protocol.py:1502`), so
  `Msg.__init__` clears `need_ack` (`protocol.py:206-207`) and `send_sync_msg` takes the
  fire-and-forget branch — plain `send_msg`, no ack wait (`client.py:188-189`). **The SDK
  never waits for an ACK on this opcode.** A raw driver that sends `attri 0x00` and then
  blocks for a reply will time out against hardware; send `attri 0x40` if you want the ACK.
  The sim answers either way and *forces* the ack flag — `response.is_ack = true` at
  `command_messages.hpp:607`, directly under the author's own comment wondering whether it
  is a bug that the client sends this request without asking for an ack (`:606`) — the sim
  noticing the same gen-B behaviour from the other side.
* `chassis.drive_speed(x, y, z, timeout=…)`'s `timeout` is a **client-side** one-shot timer
  that sends a stop command if no newer command arrives (`chassis.py:408-414`). Nothing on
  the robot enforces it; a raw driver must send its own keepalive/stop.

### 5.2 Wheel-speed mode — `0x3f/0x20` `RM_WHEEL_SPEED_SET`

```
0  int16 w1   right front, rpm, +-1000
2  int16 w2   left front
4  int16 w3   left rear
6  int16 w4   right rear
```

```
551504a9c9091627403f20c80038ff38ffc8008025   all four at 200 rpm forward
```

**The double-negation trap.** The SDK negates `w2`/`w3` before packing
(`chassis.py:373-374`) and the sim negates `w2`/`w3` again when decoding
(`command_messages.hpp:219-220`). The two flips cancel, so the *user-facing* convention is
"all four positive = forward" — but a raw driver sits where the SDK sits, so it must apply
**exactly one** negation. `rm_move.py p_wheels()` packs `w1, -w2, -w3, w4`, which is why the
frame above shows `c800 38ff 38ff c800` (200, −200, −200, 200).

### 5.3 Position-hold mode — `0x3f/0x25` `RM_POSITION_SET`

A relative position target with a progress push, not a velocity command.

```
0   u8    action_id
1   u8    action_ctrl | push_freq << 2      ctrl 0 = start, 1 = cancel; freq 0/1/2 = 1/5/10 Hz
2   u8    ctrl_mode                          constant 0 from the SDK
3   u8    axis_mode                          constant 0 from the SDK
4   int16 pos_x   m * 100 (cm), +-5.0
6   int16 pos_y   m * 100 (cm), +-5.0
8   int16 pos_z   yaw deg * 10 (0.1 deg), +-1800
10  u8    vel_xy_max   encoded: 160*v - 70   for v in [0.5, 2] m/s
11  int16 agl_omg_max  encoded: 10*w         for w in [10, 540] deg/s
```

```
551a04b1c9091727403f25000800006400000084035a5802b1fd   +1.0 m, 0 m, +90 deg, 1.0 m/s, 60 deg/s
```

The two speed bytes are **not** plain m/s and deg/s — this is the part most hand-rolled
drivers get wrong:

| field | SDK encode (`chassis.py:59`, `:67`) | sim decode (`command_messages.hpp:397,399`) |
|---|---|---|
| `vel_xy_max` | `int(160 * spd_xy - 70)` | `(raw + 70) / 160` m/s |
| `agl_omg_max` | `int(spd_z * 10)` | `raw / 10` deg/s |

Two independent implementations agreeing on an affine mapping is strong evidence: **VERIFIED**.
(`12_sdk_api_map.md` §4.1 previously described these as plain m/s and °/s — corrected.)

The sim's `pose()` also negates `pos_y` (`{pos_x/100, -pos_y/100, deg2rad(pos_z/10)}`,
`command_messages.hpp:395`) — again its internal frame.

Reply: `u8 retcode`, `u8 accept`. The sim fills `accept` from
`accept_code(robot->submit_action(...))` (`command_messages.hpp:409-428`).

### 5.4 Stopping

`chassis.stop()` reuses `0x3f/0x21` with three zeros (`12_sdk_api_map.md` §4.1). Send both
zeroed opcodes if you do not know which mode the robot is in — `rm_move.py stop` does.

---

## 6. Task mode: actions, progress pushes, cancellation

`0x3f/0x25` and the gimbal moves (`0x3f/0xb0`, `0x3f/0xb2`) are **actions**: the request
carries an `action_id` and a `action_ctrl` bit, and completion is reported out-of-band.

| role | opcode |
|---|---|
| chassis move progress | `0x3f/0x2a` `RM_CHASSIS_POSITION_TASK_PUSH` |
| gimbal move / recenter progress | `0x3f/0xb1` `RM_GIMBAL_POSITION_TASK_PUSH` |

* `action_ctrl = 0` starts, `1` cancels (`protocol.py:1244`, packed with the push frequency at
  `:1261`).
* `push_freq` bits 2+ of byte 1: `0` = 1 Hz, `1` = 5 Hz, `2` = 10 Hz, anything else falls back
  to 1 Hz (`command_messages.hpp:37-48`).
* The reply is `u8 retcode`, `u8 accept`. The sim fills the second byte from `accept_code(...)`
  (`command_messages.hpp:409-423`), which maps action states to `0` accepted
  (running/started), `1` rejected (failed/undefined/rejected) or `2` already done
  (succeed/stopped) (`:21-35`). **Trap:** that reply field is declared `bool accept` for every
  movement opcode — `0x3f/0x25` (`:403`), `0x3f/0xb0` (`:1559`), `0x3f/0xb2` (`:1627`) — and
  the reply encodes as `{0, accept}`, so the `2` collapses to `1`; only `0x3f/0xb5` keeps all
  three values (`:814`). Read it as "0 = will run, non-zero = something went wrong" and use the
  push below to tell success from failure (`12_sdk_api_map.md` §8 item 24).
* **Progress arrives as its own frame, not as a vbus push.** `0x3f/0x2a` and `0x3f/0xb1` are
  plain DUML frames with `attri 0x00` (`push->is_ack = false; push->need_ack = 0`,
  `command_messages.hpp:417-418`), sent to the endpoint pinned by `0x48/0x01`
  (`include/action.hpp:26` → `Server::send(…, to_client = true)`). A driver that only decodes
  `0x48/0x08` (§8.2) never sees progress. gen-B routes them the same way: `is_ack == 0` frames
  go to the *request* handler keyed on `(cmdset, cmdid)` (`client.py:249-263`), and both push
  protos decode with `unpack_req` (`protocol.py:1438`, `:1292`).
* Both pushes are 9 bytes, and the sim's encoder matches gen-B's unpacker byte for byte:

  | offset | `0x3f/0x2a` chassis | `0x3f/0xb1` gimbal |
  |---|---|---|
  | 0 | `u8 action_id` | `u8 action_id` |
  | 1 | `u8 percent` 0-100 | `u8 percent` 0-100 |
  | 2 | `u8 action_state` | `u8 action_state` |
  | 3,5,7 | `int16 pos_x, pos_y, pos_z` (cm, cm, 0.1°) | `int16 yaw, roll, pitch` (0.1°) |

  (`protocol.py:1438-1443`/`:1292-1297` vs `include/action.hpp:63-72`/`:234-243`.) The sim
  fills `percent` from remaining duration (`action.hpp:85-92`) and negates `pos_y` in the
  feedback (`:98`) — its internal frame again. Neither SDK ever *sends* these: their
  `pack_req()` returns `b''` (`protocol.py:1434-1435`, `:1289-1290`), so `rm_move.py`'s
  `unpack_action_push()` is pinned against DJI's *unpackers* instead — see the last four
  checks in `check_rm_payloads.py`, which also catch that gen-B's `ProtoPositionPush.unpack_req`
  ignores its own `offset` argument (`:1438-1442`, `12_sdk_api_map.md` §8 item 23).
* `action_state` values agree across both implementations: `0` running, `1` succeed,
  `2` failed, `3` started (`gimbal.py:71-80` vs the sim's `Action::State`,
  `include/robot/action.hpp:14-22`, which adds `4` undefined, `5` rejected, `6` stopped).
  **Trap:** the gimbal push unpacker masks that byte `& 0x3` (`protocol.py:1295`, `:1302`)
  while the chassis one does not (`:1441`, `:1448`) — so gen-B reads the sim's `6` (stopped)
  as `2` (failed) on the gimbal path, and silently ignores it on the chassis path
  (`action.py:154-162` has no `else`, whereas the gimbal path warns, `gimbal.py:79-81`). A raw
  driver should match on `0`/`1`/`2` and treat everything else as terminal.
* The sim **does not implement cancellation**: `PositionMove::answer` logs
  "Cancel action not implemented yet" and returns `true` anyway
  (`command_messages.hpp:425-428`) — and in that branch `Response::accept` is never
  assigned, so the reply's second byte is uninitialised. Do not read meaning into it.
* `Commands::add_subscriber_node()` and `unconnect()` both call `robot->stop_actions()`
  (`src/command.cpp:116`, `:210`) — reconnecting cancels whatever was moving.
* gen-B's `ProtoPositionPush` is the one push proto **not** marked
  `_cmdtype = DUSS_MB_TYPE_PUSH` (`protocol.py:1422-1424`, compare `:1279`), which only
  matters if you ever send it — it never does.

---

## 7. Other actuators

Full tables live in `12_sdk_api_map.md` §4; these are the byte-level recipes for the ones a
driver is likely to send first.

### 7.1 Gimbal — `0x3f/0xb0` `RM_GIMBAL_DEGREE_SET`

```
0   u8    action_id
1   u8    action_ctrl | push_freq << 2
2   u8    yaw_valid | roll_valid<<1 | pitch_valid<<2 | coordinate<<3
3   int16 yaw    0.1 deg, +-250 absolute, +-500 relative
5   int16 roll   0.1 deg
7   int16 pitch  0.1 deg, [-20, 35] absolute, [-55, 55] relative
9   u16 error
11  u16 yaw_speed    deg/s, 0-540
13  u16 roll_speed
15  u16 pitch_speed
```

Ranges come from gen-B's checkers: `GIMBAL_YAW_TARGET_CHECKER` ±250 vs
`GIMBAL_YAW_MOVE_CHECKER` ±500, `GIMBAL_PITCH_TARGET_CHECKER` [-20, 35] vs
`GIMBAL_PITCH_MOVE_CHECKER` [-55, 55], move speeds 0-540 (`util.py:96-108`). Absolute and
relative are the **same opcode** — what differs is the `coordinate` field and which checker the
SDK applies, so a driver has to know which mode it asked for. `coordinate` values
(`gimbal.py:29-34`): `0` NED, `1` CUR (relative to current), `2` CAR, `3` PNED, `4` YCPN,
`5` YCPO. The SDK sends `4` for `moveto()` (default `COORDINATE_YCPN`, `gimbal.py:42`) and `1`
for `move()` (`:245`), while the proto's own default is `3` (`protocol.py:1246`) — so byte 2 is
`0x25` for `moveto`, `0x0d` for `move`, and `0x1d` for a bare proto, which is what
`rm_move.py` emits. The sim reads those same three bits into frame choices: yaw `0` fixed,
`1` gimbal, anything else chassis; pitch `0`/`3`/`4` fixed, otherwise gimbal
(`command_messages.hpp:1532-1543`).

```
551e048ac9091827403fb000081dc20100009cff000078000000780033c9   pitch -10 deg, yaw +45 deg @ 120 deg/s
```

`0x3f/0xb2` recenters (9 bytes: `action_id`, `ctrl|freq<<2`, valid bits, `u16` ×3 speeds);
`0x04/0x0d` suspends/resumes with the magic `u16` `0x2ab5` / `0x7ef2`; `0x04/0x0c` is the
external speed-control path. See `12_sdk_api_map.md` §4.2.

### 7.2 LEDs — `0x3f/0x33` `RM_SYSTEM_LED_SET`

```
0   u32   comp_mask      bits 0-5: bottom back/front/left/right, top left/right; 0x3f = all
4   int16 led_mask       0xff = all
6   u8    ctrl_mode<<4 | effect_mode
7,8,9 u8  r, g, b
10  u8    loop
11  int16 t1  ms
13  int16 t2  ms
```

```
551c041bc9091927403f333f000000ff0000ff00800064006400a5c0   all components magenta
```

`effect_mode` is the `off/on/pulse/flash/breath/scrolling` enum and `t1`/`t2` are the two
half-periods in ms; both hardware and sim ignore `loop` and force it true. Full effect
table in [`12_sdk_api_map.md`](12_sdk_api_map.md) §4.4.

### 7.3 Blaster — `0x3f/0x51` `RM_SHOOT_CMD`

One byte: `type << 4 | times`, `times` masked to 4 bits. `type` is **0 = gel/water ball,
1 = IR** — both SDK generations agree and neither accepts a third value
(`rm_ctrl.py:1278-1281`, `blaster.py:41-56`; `12_sdk_api_map.md` §4.3).

```
550e0466c9091a27403f5103340b   three balls
```

The S1's trigger and hopper motors are **not** reachable through the SDK at all
(`12_sdk_api_map.md` §4.3). The sim does even less: `BlasterFire::answer` logs `Ignoring …`
and returns a one-byte response (`command_messages.hpp:1673-1676`), so firing cannot be
tested against it.

### 7.4 Vbus-powered actuators

Arm / gripper / servo commands ride the `0x33` cmdset and need the vbus node from §4 step 2
before they do anything (`12_sdk_api_map.md` §4.8). Remember the `0x33/0xb7` wrong-cmdset bug
in gen-B (§8 item 3 there).

---

## 8. Telemetry: subscribing and reading pushes

### 8.1 Subscribe — `0x48/0x03` `VBUS_ADD_MSG`

```
0  u8    node_id        our packid
1  u8    msg_id         our handle for this subscription (1 in rm_move.py)
2  u8    flags          bit0 timestamp, bit1 stop_when_disconnect
3  u8    sub_mode       0 = periodic
4  u8    sub_data_num   N
5  u64×N sub_uid_list   subject uuids, little-endian
   u16   sub_freq       Hz: 1 / 5 / 10 (gen-B also allows 20/50)
```

```
552c0436c9091b27404803c9010000039c00a44909000200ceceb7ee090002000663986b090002000a0032c8
   velocity + position + attitude @ 10 Hz
```

Reply: `u8 retcode`, `u8 pub_node_id`, `u8 ack_sub_mode`, `u8 ack_msg_id`, `u32 ack_err_uid`
(`protocol.py:1826-1840`). The sim answers the same 8 bytes, `{0, pub_node_id, 0,0,0,0,0,0}`
(`subscriber_messages.hpp:59-61`), so the length is agreed on both sides.

The uuid table is identical in gen-B (`dds.py:61-80`) and the sim
(`include/command_subjects.hpp`) — **VERIFIED** by cross-check. The useful ones:

| subject | uuid | subject | uuid |
|---|---|---|---|
| Velocity | `0x0002000949a4009c` | GimbalBase | `0x00020009f5882874` |
| Position | `0x00020009eeb7cece` | GimbalPos | `0x00020009f79b3c97` |
| AttiInfo | `0x000200096b986306` | Stick | `0x0002000955e9a0fa` |
| Imu | `0x00020009a7985b8d` | MoveMode | `0x00020009784c7bfd` |
| Battery | `0x000200096862229f` | Tof | `0x0002000986e4c05a` |
| Esc | `0x00020009c14cb7c5` | SaStatus | `0x000200094a2c6d55` |
| ChassisMode | `0x000200094fcb1146` | Sbus | `0x0002000988223568` |
| Servo | `0x000200095f0059e7` | Pinboard | `0x00020009eebb9ffc` |
| Arm | `0x0002000926abd64d` | Gripper | `0x00020009124d156a` |

### 8.2 Read the pushes — `0x48/0x08` `PUSH_PERIOD_MSG`

Pushes arrive unsolicited, `attri 0x00`, `is_ack = 0`, `need_ack = 0`
(`rmsim/include/subscriber_messages.hpp:93-115`). Payload:

```
0  u8  sub_mode
1  u8  msg_id        the handle from our 0x48/0x03
2…    subject data
```

Subject bodies (sim `encode()` vs gen-B `decode()`, both little-endian floats):

| subject | payload |
|---|---|
| Velocity | `float ×6` — `vgx vgy vgz` (world frame) then `vbx vby vbz` (body frame) |
| Position | `float ×3` — x m, y m, yaw (rad in the sim; gen-B applies `CHASSIS_POS_Z_SUB_CHECKER` scale 10) |
| AttiInfo | `float ×3` — yaw, pitch, roll in **degrees** |

`Topic::publish()` re-sends at `sub_freq` until the subscription is dropped
(`rmsim/src/topic.cpp:29-36`).

### 8.3 Unsubscribing / teardown

`0x48/0x04` `VBUS_DEL_MSG` removes one subscription. Its payload is **3 bytes and starts with
`sub_mode`**, unlike `0x48/0x03` which starts with `node_id`: `u8 sub_mode`, `u8 node_id`,
`u8 msg_id` (gen-B `ProtoDelMsg`, `protocol.py:1770-1793`; sim `DelMsg`,
`subscriber_messages.hpp:68-79` — both agree, so a `[node_id, msg_id]` pair is wrong on
both). Reply is a single `u8 retcode`. `0x48/0x02` `VBUS_NODE_RESET` (`u8 node_id`) tears the
whole node down — the sim treats it as `unconnect()` (`12_sdk_api_map.md` §2 step 8).

---

## 9. Video and audio streams

`0x3f/0xd2` `STREAM_CTRL` (3 bytes: `ctrl`, `conn_type<<4 | state`, `resolution`) tells the
robot where to send H.264; the endpoint itself is opened separately
(`12_sdk_api_map.md` §4.5).

Sim behaviour, worth knowing if the sim is the test bed (VERIFIED):

* `create_video_streamer(..., bool udp = false)` (`include/streamer.hpp:19-22`,
  `src/streamer.cpp:36-42`) → **TCP acceptor on 40921 by default** (`PORT 40921`,
  `src/streamer.cpp:6`; bound at `:88-90`, accepted at `:102`), matching gen-B's `ep_conf`
  which also says `tcp` for both video and audio (`config.py:143`, `:146`).
* `VIDEO_STREAMER_ALLOW_TCP` (`src/streamer.cpp:8`) is a **dead macro** — defined as `false`,
  never referenced anywhere else in the tree, so it gates nothing.
* `udp_video_stream` defaults to `false` (`include/robomaster.hpp:21`) and nothing in the
  sim sets it (`src/robomaster.cpp:38` just forwards it). In UDP mode the streamer **binds
  local port 11111** (`UDP_PORT 11111`, `src/streamer.cpp:7`; constructor `:112-121`) and
  sends *to* `client:40921` (`start_socket`, `:127-130`) — i.e. the client must listen on
  40921, not connect to it.
* `StreamCtrl::answer` only acts on `ctrl == 2` (video); `ctrl == 1` and `ctrl == 3` are
  ignored, so audio never streams (`command_messages.hpp:927-952`). The destination it uses is
  `cmd->sender_endpoint()` — the source address of the **most recent datagram** on the command
  socket (`:941`, `src/server.cpp:53`) — not the IP announced in `0x3f/0xd4` and not the
  endpoint pinned for telemetry pushes (§4 step 2).
* In TCP mode that address is ignored anyway: `start_socket` arms **one** `async_accept` on
  40921 and only sets `active` once a client connects (`src/streamer.cpp:100-108`). So the
  driver must send `0x3f/0xd2` *first*, then connect — and because nothing re-arms the
  acceptor, a dropped connection needs another `0x3f/0xd2`.
* `DEFAULT_BITRATE 200000` (`include/streamer.hpp:14`).
* Audio (40922) is expected by the SDK (`config.py:146`) and **never opened by the sim** —
  there is no audio streamer class in the tree at all.

---

## 10. Gotcha checklist before blaming the robot

Each of these is a place where a plausible-looking driver is wrong, with the source that
proves it.

| # | trap | how to get it right |
|---|---|---|
| 1 | **Wheel speeds get negated twice** — once by the SDK, once by the robot/sim | apply exactly one: pack `w1, -w2, -w3, w4` (§5.2) |
| 2 | **`z` in `0x3f/0x21` is deg/s, not rad/s** | ±600 deg/s (`util.py:142`, sim `command_messages.hpp:585`) |
| 3 | **`0x3f/0x25` speed caps are affine-encoded**, not raw | `160*v-70` and `10*w` (§5.3) |
| 4 | **Actuation needs SDK mode.** The sim does not enforce it, hardware does | send `0x3f/0xd1 = 0x01` first, and re-send after every reconnect |
| 5 | **Heartbeat or the session dies.** 3 s of silence = `unconnect()` | keep `0x3f/0xd5` at 1 Hz; assume subscriptions and actions are gone after a gap |
| 6 | **Reconnecting cancels motion.** `add_subscriber_node` calls `stop_actions()` | re-issue any action *after* the vbus node, never before |
| 7 | **`0x3f/0x21` is declared PUSH by gen-B**, so the SDK never waits for its ACK | do not block on it; send `attri 0x40` if you want confirmation |
| 8 | **No client-side watchdog on the wire.** `drive_speed(timeout=…)` is a local timer | send your own 10 Hz keepalive and an explicit zero at the end (`rm_move.py drive`) |
| 9 | **Host IDs are 8-bit packids with a 3-bit index** | use `x00–x07`; 908 decodes as 900, unknown senders are silently dropped (§2.3) |
| 10 | **The vbus `node_id` is the packid byte**, not the host id | `0xc9`, not `906` (`dds.py:272`) |
| 11 | **The sim never checks crc16** | do not conclude your CRC code is right because the sim accepted the frame (§3) |
| 12 | **An ACK is not proof of actuation.** The sim ACKs hardware it was not built with | check the payload `retcode`/`accept`, and read telemetry to confirm motion (§7.4 of `12_sdk_api_map.md`) |
| 13 | **`0x3f/0x26` looks real but is dead** | use `0x3f/0x20` for wheel speeds (`12_sdk_api_map.md` §8 item 2) |
| 14 | **`0x3f/0xd4`'s reply port is meaningless** — the robot does not pick a port | bind the port you announced yourself (§4 step 1) |
| 15 | **Push destination is pinned once, by `0x48/0x01`** | keep sending from that same socket; rebinding, restarting the client, or NAT re-mapping after the handshake silently sends telemetry to the stale endpoint (§4 step 2) |
| 16 | **`0x3f/0xd1` reply is one byte**; `0x3f/0xd4`'s is `retcode, state, ip[4]` | parse per-opcode, not by a shared header |
| 17 | **ACK bytes are not comparable across generations**: firmware `0xc0`, sim `0x80`, and a no-ack request gets an unflagged `0x20` reply | test bit 7 (`is_ack`) only; send `attri 0x40` when you want a correlatable reply (§3, `12_sdk_api_map.md` §8 item 21) |
| 18 | **Action progress is not a vbus push** — it is a plain `0x3f/0x2a` / `0x3f/0xb1` frame with `is_ack = 0` | decode those opcodes by themselves; match `action_state` on 0/1/2 and treat anything else as terminal (gen-B masks `& 0x3` on the gimbal path, so the sim's `6` stopped reads as `2` failed) (§6) |
| 19 | **Video: the stream socket is armed by the command, not by the handshake** — one `async_accept`, `active` only after you connect, target = last datagram's source | send `0x3f/0xd2` first, then connect to 40921; re-send `0x3f/0xd2` after any drop, and send it from the socket you want the stream to land on (§9) |
| 20 | **The action reply's `accept` byte cannot tell "refused" from "already finished"** — the sim assigns a 3-valued code to a `bool` on every movement opcode | treat non-zero as a generic failure and confirm the outcome from the push's `action_state` instead (§6, `12_sdk_api_map.md` §8 item 24) |

---

## 11. The driver in this repo

[`../tools/rm_move.py`](../tools/rm_move.py) — stdlib only, no DJI SDK, no ROS. It reuses
[`duml_codec.py`](../tools/duml_codec.py) for framing/CRC and
[`duml_crc_tables.py`](../tools/duml_crc_tables.py) for the CRC-8/CRC-16 tables.

```
./rm_move.py --robot 192.168.2.1 handshake        # 0xd4 -> 0x48/0x01 -> 0xd5 -> 0xd1
./rm_move.py --robot 192.168.2.1 frames           # print the note's frames, send nothing
./rm_move.py --robot 192.168.2.1 drive 0.3 0 -30 --secs 2   # 10 Hz keepalive, then stop
./rm_move.py --robot 192.168.2.1 move 0.3 0 0     # one velocity frame (SDK mode on first)
./rm_move.py --robot 192.168.2.1 wheels 200 200 200 200
./rm_move.py --robot 192.168.2.1 pos 1.0 0 90 --xy-speed 1 --z-speed 60
./rm_move.py --robot 192.168.2.1 gimbal -10 45 --speed 120 ; ./rm_move.py … recenter
./rm_move.py --robot 192.168.2.1 led 255 0 128 ; ./rm_move.py … fire --times 3
./rm_move.py --robot 192.168.2.1 subscribe velocity,position --hz 10
./rm_move.py --robot 192.168.2.1 watch 5          # decode 0x48/0x08 pushes
./rm_move.py --robot 192.168.2.1 info             # 0x00/0x01 version + 0x00/0x51 SN
./rm_move.py --unix enable                        # same frames over the message bus
./rm_move.py --robot 1.2.3.4 --dry-run move 0.3 0 -45   # print frames, send nothing
```

Design notes:

* Sequence numbers count **10000 → 20000** and wrap, like gen-B
  (`protocol.py:48-49`); replies are matched on `seq` + opcode.
* Every actuating subcommand sends `0x3f/0xd1 = 0x01` first and starts the 1 s heartbeat
  thread, so each invocation is self-contained.
* `--dry-run` prints frames without opening a socket — that is how the layouts in this note
  were produced and how they can be re-checked without a robot.
* `frames` emits the fixed 11-frame sequence used as this note's examples, so every hex
  string quoted here is regenerable; the two frames in §3 come from the live capture in
  `README.md` instead.
* `drive` is the safe movement path: it re-sends the velocity frame at 10 Hz for `--secs`
  and finishes with an explicit zero, which is what gen-B's `drive_wheels`/`drive_speed`
  loop does client-side.

[`../tools/check_rm_payloads.py`](../tools/check_rm_payloads.py) is the conformance test:
it imports the real SDK (`--sdk <path>/src`) and compares each of its `pack_req()` outputs
with ours, plus the progress-push decoder against its `unpack_resp()` — 25 checks, 0 failures
against `dji-sdk/RoboMaster-SDK` master. Run it after touching any builder or decoder in
`rm_move.py`.

---

## 12. What is actually verified here

| claim | status | basis |
|---|---|---|
| frame header, CRC-8, CRC-16, `attri` bits | **VERIFIED** | gen-A `duml_codec` equivalent, sim `ResponseT::encode_msg`, live frames (`README.md`) |
| the two live frames in §3 | **VERIFIED** | captured on-device over the message bus |
| every payload layout in §4–§8 | **VERIFIED** | gen-B packer ≡ sim decoder, and `check_rm_payloads.py` ≡ DJI's packer |
| subject UUID table | **VERIFIED** | gen-B `dds.py:61-80` ≡ sim `command_subjects.hpp` |
| affine speed encoding in `0x3f/0x25` | **VERIFIED** | gen-B `chassis.py:59,67` ≡ sim `command_messages.hpp:397,399` |
| sim ports 20020/30030, UDP-only, 3 s heartbeat, `connected` set by `0x48/0x01` | **VERIFIED** | sim source, cited inline |
| sim video: `ctrl == 2` only, TCP-40921 default with a one-shot accept, UDP mode binds 11111 → client 40921, dead `VIDEO_STREAMER_ALLOW_TCP` | **VERIFIED** | sim `src/streamer.cpp:6-8,36-42,88-90,100-130`, `command_messages.hpp:927-952` |
| action progress push layout (9 bytes) and the `action_state` enum | **VERIFIED** | gen-B `protocol.py:1292-1297`, `:1438-1443` ≡ sim `action.hpp:63-72`, `:234-243`; enum `gimbal.py:71-80` ≡ `robot/action.hpp:14-22`; our decoder pinned by `check_rm_payloads.py` |
| gen-B's `attri` is always `0x40`/`0x00` because `pack` writes `_neek_ack` | **VERIFIED** (source fact) | `protocol.py:248,251,266` |
| sim's action-reply `accept` is a `bool`, so `accept_code`'s `2` collapses to `1` | **VERIFIED** | sim `command_messages.hpp:21-35` vs `:403`, `:1559`, `:1627` (`uint8_t` only at `:814`) |
| sim does not verify crc16 | **VERIFIED** | `rmsim/src/protocol.cpp:133-161` |
| reply `attri` differs: firmware `0xc0`, sim `0x80` | **VERIFIED** (one live frame) | `README.md` capture vs sim `include/protocol.hpp:26-33` |
| **the network handshake sequence end-to-end** | **INFERENCE** | gen-B source only; never observed on the wire |
| port 20020 is the real robot's command port | **INFERENCE** | gen-B constant + sim; 20212 seen listening on hardware and unexplained (`12_sdk_api_map.md` §8 item 8) |
| TCP transport path | **INFERENCE** | gen-B only; the sim cannot serve it |
| real firmware rejects actuation without SDK mode | **INFERENCE** | `README.md` open item; never exercised on hardware |
| real firmware checks crc16 | **GUESS** | nothing observed either way |
| video/audio endpoint behaviour on hardware | **INFERENCE** | gen-B only |

To promote the INFERENCE rows, the cheapest experiments against a real S1 in AP mode are,
in order: `rm_move.py --robot <ip> -v handshake` (confirms 30030 → 20020 and the reply
layouts), then `led` (harmless, visible, no motion), then `drive`. `--dry-run` gives the
expected bytes to compare against.
