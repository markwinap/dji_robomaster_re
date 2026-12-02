# 18 — What the official app actually sends on UDP 10607

Session 2026-12-01. This is the browsable answer to "stop guessing the command set": every command
the DJI RoboMaster app uses on the wireless control channel, counted off the wire, named from the
firmware's own constants. It exists so that a claim like "the app polls the device version" can be
looked up instead of re-derived.

**Regenerate it, don't retype it:**

```sh
python3 tools/pcap_cmds.py captures/app_all.pcap      # the census below
python3 tools/pcap_cmds.py --list-cmds                # the whole SDK table, 748 named pairs
python3 tools/pcap_cmds.py captures/app_all.pcap --grep 3f   # one command in detail
```

Names come from `dji_sdk_src/robomaster/duml_cmdset.py` — the Python SDK that ships on the robot —
so a note can never drift from what the firmware calls a command. The attribution rule (the SDK file
does not make it obvious) is written up in [`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) §1.3.

## 1. Corpus

| capture | window | v2 frames | what happened |
|---|---|---|---|
| `captures/app_all.pcap` | 68.0 s | 4 199 | app connected, **drove the robot and fired** |
| `captures/app_drive.pcap` | 29.1 s | 1 085 | app connected, **no stick input, no firing** — the negative control |
| `app_drive_ap.pcap` | 24.0 s | 1 241 | app connected in **AP mode**, drove and fired; **no `3f/77` at all** |
| `app_drive2_ap.pcap` | 19.0 s | 927 | same, with the `3f/77` bursts visible |

The last two are in the scratch directory, not in `captures/` — they were taken over adb during the
AP-mode session that also produced the bit-85 latency measurement (§1.9) and the `gimbal_pos`
decode (§1.10). They are reproducible: same filter, same `-i any -s 0`, robot in AP mode.

Both are captured on the robot (`tcpdump -i any -s 0`), video-free filter, so type-2 H.264 bodies are
absent by design. They are the only durable copies; the older `app_session.pcap` / `hs.pcap` sessions
referenced by §1.3, §1.6 and §1.7 are gone, which is why §1.3's table carries a correction instead of
a re-run.

**Notation.** Columns `set`/`cmd` are **(cmd_set, cmd_id)** — the corrected reading of the 11-byte v2
frame header. Older sections of `14_raw_protocol_spec.md` label the same traffic `TT/SS` =
(cmd_type, cmd_set), because the old 10-byte base counted the cmd_id as payload byte 0. `cmd_type` is
printed per row instead: `00` REQ, `40` REQ+ack, `80` ACK, `c0` ACK+ack.

## 2. The census (VERIFIED on the wire, `app_all.pcap`)

35 distinct (set, id) pairs. `app>` = app→robot, `>app` = robot→app. `Hz` is frames spread over the
whole 68 s window, so a request/ack pair lands at 0.03 Hz and a real push lands at its true rate.
`payload` is the distinct payload lengths, most common first.

| set | cmd | n | app> | >app | Hz | payload B | name | cmd_type | what we know |
|---|---|---|---|---|---|---|---|---|---|
| 01 | 04 | 2322 | 2322 | 0 | 34.15 | 11 | `SPECIAL/RM_CONTROL` | 00 | **the stick frame** — actuation. §1.9 |
| 48 | 08 | 723 | 0 | 723 | 10.63 | 11 \| 62 | `VIRTUAL_BUS/DATA_ANALYSIS` | 40 | telemetry push: 62 B carries position+velocity at 1 Hz, the 11 B push is `gimbal_pos` at 10 Hz — 4× i16 at 0.1° + flags. §1.10 |
| 02 | e4 | 339 | 0 | 339 | 4.99 | 44 | `CAMERA/(unnamed)` | 00 | constant 44-byte payload, identical in all 339. Candidate: `RM/MEDIA_SOUND_RECOGNIZE_PUSH` |
| 3f | a5 | 305 | 0 | 305 | 4.49 | 59 | `RM/SCRIPT_BLOCK_STATUS_PUSH` | 00 | scratch/block status, pushed unsolicited |
| 3f | 04 | 70 | 70 | 0 | 1.03 | 3 | `RM/SPECIAL_CONTROL` | 00 | the 1 Hz app keep-alive. Not actuation |
| 07 | 80 | 68 | 0 | 68 | 1.00 | 249\|248\|247 | `WIFI/PUSH_MAC_STAT` | 00 | station table |
| 3f | 03 | 68 | 0 | 68 | 1.00 | 12 | `RM/(unnamed)` | 00 | 1 Hz push, 13 distinct payloads, and **only bytes 4 and 8 ever vary** — as LE u16 they run 838–842 and 2000–2012 together. Meaning unknown |
| 3f | 0e | 68 | 0 | 68 | 1.00 | 20 | `RM/(unnamed)` | 00 | 1 Hz, **byte-identical every time**: `0000964400009644320032000000000000000000`. Candidate: `COMMON/COM_HEARTBEAT` |
| 07 | 09 | 68 | 0 | 68 | 1.00 | 4 | `WIFI/AP_PUSH_RSSI` | 00 | |
| 3f | 12 | 67 | 0 | 67 | 0.99 | 49 | `RM/MODULE_STATUS_PUSH` | 00 | gimbal/shooter/blaster state |
| 3f | 50 | 16 | 0 | 16 | 0.24 | 6 | `RM/SHOOT_EVENT` | 00 | **firing feedback**, correlates with stick bit 85 (§1.9) |
| 3f | 77 | 14 | 7 | 7 | 0.21 | 1 \| 3 | `RM/(unnamed)` | 40,c0 | **acked request, not a push**: ids `02`/`03`/`04` written `0`, then `1` six seconds later; every request rides type 5 and is acked on type 3 as `c0 pay=00`. `SAVE_PREF` is a *Camera*-set id, so this is not SAVE_PREF. Absent from `app_drive_ap.pcap`, where the app drove normally, so it does not gate actuation (§1.10) |
| 00 | 4f | 10 | 5 | 5 | 0.15 | 9\|989\|473 | `COMMON/GET_CFG_FILE` | 40,c0 | config file fetch — the largest payloads on the control channel |
| 00 | 01 | 4 | 2 | 2 | 0.06 | 0 \| 31 | `COMMON/GET_DEVICE_VERSION` | 40,c0 | **not** a keep-alive: 2 request/ack pairs in 68 s |
| 0a | a3 | 4 | 2 | 2 | 0.06 | 2 \| 4 | `VISION/ENABLE_SDK_FUNC` | 40,c0 | |
| 3f | 09 | 4 | 2 | 2 | 0.06 | 236 \| 1 | `RM/GAME_STATE_SYNC` | 40,c0 | |
| 3f | 59 | 4 | 2 | 2 | 0.06 | 1 | `RM/(unnamed)` | 40,c0 | args `02`, `00` |
| 3f | a3 | 4 | 2 | 2 | 0.06 | 34 \| 1 | `RM/SCRIPT_CTRL` | 40,80 | |
| 48 | 03 | 6 | 3 | 3 | 0.09 | 12\|47\|15 | `VIRTUAL_BUS/ADD_MSG` | 40,80 | **the subscription**. The 47 B one is the SDK's own gimbal+chassis set, decoded byte-exactly in §1.10 |
| 48 | 04 | 4 | 2 | 2 | 0.06 | 3 \| 1 | `VIRTUAL_BUS/DEL_MSG` | 40,80 | |
| 48 | 01 | 2 | 1 | 1 | 0.03 | 5 \| 2 | `VIRTUAL_BUS/ADD_NODE` | 40,80 | `u8 node_id, u32 version 0x03000000` (§1.10) |
| 02 | 34 | 2 | 1 | 1 | 0.03 | 5 \| 1 | `CAMERA/SET_ZOOM_PARAM` | 40,c0 | |
| 02 | 54 | 2 | 1 | 1 | 0.03 | 9 \| 1 | `CAMERA/SET_CAMERA_TIME` | 40,c0 | |
| 07 | 30 | 2 | 1 | 1 | 0.03 | 10 \| 2 | `WIFI/AP_SET_COUNTRY_CODE` | 40,c0 | |
| 07 | 39 | 2 | 1 | 1 | 0.03 | 0 \| 2 | `WIFI/GET_WORK_MODE` | 40,c0 | |
| 00 | 32 | 2 | 1 | 1 | 0.03 | 2 \| 42 | `COMMON/ATIVATE_CONFIG` | 40,c0 | sic — the SDK spells it `ATIVATE` |
| 00 | 4b | 2 | 0 | 2 | 0.03 | 0 | `COMMON/GET_DATE` | 40 | |
| 3f | 0a | 2 | 1 | 1 | 0.03 | 2 \| 1 | `RM/GAMECTRL_CMD` | 40,c0 | |
| 3f | 19 | 2 | 1 | 1 | 0.03 | 1 | `RM/WORK_MODE_SET` | 40,80 | |
| 3f | 1f | 2 | 1 | 1 | 0.03 | 0 \| 4 | `RM/(unnamed)` | 40,c0 | |
| 3f | 57 | 2 | 1 | 1 | 0.03 | 0 \| 9 | `RM/GET_SIGHT_BEAD_POSITION` | 40,c0 | |
| 3f | 5b | 2 | 1 | 1 | 0.03 | 1 | `RM/(unnamed)` | 40,c0 | args `01`, `00`. `GET_DISCON_STATE` is a *Camera*-set id |
| 3f | b3 | 2 | 1 | 1 | 0.03 | 10 \| 2 | `RM/PLAY_SOUND_TASK` | 40,c0 | |
| 3f | fe | 2 | 1 | 1 | 0.03 | 1 \| 2 | `RM/PRODUCT_ATTRIBUTE_GET` | 40,c0 | |
| 07 | 3f | 3 | 0 | 3 | 0.04 | 2 | `WIFI/(unnamed)` | 00 | payload `0000` |

Everything else in the capture is a type-2 media packet (video-free filter here) or an ack.

## 3. What the census settles

1. **Actuation is one command.** `01/04 SPECIAL/RM_CONTROL`, 11-byte payload, always `cmd_type=00`,
   always app→robot, never answered. Everything else in the table is configuration or feedback.
   Payload layout, the mask gate and the channel map: §1.9.
2. **The app never sends `RM/SHOOT_CMD` (`3f/51`).** Zero occurrences in either capture. Firing is a
   bit inside the stick payload (bit 85) and the robot answers with `3f/50 RM/SHOOT_EVENT` — 16 of
   them in the window where bit 85 was set in 9 contiguous runs. Correlation is VERIFIED; the live
   send-back test that promotes it to a direct proof is still owed (§1.9, `04_next_steps.md`).
3. **Telemetry needs no SDK link.** The app subscribes with `48/01`/`48/03` and receives `48/08`, and
   that is the *same* subscription the on-robot Python SDK makes — so calibration and motion feedback
   work over 10607 alone, with a stock `/system/etc/dji.json` and no TCP 22350 (§1.10).
4. **The connect-time `40/*` burst is not an actuation prerequisite.** It is the subscribe/config
   traffic in the rows above. A burst-less client drives fine (§1.9, re-verified on `t_noburst.pcap`).
5. **The app's send rate follows the mask byte (VERIFIED, new).** Median gap between consecutive
   `01/04` frames, bucketed by the mask of the earlier frame:

   | mask | `app_all.pcap` | `app_drive.pcap` | `app_drive_ap.pcap` | `app_drive2_ap.pcap` |
   |---|---|---|---|---|
   | 0 (idle) | 12.1 Hz (n=772) | 12.1 Hz (n=323) | 12.1 Hz (n=301) | 12.1 Hz (n=262) |
   | 1 | 48.4 Hz (n=1024) | — | 48.6 Hz (n=101) | 48.5 Hz (n=52) |
   | 2 | 48.2 Hz (n=526) | — | 48.6 Hz (n=206) | 48.3 Hz (n=100) |

   The app never uses mask 3 — not in any of the four captures, including the two where it was
   driving and turning at the same time, which is the case mask 3 would seem to describe. Four
   captures agree on 12.1 Hz at rest with no capture gaps over 0.2 s, so this is the app's rate, not
   tcpdump's. `robomaster_web`'s `STICK_HZ_ACTIVE = 50` / `STICK_HZ_IDLE = 11`
   (`packages/core/src/swv2.ts:547`) were chosen as a convention and are now confirmed within a
   couple of Hz — no change needed. The corollary for anyone reading a capture: a low `01/04` count
   is an idle app, not a dead link.

## 4. The negative control (`app_drive.pcap`)

11 distinct pairs instead of 35, and the difference is exactly the interesting part:

| set/cmd | app_all | app_drive |
|---|---|---|
| `01/04 SPECIAL/RM_CONTROL` | 2322 (34.15 Hz) | 323 (11.12 Hz, mask 0 throughout) |
| stick bit 85 set | 155 frames, 9 runs | **0** |
| `3f/50 RM/SHOOT_EVENT` | 16 | **0** |
| `3f/a5`, `3f/12`, `3f/03`, `3f/0e`, `07/*`, `02/e4`, `48/08` | present | present, same rates |

So the push traffic is background and does not depend on the session doing anything, and the two
signals that track the operator's hands (bit 85, `SHOOT_EVENT`) are both zero when the operator is
idle. That is what makes the bit-85 correlation worth anything.

**The AP-mode captures reproduce the structure and add one negative result (VERIFIED).** Counting
`3f/77` frames per session, requests (`cmd_type 40`) and acks (`c0`) together, and using the 62-byte
`48/08` position spread as the independent check on whether the robot actually moved:

| capture | `3f/77` frames | position spread (x, y) |
|---|---|---|
| `app_all.pcap` | 14 = 7 req + 7 ack | 2.31 m, 0.83 m |
| `app_drive2_ap.pcap` | 12 = 6 req + 6 ack | 0.13 m, 0.04 m |
| `app_drive_ap.pcap` | **0** | 0.13 m, 0.17 m |
| `app_drive.pcap` | 0 | 0.000 m, 0.000 m |

An app session that moved the robot 0.17 m sent none at all, so `3f/77` is not an actuation
prerequisite — whatever it writes was either already set or does not gate the drivetrain. The last
row is the negative control agreeing with itself: an idle app leaves a position spread under a
millimetre across 28 pushes, so the spread really is a motion signal and not drift. `3f/77` stays on
the enabler candidate list for a post-reboot session, which is the one state where "already set"
stops being true. The decode of what it writes, and the request/ack channel it rides, are in
`14_raw_protocol_spec.md` §1.10.

## 5. Unnamed ids, and how to close them

Eight rows print `(unnamed)` (27 of the 35 are named). That is the honest state of the SDK table, not a parser gap: the RM set
in `duml_cmdset.py` simply stops naming ids after `0x55` in places, and `02/e4` is not named in the
Camera set at all. The census prints, for each one, the same id in *other* cmdsets as a candidate —
`3f/0e` shows `COMMON/COM_HEARTBEAT`, `02/e4` shows `RM/MEDIA_SOUND_RECOGNIZE_PUSH`. **Those
candidates are GUESS until something confirms them**: the SDK reuses ids across sets, so
`3f/77` is not `CAMERA/SAVE_PREF` and `3f/5b` is not `CAMERA/GET_DISCON_STATE` unless a payload or a
behaviour says so.

Cheapest ways to close one, in order:

1. `--grep <id>` and read every payload — a byte-identical 20-byte payload at exactly 1 Hz
   (`3f/0e`) is a heartbeat, and that reading is INFERENCE, not fact.
2. Send it from the SDK and watch: `python3 -c "import sys; sys.path.insert(0,'dji_sdk_src'); ..."`
   against the robot, or `tools/sw_v2_client.py --host <ip> --manage --send 3f.0e`.
3. Grep the app binary for the id near the cmdset byte: `tools/arm64_lib.py` on
   `out/apk/lib/arm64-v8a/libunitybridge.so` (needs `python3.10`, which has capstone).

## 6. Limits of this table

* Counts are one session each. The 1 Hz pushes are safe to treat as rates; the 0.03 Hz rows are
  connect-time one-shot pairs and their count is an artefact of how many sessions were captured.
* Payload lengths are not field layouts. Only `01/04` (§1.9) and `48/08` (§1.10) are decoded.
* Nothing here is a claim about the encrypted USB/CDC path or the `0x99`/`0x9a` session ladder —
  §1.3's negative result says that ladder is not used on 10607, and this table is 10607 only.
