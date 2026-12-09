# Session Summary — 2026-12-09

Corrected version of this session's scratch summary. The canonical records are
`NOTES/23_app_command_extraction.md` (extraction detail) and
`NOTES/24_complete_extraction_summary.md` (consolidated guide); this file is
just the index. An earlier draft of it had the QR direction reversed, wrong
WiFi key values, and a "no code changes required" claim this session disproved.

## What was done

### 1. Windows app extraction (parameter surface) — COMPLETE
- Unity Mono build; `Assembly-CSharp.dll` decompiled (ilspycmd) → 1002 C# files
- **276 `DJIKeys`** parameter-API keys (`module << 24 | index`) + 20 bridge
  event types. These are app-internal identifiers, **not** wire pairs — the
  native bridge's key→wire translation is internal to the RDK.
- Corrected key values: WiFi SSID `0x08000004`, Password `0x08000005`,
  Reboot `0x0800000A` (Action), Mode `0x08000003`.
- Native `unitybridge.dll` immediate scan: low confidence only (obfuscated
  `.pdata`, encrypted `.dji0`); corroboration, not attribution.

### 2. Android APK extraction — COMPLETE
- 112 attributed commands (75 SDK-named) + 1645-pair census from
  `libunitybridge.so` (arm64). Wire key encoding verified on-arm:
  u32 LE = `01 <cmd_set> <cmd_id> <flag>`.

### 3. Wire capture + unified table — COMPLETE
- `captures/app_all.pcap`: 4199 v2 frames, **35 distinct wire pairs**,
  `01/04` RM_CONTROL @ 34.15 Hz (virtual stick). 8 pairs SDK-unnamed.
- `out/unified_commands.json` (via `tools/cross_reference_commands.py`):
  1663 entries — the authoritative wire-level table.

### 4. STA discovery root cause — firmware-verified (NOTES/21)
- Not merely a missing AppID: the beacon timer starts **only** from
  `wifi_sta_connected_state_enter` (the robot's own supplicant SME path).
  Manual `wpa_cli` never fires it → `broadcast_session` stays 0 → **zero
  beacons on 40927 and 45678 alike**.
- QR direction: the **phone displays** the QR (`GetQRMessage` → `QRCodeImage`);
  the **robot scans** it (`decode_qrcode`). Payload + ports (45678 listen,
  56789 ACK, 10607 SDK) documented in NOTES/23 §3.

### 5. 3DS client changes — LANDED this session (robomaster_3ds repo)
The earlier "no code changes required" was wrong:
- `src/discovery.c`: 3-stage discovery (SN listen 40927 → /24 manage sweep
  10607 → AP probes 192.168.2.1/192.168.239.1)
- Manual IP entry: `ip_set` action + IP corner button → touch keypad, strict
  dotted-quad validation, persisted to `sdmc:/3ds/robomaster_3ds/robot_ip.txt`
- `make -C tests test` passes; 3DSX builds clean; README updated.

## Verification status

- VERIFIED: extraction (276 keys, 112 attributed, 35 wire pairs), QR
  direction/payload, STA root cause, 3DS discovery + IP entry (host tests).
- INFERENCE: RBI app-side de-obfuscation uses the same XOR keystream.
- LOW CONFIDENCE: Windows native key→pair mapping.
- PENDING (no robot attached — `adb devices` empty): hardware re-test of all
  discovery paths, robot-side beacon fix (NOTES/21 §21.6), WiFi-config-via-
  commands end-to-end, 3DS on-hardware discovery.

## Git

`win_exe/`, `android_apk/`, `out/`, `captures/` are gitignored (verified).
This session's notes/tools are committed in the same commit as this file.