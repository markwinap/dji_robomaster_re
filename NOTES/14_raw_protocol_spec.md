# 14. Raw protocol specification — language-neutral wire contract

The **protocol contract** for controlling the robot without DJI's Python code: transports,
ports, frame codec, addressing, session state machine, every command's request/response
payload as raw byte structs, and every telemetry subject as a raw struct. No SDK class or
method names appear in the normative tables — implement this file in any language on any
platform and you have a working SDK.

Markers, same as the rest of the repo:

* **VERIFIED** — byte-confirmed by two independent implementations (DJI's deployed
  on-robot SDK vs the `robomaster_sim` server), by a live capture, or pinned by
  [`../tools/check_rm_payloads.py`](../tools/check_rm_payloads.py).
* **INFERENCE** — derived from one implementation's source, never seen on the wire.
* **GUESS** — plausible, untested.

Provenance for every row lives in the companions; this file is the contract, they are the
evidence:

| Companion | Role |
|---|---|
| [`12_sdk_api_map.md`](12_sdk_api_map.md) | where each layout was derived from (DJI SDK sources, 97-row opcode cross-reference, bugs) |
| [`13_wire_driver_guide.md`](13_wire_driver_guide.md) | worked hex frames, sim behaviour, 29-item gotcha checklist |
| [`../README.md`](../README.md) §"DUML protocol" | the live-verified frames and CRC tables |
| [`../tools/rm_move.py`](../tools/rm_move.py) | a reference implementation of this spec (stdlib Python, no DJI code) |

Conventions: all integers **little-endian** unless a row says otherwise — the only
exception in the whole protocol is the ToF distance field (§7 #13). `u8 u16 u32 i16 f32`
are unsigned/signed integers and IEEE-754 float. "C→R" = client→robot, "R→C" =
robot→client. Payload offsets are from the start of the **payload** (frame header in §4).
A payload table describes the request unless a `Response` row is given.

§6 layouts were re-audited against the upstream network-SDK packers (`protocol.py` of
`dji-sdk/RoboMaster-SDK`; the clone is not vendored — `check_rm_payloads.py --sdk <clone>`
pins the reference builders against it, 45/45 at the time of writing).

---

## 1. Transports and ports

Two independent transports carry the identical DUML frames of §4.

### 1.1 On-device message bus (VERIFIED live)

Run *on* the robot. Abstract Unix **DGRAM** sockets, name `@/duss/mb/0xNNN` (leading NUL
byte, then the literal path). `NNN = hex((host//100)*256 + host%100)` — the host ID's two
decimal fields read as hex digits: host 906 → `@/duss/mb/0x906`, host 900 →
`@/duss/mb/0x900`. VERIFIED: bind `0x906`, send to `0x900`, live ACK back
([`../README.md`](../README.md) §"Live-verified exchanges").

* No handshake, no heartbeat, no SDK-mode negotiation for *queries*; the bus router
  relays directly. **Actuation still requires SDK mode** (§6.3 `3f/d1`) — INFERENCE.
* The responder only answers senders whose packid decodes to a known host (906 works,
  unknown 902 is silently dropped, no NACK). No authentication.
* Observed bindings: `0x0` router, `0x100` camera, `0x900` hdvt (the command target),
  `0x905` scratch service, `0x1107` vision, `0x1d00` blackbox.

### 1.2 Network (over WiFi AP / WiFi STA / USB RNDIS)

| Port | Proto | Role | Status |
|---|---|---|---|
| **20020** | UDP | DUML command + telemetry channel (everything in §6–§8) | **FALSIFIED on fw 00.06.0521** — closed on the real robot and **no `dji.json` route item exists** for it, so the server is never created (`16_route_table.md` §16.4). Still VERIFIED on sim, and still the port to use on any build that does serve it |
| **30030** | UDP | connection proxy — answers `3f/d4` only | **FALSIFIED on fw 00.06.0521** — same reason as 20020. VERIFIED on sim |
| 10100–10500 | UDP | the **client's** bound port, announced inside `3f/d4`; the client must bind it itself — the robot never picks it | VERIFIED (both implementations) |
| 40927 | UDP broadcast | robot advertises its **SN as a plain string** (STA-mode discovery) | **VERIFIED on hardware** (2026-12-01): `159CG9B00504BN\x00`, 12 B, from the robot's STA address source port **56789**, ~2 Hz, unprompted — see §1.12 |
| 45678 | UDP broadcast | encrypted `STAConnInfo` blob: header `u16 sof == 0x5a5b` big-endian + app id, then encrypted body | body format not cracked; blob structure VERIFIED-on-sim |
| 39393 | UDP | the robot's *own* bind port for the two broadcasts above | VERIFIED (sim) |
| **40921** | TCP (default) | H.264 video stream, direction R→C | INFERENCE on hardware; VERIFIED on sim |
| **40922** | TCP | audio stream (48 kHz mono s16), R→C | INFERENCE; sim never opens it |
| 21 | TCP | FTP — upload custom audio before `3f/b3` playback | VERIFIED (robot runs busybox `ftpd -w /ftp`) |
| 20212 | TCP | **Closed — never a robot port.** `connect()` sweep shows it closed, no `dji.json` route item mentions it, no binary contains the literal; the earlier `README.md` row was unfounded and has been removed | `16_route_table.md` §16.2, §16.4 |
| **10607** | UDP | the **RoboMaster app's own** DUML door: `vtair_service.mb_route_table.vt_sdr_mdl.31/32`, `iwlan0`, `server: true`, `protocol: sw_v2_proto`, `priority: HIGHEST`, `status: 1`. Owned by `dji_sw_uav`. **Not** crypto-gated — the app's own traffic here is *plaintext* DUML v2 inside the `sw_v2_proto` wrapper (§1.3), CRC-verified on 1817/1817 live frames. Registration is **solved** — one manage request opens the session and telemetry + video follow (§1.3). What is *not* solved is actuation: third-party `0x3f` frames are accepted but never answered (§1.3), and no capture has ever contained the app driving the robot (§1.5) | VERIFIED listening + codec + session; actuation frame still unknown |
| **22350** | TCP | `system_service.mb_route_table.system.31` — `target: pc`, `protocol: tcp`, `server: true`, **`status: 0`**: the only network-facing plain-`v1` route, shipped **disabled** | VERIFIED declared + closed |
| `/dev/ttyGS0` | USB CDC | `system_service.mb_route_table.system.28/29` — `target: pc`, `protocol: v1`, `@8000000`, **`status: 1`**: a plain-DUML pipe to the bus, needing only a USB host. The bridge-free path | **VERIFIED on the wire** — commands actuate, telemetry streams, host slot is `1000`/`0x0a`, no auth. See [`13_wire_driver_guide.md`](13_wire_driver_guide.md) §2.3 |

Robot addresses: **AP mode** `192.168.2.1` (robot is the AP), **RNDIS/USB**
`192.168.42.2`, **STA** — discover via 40927/45678. A TCP variant of the command channel
exists in one client implementation (`proto_type='tcp'`), but the sim cannot serve it and
it has never been observed: **INFERENCE**. Plan for UDP.

### 1.3 `sw_v2_proto` on UDP 10607 — the app's actual transport (VERIFIED on the wire)

`sw_v2_proto` is DJI's **slide-window** reliable-UDP layer: source path
`dji/duml/framework/wl/wl_sw_v2.c`, compiled into `libduml_frwk.so`. `dji_sw_uav` is only a
thin monitor around that library — it owns no socket and no codec.

Captured live off `wlan0` while the official app was connected, then decoded and
cross-checked against the decompile. Codec + client:
[`tools/sw_v2_client.py`](../tools/sw_v2_client.py). `--selftest <pcap>` validates it against
a capture; two independent captures both come out clean — 6454 packets decoded / 1898 frames
CRC-verified / 2032 type-4 + 62 type-5 re-encoded byte-for-byte, and 5924 / 3603 /
1681 + 76. Zero header-checksum and zero length failures across ~49 000 UDP packets.

**Packet header — 8 bytes** (little-endian), from the builder `FUN_0005413c` and the
receiver `SW_Pro_Uav_Manage_Recv_Deal` @ `0x54f28`:

```
u8  len_lo                          whole packet, header included
u8  ((len >> 8) & 0x3f) | 0x80      receiver requires (byte1 & 0xc0) == 0x80
u8  link_id_lo  \                   per-link id handed to the builder as param_5
u8  link_id_hi  /                   0x1d44 = DUML control, 0x71ec = media/stream
u16 seq_field                       13-bit counter in bits 3..15, 3 flag bits in 0..2
u8  type                            see the table below
u8  xor                             XOR of bytes[0:7]  (SW_CheckSum @ 0x53e7c)
```

The receiver's checks, in order: `len >= 8`; `SW_CheckSum(bytes[0:7]) == bytes[7]`;
`(byte1 & 0xc0) == 0x80`; declared length == received length. Anything failing them is
dropped with no reply — an earlier probe of ours failed only because byte 7 was `0x00`
where the XOR gives `0xe3`.

`seq_field` is compared with `& 0xfff8` / `>> 3` and differences masked with `& 0x1fff`, so
the counter space is 8192 and it wraps modulo 8192. The window is 20 per channel
(`SW_Pro_Gnd_Entry_Start` writes `0x14` at the three channel slots).

**Packet types** (counts from the 26 336-packet capture):

| type | direction | role | count |
|---|---|---|---|
| `0x00` / `0x80` | both | manage — opens/refreshes the session | 1 pair per session |
| `1` | robot → client | control/ack: `n` × `{u16 tx, u16 rx, u32 nak}`, `u16 duml_len`, frames | 4116 |
| `2` | robot → client | stream (video/OSD), opaque here | 20108 |
| `3` | robot → client | reliable: `{u16 prev, u16 cur, u32 0}`, `u16 ctr`, `u16 rel_x`, frames | 18 |
| `4` | client → robot | control/ack — **this is where the app's DUML rides** | 2032 |
| `5` | client → robot | reliable, same shape as 3 — carries the `00/3f` buffer traffic | 62 |

Control bodies are `n` eight-byte channel slots followed by `u16 duml_len`. The count is
negotiated, not fixed: 3 is the norm but 4-slot packets exist, so `parse_packet()` solves
for `n` from the invariant `duml_len == len(body) - 8n - 2`. Type-4 packets carry header
`seq_field = 0`; the channel slots echo the counters seen on the wire and each slot tracks
its own stream. In type-5, `ctr` is a plain per-packet counter and `rel_x` is per-link
state rather than a counter: it is 0 on the DUML control link (`0x1d44`) in one capture and
a constant 96 on the media link (`0x71ec`) in the other.

**Two packets in `app_all.pcap` break that invariant** (VERIFIED as an observation, and the
only two in 14 406 packets across both app captures — 3 281 + 1 412 client→robot type-4,
6 664 + 2 854 robot→client type-1, all of which otherwise re-encode byte-for-byte). Both are
client→robot type-4 with `seq_field = 0`, and in both the declared `duml_len` disagrees with
the bytes on disk: `4552` against 14 bytes present, and `0` against 1. Reading the first body
backwards, its last two bytes are a valid `duml_len` of 0 and channel slots 1 and 2 are
intact, so the extra bytes sit at the front of the body and only slot 0 is disturbed — and
slot 0 is unusual in both: `tx != rx` with a non-zero third word (`0x00010035`,
`0x00010003`) where every normal slot has `tx == rx` and `nak == 0`. Both follow a robot
packet whose channel-0 `rx` counter had just advanced, and the robot's next two replies carry
a non-zero third word in slot 0 as well. So this is the flow-control/nak path speaking a
slightly different body shape, not a second frame layout (**INFERENCE**). Neither packet
contains a parseable DUML frame and the stream continues normally afterwards, so nothing a
client sends has to reproduce them — `--selftest` counts them as `app-malformed` rather than
as a codec failure.

**The manage request — the piece that gates everything.** A peer with no session gets
silently ignored at any other packet type: `SW_Pro_Uav_Manage_Recv_Deal` is the only path
that allocates the 0x94-byte peer session, and it requires header `type & 0x7f == 0`. The
request is 48 bytes, captured from the app and reproduced byte-for-byte by
`build_manage()`:

```
30 80 ec71 0000 00 2d | 608f 64006400 c0051400 0064 00
                       64006400 c0051400 000064 00
                       6400 c0051400 0064 00 01 01 0401 02
```

Payload layout, from `SW_Pro_Gnd_Manage_Send_Req` @ `0x54194`:

```
u16  initial seq_field          random, from SW_Get_Random()
3 x  { u32, u32, u16, u8 }      per-channel config: 0x64=100, 0x5c0=1472 MTU, 0x14=20 window
u8, u8                          conn+0x4e, conn+0x4f
u8   mode                       0 -> header type 0x80, non-zero -> type 0x00
u16, u8                         optional tail, present when mode != 0
```

The robot answers with a 9-byte type-0 packet whose single payload byte is `01` (accept),
then **adopts our `seq_field` as the starting counter of all three channels** and starts
streaming. There is no challenge, no token, no key, and no peer allowlist — the robot side
is just `Udp_Create(port)`.

**Verified live, no app and no session key.** From a laptop to the robot's STA address
`192.168.1.172:10607`, source port 10608:

```
tx 30801d44 0000 00 e9 1046 64006400c0051400006400...   manage, link id 0x1d44
rx 09801d44 0000 00 d0 01                               manage ack: accepted
rx 22801d44 0000 01 fa 1046 1046 ...                    robot adopted 0x4610 on all 3 channels
tx 3a801d44 0000 04 e7 <channels> 1800 5518 0420 0209 <seq> 0001 <payload> a09b
rx ...  set=0x00 id=0x02 src=0x09 dst=0x02 crc=ok       device version response
rx ...  set=0x40 id=0x48 src=0x09 dst=0x02 crc=ok      attitude / position telemetry
```

One manage request plus one type-4 request produced 101 CRC-verified DUML frames in ten
seconds, including the `00/02` reply to our own `00/01`.

**DUML v2 frame** — note this is *not* the §2 v1 codec; the header is **11 bytes**, not 10 and not
11+1:

```
u8   0x55            sync
u8   len_lo          low 8 bits of the TOTAL frame length (header + payload + crc16)
u8   len_hi | 0x04   high 2 bits of that length, with bit 2 always set
u8   crc8            over bytes 0x00..0x02 (init 0x77, reflected poly 0x8C)
u8   from            sender host id  (0x02 = mobile, 0x01 = air/robot, 0x09 = dji_hdvt_uav)
u8   to              destination host id
u16  seq             per-direction counter
u8   cmd_type        REQ 0x00, REQ+ack 0x40, ACK 0x80, ACK+ack 0xc0
u8   cmd_set
u8   cmd_id
...  payload (len - 13)
u16  crc16           little-endian
```

Byte 2 is **not a protocol-version field**: the SDK writes `[pack_size & 0xff, (1<<10 | pack_size)
>> 8]`, so bit 2 is a constant marker and only bits 8-9 of that byte are length. Byte 3 is **not
flags**: it is a crc8 over the first three bytes, which is why phone→robot frames that begin
`55 18 04` all carry `0x20` and robot→phone frames carrying the same payload carry a different byte
(`crc8(55 18 04) = 0x20`, `crc8(55 13 04) = 0x03`). Bytes 8, 9 and 10 are **three** fields —
`cmd_type`, `cmd_set`, `cmd_id` — and the length counts the whole frame, so a 24-byte stick frame
carries an 11-byte payload, not 12.

`crc16` = reflected CRC-16/CCITT (poly `0x1021`, reflected `0x8408`), **init `0x3692`**,
xorout `0x0000`, over `frame[0 : len-2]`. The seed is not a guess: `dji_hdvt_uav` calls
`duss_util_crc16_append(buf, len, 0x3692)`.

**The proof is the SDK's own builder.** `dji_sdk_src/robomaster/duss_event_msg.py:106-113` computes
`pack_size = length + HEAD_LEN + CRC_LEN` and writes exactly those two bytes; `DjiProtocolEncoder::
GetFullCmdId @ 0x541acc` in the app's `libunitybridge.so` proves the 32-bit id is
`cmd_id[15:0] | cmd_set[23:16] | cmd_type[31:30]`. `tools/pcap_cmds.py` checks the layout against
**4199/4199 frames** of a real app session (`app_all.pcap`): every length field equals the datagram
payload length, every byte 3 equals the computed crc8, and every crc16 verifies.

**Why the old reading still worked.** Both encodings put the same bytes on the wire: the old
`{cmd_set 0x00, cmd_id 0x01, flags 0x20, payload 04 …}` and the new
`{cmd_type 0x00, cmd_set 0x01, cmd_id 0x04, payload …}` are byte-identical, because the old `flags`
value `0x20` *is* `crc8(55 18 04)` — it was copied out of a capture rather than computed. So every
live actuation and video result in this note stands; only the names change. The robot evidently does
not check that crc8 (our frames were answered with the junk byte), but the encoder now computes it.

**Shorthand used below.** Sections §1.3–§1.8 label frames `TT/SS`, which is **(cmd_type,
cmd_set)** — the command id was the byte counted as payload byte 0. So `00/01` is the SPECIAL set
sent as REQ (id `0x04` = RM_CONTROL, the stick frame), `00/3f` is the RM set as REQ (id `0x04` =
SPECIAL_CONTROL, the 1 Hz keep-alive), and `40/48` is VIRTUAL_BUS as REQ+ack (id `0x08` =
DATA_ANALYSIS, the telemetry). `tools/pcap_cmds.py <pcap>` prints the full named census for any
capture; `--list-cmds` dumps the whole SDK table.

**How the names are resolved, because the SDK file does not make it easy.** `duml_cmdset.py` groups
commands under `""" ... """` headers and most constants carry **no** cmdset prefix — the Common block
defines `DUSS_MB_CMD_SAVE_PREF`, the Camera block defines `DUSS_MB_CMD_HEARTBEAT`, and the RM block
is listed *first* even though the enum order is ascending. Matching on the set name alone named only
517 of the 748 pairs, and the unnamed ones were exactly the interesting ones (heartbeats,
`SAVE_PREF`, `TEST_MODE`). So `load_cmd_names()` tracks which block each constant sits in, identifies
a block by the set prefix its names agree on or by the set named in its header, and lets an
unidentified block adopt the nearest preceding identified one **only when the set numbers ascend
through the gap** — that is what names the continuation blocks (`"""below 3 defines added by
martin.wei"""` → Camera) while leaving `"""Command ID code defination"""` (`DUSS_MB_CMD_INVALID`,
between RM 63 and Common 0) unnamed instead of guessing. One position-only adoption is left and it is
**INFERENCE, not fact**: `"""A9"""`'s single `SET_CAM_FORMAT_MODE = 0x40` adopts DM368 (8) because it
sits between DM368 and hdvt. A name whose prefix matches several sets is left unnamed rather than
guessed, and for those ids the census prints the same id in *other* sets as a candidate:
`02/e4 CAMERA/(unnamed)` comes with `same id in other sets: RM/MEDIA_SOUND_RECOGNIZE_PUSH`, which is
how an unnamed id gets identified without inventing a name. The full browsable census — every command
the app uses on 10607, with counts, rates, payload lengths and what each one is — is
[`18_app_command_table.md`](18_app_command_table.md).

**What the app actually sends here** — plaintext, readable, no session key anywhere:

| from | `TT/SS` | count | rides | note |
|---|---|---|---|---|
| app `0x02` -> `0x09` | `00/01` | 1807 | type-4 | see the correction below - this is the control frame, not a poll |
| app `0x02` -> `0x09` | `00/3f` | 81 | type-5 | buffer setup |
| app `0x02` -> `0x09` | `40/3f` | 28 | type-5 | buffer config; payload leads with a buffer id (`0x77`, `0xb3`, `0xa3`) |
| app `0x02` -> `0x28`/`0x01`/`0x03`/`0x07`/`0xa9`/`0xf1` | `40/00`, `40/02`, `40/07`, `40/0a`, `40/3f` | 24 | type-5 | per-module config |
| robot `0x09` -> app | `00/02` | - | type-1 | device version, pushed ~3 Hz |
| robot `0x09` -> app | `40/48` | - | type-1 | telemetry (attitude/position), ~10 Hz |
| robot `0x09`/`0xa9`/`0x28` -> app | `00/3f` | 315 | type-1 | buffer name - body carries ASCII `"0000000000000000000000000000"` and `"ABCDEFGHIJ0123456789"` |
| robot `0x07` -> app | `00/07` | 39 | type-1 | |

**Correction to the first row (the header fix reached it).** That table was written under the old
10-byte base, so its `TT/SS` column is really (cmd_type, cmd_set) and the command id sits in what
was called payload byte 0. Read correctly, the 1807-frame row is the **SPECIAL set sent as REQ** —
and the re-measured census of the same traffic in `app_all.pcap` is `01/04 SPECIAL/RM_CONTROL`,
2322 frames, 34.15 Hz, all app→robot, `cmd_type=00` (§1.9). That is the **stick frame**, not a
"device version poll", and it is not ~1 Hz: 1807 type-4 frames to `0x09` is the same control rate as
`app_all.pcap`, and the "~1 Hz" label was an artefact of the old base. The row's other labels
("buffer setup", "buffer config") are also old-base shorthand for RM-set commands whose ids were
counted as payload — the `0x77`/`0xb3`/`0xa3` values called buffer ids are RM command ids. The counts
and packet types in the table are the raw measurement and stand; the prose labels do not.
`app_session.pcap` itself is no longer on disk, so this row cannot be re-run — `app_all.pcap` (in
`captures/`) is the durable corpus for it now.

Note the split: the app's own control traffic is the **`0x40` buffer/config cmdset on
type-5 reliable packets**, and it never issues a `0x3f` SDK command on this channel. A
third-party `3f/47` or `3f/1c` sent on either type-4 or type-5 is accepted by the transport
(no NAK, telemetry keeps flowing) but produces no DUML reply - those cmdsets are served on
the internal duss bus and the USB CDC port, not relayed to the mobile path. Both type-4 and
type-5 from a third-party client are accepted and acked.

Two conclusions that overturn the §1.2 row above:

1. **The session-key ladder does not protect this channel.** No `0x3f` cmdset handshake
   appears on 10607, no `0x99`/`0x9a` create/decrypt exchange is ever issued by the app, and
   `/data/sdr_sec_record` never existed on this unit (we provisioned it ourselves — `11`
   §7.2). The payloads decode as ASCII straight off the wire, and a third-party client that
   sends its own manage request is served the same telemetry. The ladder in `11` is real and
   now fully derived, but it guards the *air-link / module-firmware* path, not this one.
2. **The gate is the slide-window manage exchange, not crypto.** Our earlier byte-exact DUML
   frames were dropped because they rode packets of a type that carries no session, with a
   wrong header checksum and counters outside the window. Once a manage request is sent, the
   same frames are answered.

Also worth noting: the 470-byte robot→client packets that look like a separate path are
simply 1472-byte type-2 stream packets truncated by the capture snaplen — same transport,
same header, same checksum.

### 1.4 The media links — UDP 10607 carries **plaintext H.264 720p** (VERIFIED on the wire)

**Correction.** An earlier revision of this section claimed the bulk payload on this
transport was encrypted and that no camera was reachable over WiFi. That was wrong, and the
mistake is worth recording because it is a trap in the capture, not in the protocol: the
captures were taken with `snaplen 512`, so every 1500-byte bulk packet arrives cut to 470
payload bytes. A parser that rejects a packet whose declared length exceeds the bytes on
disk silently drops **16 613 of 20 779** robot→client packets in `hs.pcap` — 7.8 MB, which
is the entire video. What is left looks like a trickle of control traffic with a few
odd small packets. `parse_packet` now accepts truncated packets (`truncated: true`, no
`frames`) and `--selftest` decodes 22 537 / 22 537 packets.

With the truncation handled, the picture is plain. The robot sends **two independent
`sw_v2_proto` links on one socket**, and **both carry H.264**:

| link | robot→client packets | type-2 stream | DUML type-1 | video bytes (as captured) |
|---|---|---|---|---|
| `0x1d44` | 11 169 | 8 950 | 2 219 | 3 985 532 |
| `0x71ec` | 9 609 | 7 975 | 1 595 + 39 type-3 | 3 553 747 |

Both streams decode to **1280×720**. At the full 1472-byte payload size that is roughly
166 KiB/s per link (~1.3 Mbit/s). The two links carry different bytes at the same sequence
number and never share a payload prefix, so they are two separate encodes, not a
retransmission of one.

**The payload is Annex-B H.264, established by the format's own invariants.** A NAL header
byte carries `forbidden_zero_bit` as its top bit, which the standard requires to be zero;
random or encrypted data sets it about half the time. Measured over the concatenated
type-2 payloads:

| capture | link | start codes | with `forbidden_zero_bit` set | `00 00 03` emulation bytes | SPS | PPS | non-IDR slices | AUD |
|---|---|---|---|---|---|---|---|---|
| `hs` | `0x1d44` | 1148 | **0** | 30 | 13 | 13 | 936 | 184 |
| `hs` | `0x71ec` | 1044 | **0** | 22 | 11 | 11 | 875 | 146 |
| `sdr_cap` | `0x1d44` | 2804 | 1 | 59 | 28 | 29 | 2520 | 223 |

The single set bit in `sdr_cap` is one false start code manufactured by a truncation gap;
`--selftest` therefore asserts on the ratio (< 5 %), not the count. A real decoder agrees:
PyAV's H.264 decoder produces 1280×720 frames from `--video` output for both links. The
SPS parses as `profile_idc=77` (Main), `constraint_set1|2`, `level_idc=41`, `sps_id=0`,
identical across all 13 records, and its bytes contain the `00 00 03 00 02` /
`00 00 03 00 78` emulation-prevention pattern that real encoder SPS records carry.

Type-2 bodies carry the same 12-byte reliable-style prefix as a type-5 body, then the
video, which is **split across packet boundaries** — a slice NAL runs on from one type-2
packet into the next with no per-packet framing:

```
u16 prev_seq_field | u16 cur_seq_field | u32 0 | u16 ctr | u16 x | <H.264 bytes, continued>
```

`x` is not constant here (0..7 and more across the bulk population), unlike the type-5
`rel_x`. The `00 00 00 01 09 10` sequence that ends many small type-2 bodies is **not a
framing delimiter** — it is an AUD NAL (`nal_unit_type` 9) that happens to land at the end
of those packets. `mb_parse_message_nal @ 0x2dd14` in `libduml_frwk.so` is the receiver's
AUD matcher; it sits in the HPI channel code next to `mb_hpi_channel_create @ 0x2dbda`,
i.e. the on-SoC path from the encoder, not the WiFi path.

The app opens the second link with a manage request byte-identical to the control one apart
from `link_id` and the random seq_field (`--selftest` asserts the tail matches), answered
`0980ec710000001401`. It then arms media with two `0x40`-cmdset frames to receiver **`0x28`**
(the media host) on type-5, on that link's own counter sequence:

```
40/00  0x02 -> 0x28   payload 01          -> reply type-3  c0/00  0x28 -> 0x02
                                            payload 01001258 "W0607_1860AC01" 0003090b0003090b000100008000
40/3f  0x02 -> 0x28   payload fe00        -> reply type-3  c0/3f  0x28 -> 0x02  payload fe0001
```

That `c0/00` reply is the camera capability report — the model string `W0607_1860AC01`
matches the `xw607_dz_ap0002_v4` board. **Type-3 is the response class of type-5**: every
`40/x` request on type-5 is answered as `c0/x` (= `0x40 | 0x80`) on type-3, and every
`00/x` request as `80/x`. Confirmed across `40/00`, `40/02`, `40/07`, `40/0a`, `40/3f`,
`40/48`.

**Consequence for a third-party client:** UDP 10607 is a **camera door as well as a control
and telemetry door, and it needs no key.** A keyless client that completes the §5 manage
handshake gets `00/01`, `00/02`, `00/07`, `00/09`, `00/3f`, `40/48` *and* 720p H.264 on the
same socket. Capture with `tcpdump -s 0` — a short snaplen is what made this look encrypted
the first time — then `tools/sw_v2_client.py --video CAPTURE.pcap --video-out out` writes
one `.h264` per link.

**Open question — closed: a bare manage is enough.** Four 20 s runs against the robot on the
LAN with no DJI app connected, each captured with `--pcap` (the tool writes every datagram at
socket length, so there is no snaplen to get wrong — 0 of 3 926 packets truncated in the
reference run):

```
python tools/sw_v2_client.py --host 192.168.1.172 --sport 10701 --manage \
       --keepalive 1 --seconds 20 --pcap ab.pcap --record-video ab
```

| run | flags | type-2 pkts | video | decoded | kbit/s |
|---|---|---|---|---|---|
| manage only | `--manage --keepalive 1` | 1 928 | 2 514 296 B | 566 frames | 1 006 |
| manage + `--media` | `+ --media` | 99 | 126 193 B | 0 (starts mid-GOP) | 46 |
| manage, no acks | `--manage` alone | 99 | 119 278 B | 0 (starts mid-GOP) | 253 (3.8 s burst) |
| manage, fast acks | `--keepalive 0.1` | 3 771 | 5 019 341 B | 566 frames | 2 007 |

So: **no `40/00` / `40/3f` arm is needed.** `--manage` on its own makes the robot stream
decodable 720p H.264 to a keyless third party. `--media` is not a media arm at all — it moves
the *whole session* to link `0x71ec` instead of `0x1d44`, and the robot serves that link the
same way but the run only ever got its first 99-packet window. The `0x71ec` link in `hs.pcap`
was the app's second link, not a separate media channel.

#### 1.4.1 Flow control: stop-and-wait over a 99-packet window

This is the part that decides whether a third-party receiver works at all, and it is not
documented anywhere in the SDK.

The robot sends **exactly 99 type-2 packets** and then stops. With no acks at all (`--manage`
with no `--keepalive`) the session ends there: 99 packets, 119 278 B, all of it delivered
inside 3.8 s, then silence for the remaining 16 s. To continue, we send a **type-4** packet
whose channel slot 0 carries the `seq_field` of the last type-2 packet we received:

```
offset  value
0x08    u16 channel[0].tx = last type-2 seq_field received   <-- the window credit
0x0a    u16 channel[0].rx = same value
0x0c    u16 channel[1..2]  = the robot's own values, echoed
```

Verified in `recv()`/`_channels()`: slot 0 tracks the stream counter, slots 1 and 2 echo the
robot. The robot's own type-2 `seq_field` advances by exactly **8 per packet** (1 926 of 1 926
steps in the reference run), so slot 0 is a byte/sequence credit, not a message counter.

The window is strict. Across all 19 acks of the reference run the number of sequence numbers
the robot had sent **beyond** our last ack was **exactly 0** — it never sends ahead of the
credit. And each ack advances slot 0 by a mean of 776 sequence numbers = **97 packets**, which
is the window. Consequences:

* **Our ack rate is the throttle, and the robot adapts the encoder to it.** 1 ack/s → 93.9
  pkt/s → 0.98 Mbit/s. 10 ack/s → 188 pkt/s → 2.0 Mbit/s. The frame count is the same in both
  runs (566 decoded frames in a 20 s window, 25 fps) — only the **bits per frame** change,
  4 442 B/frame at 1 ack/s vs 8 868 B/frame at 10 ack/s. The robot is rate-controlling to the
  delivery rate it observes, so a slow receiver gets a lower-quality picture, not dropped frames.
* **A receiver that echoes the robot's own slots instead of the stream counter gets one window
  and nothing more** — that is what the earliest versions of this tool did, and it is why a
  session looked like "the robot sends ~100 packets then goes quiet".
* `live_fast.pcap` is the failure mode of a *broken* ack: 280 acks, all with slot 0 stuck at
  one value (`39208`, 1 distinct), and the robot delivered 97 packets total.

#### 1.4.2 The encoder: 720p Main@L4.1, multi-slice, **rolling intra refresh, no IDR**

Parsed from the recorded Annex-B (`ab_fastack_link441d.h264`, 5 019 341 B):

| property | value |
|---|---|
| dimensions / format | 1280×720, yuv420p, 25 fps |
| profile / level | Main (`profile_idc=0x4d`) @ 4.1 (`level_idc=0x29`) |
| slices per frame | **not constant** — steady state is 3 slices of 1 200 MBs (`first_mb_in_slice` 0 / 1200 / 2400); the 5 frames of each refresh carry 5 slices of 720 MBs (0 / 720 / 1440 / 2160 / 2880). 3 600 MBs = 1280×720 either way |
| NAL mix | 1 961 slice NALs, 609 AUD (type 9), 13 SPS, 13 PPS, 5 SEI |
| IDR NALs | **0** |
| `log2_max_frame_num` | 4 (`frame_num` cycles 0..15) |
| GOP | 45 frames = 1.80 s, implemented as a **rolling refresh** |

The GOP is not an IDR boundary. Every 45 frames the encoder switches to 5-slice access
units for 5 consecutive frames and converts one slice per frame to `slice_type=I`, walking
the slice index forward — slice 3 intra at frame 0, slice 4 at 1, then slice 0 at 42,
slice 1 at 43, slice 2 at 44, slice 3 at 45, slice 4 at 46, and so on. Between refreshes
every slice is P. So the whole picture is intra-refreshed once per 1.8 s with no keyframe
ever.

That is exactly why a third-party client works: **there is no random-access point to wait
for.** A client that joins mid-stream decodes immediately, and any error is swept out within
1.8 s. It also explains why the 99-packet runs decode to 0 frames — they start mid-GOP *and*
carry no SPS/PPS (`SPS x0 PPS x0`), so the decoder has nothing to initialise from. The 13
SPS+PPS pairs in a 20 s run are a periodic parameter refresh every 45 frames, not IDR markers.

**Correction, from the browser side: "no random-access point to wait for" is only true of
decoders that are allowed to start mid-GOP.** ffmpeg and VideoToolbox-as-a-library continue
from a P-slice once they hold an SPS; WebCodecs is not allowed to. Its spec makes a delta
chunk before any key chunk a validation error, so Chromium throws on the chunk outright and
Safari's decoder answers `kVTVideoDecoderBadDataErr` (-12909, surfaced as `Decoder failure`).
A browser-fed client therefore has to *supply* a random-access point, and doing so has three
consequences measured on `live_ts.h264` (576 access units, 576 AUDs, 13 SPS/PPS pairs):

- the injected IDR must come from a real encoder. A hand-written all-`I_16x16` zero-residual
  IDR is legal H.264 and libavcodec decodes it, but Chromium and Safari both decode through
  VideoToolbox, which rejects it: same parameter sets, same robot access units behind it,
  only the IDR differs — hand-written 0 frames, libx264 41.
- the stream's own SPS/PPS must follow the injected IDR immediately. A real encoder's IDR
  brings its own parameter sets, and those describe a different bitstream (libx264 defaults
  to High@4.1 against the robot's Main@4.1, and differ in reference and frame-number limits).
  Robot slices fed while the foreign sets are in force are undecodable: 192 chunks fed that
  way give 0 frames and `Decoding error`; the same chunks with the stream's own sets in front
  of them give 174 frames, no error. Waiting for the robot's next in-band pair costs 1.8 s.
- an AUD is the only place the stream can be spliced. Inserting mid-picture leaves the
  picture's tail in front of nothing, and Annex-B gives the decoder no way to know: the tail
  parses as part of the PPS in front of it, producing a 1 255-byte "PPS" of slice data. The
  encoder writes an AUD in front of every access unit, so a splice costs at most one picture.
- one access unit per decoder call. A picture here is 3–5 slice NALs; handing the extra
  slices as separate units is fatal on both platform decoders — grouped 21 frames, split 0
  frames plus `Decoding error`.

All frames are distinct: 566 decoded frames, 566 unique luma hashes.

Reproduce this with the tool itself — no external decoder needed:

```
python tools/sw_v2_client.py --analyze live_link0000.h264
```

#### 1.4.3 What the camera is looking at, measured without a vision model

Per-pixel statistics over the decoded frames (the model serving this session is text-only, so
the scene is characterised numerically instead):

```
frame      Y_mean  Y_std  Ymin Ymax    U     V   edge%  >200%
    0        96.1    46.6     0  255 127.6 124.4   33.8     3.0
  113        85.4    49.3     0  255 127.2 123.9   43.2     3.7
  560        84.9    49.1     0  255 127.0 124.0   44.3     3.7
```

Full 0–255 range, ~40% of pixels above an edge threshold, chroma centred on neutral
(U≈127, V≈124) — a real, well-exposed, detailed indoor scene, not noise or a test pattern.
75.2% of pixels are static (per-pixel stdev < 3) and motion is concentrated in one horizontal
band: rows 300–400 carry 44 295 moving pixels (mean stdev 8.8) while rows 0–200 and 500–720
are flat at stdev ≈ 1.6. That band sits at the vertical centre of the frame, which is where
the S1's own chassis/gimbal enters its own view. The scene is essentially still; the camera is
not moving.

#### 1.4.4 `00/3f` is multiplexed from four senders, and the encrypted one is app-only

An earlier note called `00/3f` "a separate channel, still unidentified". It is four different
things, distinguished by sender:

| sender | payload len | count in a 20 s own session | content |
|---|---|---|---|
| `0x09` | 13 | 21 | `0300000000f5020000e6060000` — static |
| `0x09` | 21 | 21 | `0e000048440000484432003200...` — static, ASCII `HD..HD2.2` |
| `0x28` | 50 | 20 | `12100001000401000003000a0300140300...` — static, a table of u16s |
| `0xa9` | 60 | 91 | `a500` + `"00000000000000000000000000000000"` + `.` + `"ABCDEFGHIJ0123456789"` + `0000640000` — static |

All four are **announcements, not telemetry**: over 91–137 repetitions each has `unique=1`,
byte-for-byte identical. The `0x28` sender is the camera receiver, and its 50-byte payload is
a capability table.

The `1d f8`-prefixed family — `00/3f` from `0x01`→`0x02`, 224–243 B, every payload unique —
appears **only in `hs.pcap`**, the capture of the DJI app: 1 985 frames there, **zero in every
one of our own sessions**. It is not something a third party has to produce or consume, and
it is not video. It is the app's own encrypted side channel, and it is orthogonal to the
camera path.

#### 1.4.5 The encoder is a Hantro H1 driven by `dji_camera`, which takes a resolution on its command line (VERIFIED statically)

Everything §1.4 measures is produced by one process, and it is not `dji_sw_uav` (§1.5) or
`dji_hdvt_uav` — neither of those touches OMX at all. The chain, read out of the firmware dump:

* `lib/libduml_hal.so` has `libOMX.hantro.H1.video.encoder.so` as a **DT_NEEDED** and calls
  `H264EncStrmEncode` directly. Its encoder device is `duss_hal_attach_p1_venc` (`/dev/venc0..2`,
  attached from `dji.json`'s `hal/device_list`), and its control surface is
  `duss_hal_venc_set_ratectrl` / `duss_hal_venc_get_ratectrl` / `duss_hal_venc_scale`.
* The process that calls those is **`bin/dji_camera`** — Camera Service, `dji/duml/service/camera/src/cs_entry.c`,
  built `Sep 14 2020`. It also owns the wireless channel: `sw_v2_codec`, `sw_codec`,
  `start stream chnl: protocol %d, usage %d`.
* The Hantro coding control it drives exposes **`coding_ctrl.sliceSize`** — in *macroblocks*, with
  `H264EncSetCodingCtrl: ERROR Invalid sliceSize` as the guard — plus `intraArea.{enable,left,right,
  top,bottom}`, `intraSliceMap1..3` and `Intra period %d` / `New Intra period %d`. **That is the
  mechanism behind §1.4.2's rolling intra refresh with no IDR**: it is the vendor's intra-area /
  intra-slice-map feature, not a GOP setting. The HAL logs slices as `sliceCB slcIdx: %d, slcOff: %d,
  slcSize:%d`.

**Why this matters for the §1.9 lead.** `1004 = 1200` in the `3f/09` table now has a plausible
destination with the right unit: a Hantro `sliceSize` measured in macroblocks, where 1200 is exactly
one third of a 1280x720 picture. The mechanism is VERIFIED to exist; the wiring from `3f/09` to it is
still untested.

**Resolution is a camera-service setting, not a wire setting.** `dji_camera`'s getopt string is
`hnlfa:p:t:Nwr:b:` and its own usage text is:

```
run with wireless in passive mode (default)      %s [-p 9000] [-t tcp|udp|ddp|udt]
run with wireless in active mode                 %s -a 192.168.2.100 [-p 9000] [-t ...]
run without wireless                             %s -n
run with fb                                      %s -f
run with local mb                                %s -l
run with designated width & height, should be used carefully   %s -r width*height
```

`-h`/`-N`/`-w`/`-b` are not in the usage text; `-b` is most likely the `burst cap number: %d` the
strings show. The service is launched **with no arguments at all** — `service dji_camera
/system/bin/dji_camera`, `disabled`, `user root`, started by `on property:dji.factory_out=0` and
stopped by `=1` (`tools/init.rc:151`, `:252`, `:255`) — so 1280x720 is a compiled default, and the
picture size changes by restarting that service with `-r 640*360` or similar. It can also reconfigure
without a restart: `change v_format: %dx%d@%dfps` and `cs param changed, restart encoder`, with the
range coming from the sensor (`width:[%d - %d]step%d, height:[%d - %d]step%d`).

`dji.json`'s `camera_service/mb_route_table/camera` has exactly one `channel: "wl"` entry — #10,
`target: mobile`, `local_port: 10607`, `interface: iwlan0`, `protocol: sw_proto`, `priority: HIGHEST`,
`server: true` — and it is **`status: 0`**, i.e. the v1 entry is disabled. The v2 link we use is built
dynamically, not from that file.

**Honest split, and the consequence for a 3DS port.** Over the wire, the encoder knobs we can reach
are the `3f/09` table — slice size and rate control. **Picture size is not reachable over the wire**;
it needs a shell on the robot and a `dji_camera` restart. So a wire probe must not be expected to
change the resolution, and a 3DS-friendly picture is either an on-device change (needs root shell, and
the sensor's supported-mode list is only known at runtime) or a transcode on a companion box.

#### 1.4.6 Can the New 3DS hardware decoder take this stream? The arithmetic says yes (VERIFIED as arithmetic; three things unverified)

The New 3DS **MVD** (`mvd:STD`, New 3DS only) is the only hardware H.264 path on the console. Its
documented envelope, against the stream §1.4 measures:

| MVD limit (documented) | value | this stream |
|---|---|---|
| input width/height for video processing | >=48, <4672, multiple of 8 | 1280x720 -- inside |
| profiles/levels actually tested | Baseline/Main/High/High10 **Yes through Level 3.2**; 4.0 and up "No (untested)" | SPS says Main@**4.1** -- in the untested band |
| output width/height (it has a hardware scaler + YUV->RGB) | >=16 | 720p -> 400x240 is free, no CPU scaling |

**The level declaration is not the blocker.** 720p is 80x45 = **3600 macroblocks**, and at 25 fps that
is **90,000 MB/s**. ITU-T H.264 Table A-1 gives Level 3.1 MaxFS 3600 and MaxMBPS 108,000 -- so this
stream is *substantively* Level **3.1**, below MVD's tested 3.2 ceiling, even though its SPS declares
4.1. Its 1-2 Mbit/s is nowhere near 3.1's 14 Mbit/s ceiling. Caveat: at 3.1 the DPB allows only
**5 reference frames**, so if the encoder's `max_dec_frame_buffering` is larger the stream really is
above 3.1 -- and that number is still unknown, because no capture in this repo contains a single video
packet (§1.4's facts came from decoding, not from a recorded SPS).

**The buffer is the part that bites, and it is computable.** MVD's `CalculateWorkBufSize` procedure is
documented: `frame_size = aligned_w * aligned_h * 1.5`; `refs = floor(MaxDPB*1024 / frame_size)`;
`buf = frame_size * (refs + 1)`, then `+= buf/6` with `FLAG_ENABLE_EXTRA_OP`, then `+ 0xFC8`. Running it
on Nintendo's own case reproduces their published number exactly -- 854x480 at 3.2 aligns to 864x480,
refs 12, **9,438,920 bytes**, the `MVD_DEFAULT_WORKBUF_SIZE` in libctru. For this stream:

| asked at | refs | work buffer |
|---|---|---|
| Level 3.1 or 3.2, 1280x720 | 5 | **9,680,840 B** |
| Level 4.1, 1280x720 | 9 | 16,132,040 B |

So 720p needs *slightly more* than the browser's hardcoded default -- which is precisely the failure
mode the homebrew MVD player maintainer hit when sizing the buffer by a `width*height*23` heuristic.
**Use `mvdstdCalculateBufferSize()`, never `MVD_DEFAULT_WORKBUF_SIZE`.**

**What the arithmetic does not settle:** (1) whether MVD accepts **multiple slices per picture** -- the
official example feeds one NAL per picture and multi-slice support is undocumented, not known-bad;
(2) whether it can **start without an IDR**, since the example stream begins with one and the robot
never sends one (§1.4.2) -- the first ~1.8 s may be concealed garbage, which is survivable; (3) the
**link**, 1-2 Mbit/s against a measured ~1.5 Mbps 3DS WiFi ceiling, which is the constraint most likely
to decide the experience.

**Decisive test, and it needs no robot: built at `../robomaster_3ds/tests/mvd_h264/`.** Six synthetic
720p streams with this stream's shape (1280x720, 25 fps, Main + CABAC, ~1500 kbit/s) isolate the two
unknowns, and a 3DSX feeds them to MVD NAL by NAL, printing the SPS it found, the work buffer
`mvdstdCalculateBufferSize()` asked for, and a histogram of the per-NAL status codes:

| fixture | slices | IDR? | refs | level | isolates |
|---|---|---|---|---|---|
| `A_s1_idr` | 1 | yes | 5 | 3.1 | sanity: must decode |
| `B_s3_idr` | 3 | yes | 5 | 3.1 | multi-slice |
| `C_s1_noidr` | 1 | no | 1 | 3.1 | no IDR at all |
| `D_s3_noidr` | 3 | no | 1 | 3.1 | both at once |
| `E_s3_noidr_l41` | 3 | no | 1 | 4.1 | the declared level, SPS+PPS every 45 pictures |
| `F_join_mid` | 3 | no | 1 | 4.1 | joining live: starts on a P slice, references never sent |

**No CIA and no `makerom` are needed (VERIFIED against Luma3DS's source).** `sysmodules/rosalina/source/
hbloader.c`, the ExHeader-patch command, overwrites the 3DSX's service access control and dependency
list, and when `osGetFirmVersion() >= SYSTEM_VERSION(2,50,0)` (9.6+ FIRM) *and*
`svcGetSystemInfo(&dummy, 0x10001, 0) == 0` (New 3DS) it adds dependency `0x0004013020004102` (mvd) and
the `mvd:STD` service; its `kernelCaps` also set kernel release 8.0, which is what the new linear memory
mapping needs. So a plain `.3dsx` launched from the Homebrew Menu already has MVD — on New 3DS only,
which is the same condition the console test checks with `APT_CheckNew3DS()`. (A kernel-version check
would be wrong: an Old 3DS on current firmware is also >= 8.0.) The *hax 2.x payload family does not do
this, so the requirement is Luma3DS.

**Toolchain traps found while building the fixtures** (x264 r3222): `--repeat-headers` and
`--noise-boost` do not exist; `--cabac` must be passed explicitly because `--preset ultrafast` silently
drops the profile to **Baseline**, which would have made every fixture test the wrong profile; plain ABR
overshot to 2.8 Mbit/s on this pattern, so `--vbv-maxrate 1500 --vbv-bufsize 1500` pins ~1.5 Mbit/s.
`--intra-refresh` works at *macroblock* granularity and forces `ref=1`, while the robot refreshes whole
*slices* with an unknown ref count — so C/D/E test "no IDR", not "the robot's exact refresh pattern".
Dropping the IDR NALs, starting mid-picture and re-inserting SPS+PPS every N pictures are NAL-level
edits x264 cannot do, so `cut_stream.py` does them.

**One MVD call-site trap decides the whole test (VERIFIED against 3dbrew + libctru).**
`mvdstdProcessVideoFrame(buf, size, flag, out)`'s `flag` must be **0**: when it is non-zero MVD returns
`MVD_STATUS_NALUPROCFLAG` (0x17007) for `nal_unit_type 1`, "coded slice of a non-IDR picture", and skips
that NAL — SKATER uses it as a decode speed-up. Type 1 is what the robot sends for *every P slice*
(§1.4), so a non-zero flag throws the picture away and looks like a decoder rejection. `MVD_STATUS_BUSY`
(0x17002) is transient and is *not* in `MVD_CHECKNALUPROC_SUCCESS`, so the harness retries before
calling it a failure. libctru handles ProcessNALUnit's sequence id itself (0..0x11, wrapping) and
already loops on BUSY inside `mvdstdRenderVideoFrame(..., true)`.

**The console-side SPS parser is pinned to this tool's parser, and that found two bugs.** The 3DS test's
reader lives in `tests/mvd_h264/source/h264sps.c` (ctru-free by design) and `robomaster_3ds/tests/
test_h264sps.c` checks it against the same six `--sps-golden` records plus the fixture shapes — 14/14
pass. Two bugs came out of the C twin, neither of which the Python path had: the SPS header is *three*
bytes (profile, constraints, level), so skipping 16 bits instead of 8 puts `level_idc` in the wrong
place and every `ue(v)` after it reads from the wrong bit; and `se(v)`'s sign comes from the parity of
the `ue(v)` codeNum, so reading *k more bits* after it desynchronises only streams that use scaling
lists — which is exactly why the scaling-list golden record is the one that catches it. A wrong parse
here is not cosmetic: it sizes MVD's work buffer wrong, and the decoder then fails in a way that looks
like "MVD rejected the stream".

**First run on real hardware: the MVD *service* faulted, and the crash dump says the sizing was short,
not the call sequence.** The harness launched, reached `mvd:STD` (so the Luma ExHeader patch in the §1.4.6
note above is confirmed on a New 3DS), and then died. Luma's dump
(`robomaster_3ds/tests/crash_dump/crash_dump_00000000.dmp`) decodes as: arm11 core 1, exception type 3
(data abort), **current process `mvd` / title id `0004013000004102`** — the fault is inside the service,
so nothing in our process can be blamed for the instruction, and no in-process error handler could have
caught it. `far = 0x00000000`, DFSR `0x00000805` (translation fault, section), and the 96-byte code dump
disassembles as Thumb up to `0x10f51c` and then ARM, with `pc = 0x0010f530` landing on:

```
0010f51c  mov  r2, #0
0010f520  push {lr}
0010f524  mov  r3, r2
0010f528  mov  ip, r2
0010f52c  mov  lr, r2
0010f530  subs r1, #32          <- pc here (word eebd0ac0)
0010f534  stmia cs, r0!, {r2,r3,ip,lr}
```

with `r0 = 0`: a `memset`-style fill loop storing to NULL, i.e. MVD was clearing a frame buffer it had
been handed as NULL. `r1 = 0x001517e0` is that loop's remaining byte count, and it is `1382400 - 32` =
**1280×720×3/2 minus one iteration**, so the buffer being cleared is exactly one 720p YUV420 frame. The
548-byte stack dump under it is what localises the cause:

| word | reading |
|---|---|
| `0x00151800` = 1 382 400 | 1280×720×3/2 — exactly one 720p YUV420 frame |
| `0x00038400` = 230 400 | 1280×720/4 — one chroma plane |
| `0x00011b5c` = 72 540, `0x000030dc` = 12 508 | the sizes of fixture A's IDR and first P slice *as passed to MVD*, 3-byte `00 00 01` prefix included |
| `0x3012c000` / `0x2012c000` | a linear vaddr and its physaddr pair |

So the IDR went through and MVD faulted while preparing the **second** picture, with 720p frame-buffer
sizes live on the stack. That is consistent with the sizing caveat above rather than with a call-sequence
error: the level-based `CalculateWorkBufSize` formula counts frame *pixel* buffers plus a sixth and says
nothing about per-picture decoder metadata, so at 720p with 5 reference frames it under-asks. The harness
now queries all three of MVD's methods (SPS level, level 4.1, and the reference-frame method using
`num_ref_frames` from its own SPS parse), takes the maximum, and multiplies by a factor read from
`sdmc:/mvd/wbfactor.txt` (default 200 %). It also logs each NAL *before* sending it and accepts
`sdmc:/mvd/only.txt` to run one fixture, because a service fault kills the app with no chance of recovery
mid-run; and two new fixtures bisect the remaining ambiguity — `G_small` (320×240, 1 slice, IDR, refs 5,
where MVD's own sizing is trivially enough: a failure there means the call sequence is wrong and no 720p
result means anything) and `H_s1_idr_ref1` (720p, 1 slice, IDR, `ref=1`, so two frame buffers instead of
six: passes while A fails ⇒ the buffer/DPB sizing is the limit, not 720p).

One numbering trap in that path, pinned by `test_h264sps.c` now that every level is asserted: MVD's
`MVD_H264_LEVEL_*` values are Table A-1's rows *with 1.0b inserted at `0x01`*, so they are not the index
of the `level_idc` in a list — 3.1 is `0x09`, 4.1 is `0x0C`, 5.2 is `0x10`. Asking for one row too low
shrinks the work buffer, which is the failure mode above. (`level_idc` 12 is 1.3 and there is no `13`;
`level_idc` 9 covers both 1.0b and 1.1 and the mapping takes 1.1, the larger.) The harness also now
renders into its own `linearAlloc`'d buffer rather than the GSP framebuffer, so the output physaddr is
one less thing that could be the NULL.

**Second run: the sizing explanation is dead, and the sizes of the NALs themselves are the new lead.**
The harness wrote its log to `sdmc:/mvd/log.txt` before dying, and that log contradicts the paragraph
above. MVD's own `MVDSTD_CalculateWorkBufSizeConfig` answers for this SPS are 9 680 840 B at level 3.1
and 16 132 040 B at 4.1; the harness allocated 19 361 680 B (200 % of the largest) and `mvdstdInit`
returned `0x00000000`. So the buffer was not too small — 200 % of Nintendo's own number still faulted the
same way. What the log then shows is the part the dump could not:

| NAL | type | size | status | `remaining_size` |
|---|---|---|---|---|
| 1 | 7 (SPS) | 28 B | `0x17001` PARAMSET | 0 — consumed exactly |
| 2 | 8 (PPS) | 7 B | `0x17001` PARAMSET | 0 |
| 3 | 6 (SEI) | 694 B | `0x17001` PARAMSET | 0 |
| 4 | 5 (IDR) | **72 540 B** | `0x17004` INCOMPLETEPROCESSING | **72 540 — nothing consumed** |
| 5 | 1 (P) | 12 508 B | *log ends here*: the service faulted | — |

So MVD never decoded the IDR at all, and the NULL 720p frame fill is what happens one NAL later, when it
tries to build a picture whose reference does not exist. The dump's "the IDR went through" reading was
wrong. And the one number that separates the refused NAL from every consumed one is size: **72 540 B is
just over 64 KB**, and the SPS, PPS, SEI and the P slices are all far below it. Checking that against the
fixture matrix fits without exception — the two runs died on fixtures whose IDRs are 70-90 KB, and
`B`/`C`/`D`/`E`/`F`/`G` have no NAL above 27 KB.

Three changes follow, none of which needs the robot. The harness now (a) feeds back the tail when MVD
consumed *part* of a NAL, which is what 3dbrew's `remaining_size` ("total remaining unprocessed input
data ... `Buffer_end_pos = bufsize - this value`") reads like the caller should do; (b) re-sends a NAL it
consumed *none* of in pieces from `sdmc:/mvd/chunk.txt` (default 65536), which is how a per-call input cap
would show up; and (c) sends MVD command `0x00180000` after `mvdstdInit`, which 3dbrew's H.264 init
procedure lists between `0x00050100` and `0x001B0040`.  An earlier pass here claimed libctru never sends
it, on the strength of a literal-pool scan for command-header words; that scan misses this one, because
`mvdstdInit()` materialises the header as a decimal immediate (`mov r3, #1572864` = `0x00180000`, at
+0x150, stored as the command word and sent) rather than as a pool word.  Read instruction by instruction,
libctru **does** send `0x00180000` in order, between `0x00050100` and `0x001B0040`, exactly where 3dbrew
lists it — so the harness's post-init copy is a duplicate, not the only send.  The same reading confirms
`mvdstdProcessVideoFrame` = `0x00080142`, `mvdstdRenderVideoFrame` = `0x00090042` (`ControlFrameRendering`)
and that libctru keeps the `0x0..0x12` sequence number SKATER uses.
The fixture matrix was rebuilt around the size observation: the 720p reference sweep (`H`..`K`, refs 1..4,
plus `M` at refs 5) now runs at 600 kbit/s so that **no** NAL exceeds 64 KB, `A` keeps 1500 kbit/s and is
the only fixture with oversized NALs, and `L_864x480_ref5` is a control at the size the New 3DS browser
feeds MVD (`MVD_DEFAULT_WORKBUF_SIZE` is its answer). `M` passing while `A` fails is the cap; all of them
failing at any bitrate is a resolution or frame-store ceiling, and the smallest passing ref count is then
the budget. If the cap is real it is a fixture artifact and not a link problem — the S1's own slices are
12-15 KB, nowhere near 64 KB — and `B`..`F`, the multi-slice and no-IDR fixtures that decide the design,
finally get to run.

**Third run: the 64 KB cap is dead too, and the real blocker is that MVD never accepted our
configuration.** Run 3 ran the controls first (`G, L, M, B, C, D, E, F, H, I, J, K, A`) and both controls
got far enough to refute the size theory outright:

| fixture | IDR size | IDR status | next NAL |
|---|---|---|---|
| `G_small` 320×240 | 22 182 B | `0x17004`, `remaining = 22 182` — nothing consumed | P 4286 B → `0x17003` FRAMEREADY, `end_physaddr = 0x201316a6` = `0x2012c000 + 22 182` |
| `L_864x480_ref5` | 54 218 B | `0x17004`, `remaining = 54 218` | P 11 088 B → `0x17003`, `end_physaddr = 0x201393ca` = `+54 218` |
| `M_s1_idr_lowbr` 720p | 30 413 B | `0x17004`, `remaining = 30 413` | log ends at NAL 5, then the same `mvd` fault (`far=0`, `dfsr=0x805`, `pc=0x0010f530`, `r1=1280×720×3/2−32`) |

A 22 KB IDR behaves exactly like the 72 KB one, so there is no per-call input cap. And the IDR is not
merely refused: the *next* NAL returns FRAMEREADY with `end_physaddr` just past the IDR's bytes, which is
what a decoder that buffers slice NALs and completes a picture only when the following NAL arrives looks
like — so `INCOMPLETEPROCESSING` on a slice is plausibly normal, and 3dbrew's H.264 procedure never
promises one call per picture ("the parameter sets ... with the main video processing starting
afterwards").

What all three fixtures share, at 320×240 as much as at 720p, is `MVDSTD_SetConfig` and
`mvdstdRenderVideoFrame` both returning **`0xD9617109`**. Disassembling libctru's
`mvdstdRenderVideoFrame()` says what that cost, and it is the most important finding of the three runs:

```
001e0044  MVDSTD:SetConfig              <- sent first
00090042  MVDSTD:ControlFrameRendering  <- only if SetConfig returned 0x17000
```

So every fixture in every run decoded with **no configuration set by us at all** — no input size, no
output buffer, no frame-store geometry — which is exactly the state that would produce both the slice
refusals and a NULL 720p frame fill. It also explains the difference from the devkitPro example, which
does decode H.264 on real hardware: its video path never calls `MVDSTD_SetConfig` by hand, it calls
`mvdstdGenerateDefaultConfig(&config, 240, 400, 240, 400, NULL, outaddr, outaddr)` and hands that to
`mvdstdRenderVideoFrame(&config, true)`.

Two commands libctru does not wrap are the way in (both from 3dbrew, with the word layouts confirmed
against libctru's own encodings in `mvd.o`): `MVDSTD:GetConfig` `0x001D0042` (`size`, `(size<<4)|12`,
buffer ptr — "DMAs 0x11C bytes from a MVD state structure" into it) and `MVDSTD:ControlFrameRendering`
`0x00090042`. SKATER's recipe is **get-config / edit / set-config**; libctru never calls GetConfig, and
`mvdstdGenerateDefaultConfig()` memsets all `0x11C` bytes and then writes only fourteen of the seventy-one
words — `inwidth`/`inheight`, `input_type`/`output_type`, `outwidth`/`outheight`,
`physaddr_outdata0/1`, and the YCbCr→RGB constants (298/409/208/100/516) when the output type is not
`0x00020001`. Fifty-seven words therefore reach MVD as zero. The harness now dumps MVD's own config,
prints the words it differs from, and then offers MVD a table of fourteen variants and
logs each one's Result — libctru's config as-is, the devkitPro example's shape, MVD's
own state, MVD's own state with our dimensions, MVD's own state plus SKATER's whole
field list, and then single-field changes on top of libctru's (`outdata1 = outdata0`,
the crop block, the output-position block, both, `0xA8 = 1`, `0x08 = 1`, SKATER's flags
alone) plus probe-only variants that force 320×240 input and output-equals-input. The
first accepted *usable* one is re-sent last so it is the live config; if none is
accepted the harness says so and, at the second probe point only, sends
`ControlFrameRendering` on its own. `tests/mvd_h264/README.md` has the table.

Reading 3dbrew's two tables against each other also corrected a claim this note
made earlier. The word at `0xA8` is *not* a contradiction: the field table calls it
"Unknown, doesn't seem to have a visible affect on the output", and the words it
says "must be zero for video-processing" are `0xAC` and `0xD8` — which is exactly
what SKATER writes there (0), while it hard-codes 1 at `0xA8`. So the two tables
agree, and there is no documented field rule our config breaks. What the SKATER
table does settle is `physaddr_outdata1` (`0x68`): SKATER hard-codes **0** for
video processing, so a zero `outdata1` is not a requirement — the devkitPro example
passes `outaddr` for both, so both shapes are known to work, and the probe table
carries both to separate "one of these is required" from "either is fine".  And nothing in
the documented field rules is violated by our config: 1280×720 and 864×480 are both inside
video processing's 48..4672 with the low 3 bits clear, the output is 240×400, and
`physaddr_outdata0` is a non-zero 8-byte-aligned physaddr.

The error code points away from the fields as well. 3dbrew documents only two MVD
result codes with meanings: `0xD961710F` = "Invalid configuration, mainly when
setting the config", and `0xD961710A` = the wrong-input-type-for-the-mode case that
comes back from `ProcessNALUnit`. `0xD9617109` is in neither list, and the table's
own pattern (status `0x17000+n` for the documented statuses, `0xD961710F` for
"invalid configuration") makes `0x109` a different failure, not a variant of the
configuration one. So MVD is not reporting that a field failed validation.
(Run 5, §1.4.8, supersedes this reading entirely: decoded with the right bit
layout, `0x109`/`0x10D`/`0x10E` are all MVD's own module-92 codes, and the rule
they encode is geometric — out == in — not field-level.)

That leaves *when* the config is sent, and it is the one structural difference left
between this harness and the only known-working sequence. The example's loop feeds
every NAL to `ProcessNALUnit` with no config set by the caller at all, and only
calls `mvdstdRenderVideoFrame()` — which is what sends SetConfig — once a NAL comes
back as something other than `PARAMSET`/`INCOMPLETEPROCESSING`, i.e. once a frame is
ready. 3dbrew's `0x17002` BUSY entry says the same from the other side: when
`0x00090042` returns BUSY, "SKATER uses the {`MVDSTD:GetConfig`, `MVDSTD:SetConfig`,
and `0x00090042`} commands again (same config as before)" — a shipping title
re-setting the config mid-stream, after decoding has started. So the probe now runs
twice: once before the NAL loop, and once at the first frame-ready NAL if nothing was
accepted. If `mvd-own` — MVD's own state, byte for byte — is refused at the first
point and accepted at the second, the answer is timing, not fields.

The init sequence, at least, is now known to be right, and that closes a question
this note had open. Disassembling `mvdstdInit()` instruction by instruction: it sends
`Initialize` (`0x00010082`), then for video mode `0x00050100` with four zero
parameters, then `0x00180000`, then `0x001B0040`, then a `0x00090042` call whose
first parameter is 1, looped while the status is `0x17002`. The `0x001B0040`
parameter is worth noting: `moveq r9, #1` on the `syspool == NULL` path, so libctru
passes **1** — the value SKATER uses and the only one 3dbrew says writes output at
all, since any other "results in no data being written to the output buffer ...
without any errors being thrown". So MVD is already rendering with its own default
config before the caller's first NAL, and `mvdstdInit()` has already sent `0x00180000`
in order — which makes the harness's post-init copy a duplicate rather than the only
send.  Its constant `0x17000` in all three runs only shows the command was accepted,
not that it is side-effect-free; whether that duplicate is what makes `SetConfig`
fail is exactly what `cmd18.txt=0` tests.

Two smaller things the same disassembly settled. `mvdstdInit()` does `linearAlloc(workbufsize)` **in the
homebrew process** and hands it to MVD as a static buffer — which is why SYSTEM free never moved by a
single byte across a 19 MB `mvdstdInit()` in three runs, and why the harness now logs
`linearSpaceFree()`, the only counter that can see it. And the NAL loop no longer stops at the first
error: run 3 stopped at NAL 5 of 28 because the *render* failed, which threw away the rest of the
histogram, so render failures are counted separately and only twelve refused NALs in a row end a fixture.

#### 1.4.7 Run 4 on hardware: the decoder works, and SetConfig was being sent as a cache line (VERIFIED on hardware)

The fourteenth config variant settled it. Every one of them — including `mvd-own`,
MVD's own state read back with `GetConfig` and handed straight back to it — came
back `0xD9617109`, at both probe points, at 320×240 and at 864×480. No theory
about *fields* or about *timing* survives "MVD rejects its own bytes", and the
answer was in the run's own NAL log:

```
nal  1..3  t7/t8/t6   27/7/690 B  -> 0x17001 PARAMSET
nal  4     t5        22182 B      -> 0x17004 INCOMPLETEPROCESSING remaining=22182
nal  5..28 t1         143..5656 B -> 0x17003 FRAMEREADY, remaining=1
NALs processed 28, frames rendered 0, render failures 24
status OK=0 PARAMSET=3 BUSY=0 FRAMEREADY=24 INCOMPLETE=1 FLAG=0
```

Two corrections fall out of that. First, **the IDR was never refused**:
`MVD_STATUS_INCOMPLETEPROCESSING` is on libctru's own
`MVD_CHECKNALUPROC_SUCCESS` list, and the `remaining == full size` reading of it
was an artefact of how the harness reported the field — the same for the
`remaining = 1` on every slice from NAL 6 on, which is the trailing zero byte of
the next Annex-B start code. Second, **the decoder was decoding**: 24 of 28 NALs
returned `FRAMEREADY` at 320×240, and `L` behaved identically at 864×480. What
failed in all four runs is only the render half.

`GetConfig` also finally answered, and MVD's defaults are worth having on the
record because they explain the crash:

```
in 720x576  out 720x576  in_type 00020001  out_type 00041001  out0 0  out1 0
```

MVD decodes into a **720×576 frame store with no output buffer at all** until a
config is accepted — it ignores the SPS for that geometry, which is why the
320×240 fixture decoded happily. The 720p fixture's crash is that state going
wrong: `crash_dump_00000001.dmp` is `r0 = 0`, `r1 = 1280*720*3/2 - 32`, `r4 =
ffff8001` (the current-process pseudo-handle) and `r5 = 3025bf00`, a vaddr in our
linear heap — a frame fill through NULL, in a service whose frame store is
allocated inside the `mvd` process and therefore invisible to every memory
counter this app has.

The cause of the rejection is a cache-management bug in this harness, and it is
the one difference from the devkitPro example that survived every other
comparison. `MVDSTD:SetConfig` passes the config as a **static buffer**, i.e. an
address, so MVD's handler reads the 0x11C bytes out of RAM; the harness wrote them
with ordinary stores and left them in the ARM11's D-cache. libctru does not flush
them — `MVDSTD_SetConfig()` is a bare `svcSendSyncRequest` — and the example only
flushes by accident, because it calls `GSPGPU_FlushDataCache()` on its buffers
before every command. So MVD was validating stale memory in all four runs, which
is exactly the shape of "every variant refused, including MVD's own". The harness
now flushes before every SetConfig and before `mvdstdRenderVideoFrame()`, and
libctru's config for a fixture lives in a linear slot rather than on the stack so
that it can be flushed at all.

Two rules worth keeping from the same page, both of which the harness now respects
or tests: 3dbrew warns that "linear-memory vaddrs passed to this service should be
in the 0x30\* region, MVD-sysmodule doesn't support the 0x14\* region", and
`SetupOutputBuffers` (`0x001F0902`) / `OverrideOutputBuffers` (`0x00210100`) are a
pair — the latter fills "the global table used by `SetupOutputBuffers`". An earlier
pass here said both "are used by the New 3DS Internet Browser"; that is wrong, and
3dbrew's own command table says the opposite: its header column is "Used by
[Internet Browser|SKATER]" — SKATER *is* the Internet Browser — and both commands
are marked **No**; the SetupOutputBuffers page adds "This command isn't used by
SKATER". libctru wraps them as `mvdstdSetupOutputBuffers()` /
`mvdstdOverrideOutputBuffers()` which **nothing in the video path calls**. They
stay untested and off the critical path: a SKATER-shaped config does not need
them, and the flush explains the failure without them.

The 720p crash is now also *guarded*, because it destroyed a verdict: with no
config accepted, MVD's live geometry stays 720×576 and its frame store is
allocated in its own process, so a fixture whose frame store is larger than the
live config's faults the service and produces no histogram at all. The harness
compares the stream's macroblock count against the live config's and skips such a
fixture with an explanation.

What is still open is the actual design question — multi-slice, no-IDR, and the
720p reference budget — because `B`..`F` and `H`..`K` have never produced a
verdict. The decoder half was already working in run 4; what run 5 had to
answer first was whether anything was left to explain about SetConfig once the
duplicate `0x00180000` was dropped.

#### 1.4.8 Run 5 on hardware: the geometric rule — SetConfig refuses out ≠ in (VERIFIED on hardware)

Run 5 changed one thing: `cmd18.txt=0`, dropping the harness's post-init copy
of MVD command `0x00180000`. The dfbf86f disassembly had established that
`mvdstdInit()` already sends it in order, so the harness copy is a duplicate,
and the open question was whether sending it twice was what left MVD in a
state that refuses SetConfig wholesale. It was. Over the whole run — one
fixture (`G_small`, 320×240), fourteen variants tried at two probe points,
twenty-eight SetConfig calls — `0xD9617109` appears **zero times**, where run
4 returned it for every call. With the duplicate gone, SetConfig became
evaluable again, and what it evaluates is geometry.

**The rule: `MVDSTD:SetConfig` refuses every config whose output geometry
differs from its input.** Twenty-two of the twenty-eight attempts had out ≠ in
and all twenty-two came back `0xD961710d`, at both probe points, zero
exceptions: `ours` (320×240 in, 240×400 out), `mvd-own+dims`, `mvd+skater`,
`ours+out1`, `ours+crop`, `ours+ovr`, `ours+all`, `ours+a8`, `ours+range`,
`ours+skater`, `ours+smallin` — eleven distinct field combinations, all
refused identically. Six attempts had out == in; five were accepted
(`ours+ex` 240×400/240×400 at both points, `ours+bigout` 320×240/320×240 at
both points, and `mvd-own` at probe 2, whose bytes were by then MVD's live
state), and one was refused: MVD's own pristine default at probe 1, `in
720×576 out 720×576`, with `0xD961710e`.

*(Superseded by runs 7/8 — see §1.4.10. The data above stands, but the rule
is not "out == in": every out≠in variant in run 5 had an output dimension
larger than its input (at 320×240, the only output tried was 240×400, and
400 > 240). At 720p, `ours` — in 1280×720, out 240×400, out ≤ in — is
accepted. The rule is out ≤ in per dimension.)*

Decoded with 3dbrew's result layout — desc bits 0–9, module bits 10–17,
summary bits 21–26 — all three codes are MVD's own module-92 codes,
`(0xD961710D >> 10) & 0xFF = 0x5C = 92`, with descs `0x09`, `0x0D`, `0x0E`.
Only `0xD961710F` ("Invalid configuration") is documented; these three are
MVD-internal, and the run gives them meanings:

- `0xD961710d` — output geometry differs from input geometry. Purely
  geometric: twenty-two of twenty-two, both probe points, and no field
  besides the dimensions varied among the refusals.
- `0xD961710e` — fired exactly once, against MVD's pristine default, which is
  in==out but carries `physaddr_outdata0 == 0` and `output_type == 0x00041001`
  — a value matching none of libctru's documented output types (YUYV422
  `0x00010001`, BGR565 `0x00040002`, RGB565 `0x00040004`). Which of the two
  fields is the trigger is the one question the variant table cannot isolate:
  `mvd-own` differs from the pristine default in both at once, and at probe 2
  it differs in neither, because by then its bytes are bigout's. The next run
  adds `mvd-own+out0` — MVD's pristine state with only `physaddr_outdata0`
  filled — at probe 1. Accepted ⇒ `out0 == 0` was the trigger; refused
  `0x710e` ⇒ `0x41001`, or another default field, is.
- `0xD9617109` — not a field rule at all. Run 4 returned it for all
  twenty-eight attempts; run 5, with the duplicate dropped, for none. The
  duplicate was leaving MVD in a state where SetConfig is refused wholesale —
  the "wrong state" reading §1.4.7 left open was the right one.

**SetConfig genuinely stores what was sent, and keeps it.** Probe 2 opens with
a GetConfig, and the bytes it returns are `ours+bigout` verbatim: `in 320×240
out 320×240 in_type 00020001 out_type 00040002 out0 2022c000` — `0x2022c000`
is the output buffer's physaddr, per the same log's `outbuf 3022c000 / phys
2022c000` line — plus `flag_x104 = 1`, `output_width_override` /
`output_height_override = 320/240`, and `x0A8 = 1` inherited from `ours`.
Every word `tweak_ours_bigout` sent is in the live state exactly as sent. So
the old run's summary line "MVD keeps its own 720x576 default" was wrong —
MVD took `ours+bigout` at probe 1 and held it — and the timing question the
probe-2 design was built around is settled: MVD takes a config when it is
offered and keeps it. Probe 2's `mvd-own` acceptance shows the same rule from
the other side: the config MVD handed back was in==out with a filled output
buffer, and it was accepted.

**The twenty-four render failures were the harness's own fallback, not
MVD's.** The old table marked `usable` per variant at compile time, and the
only two variants MVD accepted — `ours+ex`, `ours+bigout` — were both marked
unusable: `ours+ex` because its fixed 240×400 geometry matches no fixture,
`ours+bigout` because whether its output fits the buffer depends on the
stream and a compile-time flag cannot say so per-fixture. No variant was
chosen, so the render path fell back to `cfg_ours` — the in≠out config MVD
had refused at probe 1 — and `mvdstdRenderVideoFrame()` sends SetConfig
before it renders, so every frame-ready NAL re-sent a refused config:
twenty-four `0xD961710d`, one per FRAMEREADY. Meanwhile a raw
`ControlFrameRendering` (`0x00090042`), issued with no SetConfig at all
against MVD's actual live config — bigout — returned `0x00017000` after the
BUSY loop. Rendering was never the problem; the fallback was.

The decoder was healthy throughout, as run 4 had shown: 28 NALs,
`PARAMSET=3`, `INCOMPLETE=1`, `FRAMEREADY=24`, no crash, no `0x7109`. What
remained was delivery: a config MVD accepts, a render that returns OK, and
the picture in the output buffer.

The harness now decides usability at runtime rather than at compile time.
`cfg_unusable()` rejects a variant unless its input is the stream's geometry,
its output equals its input — MVD's rule — and its BGR565 output fits the
output buffer (`outwidth * outheight * 2 <= OUT_BYTES`), the last because
`ControlFrameRendering` DMAs to `physaddr_outdata0` with no length check. The
winner is re-sent last, tracked as `cfg_last_ok` and named in the log, so the
log says which config is actually live. The render is gated on the live
config's output fitting the buffer and pointing at it; otherwise it is skipped
and counted (`render_skip`) — the safe verdict for streams whose in==out
output exceeds the buffer, like 864×480 (829440 B) or 720p (1843200 B)
against a 192000 B buffer. The frame-store-overrun guard compares the
stream's macroblock count against `cfg_last_ok`'s geometry rather than the
fixture's own. For `G_small` this flips the outcome: `ours+bigout` — 320×240
in and out, 153600 B — is usable and live, and the renders that returned
`0x710d` in run 5 should return `0x17000` and land the picture in the output
buffer. Still open: the `0x710e` trigger above, and the design questions
§1.4.7 left — multi-slice, no-IDR, and the 720p reference budget — which now
need fixture runs with a live config in place; `B`..`F` and `H`..`K` still
have no verdict.

#### 1.4.9 Run 6 on hardware: video delivered — the blocker is cleared (VERIFIED on hardware)

Run 6 is run 5's setup — `cmd18.txt=0`, `G_small` 320×240 — with the
runtime-usability harness. Every prediction held.

**The live config is named and verified.** Probe 1 tried fifteen variants:
three accepted — `ours+ex` and `mvd-own+out0`, both refused a live role by
"input geometry is not the stream's", and `ours+bigout`, "accepted and usable
for a 320x240 stream". The winner was re-sent (`re-send ours+bigout:
0x00017000`), and the harness then read MVD's state back and diffed it against
the bytes it sent: "sent vs mvd now, differing words: (0 words differ)". The
live config is byte-for-byte what was sent — direct proof of the store-what-
you-sent property run 5 had to infer from probe 2. Probe 2 never ran: MVD took
a config at probe 1 and kept it, which is the timing question settled from the
other side.

**The `0x710e` trigger is `physaddr_outdata0 == 0`.** The discriminator did
its job. `mvd-own` — MVD's pristine default, `out0 == 0`, `output_type
0x41001` — was refused `0xD961710e` again. `mvd-own+out0`, byte-identical
except `physaddr_outdata0` filled with the output buffer's physaddr, was
**accepted** (`0x00017000`). The two variants differ in exactly one word, so
the trigger is that word: MVD refuses a config with a zero output-buffer
address, and `output_type 0x41001` is acceptable to it. The geometric rule
completes to: accepted ⟺ out == in **and** out0 != 0. *(Runs 7/8 supersede
the "out == in" half — §1.4.10 — to out ≤ in per dimension; the out0 != 0
half stands.)*

**Video was delivered.** 28 NALs, `PARAMSET=3`, `INCOMPLETE=1`,
`FRAMEREADY=24`, and `frames rendered 24, render failures 0, renders skipped
0` — verdict "decoded". Every render went through `mvdstdRenderVideoFrame()`
with the live `ours+bigout` config and `physaddr_outdata0` pointing at the
output buffer (`0x2022c000`); each success was cache-invalidated and blitted
to the top screen. The twenty-four `0xD961710d` renders of run 5 were the
harness's fallback re-sending `cfg_ours`, and they are gone. The known log
artifacts are unchanged and still explained: NAL 4's IDR came back
`0x17004` INCOMPLETEPROCESSING with nothing consumed (the remaining-field
misread, §1.4.7), NAL 5's `remaining=4294949400` is the same misread, and
NAL 6's trailing 1 byte is the next start code's zero.

What this unlocks is the design half of the program's questions, now that a
config can be live: multi-slice (`B`), no-IDR (`C`..`F`), and the 720p
reference budget (`H`..`M`). With one caveat those fixtures hit first: for
864×480 and 720p streams no variant is usable today, because in==out output
(829440 B, 1843200 B) exceeds the 192000 B output buffer, so renders are
skipped and only the histogram is produced. Growing `OUT_BYTES` — linear has
~26 MB free after `mvdstdInit` — is the harness change they need. The picture
is sideways and aspect-distorted by design (a 320×240 output blitted as
240×400); the geometry mapping is the remaining cosmetic step before the
driving-station integration.

#### 1.4.10 Run 7 on hardware: the chunked re-feed kills the service; the acceptance rule revises (fixture A, 720p)

Run 7 is the first 720p run since `OUT_BYTES` grew to 1,843,200 B
(commit `31d4533`) — fixture `A` (1280×720, refs=5, 1500 kbit/s, IDR
72,540 B), `cmd18.txt=0`. It answered the acceptance question and then died
on the harness's own re-feed experiment.

**The probe table revised the geometric rule.** Fifteen variants, one probe
point (probe 2 never ran — MVD took `ours+bigout` at probe 1 and kept it):
**thirteen accepted**, including `ours` — in 1280×720, out 240×400 — which
is out ≠ in **and accepted**. The two refusals: `mvd-own` (`0xD961710e`, the
`out0 == 0` rule of §1.4.9, standing) and `ours+smallin` (input forced to
320×240, out 240×400 — output height 400 > input height 240,
`0xD961710d`). The rule is **out ≤ in per dimension AND out0 ≠ 0**, not
"out == in".

Run 6 is the control that proves it, and it is a natural experiment: the
same fifteen variants at 320×240 accepted only three (`ours+ex`,
`mvd-own+out0`, `ours+bigout`), and refused `ours` — in 320×240, out
240×400 — with `0x710d`, because there 400 > 240. Ten variants flipped from
refused (run 6) to accepted (runs 7/8): `ours`, `mvd-own+dims`, `mvd+skater`,
`ours+out1`, `ours+crop`, `ours+ovr`, `ours+all`, `ours+a8`, `ours+range`,
`ours+skater` — every one of them out 240×400 with in = the stream, refused
where the input was 320×240 and accepted where it is 1280×720. The two that
stayed refused in both runs are exactly the two the revised rule predicts:
`mvd-own` (out0 == 0) and `ours+smallin` (in forced back to 320×240, so
400 > 240 again). Across runs 5–8 — 28 + 15 + 15 + 15 = **73 SetConfig
calls** — the rule has zero exceptions. Runs 5/6's "out == in" was overfit:
every out≠in variant in those runs happened to have an output dimension
larger than its input, because at 320×240 the only output tried was 240×400.

3dbrew's field table corroborates: output video width/height "Must be >=16,
and must be <somewidth_statefield" / "<someheight_statefield" — MVD tracks a
geometry state the output must stay under, consistent with out ≤ in against
the input geometry. (`0xD9617109` — the duplicate-`0x00180000` state —
remains absent with `cmd18.txt=0`, as in runs 5/6.)

**The live config is `ours+bigout` again** — in = out = 1280×720, out_type
0x40002, out0 = 0x2022C000 — re-sent OK, and the post-SetConfig GetConfig
diff is again **0 words**: MVD stores what you send and keeps it, at 720p as
at 320×240.

**Then the chunked re-feed killed the service.** NALs 1–3 came back PARAMSET
(28 B, 7 B, 694 B). NAL 4, the 72,540 B IDR, came back `0x17004` with
`remaining = 72540` — nothing consumed, the same buffered-shape answer as
run 3's 22 KB and 54 KB IDRs, so there is still no per-call input cap. The
harness then re-fed the IDR in 65,536 B pieces ("retrying in 65536 B
pieces", log line 90) — a truncated slice, not a NAL boundary — and the log
ends there: the `mvd` service faulted on the truncated input. No Luma dump
exists for run 7 (the SD's `crash_dump_00000000.dmp` is 668 B, dated Dec 3,
predating runs 3–8); the crash location is read from the log's last line.

**Fix (commit `1eb2c88`): the chunked re-feed is removed entirely, not
gated.** The experiment it existed for is answered: the whole 72,540 B NAL
came back INCOMPLETEPROCESSING without faulting, exactly like the 22 KB IDR
at 320×240, so oversized NALs are refused exactly like small ones (buffered,
`remaining` = full size) and there is no per-call cap to find. The robot's
own slices — 12–15 KB, whole — were never the problem. A NAL MVD consumed
none of is now logged and skipped; the tail-feedback path stays only for
partial consumption, as 3dbrew's `remaining_size` reads.

#### 1.4.11 Run 8 on hardware: the rule holds at 720p; the first P slice still faults (fixture A)

Run 8 re-ran fixture `A` on the fixed build (`1eb2c88`): same probe table as
run 7, word for word — 13 of 15 accepted, the only refusals `mvd-own`
(`0x710e`) and `ours+smallin` (`0x710d`) — and `ours+bigout` (in = out =
1280×720) accepted, usable, live, 0-word diff. The revised acceptance rule
held at 720p with the fix in place.

**The crash moved one line later, and that is the finding.** NALs 1–3
PARAMSET; NAL 4, the 72,540 B IDR, buffered and logged "0 of 72540 B
consumed: skipped, not split" — run 7's fix held, no re-feed, no fault on
the IDR. The log ends line 91 at "nal 5 t1 12508 B": the app died feeding
the **first P slice**, with a live, accepted 720p config in place. That is
the first time 720p has been fed with a config MVD accepted (§1.4.9's
`ours+bigout` shape, verified 0-word diff), and it faults anyway — so
accepting a 720p config does not make 720p decode.

The crash is inferred from the log's position (no clean exit, no
"12 NALs refused" stop); no new Luma dump exists, so the signature is not
independently recorded for run 8. It is matched to runs 3/4's 720p
signature — data abort inside the `mvd` service (title `0004013000004102`),
`far = 0`, `dfsr = 0x805`, `pc = 0x0010f530`, `r1 = 1,382,368` =
1280×720×3/2 − 32 — a memset-style fill of one 720p YUV420 frame (1,382,400
B minus 32) through NULL — on the grounds that the fixture, geometry, and
failure point are identical. The frame store lives in the `mvd` process and
is invisible to every memory counter this app has.

**Pixel-count correlation.** The fixtures that survived the same IDR→P
sequence in run 3 (`G`'s and `L`'s P slices returned FRAMEREADY) and the ones
that faulted:

| fixture | geometry | px/frame | frame size (YUV420) | IDR→P outcome |
|---|---|---|---|---|
| `G_small` | 320×240 | 76,800 | 115,200 B | survived (run 3 FRAMEREADY; runs 5/6: 24 frames) |
| `L` | 864×480 | 414,720 | 622,080 B | survived (run 3 FRAMEREADY) |
| `M` | 1280×720, 600 kbit/s (no NAL > 64 KB) | 921,600 | 1,382,400 B | faulted (run 3, NAL 5) |
| `A` | 1280×720, 1500 kbit/s | 921,600 | 1,382,400 B | faulted (runs 3, 7, 8) |

`L`'s pixel count, 414,720, is exactly 720×576's — the pristine default
geometry. Under a store fixed at init, `L`'s frames fit the 622,080 B
per-frame store exactly, `G`'s fit trivially, and 720p's 1,382,400 B does
not. `M` faulting at 600 kbit/s rules NAL size and bitrate out; the work
buffer was ruled out earlier (the harness allocates 200% of MVD's own
sizing answer and `mvdstdInit` returns OK; run 2 showed 200% still faults).

**Two candidate mechanisms, both inside the `mvd` process:**

1. **The frame store is fixed at init at the pristine 720×576 geometry**
   (622,080 B/frame) and `SetConfig` stores but never resizes it — 3dbrew:
   "The configuration doesn't seem to change at all while SKATER is running
   video processing". The IDR is buffered (§1.4.7) and only written when the
   following NAL completes the picture, so the overflow lands on NAL 5's
   processing, exactly where the log ends.
2. **Lazy DPB allocation failure.** refs = 5 → the harness's frame-store
   estimate is 6 × 1,382,400 B = 8,294,400 B (~8.3 MB, five reference frames
   plus the current one; MVD's own "5 refs" sizing answer is 6,979,584 B).
   The IDR is intra-only and needs no reference; the first P slice is the
   first point the decoder needs a DPB, so the allocation lands on NAL 5 —
   fails, and the frame fill goes through NULL. The `far = 0` signature
   (fill through NULL, not past a small buffer's end) leans toward this.

Both predict 720p faulting regardless of config acceptance, which is what
run 8 shows. `L` (refs = 5, DPB 6 × 622,080 B = 3,732,480 B) surviving run 3
puts any total-DPB threshold between 3.7 MB and 8.3 MB — or puts the
structural limit on the per-frame size (1,382,400 B vs 622,080 B).

**Run 9: fixture `H` discriminates.** `H_s1_idr_ref1.264` (720p, refs = 1,
314,020 B, 600 kbit/s — no NAL > 64 KB, so it also removes the oversized-NAL
variable; `M`'s run-3 fault already established that is not the cause) is
the clean pair against `M`: same geometry, same bitrate class, refs 1 vs 5.
The DPB shrinks 6 × 1,382,400 → 2 × 1,382,400 B (~8.3 MB → ~2.8 MB).

- **`H` survives** → the crash is DPB-size-driven; the reference budget
  matters. The robot's `num_ref_frames` is unknown (no capture holds a video
  packet), so a transcode to a smaller ref count is likely needed anyway;
  `I`..`K` (refs 2..4) + `M` then map the exact budget (DPB 4.1 / 5.5 /
  6.9 / 8.3 MB).
- **`H` faults with the same signature** → the per-frame size (1,382,400 B)
  against the pristine 720×576 store (622,080 B/frame) is structural. Declare
  720p unsupported in this MVD state and pivot: a root shell on the robot to
  relaunch `dji_camera -r width*height` (§1.4.5 — the picture size is not
  reachable over the wire), or a transcode on a companion box.

Every remaining design fixture (`B`..`M`) is 720p, so all of the design
questions — multi-slice, no-IDR, reference budget — wait on `H`'s outcome or
the 720p-unsupported declaration. *(Run 9's outcome: §1.4.12 — `H` faulted
with the same signature, now dump-proven; candidate 2 is dead and 720p is
declared unsupported.)*

#### 1.4.12 Run 9 on hardware: `H` (refs=1) faults identically — 720p is unsupported, and the dump proves it

Run 9 = fixture `H` (720p, refs=1, 314,020 B, 600 kbit/s), `cmd18.txt=0`,
the comment-fixed build of `1eb2c88` (commit `7a36bc2`; no behavior change).

**The log is runs 7/8's, word for word, down to the failure point.** Probe
table identical — 13 of 15 accepted, the only refusals `mvd-own` (`0x710e`)
and `ours+smallin` (`0x710d`); `ours+bigout` (in = out = 1280×720) accepted,
usable, live, 0-word diff. NALs 1–3 PARAMSET. NAL 4, the IDR — now only
30,413 B (refs=1 and 600 kbit/s shrink it from A's 72,540 B) — buffered
`0x17004` `remaining=30413`, logged "0 of 30413 B consumed: skipped, not
split": the run-7 fix held, no re-feed, no fault on the IDR. The log ends
line 91 at "nal 5 t1 5186 B": the app died feeding the **first P slice**,
with a live, accepted 720p config in place — the same point runs 3 (`M`) and
8 (`A`) died.

**This time there is a Luma dump** (`crash_dump_00000001.dmp`, 792 B, arm11
core 1) — the 720p signature that runs 3/7/8 could only infer from log
position is now dump-proven, and it is the §1.4.6 signature exactly:

- process `mvd`, titleid `0004013000004102` (the fault is inside the
  service), exception type 3 (data abort), `pc = 0x0010f530`, `far = 0`,
  `dfsr = 0x00000805` (translation fault, second level), `r0 = 0`,
  `r1 = 0x001517e0` = 1,382,368 = 1280×720×3/2 − 32.
- The faulting instruction (ARM, spsr.T=0) is a **zero-fill loop storing to
  NULL**: `10f52c subs r1, r1, #32` / `10f530 stmiacs r0!, {r2,r3,ip,lr}`
  with r2=r3=ip=lr=0 — 16 B per store, r1 counting down from exactly one
  720p frame (1,382,400 B) in steps of 32. MVD is clearing a frame buffer it
  was handed as NULL.
- The stack carries **H's own NAL sizes** — 30,413 (nal 4's IDR), 5,186 (nal
  5's P slice, appearing four times) — plus 1,382,400 (the frame size) and
  230,400 (one chroma plane, 640×360). The crash is definitively inside the
  first P slice's processing, with 720p frame arithmetic live on the stack.
- `r4 = 0xffff8001` and `r5 = 0x303ef300` (a linear vaddr) match the register
  shape of the §1.4.7-era dump (`r4 = ffff8001`, `r5 = 3025bf00`).

**The DPB theory is dead.** H's DPB is 2 × 1,382,400 B ≈ 2.8 MB (refs=1) —
a third of M's ~8.3 MB (refs=5) — and it faulted at the same instruction with
the same registers. §1.4.11's candidate 2 (lazy DPB allocation failure,
ref-count-driven) is refuted: the fault is not ref-count-driven. Fixtures
`I`..`K` (refs 2..4) are no longer worth a run — there is no budget to map,
because the limit is per-frame, not total.

**Candidate 1 is what remains, and the pixel table now has its mechanism.**
The pristine store is 720×576 → 622,080 B/frame. `L` (864×480 = 414,720 px =
622,080 B/frame) fits the store's per-frame size *exactly* — that is why run
3's `L` survived; `G` (115,200 B/frame) fits trivially; 720p (1,382,400 B/
frame = 2.22× the store frame) has nowhere to live. SetConfig changes the
geometry MVD *stores* (0-word diff, runs 7/8/9) but not the store itself —
3dbrew: "The configuration doesn't seem to change at all while SKATER is
running video processing". The IDR is buffered (§1.4.7) and never decoded;
the first P slice is the first real frame fill, and a frame of the configured
720p geometry has no slot in a store built for 720×576 — the frame pointer
comes back NULL and the fill faults at `far = 0`. (The dump's NULL, not an
overflow past a valid frame, says the frame-acquisition path returned NULL —
the store has no frame matching the configured geometry.)

**Verdict: 720p is unsupported in this MVD state.** The ceiling is the
pristine 720×576 frame store (622,080 B/frame, 414,720 px). Any stream whose
per-frame size exceeds it faults on the first decoded frame regardless of
config acceptance, ref count, bitrate, or NAL size. The exact pixel ceiling
is not pinned — the only data point at the boundary is 414,720 px (survives)
and the next one tested is 921,600 px (faults) — but 720p is 2.22× over, and
no wire-level or harness-level lever resizes the store: `mvdstdInit` takes no
geometry (`MVDSTD_InitStruct` has no geometry field), `SetConfig` stores but
does not resize (proven, 0-word diff, still faults), and no MVD command
resizes a frame store (3dbrew's table; `SetupOutputBuffers` /
`OverrideOutputBuffers` are unused by SKATER, §1.4.7, and are output-buffer
APIs, not frame-store APIs). The work buffer was ruled out (run 2: 200% of
MVD's sizing still faults; `mvdstdInit` returns OK).

**Pivot (pre-agreed in §1.4.11).** The robot's picture size is not reachable
over the wire (§1.4.5 — `dji_camera -r width*height` is a command-line
argument, launched with no args). Two routes, both requiring hardware the
user controls:

1. **Root shell on the robot**, relaunch `dji_camera` at ≤ 720×576 (e.g.
   `-r 720*576` or smaller). The stream then fits the 3DS's store as-is and
   every wire-level finding in §1.4 applies unchanged.
2. **Transcode on a companion box** (720p → ≤ 414,720 px, ideally ≤ 720×576)
   before forwarding to the 3DS.

Either way the 3DS-side video path is proven for streams ≤ 720×576: runs 5–9
establish the full chain — config acceptance rule (out ≤ in per dimension AND
out0 ≠ 0), slice buffering, PARAMSET handling, IDR→P decode (run 6 delivered
24 frames at 320×240; run 3's `L` decoded at 864×480), and render. What
remains is source-side picture size, not the 3DS.

**Dump archaeology, for the record.** The SD's `crash_dump_00000000.dmp`
(668 B, Dec 3) is a *different* fault — `pc = 0x001034ec`, `far = 4`, a
NULL+4 load (`ldr r1, [r1, #4]` with r1=0, a pointer-chain walk), with L's
IDR/P sizes (54,218 / 11,088) on the stack. It is not the 720p signature and
predates runs 7–9; it is kept as-is. The runs 3/4 signature was recorded from
the repo's `tests/crash_dump/` copies (§1.4.6 decoded run 1's, §1.4.7
describes the surviving `crash_dump_00000001.dmp` there), which have since
been cleaned (that directory is gitignored); run 9's dump is the first one on
record that proves the signature directly.

### 1.5 Who owns UDP 10607 — `dji_sw_uav` is a bridge, not a server (VERIFIED statically)

`dji_sw_uav` is the whole 10607 service and it is tiny: 96 symbols, of which 8 are real code
([`../tools/ghidra/decompiled/dji_sw_uav.c`](../tools/ghidra/decompiled/dji_sw_uav.c)).
It contains **no command handling at all** — no `cmd_set` switch, no `3f`, no `48`. Everything
it does is move bytes between UDP 10607 and the on-device duss bus. That single fact explains
the §1.3 dead-end: a `3f` frame sent to 10607 is not "rejected", it is *routed*, and whether
anything answers depends entirely on the route table.

**Address base — read every Ghidra `@ address` in these listings as `+0x10000`.** Ghidra loaded
`dji_hdvt_uav`, `dji_sw_uav` and `libduml_frwk.so` at base `0x10000`, so the ELF symbol address
is the printed one minus `0x10000`. Measured, not assumed: cross-referencing the `.c` headers
against the ELF symbol tables gives a delta histogram of exactly `{0x10000: 821}` for
`libduml_frwk.so`, and the same `0x10000` for the nine named functions `dji_hdvt_uav` shares
with its symtab. Confirmed independently in the stripped `dji_sw_uav` (no symtab at all):
Ghidra's `main @ 0x11c30` is really `0x1c30`, where the disassembly opens with a clean
`push.w {r4-r8,lr}` + `sub.w sp, sp, #0x650` matching the decompiled frame. A `0xFFFF` delta
looks right at first because ELF thumb symbols carry the low bit set — `0x45b05` vs Ghidra's
`0x55b04` — but the true delta is `0x10000` once the bit is cleared. This matters: every
address scan for a handler pointer done with the Ghidra number finds nothing, which is exactly
how the §1.6 dispatch hunt stalled. `tools/elf_table_at.py --sym <name>` now resolves names to
real addresses directly.

`main` @ `0x1c30` (Ghidra `0x11c30`), in order:

```
duss_sketch_initialize(...)                     the dji.json config system
duss_sketch_get_config_file_name()
duss_mb_create_route_table(cfg, ..., 73000, &rt, &buf)   route table from the SAME dji.json
duss_event_create_client(...) / duss_event_start_client  join the duss bus as a client
SW_Uav_Dsock_Handle_Create(10000, 0, 1000, 1000)         bind local UDP 10000, then loop:
    recv 1 byte:  01 -> FUN_00011984 -> SW_Pro_Uav_Entry_Start(entry, 0x296f, 1, 1)
                  02 -> tear the four threads down + SW_Pro_Uav_Entry_Stop
                  03 -> SW_Pro_Uav_Stream_Get_Pkt_Status, report queue depth
    reply: {u8 cmd, u8 status, u8 stream_active, u8 queue_nonempty}
```

So **the 10607 socket does not exist until something tells `dji_sw_uav` to open it** —
`SW_Pro_Uav_Entry_Start` @ `0x4593d` (symtab, thumb) is what calls
`Udp_Create(handle, 10607, 10, -1)` and spawns the two link threads (entry points `0x45a13`,
`0x45a39`; Ghidra leaves them inside the `Entry_Start` range because they are only ever
referenced as pointers). The trigger comes from
local UDP 10000, i.e. from the same service supervisor that owns `dji.network_service` — which
is why `setprop dji.network_service 0` takes 10607 and SSH down with it.

The four relay threads and their local port pairs (`SW_Uav_Dsock_Handle_Create(bind, peer)`):

| thread | bind → peer | direction |
|---|---|---|
| `FUN_000117f8` | `10001` → `20001` | local recv → wait queue → into the link |
| `FUN_000113b8` | `10002` → `20002` | local recv → `SW_Pro_Uav_Download_Send` |
| `FUN_0001106c` | `10003` → `20003` | local recv → `SW_Pro_Uav_Osd_Send` |
| `FUN_00011564` | wait queue → link | `SW_Pro_Uav_Stream_Send` (this is the video out) |

The link-side receive pump is `SW_Pro_Uav_Pro_Recv` @ `0x45815` (symtab): it is a plain byte
reader over
a `SW_Wait_Queue`, not a parser — it hands reassembled bytes to whoever owns the entry, and the
bus client created in `main` is what puts them somewhere. **INFERENCE (strong):** a DUML v2
frame arriving on 10607 is delivered to the duss bus and dispatched by its `to` packid through
the `dji.json` route table, exactly like the USB and TCP paths. That makes the `3f` silence a
destination problem, not a policy problem: our probes defaulted to `--dst 0x09` (`dji_hdvt_uav`),
while the actuation receivers on the verified paths are chassis `0x21`, gimbal `0xb0`, gun
`0x51` (`13` §2.1).

**That inference is FALSIFIED (VERIFIED live).** `tools/sw_v2_client.py --manage --send 3f/d1
--payload 01 --dst D` for `D` = `0x09`, `0x21`, `0xb0`, `0x04`, `0x28`, `0x01`, on both type-4
and type-5: **no reply at any destination**, and telemetry keeps flowing regardless. So it is
not a destination problem — the `3f` SDK cmdset is simply not reachable through this bridge at
all, which is what §1.6 and §1.7 then explain.

### 1.6 The app drives hdvt's own modules, not the SDK cmdset (VERIFIED statically)

`dji_hdvt_uav` builds a 26-entry module table at `FUN_000239bc` @ `0x139bc` (Ghidra `0x239bc`; a
`std::map` lookup `FUN_000237b0` @ `0x137b0`, used by the logger `FUN_00023858` @ `0x13858` to
prefix each line with
its module name). The tag→name mapping, read off the string slots in id order:

| tag | module | tag | module | tag | module |
|---|---|---|---|---|---|
| `0x00` | `rmState` | `0x0f` | `goBackEvent` | `0x16` | `chassisCtrl` |
| `0x01` | `rmSeting` | `0x10` | `offControlEvent` | `0x17` | `soundCtrl` |
| `0x02` | `rmBlooding` | `0x11` | `playEmojiEvent` | `0x18` | `lightCtrl` |
| `0x03` | `moveMode` | `0x12` | `interConnEvent` | `0x19` | `gunCtrl` |
| `0x04` | `lowPower` | `0x13` | `taskCtrl` | `0x1a` | `irCtrl` |
| `0x06` | `Event` | `0x14` | **`stickCtrl`** | `0x1b` | `armorCtrl` |
| `0x07` | `hitEvent` | `0x15` | **`gimbalCtrl`** | `0x1c` | `visionCtrl` |
| `0x08` | `impactEvent` | | | | |
| `0x09` | `rollOverEvent` | | | | |
| `0x0a` | `staticHillEvent` | | | | |
| `0x0b` | `skillSendEvent` | | | | |
| `0x0c` | `skillRecvEvent` | | | | |

The control-shaped ones (`stickCtrl`, `gimbalCtrl`, `chassisCtrl`, `gunCtrl`, `taskCtrl`) are
hdvt-internal: they are reached from the mobile path, and none of them is an SDK `0x3f`
command. The stick handler is `FUN_0001fb74` @ `0xfb74` (Ghidra `0x1fb74`), in
`src/rm/rm_game_system.cpp`, and
its log lines name the fields outright:

```
stickCtrl shoot = %d
stickCtrl gimbal_yaw = %d, gimbal_pitch = %d, gimbal_valid = %d,
            chassis_a = %d, chassis_e = %d, chassis_valid = %d
stickCtrl wheel = %d
```

It copies **11 bytes** out of the incoming payload (`u32` + `u32` + `u16` + `u8` at struct
offsets `0x4b4..0x4be`) and decodes them as bit fields: `& 1` and `(& 3) >> 1` as flags, then
`(& 0x7ffff) >> 8` and `(& 0x3fff) >> 3` — 11-bit and 14-bit slices. **INFERENCE:** that is
SBUS-style 11-bit channel packing, i.e. the app sends a compact RC frame, not a DUML SDK
velocity command, and hdvt converts it into chassis/gimbal motion itself. Supporting strings in
the same binary: `sendStickDataToChassis`, `sendStickDataToGimbal`, `processStickState`,
`setStickSensity`, `DB_DATA_STICK_VALID_INFO_PACKET`, and `robot roll over, close stick`.

**But that handler is the RC/SBUS path, not the app's (VERIFIED).** It opens with
`if (param_2 != 0xd)` — it *rejects any payload that is not 13 bytes* — while every app frame on
10607 carries 12. And the `0x400` in `FUN_00030464` @ `0x20464` is SBUS centre (1024): that
routine normalises a `u16` stick pair and adds `0x400`, and `FUN_00035e68` @ `0x25e68` then
packs a 12×`u16` array into an SBUS frame with `(v & 0x7ff) << 0xb` — 11-bit channels — and
publishes it via `duss_event_send`. That is hdvt talking **out** to the chassis/gimbal, so it
constrains the actuator interface, not the app's wire format.

**The static route to the app's frame is closed (VERIFIED, negative).** With the address base
fixed, `tools/elf_table_at.py` walks the real `SHT_REL` sections (1453 relocations, ARM 32-bit:
8-byte entries, addend in the target word) and **no relocation has addend `0xfb74` or `0xfb75`**;
disassembling all of `.text` (`0x6840`+`0x7f97e`) in both ARM and Thumb finds **no `bl` to
`0xfb74`** either, and no literal-pool word anywhere in the file holds that address. So the
handler is installed by a runtime-built table, and reading the app's frame layout out of hdvt
means emulating that registration — more work than just capturing the frame. Stop here and take
the capture.

**The gap this exposes.** Every capture we hold of the DJI app (`hs.pcap`) contains only
`00/01` version polls, `00/3f` buffer traffic and `40/*` config — **no actuation frame at all**,
because nobody drove the robot during that capture. The app's control frame on 10607 has
therefore never been observed. Since the payloads on this transport are plaintext DUML v2, the
way to settle it is not more static work: it is one capture taken while the official app drives
the robot, then replay what it sent. `tools/sw_v2_client.py --selftest <pcap>` already decodes
such a capture. §1.7 closes most of it.

> **One wording fix, from the header correction.** "No actuation frame at all" was too strong: the
> control frames *were* present in every app capture (that is the `00/01` row — SPECIAL set, type-4,
> §1.3) and their payloads were identical because the sticks were at centre. What was missing was
> **stick input**, not the frame. The paragraph's conclusion is unchanged and §1.9 supplies the
> driven capture.

### 1.7 The app's session, captured on the robot itself (VERIFIED on the wire)

> **Read with §1.9.** This section was written before the header was corrected and before anyone
> drove the robot during a capture, so two of its readings are wrong and are kept here as the
> record: the "12 B" payloads are **11 B** (the extra byte was the cmd_id — the idle constant is
> `0000042000010840000210`, not `040000042000010840000210`), and the `00/01` frame it calls a
> "periodic client advertisement/keepalive" **is the stick frame**, sitting at its all-centre idle
> value because the robot was not being driven. The `TT/SS` labels are (cmd_type, cmd_set); see the
> shorthand note in §1.3.

First capture taken **on the S1** rather than on a third-party client, so it sees the real app
end to end: `tcpdump -s 0 -i wlan0 -w /data/local/tmp/drive.pcap`, 26 651 packets over 70.8 s,
phone `192.168.2.20` → robot AP `192.168.2.1`. Analysis:
`tools/sw_v2_client.py --inventory drive.pcap`.

**Port and link layout (VERIFIED).**

* The app binds **UDP source port 10608** and talks to the robot's 10607. 26 597 of 26 651
  frames are that pair; the rest is mDNS, DHCP and ARP. **There is no TCP in the capture at
  all** — the app's session is UDP-only, so 22350 plays no part in it.
* The whole session — control, telemetry **and** video — rides **one** sw_v2 link, `link_id`
  `0xcb6` (24 217 packets, the only link id present). The `0x1d44` / `0x71ec` pair in `hs.pcap`
  is therefore **not** a fixed control/media split: the link id is per-session (§1.4 already
  showed a bare manage on one link streams video). Treat `link_id` as an opaque session token.

**Steady state, app connected and idle.** Only two shapes cross from app to robot at any rate:

| shape | sw_v2 type | rate | payload |
|---|---|---|---|
| `00/01` mobile → `0x09` | 4 (client ctrl) | **10.9 Hz** | 12 B, **byte-identical in all 525 frames**: `040000042000010840000210` |
| `00/3f` mobile → `0x09` | 5 (client reliable) | 1.0 Hz | 4 B, state-dependent: `040b0100` → `04000100` → `04020102` |

Everything else app→robot is a connect-time burst of `40/*` on type 5: `40/00` + `40/3f` to the
media host `0x28`, `40/48` to `0x09` (telemetry subscribe, including a 48-byte uuid list
`0302010000059f22626809000200…`), `40/02` to `0x01`, `40/07` to `0x07`, `40/3f` to `0xa9`/`0xc9`.
Robot→app is `40/48` telemetry on type 1 at **10.3 Hz** (12-byte and 62-byte variants), `00/02`
at 4.9 Hz, `00/3f` from `0xa9` at 4.4 Hz, `00/07` from `0x07` at 1 Hz, and 19 517 type-2 video
packets.

**The negative result, and it is the important one.** The app never sent stick data in this
capture. Every `00/01` payload is identical, and the robot's own telemetry confirms it was
still: the 62-byte `40/48` variant carries float32 position/velocity triples that stay in the
±0.008 band for the entire window (`237d3abc 94e53800 00000000` at t=17.9,
`9bb37d3a ed6eb938 00000000` at t=40.8). So the actuation frame is **still unobserved**, and
`--inventory` is what proves it: after this capture the only app→robot shape at stick rate is
`00/01`, and it does not vary.

**`00/01` is not SBUS-packed (VERIFIED by decoding).** Unpacking
`04 00 00 04 20 00 01 08 40 00 02 10` as LSB-first 11-bit channels gives
`4, 0, 144, 0, 136, 512, 0, 16, 16` — nowhere near a centred stick set, so the §1.6 SBUS
hypothesis does not apply to this frame. It also cannot be the SBUS path at all: hdvt's SBUS
handler `FUN_0001fb74` rejects any payload that is not **13** bytes (`if (param_2 != 0xd)` logs
and continues), and this frame carries 12. **INFERENCE:** `00/01` is a periodic client
advertisement/keepalive — its three 4-byte groups `04000004` `20000108` `40000210` have the
same shape as the QoS triples in the manage request — and the app's stick frame is a shape that
**only appears on the wire while the sticks are deflected**, which is why two idle captures
(`hs.pcap`, `drive.pcap`) both miss it.

**Tool correction that this capture forced.** `iter_datagrams` mis-stripped the Linux cooked v1
header by 6 bytes, so every `-i any` capture parsed as zero sw_v2 packets. SLL is **16** bytes
with the protocol field at offset 14, not 22. Fixed in `tools/sw_v2_client.py`. Captures taken
with `tcpdump -i wlan0` (DLT_EN10MB) were never affected, which is why this went unnoticed.

**Capture gotchas, all hit in this session (VERIFIED).** `tcpdump` on the S1 is
`/system/bin/tcpdump` and works with `-s 0`. A `tcpdump` started from a short `adb shell`
command dies of SIGHUP when the shell exits — keep the `adb shell` alive for the whole capture.
`adb exec-out 'tcpdump -w -'` fails outright with `error: closed`, so capture to a file on
`/data/local/tmp` and `adb pull` it. And the interface **does** flap mid-session: when the app
takes over, the robot switches STA→AP (`wlan0` goes `192.168.1.172` → `192.168.2.1`) and
tcpdump on `-i wlan0` exits with `pcap_loop: The interface went down`. Capture with `-i any`.

**The disk trap, and a false conclusion it caused (VERIFIED).** `/data` is a **992 MB**
partition. An unfiltered `udp port 10607` capture runs at ~614 KB/s because of the video, and a
10-minute one filled the partition to 16 MB free. The *next* capture then came back as exactly
**4096 bytes covering 0.3 s**, and `--inventory` on it looked like an idle app. It was ENOSPC:
tcpdump reported `3000 packets captured` and wrote a **0-byte** file. Two rules follow: bound a
capture by packet count (`-c N`) instead of duration, and check `df /data` first — the device has
no `pkill`, so a timer-based stop is not available anyway. `ls -l` on a running capture is not a
liveness signal either: the file sits at one 4 KB block until libpcap flushes.

**Filter out the video (VERIFIED, 1000× smaller).** A connected session is 240 782 type-2
(video) packets against 29 360 control packets. The sw_v2 packet type is UDP payload byte 6, and
BPF's `udp[N]` counts from the UDP header, so the type is `udp[14]`:

```
'udp dst port 10607 or (udp src port 10607 and udp[14] == 1)'
```

That keeps everything the app sends plus the robot's type-1 telemetry and drops the stream: 3000
packets in 314 KB instead of 365 MB for the same session.

### 1.8 The motion gate — proving a capture is worthless before reading it (VERIFIED)

A second 596 s capture (`-c`-less, 328 624 sw_v2 packets) looked like a fresh app session and was
**also** connected-but-idle: 6569 `00/01` frames at 11.0 Hz, payload byte-identical across all of
them, and 596 `00/3f` frames at 1.0 Hz. The tell is not the app side — it is the robot's own
telemetry. The 62-byte `40/48` payload carries three float32 triples at offsets
`26/30/34`, `38/42/46`, `50/54/58` (not 4-byte aligned against the payload start, which is why a
naive float scan returns denormal garbage and reads as "the robot is moving"): a still robot
keeps every one inside ~0.01 for the whole capture. Both captures give the same statistics to
three decimals — `max` 0.0086 vs 0.0081 at offset 27 — so neither contains driving.

**Retraction of the offset table, 2026-12-01.** This section originally listed
`27/31/35`, `39/43/47`, `51/55/59`, and every downstream tool copied it. Those numbers were
measured against the **old 10-byte v2 header**, which counted the cmd_id as payload byte 0; the
header is 11 bytes (§1.3), so the correct table is exactly one byte earlier. The measurements
themselves stand — the same frames, the same statistics, just a different base — but the offsets
as printed now read 1e16-scale garbage, which would make the gate report motion in an idle
capture instead of refusing. §1.10 names the fields: `ns_pos` at 26, `ns_vel` at 38 and 50.

`tools/sw_v2_client.py --motion <pcap>` computes exactly that and prints a verdict, and
`tools/drive_capture.sh` is now the one-command path: it checks free space, captures with the
video-free filter and `-c`, pulls, runs the motion gate, and only then runs `--inventory`. Run
it, drive for ~20 s, and the actuation frame either appears as a new many-unique app→robot shape
or it does not.

Also fixed in `--inventory`: the uniqueness column printed `>=1` whenever a shape had more than
512 frames, even when every payload was identical. `unique=1` on a shape with 6569 frames *is*
the headline result, and it was being rendered as if it were an uncounted floor.

### 1.9 The actuation frame — `SPECIAL/RM_CONTROL` (`01/04`) **is** the stick frame (VERIFIED on the wire)

The first capture that passed the §1.8 motion gate (`drive3.pcap`: 40 000 packets, 271.3 s,
verdict **MOVED** — 236 of 262 telemetry samples above 0.05) settles §1.7's open question. The
frame was there all along; it is the same shape, and its idle payload is simply the all-centre
stick set. **The §1.7 INFERENCE that this frame is a keepalive is wrong**, and so is the earlier
reading of byte 1 as a "mode 0-3" field.

> **Naming correction (2026-12-01).** Everything in this section used to be written `00/01`, with
> `flags 0x20`. That was the §1.3 header misread: the pair is **(cmd_type `0x00`, cmd_set `0x01`)**
> and the cmd_id `0x04` was being counted as payload byte 0. The frame is
> **`DUSS_MB_CMDSET_SPECIAL` / `DUSS_MB_CMD_SPECIAL_RM_CONTROL`** — `cmd_set 0x01`, `cmd_id 0x04`,
> sent as a plain REQ. `tools/pcap_cmds.py` names it; the SDK's own builder
> (`dji_sdk_src/robomaster/duss_event_msg.py:106-113`) fixes the layout. The wire bytes are
> unchanged, which is why every live test in this section still worked.

**Shape (VERIFIED).** `cmd_type 0x00`, `cmd_set 0x01`, `cmd_id 0x04`, `from 0x02` (mobile) →
`to 0x09` (`dji_hdvt_uav`), inside a **type-4** packet, frame `seq` incrementing per frame. 6131
frames in the capture, 512+ unique payloads, **22.6 Hz** average — 11 Hz idle, ~50 Hz while
driving. The app sends nothing else at stick rate, so this is the actuation path.

**Layout (VERIFIED, 11 bytes = 88 bits, LSB-first).** Seven **11-bit** channels starting at bit
`8 + 11*k`, centre **1024**. Bits 0-1 are the mask below; bits 2-7 are zero in every frame; **bit
85 is the fire button** (see the fire subsection); bits 86-87 are zero. That the channels are
11-bit LSB-first is confirmed arithmetically by the idle constant `0000042000010840000210`: its
set bits are 25, 36, 47, 58, 69, 80 — step 11 from 25, and each is the 1024 bit of one channel
(ch0 and ch1 contribute the shared low bits of byte 2). The old 12-byte reading, with channels at
`16 + 11*k` and a "constant bit 2", was the cmd_id byte `0x04` prepended to the payload: bit 2 is
bit 2 of `0x04`, and the "bit 93" flag was bit 81 of the 11-byte view, i.e. ch6's 1024 bit.

**Channels (VERIFIED).** Only ch0, ch1, ch4 and ch6 ever leave centre, and they move in
**co-deflected pairs** `(0,1)` and `(4,6)` — the two on-screen sticks. ch2, ch3 and ch5 sit at
1024 always. Full app travel is `1024 ± 660` (observed min 364, max 1684).

**Byte 0 bits 0-1 are a 2-bit engaged-stick mask (VERIFIED by cross-tab over all 6131 frames).**
bit0 = the ch0/ch1 stick is being held, bit1 = the ch4/ch6 stick is. Cross-tab of the mask against
"which pair is deflected":

| mask | ch0/ch1 centred | ch0/ch1 deflected | ch4/ch6 centred | ch4/ch6 deflected |
|---|---|---|---|---|
| 0 | 3146 | **0** | 3112 | 34 |
| 1 | 213 | 449 | 604 | 7 |
| 2 | **1824** | **0** | 787 | 1037 |
| 3 | 123 | 430 | 297 | 253 |

The mask **leads** the deflection — it is set the moment a finger touches and clears a few frames
after release, so mask≠0 with centred channels is normal. What never happens is a deflected
channel with its mask bit clear: **3146/3146** mask-0 frames have ch0 and ch1 at centre.

**Bit 85 is the fire button (VERIFIED, causally).** In `app_all.pcap` — one session in which the
operator drove and then pressed the fire button — **155 of 2 322** stick frames set bit 85, and
they arrive in **9 contiguous runs** — lengths 5, 1, 2, 10, 6, 6, 8, 45, 72 frames, the longest
about 2 s at the app's 34 Hz. In the same window the robot pushes **16 `RM/SHOOT_EVENT` frames**
(`cmd_set 0x3f`, `cmd_id 0x50`, payload `0000803f0100`) — the only 16 in the whole capture. The
counts match the runs, and the app sends **zero** `RM/SHOOT_CMD` (`3f/51`) frames, so the shot is
commanded through the stick frame. Supporting detail: **141 of the 155** set-bit frames are on
**mask 2** (the ch4/ch6 stick held — the right thumb, where the fire button sits) and **101 of them
are fully centred**, i.e. the bit is independent of the mask and of the channels.

The correlation is now a **causal link with a measured latency**. Two AP-mode captures
(`app_drive_ap.pcap`, `app_drive2_ap.pcap` — on-robot `tcpdump -i any`, linktype 113, taken while
the app drove in access-point mode) put the stick frame and the event on one clock, in order:

| capture | bit-85 stick frames | `3f/50` events | first bit-85 | first event | Δ |
|---|---|---|---|---|---|
| `app_all.pcap` | 155 / 2 322 | 16 | — | — | 9 runs, counts match |
| `app_drive.pcap` | **0** / 323 | **0** | — | — | negative control |
| `app_drive_ap.pcap` | 15 / 608 | 3 | t=11.89 s | t=11.97 s | **0.08 s** |
| `app_drive2_ap.pcap` | 17 / 414 | 3 | t=17.89 s | t=17.98 s | **0.09 s** |

In both AP captures the first bit-85 frame is followed under 100 ms later by the first
`SHOOT_EVENT`, and the events then repeat every ~0.16 s while the bit is held — one 12-frame run
(0.25 s at 48 Hz) produced 3 shots, so the robot fires at roughly 6 Hz on a held button. Nothing
else in either capture changes at that instant: no `3f/51` `RM/SHOOT_CMD`, no other new command.
The stick payload's bit 85 is therefore the fire **command**, not a reading of it.

**Bit 85 fires the launcher from our own session (VERIFIED live, 2026-12-01).** On a fresh boot armed
only by our `3f/09`, `--stick "0=0:2" --stick-fire --stick-mask 2` sent 100 stick frames with byte 10
= `0x30` (the idle `0x10` plus `0x20`, i.e. bit 85 in this note's LSB-first numbering) and the robot
pushed `3f/50` `RM/SHOOT_EVENT` **18** times over the 2 s window, at ~9 Hz, and the operator saw balls
leave the launcher. Reproduced on a second fresh boot with the same 18 pushes. `3f/50` payload is
`0000803f0100`, identical to the app's. So the full actuator set -- chassis translation, chassis yaw,
gimbal pitch and firing -- is now reachable from our frames alone, with no app, no adb and no patched
`dji.json`.

One new push came with it: `3f/10`, payload `a002040000` and `a004020000`, 18 each, in the same
window -- unidentified, and it appeared in the first fire run but not the second, so it is probably
shooter/ammo state rather than part of the fire handshake.

**The mask gates actuation (VERIFIED live, six runs).** `tools/sw_v2_client.py --stick-demo` replayed
the exact frame shape at 50 Hz and the robot **answered** — manage acked, `48/08` telemetry streamed,
and the robot replied to our `3f/04` — but stayed completely still, confirmed by the operator. That
run sent `mask=0` with a deflected channel, a combination the app **never emits** (0 of 6131).
Re-running with the mask derived from the offsets made the robot drive and the gimbal move. Four
forced-mask runs then closed the semantics, each judged by telemetry spread rather than by eyes:

| sent | result |
|---|---|
| ch1 deflected, mask **0** | translation spread **0.000-0.020** — dead |
| ch1 deflected, mask **2** (the other stick's bit) | translation spread **0.000** — dead |
| ch6 deflected, mask **1** (the other stick's bit) | rotation spread **0.001-0.008** — dead |
| ch1 / ch6 / ch0 deflected, mask **3** always | 0.65 / rot 0.70 / 1.53 — **drives** |
| **no** connect-time `40/*` burst replayed | drives |

So the mask is not a mere "stick down" flag: **it selects which channel group hdvt reads**, and a
mismatched bit is as dead as zero. A constant `mask=3` drives every channel, so a client does not
have to track which stick the app would be holding. The connect-time `40/*` burst is **not**
required either — it only subscribes telemetry (`48/08` stops flowing without it), which is why an
earlier run without it looked flat. That last row was later **re-verified on a fresh session with
the burst deliberately withheld** (`t_noburst.pcap`, 2026-12-01): forward drove (translation spread
0.15/0.60) and yaw spun (rotation spread 0.80) with no `40/*` replayed at all, so the burst is
telemetry-subscribe only. See the failure write-up at the end of this section before blaming a
missing setup burst for a dead robot.

**Channel map and signs (VERIFIED live, operator-observed).** Offsets are from centre 1024; app
travel is ±660.

| channel | axis | positive offset does | mask bit |
|---|---|---|---|
| ch1 | chassis forward | drives **forward** | bit0 |
| ch0 | chassis strafe | slides **left** | bit0 |
| ch6 | chassis yaw | rotates **clockwise** (seen from above) | bit1 |
| ch4 | gimbal pitch | tilts the head **up** | bit1 |

Two independent checks agree with the observation. In the `48/08` DATA_ANALYSIS 62-byte telemetry
(§1.10), position offset **26** moves only under ch0 and offset **30** only under ch1, while ch6 moves
the velocity set (38/42) and leaves 26/30 flat, and ch4 leaves the **entire body telemetry flat** —
which is what a gimbal-only command must do. Re-measured on `axis_map2.pcap` with the corrected
offsets (the paragraph that used to sit here read 27/31/39/43, one byte late, because the cmd_id was
counted as payload byte 0): ch0 +300 moves position x by −0.79 m and body-y velocity by +0.41 m/s,
ch1 +300 moves position y by +0.70 m, ch6 ±300 moves ground-y velocity by ∓0.7 m/s with the position
fields flat, and ch4 ±300 moves nothing at all in 3 s windows. The attribution survives the offset
correction; only the numbers were wrong. The ch6 sign was pinned by driving forward while spinning:
`ch1+ & ch6+` arcs right, `ch1+ & ch6-` arcs left. ch4's sign flipped between two short runs and was
settled by holding ±660 for 10 s so the head drove to its stops.

**Signs against the SDK cmdset, for anyone porting between the two.** `3f/21` is `x` forward +,
`y` **left** +, `z` **CCW** + (§6), so `ch0 = +y` carries the same sign and `ch6 = -z` is the
**negation**. `ch4` is head-up +, matching how the app's right stick behaves. There is no gimbal
yaw channel: the app turns the head by rotating the chassis, which is why ch6 is a *chassis* axis.

**One session carries control, telemetry and video at once (VERIFIED on the wire).** Every live
drive run above was captured with `--pcap`, and the packet census of those captures says the robot
pushed video the whole time we were driving it — `calib.pcap`: 18 326 type-2 stream packets
(24.4 MiB) plus 6 240 type-1 control packets in 63 s, all on the single control link `0x441d`;
`arc.pcap`: 9 773 stream packets in 34 s. A stick frame is itself a type-4 packet carrying the
channel slots, so it doubles as the flow-control ack: at 50 Hz the window never stalls and the
stream runs at ~3 Mbit/s without a separate ack timer. A client therefore needs **one** 10607
session for camera + telemetry + actuation — no second link, and no SDK service anywhere.

**Telemetry caveat that cost a false "MOVED" (VERIFIED).** The §1.8 float triples read as
absolute magnitudes are not motion indicators on their own: a **tilted but still** robot sits at a
constant ~0.817 at offset 30 (old base: 31), inside the "driving" band. Only offsets
**26, 30, 38, 42, 50, 54** separate idle from driving, and the right statistic is the **spread
within a window**, not the peak. `drive()` now prints per-phase spread and the telemetry sample
count, and judges only the position pair 26/30: the velocity set keeps drifting for seconds after
the robot stops, so it reports `(vel …)` but never a verdict. Offsets 34, 46 and 58 read exactly
`0.0` in every frame of every capture — that is the structural signature that pins the alignment
(§1.10) — and no field in any robot→app shape tracks ch4 with a sign flip, so **there is no
gimbal-angle feedback on this transport**, only chassis position and velocity.

**Tooling.** `tools/sw_v2_client.py` gained `build_stick_payload()` / `parse_stick_payload()` /
`stick_mask()`, `--stick-decode <pcap>` (round-trips every captured frame: **6131/6131, zero
failures**, and reproduces the idle constant byte-for-byte), and live `--stick SPEC` /
`--stick-demo` at `--stick-hz`, with `--stick-mask` to force the gate bits and `--stick-fire` to set
bit 85, plus `--stick-setup <pcap>` to replay the app's connect-time `40/*` burst first. `--stick-calib` runs
the slow announced sequence (`CALIB_STICK`: 4 s per phase, 4 s settle, terminal bell at each
boundary) used for the mapping above.

**Downstream ports, and the conventions they must agree on.** Two implementations now speak this
frame: `robomaster_web` (TypeScript — `packages/core/src/swv2.ts`, used by its gateway and portal)
and `robomaster_3ds` (C — `src/swv2.{h,c}`, a handheld controller). Both are pinned to this tool's
codec by generated golden vectors (`robomaster_web`: `packages/core/test/gen_golden_stick.py` →
`fixtures/stick-golden.txt`, 65 cases, plus `fixtures/v2-golden.txt`, 54 real captured frames;
`robomaster_3ds`: `tests/gen_golden_swv2.py` + `tests/v2_golden.txt`), so regenerate
those if the codec here ever changes. Four rules that are *policy*, not wire format, and where a
port may legitimately differ:

- **Mask: send 3 while driving, 0 at rest.** The app's idle constant is mask 0 with every channel
  centred, and both ports reproduce that at rest. While driving, `robomaster_web` always sends mask
  3; `robomaster_3ds` derives it from its own offsets (`stick_mask_of()`). Both work — the gate
  table says ch0/ch1 need bit0 and ch4/ch6 need bit1 — but **mask 3 is the configuration actually
  driven on hardware** ("a constant mask 3 drives every channel", above), so treat a derived mask as
  the less-tested path, and note it also makes the client's mask depend on its own deadzone.
- **Clamp, do not wrap.** This tool's `build_stick_payload()` masks to 11 bits, so an out-of-range
  offset silently reappears with the wrong sign (`{1: 2000}` → ch1 = −48). Both ports clamp to
  ±660 instead. The divergence is deliberate and pinned by a test, not a bug to reconcile.
- **Send an explicit at-rest frame on stop, and hand it to the OS before closing the socket.**
  hdvt holds an expiring stick state, so "stop sending" is *not* a stop — it is the last command
  until the state ages out. Closing the UDP socket first can discard that last frame.
- **A stick frame counts as an ack.** It is a type-4 packet carrying the channel slots, so a client
  must charge it against its own credit guard or it will over-send. The consequence is a coupling
  worth knowing: the ack rate is the encoder's throttle (§1.4.1), so driving raises the video
  bitrate. The gateway keeps its timer acks running anyway so its ack-rate flag stays meaningful,
  and the effective cadence while driving is `ackHz + stickHz`.

**Untested, and it matters for safety: two stick sources at once.** hdvt has one stick state, so if
the DJI app and a third-party client both stream `01/04`, the last frame wins — but whether the
mask limits what a frame may overwrite, or only which group hdvt reads, has not been probed. A
mask-0 idle frame from a client that is *not* driving may leave the app's stick live, or may clear
it; nobody knows. Before driving with the app open on the same robot, settle this (§8).

**The app's own driving frames, from a capture that also caught its connect (VERIFIED on the wire,
`app_all.pcap`, 2026-12-01).** The robot was driven from the official app for ~40 s while tcpdump
ran on the robot with `udp and not (src port 10607 and udp[14] == 2)` — 10 121 packets, and this is
the first capture that holds an app **connect burst** and app **driving** in one file. 2322 stick
frames over 67.8 s: 11 Hz at rest, **34 Hz while driving** (not 50 Hz — our rate is above the
app's, which is allowed but explains why our session pushes more video). Everything the earlier
cross-tab said holds up, with three additions:

- The app drives with **mask 1** (left stick: ch0/ch1) or **mask 2** (right stick: ch4/ch6) — it
  emits mask 3 only rarely. So mask 3 is a legal superset, not the app's convention.
- **There is no constant bit and no valid flag.** Byte 0 of every app stick frame is exactly the
  mask, bits 2-7 and 86-87 are zero in all 2 322 frames. The "constant bit 2" and "bit 93" of the
  earlier reading were the cmd_id byte `0x04` counted as payload — see the layout note above. A
  client that sets nothing but the mask matches the app exactly.
- **ch2, ch3 and ch5 are never touched** — 0 of 2322 frames deflect them. Whatever the shooter and
  the remaining axes are, they do not ride the stick payload.
- The connect burst is 18 distinct frames in the first 2.8 s, all **type 5**: `40/00`→0x28 (incl.
  five `4f01…` frames with a LE counter), `40/3f`→0x28/0x09/0x03/0xa9, `40/48`→0x09 (the 48-byte
  subscribe, sent twice, plus a 16-byte variant), `40/07`→0x07 (`304d58…`), `00/3f`→0x09, and a
  `40/02`→0x01 time sync. `--stick-setup app_all.pcap` replays exactly this set.
- **Firing rides the stick payload: bit 85.** This capture is what resolved it. The first reading —
  "no dedicated frame, so the fire command is not on this path" — was right that there is no separate
  command and wrong about the conclusion. The app sends **zero** `RM/SHOOT_CMD` (`3f/51`); the fire
  signal is **bit 85 of the stick payload**, set in 155 frames in 9 runs, against **16**
  robot-pushed `RM/SHOOT_EVENT` (`3f/50`) frames in the same window. See the fire subsection above;
  the live send-back test is still owed.

**A no-actuation incident, and the diagnosis that actually applies (VERIFIED live).** A gateway
drive run and a control run with the previously-verified `--stick` command both left the robot
**completely still**, while the byte-identical frames from earlier the same day had driven it. The
capture of the failed gateway run (`cap_gw.pcap`) was already proven correct — 1169 stick frames,
`0x02→0x09`, `cmd_type 0x00` / `cmd_set 0x01` / `cmd_id 0x04`, type 4, mask 3, clean seq, payloads
matching the golden vectors — so the
frame was not the variable. Three checks, in the order that paid off:

1. **Link quality first.** At that moment `192.168.1.172` answered **0 of 4** pings; minutes later
   the same address answered 4 of 4 at 20–36 ms, and the *same* command then drove immediately
   (translation spread 0.15/0.60, rotation spread 0.80). The transport is a 99-packet sliding
   window in which the stick frame is also the ack (§1.4.1), so a lossy WiFi link starves the
   window and hdvt never sees a stick — the failure looks exactly like a protocol refusal.
   **Measure the link before reading any more protocol.** Even in the healthy state this link runs
   ~7% loss and 34 ms mean, so a client should expect window stalls and should not treat a flat
   telemetry read as a protocol answer.
2. **Robot state second.** The app driving the same robot at the same moment is the cheapest control
   experiment: if the app moves it, the robot is fine and the client/session is the variable; if the
   app cannot move it either, stop probing the wire and look at the robot.
3. **logcat last, and distrust it.** During the failed run hdvt (`pid 232`) spammed
   `rm_db: hdvt_sub_data_init 0`, `rm_db: req add false`, `duss_event_send() error: -1001` and
   `[FATAL][GetPubNode] node id 0x0028 not exist`, and `dji_sw_uav` logged
   `net_broadcast_session: socket send error Invalid argument`. **INFERENCE, not yet verified:**
   this is background noise rather than the refusal, because the same session drives fine minutes
   later — but logcat was not re-captured during a working drive, so treat it as unproven and do
   not chase `-1001`.

AP-vs-STA mode was also checked and is **not** the gate: every verified actuation run in this note
was already STA (`192.168.1.172`), and the app's own successful drive was AP (`192.168.2.1`). Mode
changes the address, not the frame.

**The app's send rate is gated by the same mask byte (VERIFIED, two captures).** The 34.15 Hz in the
§1.3 census is a whole-capture average, not a rate. Measuring the median gap between consecutive
`01/04` frames and bucketing it by the mask of the earlier frame:

| mask | `app_all.pcap` | `app_drive.pcap` |
|---|---|---|
| 0 (idle) | 12.1 Hz (n=662) | 12.1 Hz (n=322) |
| 1 | 48.4 Hz (n=494) | — |
| 2 | 48.3 Hz (n=254) | — |

Two independent captures agree on **12.1 Hz at rest** and the engaged sticks run at **~48 Hz**, with
no capture gaps over 0.2 s in `app_drive.pcap` — the rate really is the app's, not tcpdump's. So the
app sends the idle stick frame ~4x slower than an active one, and it never uses mask 3 (our gateway
does). Two consequences:

1. `robomaster_web`'s rate constants, chosen earlier as a convention, are now **confirmed by
   measurement**: `STICK_HZ_ACTIVE = 50` and `STICK_HZ_IDLE = 11` (`packages/core/src/swv2.ts:547`)
   against 48.4 Hz and 12.1 Hz observed. No change needed, and the gateway's fixed-rate sending is
   proven to work at both rates.
2. **Do not read a low `01/04` count in a capture as a lost link** — check the mask byte first. A
   capture of an idle app session runs at 12 Hz by design.

**Our own `01/04` frame actuates the robot — direct proof, at last (VERIFIED live, 2026-12-01).**
Robot in AP mode at `192.168.2.1`, laptop joined to that AP on `en0` (a USB ethernet adapter keeps
the laptop's default route on the LAN, which matters: the client never touches interface config).
Nothing replayed, no subscription sent, no adb, no patched `dji.json`:

```
./tools/sw_v2_client.py --host 192.168.2.1 --manage \
    --stick "1=+165:2;:2;6=+165:2;:2" --seconds 12 --pcap <dir>/drive.pcap
```

402 stick frames at 50.0 Hz, every one `cmd_type 0x00`, `0x02 -> 0x09`, 11-byte payload, mask derived
from the offsets (1 for the `ch1` phase, 2 for the `ch6` phase), every uncommanded channel exactly 0.
The `48/08` feedback says the robot did what each phase asked:

| run | `ch1 +165` 2 s → translate | `ch6 +165` 2 s → rotate | neutral phases |
|---|---|---|---|
| app connected (`app_on_drive2.pcap`) | `pos.x` +0.021 → **+0.306 m** | `pos` held ~0.30 while `yaw_cur` reached **+34.9°**, `yaw_ground` +16.1 → −65.9° | `pos.x` 0.304–0.307, `vgnd` ≈ 0 |
| app disconnected (`app_off_drive.pcap`) | `pos.x` +0.272 → **+0.516 m** | `pos` held ~0.49 while `yaw_cur` reached **+37.3°**, `yaw_ground` −4.3 → **−94.3°** | held 0.511–0.513 |

Position flat while yaw swings is the signature of rotating in place, so both axes are attributed to
the channel that was deflected, not to a shove. The two runs agree to within 0.05 m and 2.4°.

**What made the difference is the app's session, and the state is sticky for the boot (VERIFIED as a
difference; what sets it is not yet known).** Earlier in the *same* boot, with the app never
connected, the byte-identical frame produced **no motion at all** — and that run was not a dead link:
manage was acked and `0x09` (hdvt, the frame's recipient) pushed 117 frames to us during it
(`base_drive.pcap`). So: same boot, same frame, minutes apart, the only difference an app session that
had connected in between. Then the app was disconnected and the frame still worked, so whatever the
app armed is **robot-global and outlives the app's own connection** — our peer is a different socket
on a different port.

**The telemetry subscription behaves the same way, and an earlier claim needs correcting.** On the
fresh boot with no app, a 20 s listen received **zero** `48/08` (`base_listen.pcap`). After the app
had connected and driven, our sessions received **78 `gimbal_pos` pushes at 9.9 Hz plus 8 motion
pushes at 1 Hz, without ever sending `48/03`** — and still received them after the app disconnected.
So the earlier reading ("our sessions receive both without ever subscribing, therefore sticky
robot-side state") was right about the stickiness and wrong about the scope: it is sticky **within a
boot**, armed by an app session, and a cold boot clears it. `calib.pcap`'s 617 pushes were all
downstream of an app session.

Two details worth having:

- **`48/08` pushes ride frame `cmd_type 0x40`, not `0x00`** (`40@48/08 x86`). Decoders that key on
  `cmd_set`/`cmd_id` alone are fine; anything that assumes pushes are `cmd_type 0` is not.
- **A second concurrent session of ours is locked out (INFERENCE, one observation).** While a listen
  session was open, a new `--manage` from a different local port got **0 received / 411 sent** and no
  manage reply (`app_on_drive.pcap`). One peer slot per `link_id` would explain it. Practical rule:
  one client at a time — and a `rx 0` capture means we never got the slot, it is not evidence about
  the frame.

**Calibration signal, not yet a calibration (INFERENCE).** 2 s at 165/660 moved the robot ~0.25 m and
turned it ~90°, which puts full scale near ~0.8 m/s and ~180 deg/s — against the 3.5 m/s and 600 deg/s
both downstream ports claim as documented convention. A proper pass with >=4 s holds is owed
(`04_next_steps.md`), and `gimbal_pos` at 10 Hz is now the instrument for it.

**The arming frame is `40/3f/09` with a 236-byte config blob, replayed from a capture (VERIFIED
live, 2026-12-01, same boot as the runs above).** A cold boot clears the enable -- reproduced, not
inferred: after a power cycle with the app never opened, the byte-identical stick frame produced no
motion and no `48/08` (`reboot2_drive.pcap`, `reboot2_listen.pcap`), exactly as on the first cold
boot. Then replays into our own session on that same unarmed boot, using
`--stick-setup <app capture> --stick-setup-window 31 --setup-ids ...`:

| replay | result |
|---|---|
| app's first 3 s burst (21 frames: `48/01`, `48/03`, `48/04`, `3f/04`, `3f/77`, `3f/19`, `00/4f`, `02/54`, `07/30`, `3f/a3`, `3f/fe`, `00/01`) | **telemetry armed** (`48/08` x96), **no motion** -- position frozen at -0.115/+0.030, `yaw_cur` exactly 0.0 |
| the app's *second* burst, small frames only (`3f/b3`, `3f/5b`, `3f/59`, `3f/0a`, `3f/57`, `07/39`, `00/32`, `02/34`, `3f/1f`, `0a/a3`) | no motion, same frozen position |
| same plus **`3f/09`** (236 B) | **moved**: `pos.x` -0.115 -> **+0.199 m** on the `ch1` phase, held through neutral, `yaw_cur` to **+36.0 deg** on the `ch6` phase |

So the enable and the telemetry subscription are **two different states**: the connect burst carries
the subscription (`48/03`), the later burst carries the enable. That also explains why the earlier
"replay the connect sequence" bisect kept coming up empty -- the arming frame is not in the connect
sequence at all. It arrives at t=29.7 s into the app session, well after connect, in a burst that
also contains `3f/59`=02, `3f/0a`=0100 and `3f/57`, none of which is sufficient on its own.

**What the blob is.** Decoded (VERIFIED as a byte-level parse of the payload, 2026-12-01; the field
*names* are inference). 236 bytes = **three back-to-back parameter lists**, each a `u32` count then
fixed-size `u32` records -- 4+13*8 + 4+5*8 + 4+5*16 = 236, exact:

| list | records | contents |
|---|---|---|
| L1 | 13 x `(id, value)` | 1001=0, 1002=1, 1003=180000, 1004=1200, 1005=100, **1006 absent**, 1007=10, 1008=0, 1009=3000, 1010=1500, 1030=1, 1031=0, 1032=1, 1033=1 |
| L2 | 5 x `(id, value)` | 1501=1500, 1502=2500, 1503=3000, 1504=3000, 1600=60000000 |
| L3 | 5 x `(id, value, flag, ref)` | 1101=(30000,1,1502), 1102=(10000,1,1501), 1103=(30000,1,1503), 1104=(10000,1,1504), 1200=(0,1,1600) |

L3's fourth field is a *reference into L2*: 1101->1502, 1102->1501, 1103->1503, 1104->1504,
1200->1600, so L3 reads as a limit table that binds a cap (30000 / 10000 / 0) to one of the L2
values -- which is why dropping a record from the middle of the blob is not a safe experiment: the
lists are count-prefixed and cross-referenced, so a bisect has to keep each list self-consistent.
It is a parameter-table write to hdvt (`0x09`), the same shape as the `3f/21` parameter reads.
Which record carries the enable is **not yet known**; the three 1-valued L1 keys (1030, 1032, 1033)
are the obvious candidates, and 1002=1 is a fourth. An earlier draft of this note described L1 as
12-byte records and missed L2 entirely -- corrected here after re-parsing, and the ids are 1001..1005
+ 1007..1010, not a contiguous 1001..1010.

**Caveats.** The blob is replayed verbatim from this robot's own app session, so it re-applies
config the app already wrote rather than inventing values -- but it is a config write to hdvt and may
be persisted, so treat "reboot undoes it" as unproven until tested. Necessity is established within
the tested set (the small frames without `3f/09` do nothing).

**`3f/09` alone is sufficient (VERIFIED live, 2026-12-01, four boots).** On a cold boot with the app
never opened and no capture replayed at all, `--manage --arm --subscribe --stick ...` -- manage, then
this one `3f/09` write, then `48/01`/`48/03`/`48/04`, then sticks at 50 Hz -- moved the robot and
streamed telemetry: all four frames acked (`3f/09` x1, `48/01` x1, `48/03` x2, `48/04` x1), 82
`gimbal_pos` pushes at 10.3 Hz, and `yaw_ground` +0.5 deg -> -90.8 deg on the yaw phase
(`r5_builtin_drive.pcap`). So the recipe is exactly three things: manage, `3f/09`, subscribe. Nothing
else in the app's session is needed to drive the robot.

**Both ports now carry the frame as a generated, digest-pinned table.** `tools/gen_arm_setup.py` reads
it out of a capture of the app's session and emits `ARM_SETUP` for `robomaster_web`
(`packages/core/src/arm_setup.ts`) and `ARM_SETUP` for `robomaster_3ds` (`src/duml/arm_setup.h`), with
`ARM_SETUP_SHA` = `69db32773c5c...` over the canonical text; each repo re-derives the digest from its
own table in a test, so the two ports cannot drift apart silently. The web gateway sends it on connect
by default (`--no-swv2-arm` to suppress), before the stick stream starts, on type 5 -- the only
channel the robot acks. Payload sha256 prefix `57d6861d558c`, 236 bytes, byte-identical to the capture.
The 3DS port sends it from `swlink_tick()` the moment its session comes up (`swlink_arm_actuation()`),
then the subscription, and re-arms after any re-manage, because a re-manage may follow a robot reboot.
**Both ports now also send the subscription by default** -- the web gateway replays only the five
`48/*` frames out of `CONNECT_SETUP` (`subscribeTelemetry()`, `--no-swv2-subscribe` to suppress), and
the 3DS the same five (`swlink_subscribe()`). Neither had been sending them: the web link was reading
`48/08` only because some earlier client on that boot had subscribed, which is a dependency on the
boot, not on the link. The gateway test now pins the default session as exactly `3f/09` then the five
`48` frames, nothing else, all on type 5, all before the first stick frame.
DJI's own SDK table calls this command `RM/GAME_STATE_SYNC` (`duml_cmdset.py:875`), which fits a
parameter-table write; which of the 13 keys carries the enable is still unknown.

**The same blob is also the encoder's parameter table (LEAD, not yet tested live).** Re-parsing it
against the stream facts of §1.4.2 lines up too well to be coincidence:

| key | value | reading |
|---|---|---|
| `1004` | 1200 | **macroblocks per slice.** A 1280x720 picture is 80x45 = 3600 MB, and the steady-state frames carry exactly 3 slices at `first_mb_in_slice` 0 / 1200 / 2400 -- 1200 MB each. 3600/3 = 1200, exact. So `1004` is very likely the slice size, and `1004 = 3600` should give **one slice per frame**. Whether a single slice is actually required by the 3DS MVD is **unverified** -- the official example feeds one NAL per picture, but multi-slice support is undocumented, not known-bad. |
| `1009` / `1010` | 3000 / 1500 | bracket the measured rate: 1.0-2.0 Mbit/s over the same link (§1.4.1). Reads as a rate-control max/min pair (kbps-ish scale), not a picture parameter. |
| `1600` | 60000000 | 60 MHz -- a clock, referenced by L3's `1200`. |

**No width or height number exists anywhere in the 236 bytes** -- nothing is 1280, 720, 80 or 45.
So the picture geometry is not in this table, and §1.4.5 says why: resolution is a `dji_camera`
service setting (its `-r width*height` command line), while the wire table reaches the Hantro encoder's
`sliceSize` and rate control. The honest reading is that only *slice size* and *rate control* are
exposed over the wire. Single-slice 720p is the change the 3DS port actually wants, and §1.4.6 shows
the New 3DS decoder is not the thing a resolution change would have fixed -- but it is an inference
until the probe runs.

**Probe: `tools/stream_res_probe.py`.** Parses the `3f/09` table, edits *values in place* (never
drops a record -- the lists are count-prefixed and L3 cross-references L2 ids, see above), rebuilds
a byte-identical-length blob, and runs a variant battery: baseline, `1004=3600` (one slice),
`1004=900` (four slices), `1009/1010` bitrate pair, `1003` halved, `1007=1` (intra period). Each
variant records video at a **fixed ack rate**, because our ack rate *is* the encoder's rate control
(§1.4.1) -- varying it alongside the config would measure the throttle instead of the config. The
baseline runs first *and last*: if the last baseline looks like the previous variant, the write was
persisted. `--selftest` passes offline (round-trip byte-identical, 2-4 bytes differ per variant,
unknown ids rejected). **Not yet run live: the robot has been unreachable (100% ping loss) since the
tool was written, so every number in the table above is still a lead.**

**The SPS parser that reads the result is validated offline: `--sps-golden` (6/6).** Golden records
are taken from the public conformance streams in openh264's `res/` directory, whose *filenames state
the picture size*, so the expectations come from the encoder and not from this parser, and the check
needs neither a capture nor a decoder. It covers the robot's own profile (Main: the SPS carries **no**
`chroma_format_idc`/scaling fields -- those exist only for the High family, and reading them on a Main
SPS walks the cursor off the end and garbles everything after it), Baseline, High with real 8x8
scaling matrices, and a cropped 1080p where height != mbs_h*16. Two parser bugs came out of it: the
profile gate above, and `scaling_list()`'s `nextScale == 0` case, which must leave `lastScale`
unchanged. `analyze_blob()` also now takes the slice header's `frame_num` width from the SPS instead
of assuming 4 bits.

**The 62-byte motion push is condition-gated, the 11-byte `gimbal_pos` push is not (VERIFIED as a
difference; the condition is an INFERENCE).** Once `48/01`+`48/03`+`48/04` are subscribed from our
own socket, `gimbal_pos` arrives at ~10 Hz every time -- 84, 124 and 119 pushes in three separate
12-14 s windows. The 62 B motion push (the only carrier of `ns_pos`/`ns_vel`) appeared in the first
two runs of a boot (8 pushes each) and then stopped entirely: replaying the app's whole connect
burst again on the *same* boot, replaying `3f/04` alone, and arming the media path all produced
**zero** 62 B pushes, while `gimbal_pos` kept flowing. A command that is replayed identically and
sometimes works is not a gate, so the motion push looks like it depends on the robot's own
visual-odometry estimate being good rather than on any request (INFERENCE: the robot had been driven
0.4 m and turned 35 deg between the runs). Practical consequence for calibration: **trust
`gimbal_pos` yaw for rotation, and measure translation by tape or by yaw-referenced landmarks** --
do not plan a calibration pass around `ns_pos`, and do not read a missing 62 B push as a lost
subscription.

### 1.10 Position and velocity telemetry on 10607 — the app's 1 Hz push, decoded (VERIFIED)

The arm sequence is not opaque replay: it is the on-robot SDK's own gimbal+chassis subscription, and
its payload decodes with the SDK's own field table. That makes 10607 a **closed-loop** link — no SDK
link, no patched `dji.json`, no TCP 22350 session.

The app's `48/03` ADD_MSG request decodes exactly against `rm_module.py:1212-1231`, 47 bytes consumed
with nothing left over:

```
0  u8   node_id     0x02   the app's own packid (the SDK uses 0xc9 = (9 & 0x1f) | (6 << 5))
1  u8   msg_id      0x01
2  u8   sub_config  0x00
3  u8   mode        0x00
4  u8   uuid_num    0x05
5  u32[5] uuid_l    interleaved with:
9  u32[5] uuid_h    always 0x00020009 — the value the SDK hardcodes
45 u16  freq        1  (Hz)
```

`48/01` ADD_NODE is `u8 node_id, u32 version` with version `0x03000000` — the same value the SDK
sends (`rm_module.py:1195-1201`). So the app and the on-robot SDK speak the same subscription
protocol; only the node id differs.

The five uuids, in the order the app subscribes them, named by the SDK's own uuid table
(`rm_ctrl.py:4186-4196`):

| # | uuid | SDK name | push bytes |
|---|---|---|---|
| 0 | `0x6862229f` | `battery_info` | 10 |
| 1 | `0xc4c59ac4` | not in the SDK's list | ? |
| 2 | `0x784c7bfd` | not in the SDK's list | ? |
| 3 | `0xeeb7cece` | `ns_pos` | 12 |
| 4 | `0x49a4009c` | `ns_vel` | 24 |

The push (`48/08`, `cmd_type 0x40`, 62-byte payload) is `u8 sub_mode, u8 msg_id` then the records **in
subscription order** — the same header and ordering the SDK parses at `rm_ctrl.py:4222-4235`.
62 − 2 = 60 = 10 + 14 + 12 + 24, so the two unnamed subjects share 14 bytes at payload 12..25.

That pins the motion fields at fixed payload offsets:

| payload off | field | SDK source |
|---|---|---|
| 26 | position x, f32 m | `ns_pos[0:4]` → `cur_position_x` |
| 30 | position y, f32 m | `ns_pos[4:8]` → `cur_position_y` |
| 34 | position z — **exactly 0.0 in every frame** | `ns_pos[8:12]` |
| 38 | ground velocity x, f32 m/s | `ns_vel[0:4]` → `cur_speed_gx` |
| 42 | ground velocity y | `ns_vel[4:8]` → `cur_speed_gy` |
| 46 | 0.0 | `ns_vel[8:12]` |
| 50 | body velocity x | `ns_vel[12:16]` → `cur_speed_bx` |
| 54 | body velocity y | `ns_vel[16:20]` → `cur_speed_by` |
| 58 | 0.0 | `ns_vel[20:24]` |

VERIFIED two ways. The roles come from the deployed SDK's own parsing; the offsets are the only
alignment in the 62-byte payload that yields sane floats across all 65 frames of
`captures/app_all.pcap` — position x spans −0.36…1.95 m, ground velocity ±0.62 m/s, body velocity
±1.01 m/s, and 34/46/58 are exactly zero in every frame. Every other alignment reads denormals and
1e+16 garbage. The `27/31/…/55` table the 3DS port carried was off by one — it counted the cmd_id as
payload byte 0 — and decoded noise.

Two limits to respect: the push is **1 Hz**, because that is the `freq` the subscriber asked for, so
a 2 s drive phase yields about two samples — use it to confirm motion happened, not to servo. The
other `48/08` shape on the wire, the 11-byte push at ~10 Hz, is a different subject and it is the
faster feedback channel — decoded below.

**The motion gate had to be retuned, and it caught a new false positive (VERIFIED).** With the
offsets corrected, `--motion` now reads named fields instead of anonymous floats, and it judges
**spread across the window** rather than magnitude. That change is not cosmetic: `app_drive.pcap`
holds a constant position offset (pos.x 0.136 m, pos.y 0.064 m) whose spread across all 28 samples
is 0.0002, so the old magnitude rule printed `MOVED` for a robot that never moved, while
`app_all.pcap` shows a genuine 2.31 m position spread and 1.89 m/s velocity spread over its 65
samples. The gate now prints `ambiguous` for the first and `MOVED` for the second, and warns if
34/46/58 ever stop being exactly zero — that all-zero triple is the alignment canary, so if it
breaks the table is wrong, not the robot. `--stick-calib` prints per-field Δ and spread and refuses
to be trusted under 3 samples per phase.

**The 11-byte `48/08` push is `gimbal_pos` at 10 Hz (VERIFIED), and it is the feedback channel
worth having.** Two shapes ride `48/08` and they are two different subjects:

| payload | header | subject | `freq` asked for |
|---|---|---|---|
| 62 B | `sub_mode 0x00, msg_id 0x01` | battery + 2 unnamed + `ns_pos` + `ns_vel` | 1 Hz |
| 11 B | `sub_mode 0x00, msg_id 0x0a` | `gimbal_pos`, uuid `0x00020009f79b3c97` | 10 Hz |

The 11-byte body is 4× `i16` LE at 0.1° plus a `u8`, in the order the deployed SDK reads it
(`rm_ctrl.py:4276-4277`): `yaw_ground`, `pitch_cur`, `yaw_cur`, `pitch_ground`, flags. At rest
(`tel_idle.pcap`) it is `(6, 0, 0, -10, 2)` — ground yaw 0.6°, gimbal pitch 0.0°, gimbal yaw 0.0°,
ground pitch −1.0°.

VERIFIED causally, from **our own** driving in `calib.pcap`: a `ch4` deflection moved `pitch_cur`
from −19.7° to +36.6° in about 0.3 s and held it there, while `pitch_ground` tracked it (35.4° vs
36.6°, chassis level) and `yaw_ground` stayed at 67.5°. In the app captures `yaw_ground` follows the
chassis (44.0° → 71.2° while `ch6` is held) and `yaw_cur` spikes ±19.7° then returns to ~0 — which
is exactly how the S1 turns: the gimbal twists, the chassis follows, the gimbal re-centres. The
flags byte is only ever 0 or 2 and toggles at push rate, so it is not a mode latch; the earlier
`(return_center<<2)|option_mode` reading in §7 is unconfirmed.

Why this matters more than it looks: the 1 Hz motion report gives ~2 samples in a 2 s calibration
phase, this gives ~20, and it is gimbal angle — the thing `ch4`/`ch6` command directly. So 10607
already carries a 10 Hz closed loop for the gimbal axes with no SDK session at all.

The app arms it explicitly, on the reliable channel: `48/04 DEL_MSG pay=000201` then
`48/03 ADD_MSG pay=020a000001973c9bf7090002000a00`, which decodes with the same layout as the 1 Hz
subscribe — node `0x02`, `msg_id 0x0a`, `sub_config 0`, `mode 0`, one uuid `0x00020009f79b3c97`,
`freq 10`. Our own sessions receive it anyway (617 pushes in `calib.pcap`, 548 in `axis_map2.pcap`,
both with zero reliable packets sent), so the subscription is sticky robot-side state, not ours.

**`3f/77` is an acked request, not a push (VERIFIED) — and it is not required to drive.** It is
unnamed in the SDK's table, which is why the 3DS port's hand-typed `3f/77` payloads were noise.
What the app actually does with it, from `app_drive2_ap.pcap`:

```
t= 8.00  pkt=5 ct=40 02->09 pay=010300      t= 8.00  pkt=3 ct=c0 09->02 pay=00
t= 8.00  pkt=5 ct=40 02->09 pay=010400      t= 8.00  pkt=3 ct=c0 09->02 pay=00
t= 8.00  pkt=5 ct=40 02->09 pay=010200      t= 8.00  pkt=3 ct=c0 09->02 pay=00
t=14.08  pkt=5 ct=40 02->09 pay=010301      t=14.08  pkt=3 ct=c0 09->02 pay=00
t=14.08  pkt=5 ct=40 02->09 pay=010401      t=14.08  pkt=3 ct=c0 09->02 pay=00
t=14.08  pkt=5 ct=40 02->09 pay=010201      t=14.08  pkt=3 ct=c0 09->02 pay=00
```

Three ids (`0x02`, `0x03`, `0x04`) written to `0`, then six seconds later the same three written to
`1`, every request acked on type 3 with `cmd_type | 0x80` and an empty `pay=00` body. That is a
parameter write with a toggle, not a one-shot enable. And `app_drive_ap.pcap` contains **zero**
`3f/77` frames while the app drove normally in it (position spread 0.13 m), so whatever it configures
was either already set or does not gate actuation. It stays on the enabler candidate list for a
post-reboot session, but the "obvious guess" framing is dropped.

**Retraction — our `48/03 ADD_MSG` does not arm the push (VERIFIED, 2026-12-01).** The
paragraph above is correct that the app's subscription is the SDK's gimbal+chassis
subscribe, but it was read as *our* subscribe being what makes `48/08` arrive. It is not.
Counting our own captures by what we actually sent:

| capture | type-5 sent | type-3 acks | `48/08` received | `48/03` acked |
|---|---|---|---|---|
| `t_burst.pcap` | 21 | 19 | 64 | 2 |
| `axis_map2.pcap` | 35 | 33 | 602 | 2 |
| `t_noburst.pcap` | 0 | 0 | 130 | 0 |
| `t_pydrive.pcap` | 0 | 0 | 32 | 0 |
| `tel_idle.pcap` | 0 | 0 | 130 | 0 |
| `calib.pcap` | 0 | 0 | 679 | 0 |

`calib.pcap` received **679** motion pushes while sending **zero** reliable packets, so it
sent no subscribe at all. The push is therefore **unsolicited** on 10607 — either the robot
serves it by default, or it keeps the subscription the official app made earlier as
robot-side session state. Either way a client that never subscribes still gets motion, and
the earlier "53 telemetry frames proves our subscribe worked" reading is void (that run
also sent nothing reliable).

What is *not* retracted: the subscribe itself works — `80@48/03` acks appear in the two
captures that sent it, and the ack path is the reliable channel (§9).

**Open, and it confounds everything measured today (2026-12-01).** After five reboots the
robot stopped pushing `48/08` entirely (`telemetry x 0` in every phase of the enable
bisect), stopped acking, and then stopped answering ICMP — 100% loss. So the all-`STILL`
bisect result is **void**: there were no motion samples to judge, and no ack for any of the
36 replayed connect frames. It is a robot/link state, not a protocol finding, and the
enable question is still open. The lesson for the harness: **check for `48/08` and at least
one type-3 ack before believing any STILL/DRIVE verdict**, and treat zero telemetry as
"no data", never as "no motion".

---

### 1.11 Measured stick response -- what full travel actually buys (VERIFIED live, 2026-12-01)

Until now every scale figure in this tree was inherited from the SDK command maxima (`3f/21`:
±3.5 m/s, ±600 deg/s; `04/0c` speed: 0-540 deg/s). Those describe the **wired SDK** path and were
never checked against the stick frame. This section measures them: each channel held at fixed travel
on a clear floor, read back from the robot's own `48/08` `gimbal_pos` push at ~10 Hz, translation by
tape measure because the 62 B motion push is condition-gated (see 1.10).

| channel | command | measured response | implied at ±660 |
|---|---|---|---|
| `ch1` forward | +165, 4 s | 0.5-0.7 m | ~0.15 m/s |
| `ch1` forward | +660, 2 s | 1.2-1.6 m | **~0.65 m/s** |
| `ch0` strafe left | +165, 4 s | "barely moved" | ~0 |
| `ch0` strafe left | +330, 3 s | 0.05 m | ~0.017 m/s |
| `ch0` strafe left | +660, 2 s | 0.30 m | **~0.15 m/s** |
| `ch6` chassis yaw | +165, 2 s and 4 s | +129 and +132 deg/s | ~132 deg/s at 25% |
| `ch6` chassis yaw | +660, 2 s | **~273 deg/s** | ~273 deg/s |
| `ch4` gimbal pitch | +165, 4 s | -2.6 -> +35.7 deg | ~9.6 deg/s at 25% |
| `ch4` gimbal pitch | -660, 3 s | +38.9 -> -21.7 deg | **~21 deg/s** |

So the SDK maxima are wrong for this path by roughly **5x on translation, 2.2x on yaw and 26x on
gimbal pitch**. Both ports carried `{xy: 3.5, z: 600, pitch: 540}` as their default stick scale; that
is now corrected to the measured numbers.

Three things the numbers say that matter for any controller built on this:

- **`ch0` strafe is not a scaled-down version of `ch1` forward.** Identical commands give ~4x less
  motion at full travel and *nothing* at 25% travel, so there is a wide deadband on that axis. The
  app never sends `ch0` alone above 27 counts -- its 895 driving frames mix `ch0` with `ch1` (top
  buckets `(100,-600)`, `(600,100)`, `(300,-100)`). INFERENCE: the S1's mecanum rollers make
  strafing genuinely slow, and the app compensates by driving on both axes rather than strafing.
- **Yaw is non-linear**: 25% travel gives 132 deg/s, 100% gives 273 deg/s -- 2.1x for a 4x command.
  A linear stick-to-deg/s scale anchored at full travel therefore *under*-commands at mid-stick.
  Translation by contrast is close to linear (0.15 -> 0.65 m/s for 4x travel).
- **Gimbal pitch has hard stops inside the command range.** Holding `ch4=+660` at `pitch_ground`
  +38.8 deg produced zero motion, so ~+39 deg is the upper mechanical stop; the lower stop was not
  reached (-21.7 deg still moving). Do not treat a stalled gimbal as a lost actuation path.

**Retraction -- an earlier yaw figure in this session was a wrap artifact.** The first pass reported
+39.5 deg/s at `ch6=+165`, from a raw first-to-last difference of `yaw_ground`. `yaw_ground` is an
i16 at 0.1 deg that **wraps at ±180 deg**, and a 4 s spin crosses that boundary, so the raw delta
under-reports by whole revolutions: +0.5 -> +152.3 is really +0.5 -> +512.3. Unwrapped, the same run
is ~129 deg/s, matching two independent later runs (129, 132). Any code that integrates
`yaw_ground` must unwrap first.

Caveats on the numbers: measured with the robot's config as set by our own `3f/09` arm blob (1.9), on
one floor surface, from a standing start, holds of 2-4 s; the robot's drive-mode setting (S/M/L) was
never touched, so these are *this configuration's* maxima, not the machine's. The translation figures
are operator eyeball estimates, so treat them as ±20%.

---

### 1.12 STA mode survives a cold boot, and the recipe works over the LAN (VERIFIED live, 2026-12-01)

Everything above was measured with the laptop joined to the robot's own AP (`192.168.2.1`). It was
re-run against the robot **joined to a normal LAN**, and the robot got there by itself: after a power
cycle with **no app, no adb, no USB cable attached**, it came back as a DHCP client at
`192.168.1.172`, MAC `60:60:1f:cd:f8:d5` (DJI OUI), confirmed both from the router's client list and
from its own 40927 advertisement. So STA is not a mode the app has to re-establish per boot — the
robot restores it from its own config, and the address held across the reboot.

The verified recipe ran unchanged over that path (`sta_cold_boot.pcap`): manage acked, `3f/09` acked
with a 1-byte retcode, `48/01` + `48/03`×2 + `48/04` acked, then **64 `gimbal_pos` pushes at 10.7 Hz**
and the type-2 video stream. Nothing about the transport cares which WiFi mode carried it.

**Actuation over STA is VERIFIED too, on that same cold boot** (`sta_cold_yaw.pcap`, operator watched
the robot turn): one phase, `ch6=+165` (25% travel) for 1.2 s at 50 Hz, mask auto, fire clear. The
10 Hz `gimbal_pos` series, wrap-corrected, reads **+164.1 deg total**, **+126.4 deg/s sustained**
across the phase, **+146 deg/s** peak. That lands on the AP-mode number from §1.11 (129-132 deg/s at
25%), so the stick response is the same on both WiFi modes and the measured scale needs no per-mode
correction.

**Post-command wander, worth knowing before anyone closes a loop open-loop** (VERIFIED as a
behaviour, INFERENCE as a cause). The phase ended at +144.7 deg, but the estimate kept walking:
+158.2 deg within ~0.3 s of release, then +169.8 deg three seconds later at ~+3.9 deg/s with the
sticks centred. So a released yaw command overshoots and then drifts another ~10-15 deg over the
following seconds — roughly 10% of a 1.2 s quarter-ish turn. That is far above the ~1.25 deg/s
stationary drift of §13 row 36, so it is not idle gyro noise; the likely reading is the chassis
finishing its own deceleration, but it has not been observed from the inside. Practical consequence:
open-loop yaw positioning has to lead the target by that overshoot, or brake with a short opposite
phase rather than trusting the centred frame.

**Correction: the frame `seq` field is not a boot-age indicator.** The working assumption had been
that a fresh boot shows `02/e4` frame `seq` restarting near 0. It does not. Two runs, minutes apart,
same robot:

| run | `02/e4` first frame seq | `48/08` | `3f/a5` | `07/80` | `3f/12` |
|---|---|---|---|---|---|
| before the power cycle | 945 | 946 | 2115 | 232 | 134 |
| after the power cycle | **3250** | 3251 | 2739 | 508 | 271 |

The cold boot started *higher*, not at zero, and each `cmd_set` carries its own counter — so these are
per-source counters advanced by traffic we are not seeing (the robot's own internal consumers), not
session counters and not boot counters. **Boot evidence has to be physical or network-level**: the
operator power-cycles, the 40927 advertisement stops and resumes, the AP appears or disappears. A
`seq` value proves nothing on its own.

The cold boot also reproduced the condition-gating of §1.10 from the other side: **zero** 62-byte
motion pushes in 16 s while `gimbal_pos` ran at 10.7 Hz on the same `48/08` subject. A client that
subscribes correctly can still get only the 11-byte push, so a missing motion report must never be
treated as a link fault.

## 2. Frame codec (DUML v1)

Every packet on either transport, 11-byte header + payload + 2-byte trailer:

```
0x00  0x55              SOF
0x01  len_lo       \    total frame length incl. header and crc16, 10 bits, bit10 always set
0x02  len_hi(2b)   /    len = 13 + len(payload)
0x03  crc8                over bytes 0x00..0x02
0x04  sender packid       §3
0x05  receiver packid
0x06  seq_lo
0x07  seq_hi              u16; reference client counts 10000..20000 and wraps
0x08  attri               table below
0x09  cmd_set             §5
0x0a  cmd_id
0x0b… payload
-2,-1 crc16               over everything before, appended lo byte first
```

CRC parameters (VERIFIED — standalone tables in
[`../tools/duml_crc_tables.py`](../tools/duml_crc_tables.py) are byte-identical, 256/256
entries, to DJI's own tables shipped in the OTA package):

| | poly | reflected | init | scope |
|---|---|---|---|---|
| CRC-8 | `0x31` | `0x8c` | `0x77` | header bytes 0..2 |
| CRC-16 | `0x1021` | `0x8408` | `0x3692` | all bytes before the trailer |

`attri` byte:

| bit(s) | meaning |
|---|---|
| 7 | `is_ack` — set on replies |
| 6:5 | need-ack: `01` (0x40) ack when finished, `10` (0x20) ack immediately, `11` (0x60) both, `00` none |
| 4:3 | unused |
| 2:0 | cipher id: 0 none, 1 AES-128, 2 custom, 3 XOR, 4/5 DES, 6/7 AES-192/256 — **only 0 has ever been observed** |

Frame-level rules a new implementation must follow:

* **Match replies on `seq` + `(cmd_set, cmd_id)`, and test only bit 7 of `attri`.**
  The firmware's ACK carried `attri 0xc0` (is_ack **and** need-ack 2) while the sim
  answers the same request with `0x80`, and a no-ack request gets an *unflagged* `0x20`
  reply. Never compare the whole byte. VERIFIED (one live frame + sim source).
* Several fire-and-forget commands (velocity `3f/21`, wheel speed `3f/20`, gimbal speed
  `04/0c`, LED `3f/33`) are sent by DJI's own client with `attri 0x00` and **no ack is
  awaited**. Send `0x40` if you want a correlatable reply; the robot answers either way.
* Whether the real firmware validates crc16 is **GUESS (yes)** — the sim does not check
  it, so the sim cannot validate your CRC code.

Live-verified pair (host 906→900, `3f/47` get work mode):

```
TX 550d0433c9090100403f4750ef
RX 550f04a209c90100c03f470011cc95      payload [0x00, 0x11]
```

---

## 3. Addressing

The header carries an 8-bit **packid**, not a host id:

```
packid = (module & 0x1f) | ((instance << 5) & 0xe0)      module ≤ 31, instance ≤ 7
host id (label) = module*100 + instance                   decimal, for humans only
```

Only `instance ≤ 7` survives a round-trip: host 908 silently decodes as 900. The client
occupies host **906** (SDK-script slot) → packid **`0xc9`**; the default command target is
host **900** (hdvt relay) → packid **`0x09`**. The vbus `node_id` field (§6.8, §7) is
this same packid byte, not 906.

| module / role | host id | packid | | module / role | host id | packid |
|---|---|---|---|---|---|---|
| camera | 100 | `0x01` | | vision | 1707 | `0xf1` |
| mobile app | 200 | `0x02` | | TOF sensors | 1800–1804 | `0x12`…`0x92` |
| chassis | 306 | `0xc3` | | sensor adapters | 2200–2207 | `0x16 + i<<5` |
| chassis serial | 300 | `0x03` | | blaster / gun | 2300 | `0x17` |
| gimbal | 400 | `0x04` | | armor / on-board LEDs | 2400–2406 | `0x18 + i<<5` |
| FC / system | 801 | `0x28` | | servos | 2500–2504 | `0x19 + i<<5` |
| hdvt / air unit — **default receiver** | 900 | `0x09` | | gripper | 2701 | `0x3b` |
| scratch system | 905 | `0xa9` | | robotic arm | 2702 | `0x5b` |
| **SDK client (us)** | **906** | **`0xc9`** | | blackbox | 2900 | `0x1d` |
| battery | 1100 | `0x0b` | | AI module | 1501 | `0x2f` |
| ESCs | 1200–1203 | `0x0c,0x2c,0x4c,0x6c` | | | | |

Some commands are addressed to the module's own packid instead of the default target —
sensor-adapter reads use receiver `host(22, id)`, and `3f/b7` embeds a servo host byte
*inside* the payload (§6.3). Everything else goes to `0x09`.

---

## 4. cmdset inventory

| cmd_set | name | carries |
|---|---|---|
| `0x00` | COMMON | version, SN |
| `0x02` | CAMERA | photo, zoom, white balance |
| `0x03` | FC | legacy flight-controller push subscribe (`03/14` req → `03/c1` push; dead in the network generation, §7) |
| `0x04` | GIMBAL | gimbal speed / suspend / mode |
| `0x0a` | VISION | colour / robot detection |
| `0x24` | PERCEPTION | TOF ranging ctrl (on-device SDK only) |
| `0x33` | ROBOTIC_ARM_SUB | gripper / servo / arm direct control + queries |
| `0x3f` | RM | the catch-all: chassis, blaster, LEDs, sound, SDK mode, stream, serial, sensors |
| `0x48` | VIRTUAL_BUS | telemetry subscribe / publish |

(The root README once spelled the virtual-bus cmdset `0x16` — corrected in place; the
constant is 72 = `0x48`, confirmed in both implementations.)

---

## 5. Session state machine

Ordering is **INFERENCE** (never observed end-to-end on the network; derived from two
independent client implementations). Each individual frame is VERIFIED at byte level.
On the on-device bus, skip steps 0–2 and the heartbeat.

```
DISCONNECTED
  │ (STA mode only) listen 40927 for the SN string, or 45678 for the STAConnInfo blob
  ▼
[1] 3f/d4 SET_SDK_CONNECTION ── to 30030, from a throwaway socket
  ▼
bind the port you announced (10100–10500); all further traffic from this one socket
  │
[2] 48/01 VBUS_ADD_NODE ── to 20020          ← pins the push endpoint (source addr of this datagram)
  ▼
[3] 3f/d5 HEARTBEAT every 1 s, forever        ← 3 s of silence kills the session: subscriptions, actions, stream
  │
[4] 3f/d1 SDK_MODE = 1                        ← hard prerequisite for actuation on hardware
  ▼
ACTIVE  ── commands §6, subscriptions §7, streams §8
  │
[5] teardown: 48/04 per subscription, 48/02 node reset, 3f/d1 = 0
```

On **USB CDC** (`/dev/ttyGS0`) the same machine simplifies, VERIFIED on the wire: there
is no discovery and no `3f/d4` — that frame exists to hand the proxy a UDP source
address, and a serial link has no address to hand.  The host's slot is fixed at
**1000** (packid `0x0a`, plus `1001` for the second endpoint), so the sequence is
`3f/d1` → `3f/19` → `48/01 node_id = 0x0a` → `3f/d5` at 1 Hz → `48/03`.  Two extra
rules found there: subscriptions **outlive the link**, so `48/04` the id before
reusing it (a collision answers retcode `0x23` and is otherwise silent); and only the
one registered node receives pushes.  See [`13_wire_driver_guide.md`](13_wire_driver_guide.md) §2.3.

Hard rules discovered on both server implementations:

* **The push destination is pinned exactly once, by `48/01`** — the source address of
  that datagram. Every later push (telemetry, action progress, events) goes there. Keep
  one socket for the whole session; rebinding or NAT re-mapping silently strands
  telemetry.
* **Re-running `48/01` cancels any running action** and clears prior subscriptions.
  Re-issue actions *after* the node registration.
* **`3f/d1 = 0` clears all subscriptions** — never use it as a polite logout.
* Heartbeat gap > 3 s ⇒ server drops the session (stops streams, stops actions, clears
  publishers). The on-device SDK has no heartbeat at all.

---

## 6. Command reference

Every opcode any implementation is known to use. "legacy-only" = present only in the
on-device SDK generation; "client-dead" = defined in the network SDK but never sent by
it. Response payloads are given where they were captured from source; `retcode` at
payload offset 0 is the universal success byte (`0` = ok). Where a response is marked
*not captured*, parse the retcode and treat the rest as opaque until verified.

### 6.1 cmdset `0x00` — identity

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `01` | GET_DEVICE_VERSION | C→R | *(empty)* | 30 bytes; the client re-reads bytes 0..3 as four version fields — the retcode slot **doubles as the first version byte** (known quirk, §9) |
| `4f` | GET_PRODUCT_VERSION | C→R | 9 bytes: `u8 file_type` (constant 4), 3 zero bytes, then four `0xff` bytes — odd but constant | `u8 retcode`, then at payload offset 9: `u16 cc`, `u8 bb`, `u8 aa` → version `aa.bb.cccc` |
| `51` | GET_SN | C→R | `u8 type` (constant 1) | `u8 retcode`, `u8 length`, `u8` pad, then `length` bytes of SN string |

### 6.2 cmdset `0x02` — camera

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `01` | CAPTURE | C→R | *(empty)* | `u8 retcode` |
| `34` | SET_ZOOM_PARAM | C→R | 5 bytes: `u8 enable<<3 \| digital_type`, three zero bytes, `i16 value` at offset 4 | `u8 retcode` |
| `35` | GET_ZOOM | C→R | *(empty)* | client-dead; the client's parser reads nothing, response never captured |
| `2c` | SET_WHITE_BALANCE | C→R | `u8 type` (0 auto, 6 manual), `u8 temp1`, `u8 temp2`, `i16 tint` at offset 3 | `u8 retcode` |
| `02` `10` `20` | RECORD / SET_WORKMODE / SET_SCENE_MODE | C→R | legacy-only; payloads not captured | — |

### 6.3 cmdset `0x04` — gimbal (direct control)

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `0c` | GIMBAL_EXT_CTRL_ACCEL | C→R | `i16 yaw_spd`, `i16 roll_spd`, `i16 pitch_spd`, `u8 ctrl` (constant `0xdc`) — 8-byte request, byte 7 padding | no ack awaited — send `attri 0x00`/`0x40` |
| `0d` | GIMBAL_SUSPEND_RESUME | C→R | `u16 magic` — **`0x2ab5` = suspend, `0x7ef2` = resume** | `u8 retcode` |
| `4c` | GIMBAL_SET_MODE | C→R | `u8 work_mode`, `u8 recenter` | client-dead |
| `1e` | GIMBAL_DEGREE_INFO_SUBSCRIBE | C→R | legacy-only subscribe; push arrives as `04/05` | — |
| `68` | GIMBAL_ROTATE_EXP_CMD | C→R | legacy-only compound motion; not captured | — |

### 6.4 cmdset `0x0a` — vision

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `a3` | VISION_FUNC_ENABLE | C→R | `u16 class_mask` — bitmask of detection classes to enable/disable | `u8 retcode`; on failure a `u16 error` follows |
| `a4` | VISION_DETECT_PUSH | R→C push | `u8 type`, `u8 status`, 4 pad bytes, `u16 errcode` at offset 6, `u8 count` at offset 8, then `count` × 20-byte records — rect classes (0 shoulder, 1 person, 2 gesture, 5 marker, 7 robot): `f32 x y w h` + `u32 info` (marker: `u16 info` + `u16 distance`); line class (4): `f32 x y theta C` + `u32 info`. Coordinates normalised | — |
| `a5` | VISION_FUNC_GET | C→R | *(empty)* | `u8 retcode`, enabled-class state — layout not captured |
| `ab` | VISION_LINE_ATTR_SET | C→R | `u8 type`, `u8 colour` — sets one reference colour at a time | `u8 retcode` |
| `a8` `a9` `aa` | VISION/CHASSIS/GIMBAL_CTRL_PARAM_SET | C→R | legacy-only PID params; not captured | — |

### 6.5 cmdset `0x24` — TOF ctrl (legacy-only)

`24/20` measure on/off, push `24/21`. The network generation gets TOF as a vbus subject
instead (§7 #13) — prefer that. Payloads not captured.

### 6.6 cmdset `0x33` — arm / gripper / servo (direct)

Receiver for these commands is the **chassis host** (packid `0xc3`), not the default
`0x09`. The `id` field inside each payload is likewise not an index but the module's
**packid** — e.g. gripper `packid(27,1) = 0x3b`, servo n `packid(25,n)`.

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `11` | GRIPPER_CTRL | C→R | `u8 gripper_packid` (`0x3b`), `u8 control` (0 = stop, 1 = open, 2 = close), `u16 power` | `u8 retcode` |
| `12` | GRIPPER_STATUS_GET | C→R | `u8 gripper_packid` — legacy-only | not captured |
| `13` | ARM_MOVE_CTRL | C→R | non-task arm move: same as `3f/b5` minus `action_id`/ctrl byte — legacy quirk, prefer `3f/b5` | — |
| `14` | ARM_POSITION_GET | C→R | *(empty)* | `u8 retcode`, joint angles — layout not captured |
| `15` | SERVO_ANGLE_GET | C→R | `u8 servo_packid` | `u8 retcode`, angle — layout not captured |
| `16` | SERVO_MODE_SET | C→R | `u8 servo_packid`, `u8 mode` | `u8 retcode` |
| `17` | SERVO_DATA_SET | C→R | `u8 servo_packid`, `u8 enable`, `i16 speed` | `u8 retcode` |
| `18` | ARM_MOVE_STOP | C→R | `u8 id` — legacy-only | — |
| `b7` | *(bug artifact)* | — | a legacy stop path emits this wrong-cmdset twin of `3f/b7`; **do not implement or send it** | — |

### 6.7 cmdset `0x3f` — RM (chassis, shooter, LEDs, sound, session, serial, sensors)

**Session / identity**

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `d1` | SDK_MODE_SET | C→R | `u8 enable` (1 on, 0 off) | `u8 retcode`. Off clears all subscriptions |
| `d4` | SET_SDK_CONNECTION | C→R | see below — sent to **30030** | see below |
| `d5` | HEARTBEAT | C→R | *(empty)* | `u8 retcode` (not captured); send at 1 Hz |
| `d2` | STREAM_CTRL | C→R | `u8 ctrl` (1 = camera-SDK mode, 2 = video, 3 = audio), `u8 conn<<4 \| state` (conn 0 = WiFi, 1 = RNDIS; state 0 = stop, 1 = start), `u8 resolution` (0 = 720p, 1 = 360p, 2 = 540p) | `u8 retcode`; stream endpoint behaviour in §8 |
| `46` | ROBOT_MODE_SET | C→R | `u8 mode` (0 free, 1 gimbal-lead, 2 chassis-lead) | `u8 retcode` |
| `47` | ROBOT_MODE_GET | C→R | *(empty)* | `u8 retcode`, `u8 mode` — **live-verified**: `[0x00, 0x11]` |
| `1c` | GET_SPEAKER_VOLUME | C→R | *(empty)* | `u8 retcode`, `u8 volume` — **live-verified**: `[0x00, 0x50]` = 80 |
| `d6` | GAME_MSG push (competition system) | R→C | `u8` reserved, `u8 len`, then `len` payload bytes — never requested by the client | — |
| `db` | UWB module event push | R→C | `u8 id`, 6 × `f32` (position xyz, velocity xyz), 3 × `u8` (eop xyz) — 28 bytes; client-dead, never requested | — |
| `e9` `ea` | AI-module init / events | C→R | client-dead; not captured | — |

`3f/d4` request (to port 30030):

```
0  u8   control        always 0
1  u8   host           always 0 (addressing lives in the frame header)
2  u8   connection     0 = WiFi AP, 1 = WiFi STA, 2 = RNDIS
3  u8   protocol       0 = udp, 1 = tcp
4  u8[4] ip            client address; 0.0.0.0 = "use the source of this datagram"
8  u16  port           client listen port in 10100–10500 — the client must bind it itself
```

`3f/d4` response: `u8 retcode`, `u8 state` (0 = accept, 1 = **reject, service busy**,
2 = config IP follows), then `u8[4] ip` when `state == 2` — the robot echoing back where
it sees the client from.

**Chassis**

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `20` | WHEEL_SPEED_SET | C→R | `i16 w1, w2, w3, w4` rpm, ±1000, order RF, LF, LR, RR — **pack `w1, −w2, −w3, w4`**: the user convention "all four positive = forward" requires exactly one negation of w2/w3 on the wire | no ack awaited |
| `21` | SPEED_SET | C→R | `f32 x` m/s ±3.5 (fwd +), `f32 y` m/s ±3.5 (left +), `f32 z` **deg/s** ±600 (CCW +) — not rad/s | no ack awaited |
| `25` | POSITION_SET (action) | C→R | see below | `u8 retcode`, `u8 accept` (0 = will run, non-zero = refused/failed — the two failure codes collapse, §9) |
| `2a` | CHASSIS_ACTION_PUSH | R→C push | 9 bytes: `u8 action_id`, `u8 percent` 0–100, `u8 action_state`, `i16 pos_x` cm, `i16 pos_y` cm, `i16 pos_z` 0.1° | — |
| `28` | SPEED_MODE_SET (stick overlay) | C→R | `u8 mode` | `u8 retcode` |
| `19` | WORK_MODE_SET | C→R | `u8 mode` — client-dead | `u8 retcode` |
| `22` `24` | FOLLOW_MODE_SET / GROUND_MODE_SET | C→R | legacy-only; not captured | — |
| `26` | *(dead)* | — | `u8 w1..w4` wheel speeds — defined in both stacks, handler disabled in one, sender never uses it — **do not implement** | — |
| `2b` `3c` | PWM_FREQ_SET / PWM_VALUE_SET | C→R | 13 bytes: `u8 channel_mask`, then 6 × `u16` at offset 1 (**unaligned**) — freq Hz / percent | `u8 retcode` |
| `29` | ATTITUDE_EVENT push | R→C | legacy receive-only channel; superseded by vbus `attitude` (§7 #3) | — |

`3f/25` POSITION_SET request — note the two **affine-encoded speed caps**, the most
commonly botched fields (VERIFIED: two independent implementations agree):

```
0   u8    action_id          client-chosen, echoed by the progress push
1   u8    action_ctrl | push_freq<<2     ctrl 0 = start, 1 = cancel; freq 0/1/2 = 1/5/10 Hz
2   u8    ctrl_mode          constant 0
3   u8    axis_mode          constant 0
4   i16   pos_x              metres ×100 (cm), ±5.0
6   i16   pos_y              metres ×100 (cm), ±5.0
8   i16   pos_z              yaw degrees ×10 (0.1°), ±1800
10  u8    vel_xy_max         encode int(160*v − 70) for v ∈ [0.5, 2] m/s; decode (raw+70)/160
11  i16   agl_omg_max        encode int(w*10) for w ∈ [10, 540] deg/s; decode raw/10
```

**Gimbal (task mode)**

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `b0` | GIMBAL_DEGREE_SET (action) | C→R | see below | `u8 retcode`, `u8 accept` |
| `b2` | GIMBAL_RESET_POSITION (action) | C→R | `u8 action_id`, `u8 ctrl\|freq<<2`, `u8 valid` (bit0 yaw, bit1 roll, bit2 pitch), `u16 yaw_spd`, `u16 roll_spd`, `u16 pitch_spd` deg/s | `u8 retcode`, `u8 accept` |
| `b1` | GIMBAL_ACTION_PUSH | R→C push | 9 bytes: `u8 action_id`, `u8 percent`, `u8 action_state`, `i16 yaw`, `i16 roll`, `i16 pitch` — all angles 0.1° | — |

`3f/b0` request:

```
0   u8    action_id
1   u8    action_ctrl | push_freq<<2
2   u8    bit0 yaw_valid | bit1 roll_valid | bit2 pitch_valid | coordinate<<3
3   i16   yaw     0.1°: ±250 absolute, ±500 relative
5   i16   roll    0.1°
7   i16   pitch   0.1°: [−20, 35] absolute, [−55, 55] relative
9   u16   error
11  u16   yaw_speed    deg/s 0–540
13  u16   roll_speed
15  u16   pitch_speed
```

`coordinate` values: `0` NED, `1` CUR (relative to current), `2` CAR, `3` PNED,
`4` YCPN, `5` YCPO. Absolute vs relative targets use the **same opcode** — only this
field and the applicable limits differ.

`action_id` is a **task handle**, not padding (VERIFIED on hardware, fw 00.06.0521):
the FC keys the running task on it, so reusing an id whose task the FC still holds
open answers `retcode 0, accept 0` and then executes nothing, while `3f/b1` keeps
reporting the old task.  Increment it per command.  `3f/b2` also latches `gimbal_pos`
flags bit 2 (`return_center`), cleared only by `3f/b2` with `action_ctrl = 1`.

`action_state` enum (push byte 2): `0` running, `1` succeed, `2` failed, `3` started;
the server side also has `4` undefined, `5` rejected, `6` stopped. One client masks this
byte `& 0x3` on the gimbal path only — match on 0/1/2 and treat anything else as
terminal. Cancellation: re-send the same opcode with `action_ctrl = 1` (the network
client never sends it; the sim does not implement it and replies with an
**uninitialised** accept byte — ignore it).

**Shooter**

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `51` | SHOOT_CMD | C→R | `u8 type<<4 \| times` — type 0 = gel/water, 1 = IR; `times` 1–15 | `u8 retcode` |
| `55` | GUN_LED_SET | C→R | `u8 mode<<4 \| effect`, `u8 r`, `u8 g`, `u8 b`, `u8 times`, `u16 t1`, `u16 t2` | `u8 retcode` |

The trigger and pellet-hopper motors are **not reachable** through the protocol at all.

**LEDs** — one opcode for every RGB LED on the robot.

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `33` | SYSTEM_LED_SET | C→R | see below | `u8 retcode` |

```
0   u32   comp_mask      bit0 bottom back, bit1 bottom front, bit2 bottom left,
                         bit3 bottom right, bit4 top left, bit5 top right (0x3f = all)
4   i16   led_mask       0xff = all individual LEDs (used for gimbal LEDs)
6   u8    ctrl_mode<<4 | effect_mode   0 off, 1 on, 2 pulse, 3 flash, 4 breath, 5 scrolling
7,8,9 u8  r, g, b
10  u8    loop           ignored by hardware and sim — both force it true
11  i16   t1 ms          the two half-periods of the effect
13  i16   t2 ms
```

**Sound**

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `b3` | PLAY_SOUND_TASK (action) | C→R | `u8 action_id`, `u8 task_ctrl\|push_freq<<2`, `u32 sound_id`, `u8 play_ctrl` (0 stop, 1 interrupt, 2 merge, 3 ignore-if-playing), `u16 interval` ms, `u8 play_times` | `u8 retcode`, `u8 accept` |
| `b4` | SOUND_TASK_PUSH | R→C push | progress, same 3-byte header as the action pushes above | — |
| `1a` | PLAY_SOUND | C→R | legacy immediate variant; not captured | — |

Built-in `sound_id` values are not enumerated in any available source. Custom audio:
upload a WAV via FTP (port 21) to `/python/sdk_audio_N.wav`, then play with
`sound_id = 0xE0 + n` (48 kHz mono s16).

**Arm / servo (task mode)**

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `b5` | ARM_POSITION_TASK (action) | C→R | `u8 action_id`, `u8 ctrl\|freq<<2`, `u8 id`, `u8 mode` (0 relative, 1 absolute), `u8 mask` (always `0x3`), `i32 x` mm (front), `i32 y` mm (up), `i32 z` mm (always 0) | `u8 retcode`, `u8 accept` — the only action whose accept byte keeps all three codes |
| `b6` | ARM_TASK_PUSH | R→C push | progress | — |
| `b7` | SERVO_ANGLE_TASK (action) | C→R | `u8 action_id`, `u8 ctrl\|freq<<2`, `u8 servo_host_packid` (= `packid(25, id)` — a host byte **inside** the payload), `i32 value` | `u8 retcode`, `u8 accept` |
| `b8` | SERVO_TASK_PUSH | R→C push | progress | — |

**Chassis serial passthrough (USART on the expansion port)**

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `c0` | UART_CONFIG | C→R | `u8 stop<<7 \| odd_even<<5 \| data_bits<<3 \| baud`, `u8 0xff`, `u16 rx_size`, `u16 tx_size` | `u8 retcode` |
| `c1` | UART_MSG | C→R **and** R→C push | `u8 msg_type`, `u16 msg_len`, then raw bytes | `u8 retcode` outbound; inbound pushes carry the same struct |
| `c2` | UART_STATUS_PUSH | R→C | legacy-only; not captured | — |

**Sensors**

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `f0` | SENSOR_ADAPTER_GET | C→R | `u8 port` (1–2); the adapter `id` (1–8) selects the **receiver packid** `packid(22, id)`, it is not in the payload | `u8 retcode`, `u8 port`, `u16 adc`, `u8 io`, `u32 time` — one server implementation drops the `port` byte (known bug); parse defensively |
| `f1` `f2` | SENSOR_ADAPTER_PARAM SET/GET | C→R | legacy-only; not captured | — |
| `f3` | SENSOR_ADAPTER_IO_EVENT push | R→C | legacy-only; not captured | — |

**Armor / hit events**

| id | name | dir | payload |
|---|---|---|---|
| `02` | ARMOR_HIT_EVENT push | R→C | `u8 armor_index<<4 \| hit_type`, `u16 mic_value`, `u16 mic_len` — 5 bytes |
| `10` | IR_HIT_EVENT push | R→C | `u8 role_id<<4 \| skill_id`, `u8 recv_dev`, `u8 recv_ir_pin` — 3 bytes |
| `07` | ARMOR_VOICE_PARAMS_SET | C→R | 19 bytes: `u8 armor_mask`, then 9 × `u16` voice-sensitivity params (energy en/ex, len max/min/silence, peak count/min/ave/final) |
| `a9` | SCRIPT_LOCAL_SUB (hit query / system time) | C→R | legacy poll; not captured |

### 6.8 cmdset `0x48` — virtual bus

| id | name | dir | request payload | response |
|---|---|---|---|---|
| `01` | ADD_NODE | C→R | `u8 node_id` (= our packid, `0xc9`), `u32 version` = `0x03000000` | `u8 retcode`, `u8 pub_node_id` — retcode `0x50` also counts as success in one client |
| `02` | NODE_RESET | C→R | `u8 node_id` | tears down the whole session |
| `03` | ADD_MSG (subscribe) | C→R | see below | `u8 retcode`, `u8 pub_node_id`, `u8 ack_sub_mode`, `u8 ack_msg_id`, `u32 ack_err_uid` — 8 bytes total; `ack_err_uid` carries only the low 32 bits of a rejected uuid |
| `04` | DEL_MSG | C→R | `u8 sub_mode`, `u8 node_id`, `u8 msg_id` — **starts with sub_mode**, unlike `03` | `u8 retcode` |
| `08` | PUSH_PERIOD_MSG | R→C push | `u8 sub_mode`, `u8 msg_id`, then subject bytes (§7) | — |

`48/03` request:

```
0  u8    node_id        our packid
1  u8    msg_id         client handle; unique per subscription (reference client: 20..255)
2  u8    flags          bit0 timestamp, bit1 stop_when_disconnect
3  u8    sub_mode       0 = periodic
4  u8    sub_data_num   N
5  u64×N sub_uid_list   subject uuids (§7), little-endian
    u16   sub_freq      Hz — 1/5/10 (20/50 accepted); 0 means NEVER publish, not "default"
```

**Send exactly one uuid per request, with a fresh `msg_id`.** The count/list is honoured
by neither end: one server's publisher map is keyed `(node_id, msg_id)` and extra uuids
are silently dropped (retcode still 0); the reference client always packs N=1. `msg_id`
is the **only** field naming the subject in the resulting pushes — pushes re-echo the
subscribe request's `seq_id`, so sequence numbers cannot demultiplex or de-duplicate
them. Cadence: first push immediate, then every `1/sub_freq` s; a stalled server emits a
catch-up burst.

`48/03` / `48/04` retcodes measured on the S1 over USB CDC: `0x00` success for both;
**`0x23`** on `48/03` = the `msg_id` is already bound, and the subscribe is then ignored
so the client keeps receiving whatever the previous run bound to that id; `0x05` on
`48/04` = that `msg_id` is not bound (measured on a clean slate — treat it as the
benign "nothing to delete").  A `48/04` retcode of `0x0c` also appears in some router
states and is **not characterised**.  `48/01` for a second node on the same link gets
**no reply at all** — one link, one node.

---

## 7. Telemetry subject data contracts

Subscribe with `48/03` + a uuid; read the body of `48/08` pushes after the 2-byte
`sub_mode`/`msg_id` header. All fifteen layouts below are **VERIFIED** — two independent
implementations (a packer and a decoder) agree byte-for-byte, pinned by
[`../tools/check_rm_payloads.py`](../tools/check_rm_payloads.py). Sizes are payload bytes
after that header.

| # | subject | uuid | B | wire layout, little-endian unless noted |
|---|---|---|---|---|
| 1 | velocity | `0x0002000949a4009c` | 24 | `f32×6` vgx vgy vgz vbx vby vbz — first three m/s ground frame, last three body frame; the two z terms are deg/s (one server negates both y terms and hard-writes the two z terms to 0) |
| 2 | position | `0x00020009eeb7cece` | 12 | `f32×3` x y yaw — x, y metres; the third field: one reader expects 0.1°, one writer emits constant 0 (ground robot has no yaw here). Treat as unreliable |
| 3 | attitude | `0x000200096b986306` | 12 | `f32×3` yaw pitch roll — **degrees**; sign conventions vary by server (one negates yaw and pitch) |
| 4 | imu | `0x00020009a7985b8d` | 24 | `f32×6` acc_x acc_y acc_z gyro_x gyro_y gyro_z — acc in **g**; gyro units disputed (one writer emits rad/s despite a deg/s comment). No magnetometer |
| 5 | esc | `0x00020009c14cb7c5` | 36 | `i16×4` rpm (−8192..8191), `i16×4` wheel angle (0..32767 ≈ 0..2π), `u32×4` timestamp (600 units/s), `u8×4` state — order RF, LF, LR, RR with LF and LR negated for speed *and* angle (same single negation as `3f/20`) |
| 6 | battery | `0x000200096862229f` | 10 | `u16` adc, `i16` temperature, `i32` current, `u8` percent, `u8` reserved |
| 7 | chassis_mode | `0x000200094fcb1146` | 2 | `u8` mis_cur_type, `u8` sdk_cur_type (robot mode enum; one server comments 8 = stopped, 5 = moving for its internal value) |
| 8 | sbus | `0x0002000988223568` | 33 | `u8` connect_status, `i16×16` RC channels — no public client API uses it; one server leaves the channels uninitialised |
| 9 | servo | `0x000200095f0059e7` | 17 | `u8` bit i = servo i valid, then `u16×4` speed, `u16×4` angle — one reader unpacks these signed, one writer writes them unsigned |
| 10 | arm | `0x0002000926abd64d` | 9 | byte 0 unused, `u32` pos_x, `u32` pos_y — **millimetres**, same axes as `3f/b5` |
| 11 | gripper | `0x00020009124d156a` | 1 | `u8` status: 0 normal, 1 opened, 2 closed |
| 12 | gimbal_pos | `0x00020009f79b3c97` | 9 | `i16×4` LE, all 0.1°: `yaw_ground`, `pitch_cur`, `yaw_cur`, `pitch_ground` — the middle two are what the SDK reads as `pitch_cur`/`yaw_cur` (`rm_ctrl.py:4276-4277`); then `u8` flags, only ever 0 or 2 observed and toggling at push rate, so **not** a mode latch — the old `(return_center<<2)\|option_mode` reading is unconfirmed |
| 13 | tof | `0x0002000986e4c05a` | 21 | 4 × (`u8` cmd_id, `u8` direct, `u8` flag, **big-endian** `u16` distance mm) — the only big-endian field in the protocol; active sensor = cmd_id 20, direct 65, flag 0xFF; negative reading → flag 0x0, distance 65534; trailing 21st byte never written |
| 14 | sa_status | `0x000200094a2c6d55` | 2 | bit-packed: byte 0 static, up_hill, down_hill, on_slope, is_pick_up, slip, impact_x, impact_y; byte 1 impact_z, roll_over, hill_static |
| 15 | pinboard | `0x00020009eebb9ffc` | 36 | 6 × (`u8` io0, `u8` io1, `u16` ad0, `u16` ad1) — adapter ports; ad words signed on one side, unsigned on the other |

Three more uuids exist in both uuid tables — `gimbal_base` `0x00020009f5882874`,
`stick` `0x0002000955e9a0fa`, `move_mode` `0x00020009784c7bfd` — but **no decoder and no
publisher exists for any of them** on either side: the subscribe is accepted, nothing is
ever pushed. Do not build against them.

Legacy receive-only channels (on-device generation, no vbus subscribe needed — the robot
pushes them): `03/c1` FC attitude/speed/position (subscribe was `03/14`: `u8 bag_id`,
`u16 freq`, `u8 timestamp`, `u8 data_num`, `u32×N` fc-uuids — dead in the network
generation), `04/05` gimbal position, `24/21` TOF,
`3f/12` module status, `3f/29` attitude event, `3f/ac` mobile info, `3f/c2` UART status,
`3f/d6` competition data, `3f/e4` sound recognition, `3f/f3` adapter IO event. Payloads
not captured; the vbus subjects above are the supported path.

---

## 8. Media streams

* **Video**: send `3f/d2` (`ctrl=2`, `state=1`, resolution) **first**, then connect TCP
  to **40921**; the server arms exactly one accept per command, so connect after the
  command and re-send the command after every disconnect. The destination is the source
  address of the most recent datagram the server saw on the command socket — send the
  command from the socket whose address should receive the stream. Stream content: raw
  H.264 NAL stream, no container. INFERENCE on hardware, VERIFIED on sim.
* **Audio**: same command with `ctrl=3`, port **40922**, 48 kHz mono s16. The sim never
  opens it; hardware behaviour INFERENCE.
* **Custom playback**: FTP (21) upload to `/python/sdk_audio_N.wav`, then `3f/b3` with
  `sound_id = 0xE0 + n`.
* `ctrl=1` (camera-SDK mode) is sent by the reference client before video; one server
  ignores it entirely.
* **The app's own camera path is the better one, and it is now VERIFIED live.** The DJI app
  carries media on the `sw_v2_proto` links (UDP 10607) as **plaintext Annex-B H.264 at
  1280×720**, with no key involved — see §1.4. A keyless third party gets it from a bare
  manage handshake; no `40/00` / `40/3f` media arm is required. Two things a transport must
  get right, both measured in §1.4.1/§1.4.2:
  * **Ack the stream or it stops.** The robot sends a 99-packet window and waits for a type-4
    ack carrying the last type-2 `seq_field` in channel slot 0. Ack rate is the throttle and
    the encoder rate-controls to it (1 ack/s → 1.0 Mbit/s, 10 ack/s → 2.0 Mbit/s, same 25 fps).
  * **There is no IDR to wait for.** 720p Main@L4.1, 3 slices/frame in steady state (5 during
    each refresh), rolling intra refresh with a 45-frame (1.8 s) cycle. Join mid-stream and
    decode immediately; errors clear in 1.8 s. Do require SPS/PPS before decoding — the robot
    re-sends them every 45 frames.
  TCP 40921 is the *SDK* media door; it yields plain H.264 too, but recent firmware does not
  open it. The duss bus and the USB CDC gadget remain available as well.
* **`3f/d2` is not on the app's media path at all (VERIFIED, `--inventory
  captures/app_all.pcap`).** The app's whole session has no `3f/d2` from client to robot --
  the only media-shaped config write in it is `3f/09`. So the resolution argument of the
  SDK's `3f/d2` belongs to the TCP 40921 path above, and asking the **10607 link** for a
  different picture means editing the `3f/09` parameter table (§1.9), not sending `3f/d2`.
  The app gets 720p on 10607 without ever sending it.

---

## 9. Response and error conventions

* **Acks ride the reliable channel only — VERIFIED on 10607.** In `captures/app_all.pcap`
  the app sends 3281 type-4 packets and 110 type-5 packets, and the robot answers with 40
  type-3 packets. Every acked pair is inside a **type-3** packet; every **type-1** packet
  carries only unsolicited pushes (`48/08`, `02/e4`, `3f/a5`, `07/09`, `07/80`, `3f/0e`,
  `3f/03`, `3f/12`, `3f/50`). So a request put in a type-4 packet is never answered —
  the request must ride **type 5** and the reply comes back on **type 3** with the same
  `prev_seq`/`cur_seq`/`ctr` counters. Confirmed against our own sessions: the two
  captures that sent type-5 packets got type-3 replies (`t_burst.pcap` 21→19,
  `axis_map2.pcap` 35→33); the four that sent none got none.
* **The ack's `cmd_type` is the request's with bit 7 set** — `0x40 → 0xc0`,
  `0x00 → 0x80`. So `48/03 ADD_MSG` is answered as `80@48/03`, `00/01 GET_DEVICE_VERSION`
  as `c0@00/01`, `3f/09 GAME_STATE_SYNC` as `c0@3f/09`. Matching an ack to a request by
  `(cmd_set, cmd_id)` alone collides with the push of the same id; require the `0x80` bit.
* Every response payload starts with `u8 retcode`, `0` = ok. Exceptions found: one
  version getter doubles the retcode slot, one sensor read is one byte short (known
  server bug) — parse per opcode, defensively, never by a shared "response header".
* Action commands (`3f/25`, `b0`, `b2`, `b3`, `b5`, `b7`) add `u8 accept`:
  **0 = will run, non-zero = something went wrong**. "refused" and "already finished"
  collapse to the same byte on every movement opcode; tell success from failure via the
  progress push's `action_state`.
* An ACK is not proof of actuation: a server ACKs hardware it was not built with.
  Confirm via telemetry.
* No wire-level watchdog: velocity commands have no timeout on the robot. A safe driver
  re-sends the velocity frame at ~10 Hz and finishes with an explicit zero.

---

## 10. Porting checklist

1. Implement the frame codec (§2) + CRC tables; self-test against the live pair:
   `550d0433c9090100403f4750ef` / `550f04a209c90100c03f470011cc95`, and against
   [`../tools/duml_crc_tables.py`](../tools/duml_crc_tables.py).
2. Implement addressing (§3): client packid `0xc9`, target `0x09`.
3. Implement the session machine (§5) with one socket, 1 Hz heartbeat, pinned push
   endpoint.
4. Implement actuation last: `3f/d1` first, then §6.7 — respect the wheel negation, the
   deg/s yaw, and the affine speed caps.
5. Implement telemetry (§6.8 + §7): one uuid per subscribe, unique `msg_id`, dispatch
   pushes by `msg_id` only.
6. Conformance-test against the sim before hardware: it validates every layout here
   except crc16, SDK-mode gating, and audio. Then the cheapest hardware ladder is
   `3f/47` (query) → `3f/33` LED (visible, harmless) → `3f/21` drive.
7. Cross-check your encoders against [`../tools/rm_move.py`](../tools/rm_move.py)
   (`--dry-run frames` prints every frame in these tables) and
   [`../tools/check_rm_payloads.py`](../tools/check_rm_payloads.py) (45 byte-exact
   checks against DJI's own packers/unpackers).

## 11. What is verified vs assumed

See [`13_wire_driver_guide.md`](13_wire_driver_guide.md) §12 for the full claim-by-claim
table. Summary: frame codec, all §6/§7 payload layouts, the uuid table, and the affine
speed encodings are **VERIFIED** by dual-implementation cross-check or live capture.
The network handshake *ordering*, TCP transport, crc16 enforcement, and hardware
stream/telemetry behaviour are **INFERENCE or GUESS** — promote them with the §10 step-6
ladder on a real unit. What has since been **settled on hardware**: the network SDK ports
20020/30030/20212 are **not served at all** on 00.06.0521 (no route item exists — §1.2,
`16_route_table.md` §16.4), so on current firmware the only command transports are the
on-device bus and the enabled USB-CDC channel; SDK/work mode **is** a prerequisite and the
receiver byte is the FC dispatcher (`13` §2.1). Also settled: the app's UDP 10607 transport
is `sw_v2_proto` + **DUML v2** with a known CRC-16 and **no session-key encryption** — the
codec is VERIFIED on 1817 live frames (§1.3), and the reason our own frames go unanswered is
client registration, not the SAAK ladder. Also settled on hardware, in §1.4: **UDP 10607
delivers plaintext 720p H.264 to a keyless third party from a bare manage handshake** — no
media arm, no key, nothing installed on the robot. The stream is real video (566 unique
decoded frames, full 0–255 luma range), the encoder is Main@L4.1 25 fps with 5 slices/frame
and a 45-frame rolling intra refresh and **no IDR**, and flow control is a 99-packet
stop-and-wait window driven by the type-4 ack's channel slot 0. The `1d f8` `00/3f` family is
the app's own encrypted side channel and never appears in a third-party session (§1.4.4). Finally,
§1.9 settles the artifact §1.7–§1.8 were chasing: **`SPECIAL/RM_CONTROL` (`01/04`) is the stick
frame** — 11 bytes, seven LSB-first 11-bit channels at bit `8+11k` centred on 1024, only ch0/ch1 and
ch4/ch6 ever moving as co-deflected pairs, ±660 app travel, and a byte-0 **engaged-stick mask**
(bit0 = ch0/ch1 held, bit1 = ch4/ch6 held) cross-tabbed across 6131 frames. The codec round-trips
all 6131. The mask is **VERIFIED to gate actuation**, and it selects the channel group: mask 0 or a
mismatched bit is dead flat in the telemetry, mask 3 drives everything, and the connect-time `40/*`
burst is not required. **Bit 85 is the fire button** (155 app frames in 9 runs against 16 robot
`RM/SHOOT_EVENT`; live send-back test still owed). The v2 header is **11 bytes**, its length field is
the **total** frame length, byte 3 is a **crc8** over bytes 0..2, and cmd_type/cmd_set/cmd_id are
three separate bytes — verified against 4199/4199 frames of a real app session, and the reason the
older `TT/SS` shorthand in this note hides the command id. Live channel map: **ch1 forward, ch0
strafe-left, ch6 yaw-clockwise, ch4 gimbal-up**, at ±660, cross-checked against telemetry position
offsets 26/30 (§1.10). One 10607 session carries all three — actuation, telemetry and 720p video —
because a stick frame is also the flow-control ack.
**Still unmeasured on that path:** the stick *gain* — no field reports the speed hdvt wanted, so
both downstream ports state full authority (±660 = 3.5 m/s / 600 deg/s) as a configurable
convention, not a calibration — and ch2/ch3/ch5, which the app never deflects in any capture we
hold, so their meaning is untested (shooter spin-up/fire is a GUESS).
**New in §1.9, still a LEAD:** reading the `3f/09` blob as the *encoder's* parameter table —
`1004 = 1200` is exactly the macroblock count of one of the three steady-state slices, so it plausibly
sets slices-per-frame, and `1009`/`1010` plausibly bracket the rate-control range. The arithmetic is
VERIFIED (re-parsed to the byte, and 3600/3 = 1200 against the measured `first_mb_in_slice` stride);
the *meaning* is untested, because `tools/stream_res_probe.py` has never run live — the robot has been
unreachable since it was written. What is settled around it: the app's session never sends `3f/d2`
(§8), so the 10607 picture cannot be asked for through that command; and the SPS parser that will read
the answer is validated 6/6 against public conformance streams by `--sps-golden`, which also caught two
real parser bugs (High-family-only SPS fields, `scaling_list` repeat case).
**Settled statically in §1.4.5:** the encoder is a **Hantro H1** reached through `libduml_hal.so`
(`coding_ctrl.sliceSize` in macroblocks, `intraArea`/`intraSliceMap` = the rolling refresh of §1.4.2),
and the process that drives it is **`bin/dji_camera`**, which takes **`-r width*height`** on its command
line and is started by init with *no* arguments. So picture size is an on-device setting, not a wire
setting — the wire reaches slice size and rate control only. That reframes the probe: it can test
`1004`/`1009`/`1010`, and it must not be expected to change the resolution.
