# 13. Driving the robot from a raw socket

Operational companion to [`12_sdk_api_map.md`](12_sdk_api_map.md). That note is the
**reference** (API → opcode → sim support); this one is the **how-to**: which socket to
open, which frames to send, in what order, with the exact bytes for each step, and what
goes wrong. [`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) distils both into a
**language-neutral contract** — raw ports, per-opcode payload structs and data contracts
with no SDK class names — which is the file to implement against on a new platform.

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
each individual frame is VERIFIED at byte level. `README.md` formerly listed TCP 20212 as
"RoboMaster SDK TCP (not listening)"; that row has been **removed** — a `connect()` sweep
shows 20212 closed. The **20020 vs 20212** question is closed: neither port is served, and
`16_route_table.md` §16.4 shows why (no route item for either exists in `dji.json`).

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

**Hardware-verified actuation over the bus (2026-11-28, fw 00.06.0521, STA).**
Full control + telemetry loop proven through a UDP↔bus bridge
(`robomaster_web/tools/duml_bus_bridge.py`, bound to 906, relaying to 0x900):

* **The receiver byte selects the FC-side dispatcher.** The network proxy (when it
  exists) rewrites receivers, so gen-B can send everything to `0x09`; on the raw bus
  you must address the device host itself, exactly as the deployed gen-A SDK does
  (`rm_module.py` `set_default_receiver`): chassis **306** (`3f/19/20/21/25`),
  gimbal **400** (`3f/b0/b2`, `04/0c/0d`), gun **2300** (`3f/51`). With receiver
  900 these commands get a 1-byte ack `0xe0` = `DUSS_MB_RET_INVALID_CMD`
  (`duml_cmdset.py:166`) and nothing moves. Proxy-side commands (`3f/d1`, `3f/46/47`,
  `3f/33` LEDs, `3f/55` gun LED, `48/*` vbus) *do* belong to 900.
* **The chassis must be put in SDK work mode first**: `3f/19` payload `u8 1` to 306
  (`rm_ctrl.py:355` `set_work_mode(chassis_sdk_mode)`). Until then `3f/20`/`3f/21`
  are silently ignored — no ack, no motion (VERIFIED: wheels idle before, mecanum
  rpm pattern `[+,-,-,+]` after).
* `3f/21` is never ACKed (gen-A sends it `NO_ACK_TYPE`, `rm_module.py:146`) — confirm
  motion via the `esc` telemetry rpm instead.
* Gimbal `3f/b0` with `coordinate=4` (YCPN) moves and acks `0000`; `04/0c`
  `GIMBAL_EXT_CTRL_ACCEL` velocity control works (receiver 400).

### 2.2 Network UDP — the path the public SDK uses (INFERENCE end-to-end)

> **VERIFIED ABSENT on fw 00.06.0521 (STA, 2026-11-28):** the robot binds *no* SDK
> network service — `/proc/net/udp` shows only 67/10607/ephemeral, and an fd→socket-inode
> sweep finds no owner for 20020/30030; TCP 40921/40922 never appear (40921 is
> INFERENCE-only in this repo's own notes). Enabling SDK mode over the bus (`3f/d1=1`,
> ack `00`) opens nothing. The table below describes gen-B/sim expectations, not this
> firmware; LAN access requires the on-device bridge of §2.1. The root cause is a config
> table, not a switch: `dji.json` has **no route item** for 20020/30030, so
> `rm_sdk_proxy`'s `find route item (prot: %d, port: %d)` can never succeed
> ([`16_route_table.md`](16_route_table.md) §16.4). The bridge-free alternatives are §2.3
> (USB CDC) and, for read-only telemetry, the blackbox log ports (`README.md` port table,
> `16_route_table.md` §16.2 — TCP 8916 streams records on connect with no auth).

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
| 20212 | **Closed — not a robot port at all.** `connect()` sweep (fw 00.06.0521, STA) shows it **closed**; no `dji.json` route item mentions it; no binary contains the literal. The earlier `README.md` row was unfounded and has been removed | `16_route_table.md` §16.2, §16.4 |

Robot addresses: **AP mode** `192.168.2.1` (`config.py:157` `ROBOT_DEFAULT_WIFI_ADDR`),
**RNDIS/USB** `192.168.42.2` (`config.py:156` `ROBOT_DEFAULT_RNDIS_ADDR`), **STA** —
discovered on the LAN (`scan_robot_ip`, `conn.py:65-110`).

**The sim's command channel is UDP-only** (VERIFIED): `Server` holds a
`boost::asio::ip::udp::socket` (`rmsim/include/server.hpp:70`, constructed UDP at
`src/server.cpp:16-21`) and both `Commands` (20020) and `Connection` (30030) derive from it
(`include/command.hpp:23`, `include/connection.hpp:10`). So `proto_type='tcp'` can *never*
attach to the sim — a client that works against the sim has never exercised the TCP branch
of gen-B's `BaseConnection.create()` (`conn.py:153-168`).

### 2.3 USB gadget serial `/dev/ttyGS0` — bridge-free, plain DUML, **verified on the wire**

`system_service.mb_route_table.system.28/29` (`dji_sys`'s table): `target: pc`,
`channel: uart`, `protocol: v1` (**unencrypted DUML framing**), `interface:
/dev/ttyGS0`, `baudrate: 8000000`, **`status: 1`**. The node exists
(`crw------- root root 245, 0`), the gadget function list is
`rndis,mass_storage,bulk,acm` (ACM present).

This is now **proven end to end** with `tools/probe_usb_cdc.py`: a USB-C cable from
a Mac to the S1's chassis USB port enumerates a CDC-ACM node (`/dev/cu.usbmodem1405`)
and the robot starts pushing DUML at us before we send a byte. Nothing is installed
on the robot, no session crypto, no auth. Frames are the §3 codec verbatim.

What the wire showed:

| observation | evidence |
|---|---|
| the host slot on this channel is **1000** (packid `0x0a`), plus **1001** (`0x2a`) | every unsolicited frame is addressed to receiver 1000 or 1001; a frame claiming sender 906 is ignored |
| the FC bus is directly reachable | `00/01` version broadcasts from `306` FC (`XW0607_FC_V2.0`), `400` gimbal (`GB16`), `2300` gun (`XW607_GUN_V3.0`), `2401`–`2406` the six ARM boards (`XW0607_ARM_V2.0`), `600` monitor (`00/0e`, 164 B ASCII), `801` → 1001 (`00/42`) |
| the mb router host is still **900** | `48/01`, `3f/d1`, `3f/33` all answered by sender 900, which reports itself as `DJI P1 HDVT` |
| actuation works | `3f/33` SYSTEM_LED_SET drove the LEDs green → blue → off, seen physically; `3f/b0` GIMBAL_MOVE_TO yaw 26.3° read back as **26.0°** from `gimbal_pos` telemetry, then `3f/b2` returned it to 0.0° |
| telemetry works | `48/03` subscriptions stream at the requested rate (measured 9.8 Hz for a 10 Hz subscribe) |
| the stream is byte-clean | 175 consecutive frames, zero CRC failures. The only artifact is entering mid-frame: the port always opens with one frame in flight, so the first discarded run is that frame's tail, not corruption |

Handshake that actually applies here — **not** the §2.2 network one. `3f/d4`
SET_SDK_CONNECTION is a proxy-transport step (it tells the router a UDP source
address) and is meaningless over serial; `48/01` takes **our own packid** as the
`node_id`:

1. `3f/d1` SET_SDK_MODE `1` → receiver 900
2. `3f/19` chassis work mode `1` → receiver 306 (bus-only, §2.1)
3. `48/01` VBUS_ADD_NODE `node_id = 0x0a` → receiver 900 (retcode `0x50` = already
   registered, treat as success)
4. `3f/d5` heartbeat at 1 Hz
5. `48/04` delete msg ids 1..N, then `48/03` subscribe → receiver 900

Receiver routing is the §2.1 table unchanged: vbus/proxy (`48/xx`), `3f/d1`,
`3f/33` LED and `3f/55` gun LED go to **900**; chassis cmds to **306**; gimbal
`3f/b0`/`3f/b2` to **400**; gun `3f/51` to **2300**. Sending `48/01` to 306 answers
retcode 2 and no pushes ever arrive.

Two vbus behaviours a client must handle, both measured:

- **Subscriptions outlive the host.** Unplugging the cable does not clear them. A
  later run that re-uses a msg id gets retcode **`0x23`** and the subscribe is
  silently ignored, so the client reads the *previous* run's subject under its own
  id. Delete the range first (`48/04` per id; retcode `0x05` = not bound, which
  is fine).
- **Only one host node is accepted.** `48/01` for a second node (`0x0b`) gets no
  reply at all, and its subscriptions produce nothing. One cable = one client.

Gimbal task semantics, which cost the most debugging time here. `3f/b0`/`3f/b2` are
**task-mode** commands (§6): byte 0 is `action_id`, a task handle the FC keys its
gimbal task on, and completion is reported out-of-band as `3f/b1`.

- Reusing an `action_id` whose task the FC still holds open answers ack `0000`
  (retcode 0, accept 0 = "will run") and then **does nothing** — no motion, and the
  `3f/b1` stream keeps reporting the *old* task (`percent` stuck around 97,
  `state 0` = running). Increment `action_id` per command, which is what DJI's SDK
  does; with fresh ids every move landed (26.3° commanded → 26.0° read back).
- `3f/b2` latches `gimbal_pos` flags bit 2 (`return_center`), after which the body
  reads `flags = 0x04`. `3f/b2` with `action_ctrl = 1` (cancel) clears it back to
  `0x00`; `04/0d` suspend/resume and `04/4c` do not — `04/4c` moves `option_mode`
  instead (`0x00`/`0x01`), and `3f/d1` off-then-on leaves `0x02`.
- `3f/b1` delivery on this channel is **not reliable**: the verified successful move
  produced no `3f/b1` at all, while a wedged one produced a stream of them. Use
  `gimbal_pos` telemetry as the success signal, not the task push.
- A move commanded well past the mechanical yaw range (the `3f/b1` yaw field swept
  monotonically through ±180° at the commanded 60°/s) left the gimbal ignoring both
  `3f/b0` and `04/0c` for a while; it recovered without a reboot, after a `3f/b2`
  cancel. **INFERENCE** on the recovery mechanism — the loss of response and the
  cancel are both VERIFIED, the causal link is not. Keep absolute targets inside
  ±150° and the problem does not appear.

Body sizes confirmed against §14's table: attitude 12, gimbal_pos 9, esc 36,
battery 10, tof 20, velocity 24, position 12, imu 24.

**Actuation over the gadget, command by command (2026-11-29, fw 00.06.0521, STA,
host `192.168.1.54` → `/dev/cu.usbmodem1405` 230400 8N1).** Everything §2.1 proved
on the bus also works on the cable, with the same receiver bytes (chassis 306,
gimbal 400) — but two things had to be measured rather than assumed:

* **`3f/19` chassis work mode is required here too.** A session with `48/01` →
  `3f/d1 = 1` and no `3f/19` accepted a 25 deg/s `3f/21` burst and moved nothing:
  `esc.rpm` stayed under 20, `attitude.yaw` unchanged. After `3f/19 = 1` (receiver
  306, ack `00`) the same frame turned the robot. The assumption that `3f/46`
  covers it — true of DJI's client, which never sends `3f/19` over the network
  path — does not hold on the gadget.
* **Two telemetry fields cannot confirm chassis motion.** `velocity.vgz` is
  published at 10 Hz with all six fields present and reports **`0.0` throughout a
  burst that moved `attitude.yaw` −14.1° → 91.1°** with `esc.rpm` peaking at 110
  (24 × `3f/21` z=90 deg/s at 20 Hz). And `chassis_mode` still reads
  `{misCurType: 0, sdkCurType: 0}` after a successful `3f/19`. So: prove motion
  with `esc.rpm` + `attitude.yaw`, never with `velocity`, and never treat
  `chassis_mode` as the work-mode readback.
* `3f/20` wheel targets of 60 rpm (20 frames at 20 Hz) produced `esc.rpm` peak 88
  against an idle baseline under 20; zeroing returned it under 20.
* **`attitude.yaw` drifts at a constant rate on a stationary robot.** 70 s with no
  command sent and `esc.rpm` idling at ±8: yaw fell 78.6° → 4.6°, i.e. −1.25°/s,
  linearly (78.6, 66.4, 53.9, 41.7, 29.2, 16.8, 4.6), while pitch and roll stayed
  inside ±5°. So the yaw field is gyro-integrated without a zero-rate correction,
  and there is no reset opcode. Fine as a relative measure over a few seconds —
  that is exactly how the rotation test above reads it — useless as a heading.
* Gimbal `3f/b0` relative pitch −10° @30 deg/s read back as `gimbal_pos.pitch`
  −3.4° → −13.4°, recenter returned it to −4.9°, both acked `0000` — consistent
  with the `action_id` rules above.
* **LED state is nowhere on the wire.** `3f/33` (six components, effects steady /
  breath / scroll) and `3f/55` gun LED were accepted and never nacked, and no
  subject reports LED state, so "no nack" is the strongest claim this protocol
  offers for an LED. **Not visually confirmed** — nobody was watching the robot
  during that run, so "the LEDs actually lit" is still unverified on this path.

Video is **not** available on this channel — the gadget also offers `rndis`, which
would give an IP link on Linux (macOS ships no RNDIS driver), but the camera stream
is not DUML and the robot still binds no SDK media port (§2.2). Full evidence in
[`16_route_table.md`](16_route_table.md) §16.5.

### 2.4 Addressing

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
step 4) **and** the chassis in SDK work mode — `0x3f/0x19` payload `u8 1` to receiver 306
(`rm_ctrl.py:355`; VERIFIED on hardware: without it the commands are silently ignored).
That prerequisite holds on **both** hardware paths — bus and USB gadget (§2.3) — even
though DJI's own client never sends `3f/19` and `3f/46` looks like it should cover it.
Over the raw bus they must also carry receiver **306**, not 900 (§2.1). Payload layouts
are **VERIFIED** — each is confirmed by a gen-B packer *and* a sim decoder.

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
* **Do not verify `z` with the `velocity` subject.** On 00.06.0521 `vgz` reads `0.0` in
  every push of a burst that turned the robot 105° (`attitude.yaw`) with `esc.rpm`
  peaking at 110 — the field is published and dead. Use `attitude.yaw` + `esc.rpm`
  (§2.3, VERIFIED).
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
* **The latch outlives the session that set it (2026-11-29, fw 00.06.0521, gadget).** With
  `z=90` fed at 20 Hz, the driver was SIGKILLed — no zero frame, no heartbeat, session dead.
  A fresh session 13 s later reported `esc.rpm` ≈ −35 on all four wheels (peak 48): still
  turning. So the 3 s heartbeat timeout tears down telemetry and SDK mode but **not** a
  latched speed, and a driver owes an explicit zero on its own way out. The same latch is
  why a client whose keepalive arrives slower than the driver's staleness window makes the
  chassis twitch: speed frame, driver zero, speed frame (§10 row 38).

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
1  u8    msg_id         our handle for this subscription (gen-B: 20..255)
2  u8    flags          bit0 timestamp, bit1 stop_when_disconnect
3  u8    sub_mode       0 = periodic
4  u8    sub_data_num   N
5  u64×N sub_uid_list   subject uuids, little-endian
   u16   sub_freq       Hz: 1 / 5 / 10 (gen-B also allows 20/50)
```

**One subject per request, and a fresh `msg_id` for each.** The wire format carries a count and a
list, but nothing on either side honours `N > 1`:

- gen-B always packs `sub_data_num = 1` and takes `get_next_subject_id()` per subject
  (`dds.py:271-278`), counting from 20 and wrapping at 255 (`dds.py:28-29`, `:157-162`). It then
  routes incoming pushes by comparing `msg_id` with the subject's id (`dds.py:201-206`), so
  `msg_id` *is* the client-side demultiplexer.
- The sim loops the list and calls `create_publisher(uid, request)` once per uid
  (`command.cpp:22-28`), but the publisher map is keyed `key_from(node_id, msg_id)` =
  `msg_id + 256*node_id` (`utils.hpp:386`) and filled with `emplace`, which never replaces an
  existing key (`command.cpp:169`). The second and later subjects are constructed and dropped,
  and the next line, `publishers[key]->start()` (`:170`), only restarts the topic that won the
  race, resetting its deadline. The reply still carries `retcode 0`, so the loss is silent.

Three subjects therefore cost three requests, `msg_id` 1, 2, 3:

```
48/03 10011 551c041bc9091b27404803c9010000019c00a449090002000a00cb65   velocity @ 10 Hz
48/03 10012 551c041bc9091c27404803c902000001ceceb7ee090002000a005d3b   position @ 10 Hz
48/03 10013 551c041bc9091d27404803c9030000010663986b090002000a00854f   attitude @ 10 Hz
```

(`python3 tools/rm_move.py frames`.) The multi-uid packing is still byte-correct —
`tools/check_rm_payloads.py` pins both the 1-uid and the 3-uid form against
`ProtoAddSubMsg.pack_req` — it simply does not work at either end.

Reply: `u8 retcode`, `u8 pub_node_id`, `u8 ack_sub_mode`, `u8 ack_msg_id`, `u32 ack_err_uid`
(`protocol.py:1826-1840`). The sim answers the same 8 bytes, `{0, pub_node_id, 0,0,0,0,0,0}`
(`subscriber_messages.hpp:59-61`), so the length is agreed on both sides. The sim never sets a
non-zero `retcode` in that reply, so a clean ACK proves only that the frame parsed.

The uuid table is identical in gen-B (`dds.py:61-80`) and the sim
(`include/command_subjects.hpp:14-31`) — **VERIFIED** by cross-check:

| subject | uuid | subject | uuid |
|---|---|---|---|
| Velocity | `0x0002000949a4009c` | GimbalBase † | `0x00020009f5882874` |
| Position | `0x00020009eeb7cece` | GimbalPos | `0x00020009f79b3c97` |
| AttiInfo | `0x000200096b986306` | Stick † | `0x0002000955e9a0fa` |
| Imu | `0x00020009a7985b8d` | MoveMode † | `0x00020009784c7bfd` |
| Battery | `0x000200096862229f` | Tof | `0x0002000986e4c05a` |
| Esc | `0x00020009c14cb7c5` | SaStatus | `0x000200094a2c6d55` |
| ChassisMode | `0x000200094fcb1146` | Sbus | `0x0002000988223568` |
| Servo | `0x000200095f0059e7` | Pinboard | `0x00020009eebb9ffc` |
| Arm | `0x0002000926abd64d` | Gripper | `0x00020009124d156a` |

† uuid only. gen-B lists all 18 uuids (`dds.py:61-80`) but ships 15 subject classes, and the sim
registers 15 structs (`command.cpp:92-106`): GimbalBase, Stick and MoveMode exist nowhere except
the uuid comment (`command_subjects.hpp:15`, `:28`, `:29`). The request is accepted, then
`create_publisher` bails out with `Unknown subject uid` (`command.cpp:163-165`) and no push ever
arrives.

### 8.2 Read the pushes — `0x48/0x08` `PUSH_PERIOD_MSG`

Pushes arrive unsolicited, `attri 0x00`, `is_ack = 0`, `need_ack = 0`
(`rmsim/include/subscriber_messages.hpp:93-115`). Payload:

```
0  u8  sub_mode        echoed from our 0x48/0x03
1  u8  msg_id          echoed from our 0x48/0x03, the only field that names the subject
2…    subject data
```

Two consequences of "echoed from the request". The sim builds the push from the stored
`AddSubMsg::Request` (`subscriber_messages.hpp:97-101`) and the base `ResponseT(request)` also
copies the request's `seq_id` (`rmsim/include/protocol.hpp:36-42`), so **every push of one
subscription carries the same sequence number**: never de-duplicate on it. And because `msg_id` is
the only subject identifier on the wire, gen-B dispatches on exactly that (`dds.py:201-206`), so a
reused `msg_id` is unrecoverable ambiguity rather than a cosmetic clash.

Cadence, from the sim (`rmsim/src/topic.cpp`): `start()` sets `deadline = 0.0f` (`:20-26`), so the
first push lands on the next `do_step` rather than one period later; `do_step` then runs
`while (deadline <= 0) { deadline += 1.0f/request.sub_freq; publish(); }` (`:5-16`), which emits a
burst to catch up after any stall. `sub_freq` is a divisor on both sides, so `0` means "never
publish", not "default": gen-B uses 1/5/10/20/50 and defaults to 10 (`dds.py:274`,
`protocol.py:2305`).

Subject bodies: the sim's `encode()` (every bare citation below is
`rmsim/include/command_subjects.hpp`) and gen-B's `decode()` agree on all fifteen layouts, which
makes this table **VERIFIED** by cross-check; `tools/check_rm_payloads.py` decodes one buffer per
subject with both sides. Sizes are the payload after the 2-byte header.

| subject | B | wire layout, little-endian unless noted | what the numbers mean |
|---|---|---|---|
| Velocity | 24 | `f×6` vgx vgy vgz vbx vby vbz | m/s, then deg/s. The sim negates both y terms and hard-writes the two angular terms to 0 (`:33-34`, `:69-79`); gen-B clamps x/y to ±3.5 and rounds the z terms to whole deg/s inside `decode()` (`chassis.py:205-212`) |
| Position | 12 | `f×3` x y yaw | x, y in metres. gen-B expects yaw in 0.1° (`CHASSIS_POS_Z_SUB_CHECKER` scale 10, `chassis.py:112-114`, `util.py:130`) but applies that only in `data_info`, not in `decode()`; the sim writes a constant 0.0, because `from_robot(Pose2D)` forces the angular term to zero (`:36-37`, `:97-101`) |
| AttiInfo | 12 | `f×3` yaw pitch roll | degrees, with yaw and pitch negated (`:39-43`, `:120-125`); gen-B rounds to 2 dp and clamps all three to ±180 inside `decode()` (`chassis.py:137-141`) |
| Imu | 24 | `f×6` acc_x acc_y acc_z gyro_x gyro_y gyro_z | acc in g (the sim divides by 9.81, `:218-220`) and negates y and z (`:239-241`); gyro in **rad/s**, also y and z negated (`:243-245`), whatever the `[deg/s]` comment above the fields claims (`:223`) and the `CHANGED: now in radians` note in `update()` (`:242`) |
| Esc | 36 | `i16×4` rpm, `i16×4` angle, `u32×4` timestamp, `u8×4` state | rpm in -8192..8191, angle 0..32767 ≈ 0..2π, timestamp 600 units ≈ 1 s, state always 0 (`:145-172`, `:208-211`); order RF, LF, LR, RR with LF and LR negated for both speed and angle (`:198-206`), the same double negation as `0x3f/0x20`, so the angle field goes negative despite its 0..32767 comment |
| Battery | 10 | `u16` adc, `i16` temp, `i32` current, `u8` percent, `u8` | the 10th byte is a constant 1 in the sim (`:327`); gen-B decodes it into a local named `recv` and throws it away (`battery.py:81-83`). The sim's four values are hard-coded dummies (`:331-337`) |
| ChassisMode | 2 | `u8` mis_cur_type, `u8` sdk_cur_type | the sim pins the first to 0 and puts `Robot::Mode` in the second, whose own comment says 8 when stopped and 5 when moving (`:128-141`) |
| Sbus | 33 | `u8` connect_status, then `i16×16` channels | the sim `reinterpret_cast`s an uninitialised `int16_t[16]` straight into the buffer (`:300-305`) and its `update()` only sets `connect_status = 0` (`:307-310`), so those 32 bytes are whatever the object happened to hold |
| Servo | 17 | `u8` bit i = servo i valid, then `u16×4` speed, `u16×4` angle | gen-B re-reads byte 0 as `_recv` and unpacks the 16-bit fields **signed** (`servo.py:43-49`); the sim writes them unsigned (`:381-390`) and drives servos 0-1 only (`:392-401`) |
| Arm | 9 | byte 0 unused, then `u32` pos_x, `u32` pos_y | millimetres (1000 × metres, `:362-366`); byte 0 is allocated and left zero, and both sides skip it, gen-B by unpacking `buf[1:]` (`robotic_arm.py:51-52`) |
| Gripper | 1 | `u8` status | 0 normal, 1 opened, 2 closed, which is gen-B's own mapping (`gripper.py:36-45`); the sim forwards `robot->gripper.get_status()` (`:347`) |
| GimbalPos | 9 | `i16×4` yaw_ground, pitch_ground, yaw, pitch, then `u8` flags | all four in 0.1° (the sim writes `-round(rad2deg(10 * attitude))`, `:470-477`); byte 8 is `(return_center << 2) \| option_mode`, which the sim's `update()` never sets, and gen-B reads `option_mode` unshifted (`gimbal.py:153-161`) |
| Tof | 21 | 4 × (`u8` cmd_id, `u8` direct, `u8` flag, **big-endian** `u16` distance) | millimetres; the only big-endian field in the protocol, and both sides hand-assemble it (`sensor.py:45-50` vs `:422-423`). The sim allocates `4*5+1` bytes and never writes the last one (`:417`). An active sensor is `cmd_id 20`, `direct 65`, `flag 0xFF`, and a negative reading becomes `flag 0x0` with distance 65534; an inactive one is all zeros, and slots past the robot's reading count are never written at all (`:430-446`) |
| SaStatus | 2 | bit-packed flags | byte 0: static, up_hill, down_hill, on_slope, is_pick_up, slip, impact_x, impact_y; byte 1: impact_z, roll_over, hill_static (`:269-274`). The sim computes only static/hill/slope/roll_over, so the other five bools are uninitialised (`:255-268`, `:276-292`) |
| Pinboard | 36 | 6 × (`u8` io0, `u8` io1, `u16` ad0, `u16` ad1) | gen-B reads the ad pairs unsigned (`sensor.py:71-76`) while the sim writes them as `int16_t` 548 with io pinned to 0 (`:483-498`) and logs "AdapterSubject has dummy values" from `update()` (`:500-502`) |

Four traps run through that table:

- **gen-B rewrites what it decodes.** `UnitChecker.proto2val` (`util.py:82-86`) divides by the
  checker's `scale` and rounds, and it runs *inside* `decode()` for attitude, velocity, imu and
  gimbal atti. A driver that wants the bytes the robot actually sent has to skip that layer, which
  is what `tools/rm_move.py` does.
- **The two references disagree about units.** Position yaw: gen-B expects 0.1°, the sim sends a
  constant zero. Imu gyro: the sim's comment says deg/s, its code writes rad/s.
- **Fields nobody initialises.** SBUS channels, five SaStatus flags and GimbalPos byte 8 are never
  written by the sim's `update()`, so they are stale memory and can change from push to push.
- **One field is big-endian.** ToF distance is `buf[i*5+3]*256 + buf[i*5+4]` on both sides, the
  only multi-byte value in the whole protocol that is not little-endian.

### 8.3 Unsubscribing / teardown

`0x48/0x04` `VBUS_DEL_MSG` removes one subscription. Its payload is **3 bytes and starts with
`sub_mode`**, unlike `0x48/0x03` which starts with `node_id`: `u8 sub_mode`, `u8 node_id`,
`u8 msg_id` (gen-B `ProtoDelMsg`, `protocol.py:1770-1793`; sim `DelMsg`,
`subscriber_messages.hpp:68-79` — both agree, so a `[node_id, msg_id]` pair is wrong on
both). The sim erases exactly one map entry, `publishers[key_from(node_id, msg_id)]`
(`command.cpp:173-176`), so with one subject per `msg_id` you need one delete per subject.
Reply is a single `u8 retcode`. `0x48/0x02` `VBUS_NODE_RESET` (`u8 node_id`) tears the
whole node down — the sim treats it as `unconnect()` (`12_sdk_api_map.md` §2 step 8).

Two teardowns happen without any delete from you, and both are silent: `0x3f/0xd1 = 0`
(SDK mode off) runs `set_enable_sdk(false)`, which calls `publishers.clear()`
(`command.cpp:147-158`), and the 3 s heartbeat gap runs `unconnect()`, which does the same
(`:207-216`). `tools/rm_move.py` builds the delete frame (`p_del_sub`, pinned by
`check_rm_payloads.py`) but sends no subcommand that uses it — its subscriptions simply end
when its heartbeat thread stops and the sim times out.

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
| 13 | **On the raw bus the receiver byte is the dispatcher** — 900 answers `0xe0` for actuation cmds | address the device host: chassis 306, gimbal 400, gun 2300 (§2.1, VERIFIED) |
| 14 | **Drive cmds are ignored (no ack!) unless chassis work mode = SDK** | send `0x3f/0x19 = 0x01` to 306 after connecting (VERIFIED: wheels idle before, spin after) |
| 13 | **`0x3f/0x26` looks real but is dead** | use `0x3f/0x20` for wheel speeds (`12_sdk_api_map.md` §8 item 2) |
| 14 | **`0x3f/0xd4`'s reply port is meaningless** — the robot does not pick a port | bind the port you announced yourself (§4 step 1) |
| 15 | **Push destination is pinned once, by `0x48/0x01`** | keep sending from that same socket; rebinding, restarting the client, or NAT re-mapping after the handshake silently sends telemetry to the stale endpoint (§4 step 2) |
| 16 | **`0x3f/0xd1` reply is one byte**; `0x3f/0xd4`'s is `retcode, state, ip[4]` | parse per-opcode, not by a shared header |
| 17 | **ACK bytes are not comparable across generations**: firmware `0xc0`, sim `0x80`, and a no-ack request gets an unflagged `0x20` reply | test bit 7 (`is_ack`) only; send `attri 0x40` when you want a correlatable reply (§3, `12_sdk_api_map.md` §8 item 21) |
| 18 | **Action progress is not a vbus push** — it is a plain `0x3f/0x2a` / `0x3f/0xb1` frame with `is_ack = 0` | decode those opcodes by themselves; match `action_state` on 0/1/2 and treat anything else as terminal (gen-B masks `& 0x3` on the gimbal path, so the sim's `6` stopped reads as `2` failed) (§6) |
| 19 | **Video: the stream socket is armed by the command, not by the handshake** — one `async_accept`, `active` only after you connect, target = last datagram's source | send `0x3f/0xd2` first, then connect to 40921; re-send `0x3f/0xd2` after any drop, and send it from the socket you want the stream to land on (§9) |
| 20 | **The action reply's `accept` byte cannot tell "refused" from "already finished"** — the sim assigns a 3-valued code to a `bool` on every movement opcode | treat non-zero as a generic failure and confirm the outcome from the push's `action_state` instead (§6, `12_sdk_api_map.md` §8 item 24) |
| 21 | **`sub_data_num` is a decoy** — one subject per `0x48/0x03`. gen-B always sends 1, and the sim's publisher map is keyed `(node_id, msg_id)` and filled with `emplace`, so extra uuids are dropped while the reply still says `retcode 0` | send one request per subject, each with its own `msg_id`, and confirm pushes actually arrive before believing the ACK (§8.1) |
| 22 | **Three uuids in the table are dead ends** — GimbalBase, Stick, MoveMode have no decoder in gen-B and are not registered by the sim, which logs `Unknown subject uid` and never pushes | subscribe only the 15 registered names; a clean subscribe reply is not evidence the subject exists (§8.1) |
| 23 | **`sub_freq` is a divisor, not a rate limit** — `0` means "never publish", and the sim's `while (deadline <= 0)` loop emits a catch-up burst after any stall, with the first push immediate rather than one period later | send a non-zero Hz (1/5/10/20/50) and do not infer a dropped sample from a burst (§8.2) |
| 24 | **Push frames reuse the subscribe request's `seq_id`**, and `msg_id` is the only field naming the subject | never de-duplicate pushes by sequence number; never reuse a `msg_id` for two subscriptions (§8.2) |
| 25 | **gen-B's `decode()` rewrites the numbers** — `UnitChecker.proto2val` scales, rounds and clamps inside the decoder (atti ±180, velocity x/y ±3.5, gyro to whole deg/s, gimbal 0.1°), and the position subject applies its checkers only in `data_info` | if you need the bytes the robot sent, decode them yourself instead of reading SDK properties (§8.2) |
| 26 | **The two references disagree on two units** — position z: gen-B scales it by 0.1, the sim writes `pose.z` (0 for a ground robot); IMU gyro: the field comment says deg/s, the code writes rad/s | trust code over comments, and cross-check any third source before copying a unit (§8.2) |
| 27 | **Some push fields are never written** — SBUS's 16 channels, five SaStatus flags, GimbalPos byte 8 and the ToF trailing byte are uninitialised in the sim, so they drift between pushes | do not treat those fields as state, in the sim or in a fixture you record from it (§8.2) |
| 28 | **ToF distances are big-endian** — the only big-endian field in the protocol, and the payload is 21 bytes, not 20 | hand-assemble `buf[i*5+3]*256 + buf[i*5+4]` and size the ToF buffer at 21 (§8.2) |
| 29 | **`0x3f/0xd1 = 0` kills your subscriptions, silently** — the sim's `set_enable_sdk(false)` calls `publishers.clear()` | re-subscribe after disabling SDK mode, and never send `0x3f/0xd1 = 0` as a "polite logout" while you still want telemetry (§8.3) |
| 30 | **`action_id` is a task handle, not padding** — on hardware, reusing one the FC still holds open acks `0000` and moves nothing, while `3f/b1` keeps reporting the old task at `percent≈97 state=0` | increment `action_id` on every `3f/b0`/`3f/b2`/`3f/25`, and send the previous one with `action_ctrl = 1` if you need to take control back (VERIFIED, §2.3) |
| 31 | **`3f/b2` latches `gimbal_pos` flags bit 2** (`return_center`, body byte 7 → `0x04`) and `04/0d`/`04/4c` do not clear it | clear it with `3f/b2` at `action_ctrl = 1`; read the flag byte as state, not as noise (§2.3) |
| 32 | **`3f/b1` is not a reliable success signal on the USB CDC channel** — a verified successful move produced none, a wedged one streamed them | close the loop on `gimbal_pos` telemetry instead (§2.3) |
| 33 | **`velocity.vgz` is a dead field on 00.06.0521** — present in every push, `0.0` while the robot turns | confirm a rotation with `attitude.yaw` and `esc.rpm` (§2.3, VERIFIED) |
| 34 | **`chassis_mode` does not read back `3f/19`** — `sdkCurType` stays `0` after an acked work-mode call that demonstrably enabled drive | confirm work mode by moving a wheel and reading `esc.rpm`, not by the subject (§2.3, VERIFIED) |
| 35 | **Nothing reports LED state** — `3f/33`/`3f/55` are write-only on this protocol | the only check is your eyes; a nack-free send proves framing, not light (§2.3, VERIFIED) |
| 36 | **`attitude.yaw` drifts at a constant rate while the robot sits still** — 70 s of no commands, no wheel rpm, and yaw fell 78.6° → 4.6° at a steady −1.25°/s (pitch/roll stayed within ±5°); there is no yaw-reset opcode in the protocol | use `attitude.yaw` as a *relative* rotation measure over seconds, never as a heading, and never home on it (§2.3, VERIFIED) |
| 37 | **a latched `3f/21` outlives the session that sent it** — SIGKILL the driver mid-command (no zero frame, no heartbeat) and a fresh session 13 s later still reported `esc.rpm` ≈ −35 on all four wheels: the robot was still turning. Heartbeat teardown clears telemetry and SDK mode, not speed | zero the velocity on your own way out (signal handler / close path). "The session died" is **not** a stop (§5.1, VERIFIED) |
| 38 | **a throttled client drives the robot in lurches** — a hidden browser tab fires its 50 ms keepalive in bursts of two or three and then not for a second, so the gateway's staleness zero lands between the client's speed frames: on the wire, three `3f/21` with `z=60.0`, a zero, three more. Headless Chromium reported `window:blur` + `visibilitychange:hidden` 50 ms after the first injected key event and its keepalive collapsed to 3 frames in 3 s | a page that cannot hold 20 Hz is not a controller: zero and refuse input while hidden, and have the gateway refuse non-zero speed after 3 staleness trips in 3 s (§5.1, VERIFIED) |
| 39 | **row 36's yaw drift is SDK-work-mode-specific, and the FC does not chase it** — with `3f/19`=1 (and identically while commanding `3f/21 (0,0,0)` at 20 Hz) `attitude.yaw` slid −1.36°/s; with `3f/19`=0 it held at −0.00°/s. In every probe phase `esc.rpm` stayed idle (p95 8 rpm, signed means ≈ 0). Post-drive soaks agree: ~7200 esc samples across drive-then-idle watches, **zero** sustained same-sign runs — the chassis never physically chases the drift (one transient same-sign burst ~3 min after a heavy session was seen once, cleared by a `3f/19` cycle, never reproduced; NOTES/17 §6b) | a `z=0` velocity command is not a heading hold, and a sliding `attitude.yaw` on screen is not a turning robot — confirm rotation with `esc.rpm`, not the yaw readout. Measure with `robomaster_web` `tools/drift-probe.ts` (VERIFIED 2026-11-30, NOTES/17) |
| 40 | **pushed `imu.gyro_z` is not the same signal in both work modes** — in fpv mode it reads the raw gyro bias (+1.35°/s, sd 0.08 on a still robot); in SDK mode it reads a looped signal (mean ≈ 0, sd ≈ 3°/s). Cross-checking a yaw slope against the SDK-mode `gyro_z` mean compares nothing | take the zero-rate gyro bias from a work-mode-0 phase, not from an SDK session (VERIFIED 2026-11-30, NOTES/17) |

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
./rm_move.py --robot 192.168.2.1 subscribe velocity,position --hz 10   # one 0x48/0x03 each
./rm_move.py --robot 192.168.2.1 watch 30         # decode 0x48/0x08 pushes by msg_id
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
* `frames` emits the fixed 13-frame sequence used as this note's examples, so every hex
  string quoted here is regenerable; the two frames in §3 come from the live capture in
  `README.md` instead.
* `drive` is the safe movement path: it re-sends the velocity frame at 10 Hz for `--secs`
  and finishes with an explicit zero, which is what gen-B's `drive_wheels`/`drive_speed`
  loop does client-side.
* Subject decoders return the **wire values**, not gen-B's scaled and clamped ones: that
  policy lives in the SDK's `UnitChecker` layer and disagrees with what the sim writes in two
  cases (position z, IMU gyro), so decoding the bytes yourself is the only reproducible option
  (§8.2).

[`../tools/check_rm_payloads.py`](../tools/check_rm_payloads.py) is the conformance test:
it imports the real SDK (`--sdk <path>/src`) and compares each of its `pack_req()` outputs
with ours, plus every receive-only path — the two action pushes and all 15 subject payloads —
against its `unpack_resp()` and `decode()`. 45 checks, 0 failures against
`dji-sdk/RoboMaster-SDK` master. Run it after touching any builder or decoder in
`rm_move.py`.

[`../tools/check_note_frames.py`](../tools/check_note_frames.py) guards the examples
themselves: it collects every frame-shaped hex string in this note and fails unless each one
is printed by `rm_move.py frames` or present in the `README.md` capture, so a hand-written or
stale frame cannot survive an edit.

---

## 12. What is actually verified here

| claim | status | basis |
|---|---|---|
| frame header, CRC-8, CRC-16, `attri` bits | **VERIFIED** | gen-A `duml_codec` equivalent, sim `ResponseT::encode_msg`, live frames (`README.md`) |
| the two live frames in §3 | **VERIFIED** | captured on-device over the message bus |
| every payload layout in §4–§8 | **VERIFIED** | gen-B packer ≡ sim decoder, and `check_rm_payloads.py` ≡ DJI's packer |
| subject UUID table | **VERIFIED** | gen-B `dds.py:61-80` ≡ sim `command_subjects.hpp:14-31` |
| all 15 registered subject payload layouts and sizes | **VERIFIED** | sim `encode()` ≡ gen-B `decode()`, one buffer per subject pinned by `check_rm_payloads.py` |
| one subject per `0x48/0x03`; extra uuids dropped by `emplace` on a `(node_id, msg_id)` key | **VERIFIED** (source fact) | sim `command.cpp:22-27`, `:161-171`, `utils.hpp:386`; gen-B `dds.py:271-278` |
| three uuid-only subjects (GimbalBase, Stick, MoveMode) | **VERIFIED** | 18 uuids but 15 classes in gen-B, 15 registrations in the sim (`command.cpp:92-106`, `command_subjects.hpp:15`, `:28`, `:29`) |
| push cadence: immediate first push, catch-up burst, `sub_freq = 0` never publishes | **VERIFIED** (sim behaviour) | `rmsim/src/topic.cpp:6-24`; never observed on hardware |
| pushes reuse the subscribe request's `seq_id` | **VERIFIED** (sim) | `protocol.hpp:36-42` + `subscriber_messages.hpp:97-101` |
| `0x3f/0xd1 = 0` and `unconnect()` both clear every subscription | **VERIFIED** (sim) | `command.cpp:147-158`, `:207-216`; `0x48/0x04` erases one entry at `:173-176` |
| gen-B scales/rounds/clamps inside `decode()` via `UnitChecker.proto2val` | **VERIFIED** (source fact) | `util.py:82-86`, `chassis.py:137-141`, `:205-212`, `gimbal.py:157-160` |
| uninitialised push fields (SBUS channels, SaStatus flags, GimbalPos byte 8, ToF tail) | **VERIFIED** (sim) | `command_subjects.hpp:255-274`, `:300-310`, `:417`, `:470-477` |
| affine speed encoding in `0x3f/0x25` | **VERIFIED** | gen-B `chassis.py:59,67` ≡ sim `command_messages.hpp:397,399` |
| sim ports 20020/30030, UDP-only, 3 s heartbeat, `connected` set by `0x48/0x01` | **VERIFIED** | sim source, cited inline |
| sim video: `ctrl == 2` only, TCP-40921 default with a one-shot accept, UDP mode binds 11111 → client 40921, dead `VIDEO_STREAMER_ALLOW_TCP` | **VERIFIED** | sim `src/streamer.cpp:6-8,36-42,88-90,100-130`, `command_messages.hpp:927-952` |
| action progress push layout (9 bytes) and the `action_state` enum | **VERIFIED** | gen-B `protocol.py:1292-1297`, `:1438-1443` ≡ sim `action.hpp:63-72`, `:234-243`; enum `gimbal.py:71-80` ≡ `robot/action.hpp:14-22`; our decoder pinned by `check_rm_payloads.py` |
| gen-B's `attri` is always `0x40`/`0x00` because `pack` writes `_neek_ack` | **VERIFIED** (source fact) | `protocol.py:248,251,266` |
| sim's action-reply `accept` is a `bool`, so `accept_code`'s `2` collapses to `1` | **VERIFIED** | sim `command_messages.hpp:21-35` vs `:403`, `:1559`, `:1627` (`uint8_t` only at `:814`) |
| sim does not verify crc16 | **VERIFIED** | `rmsim/src/protocol.cpp:133-161` |
| reply `attri` differs: firmware `0xc0`, sim `0x80` | **VERIFIED** (one live frame) | `README.md` capture vs sim `include/protocol.hpp:26-33` |
| **the network handshake sequence end-to-end** | **INFERENCE** | gen-B source only; never observed on the wire |
| port 20020 is the real robot's command port | **FALSIFIED on 00.06.0521** | live sweep: 20020/30030 closed, and `dji.json` has **no route item** for either, so `rm_sdk_proxy`'s `find route item (prot, port)` can never succeed (`16_route_table.md` §16.4). 20212 is closed too |
| TCP transport path | **INFERENCE** | gen-B only; the sim cannot serve it |
| actuation needs SDK/work mode set first | **VERIFIED on hardware** | `3f/19` work-mode call is a prerequisite on **both** hardware paths — bus (§2.1) and USB gadget (§2.3, where `3f/46` does *not* cover it) — and the **receiver byte is the FC dispatcher** (chassis `0x21`→306, gimbal `0xb0`→400, gun `0x51`→2300); wrong receiver → ack `e0` `INVALID_CMD` (§2.1, §16.5) |
| `velocity` reports the chassis yaw rate | **FALSIFIED on 00.06.0521** | `vgz` is `0.0` in every push of a burst that moved `attitude.yaw` 105° and peaked `esc.rpm` at 110; the other five fields are present (§2.3) |
| `chassis_mode` reads back the work mode you set | **FALSIFIED on 00.06.0521** | `{misCurType: 0, sdkCurType: 0}` after an acked `3f/19 = 1` that demonstrably enabled drive (§2.3) |
| any subject reports LED state | **FALSIFIED on 00.06.0521** | `3f/33` / `3f/55` accepted, no nack, and no subject carries it — visibility is the only check (§2.3) |
| the session dying stops a latched speed | **FALSIFIED on 00.06.0521** | SIGKILL mid-`3f/21`: a fresh session 13 s later still reported the wheels turning (`esc.rpm` ≈ −35 all four, peak 48). Heartbeat teardown is not a stop — zero it yourself (§5.1) |
| real firmware checks crc16 | **GUESS** | nothing observed either way |
| video/audio endpoint behaviour on hardware | **INFERENCE** | gen-B only |
| which subjects real firmware publishes, at what rate, with which units | **INFERENCE** | gen-B constants and sim defaults only; the sim's dummy and uninitialised fields say nothing about hardware |

To promote the INFERENCE rows, the cheapest experiments against a real S1 in AP mode are,
in order: `rm_move.py --robot <ip> -v handshake` (confirms 30030 → 20020 and the reply
layouts), then `led` (harmless, visible, no motion), then `drive`. `--dry-run` gives the
expected bytes to compare against.
