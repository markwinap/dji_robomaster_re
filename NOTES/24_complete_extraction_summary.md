# 24 — Complete Extraction Summary & STA Fix Guide

Session 2026-12-09. Consolidates the command-extraction work from both official
apps and the STA-mode discovery findings. Supersedes the earlier draft of this
note, which had the QR direction reversed, wrong WiFi key values, and an
"no code changes needed" claim that this session's 3DS work disproved.
Companion note: `NOTES/23_app_command_extraction.md` (extraction detail),
`NOTES/21_sta_discovery.md` (firmware-verified STA root cause).

---

## 0. Scope: parameter API vs wire commands

Three different things get called "commands" in this work. Do not mix them:

1. **C# parameter-API keys** (`DJIKeys`, 276 entries in the Windows app) —
   `module << 24 | index`, used by `SetValueForKey`/`PerformAction`. These are
   *app-internal* identifiers; the native bridge translates them into SDK wire
   commands by an internal mapping that is **not** a bit reinterpretation.
2. **Wire `(cmd_set, cmd_id)` pairs** — what actually goes on the air in v2
   frames (e.g. `01/04` RM_CONTROL). Authoritative table:
   `out/unified_commands.json` (748 SDK-named pairs from
   `tools/sw_v2_client.py:load_cmd_names`, cross-referenced against wire
   capture, Android census, and both app surfaces).
3. **Bridge events** (`DJIUnityEventType.Connection` subtypes) — the C#→native
   connection interface, not wire protocol either.

The Windows→SDK mapping table in the earlier draft of this note (§6 there) was
speculative and has been removed; the native bridge's key→pair translation is
not recoverable from the obfuscated `unitybridge.dll` (see §2 below).

---

## 1. Windows App Extraction — COMPLETE (parameter surface)

### Results
- **276 `DJIKeys`** extracted from `Assembly-CSharp.dll` (Unity Mono,
  decompiled with ilspycmd) — parameter-API keys, NOT wire pairs
- **20 event types** for the native `unitybridge` bridge
- Full metadata: key names, u32 values, data types, access (Read/Write/Action)

### Corrected key values (the earlier draft had these wrong)
| Key | Value | Access |
|-----|-------|--------|
| DJIWiFiLinkFirmwareVersion | `0x08000001` | Read |
| DJIWiFiLinkDebugInfo | `0x08000002` | Read |
| DJIWiFiLinkMode | `0x08000003` | Read |
| DJIWiFiLinkSSID | `0x08000004` | Read/Write |
| DJIWiFiLinkPassword | `0x08000005` | Read/Write |
| DJIWiFiLinkReboot | `0x0800000A` | **Action** |
| DJIAirLinkConnection | `0x07000001` | Read |
| DJICameraConnection | `0x01000001` | Read |
| DJIMainControllerVirtualStick | `0x02000004` | **Action** |

### Categories
| Category | Count | Key Examples |
|----------|-------|--------------|
| RobomasterSystem | 71 | Game state, HP, bullets, skills, abilities, LED |
| Camera | 31 | Photo, video, zoom, SD card, format, I-frame |
| MainController | 31 | Virtual stick, chassis speed, IMU calibration |
| Gimbal | 20 | Rotation, attitude, calibration, speed |
| Vision | 16 | Detection, tracking, laser, AR parameters |
| WiFiLink | 12 | SSID, password, channel, SNR, reboot |
| Armor | 11 | Firmware versions, reset ID, attack status |
| SDRLink | 7 | Bandwidth, frequency, dual-freq support |
| ESCFirmware | 4 | Motor firmware versions |
| AirLink | 4 | Connection, signal quality, country code |
| Perception | 3 | Marker detection |
| RemoteController | 1 | Connection status |
| Other | 65 | WaterGun, InfraredGun, Battery, GamePad, Claw, Arm |

### Native DLL extraction — LOW CONFIDENCE, corroboration only
`tools/extract_win_native_commands.py` scans `unitybridge.dll` for
key-shaped mov-immediates: 62,531 immediates, 7,710 key-shaped hits, 15
(cmd_set, cmd_id) pairs, 10 SDK-named — but dominated by PING (`00/00` ×7604)
and **all unattributed to functions**, because the PE's `.pdata` section is
obfuscated (random bytes) and there is a custom encrypted `.dji0` section.
The DLL does embed C# key immediates (e.g. `0x08000002` appears 16–408×), so
the bridge clearly consumes the parameter keys — but the function-level
mapping is not recoverable. Keep as corroboration only; use
`out/unified_commands.json` for wire pairs.

### Output Files
- `out/winapp_commands.json` — 276 parameter-API keys (corrected values)
- `out/winapp_decompiled/` — 1002 decompiled C# files
- `out/winapp_native_commands.json` — native immediate scan (low confidence)
- `tools/extract_win_commands.py`, `tools/extract_win_native_commands.py`

---

## 2. Android APK Command Extraction — COMPLETE

- **112 attributed commands** (75 with SDK names, 37 app-only) from
  `libunitybridge.so` (arm64), plus a **1645-pair census** of every
  key-shaped `mov wD/movk` in `dji::`/`UnityBridge::`/`json_dto::` namespaces
- Wire encoding verified on-arm: u32 LE bytes = `01 <cmd_set> <cmd_id> <flag>`,
  i.e. `v & 0xFF == 0x01`; example `0x02010101` = pair `01/01` APP_CONTROL
- Android attributes some pairs the SDK table does not name:
  `3f/59` SetSafeMode, `3f/5b` ActionBarrelCoolDown, `3f/77` ActionFunctionEnable,
  `3f/1f` GetSoundStreamEnabled

Output: `out/apk_re/app_commands.json`, `out/apk_re/metadata_*.txt`.

---

## 3. Wire Capture — the pairs actually seen on the air

`captures/app_all.pcap` (68 s of a real app session), analyzed with
`tools/pcap_cmds.py`: **4199 v2 frames, 35 distinct (cmd_set, cmd_id) pairs**.
Main actuation stream: `01/04` RM_CONTROL @ 34.15 Hz app→robot (virtual stick,
type-4 sw_v2 packet). 8 of the 35 are SDK-unnamed (`02/e4`, `07/3f`, `3f/03`,
`3f/0e`, `3f/1f`, `3f/59`, `3f/5b`, `3f/77`); Android attributes four of them
(§2). Output: `out/wire_inventory.json`.

---

## 4. Unified Command Table — the authoritative wire reference

`tools/cross_reference_commands.py` merges every source into
**`out/unified_commands.json`** (regenerate after touching any source):

| Count | |
|---|---|
| unified entries | 1663 |
| SDK-named pairs (`load_cmd_names`) | 140 |
| wire pairs seen in capture | 35 |
| Android census pairs | 1645 |
| Android attributed | 112 |
| Windows native pairs (low confidence) | 15 |
| wire ∩ Android-attributed | 21 |

This — not `out/winapp_commands.json` — is the table to use when implementing
or verifying wire-level behavior.

---

## 5. STA Mode Discovery — ROOT CAUSE (firmware-verified)

### The Problem
When STA credentials are set manually via `wpa_cli`:
- ✅ Robot joins the WiFi network
- ❌ Robot broadcasts **nothing** — no SN beacon on 40927, no RBI on 45678
- ❌ Neither the official app nor the 3DS client can discover it

### The Root Cause (NOTES/21 §21.2/§21.5 — firmware-verified, do not oversimplify)
The decisive miss is **not merely a missing AppID**. The robot's beacon timer
(`net_start_session_broadcast_timer` → `net_broadcast_session` @ `0x11e89`)
is started **only from `wifi_sta_connected_state_enter`**, which runs on the
`dji_network`-forked supplicant when *its own* SME completes the STA join. A
manual `wpa_cli` join never fires that path, so `net_info->broadcast_session`
stays 0 and every `net_broadcast_session` call returns `0x11` — **zero beacons
on 40927 and 45678 alike**.

On top of that, the manual path leaves `prefer.session_id` empty and
`session_rport` unset, so even a forced beacon would lack the pairing identity
the app matches on (`IsMyAppID` + MAC).

The beacon timer runs in both working cases: AP mode (robot manages its own
WiFi) and STA via the app's QR pairing (robot's own supplicant path joins).

### QR Pairing — direction and payload (VERIFIED)
**Direction: the phone generates and displays the QR; the robot scans it.**
`ViewRMConnectionMobileNew.cs` calls `GetQRMessage(password)` →
`UpdateQRCode()` → renders into `QRCodeImage`. The robot firmware decodes it
(`decode_qrcode`, `net_wifi_qrcode_config_sta` in `dji_network`).

QR payload (plaintext layout, before `DJICommonAlgorithm.SimpleEncrypt` +
Base64; field order per `DJIConnectionController.cs:228`):

| Offset | Field | Size |
|--------|-------|------|
| 0 | Flags u16 LE: `(HasBSSID << 11) \| (passwordLen << 6) \| ssidLen` | 2 |
| 2 | AppID u64 LE | 8 |
| 10 | Country code (UTF-8) | var |
| … | SSID (UTF-8) | `ssidLen` |
| … | Password (UTF-8) | `passwordLen` |
| end | BSSID, only if `HasBSSID` | 6 |

Flow: phone shows QR → robot scans, joins WiFi, learns AppID, sets
`prefer.session_id`/`session_rport` → beacon session starts (SN → 40927, RBI →
45678) → app listens on **45678** (`RM_UDP_SERVER_PORT`), decrypts the 24-byte
RBI (magic `5a 5b`, bit0 IsPairing/bit1 isConnected, ip[4]@6, mac[6]@10,
appid[8]@16; XOR keystream key=7, self-inverse — NOTES/21 §21.1), checks
`IsMyAppID` + MAC → pairing ACK to **56789** (`RM_UDP_CLIENT_PORT`) → SDK
session on **10607**. AP-mode robot address: `192.168.2.1`.

---

## 6. What Was Changed in the 3DS Client This Session

The earlier draft claimed "no code changes needed." That was wrong — the
client needed, and now has, two things (`robomaster_3ds` repo):

1. **Discovery** (`src/discovery.c`, `disc_find()` — 3 stages):
   - Stage 1: SN advertisement listen on UDP 40927 (source address *is* the
     robot; ~2 Hz beacon, works whenever the beacon session runs)
   - Stage 2: manage-request sweep of the /24 on UDP 10607 (+ broadcast)
   - Stage 3: direct probes of the AP addresses `192.168.2.1` / `192.168.239.1`
2. **Manual IP entry** (this session): the STA lease moves, so presets go
   stale. New `ip_set` action + an **IP** corner button open a touch keypad
   (3x4 digit grid, strict dotted-quad validation); the accepted address is
   applied to both transports live and persisted to
   `sdmc:/3ds/robomaster_3ds/robot_ip.txt`, loaded on next start. Covered by
   `tests/test_input.c`; `make -C tests test` passes, 3DSX builds clean.

Known constraint: the robot's AP allows **one client** (`max_num_sta=1`) — the
3DS can only join `RMS1-<sn>` while no phone holds the connection.

---

## 7. Solutions for STA Mode (status)

### Option 1: QR pairing via the official app (RECOMMENDED)
Phone displays the QR; the robot scans it, its own supplicant path joins, the
beacon session starts → 3DS discovers via stage 1 (40927). No robot-side fix
needed. **Caveat:** requires a phone running the official app on the same LAN.

### Option 2: Configure WiFi through the robot's own command path
From `ViewWiFi.cs`: set `DJIWiFiLinkSSID` (`0x08000004`) and
`DJIWiFiLinkPassword` (`0x08000005`), then `performAction(DJIWiFiLinkReboot,
0x0800000A)`. This routes through `dji_network`'s own config path — the one
that fires the SME/supplicant events the manual `wpa_cli` recipe misses — but
`prefer.session_id` still won't be set (that comes from the QR TLV), so
pairing-identity matching may still fail without the QR. Chicken-and-egg:
sending these commands needs a connection first (manage sweep finds the robot,
then write). **NEEDS TESTING** on hardware.

### Option 3: Manage sweep (no beacon needed)
The SDK session itself needs no beacon — only *discovery* does. The 3DS
stage-2 sweep (UDP 10607 manage request per /24 address) finds a robot on the
same LAN regardless of beacon state. This is the fallback for manual `wpa_cli`
setups.

### Option 4: Manual IP entry (last resort, implemented this session)
Touch keypad on the 3DS, persisted to SD. Covers routers that isolate clients
or leases the sweep cannot see.

### Robot-side fix (for manual STA users who want the beacon back)
NOTES/21 §21.6 documents the firmware-side options (A/B): make the beacon
timer start from the manual join path, or set `broadcast_session` directly.
Blocked on hardware access (`adb devices` empty at session end).

---

## 8. Verification Status

- **VERIFIED**: 276 Windows parameter-API keys (decompiled C#; corrected values)
- **VERIFIED**: QR direction + payload layout (`GetQRMessage`, firmware
  `decode_qrcode`); ports 45678/56789/10607, AP IP 192.168.2.1
- **VERIFIED**: STA root cause — `broadcast_session` gate + supplicant SME
  path (NOTES/21, firmware-verified)
- **VERIFIED**: wire capture — 35 pairs, `01/04` @ 34 Hz (`out/wire_inventory.json`)
- **VERIFIED**: 3DS discovery stages + manual IP entry (host tests pass, clean build)
- **INFERENCE**: RBI de-obfuscation on the app side uses the same XOR keystream
- **LOW CONFIDENCE**: Windows native key→pair mapping — `.dji0`/`.pdata` section is encrypted, decryption attempt negative (NOTES/23 §8)
- **NOT WIRE-LEVEL**: DJIKeys→wire translation inside `unitybridge` — use
  `out/unified_commands.json` for wire pairs
- **NEEDS TESTING**: Option 2 (WiFi config via commands); all robot-side fixes

---

## 9. Next Steps (updated 2026-12-09)

**Done offline (this session)**:
- 4 unnamed wire pairs (`02/e4`, `3f/03`, `3f/0e`, `07/3f`) attributed in
  prose with confidence labels — NOTES/18 §5.1. `out/unified_commands.json`
  unchanged (attributions earned no wire-table names).
- App-side listener on 45678/56789 proven from decompiled C# and the RBI
  keystream identity (firmware `encode` ≡ app `SimpleDecrypt`) — NOTES/21 §21.7.
- Timer period units resolved (= µs), SME event ids and dispatcher masks
  resolved — NOTES/21 §21.8.
- `.dji0` section decryption attempted, negative result documented —
  NOTES/23 §8 (native per-function attribution stays blocked).
- 3DS client: RBI decode on 45678 + pairing reply on 56789
  (`disc_rbi_decode`, `disc_build_pair_reply`, `listen_rbi` stage), host
  tests pinned to the NOTES/21 §21.1 keystream golden — robomaster_3ds
  `src/discovery.{c,h}`, `tests/test_discovery.c`.

**Blocked on hardware (robot not attached)**:
- Robot-side beacon fix per NOTES/21 §21.6, then on-air re-test of manual STA
- On-robot `netstat -lu` / log checks for the 40927 + 45678 beacons
- 3DS: AP-mode discovery, RBI stage, STA sweep, manual IP entry on real hardware
- Pairing reply on 56789 end-to-end (needs a real `isPairing` window)
- Option 2 WiFi-config commands end-to-end; `npm run live:stick`

---

## 10. Summary

**Extraction is complete, with the scope caveat stated up front**: the apps'
*parameter surfaces* (276 C# keys, 112 Android-attributed commands) and the
*wire surface* (35 captured pairs, 1663-entry unified table) are both
extracted and documented — and they are different things.

**The STA discovery issue is root-caused** (firmware-verified): manual
`wpa_cli` never fires the supplicant SME path, `broadcast_session` stays 0,
and the robot emits zero beacons. It is not merely a missing AppID.

**The 3DS client was changed, not just documented**: three-stage discovery and
runtime manual IP entry (persisted to SD) landed earlier, and this session added
the 45678 RBI decode (robot IP/MAC/pairing/appid straight from the payload) with
the pairing reply on 56789 — host tests pass against the keystream golden and
the 3DS build is clean. Hardware verification of all of it is pending.