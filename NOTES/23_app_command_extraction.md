# 23 — Extracting the Complete Command Sets from Both Official Apps

Session 2026-12-09. This note documents the extraction of **all commands** from both the Windows installer and Android APK, plus the **network discovery protocol** that solves the STA-mode problem.

> **Scope note (important):** the 276 C# `DJIKeys` are the app's *parameter API*
> namespace — key = `(module << 24) | parameter-index` — **not** wire-level
> `(cmd_set, cmd_id)` pairs. The native RDK inside `unitybridge.dll` /
> `libunitybridge.so` translates them to wire commands internally. Wire-level
> evidence lives in `out/apk_re/app_commands.json` (Android, attributed),
> `out/wire_inventory.json` (verified on the wire, `captures/app_all.pcap`),
> and the unified table `out/unified_commands.json`.

---

## 1. Windows App Command Extraction

### Source
- **Installer**: `win_exe/1571035732453-RoboMaster_x64_Installer.exe` (256 MB)
- **Extraction**: `out/winapp/app/` (1589 files, Unity Mono build)
- **Decompilation**: `ilspycmd out/winapp/app/RoboMaster_Data/Managed/Assembly-CSharp.dll -o out/winapp_decompiled/`
- **Result**: `out/winapp_commands.json` — 276 commands, 20 event types

### Command Structure
Each command is defined by a `DJIKeys` enum entry with a `KeyProperty` attribute:

```csharp
[KeyProperty(16777217u, typeof(DJIBoolParamValue), KeyAccessType.AccessType_Read)]
DJICameraConnection,
```

**Fields:**
- `value`: u32 command identifier (e.g., `16777217` = `0x01000001`)
- `data_type`: Parameter type (DJILongParamValue, DJIStringParamValue, etc.)
- `access_type`: Read / Write / Action / combination

### Categories (276 total)

| Category | Count | Examples |
|----------|-------|----------|
| RobomasterSystem | 71 | Game state, HP, bullets, skills, abilities |
| Camera | 31 | Photo, video, zoom, SD card, format |
| MainController | 31 | Virtual stick, chassis speed, IMU calibration |
| Gimbal | 20 | Rotation, attitude, calibration |
| Vision | 16 | Detection, tracking, laser position |
| WiFiLink | 12 | SSID, password, channel, SNR |
| Armor | 11 | Firmware versions, reset ID |
| SDRLink | 7 | Bandwidth, frequency, dual-freq |
| ESCFirmware | 4 | Motor firmware versions |
| AirLink | 4 | Connection, signal quality, country code |
| Perception | 3 | Marker detection |
| RemoteController | 1 | Connection status |
| Other | 65 | WaterGun, InfraredGun, Battery, GamePad, Claw, Arm |

### Event Types (20 total)

The native `unitybridge` library uses event codes to dispatch commands:

```csharp
public enum DJIUnityEventType {
    SetValue = 0,           // Set a parameter
    GetValue = 1,           // Read a parameter
    GetAvailableValue = 2,  // Get cached value
    PerformAction = 3,      // Execute an action
    StartListening = 4,     // Subscribe to updates
    StopListening = 5,      // Unsubscribe
    Activation = 6,
    LocalAlbum = 7,
    FirmwareUpgrade = 8,
    Connection = 100,       // Connection management
    Security = 101,
    PrintLog = 200,
    StartVideo = 300,       // Video streaming
    StopVideo = 301,
    Render = 302,
    GetNativeTexture = 303,
    VideoTransferSpeed = 304,
    AudioDataRecv = 305,
    VideoDataRecv = 306,
    NativeFunctions = 500
}
```

### Command Flow (abstraction levels — do not confuse them)

1. **C# layer** calls `DJIUnityBridge.SendEvent(event, data, tag)` with a
   `DJIKeys` parameter key (e.g. `0x08000004`).
2. **Native bridge** (`unitybridge.dll`) translates the parameter key into
   SDK wire commands — this mapping is internal to the C++ RDK and is *not*
   a simple bit reinterpretation.
3. **SDK** sends v2 frames over UDP port 10607 to the robot.

---

## 2. Android APK Command Extraction

### Source
- **APK**: `android_apk/RoboMaster_1.2.0_APKPure.apk` (426 MB)
- **Extraction**: `out/apk/lib/arm64-v8a/libunitybridge.so`
- **Analysis**: `out/apk_re/app_commands.json` — 112 named commands (from 1645 total pairs)

### Command Structure
The Android native library builds command keys as:

```assembly
mov wD, #0xIISS    ; cmd_set in low byte
movk wD, #TT, lsl 16  ; cmd_id in high word
```

Resulting u32 little-endian bytes: `01 <cmd_set> <cmd_id> <flag>`

### Attribution Rules
A MOVZ/MOVK pair counts as a command key **only** when:
- It sits inside a symbol in `dji::`, `UnityBridge::`, or `json_dto::` namespaces
- FFmpeg and protobuf code produce look-alike constants (excluded)

### Results
- **112 named commands** (75 with SDK names, 37 app-only)
- **1645 total command pairs** in the binary
- **Name match**: 10 exact, 9 partial, 56 differ from SDK naming

---

## 3. Network Discovery Protocol (STA Mode Fix)

### The Problem
When STA credentials are set manually via `wpa_cli`, the app cannot find the robot. The robot doesn't broadcast a hostname, and a registration step is skipped.

### The Solution: UDP Broadcast Discovery

The robot sends two beacons per broadcast tick (NOTES/21 §21.1, VERIFIED):
an **SN beacon (15 bytes, `char sn[15]`)** to UDP **40927** and an **RBI
(24 bytes, `RobotBoardcastInfo`)** to UDP **45678** (its `session_rport`).

**From `DJIConnectionController.cs`** (Windows app):

#### Robot Broadcast — RBI on UDP 45678
The app listens on **UDP 45678** (`RM_UDP_SERVER_PORT`) and receives the RBI:

```
Byte 0-1:   Magic 0x5A 0x5B (90, 91 decimal)
Byte 2:     Flags (bit 0 = IsPairing)
Bytes 3-5:  Reserved
Bytes 6-9:  IP address (4 bytes, network order)
Bytes 10-15: MAC address (6 bytes)
Bytes 16-23: AppID (8 bytes, ulong)
```

**Encrypted** with the robot's XOR keystream (`SimpleEncrypt`/`SimpleDecrypt`
are the same self-inverse routine; keystream for the 24-byte RBI derived in
NOTES/21 §21.1). The app-side check is `IsMyAppID(AppID)` + MAC match.

#### QR Code Pairing Flow (VERIFIED, `DJIConnectionController.cs:228` `GetQRMessage`)

**Direction: the phone generates and displays the QR; the robot scans it.**
`ViewRMConnectionMobileNew.cs` calls `GetQRMessage(password)` →
`UpdateQRCode()` → renders into `QRCodeImage`. The robot firmware decodes it
(`decode_qrcode`, `net_wifi_qrcode_config_sta` in `dji_network`).

QR payload (plaintext layout, before `DJICommonAlgorithm.SimpleEncrypt` +
Base64 — field order per the code, NOT the order in earlier drafts):

| Offset | Field | Size |
|--------|-------|------|
| 0 | Flags u16 LE: `(HasBSSID << 11) \| (passwordLen << 6) \| ssidLen` | 2 |
| 2 | AppID u64 LE (`BitConverter.GetBytes(ulong)`) | 8 |
| 10 | Country code (UTF-8) | var |
| … | SSID (UTF-8) | `ssidLen` |
| … | Password (UTF-8) | `passwordLen` |
| end | BSSID, only if `HasBSSID` | 6 |

Flow:

1. Phone shows QR (SSID/password/AppID/country, optional BSSID).
2. **Robot scans/decodes the QR** → joins the WiFi network, learns the
   AppID, `prefer.session_id` / `prefer.session_rport` get set from the
   QR TLV (else default 45678).
3. Robot starts its broadcast session: SN beacon to UDP **40927**, RBI to
   UDP **45678** (NOTES/21 §21.1).
4. **App listens** on UDP **45678** (`RM_UDP_SERVER_PORT`) → receives the
   encrypted RBI → `SimpleDecrypt` → checks `IsMyAppID(AppID)` and MAC.
5. **Pairing**: if the broadcast says `IsPairing` and the AppID matches, the
   app sends its ACK to UDP **56789** (`RM_UDP_CLIENT_PORT`).
6. **Connection**: robot stops the pairing broadcast; SDK session on port
   10607 (`SendEvent(Connection, …, 10607uL)`).

#### Why Manual `wpa_cli` Fails (root cause per NOTES/21 — firmware-verified)

The decisive miss is **not** merely a missing AppID. The robot's beacon
timer (`net_start_session_broadcast_timer` → `net_broadcast_session` @
`0x11e89`) is started **only from `wifi_sta_connected_state_enter`**, which
runs on the `dji_network`-forked supplicant when *its own* SME completes the
STA join. A manual `wpa_cli` join never fires that path, so
`net_info->broadcast_session` stays 0 and **every** `net_broadcast_session`
call returns `0x11` — zero beacons, on 40927 and 45678 alike.

On top of that, the manual path leaves `prefer.session_id` empty and
`session_rport` unset, so even a forced beacon would lack the pairing
identity the app matches on.

### Workaround for Manual STA Setup

**Option 1**: Use QR code pairing (recommended)
- Phone displays the QR; the robot scans it, learns SSID/password/AppID,
  and its supplicant path sets `broadcast_session` → beacons start (40927 + 45678)

**Option 2**: Manually configure WiFi via commands (VERIFIED from ViewWiFi.cs)
- Set SSID: `SetValueForKey(DJIKeys.DJIWiFiLinkSSID, ...)`
- Set password: `SetValueForKey(DJIKeys.DJIWiFiLinkPassword, ...)`
- Trigger reboot: `performAction(DJIKeys.DJIWiFiLinkReboot, ...)`
- **This is how the app configures WiFi!** The robot needs to reboot after changes.
- Caveat: this routes through `dji_network`'s own config path, which is what
  fires the SME/supplicant events the manual `wpa_cli` recipe misses — but
  `session_id` still won't be set, so pairing-identity matching may still not
  succeed without the QR TLV.

**Option 3**: Connect directly by IP
- Bypass discovery entirely
- Connect to robot's IP on port 10607
- The SDK session itself needs no beacon; only *discovery* does

### Connection Setup Flow (VERIFIED from DJIConnectionController.cs)

**Abstraction level:** this is the C#→native *bridge* interface
(`DJIUnityEventType.Connection` subtypes), **not** wire protocol. The bridge
translates it into SDK session setup on UDP 10607:

```csharp
// Step 1: Initialize connection listener
event.Reset(DJIUnityEventType.Connection, 0u);
SendEvent(event);

// Step 2: Set target IP/host
event.Reset(DJIUnityEventType.Connection, 2u);
SendEvent(event, targetIP, 0uL);

// Step 3: Set port (always 10607)
event.Reset(DJIUnityEventType.Connection, 3u);
SendEvent(event, 10607uL, 0uL);

// Step 4: Start listening
event.Reset(DJIUnityEventType.Connection, 0u);
SendEvent(event);
```

**To stop connection**: Send `Connection` with subtype 1 (no host).

---

## 4. Key Command Mappings

> All values below are **C# parameter-API keys** (`module << 24 | index`),
> not wire `(cmd_set, cmd_id)` pairs.

### Connection Management
- **DJIAirLinkConnection** (`0x07000001`): Check if robot is connected
- **DJICameraConnection** (`0x01000001`): Camera connection status
- **DJIMainControllerConnection** (`0x02000001`): Main controller connection

### WiFi Configuration
- **DJIWiFiLinkFirmwareVersion** (`0x08000001`): Read firmware version
- **DJIWiFiLinkDebugInfo** (`0x08000002`): Read debug info
- **DJIWiFiLinkMode** (`0x08000003`): WiFi mode (AP/STA), Read
- **DJIWiFiLinkSSID** (`0x08000004`): Read/write SSID
- **DJIWiFiLinkPassword** (`0x08000005`): Read/write password
- **DJIWiFiLinkReboot** (`0x0800000A`): Action — reboot after WiFi changes

### Virtual Stick (Chassis Control)
- **DJIMainControllerVirtualStick** (`0x02000004`): Send virtual stick commands (Action)
- **DJIMainControllerVirtualStickEnabled** (`0x02000005`): Enable/disable virtual stick

### Camera Control
- **DJICameraStartShootPhoto** (`0x01000003`): Take photo (Action)
- **DJICameraStartRecordVideo** (`0x01000006`): Start recording (Action)
- **DJICameraStopRecordVideo** (`0x01000007`): Stop recording (Action)

---

## 5. Files Generated

| File | Purpose |
|------|---------|
| `out/winapp_commands.json` | 276 Windows parameter-API keys (NOT wire pairs) |
| `out/apk_re/app_commands.json` | Android: 112 attributed commands + 1645-pair census |
| `out/wire_inventory.json` | 35 wire pairs actually seen in `captures/app_all.pcap` |
| `out/winapp_native_commands.json` | Windows native key-shaped immediates (unattributed, low confidence) |
| `out/unified_commands.json` | **Unified wire-level table** — SDK names × wire × Android × Windows |
| `out/winapp_decompiled/` | Full decompiled C# source (1002 files) |
| `tools/extract_win_commands.py` | C# key extraction script |
| `tools/extract_win_native_commands.py` | Native DLL immediate scan |
| `tools/cross_reference_commands.py` | Builds `unified_commands.json` from all sources |

---

## 6. Next Steps

### For 3DS Client Fix
1. **AP Mode**: robot is at `192.168.2.1`; note `max_num_sta=1` — the 3DS can
   only join `RMS1-<sn>` while no phone holds the connection
2. **STA Mode**:
   - Option A: QR pairing via the official app (robot then beacons on 40927/45678)
   - Option B: runtime manual IP entry (home router DHCP moves the lease)
   - Option C: listen on UDP 45678 for the RBI (works only if the robot's
     `broadcast_session` was enabled — i.e. QR/dji_network path, not `wpa_cli`)

### For Command Implementation
- Use `out/unified_commands.json` (wire-level) as the authoritative table;
  `out/winapp_commands.json` is the app's parameter surface only
- Wire pairs verified on the air: `01/04` RM_CONTROL @34 Hz (virtual stick),
  `00/01` GET_DEVICE_VERSION, `02/34` SET_ZOOM_PARAM, `02/54` SET_CAMERA_TIME …
- 8 wire pairs remain SDK-unnamed (`02/e4`, `3f/03`, `3f/0e`, …) — see NOTES/18 §5

---

## 7. Verification Status

- **VERIFIED**: Windows command extraction (276 parameter-API keys read from decompiled code)
- **VERIFIED**: QR generation direction (app displays, robot scans — `ViewRMConnectionMobileNew.cs` + firmware `decode_qrcode`)
- **VERIFIED**: QR payload layout (`GetQRMessage`, `DJIConnectionController.cs:228`)
- **VERIFIED**: STA root cause (NOTES/21: `broadcast_session` gate + supplicant SME path; firmware-verified)
- **VERIFIED**: RBI de-obfuscation on the app side uses the same XOR keystream
  (`DJIRobotBroadcastMessage` calls `DJICommonAlgorithm.SimpleDecrypt` before checking
  `data[0]==90 && data[1]==91`, i.e. the decimal literals of the `5a 5b` beacon magic — NOTES/21
  §21.7; the firmware/app keystream identity proof is in §21.7 too)

---

## 8. The `.dji0` section — decryption attempt, 2026-12-09 (NEGATIVE RESULT)

`unitybridge.dll` was extracted from the Inno installer with `innoextract -d win_exe/extracted
-I "app/RoboMaster_Data/Plugins/unitybridge.dll"` (13 MiB PE, 9 sections). Section map:
`.text 0x9b0020`, `.rodata`, `.rdata 0x2406f8`, `.data`, `.pdata` (0x50418), `_RDATA`,
**`.dji0` (vaddr 0xffd000, size 0x50bc8)**, `.reloc`, `.rsrc`.

What was tested on the raw `.dji0` bytes:

- **Not the DJI XOR keystream.** Applying the firmware/app `encode` stream (key=7,
  `key = ~((key+7)^0x4d)`) produces high-entropy output identical in character to the ciphertext.
- **Not a repeating-key XOR of `.rdata` or `.data`.** Byte-wise XOR against both sections yields no
  constant or short-period key (top XOR bytes 0x00/0x11/0x80 only, i.e. plaintext-ish coincidence).
- **Not block-ECB of a small table.** 16-byte blocks are essentially all unique (only 3 zero blocks).
- **No zlib stream, no .NET `BSJB` metadata magic, no in-image pointers** in the first 0x7b0 bytes.
- Byte distribution is uniform-ish (256 unique values, 84k zero bytes = padding tail).

Structural clue: PE data directory 3 (the exception/`.pdata` directory) declares
`rva 0xffd7b0, size 0x50418` — i.e. it points **into `.dji0`** (0x7b0 bytes past its start) with
exactly the `.pdata` section's size. So the real exception table — the thing that would give
function-level attribution for the native immediate scan — lives inside the encrypted section, and
the visible `.pdata` section is the decoy. Decryption is done by loader/bridge code at runtime; no
static key was found in the file.

**Conclusion:** function-level attribution of `out/winapp_native_commands.json` stays blocked. The
Android `libunitybridge.so` census (112 attributed pairs, NOTES/23 §3) is the working alternative,
and `out/unified_commands.json` remains the authoritative wire table.
- **NOT WIRE-LEVEL**: the DJIKeys→wire-command mapping inside `unitybridge` — use `out/unified_commands.json` for wire pairs