# Plan / next steps

Ordered by expected value. Items 1–3 are the decryption critical path.

> **Status update (later sessions):** items 1–3 are closed. §1 is moot — the
> `dji_verify` decompile shows module `.pro.fw.sig` files never reach
> `dji_verify` (`11_offline_harness_overnight.md` §10); §2 shipped and Route A
> ran and was falsified (§6 there); §3 needs the MCU-side codebook, out of
> reach (JTAG fused). The OTP-ladder route (§8 there) was also falsified.
> What remains open here: §5–§6 items and the §7 git wrap-up.

---

## 0. Housekeeping status

* [x] `README.md` now states the **ECB** finding (the old "CTR family, no
      repeated blocks" claim came from a mis-aligned scan, see
      [`05_dead_ends.md`](05_dead_ends.md) §1) and carries the third, decisive
      fingerprint (consecutive identical blocks) - see
      [`07_cipher_mode.md`](07_cipher_mode.md).
* [x] `0805` plaintext-tar and `0902` plaintext-ARM findings are in
      `README.md` §"Encryption classification".
* [x] `README.md` §"Workspace contents" points at `NOTES/` and lists the
      on-device tooling (`robot/`, `tools/rmsh`, `rmtools_*.sh|py`).
* [x] Device inventory written up: [`06_devices.md`](06_devices.md) plus a
      "Connected devices and modules" section in `README.md`.
* [x] Push workflow: `git push rm main` deploys to `/data/robotdev` on the
      robot (bare repo + `post-receive` hook, Alpine git/rsync under
      `/data/rmtools`).
* [x] `/system.md5` digest **resolved**: it is **CRC-32** (poly `0xEDB88320`,
      init 0, final complement, `%08x`), not MD5 — the manifest now **fully
      reconciles** with the stock OTA (623 direct matches + 73 symlink aliases +
      1 placeholder = 697/697, 0 mismatches); tool `tools/system_crc.py`. See
      [`08_ota_0801.md`](08_ota_0801.md) §5/§6.
* [x] `0801` container characterised: an **unencrypted** `IM*H`-wrapped,
      jar-signed OTA ZIP (749 entries) — same bytes as `firmware_dump/ota.zip`
      + 5 pad bytes. Tool `tools/extract_0801.py`.
* [x] Key-name split found: MCU images carry `PRAKPUEK` @0x28, boot images
      (`normal.img`, `recovery.img`) carry **`PRAKIAEK`** — two different keys.
* [x] DUML CRC tables cross-checked against DJI's own `duml_crc.py` shipped in
      the OTA: **byte-identical, 256/256 entries** for both CRC8 and CRC16.
* [x] eFuse/OTP tooling documented (`/system/bin/efuse` = `/dev/mem` mmap of
      the `0xe007c000` window, 128 B / 32 words, word 28 = SE/JTAG/OTP-lock
      flags; `dji_chkotp` = OTP CRC check; `efuse_step1.sh` provisioning).

### Open decisions / next actions

* [ ] **Ask the user before enabling telemetry pushes.** `SET_PUSH_PARAM`
      (0x02) / `START_PUSH_PARAM` (0x04) on cmdset 0 is a state change; without
      it the FC pushes nothing, so ESC/gimbal/armor sensor streams stay
      invisible (passive listen = 0 frames, verified).
      **Better first move (§0.7):** read the robot's own `blackbox` log corpus —
      it may already contain that traffic with no state change at all.
* [ ] Pull `/blackbox/dji_mb_ctrl` + `/blackbox/dji_hdvt_uav` and run the
      official `dji_mb_parser` on them (§0.7, see `09_blackbox_logs.md`).
* [ ] Use `dji_mb_ctrl` (official on-device DUML sender, now in `tools/sec/`)
      for read-only requests instead of hand-rolled `sendto()`.
* [ ] ESC `1201-1203` are physically present but silent to
      `GET_DEVICE_VERSION` (only ESC 0 answers). Find the per-ESC query the SDK
      uses (`rm_module.py` / `duml_cmdset.py`) if we want all four.
* [ ] `tools/rm_push.sh` rsync path variant
      (`--rsync-path=/data/rmtools/shim/rsync`) as a second push method.
* [ ] Git history squash into one fresh commit authored by `markwinap`
      (pending user instruction on when).
* [ ] `ota_0801/` (working extraction dir) is **git-ignored** — the tracked
      copies live in `tools/ota_scripts/` and `tools/sec/`, and the whole tree
      is re-extractable with `tools/extract_0801.py --extract ota_0801`.

---

## 0.5 New critical-path item: known-plaintext against `PRAKIAEK`  ← highest value

`normal.img` / `recovery.img` are encrypted under the `PRAKIAEK` key, but their
**plaintext is already known**: the outer header names the sections and load
addresses (`LRFS` ramdisk @ payload `0x34d120`, size `0x5e9be`, load
`0x07400000`), and the *decrypted* ramdisk is what we pulled live from the
running device (`tools/init.rc`, `tools/system.md5`, `tools/system_check`,
`tools/dji_verify`). That is a ~380 KB known-plaintext pair.

Steps:

1. **Get the exact plaintext from RAM instead of reconstructing it.** The header gives the
   load addresses, and `/dev/mem` is readable (the `efuse` binary mmaps it):
   `KERN` @ `0x06400000+0x8000` size `0x2f44a8`, `LRFS` @ `0x07400000` size `0x5e9be`.
   `dd if=/dev/mem …` at those addresses gives byte-exact plaintext, and the matching
   ciphertext is at payload offset `0x34d120` inside `normal.img`/`recovery.img`.
   (Fallback: the live ramdisk files `tools/init.rc`, `tools/system.md5`,
   `tools/system_check`, `tools/dji_verify` are the same content but not raw-aligned.)
2. Run `tools/mode_test.py` on `normal.img`/`recovery.img` — if the same
   codebook-ECB fingerprint appears, the two families share the construction.
3. If ECB: recover the codebook mapping for the known blocks, then test whether
   the *derivation* is shared with `PUEK` (both go through `dji_verify`/keymgr,
   and `dji_derivekey` accepts a parent key as `-p file` / `-P hexstring`, i.e.
   offline derivation is supported by design).
4. Also read the efuse area on-device (`efuse -r -f /tmp/efuse_all.bin`,
   `efuse -r -s 20 -l 92 -f /tmp/otp_92.bin`, `efuse -r -s 112 -l 4`) — the
   panic partition is all-zero on this unit, so the OTP only exists in the SoC
   window. `dji_chkotp` will tell us its CRC layout.
5. Capture `/proc/cmdline` in full and check for the **`daak=`** token that
   `secure_debug.sh` parses (never captured yet).

---

## 0.6 New lead: 89 `/system` files are outside the integrity check

`system_check` iterates the manifest, so unlisted files are never digested. **89 of the 712
`system/**` files in the stock OTA (50.1 MB) have no manifest entry** — including
`/system/firm/python_files.tar.gz` (21.5 MB, the tarball `dji_sys` extracts into
`/data/python_files`, the interpreter `init.rc` starts), `system/bin/dji_vision`,
`libcrypto.so`, `libssl.so`, `libx509ac.so`, `system/etc/config.xml`,
`install-recovery.sh` and 9 of the 13 `system/lib/modules/*.ko`.

*Documented as a finding only* — patching any of them needs a rw `/system` remount and is a
write to the verified partition; the `/data`-side sitecustomize hook stays the chosen
persistence mechanism. Full list: `NOTES/08_ota_0801.md` §6.

---

## 0.7 New lead: the `blackbox` corpus = passive DUML capture (no state change)

The FC only answers requests, so our passive listen saw 0 frames. But the robot writes its
own transport/message records to the **`blackbox` partition** (1.8 GB, `by-name/blackbox`,
mounted `/blackbox`, rolling 20 × 10–30 MB per channel), and DJI ships the analyzer:
`dji_mb_parser` (now in `tools/sec/`). The message-bus controller's own log dir is
**`/blackbox/dji_mb_ctrl`** (`output_port` 8911), the FC-link daemon's is
`/blackbox/dji_hdvt_uav` (8910).

`dji_mb_parser`'s `.rodata` hands us the record vocabulary for free: 11 channel types
(`Local/IP/WL/UART/I2C/SPI/CAM/ADB/HPI/USB/IAP2`), record kinds
(`Logic/NAL/Output/Input/Callback/Filtered/Forward`), ids as `0x%X.%X` (**id.type**) and
message ids as `0x%02X.%-2X` (**cmdset.cmd**), µs start→end stamps, and per-host
`msg / Hz / bytes / bps` summaries. Full details + capture recipe:
[`09_blackbox_logs.md`](09_blackbox_logs.md).

Also new: **`dji_mb_ctrl`** is an official DUML *sender* (`-s cmd_set -c cmd_id -t target_idx
-g target_type -q seq_id -a attrib`, `-i` interactive menu, `-b batchfile`, synchronous
`duss_event_send_sync()` with the reply printed) — a supported way to probe addressing
through the real stack. Read-only commands only, same discipline as `tools/duml_codec.py`.

---

## 0.8 Goal: camera over WiFi, nothing installed on the robot  ← DONE, working end to end

**And it grew: the same session drives the robot.** `00/01` is the app's stick frame, the mask
gate and the channel map are hardware-VERIFIED, and both downstream ports
(`robomaster_web`, `robomaster_3ds`) ship the codec — see §8 and
[`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) §1.9.

**The door is open and needs no key.** UDP 10607 carries **plaintext Annex-B H.264 at
1280×720**, 25 fps, 1.0–2.0 Mbit/s depending on how fast we ack, next to the keyless
control/telemetry DUML. A keyless `--manage` handshake is the whole requirement. Evidence,
framing and the arm sequence:
[`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) §1.4. An earlier "the media payload is
encrypted" conclusion in these notes was **wrong** — it came from `snaplen 512` captures plus
a parser that discarded truncated packets, which threw away 16 613 of 20 779 bulk packets.

**Answer: a bare manage is enough, and the camera path is fully working.** Four 20 s runs
against the robot on the LAN with no DJI app connected, captured at socket length with the
tool's own `--pcap` (0 of 3 926 packets truncated). Full evidence in
[`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) §1.4.1–§1.4.4.

| run | type-2 pkts | video | decoded | kbit/s |
|---|---|---|---|---|
| `--manage --keepalive 1` | 1 928 | 2 514 296 B | 566 frames | 1 006 |
| `--manage --media --keepalive 1` | 99 | 126 193 B | 0 (no SPS/PPS) | 46 |
| `--manage` (no acks) | 99 | 119 278 B | 0 (no SPS/PPS) | 253 (3.8 s burst) |
| `--manage --keepalive 0.1` | 3 771 | 5 019 341 B | 566 frames | 2 007 |

Steps, now closed:

* [x] **Recapture with full snaplen.** Solved better than `tcpdump -s 0`: `--pcap` writes every
      datagram from the socket itself, so there is no snaplen to get wrong. Confirmed 0
      truncated packets, and the recorded Annex-B decodes end to end.
* [x] **Bare manage vs `--media`.** Bare manage streams decodable 720p. `--media` is not a
      media arm at all — it moves the whole session to link `0x71ec`, which the robot serves
      the same way; the earlier "the `--media` arm is ignored" reading was wrong. `0x71ec` in
      `hs.pcap` was the app's *second* link, not a media channel.
* [x] **Decode and report.** 1280×720 yuv420p, 25 fps, H.264 **Main@L4.1**. Slice geometry is
      *not* constant: steady state is 3 slices of 1 200 MBs (`first_mb_in_slice` 0/1200/2400),
      and the 5 frames of each refresh carry 5 slices of 720 MBs (0/720/1440/2160/2880).
      **No IDR frames at all**: the GOP is a 45-frame (1.80 s) *rolling intra refresh* that
      walks one slice per frame to `slice_type=I`. The 13 SPS+PPS pairs per 20 s are a
      periodic parameter refresh every 45 frames, not IDR markers — which is why the 99-packet
      runs decode to 0 frames (they carry no SPS/PPS). All 566 decoded frames are distinct.
      Bitrate is rate-controlled by our ack rate, not fixed. Reproduce with
      `--analyze`, which needs no external decoder.
* [x] **Flow control, the thing that actually gates a third-party receiver.** The robot sends a
      **99-packet window** and then stops; the type-4 ack's **channel slot 0** must carry the
      last received type-2 `seq_field` (which advances by exactly 8 per packet). Beyond-credit
      slack is exactly 0 — strict stop-and-wait. Our ack rate is the throttle and the encoder
      adapts quality to it: 1 ack/s → 94 pkt/s → 1.0 Mbit/s at 4 442 B/frame; 10 ack/s →
      188 pkt/s → 2.0 Mbit/s at 8 868 B/frame, same 25 fps and same 566 frames.
* [x] **`00/3f` identified.** Four senders, not one: `0x09` (13 B and 21 B), `0x28` (50 B
      capability table), `0xa9` (60 B, carries `ABCDEFGHIJ0123456789`) — all four byte-for-byte
      static, so announcements, not telemetry. The `1d f8` family from `0x01` is the app's own
      encrypted side channel: 1 985 frames in the app capture, **zero in any of our sessions**.
      It is orthogonal to the camera path and a third party never needs it.
* [x] **Why third-party `3f` frames are silent on 10607.** Settled statically: the whole 10607
       service is `dji_sw_uav`, 8 real functions, **zero command handling** — it builds its route
       table from the same `dji.json` (`duss_mb_create_route_table`), joins the duss bus as a
       client, and only bridges bytes between 10607 and local UDP 10000–10003. The socket itself
       is created on demand by `SW_Pro_Uav_Entry_Start(entry, 0x296f, 1, 1)` after a `01` byte on
       local UDP 10000, which is why `dji.network_service 0` kills 10607 and SSH together. So a
       `3f` frame is *routed*, not rejected — and our probes aimed at `0x09` (`dji_hdvt_uav`),
       while actuation receivers are chassis `0x21` / gimbal `0xb0` / gun `0x51`. Also found:
       hdvt's own control modules (`stickCtrl`/`gimbalCtrl`/`chassisCtrl`/`gunCtrl`) and its
       11-byte SBUS-style stick frame (`FUN_0001fb74`). Details in
       [`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) §1.5–§1.6.
* [x] **Capture the official app *driving* the robot on 10607 — the one missing artifact.**
        **Found.** The third attempt passed the motion gate (`drive3.pcap`, 40 000 packets,
        271.3 s, 236/262 samples above the floor) and the actuation frame was in it all along: it
        **is** the SPECIAL-set stick frame — `SPECIAL/RM_CONTROL`, `cmd_set 0x01` + `cmd_id 0x04` —
        whose idle payload is just the all-centre stick set. Layout, channel pairs, travel and the
        byte-0 engaged-stick mask are decoded, and the codec round-trips **6131/6131** captured
        frames byte-for-byte. The §1.7 reading of this frame as a keepalive is retracted. Full
        write-up: `14_raw_protocol_spec.md` §1.9.
* [x] **Confirm the mask gates actuation, and pin the axis mapping.** **Driven, and it moves.**
        Re-running `--stick-demo` with the mask derived from the offsets made the robot roll and the
        gimbal swing. Six forced-mask runs, each judged by telemetry spread rather than by eyes,
        show the mask **selects which channel group hdvt reads**: ch1 with mask 0 is dead
        (translation spread 0.000-0.020), ch1 with mask 2 is dead, ch6 with mask 1 is dead, and a
        constant mask 3 drives every channel. **The connect-time `40/*` burst is not required** — it
        only subscribes telemetry, which is why an earlier burst-less run
        looked flat. Map, at ±660: **ch1 forward, ch0 strafe-left, ch6 yaw-clockwise, ch4
        gimbal-up**, cross-checked against telemetry position offsets 26 (ch0) and 30 (ch1) and
        against ch4 leaving the whole body telemetry flat. Write-up and the gate table:
        `14_raw_protocol_spec.md` §1.9.
 * [x] **Stop inferring the command set — extract it from the APK and fix the v2 header.** **Done
        2026-12-01.** Two things came out of the official RoboMaster app (`android_apk/`, protocol
        layer is `lib/arm64-v8a/libunitybridge.so`, not `classes.dex`/`libil2cpp.so`) plus the
        on-robot SDK sources in `dji_sdk_src/robomaster/`:

        1. **The v2 frame header is 11 bytes, not 10.** Byte 2 is the high bits of a **total** frame
           length with bit 2 always set (not a protocol version), byte 3 is a **crc8** over bytes
           0..2 (init `0x77`, reflected poly `0x8C`) and not a flags field, and bytes 8/9/10 are
           `cmd_type` / `cmd_set` / `cmd_id`. Proof: the SDK's own builder
           (`dji_sdk_src/robomaster/duss_event_msg.py:106-113`), `DjiProtocolEncoder::GetFullCmdId
           @ 0x541acc` (`cmd_id[15:0] | cmd_set[23:16] | cmd_type[31:30]`), and **4199/4199 frames**
           of a real app session checking out under `tools/pcap_cmds.py`.
        2. **Every `TT/SS` label in these notes was (cmd_type, cmd_set)** — the cmd_id was being
           counted as payload byte 0. So the actuation frame is `SPECIAL/RM_CONTROL` (`01/04`), the
           telemetry is `VIRTUAL_BUS/DATA_ANALYSIS` (`48/08`), the keep-alive is `RM/SPECIAL_CONTROL`
           (`3f/04`), and the stick payload is **11 bytes**: mask bits 0-1, channels at `8+11k`,
           **bit 85 = fire**. The old "constant bit 2" and "bit 93 valid flag" were the cmd_id byte
           `0x04` read as payload.
        3. **Nothing on the wire changed**, so every live result stands: the old codec emitted
           byte-identical frames, and its hardcoded `flags 0x20` happened to be `crc8(55 18 04)` —
           copied from a capture rather than computed. The robot does not appear to validate that
           crc8; the encoder now computes it anyway.
        4. **Firing rides the stick payload.** Bit 85 is set in 155 of 2 322 app stick frames, in 9
           contiguous runs, against **16** robot-pushed `RM/SHOOT_EVENT` (`3f/50`) in the same window, and the
           app sends **zero** `RM/SHOOT_CMD`. 141 of the 155 are on mask 2 (right thumb) and 101 are
           fully centred. Negative control `app_drive.pcap`: 323 frames, 0 bit-85, 0 `SHOOT_EVENT`.

        Tooling: `tools/pcap_cmds.py` names every command in a capture (`--list-cmds` dumps the whole
        SDK table — **748 named `(set, id)` pairs**, attributed by the SDK's own `""" … """` blocks
        rather than by name prefix alone, see §1.3 — `--grep`, `--frames`, `--dump`) and
        `tools/arm64_lib.py` does ELF64 symbol/string/xref/disasm work without readelf. Both
        downstream ports are converted and re-pinned: the TypeScript core and the C port now carry
        `cmd_type`, the crc8 and the 11-byte payload, with
        new golden fixtures of **54 real captured frames** (`packages/core/test/fixtures/v2-golden.txt`
        and `robomaster_3ds/tests/v2_golden.txt`) that must decode and re-encode byte-exactly. The
        stick and VIRTUAL_BUS frames we now emit are identical to the app's, crc8 included.
* [x] **Put `sw_v2` control in the gateway so control + telemetry + video all ride 10607.**
        **Done 2026-12-01** (`robomaster_web` 61f2db1). The DUML v2 codec and the stick codec now
        live in core (`packages/core/src/swv2.ts`: `stickPack`/`stickUnpack`/`stickMaskOf`/
        `sticksFromVector`, `SwV2Session.stickPacket()`), and `SwV2Link` (renamed from
        `SwV2MediaLink`) streams `01/04` at 50 Hz driving / 11 Hz at rest, mask 3, with an explicit
        at-rest frame on `stop()`. `drive` and `gimbal_speed` are routed **per command**: SDK
        `3f/21`/`04/0c` when that session is up, the app's stick frame when it is not, and `stop`
        clears both. Gimbal yaw is dropped on the stick path — there is no channel for it. One
        session, three jobs: a stick frame is a type-4 packet, so it is also the flow-control ack
        and 50 Hz of it never stalls the video window (the flip side is that driving raises the
        encoder's rate, since the ack rate is the throttle). Pinned by 64 golden vectors generated
        from `tools/sw_v2_client.py` (`packages/core/test/gen_golden_stick.py`) and by an e2e test
        where the SDK session never comes up and the portal's `drive` still lands on 10607. The
        same codec is ported to C in `robomaster_3ds` (`src/swv2.{h,c}`), pinned by the same
        vectors, with 10607 as its default path.
        **Still open: stick travel → speed is unmeasured.** The gateway's scale is full authority
        (±660 = 3.5 m/s / 600 deg/s), configurable with `--swv2-stick-scale[-z]`, and the live
        calibration drive (`npm run live:stick -- <robot ip>`, phases announced with a bell,
        travel held to 0.25) has now been **run and the robot drives** — but that run prints no
        telemetry spreads, so the gain numbers still need a `--stick-calib` pass to read them.
* [x] **Root-cause the "no actuation today" regression** — **closed: it was the WiFi link, not the
        protocol.** A gateway drive and the previously-verified `--stick` command both left the robot
        still, with the failed gateway capture already proven byte-perfect. Re-running the *same*
        command minutes later drove immediately (translation spread 0.15/0.60, rotation 0.80) — at
        the failing moment the robot answered **0 of 4** pings, later 4 of 4 at 20–36 ms. Three
        hypotheses died in the process: the connect-time `40/*` burst is **not** a control-enable
        (drives with it deliberately withheld, `t_noburst.pcap`), the stick payload has **no** enable
        bit at all (byte 0 is exactly the mask, bits 2-7 and 86-87 zero in all 2 322 app frames —
        the "bit 93" of an earlier reading was the cmd_id byte read as payload), and AP-vs-STA is
        **not** one (every verified run was already STA). Also new from a fresh app capture: the app
        drives at **34 Hz** with **mask 1/2**, **ch2/ch3/ch5 are never used**, and firing rides
        **bit 85** of the stick payload. Full
        write-up in `14_raw_protocol_spec.md` §1.9; the operational rule is **ping the robot before
        blaming the protocol**, since the 99-packet window makes a lossy link look like a refusal.
* [x] **The live actuation matrix on 10607** — **run, and it falsifies the routing
       hypothesis.** `tools/sw_v2_client.py --manage --send 3f/d1 --payload 01 --dst D` for
       `D` = `0x09`, `0x21`, `0xb0`, `0x04`, `0x28`, `0x01`, on type-4 and type-5: **no reply at
       any destination**, and telemetry keeps flowing either way. So the `3f` SDK cmdset is
       simply not reachable through the 10607 bridge — consistent with §1.5 (`dji_sw_uav` only
       bridges to local UDP 10000–10003, and `duss_mb_create_route_table` has no `3f` route for
       that path) and with §1.6 (the app drives hdvt's `stickCtrl`/`gimbalCtrl`/`chassisCtrl`,
       not the SDK cmdset). Do not spend more probes on `3f` over 10607.
* [x] **Reaching the app's stick handler statically** — **closed as a dead end, do not retry.**
       With the Ghidra `+0x10000` address base fixed (`tools/elf_table_at.py --sym` resolves real
       addresses now), all 1453 `SHT_REL` relocations and a full `.text` disassembly in both ARM
       and Thumb were searched for `0xfb74`: **no relocation addend, no `bl`, no literal-pool
       word**. The handler is installed by a runtime-built table, so emulating the registration
       costs more than the capture costs. See `14_raw_protocol_spec.md` §1.6.
* [x] **Decide whether `robomaster_web` grows a `sw_v2` transport.** **It did, and on current
      firmware it is the only wireless camera path** — `packages/gateway/src/swv2.ts`
      (`SwV2Link`), with exactly the three things listed here: manage handshake, type-4 stream
      acks with slot 0 = last `seq_field`, and an Annex-B sink that waits for SPS/PPS and never
      for an IDR (this stream has no IDR, so the gateway supplies a seed). Control came after
      that, in the item above.
* [x] **Run the drift probe on hardware** (`robomaster_web`: `npm run drift -- --serial auto
      --seconds 30 --work-mode-off`) — **done 2026-11-30: the FC's `3f/21` loop does NOT chase
      its drifting yaw (wheels idle while the reading slides −1.36°/s in SDK work mode, steady
      in fpv mode). The no-input rotation is client-side. Details + new gotchas (rows 39/40):
      [`17_drift_twitch_fix_plan.md`](17_drift_twitch_fix_plan.md) §6.**

---

## 1. Try `dji_verify -H <param key>` offline  ← highest value, untested

`README.md` records that `dji_verify` accepts **`-H <64-hex>`** = a
pre-supplied param master key, bypassing the OTP read. And `dji_verify`'s init
computes that master key as:

```
param_master_key = SHA256( the 524-byte OTP read from phys 0xe007c000 )
```

We already have that exact 524-byte dump in `/tmp/otp_524.bin`, so:

```
SHA256(/tmp/otp_524.bin) = 0671fd41a5daa677c277e5e16fac20d2bfe5d708c26b874c82da998bdc71e8c0
```

**Action:** once the robot is back on USB ADB (it was unplugged at the time of
writing), run on-device:

```sh
adb push module_firmware/00.06.0521/xw607_0400_v00.02.20.65_20200331_hw01.pro.fw.sig /data/local/tmp/
adb shell 'export HOME=/data; /system/bin/dji_verify \
   -H 0671fd41a5daa677c277e5e16fac20d2bfe5d708c26b874c82da998bdc71e8c0 \
   -n 0400 -o /data/local/tmp/out.bin \
   /data/local/tmp/xw607_0400_v00.02.20.65_20200331_hw01.pro.fw.sig'
```

Then check `out.bin` entropy. If it drops to ~6–7 and ARM vectors appear, the
body key is reachable and we can extract the PUEK + per-image scramble key
directly. Also try without `-H` (native OTP path) and with `-d <file>`.

Note: earlier runs of `dji_verify` produced entropy-8.0 output, i.e. it did not
decrypt — but those runs may have failed the key setup silently. Check stderr
and the `failed to get enc key: 0x%08x` / `failed to set scramble key` strings.

---

## 2. Fix `tools/waes_emu.py` ELF loading

`libdji_sec.so` has scrambled `e_phnum` / `e_shnum`. Real values:

```
phnum = 8     shnum = 24     shoff = 0x14168     (header lies: e_shnum = 40)
.shstrtab: off 0x14084, size 0xe3
```

The `So.__init__` recovery loop (search for the record with
`sh_type==3, sh_flags==0, sh_offset==e_shoff, sh_size==n*40`) still yields
`size=0x0`. Fix it and confirm:

```
.text  size=0x4a7c
.data  addr=0xb000  off=0xa000  size=0xa008
.bss   addr=0x15008 size=0x14d8
```

Then call `WAES_encrypt_paek(in=r0, out=r1, table=r2)` with `r2 = 0xb00a`
(the thunk `ldr r2,[pc,#4]; add r2,pc; b.w WAES_encrypt_real` resolves the
table to vaddr `0xb00a`, file offset `0xa00a`).

Test vectors to try, in order:

1. input `00…00` (16 B) — sanity, and check the output is stable/deterministic;
2. each outer-header `0x30:0x40` 16-byte blob (26 files);
3. each inner-header `+0x17` blob prefix.

Feed every result back as an AES-128-ECB key and test against the known
repeated blocks:

```
0400 v00.02.20.65  e3fdf364ab24b90318e37eed570c6554   (×276, stride 0x100)
0306               f1ca709be2cd5eb30a8dc3f9d6c318a5   (×28)
```

A hit = decrypting that block yields `00*16` / `ff*16` (or an ARM-vector-ish
block).

Environment: `unicorn 2.1.4` + `capstone 5.0.7` + `pycryptodome` in
`/tmp/csvenv/bin/python`. Unicorn 2.x uses `UC_ARM_REG_*`, not `UC_REG_*`.
`libdji_sec.so` is Thumb-2 — disassemble `0x5e44` / `0x41d4` with
`CS_MODE_THUMB`.

---

## 3. Fallback: pull the round keys out of the whitebox tables

If the obfuscated dispatch in `WAES_encrypt_real` can't be emulated, extract
the tables from `.data` (`0xa00a`, ~40 KB, entropy 7.94) and recover the
AES-128 round keys directly. Check for standard T-tables first:

```
T0[x] = S[x^rk0[0]]·02 | S[x^rk0[1]] | S[x^rk0[2]] | S[x^rk0[3]]
```

`README.md` describes them as "160 aligned 256-byte T-tables, affine-masked
S-boxes" — so expect affine masking; unmasking needs the known
`WAES_encrypt_paek` I/O pairs from step 2.

---

## 4. ECB known-plaintext shortcut (cheap, try in parallel)

Because the mode is ECB, a single known 16-byte plaintext/ciphertext pair does
**not** give the key — but it does let us *recognise* structure. Two cheap wins:

* [ ] Build a **block-frequency decoder**: assume the most common ciphertext
      block in an STM32 image = `00*16` or `ff*16` (erased flash / BSS). Then
      every occurrence of that block is a known plaintext block. Combined with
      the 0400 `256-byte region repeated 276×` pattern, this may reveal the
      image layout without the key.
* [ ] Use the **identical bodies** as an oracle: `2401..2406` bodies are
      byte-identical, and `1200..1203` bodies differ by ~nothing. So one
      plaintext recovery solves 6 images.
* [ ] Cross-check whether the ESC/armor/chassis/gimbal families share a key by
      testing whether a candidate key that works for one family also produces
      plausible blocks for another.

---

## 5. `dji_derivekey` (currently blocked)

`dji_derivekey -d <id>` always demands a `-c` check key and returns
`invalid input key` for every candidate tried so far (header `0x30` 16 B and
32 B, zeros, PUEK-hex via `-P`). `-k PUEK -s/-H … -x` returns
`ERROR: must input check key for device`.

Disassembly is at `/tmp/dk_xref.asm` (2763 lines). Next idea: trace what
`-c` is checked *against* — if it is compared to a value derived from the
param store, we can satisfy it from the OTP dump instead of guessing.

---

## 6. Remaining lower-priority RE

* [ ] Verify the RSA-2048 signature: modulus candidates at `0x5b12`, `0x5d1e`,
      `0x5f2a` (524-byte stride), exponent `01 00 01` at `0x5c12`.
* [ ] Capture live upgrade / module-flash traffic
      (`dji_sys`: `FW transfering fw_size:%d`, `fw_flash_program`).
* [ ] Re-attempt a wider OTP read. All attempts beyond the original 524 bytes
      failed (`OverflowError`, `Errno 22`, "offset must be positive", libc
      `mmap` → `MAP_FAILED`). Try `dd` of `/dev/mem` with `bs=1 skip=…`, or a
      second mmap at `0xe007c000+0x800` with `PROT_READ` only.
* [ ] Enumerate the param store records (`param_get`/`param_set` layout) to
      read PUEK/UPEK directly instead of via OTP.
* [ ] `0902` v01 and `1100`: figure out their non-standard inner headers.

---

## 7. Git wrap-up — done

`user.name markwinap` / `user.email markwinap@gmail.com` are set globally and the
repo is pushed to `github.com/markwinap/dji_robomaster_re` (`main`).

---

## 8. Control-path priorities (post route-table analysis)

The crypto critical path (§0.5–§5) is separate from the *control* path.  Since
[`16_route_table.md`](16_route_table.md) closed the "why a bridge" question, the
remaining control-path work, in value order:

**The access question is settled** (2026-12-01): UDP 10607 carries the DJI app's own
`00/01` stick frame, keyless and on stock firmware, and it moves the robot — camera,
telemetry and actuation off one session (§0.8, `14_raw_protocol_spec.md` §1.9). What is
left below is calibration, channel coverage and ports, not getting a door open.

* [x] **USB CDC probe on `/dev/ttyGS0`** — **done, and it works.** A Mac on the S1's
      chassis USB port enumerates CDC-ACM and gets a plain, unauthenticated DUML pipe
      to the bus: LED and gimbal commands ACK and physically actuate, telemetry
      streams at the requested rate, all on stock firmware with nothing installed on
      the robot.  `tools/probe_usb_cdc.py` (`scan`/`watch`/`talkers`/`probe`/`telem`/
      `move`/`cmd`/`raw`).  Two corrections to the plan as written: the host slot on
      this channel is **1000** (packid `0x0a`), not 906, and `3f/d4` is a
      network-transport step that does not apply — the sequence is `3f/d1` → `3f/19`
      → `48/01` → `3f/d5` → `48/04`/`48/03`.  Details in
      [`13_wire_driver_guide.md`](13_wire_driver_guide.md) §2.3.
* [ ] **ESP32-S3 USB-host CDC puck** — same channel, now known to work; the open
      questions are the S3's CDC host driver and a WiFi-loss failsafe (there is no
      watchdog on the wire protocol).
* [x] **Re-test UDP 10607 with plain `enc=0` frames** — **closed, and the answer is "the manage
      request is the door".** `probe_robot_surface.py`'s bare frame gets no reply because nothing
      has allocated peer state for our socket; the **manage request** (type & `0x7f` == 0, header
      `seq_field` 0, declared length == received length) is the only packet that does, and after it
      the robot answers `00/01`, `40/48`, `00/02` and streams video — all `enc=0`, no key. The
      codec is VERIFIED on 1 817 live frames and the app itself sends no encrypted traffic over
      WiFi (`14_raw_protocol_spec.md` §1.3, §1.7). No DJI-app-session experiment needed.
* [x] **Does actuation need something a reboot clears?** **Our own `01/04` frame drives the robot,
      keyless, and the enable is armed by an app session and sticky for the boot.** Same boot, same
      byte-perfect frame, minutes apart: with the app never connected the robot sat still (and the
      run was not a dead link -- manage was acked and `0x09` pushed 117 frames to us); after the app
      had connected and driven, the identical frame moved it 0.29 m on `ch1` and turned it 35 deg on
      `ch6`, and it still moved after the app was disconnected. `48/08` telemetry behaves the same
      way: zero pushes on the fresh boot, then 78 `gimbal_pos` at 9.9 Hz plus 8 motion pushes at
      1 Hz to our session without us ever sending `48/03`, still arriving after the disconnect. So
      the bisect that concluded "no connect replay is needed" stays **void**, and the replay question
      is now a narrow one: which single request in the app's connect sequence arms a robot-global
      enable that survives the app's own connection. `14_raw_protocol_spec.md` SS1.9 has the frames.
      **RESOLVED 2026-12-01.** A cold boot does clear it, and the frame is not in the connect
      sequence at all -- it is `40/3f/09` with a 236-byte parameter write, arriving ~30 s into the
      app's session, and replayed verbatim it is sufficient on its own: manage, `3f/09`, `48/01`+
      `48/03`+`48/04`, sticks, on four boots, with no app and no capture replay. The `3f/77` bisect
      was never needed. Telemetry is a **separate** robot-global state from the enable, also cleared
      by a reboot, which is why a client that sends only the enable drives a robot that reports
      nothing. `14_raw_protocol_spec.md` SS1.9. Two rules this
      produced: one client at a time (a second concurrent session of ours got `rx 0 / tx 411` and
      no manage reply -- a `rx 0` capture means we never got the slot, it says nothing about the
      frame), and `tools/find_robot.py` now defaults to pinging `.1` of the interface's network,
      because macOS printed nothing from `arp -a` even while the same host answered 6 of 6 pings.
* [x] **Measure stick travel → speed.** The channel map and the mask gate are VERIFIED, the *gain*
      is not: both downstream ports claim full authority (±660 = 3.5 m/s / 600 deg/s, the `3f/21`
      maxima) as a documented convention, not a calibration. That gap is now **measurable** — the
      `48/08` push carries `ns_vel` (ground velocity x/y, m/s) and `ns_pos` (m) at 1 Hz on 10607
      alone, no SDK link and no patched `dji.json` (`14_raw_protocol_spec.md` §1.10). So: drive at a
      fixed travel, read m/s. Both harnesses print it now: `tools/sw_v2_client.py --manage
      --stick-calib` prints per-field delta and spread for position and velocity, and
      `robomaster_web`'s `npm run live:stick` prints position delta and peak |v| per phase, so the
      measurement is one run away. Hold each phase **≥4 s**: at 1 Hz a 2 s phase is ~2 samples,
      and the tool warns under 3. Only the drivetrain gain is open, though: the 11-byte `48/08`
      push is `gimbal_pos` at 10 Hz (§1.10), so a gimbal pitch or yaw phase already has ~20 angle
      samples per 2 s and needs no extra instrumentation. Keep travel at 0.25 (±165): full ±660 crosses 2 m of clear
      floor in well under a second. Judge by position delta, not velocity peak — velocity keeps
      drifting after a stop. Feed
      the result back as the `--swv2-stick-scale[-z]` defaults and record the numbers in
      `14_raw_protocol_spec.md` §1.9.
      **DONE 2026-12-01, and the SDK numbers were not close.** Full ±660 travel = **0.65 m/s
      forward, 0.15 m/s strafe, 273 deg/s chassis yaw, 21 deg/s gimbal pitch** -- the `3f/21` maxima
      both ports were claiming are ~5x / 2.2x / 26x too big on this path. Strafe is not a scaled copy
      of forward (4x weaker at full travel, nothing at all at 25%), and yaw is non-linear (25% travel
      is already 132 deg/s), so a linear stick mapping under-commands mid-stick. Two method traps,
      both now written into SS1.10/SS1.11: the 62-byte `ns_pos`/`ns_vel` push is **condition-gated**
      and often absent, so translation was measured by tape and everything angular off the 10 Hz
      `gimbal_pos` push; and `yaw_ground` wraps at ±180, so a raw difference under-reports a spin
      by whole turns -- the first yaw rate taken here, 39.5 deg/s, was that artifact and is retracted.
      Both ports now carry the measured values as defaults (`--swv2-stick-scale*`, `STICK_FULL_*`).
* [ ] **Ping before you debug.** A dead-looking robot is usually a link, not a protocol: on
      2026-12-01 the *same* verified stick command was inert while the robot answered 0/4 pings and
      drove immediately once it answered 4/4 (mean 20–36 ms, ~7% loss even when healthy). The 99-
      packet window makes loss look like a refusal, and the flat `40/48` read is indistinguishable
      from a protocol "no". Cheap order of operations: ping → drive with the official app (is the
      robot refusing everyone?) → only then read frames. Optional next step if it recurs: capture
      `logcat` **during a working drive** so hdvt's `req add false` / `duss_event_send() error:
      -1001` spam can be marked benign once and ignored forever (currently INFERENCE).
* [ ] **Decode ch2, ch3, ch5.** The three channels the app holds centred in every capture we hold,
      including the driving one (`drive3.pcap`, and now `app_all.pcap`: **0 of 2322** app stick
      frames deflect them), so their meaning has never been exercised. Shooter spin-up is the
      obvious guess (**GUESS, untested**). Firing itself is no longer open — it is **bit 85 of the
      stick payload**, not a channel and not a separate frame (155 app frames in 9 runs against 16
      robot `RM/SHOOT_EVENT`; the app sends zero `RM/SHOOT_CMD`, and two AP-mode captures put the
      first bit-85 frame 0.08-0.09 s before the first event). Probe: drive with one channel
      deflected at a time under mask 3 and watch the `48/08` shooter fields plus whether the wheel
      spins. Both ports now carry drive, chassis yaw, gimbal pitch and the fire bit; nothing wires a
      channel to spin-up yet.
* [x] **Send bit 85 ourselves.** **VERIFIED 2026-12-01, causally, from our own frame.** Two boots,
      `--stick "<centred>" --stick-fire`: 18 `3f/50` `RM/SHOOT_EVENT` pushes with payload
      `0000803f0100`, first event 0.08 s after the first bit-85 frame, and the operator watched balls
      leave the launcher. The negative control holds in the same runs (no `--stick-fire`, no events).
      So the full actuator set reachable from our frames is translation, chassis yaw, gimbal pitch and
      firing — no session key, no app, no robot-side change. `14_raw_protocol_spec.md` §1.14.
* [ ] **Close the eight unnamed ids in `18_app_command_table.md`.** The census names 27 of the 35
      pairs the app uses; seven print `(unnamed)` because the SDK stops naming them (`02/e4`, `3f/03`,
      `3f/0e`, `3f/1f`, `3f/59`, `3f/5b`, `3f/77`, `07/3f`). Two are worth the effort: **`3f/0e`** is
      68 pushes at exactly 1 Hz with a **byte-identical** 20-byte payload
      (`0000964400009644320032000000000000000000`) — if that is a heartbeat, our client should send
      it and the "manage request is the only packet that allocates peer state" claim needs re-reading;
      and **`3f/03`** is 1 Hz with only bytes 4 and 8 varying (LE u16: 838–842 and 2000–2012), which
      smells like a battery/limit pair. Probe order: `pcap_cmds.py --grep <id>` to read every payload
      → `sw_v2_client.py --manage --send 3f.0e` and watch for a reply → `arm64_lib.py` xref on
      `libunitybridge.so`. The cross-set candidates the tool prints (`COMMON/COM_HEARTBEAT` for
      `3f/0e`) are **GUESS** until one of those confirms them — the SDK reuses ids across sets.
* [ ] **What happens when the DJI app and our client both stream `00/01`?** hdvt holds **one**
      stick state, so with two sources the last frame wins — but it is not known whether the mask
      limits which group a frame may overwrite or only which group hdvt reads. In particular, does
      our mask-0 idle frame clear the app's stick, or leave it live? This is a safety question, not
      a curiosity: it decides whether opening the official app mid-session can fight a gateway
      drive command. Probe: drive with the gateway, open the app's joystick, watch `40/48`
      translation spread and which client's axis wins, then swap.
* [x] **Drive the robot from the 3DS over 10607.** **Done 2026-12-01: operator drove it on the `STA`
      preset** (robot joined to the LAN, `192.168.1.172`). The C port (`robomaster_3ds`:
      `src/swv2.{h,c}`, `src/swlink.{h,c}`) builds, its host tests pass against the same golden
      vectors as the TypeScript codec, and it sends the whole verified recipe itself — manage,
      `3f/09`, the five `48/*` subscriptions, sticks — from `swlink_tick()` the moment its session
      comes up. Sub-test results: (c) and (d) came out, so the handheld's WiFi client and UDP stack
      hold the 50 Hz stick stream and the robot accepts a session from that MAC; (a) is implied,
      because nothing moves before `3f/09` lands; (b) has not been reported off the HUD. Still open
      on this path: firing from the handheld (bit 85 is verified from the reference client, never
      from the 3DS), and the aim-pad feel — the pad's full-travel radius and deadzone are chosen, not
      measured. Control work landed in the same pass: touch-screen turret aiming on a centre-neutral
      pad like the Android app's, every non-stick control remappable and saved as plain text on the
      SD card, and D-pad aim for handhelds with no C stick — without which the robot cannot be turned
      at all, since the stick frame has no gimbal-yaw channel of its own (§1.9).

* [x] **Actuation over STA, on a cold boot.** **VERIFIED 2026-12-01, operator watched it turn.** The
      robot restores STA mode by itself after a power cycle with no app and no cable (`192.168.1.172`,
      MAC `60:60:1f:cd:f8:d5`, SN advertised on 40927), and the whole recipe — manage, `3f/09`, the
      five `48/*` — gets acked over the LAN. One `ch6=+165` phase of 1.2 s turned it **+164.1 deg** at
      **+126 deg/s** sustained, matching the AP-mode figure, so the measured stick scale needs no
      per-mode correction. Two things that came out of the same runs and are now in §1.12: the frame
      `seq` field is **not** a boot-age indicator (cold boot started at 3250, warm run at 945), and a
      released yaw command wanders another **10-15 deg** over the next seconds — open-loop yaw has to
      lead that or brake against it.
* [ ] **Bisect the 236-byte `3f/09` parameter write.** The enable is one frame, but it is a
      parameter table, and which record carries the enable is still unknown — DJI's own SDK names the
      command `RM/GAME_STATE_SYNC`, which fits a gameplay-mode switch more than an actuation gate, so
      the honest reading is "this write opens the gate", not "key X does". Structure is now decoded
      (§1.9): three count-prefixed u32 lists — 13 `(id,value)`, 5 `(id,value)`, 5
      `(id,value,flag,ref)`. Candidates, cheapest first: **`1030=1`, `1032=1`, `1033=1`**, then
      `1002=1`; `1006` is absent from the first list, which is itself a hint that ids are optional.
      Two rules for the probe: each list's count prefix must be rewritten with the record, or the
      robot parses a corrupted table rather than a partial one; and list 3's fourth field **references
      a list-2 id** (`1101`→`1502`), so dropping a middle record breaks a survivor. Every trial needs
      a power cycle, because the state is boot-scoped. `tools/gen_arm_setup.py` regenerates both
      ports' tables from a capture, so a bisect result should land there, not in a hand-edit.
* [ ] **Is the `3f/09` blob robot-specific, and does it persist?** It was captured from this robot's
      own app session and is replayed verbatim, so nothing here proves it works against a different
      S1, and nothing proves the robot does not simply remember the write across a reboot — the
      "power cycle clears it" evidence is that our frames stop working, not that the flash is
      untouched. Probe with a second robot if one ever appears: replay our blob cold, and separately
      check whether an app-armed robot still drives after a reboot with no client sending anything.
* [ ] **`logcat` during a working drive.** Still INFERENCE that hdvt's `req add false` and
      `duss_event_send() error: -1001` spam is benign background noise; it has only ever been read
      from failing runs. One capture during a drive we know is moving turns it into a filter we can
      ignore forever, and it is the only way to see *why* the 62-byte motion push is condition-gated
      — the gate is currently inferred from its absence, never observed from the inside. The 3DS
      sessions are now the best candidates: they are the only drives running with no pcap capture and
      no adb beside them, so whatever hdvt logs there is what it logs for a clean, working client.
* [ ] **Blackbox ports as a bridge-free telemetry source** — TCP 8916
      (`dji_blackbox`) streams records on connect with no auth.  Worth a parser:
      it would give telemetry with *zero* robot-side software, leaving the bridge
      only for commands.
* [ ] **`dji_mb_ctrl` batch format** — `-b <file>` is accepted and silent.  If the
      format cracks, the bridge loses its Python dependency (the robot has no
      stock Python).  Also try driving `-i` through a pty rather than a pipe —
      **never** feed it a closed stdin: it spins at EOF and took the robot to
      load 6.7.
* [ ] **Not a portal option, but worth one recorded experiment:** the
      `DJI_JSON` env override + a `/data` copy of `dji.json` with
      `system.31.status = 1` (TCP 22350, `target: pc`, plain `v1`).  That would
      give a network DUML door with no third-party daemon on the robot — at the
      cost of no longer being stock.  Note that `dji_mb_ctrl -J <patched table>`
      does **not** do this (verified: no socket opens).
