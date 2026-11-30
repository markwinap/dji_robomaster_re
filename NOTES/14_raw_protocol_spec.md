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
| 40927 | UDP broadcast | robot advertises its **SN as a plain string** (STA-mode discovery) | INFERENCE/VERIFIED-on-sim |
| 45678 | UDP broadcast | encrypted `STAConnInfo` blob: header `u16 sof == 0x5a5b` big-endian + app id, then encrypted body | body format not cracked; blob structure VERIFIED-on-sim |
| 39393 | UDP | the robot's *own* bind port for the two broadcasts above | VERIFIED (sim) |
| **40921** | TCP (default) | H.264 video stream, direction R→C | INFERENCE on hardware; VERIFIED on sim |
| **40922** | TCP | audio stream (48 kHz mono s16), R→C | INFERENCE; sim never opens it |
| 21 | TCP | FTP — upload custom audio before `3f/b3` playback | VERIFIED (robot runs busybox `ftpd -w /ftp`) |
| 20212 | TCP | **Closed — never a robot port.** `connect()` sweep shows it closed, no `dji.json` route item mentions it, no binary contains the literal; the earlier `README.md` row was unfounded and has been removed | `16_route_table.md` §16.2, §16.4 |
| **10607** | UDP | the **RoboMaster app's own** DUML door: `vtair_service.mb_route_table.vt_sdr_mdl.31/32`, `iwlan0`, `server: true`, `protocol: sw_v2_proto`, `priority: HIGHEST`, `status: 1`. Owned by `dji_sw_uav`. **Not** crypto-gated — the app's own traffic here is *plaintext* DUML v2 inside the `sw_v2_proto` wrapper (§1.3), CRC-verified on 1817/1817 live frames. Well-formed frames from a third-party client are received but never answered, so the gate is **session/channel registration**, not the SAAK ladder | VERIFIED listening + codec; registration step still missing |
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

**DUML v2 frame** — note this is *not* the §2 v1 codec; the header is 10 bytes, not 11:

```
u8   0x55            sync
u8   len             whole frame, sync + length byte + CRC included
u8   0x04            protocol version
u8   flags           0x20 phone->robot, 0x89 robot->phone (observed)
u8   from            sender host id  (0x02 = mobile, 0x01 = air/robot, 0x09 = dji_hdvt_uav)
u8   to              destination host id
u16  seq             per-direction counter
u8   cmd_set
u8   cmd_id
...  payload (len - 10)
u16  crc             little-endian
```

`crc` = reflected CRC-16/CCITT (poly `0x1021`, reflected `0x8408`), **init `0x3692`**,
xorout `0x0000`, over `frame[0 : len-2]`. The seed is not a guess: `dji_hdvt_uav` calls
`duss_util_crc16_append(buf, len, 0x3692)`.

**What the app actually sends here** — plaintext, readable, no session key anywhere:

| from | cmd_set/cmd_id | count | rides | note |
|---|---|---|---|---|
| app `0x02` -> `0x09` | `00/01` | 1807 | type-4 | device version poll, ~1 Hz - doubles as the session keepalive |
| app `0x02` -> `0x09` | `00/3f` | 81 | type-5 | buffer setup |
| app `0x02` -> `0x09` | `40/3f` | 28 | type-5 | buffer config; payload leads with a buffer id (`0x77`, `0xb3`, `0xa3`) |
| app `0x02` -> `0x28`/`0x01`/`0x03`/`0x07`/`0xa9`/`0xf1` | `40/00`, `40/02`, `40/07`, `40/0a`, `40/3f` | 24 | type-5 | per-module config |
| robot `0x09` -> app | `00/02` | - | type-1 | device version, pushed ~3 Hz |
| robot `0x09` -> app | `40/48` | - | type-1 | telemetry (attitude/position), ~10 Hz |
| robot `0x09`/`0xa9`/`0x28` -> app | `00/3f` | 315 | type-1 | buffer name - body carries ASCII `"0000000000000000000000000000"` and `"ABCDEFGHIJ0123456789"` |
| robot `0x07` -> app | `00/07` | 39 | type-1 | |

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

---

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
| 12 | gimbal_pos | `0x00020009f79b3c97` | 9 | `i16×4` yaw_ground pitch_ground yaw pitch — all 0.1°; then `u8` flags = `(return_center << 2) \| option_mode` |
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

---

## 9. Response and error conventions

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
the app's own encrypted side channel and never appears in a third-party session (§1.4.4).
