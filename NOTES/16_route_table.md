# 16. The mb route table — why the DJI app has a door and we don't

Everything in this note is from firmware **00.06.0521**, robot in **STA mode**
(`192.168.1.172`), unless marked otherwise.

The question that motivated it: the RoboMaster app controls the robot and streams
video over plain WiFi with nothing installed on the robot, so why does our portal
need an on-device bus bridge?  The answer is not crypto and not a watchdog — it is
**one config table**.

---

## 16.1 `/system/etc/dji.json` is the transport config, not just a log config

Every DJI daemon calls `duss_mb_create_route_table()` at startup and passes its own
section of `dji.json`.  Confirmed by symbol references in `dji_sys`, `dji_network`,
`dji_sw_uav`, `dji_hdvt_uav`, `dji_mb_ctrl`, and by the error strings
`Create route table fail! %d` / `duss_mb_create_route_table error: %d`.

Structure:

```
<service>_service
  └ mb_route_table
      └ <role>                 e.g. "system", "vt_sdr_mdl", "camera"
          ├ host, index        the LOCAL endpoint this table belongs to
          └ 1..N               numbered route items
```

A route item:

| field | meaning |
|---|---|
| `status` | `1` = enabled at startup, `0` = declared but **off** |
| `target`, `index` | the remote endpoint (a vbus host name + slot index) |
| `channel` | `local` \| `uart` \| `wl` \| `ip` \| `udt` |
| `protocol` | `logic` (in-process) or `v1` (real DUML framing) |
| channel object | the transport parameters (see below) |

| channel | object fields | what it is |
|---|---|---|
| `local` | `direct_host`, `index` | hop to another host slot inside the same router |
| `uart` | `interface`, `baudrate`, `parity`, `stopbit`, `wordlen` | a real serial port carrying DUML |
| `wl` | `interface`, `local_port`, `remote_address`, `remote_port`, `server`, `protocol`, sometimes `priority`/`flags` | a network socket carrying DUML |
| `ip` | `interface`, `local_port`, `remote_address`, `remote_port` | a fixed-peer TCP/UDP pair (RNDIS) |
| `udt` | as `wl` | UDT reliable-UDP (SDR radio link) |

The `wl.protocol` field selects the **framing/security profile**, and that is the
whole story: `dmp`, `dmp_v2`, `sw_proto`, `sw_v2_proto`, `tcp`, `udt`, `v1`.

**Config override (VERIFIED, strings):** `dji_sys` and `dji_hdvt_uav` both contain
`Found env DJI_JSON: %s` and `Use local json: %s`, so the table can be replaced by
environment variable without touching `/system` — but that requires restarting the
daemon with a modified environment, i.e. it is a robot modification.

All three copies of the file in this repo (`tools/dji.json`,
`robomaster_backup/system/etc/dji.json`, `ota_0801/dji.json`) are md5-identical:
`664de0ee50f0cf54bddba290e48b21b6`.

---

## 16.2 Live listener inventory (STA mode, no app connected)

`/proc/net/{tcp,tcp6,udp,udp6}` joined to socket inodes → owning process.  Run on
the robot with `/data/rmtools/shim/python`:

```python
import os, glob
own = {}
for fd in glob.glob('/proc/[0-9]*/fd/*'):
    try: tgt = os.readlink(fd)
    except OSError: continue
    if not tgt.startswith('socket:['): continue
    ino = tgt[8:-1]; pid = fd.split('/')[2]
    try: comm = open('/proc/%s/comm' % pid).read().strip()
    except IOError: comm = '?'
    own.setdefault(ino, (pid, comm))

def rows(path, proto):
    out = []
    try: lines = open(path).read().splitlines()[1:]
    except IOError: return out
    for ln in lines:
        f = ln.split()
        lip, lport = f[1].split(':'); rip, rport = f[2].split(':')
        out.append((proto, int(lport, 16), f[3], int(rport, 16), lip, f[9]))
    return out

allr = []
for p, path in (('udp', '/proc/net/udp'), ('udp6', '/proc/net/udp6'),
                ('tcp', '/proc/net/tcp'), ('tcp6', '/proc/net/tcp6')):
    allr += rows(path, p)
for proto, lport, st, rport, lip, ino in sorted(allr, key=lambda r: (r[0], r[1])):
    pid, comm = own.get(ino, ('-', 'NO-OWNER'))
    print('%-5s %-7d %-4s %-7d %-16s %-6s %s' % (proto, lport, st, rport, lip, pid, comm))
```

> **Methodological correction.** UDP has no `0A` (LISTEN) state, so filtering
> `/proc/net/udp` on `st == '0A'` returns *nothing* and looks like "the robot runs
> no UDP servers".  It does run them.  Filter on all rows and read `st == 07`
> (`TCP_CLOSE`, the normal state for an unconnected UDP socket).

Result:

| proto | port | owner |
|---|---|---|
| tcp | 21 | `busybox` (ftpd `-w /ftp`) |
| tcp | 22 | `dropbear` |
| tcp | 8905 / 8906 / 8907 / 8909 / 8910 / 8912 / 8913 / 8916 | `dji_monitor`, `dji_sys`, `dji_camera`, `dji_vision`, `dji_hdvt_uav`, `dji_network`, `dji_sw_uav`, `dji_blackbox` — blackbox log sinks |
| udp | 67 | `busybox` (udhcpd, AP mode leftover) |
| udp | **10607** | **`dji_sw_uav`** ← the app's door |
| udp | 44514, 53268, 53331, 53986 | `dji_camera` |

Closed (TCP `connect()` refused, UDP silent) — full sweep by
[`../tools/probe_robot_surface.py`](../tools/probe_robot_surface.py):
`20000 20001 20002 20212 22350 40921 40922 40923 8911` and UDP
`20020 30030 9001 39393`.

**The discovery broadcasts are alive.** UDP 40927 answers with the robot's serial
as a plain string (`159CG9B00504BN`).  So the SDK *discovery* subsystem runs; only
its *command* server is missing.

---

## 16.3 Every network route item in `dji.json` (31 rows)

Only the rows that matter, with `status` as shipped:

| service | role | target/idx | chan | port | interface | `wl.protocol` | status | live? |
|---|---|---|---|---|---|---|---|---|
| `vtair_service` | `vt_sdr_mdl` | mobile/0 | wl | **10607** | iwlan0 | `sw_v2_proto` | 1 | **yes** (`dji_sw_uav`) |
| `vtair_service` | `vt_sdr_mdl` | mobile/7 | wl | 10607 | iwlan0 | `sw_v2_proto` | 1 | (same socket) |
| `veair_service` | `veair` | mobile/0 | wl | 10607 | iwlan0 | `sw_proto` | 1 | — |
| `camera_service` | `camera` | mobile/0 | wl | 10607 | iwlan0 | `sw_proto` | **0** | — |
| `camera_service` | `camera_sdr` | mobile/0 | wl | 9001 | iwlan0 | `dmp` | 1 | no |
| `camera_service` | `camera_sdr_udt` | mobile/0, glass/0 | udt | →`192.168.41.2/3:5555` | iwlan0 | `udt` | 1 | no (SDR radio absent) |
| `download_service` | `download` | camera/7, camera/0 | ip | 20000 | usb0 | — | **0** | no |
| `download_service` | `download` | camera/7 | wl | 20002 | iwlan0 | `tcp` | 1 | no (fixed peer `192.168.1.3`) |
| `system_service` | `system` | camera/0, gimbal/0, camera/1 | ip | 20001 | usb0 | — | **0** | no |
| `system_service` | `system` | **pc/0, pc/1** | **uart** | — | **`/dev/ttyGS0` @ 8000000** | `v1` | **1** | see §16.5 |
| `system_service` | `system` | **pc/3** | **wl** | **22350** | iwlan0 | **`tcp`** | **0** | **no — declared, disabled** |
| `vtair_service` | `vt_sdr_fc` | vt_gnd, mobile, glass, rc, ve_gnd | wl | 0 | iwlan0 | `dmp_v2` | 1 | no |

Two things fall out of this table:

1. **There is no route item anywhere with `local_port` 20020 or 30030.** Not
   disabled — *absent*.  The SDK network service is not "switched off" on this
   firmware, it is **not in the config at all**.
2. The only `wl` route with a plain framing profile and a `pc` target is
   **TCP 22350**, and it ships with `status: 0`.

---

## 16.4 Why 20020/30030 can never appear (VERIFIED)

`dji_hdvt_uav` contains `dji/duml/service/hdvt/hdvt_uav/src/rm/rm_sdk_proxy.cpp`,
and its `.rodata` spells out the whole SDK-channel state machine:

```
rm_test: info control:%d, connect:%d, host: %d, port: %d, ip:%d.%d.%d.%d
rm_test: Find route item (prot: %d, port: %d) error: %d
rm_test: No route item found
rm_test: %s channel (prot: %d, port: %d)
rm_test: Already enabled channel (prot: %d, port: %d) channel:%s
rm_test: close last channel:%s, port: %d
rm_test: hu_event static switch find route failed %d
rm_test: hu_event static switch enable route failed %d
rm_test: close wlan0 fail / close rndis0 fail / close iwlan0 fail
rm_test: route item addr change to %s port change to %d
Enabled / Disabled
```

So the SDK network channel is created by **looking up an existing route item by
`(protocol, port)`** and then switching it on per-interface.  A client cannot ask
for a port the table does not declare — the lookup fails with `No route item
found`.  Since the table declares no 20020/30030, `3f/0xd4` has nothing to enable.

Supporting evidence that the ports are config-driven, not compiled in:

* ASCII sweep of all 274 `system/bin` + `xbin` + `system/lib` files for the decimal
  strings `20020`, `30030`, `22350`, `20002`, `10607`, `9001`, `20212`, `40921-3`:
  **zero real hits** (only false positives: `event-log-tags` line 94 uses 20020 as
  an event-tag id, and a `mac_permissions.xml` certificate blob).
* `SDK_ENABLE` as an ASCII string: **zero matches** in `robomaster_backup/` or
  `ota_0801/`.  `/data/SDK_ENABLE` (0 bytes, present on this robot) is therefore an
  **inert marker** — nothing in this firmware reads it.  The README previously
  called it an "SDK-mode enable flag"; that was unfounded and is corrected.
* `dji.json` contains **no key matching `sdk` at all**.

What *does* survive is the discovery half, inside `dji_network`:
`sdk_load_robot_sn`, `sn_init`, `broadcast_sdk`, `pack_rbi`,
`PythonSdkBoardcastInfo`, `pythonSdkBoardcastInfo`,
`get udp python sdk socket addr failed`, `socket send python sdk info error`.
It is a **sender only** — it broadcasts the SN so a client can find the robot; it
never opens a command socket.  Live confirmation in the robot's own logs:

```
I/DUSS&5c [        sdk_load_robot_sn: 377]: read sn from file, sn: 159CG9B00504BN
I/DUSS&5c [                  sn_init: 387]: get robot sn for python SDK: 159CG9B00504BN
```

(`grep -rhi 'python sdk' /blackbox/network` — one pair per boot, pid 240 =
`dji_network`.)

**Conclusion (VERIFIED at config level, INFERENCE on intent):** on 00.06.0521 the
plaintext network SDK server was removed from the route table.  Discovery still
announces the robot, which is why the official SDK finds the robot and then times
out.  This is the real reason the portal needs a bridge.

---

## 16.5 The `pc` channels that *do* exist — the bridge-free path

`system_service.mb_route_table.system` (local host `ve_air` index 1, owned by
`dji_sys`):

```json
"28": { "status": 1, "target": "pc", "index": 0, "channel": "uart", "protocol": "v1",
        "uart": { "interface": "/dev/ttyGS0", "baudrate": 8000000,
                  "parity": 0, "stopbit": 0, "wordlen": 8 } },
"29": { ... "target": "pc", "index": 1, ... same ... },
"31": { "status": 0, "target": "pc", "index": 3, "channel": "wl", "protocol": "v1",
        "wl": { "interface": "iwlan0", "local_port": 22350, "remote_address": "0.0.0.0",
                "remote_port": 0, "server": true, "protocol": "tcp" } }
```

### USB gadget serial — enabled, plain DUML, no bridge (VERIFIED)

* `status: 1` — **on as shipped**, `protocol: v1` = plain unencrypted DUML framing.
* `/dev/ttyGS0` exists (`crw------- root root 245, 0`).
* Gadget functions: `sys.usb.config` = `sys.usb.state` =
  `rndis,mass_storage,bulk,acm` — **ACM is in the function list**
  (`init.usb.rc` writes `f_acm/instances 1` for exactly these two configs).
* `state` = `DISCONNECTED`, and no process holds `/dev/ttyGS0` — the gadget serial
  cannot be opened until a USB host attaches.  That is why the port looks unused.
* **Baud correction:** `NOTES/06_devices.md` recorded `/dev/ttyGS0 @ 9600`.  The
  authoritative value is **8 000 000** from `dji.json`.  (Over CDC-ACM the line
  coding is nominal — the gadget is USB bulk, so the real rate is USB-limited; the
  8 Mbaud is what the host is asked to request.)

This is the cleanest bridge-free path: a USB **host** (a laptop, or an **ESP32-S3**
as a USB host CDC) plugged into the S1's USB port gets a plain DUML pipe into the
same bus the bridge uses — no robot-side software, no session crypto, no auth.
It also settles the ESP32 question: the ESP32-S3 path rides the same channel.

**Now proven on the wire** (`tools/probe_usb_cdc.py`, macOS, `/dev/cu.usbmodem1405`):

| step | result |
|---|---|
| attach the cable | the robot pushes DUML immediately, unsolicited: `00/01` version replies from `306`, `400`, `2300`, `2401`–`2406`, `00/0e` from `600`, `00/42` from `801` |
| host slot | every frame is addressed to receiver **1000** (packid `0x0a`) or **1001** (`0x2a`). A frame claiming sender `906` — the slot the on-robot bridge uses — is ignored entirely |
| `3f/d1` SDK mode, `3f/19` work mode, `3f/33` LED | all ACKed retcode `0x00`; the LEDs physically changed green → blue → off |
| `3f/b0` GIMBAL_MOVE_TO yaw 26.3° → `400` | ACK `0x00`, and `gimbal_pos` telemetry read back **26.0°**; `3f/b2` returned it to 0.0°. `action_id` (byte 0) is a task handle — reusing one the FC still holds open acks `0x00` and does nothing |
| `48/01` + `48/03` subscribe → `900` | pushes stream at the requested rate (9.8 Hz measured for 10 Hz) |
| stream integrity | 175 consecutive frames, zero CRC failures |

So the portal's full control surface except video works over one cable with **stock
firmware and nothing installed on the robot**.  Operational details, the vbus
retcodes (`0x23` stale-subscription collision, `0x05` delete-miss) and the
one-node-per-cable limit are in [`13_wire_driver_guide.md`](13_wire_driver_guide.md)
§2.3.

### WiFi TCP 22350 — declared, disabled

`target: pc`, `protocol: tcp`, `server: true`, `status: 0`.  This is the only
network-facing route with a plain framing profile.  Enabling it is a one-field
change to `dji.json` plus a `dji_sys` restart — which makes the robot non-stock, so
it is not a route the portal can rely on.  Recorded as the answer to "could there
be a bridge-free network door": **yes, and DJI shipped the declaration for it,
turned off.**

The `ip` routes on `usb0` (20000/20001 → `192.168.1.3`) are the DJI Assistant 2
RNDIS pair, also `status: 0`.

---

## 16.6 `dji_mb_ctrl` — a native on-robot DUML injector (not a bridge)

`/system/bin/dji_mb_ctrl` exists and runs.  Its getopt string, recovered from
`.rodata`:

```
hirb:g:t:S:w:s:J:R:c:a:q:01:2:3:4:5:6:7:8:
```

```
%s [-h] [-i] [-b batchfile] [-J json_file] [-S service_in_json] [-w event_timeout]
   [-R role_in_service] [-g target_type] [-t target_idx] [-q seq_id] [-s cmd_set]
   [-c cmd_id] [-a attrib] [-0] [-1 u8] [-2 u16] [-3 u32] [-4 u32] [-5 u64]
   [-6 u64] [-7 u64] [-8 u64] [long_hex_data]
```

Source path `dji/duml/tools/mb_ctrl/mb_ctrl.c`; defaults visible in `.rodata` are
json `/system/etc/dji.json`, service `test`, role `local`; responses are written to
`/data/dji/amt/mb_ctrl_resp` (the tool `mkdir -p /data/dji/amt/` itself).  It links
`duss_event_send_sync`, `duss_mb_create_route_table`, `duss_event_create_client`.

Behaviour actually observed:

| invocation | result |
|---|---|
| `-h` | prints usage |
| any single-shot combination (`-J -S -R -g -t -s -c`, ± `-q -a -w`, `-0`, hex args, numeric `-g`, positional data, no `-J`, minimal `-s -c`) | **`Illegal arguments`** + usage — 7 combinations tried, all rejected |
| `-i` (interactive) | menu loop (`CmdSet: 0 - Common, 1 - Special, 2 - Camera`) that **spins forever at EOF** — 11.7 M lines, robot load 6.7. Do not pipe stdin into it |
| `-b <empty file>` | accepted, silent, exits 0 |
| `-J <patched table> -S system_service -R system -b <empty>` | accepted, exits, **opens no socket** |

The last row is the important negative: registering a route table that declares a
`wl` server (`status: 1`, `local_port: 20020`, `protocol: "dmp"`, patched copy at
`/data/local/tmp/mb_pc.json`) does **not** make the mb router open a listening
socket.  Route items are per-client descriptors; the socket is opened by the
*owning* process's channel code (`dji_sw_uav` for 10607), not at registration time.

So `dji_mb_ctrl` is a **bus-side command injector** (useful as a dependency-free
alternative to our Python bridge, once its batch format is cracked) and **not** a
way to expose the bus over the network.

`/system` is mounted `ro` (`/dev/block/.../by-name/system ext4 ro,relatime`), so
changing the shipped table means either a remount or the `DJI_JSON` env route —
both robot modifications.

---

## 16.7 The answer, in one paragraph

The app does not need a bridge because `dji.json` gives it a `wl` route item —
`vtair_service.mb_route_table.vt_sdr_mdl.31`, `iwlan0`, UDP **10607**,
`protocol: sw_v2_proto`, `priority: HIGHEST`, `flags: 1`, `server: true`,
`status: 1` — which `dji_sw_uav` opens and then guards with the SAAK-rooted session
key ladder (`NOTES/11_offline_harness_overnight.md` §7.1).  The SDK's plaintext
doors (UDP 20020/30030) have **no route item at all** in this build, so
`rm_sdk_proxy`'s `find route item (prot, port)` can never succeed and no socket is
ever created.  The bus itself has no authentication but is reachable only through
abstract-Unix sockets (`@/duss/mb/0x…`), which are local to the robot.  Our bridge
does not bypass the crypto — it joins the two worlds at the one point where no
crypto exists.  The genuinely bridge-free alternatives are **USB CDC `/dev/ttyGS0`**
(enabled, plain `v1` DUML, needs a USB host) and **patching `dji.json`** (not
stock).

---

## 16.8 Tools and open items

* [`../tools/probe_robot_surface.py`](../tools/probe_robot_surface.py) — three
  read-only probes: TCP connect sweep, UDP probe that sends **real DUML frames**
  (`00/4f`, `00/01`, `3f/47`, `3f/d4`) at every candidate port and decodes any
  reply, and a listener on the discovery ports 40927/45678.  Frame builders are
  byte-checked against the live-verified reference frame
  (`3f/47` 906→900 = `550d0433c9090100403f4750ef`).
  `./probe_robot_surface.py 192.168.1.172 udp --port 10607 --cmd 00/4f` is the
  one-liner that re-tests the app's door.
* ~~Still untested: does `dji_sw_uav` answer a plain `enc=0` DUML frame on UDP 10607
  from a host that never ran the session handshake?~~ — **answered**: yes, with no
  crypto at all, but the frame must arrive inside a live `sw_v2_proto` session. The
  robot allocates peer state only for a manage request (header `type & 0x7f == 0`) and
  silently drops everything else, which is why the probe saw only silence. Full
  transport, handshake and a working client: `14` §1.3 and `tools/sw_v2_client.py`.
* Still untested: the USB CDC handshake on `/dev/ttyGS0`
  (`3f/d4 → 48/01 → 3f/d5 → 3f/d1`) with a real USB host attached.
* Open: `dji_mb_ctrl`'s `-b` batch format, and whether `-i` can be driven with a
  pty instead of a pipe.
