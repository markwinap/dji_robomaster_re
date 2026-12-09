# 21 — How the robot announces itself on a LAN, and what a manual `wpa_cli` setup skips

Session 2026-12-07. Everything here is **static evidence from the firmware backup only** — the robot
was not attached over adb for this note. Target: `robomaster_backup/system/bin/dji_network`
(ARM32, ET_DYN, 100 % Thumb-2, **not stripped, full DWARF**). Tooling:
[`../tools/dji_network_re.py`](../tools/dji_network_re.py) (`syms/find/str/xref/dis/disall/hex/ports`),
dumps in `../out/dji_network_re/` — `disall.txt` is the annotated whole-binary dump that every
address below was read out of. Labels are the usual: **VERIFIED** = read off the instructions,
**INFERENCE** = the instructions imply it but one link is unproven, **GUESS** = plausible, unproven.

Address convention: function addresses are quoted as they appear in `disall.txt` headers (the ELF
symbol value, Thumb bit set) **or** as the real branch target, depending on which was read off the
disassembly; the two differ by 1. Instruction addresses and string offsets are exact.

The question: in STA mode on a home router, the official app finds the robot with nothing installed
on the robot. What is the beacon, and why does the hand-rolled
`wpa_cli add_network / enable_network / save_config` recipe
([`../README.md`](../README.md) "Connect device to WiFi (station mode helper)") leave the robot dark?

Short answer: **the beacon is a UDP broadcast that `dji_network` only emits from a timer, and that
timer is only started by the Wi-Fi state machine reaching `wifi_sta_connected`.** A manual
`wpa_cli` association never enters that state machine, so the robot never sends a single discovery
packet — and even if it did, two persisted preference flags (`fw`, `dhcpc`) and the pairing id
(`session_id`) would still be wrong.

---

## 21.1 The beacon itself — `net_broadcast_session` @ `0x11e89` (VERIFIED)

`net_wifi_config.c:0x58d–0x5e5`. One call = one discovery cycle. Dump:
`out/dji_network_re/net_broadcast_session.txt`.

Gate, first instruction group:

```
if (net_info->prefer.fw != 2)          return 0x11;      // prefer @ net_info+0x340
if (net_info->broadcast_session == 0)  return 0x11;      // u8 @ net_info+0x39d
```

Then, on every pass:

| step | call | detail |
|---|---|---|
| 1 | `get_intf_ip_addr("wlan0", …)` @0x16ac4 | our IPv4 on the STA interface |
| 2 | `get_intf_broadcast_ip_addr("wlan0", …)` | the interface **broadcast** address |
| 3 | `get_sockaddr(bcast, 40927)` @0x2648 | dest #1 (`0x9fdf`) |
| 4 | `get_sockaddr(bcast, prefer.session_rport)` | dest #2 — default **45678** (`0xb26e`) |
| 5 | `socket_udp_listen(56789)` @0x2654 | the robot's own socket, `0xddd5` |
| 6 | `setsockopt(fd, SOL_SOCKET=1, SO_BROADCAST=6, &one, 4)` | required for `255.255.255.255` |
| 7 | `sendto(fd, g_sn_buf, 0xf, 0, &bcast:40927, 16)` | **SN beacon** |
| 8 | `memset(sp+0x100,0,0x101)`; `pack_rbi(net_info, sp+0x100)`; `sendto(fd, sp+0x100, len, 0, &bcast:session_rport, 16)` | **RBI beacon** |
| 9 | pairing branch, only if `get_in_pair()` (see 21.3) | `recv()` on the same fd |
| 10 | `socket_close(fd)` on every path | so the beacon re-binds each cycle |

Error strings that pin this down: `"socket send python sdk info error %s, %d"`,
`"socket send error %s, %d"`, `"get udp socket addr failed %s\n"`,
`"create udp client socket error %s"`, `"recv: zero length app id"`,
`"send zero length app id, app won't response"`, `"recv: connect with app session_id %s"`.
Return codes `0x51/0x52/0x54/0x55/0x56` per failure branch, `0x11` for the gate.

### Two payload layouts (VERIFIED from DWARF + `pack_rbi`)

`PythonSdkBoardcastInfo` (`net_wifi_config.h:101`, size `0x0f`) — the 40927 beacon:

| off | field |
|---|---|
| 0x00 | `char sn[15]` — filled by `sn_init` @0xff01, log `"get robot sn for python SDK: %s"` |

`RobotBoardcastInfo` (`net_wifi_config.h:99`, size `0x18`, **packed** — the `uint32_t` bitfield sits at
offset 2) — the `session_rport` beacon, built by `pack_rbi` @0x11c11
(dump `out/dji_network_re/pack_rbi.txt`):

| off | field | source |
|---|---|---|
| 0x00 | `magic_1` = `0x5a` | `movs r0,#0x5a` @0x11c22 |
| 0x01 | `magic_2` = `0x5b` | `movs r1,#0x5b` @0x11c24 |
| 0x02 | bitfield container, packed `uint32_t` little-endian: bit0 `isPairing`, bit1 `isConnected`, bits 16-31 `reserved` | `bfi` from `get_in_pair()` @0x11c34 and `get_sw_lost()^1` @0x11c46 |
| 0x06 | `ip[4]` | `get_intf_ip_addr("wlan0")` |
| 0x0a | `mac[6]` | same call, second out-param |
| 0x10 | `appid[8]` | `sscanf` of `prefer.session_id` (`char[17]` @ net_info+0x35c) |

Then `bl encode` @0x11bf1 with `r1 = 0x18` (dump `out/dji_network_re/encode.txt`) — VERIFIED, it is a
17-instruction XOR stream, self-inverse, so the same routine decodes:

```
key = 7
for i in 0..len-1:
    buf[i] ^= key
    key = ~(((key + 7) & 0xff) ^ 0x4d) & 0xff
```

For the 24-byte RBI the keystream is
`07 bc 71 ca 63 d8 6d c6 7f 34 89 22 9b 10 a5 1e 97 2c 81 3a f3 48 fd b6`.
Example: `5a 5b 03 00 c0 a8 01 32 aa bb cc dd ee ff 31 32 33 34 35 36 37 38`
→ `5d e7 72 ca a3 70 6c f4 d5 8f 45 ff 75 ef 94 2c a4 18 b4 0c c4 70`.
**INFERENCE:** the app de-obfuscates with the same routine before matching `0x5a 0x5b`.

### The pairing handshake (VERIFIED)

Only when `get_in_pair()` is true: if `prefer.session_id[0] == 0` it logs
`"send zero length app id, app won't response"` and skips; otherwise
`socket_set_rcvtimeout(fd, 1000)` then `recv(fd, buf, 0x11, 0)`, retried only while `errno == EINTR`
(`== 4`). Success → `"recv: connect with app session_id %s"` → `set_pair_success(str, net_info)`
@0x11b51, which does `0x16f30(net,2,0)` (the app-facing wifi-config status notify),
`set_user_preference(&prefer)` @0x10459, `set_in_pair(net, 0)` @0x17881.

**So the robot's reply socket is UDP 56789 on the interface broadcast address** — the app answers to
the broadcast address it heard the beacon from, and the robot `recv()`s on the socket it bound to 56789.

---

## 21.2 Who turns the beacon on — one flag, one timer (VERIFIED)

`net_start_session_broadcast_timer` @0xea2d (`out/dji_network_re/net_start_session_broadcast_timer.txt`):

```
duss_osal_timer_destroy(net_info->session_broadcast_timer)   // @ net_info+0x804
log "starting session broadcast timer"
strb  #1, [net_info, #0x39d]                                 // broadcast_session = 1
duss_osal_timer_create(&out, name "session_broadcast_timer",
                       cb = GOT[0x24d84], arg = net_info,
                       period = 0x7a120 /* 500000 */, 0, 0)
```

`GOT[0x24d84]` resolves through `.rel.dyn` to `0x11e89` = **`net_broadcast_session`** — the callback
is not a guess, it is the relocation. Period unit is not stated anywhere; **INFERENCE: µs → 0.5 s.**

`net_suspend_session_broadcast_timer` @0xed8d clears `@0x39d`.

Callers, from the annotated dump:

| caller | site |
|---|---|
| `wifi_sta_connected_state_enter` @0x6719 | 0x67b2 |
| `net_wifi_qrcode_config_sta` @0x1299d | 0x13194 |
| suspend: `wifi_sta_connected_state_exit` 0x686e, `wifi_sta_disconnected_state_enter` 0x6b00, `net_wifi_mode_config` 0x1378e |

There is **no other** producer of the flag. `ports` over the whole binary plus a scan of every
`get_sockaddr` / `socket_udp_listen` / `bind` / `recvfrom` site found exactly three UDP ports in
`dji_network`: **40927** (SN beacon dest), **45678** (default `session_rport`, RBI dest),
**56789** (robot's bound socket). The only other socket in the binary is the Unix socket
`/hdvt/hdvt_wifi_socket` (`sdr_init_monitor` @0x13a45). So there is no second discovery channel.

---

## 21.3 The chain from a file on disk to a beacon (VERIFIED, link by link)

1. `main` @0x2ac1 → `load_user_preference(&prefer)` @0x10721 parses
   `/data/misc/wifi/preference.conf` (path string @0x1e81d) with keys
   `fw= 11pkey= user_cap= upgrade_chnl= dhcpc= session_id= smart_ch= chnl_lock= manual_chnl=
   acs_cap5g1= acs_only5g= session_rport=` (.rodata 0x1e4a2–0x1e513).
2. `main` @0x2d1e–0x2d2e: `if (prefer.fw == 2) { prefer.dhcpc = 1; net_info.dhcpcd_started = 1; }`
   (`str.w r2,[r6,#0x358]`, `strb.w r2,[r6,#0x7b8]`). **A robot whose `fw` is not 2 boots with
   `dhcpc = 0`.**
3. `net_start_sme` @0x3c3d registers every state and starts the SME in
   `wifi_ap_disabled_state` — the initial state is **not** chosen from `fw`.
4. `wifi_ap_disabled_state_enter` @0x468d is where `fw` picks the branch:
   `r2 = net_info->prefer.fw` (`ldr.w r2,[r4,#0x340]` @0x47e4), `cbz` / `cmp r2,#2`, then the SME
   transition helper @0x19a18 (`sme.c:0xb6`) with the state object held in a GOT slot:

   | `fw` | GOT slot | state |
   |---|---|---|
   | 2 | `0x24d0c` | **`wifi_sta_enabled_state`** |
   | 1 | `0x24cfc` | `wifi_11p_enabled_state` |
   | 0 | `0x24cb0` | `wifi_ap_enabled_state` |

   Same test repeated at 0x479e, 0x48c2, 0x4938. The slot map is not guessed: `net_start_sme`
   @0x3c3d calls `0x19954(name, enter, exit, processmsg)` (a `malloc(0x94)` + name `memcpy`) once per
   state and stores the result through the holder slot, while the neighbouring slots hold the three
   function addresses as absolute `R_ARM_RELATIVE` relocs — `GOT[0x24d04] = 0x63c1` =
   `wifi_sta_enabled_state_enter`, `GOT[0x24d14] = 0x6719` = `wifi_sta_connected_state_enter`,
   `GOT[0x24d18] = 0x68b5` = `wifi_sta_connected_state_processmsg`. So the `fw` values are exactly
   the words the mode-name helper @0x10434 prints: **0 = `11n` (AP), 1 = `11p`, 2 = `station`**
   (strings @0x1e36e / 0x1b37f / 0x1b383).
5. `wifi_sta_enabled_state_enter` @0x63c1 → `wifi_start_sta` @0x5fb9:
   `fork()` then in the child
   `execl("/system/bin/wpa_supplicant", "wpa_supplicant", "-iwlan0", "-Dnl80211", "-c", <conf>, NULL)`
   (strings @0x1baeb/0x1bb06/0x1bb0e/0x1bb18). Logs `"wpa_supplicant %d already started"`,
   `"wpa_supplicant %d started successfully"`, `"fork failed (%s)"`, `"wpa_supplicant execl failed: (%s)"`.
   If it fails, the parent logs `"fail to start wpa_supplicant"` and calls **`exit()`** (0x64d6).
   The conf is `/data/misc/wifi/wpa_supplicant.conf` (@0x1e7d6), written by
   `set_wpa_supplicant_config` @0x10309. Its callers are the RC/11p paths (`update_rc_info` @0x6215,
   `net_ack_do_wifi_mode_switch` @0x7dd1, `net_evt_set_rc_info` @0x7f99, `net_query_rc_info`
   @0x157fd), `regenrate_wlan_configs` @0x11381, and `net_wifi_qrcode_config_sta` @0x1299d (the QR
   path writes the conf itself, call site 0x131b2). `regenrate_wlan_configs` is itself called from
   `net_evt_reset_wifi_config` @0x7db5, `reset_wlan_config` @0x1151d and `net_load_cc_code` @0x118e9.
   `set_user_preference` @0x10459 does **not** touch the supplicant conf: it writes `preference.conf`
   and logs `"set user preference: %s"` (@0x1e40b) via the mode-name helper @0x10434
   (`11n` / `11p` / `station`, which is how `fw` is spelled in the logs).
6. `wifi_monitor_task` @0xda89 (`net_wifi.c`) is the wpa_supplicant **ctrl-socket** event reader:
   `"ctrl socket: %s"`, `CTRL-EVENT-SCAN-RESULTS`, `Associated with`, `"Connection to %s"` →
   `"ctrl socket: rc connect"` → `net_sme_send_event(net, 2)` @0xe3a0, `CTRL-EVENT-DISCONNECTED`,
   `AP-STA-CONNECTED/DISCONNECTED`, `"pre-shared key may be incorrect"`,
   `"reject due to mismatch with WPA/WPA2"`. `wifi_connect_to_supplicant` @0xb8f1 does the
   `wpa_ctrl_open()` (falling back to a `socketpair()` if the path is empty).
   **INFERENCE:** the STA ctrl path is the literal `/data/misc/wifi/sockets/wlan0` (@0x1cd64, sitting
   right after `/data/misc/wifi/hostapd/wlan0` @0x1cd46); the conf sets
   `ctrl_interface=/data/misc/wifi/sockets`. The literal has no direct `adr` xref — it is reached
   through the monitor ops table, so the exact wiring is inferred, not read.
7. Those events drive the SME into `wifi_sta_connected_state`, whose `enter` @0x6719
   (`wifi_sta_states.c:0xd9`) is the last gate before the beacon:

   ```
   00006774  bl  #0x15a14             ; net_get_in_ftp_transition()  (flag @ net_info+0xa40)
   00006778  cbz r0, #0x6788          ; 0 -> normal path below; non-zero -> the branch after it
   0000677c  bl  #0x157c4             ;   net_stop_wait_rc_connection()
   00006782  bl  #0x15d54             ;   net_monitor_sys_upgrade(), then b #0x67c8 = return 0
   0000678c  ... "Wifi Connected (STA)" (@0x1bc38) via 0xee1c, which logs "Network State Changed: "
   00006792  ldr.w r0, [r4, #0x358]   ; prefer.dhcpc
   00006796  cbz r0, #0x67c8          ; == 0 -> skip dhcpcd AND all four timers, return 0
   00006798  ldrb.w r0, [r4, #0x7b8]  ; dhcpcd-already-started flag
   0000679c  bl  #0x17554             ; net_wifi_run_dhcpcd
   000067a8  ... on failure: strh #0x302, [r4, #0xac6]   ; u16 status/error field
   000067b2  bl  #0xea2c              ; net_start_session_broadcast_timer  <-- beacon starts here
   000067b8  bl  #0xe75c              ; lqi_sched_timer
   000067be  bl  #0xe8c4              ; mac_stat_timer
   000067c4  bl  #0xe978              ; interf_timer
   ```

   So **`dhcpc == 0` costs both the lease and the beacon**, and an FTP upgrade in progress costs the
   same four timers.

`prefer.dhcpc` (net_info+0x358) is written in exactly five places: `main` @0x2d2a,
`wifi_sta_enabled_state_enter` @0x64ec, `wifi_sta_connected_state_processmsg` @0x69c8,
`net_wifi_qrcode_config_sta` @0x13146 (`movs r7,#1`), `net_wifi_mode_config` @0x1379c.

And the pairing path closes the loop — `wifi_sta_connected_state_processmsg` @0x68b5, the
`"pair ok"` branch at `wifi_sta_states.c:0x11b`:

```
000069b8  bl #0x17880            set_in_pair(net, 0)
000069c0  bl #0x16420            led_ctrl(net, 2)
000069c4  movs r0, #1 ;  movs r3, #2
000069c8  str.w r0, [r4, #0x358] prefer.dhcpc = 1
000069cc  str.w r3, [r4, #0x340] prefer.fw    = 2
000069d0  add.w r0, r4, #0x340
000069d4  bl #0x10458            set_user_preference(&net_info->prefer)   // persists preference.conf
```

**That is the whole trick: the pairing handshake is what makes `fw=2`/`dhcpc=1` permanent.**

---

## 21.4 The five things that must be true, and where each comes from

| # | condition | where checked | who sets it |
|---|---|---|---|
| 1 | `prefer.fw == 2` | `net_broadcast_session` gate; `wifi_ap_disabled_state_enter`; `main` | `wifi_sta_connected_state_processmsg` "pair ok"; `net_wifi_mode_config` @0x13798 (`prefer.fw = req_mode`); QR path |
| 2 | `prefer.dhcpc != 0` | `wifi_sta_connected_state_enter` (skips dhcpcd **and** the timers) | `main` (only if `fw==2`), the four sites in 21.3 |
| 3 | `net_info.broadcast_session != 0` | `net_broadcast_session` gate | only `net_start_session_broadcast_timer` |
| 4 | SME actually in `wifi_sta_connected` | everything above | wpa ctrl-socket events via `wifi_monitor_task` |
| 5 | `prefer.session_id` non-empty, `prefer.session_rport` matching the app | `"send zero length app id…"`; dest port of beacon #2 | QR path / pairing; `session_rport` from the QR TLV, else `45678` |

`session_rport` provenance (VERIFIED, `net_wifi_qrcode_config_sta` @0x12e8e–0x12ed8): if
`decode_qrcode[1] & 0x10` the port is a big-endian `u16` inside the QR TLV
(`ldrh` then `add.w r6, lr, r0, lsl #8`), otherwise `movw r6,#0xb26e` = **45678**; stored at
`net_info+0x394` = `prefer.session_rport`.

---

## 21.5 What the manual `wpa_cli` recipe skips

Running `wpa_cli -i wlan0 add_network / set_network / enable_network / save_config` by hand
associates the interface and gets a link. It does **none** of the following:

1. **No SME event.** `dji_network` learns about association only by reading the wpa_supplicant ctrl
   socket (`wifi_monitor_task`). If your `wpa_cli` session talks to a different ctrl path than the
   one the monitor opened, or if `wpa_supplicant` was started by you rather than by `wifi_start_sta`,
   the SME stays wherever it was — `wifi_sta_connected_state_enter` never runs, so
   `broadcast_session` is never set and **no beacon is ever sent**. This is the single decisive miss.
2. **`prefer.fw` is not 2.** Nothing in the recipe writes `preference.conf`. If `fw` is 1/0 the
   `net_broadcast_session` gate returns `0x11` on every call even if the timer were running, and at
   boot the SME never picks `wifi_sta_enabled_state` in the first place.
3. **`prefer.dhcpc` is 0** whenever `fw != 2` at boot (`main` @0x2d24). With `dhcpc == 0`,
   `wifi_sta_connected_state_enter` skips `net_wifi_run_dhcpcd` **and all four timers** — so even a
   correct state machine produces no beacon and no DHCP lease.
4. **No IP / no broadcast address.** The beacon calls `get_intf_ip_addr` and
   `get_intf_broadcast_ip_addr` on `wlan0`; with no lease both fail and the `sendto`s are never
   reached. The firmware's own DHCP path is `net_wifi_run_dhcpcd` @0x17555 → `net_wait_dhcp` @0x17451
   (AP mode instead uses `busybox ifconfig wlan0 192.168.2.1 up` + `busybox udhcpd
   /etc/udhcpd_wifi.conf`).
5. **Your network block is not the one the firmware uses, and it gets rewritten.** The
   supplicant is started with `-c /data/misc/wifi/wpa_supplicant.conf`, and that file is
   regenerated from a fixed template (`ctrl_interface=/data/misc/wifi/sockets`, `fast_reauth=1`,
   `dot11RSNAConfigSATimeout=10`, `update_config=1`, `autoscan=periodic:1`, `filter_rssi=-75`,
   `country=%s`, then `network={ ssid="%s" key_mgmt=WPA-PSK proto=RSN auth_alg=OPEN
   pairwise=CCMP psk="%s" }`, open variant `key_mgmt=NONE`) by `set_wpa_supplicant_config`
   @0x10309 — from `net_wifi_qrcode_config_sta` @0x1299d, from `regenrate_wlan_configs` @0x11381
   (called by `net_evt_reset_wifi_config` @0x7db5, `reset_wlan_config` @0x1151d,
   `net_load_cc_code` @0x118e9) and from the RC/11p paths. The SSID/PSK it writes come from
   `net_info.wlan_config` (@+0x2b0: `ssid char[33]`, `psk char[64]` @+0x21, `alpha2 char[3]`
   @+0x61), never from your `wpa_cli` edits.
6. **`session_id` / `session_rport` stay empty/default.** With `session_id[0] == 0` the robot logs
   `"send zero length app id, app won't response"` — the RBI goes out but the app ignores it, because
   `appid[8]` at RBI+0x10 is what the app matches on.

---

## 21.6 Ranked fixes

**A. Ask the firmware to switch modes — DUML `07/0x3a` `SET_WORK_MODE` (best; it is the supported
lever).** `net_evt_set_work_mode` @0x83ad writes `net_info.req_mode` @0x3a4 (0x854c) and calls the
function pointer in `GOT[0x24d7c]` = `net_wifi_mode_config` @0x136f1 (`net_wifi_config.c:0x6bf–0x6d3`,
dump `out/dji_network_re/net_wifi_mode_config.txt`), which does:
`send_wifi_config_status_to_hdvt(net,1,2)` @0x1370a → mode dispatch on `req_mode` (`cmp r5,#1` →
event `0x13`=19, `#2` → `0xc`=12, `#0` → `0xb`=11, else `"net_mode: mode %d not support"`) →
suspend the broadcast timer @0x1378e → `ldr.w r3,[r4,#0x3a4]` / `str.w r3,[r4,#0x340]`
(`prefer.fw = req_mode`, 0x13798) and `str.w #1,[r4,#0x358]` (**`prefer.dhcpc = 1`**, 0x1379c) →
`net_sme_send_event` @0x137a4 → `set_user_preference` @0x137f0. That last call persists
`preference.conf` only — it does **not** rewrite `wpa_supplicant.conf`, so pair A with E.
Readiness predicate @0x165cc; refusal strings
`"net_mode: not ready for config"`, `"net_mode: mode switch msg same as current, skip"`.
Command definitions: `dji_sdk_src/robomaster/duml_cmdset.py` (07/0x39 GET, 07/0x3a SET,
07/0x3b `WIFI_CONFIG_BY_QRCODE`).

**B. Fake the persisted state and restart the daemon.** Write
`/data/misc/wifi/preference.conf` in the exact format `set_user_preference` emits (@0x1e372):
`fw=%d\n11pkey=%s\nuser_cap=%d\nupgrade_chnl=%u\ndhcpc=%d\nsession_id=%s\nsmart_ch=%d\n
chnl_lock=%u\nmanual_chnl=%u\nacs_cap5g1=%d\nacs_only5g=%d\nsession_rport=%d\n` — with
`fw=2`, `dhcpc=1`, a 17-char `session_id`, `session_rport=45678` — and also write
`/data/misc/wifi/wpa_supplicant.conf` from the template so `wifi_start_sta`'s `-c` file has your
SSID/PSK. Then restart `dji_network`: `main` pre-sets `dhcpc=1` + the dhcpcd flag,
`wifi_ap_disabled_state_enter` picks `wifi_sta_enabled_state`, and `wifi_start_sta` starts
`wpa_supplicant -iwlan0 -Dnl80211 -c …` itself. **Do not start your own `wpa_supplicant`** — the
monitor will not be attached to it. INFERENCE: with B correct, C happens by itself — the daemon's own
supplicant associates, the monitor sees it, and the timer starts.

**C. Get the state machine to `wifi_sta_connected`.** Either let the robot's own
`wpa_supplicant` associate (then `wifi_monitor_task` sees `"Connection to %s"` →
`net_sme_send_event(net,2)` @0xe3a0), or drive the SME directly with the same event the ctrl socket
would produce. Without this, `broadcast_session` stays 0 and nothing is transmitted — this is the
gate, not the ports.

**D. Reproduce the pairing handshake yourself** if you want `session_id` filled in legitimately:
listen on UDP 45678 for the RBI, then send the 0x11-byte reply to UDP **56789** at the broadcast
address with the app session id. `set_pair_success` @0x11b51 then persists it, and the
`"pair ok"` branch pins `fw=2`/`dhcpc=1`.

**E. Make sure there is a lease.** `net_wifi_run_dhcpcd` @0x17555 → `net_wait_dhcp` @0x17451 is the
firmware's own path; anything else that puts an address on `wlan0` also satisfies
`get_intf_ip_addr`, but only `dhcpc != 0` lets the timers start.

---

## 21.7 App-side confirmation — the app **listens** on 45678 (VERIFIED, 2026-12-09)

The earlier AArch64-immediate evidence (`0xb26e` twice in `libil2cpp.so`, no listener proof) is
superseded by the decompiled Windows app, which contains the same protocol implementation in C#:

- `out/winapp_decompiled/DJI/DJIConnectionController.cs`:
  `RM_UDP_SERVER_PORT = 45678`, `RM_UDP_CLIENT_PORT = 56789`;
  `mUDPServer = new DJIUDPServer(RM_UDP_SERVER_PORT)` (line 149).
- `out/winapp_decompiled/DJICore/DJIUDPServer.cs`:
  `m_ServerSocket.Bind(new IPEndPoint(IPAddress.Any, m_ServerPort))` (line 44) and
  `m_ServerSocket.EnableBroadcast = true` (line 46) — a real **listener on 45678**, not a
  unicast send to an advertised port.
- `DJIRobotBroadcastMessage(byte[])` (same file as `DJIConnectionController.cs`, lines 26–52):
  first runs `DJICommonAlgorithm.SimpleDecrypt(data)`, then requires `data[0]==90 && data[1]==91`
  (0x5a 0x5b after XOR decryption — the firmware beacon magic), `data.Length >= 24`,
  `IsPairing = data[2] & 1`, `IP = data[6..9]`, `MAC = data[10..15]`,
  `AppID = BitConverter.ToUInt64(data, 16)` — a byte-for-byte match of the firmware's 24-byte RBI
  (§21.1).
- Pairing ACK: `DJIConnectionController.cs:459-460` — `Send ACK To IP … With Data: AppID` via
  `mUDPServer.SendDataTo(mConnectingIP, RM_UDP_CLIENT_PORT /*56789*/, AppID bytes)`, matching the
  firmware's 56789 pairing-reply receiver (§21.1, §21.6).

**Keystream identity (VERIFIED).** The app decrypts with `DJICommonAlgorithm.SimpleDecrypt` /
`DJIAlgorithmImpl.SimpleDecrypt` (`out/winapp_decompiled/Internal/DJIAlgorithmImpl.cs`):
`b = (b + 7) ^ 0xB2`, key init 7. The firmware `encode` (§21.1) is `key = 7; buf[i] ^= key;
key = ~((key + 7) ^ 0x4D)`. Since `~x = x ^ 0xFF` and `0x4D ^ 0xFF = 0xB2`, the two are the same
self-inverse stream. The XOR-key-7 observation from the live capture is exactly this.

Note: `captures/app_all.pcap` is linktype 113 (Linux SLL, IP starts at byte 16), and it contains
only UDP 10607↔10608 — no 40927/45678 beacons were captured, so the packet-level evidence for the
RBI listener is the C# code above plus the prior on-robot `netstat`/beacon observations, not this
capture.

## 21.8 Resolved open questions (2026-12-09)

All three previously-unestablished static questions are now answered from the binaries:

### Timer period units — microseconds (VERIFIED)

Both timer worker paths in `libduml_osal.so` convert the descriptor period with the literal
`1000000` (raw word at `0x2264` and `0x2988` = 1000000):

- Interrupt-timer worker (`duss_osal_int_create` worker, objdump around `0x20cc–0x20de`):
  `sdiv/udiv r?, r5, #1000000` → quotient accumulated as `timespec.tv_sec` at `[r4+0x2c]`,
  remainder `× 1000` accumulated as `tv_nsec` at `[r4+0x30]`, then `clock_gettime(CLOCK_MONOTONIC)`
  (`0x2112`) and `clock_nanosleep(timer, &ts)` (`0x217a`).
- The `pthread_cond_timedwait` worker (`0x2830` region, mislabeled `duss_osal_msgq_send` by the
  nearest-PLT heuristic): same divide-by-1000000, `mla r6, #1000, remainder, ns` → ns timespec,
  `pthread_cond_timedwait` at `0x28f6`.

So a descriptor period `P` means `P µs`. `session_broadcast_timer`'s `0x7a120 = 500000` → **500 ms
= 2 Hz**, which matches the observed beacon rate on 40927. The `snr_sched_timer`, `mac_stat_timer`
and `interf_timer` use 1000000 → 1 s periods. (`lqi_sched_timer` uses a different literal.)

### SME event ids and the connected-state dispatch (VERIFIED)

From `wifi_parse_event` (net_wifi.c) string comparisons and event sends via `net_sme_send_event`
(`0x3bac`):

| wpa_supplicant string | SME event id |
|---|---|
| `CTRL-EVENT-CONNECTED` | `0xd` |
| `CTRL-EVENT-DISCONNECTED` | `0xe` |
| `pre-shared key may be incorrect` | error `0x35` (stored at `[r6+0xacc]`) |
| `reject due to mismatch with WPA/WPA2` | `0x36` |

The dispatcher filter (disall.txt ~`0x6644`) accepts event bits `0xa8c00` = {10, 11, 15, 17, 19}
plus `0xc00000` = {22, 23}, plus a separate bit-13 test (`lsls r0,#18; bpl`) — so **event 13
(`0xd`, CONNECTED) passes into `wifi_sta_connected_state_processmsg`, event 14 (`0xe`,
DISCONNECTED) does not** (it is handled from another state). Inside
`wifi_sta_connected_state_processmsg` (`0x68e0`) the handler is a TBB jump table over events 8–23:
events 8/10/15/17 dispatch the message (`0x19a18`), event 11 calls the QR decode routine (`0x5ef8`,
whose literal is `_size is error. decode_qrcode_size = %d`) then `sleep(1)` — the scan-QR path —
event 14 also dispatches, and the remaining ids fall through to a log-only default.

### The `wpa_ctrl_open` path argument (VERIFIED)

`wifi_init_monitor` (`0xbb71`) resolves both control sockets up front:
`r8 → "/data/misc/wifi/sockets/wlan0"` (STA supplicant ctrl, string at `0x1cd64`) and
`sb → "/data/misc/wifi/hostapd/wlan0"` (AP/hostapd ctrl, string at `0x1cd46`). A retry loop
(`usleep(500000)` between attempts, 10 tries) picks one by mode: `[r6+8] == 1` → AP path, else STA
path, and calls `wifi_connect_to_supplicant(ctx, path)` (`0xbc34`). Inside
`wifi_connect_to_supplicant` (`0xb8f0`), the arg `r1` is copied to `r5` and passed unchanged to
`wpa_ctrl_open` at `0xb9b0` (`mov r0, r5` at `0xb9ae`) — the socket path is the caller's, not a
hidden constant. A `socketpair` is also created per connection ("monitor pair socket init as %d %d").
`wpa_supplicant` itself is launched via `execl /system/bin/wpa_supplicant` (~`0x608a`).

## 21.9 Not established

- On-hardware confirmation of the above (robot not attached): `netstat -lu` on the robot showing the
  40927/45678 listeners, and a beacon capture on the AP interface.
