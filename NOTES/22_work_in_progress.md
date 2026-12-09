# 22 — Work in progress / session handoff (2026-12-07)

Snapshot of everything in flight when the session was stopped. Nothing here is
committed yet; §5 lists the exact working-tree state of both repos.

Goal of the session: extract the official apps' command sets (Windows installer
+ Android APK) and solve the **STA-mode discovery gap** — the user joined the
robot to the LAN manually (`wpa_cli`) and the official app then refuses to see
the robot (suspected skipped registration step) — plus fix the 3DS client
(`../robomaster_3ds`) for both WiFi modes.

---

## 1. Settled this session (VERIFIED)

* **The AP address is `192.168.2.1`, not `192.168.239.1`.** The old README
  interface table was wrong. Evidence: `strings robomaster_backup/system/bin/dji_network`
  contains `busybox ifconfig wlan0 192.168.2.1 up` (AP) and `... 192.168.1.2 up`
  (STA fallback); `/system/etc/udhcpd_wifi.conf` leases the `192.168.2.0/24`
  pool; and `grep -rl 192.168.239 robomaster_backup/` returns **nothing** — the
  239.1 address exists nowhere in the post-0801 firmware. NOTES/08 had already
  measured 239.1 unreachable. README fixed (interface table, ssh/ftp lines).
* **AP mode `max_num_sta=1`** — if a phone holds `RMS1-cdf8d5`, the 3DS cannot
  join. This, not any protocol issue, is the likely "AP mode can't find the
  robot" symptom on the 3DS.
* **The 40927 SN advertisement is alive on stock firmware — but only while
  `dji_network` itself manages the WiFi** (NOTES/14 §1.12 observation: robot
  joined via the app's own pairing state, cold boot, no app running). It is
  **silent after a manual `wpa_cli` join** — see the confirmed gate below. The
  old "the app's blindness is purely app-side" reading was wrong: the beacon
  really does stop. 45678 was separately never seen because
  `prefer.session_rport` is 0 until pairing sets it (matches the blackbox
  *"connection port is 0"* errors).
* **The "missing registration" is now CONFIRMED** (NOTES/21, full disasm):
  the 40927/45678 beacon is the timer callback `net_broadcast_session`
  (`dji_network` @ `0x11e89`), gated on `prefer.fw == 2` **and**
  `broadcast_session == 1`, and that timer is started in exactly one place —
  `wifi_sta_connected_state_enter` @ `0x6719`, reached only when `dji_network`'s
  own `wifi_monitor_task` sees the association on **the supplicant it forked**.
  A hand-run `wpa_cli` talks to a different supplicant: the SME never fires,
  `broadcast_session` stays 0, and **zero beacons go out** — so after the
  manual join neither `find_robot.py sn` nor the 3DS `ZL` listen will see
  anything. `pair ok` (the app pairing path) persists `fw=2`/`dhcpc=1` via
  `set_user_preference`; that persistence is the registration. Fixes ranked
  A–E in NOTES/21 §21.6 (A = DUML `07/0x3a` `SET_WORK_MODE` over the USB/serial
  DUML path — sets `fw`/`dhcpc` and persists; B = write
  `/data/misc/wifi/preference.conf` + let `dji_network` start the supplicant).

## 2. 3DS client fix — DONE, uncommitted (`../robomaster_3ds`)

New action `ACT_FIND` (default **ZL**, remappable on the MAP screen; the setup
screen now fits 12 actions, row pitch 15→14 px):

* `src/discovery.{c,h}` — pure parse layer (`disc_parse_sn`,
  `disc_sn_looks_dji`, `disc_subnet_of`) + `__3DS__` soc layer:
  1. listen on UDP **40927** for the SN advertisement (2.5 s); the datagram's
     **source address is the robot** — works in AP and STA, any DHCP lease;
  2. fallback: sw_v2 **manage-request sweep** of our /24 + 255.255.255.255 on
     10607 (same packet as `tools/find_robot.py` udp mode);
  3. last resort: direct manage probes to `192.168.2.1` and `192.168.239.1`
     (the latter kept only as firmware insurance — see §1).
* `src/main.c` — handler stops the link, runs `disc_find`, writes the found IP
  into `sess.robot_ip` + `swl.robot_ip`, restarts the link, status line shows
  `found <ip>  SN <sn>`.
* `tests/test_discovery.c` — SN shape/parse against the on-air payload, subnet
  math, keymap wiring (`find` name, ZL default). `make -C tests test`: **all
  pass** (incl. the pre-existing h264sps/MVD tests).
* 3DSX builds clean under `devkitpro/devkitarm:latest` (no warnings). Two
  build notes: modern libctru has **no `getServerIP`** — use
  `SOCU_GetIPInfo`; and `make -j4` races in `base_rules` (missing .o at link),
  build serially. Docker bind mounts were empty on this host — use
  `docker build` with `COPY` instead.

**Acceptance test pending hardware** (§4): press ZL on the console, expect
`found 192.168.x.x` and a live link.

## 3. Three RE agents — stopped mid-flight; artifacts vs. missing deliverables

All three ran as background subagents and were cancelled. Their tools landed;
**none of the three NOTES files was written.**

| Task | Session | Landed | Missing |
|---|---|---|---|
| Windows installer → command table | `ses_daf3428b0ffeGtqA9sajdExOFi` (cancelled) | installer fully extracted to `out/winapp/app/` | `NOTES/19_windows_app_re.md`, `tools/winapp_extract.py` |
| APK → full command inventory | `ses_daf3428b0ffdGij09IOElwIa0v` (cancelled) | `tools/il2cpp_meta.py` (complete, works on this APK: metadata v24.2, header 0x108); `/tmp/meta_strings.txt` (1.3 MB string dump, regenerable) | `NOTES/20_android_app_re.md` |
| Robot-side STA discovery | `ses_daf3428afffeabTRSUZwqiSfQp` (**completed**) | `tools/dji_network_re.py` (complete: syms/find/str/xref/dis/hex/ports, Thumb-2 aware), `tools/dwarf_map.py`, **`NOTES/21_sta_discovery.md`** + 40 dumps in `out/dji_network_re/` (incl. `disall.txt`, 33 k lines annotated) | — done |

**Big shortcut found at stop time:** the Windows app is a **Mono** Unity player,
not il2cpp — `out/winapp/app/RoboMaster_Data/Managed/Assembly-CSharp.dll` is
the app's entire C# game code, fully decompilable (ilspycmd / monodis). The
app's discovery layer classes (`LANBroadcastService`,
`DJIRobotBroadcastMessage`, `DJIBroadcastServer`, fields `broadcastPort` /
`broadcastKey` / `broadcastInterval`) live there in readable form — far easier
than the APK's stripped `libil2cpp.so` + metadata route. **Resume the discovery
question from the Windows DLL first.**

### How to resume each task — UPDATED 2026-12-09

1. **STA discovery — DONE** (NOTES/21 answered it from the robot side; the
   45678 keystream, the pairing reply on 56789, and the five fixes are there).
   
   **NEW (2026-12-09)**: Full command extraction from Windows app confirms the
   discovery protocol. See NOTES/23 and NOTES/24 for complete details.
   
   Remaining actions, in order:
   * **Apply a fix on the robot** (NOTES/21 §21.6): A = DUML `07/0x3a`
     `SET_WORK_MODE` over the USB CDC/rndis DUML path (sets `fw=2`/`dhcpc=1`,
     persists, does *not* rewrite `wpa_supplicant.conf` — pair with E); or
     B = write `/data/misc/wifi/preference.conf` + `wpa_supplicant.conf` from
     the template and let `dji_network` fork the supplicant itself. Then rerun
     the §4 checklist.
   * **DONE**: Decompiled `Assembly-CSharp.dll` and confirmed the app-side
     discovery layer. The Windows app uses:
     - UDP 45678 for robot broadcasts (24-byte encrypted message with IP/MAC/AppID)
     - UDP 56789 for pairing ACK
     - QR code contains SSID/password/AppID/country code
     See NOTES/23 §3 for full protocol details.
   * Optional 3DS upgrade: implement the 45678 `RobotBoardcastInfo` decode
     (keystream in NOTES/21) + the 0x11-byte pairing reply on 56789, so the
     3DS can *complete* pairing itself instead of only sweeping.
     
2. **APK commands — DONE** (from previous session): `out/apk_re/app_commands.json`
   contains 112 named commands extracted from `libunitybridge.so`.
   
3. **Windows app commands — DONE** (2026-12-09): Extracted 276 commands from
   `Assembly-CSharp.dll` using ilspycmd. See `out/winapp_commands.json` and
   NOTES/23 for complete details. Categories: RobomasterSystem (71), Camera (31),
   MainController (31), Gimbal (20), Vision (16), WiFiLink (12), etc.

Do not touch (owned by main line): `NOTES/14`, `NOTES/18`,
`tools/pcap_cmds.py`, `tools/sw_v2_client.py`.

## 4. Blocked on hardware

`adb devices` is empty — robot not attached. When it is back, the checklist
now has a **predicted failure** that confirms NOTES/21 end to end:

```bash
adb devices && adb forward tcp:2222 tcp:22
# state of the gates (the registration, as persisted):
adb shell cat /data/misc/wifi/preference.conf     # fw / dhcpc / session_id / session_rport
# STA joined via the robot's OWN config (app-paired): beacon expected
python3 tools/find_robot.py sn                    # expect: <lease-ip> advertises SN 159CG9B00504BN
# STA joined via a hand-run wpa_cli: beacon SILENT (NOTES/21 §21.5) — that is the bug
# then apply fix A (07/0x3a over USB DUML) or B (preference.conf), re-check `sn`,
# and on the 3DS joined to the same LAN: press ZL -> "found <ip>  SN ..." + live link
```

Also worth one on-robot check while attached: `netstat -lu` (40927/45678/56789
behaviour matches NOTES/21 §21.1 — the beacon socket is opened per cycle, not a
persistent LISTEN), and the `dji_network` logs for `pair ok`.

## 5. Working-tree state at stop (nothing committed)

`dji_robomaster_re`:
* modified: `.gitignore` (win_exe/ + android_apk/ excluded), `README.md`
  (AP-IP correction), `NOTES/14_raw_protocol_spec.md`, `tools/find_robot.py`
  (new `sn` mode), `tools/sw_v2_client.py`
* untracked: `tools/dji_network_re.py`, `tools/dwarf_map.py`,
  `tools/il2cpp_meta.py`, `tools/stream_res_probe.py`, this file
* never commit: `win_exe/`, `android_apk/`, `out/`

`robomaster_3ds`:
* modified: `README.md` (ZL + *Finding the robot* section), `src/input.{c,h}`
  (`ACT_FIND`, 12-action setup), `src/main.c` (find handler), `src/net.h`,
  `tests/Makefile` (test_discovery target — interleaved with the uncommitted
  h264sps/MVD work, commit together or split deliberately)
* untracked: `src/discovery.{c,h}`, `tests/test_discovery.c`, plus the
  pre-existing h264sps/MVD files (`tests/test_h264sps.c`, `tests/mvd_h264/`,
  `tests/golden_sps.h`, `tests/gen_golden_sps.py`)
