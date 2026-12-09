# DJI RoboMaster S1 — Reverse Engineering Notes

Core controller (model **XW607 / L1860**, board `XW607_AP_V4`) — headless Android 4.4.4
userspace on a Leadcore LC1860 SoC, running DJI's native service stack. No Java framework
(no zygote/system_server) — `init` + busybox + `dji_*` binaries only. Full root over ADB.

## Device identity

| Item | Value |
|---|---|
| Product | `full_xw607_dz_ap0002_v4` (model `L1860`, device `xw607_dz_ap0002_v4`) |
| Board | Leadcore L1860 EVB2, `board=XW607_AP_V4` (u-boot env) |
| Board SN | `159CG9B00504BN` (`board_sn` in /proc/cmdline) |
| Chip SN | `52bc7d40` |
| Board ID | `0xe6070105` |
| Hardware version | `Ver0606` |
| Android build | `4.4.4 KTU84Q userdebug test-keys`, built 2020-09-14 (jenkins@APServer01) |
| Kernel | Linux 3.10.62 SMP PREEMPT, gcc 4.7, built 2020-09-14 |
| Settings version | `152141` (`/data/rm_user_setting.json`) |
| Boot state | `production quiet` (production chip — ADB is NOT enabled by the boot script; it is switched on at runtime by the paired DJI app/Studio via the secure-debug DUML path, see *Debug gating & ADB enablement*) |
| amt state | `normal` (`/data/dji/amt/state`) |
| Hostname | `robomaster` — set at boot by the sitecustomize hook (kernel default was `localhost`; no `hostname` binary on device, read via `/proc/sys/kernel/hostname`) |

## ADB connection

### Enabling ADB on a production unit — VERIFIED procedure, do this first

A production S1 boots with **no `adb` in the USB gadget** (`start_dji_system.sh` only adds
it when `in_whitelist.sh` passes, and this unit has no whitelist `.sig` — see
*Debug gating & ADB enablement*). So after a cold boot `adb devices` is empty and the
gadget enumerates without ADB. The route that works on this unit is **not** the DAAK
secure-debug path (that password is rejected here) — it is the official app's
**DIY-programming Python runner**, which executes user code **as root** on the robot:

1. Put the robot in **AP mode** and join its network (`RMS1-cdf8d5` / `12341234`).
2. Open the DJI app, connect to the robot.
3. Go to **LAB → DIY programming → Python**.
4. Run this script in that editor:

   ```python
   def root_me(module):
       __import__ = rm_define.__dict__['__builtins__']['__import__']
       return __import__(module, globals(), locals(), [], 0)

   builtins = root_me('builtins')
   subprocess = root_me('subprocess')
   proc = subprocess.Popen('/system/bin/adb_en.sh', shell=True,
                           executable='/system/bin/sh',
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
   ```

   The DIY runner sandboxes `__builtins__`, but the imported SDK module `rm_define`
   still carries the **real** `__import__` in its globals — recovering it from there
   escapes the sandbox, and `subprocess` then runs as the runner's uid, which is root.
5. Plug USB to the host → `adb devices` shows `0123456789ABCDEF device`.

Verified live (2026-12-01): after running it, `/tmp/dji/secure_debug` is rewritten
(`NonSecurePrivilege` = `adb_en.sh`'s default level, i.e. called with **no argument**),
`init.svc.adbd` = `running`, `service.adb.root` = `1`, `service.adb.tcp.port` = `-1`
(USB only), `secure.debug` = `true`, and
`sys.usb.config` = `sys.usb.state` = `rndis,mass_storage,bulk,acm,adb`.

The interpreter it runs inside is visible the whole time as
`root 543 1 /data/python_files/bin/python` — a **root Python started at boot** by
`init.svc.dji_scratch` (`dji.scratch_service=1`), not a process the app spawns per
script. So this is arbitrary root code execution on the robot through the official app,
with no hardware mod and no signature bypass. It is also the reason `busybox devmem`
pinmux writes in `adb_en.sh` (which enable the debug UART) succeed.

> `adb_en.sh` writes `/tmp/dji/secure_debug`, which is under `/tmp` — expect it to be
> gone after a reboot, so re-run the script whenever ADB disappears.

### USB (primary)

USB composite gadget enumerates as **DJI `0x2CA3:0x001F`** (vendor "DJI", product "DJI",
serial `0123456789ABCDEF` — a dummy serial, same for every S1), exposing ADB + RNDIS
(boot script also supports `rndis,mass_storage,bulk,acm` configs):

```bash
adb devices -l
# 0123456789ABCDEF  device  usb:...  product:full_xw607_dz_ap0002_v4  model:L1860  transport_id:1

adb shell                        # single device attached: direct
adb -s 0123456789ABCDEF shell    # explicit target (uid=0 root, no su needed)
```

If the device shows `unauthorized`/`offline` or doesn't attach:

```bash
adb kill-server && adb start-server
adb devices -l                   # re-enumerate
# verify enumeration on macOS:
ioreg -p IOUSB -l -w0 | grep -A1 '"USB Product Name" = "DJI"'   # idVendor 11427 (0x2CA3), idProduct 31 (0x001F)
```

> `adb connect` is TCP/IP-only — for USB just use `adb devices` / `adb -s <serial>`.
> The gadget also exposes RNDIS (`rndis0` on device = 192.168.42.2), but **macOS has no
> RNDIS driver** — no USB network interface appears on the Mac. Use `adb forward`
> (see SSH below) or WiFi for IP access over USB.

### Wireless ADB (once robot is on a LAN)

```bash
adb connect 192.168.1.58:5555
adb devices -l
adb disconnect 192.168.1.58:5555   # drop TCP transport
```

> Device shell is minimal busybox: no `head`/`tail`/`find`/`strings`/`uname`.
> Pipe through Mac-side tools, or `adb pull` and inspect locally.
> Beware: `cat /dev/block/...` hangs (raw partition dump).

## SSH access (dropbear, starts at boot)

**Server**: dropbear **v2024.85**, custom Android build with prefix `/data/dropbear`
(host keys, pidfile, and a fixed `/data/dropbear/authorized_keys` — no `~/.ssh` lookup,
no `/etc/passwd` needed). Listens on `0.0.0.0:22`. **Key-only auth** (root has no passwd
entry, so password auth is impossible; this build has no `-s` flag).

**Boot persistence**: via a Python hook, **not** `/system` (see *Boot integrity* below —
patching manifest-listed `/system` files triggers a recovery reflash). `sitecustomize.py`
is auto-imported by python3.6's `site.py` on every python start; it sets the hostname and
starts dropbear if port 22 is closed. Installed in **two** locations and **self-healing**:

| Copy | Survives OTA reflash (`rm -rf /data/dji_scratch`) | Survives dji_sys re-extract (`rm -rf /data/python_files`) |
|---|---|---|
| `/data/python_files/lib/python3.6/site-packages/sitecustomize.py` (anchor) | ✅ | ❌ (healed back by the other copy) |
| `/data/dji_scratch/lib/sitecustomize.py` | ❌ (healed back by the anchor) | ✅ |

Plus backup at `/data/dropbear/sitecustomize.bak` (untouched by both wipe paths). Each run
re-writes any missing/diverged copy from the backup. Master copy in repo:
`tools/sitecustomize.py` — re-push only after a full userdata wipe:

```bash
adb push tools/sitecustomize.py /data/python_files/lib/python3.6/site-packages/sitecustomize.py
adb shell "chmod 644 /data/python_files/lib/python3.6/site-packages/sitecustomize.py; setprop dji.scratch_service 0; sleep 2; setprop dji.scratch_service 1"
# the running hook recreates the dji_scratch copy + backup by itself
```

### Over USB (macOS — no RNDIS driver, tunnel through ADB)

```bash
adb forward tcp:2222 tcp:22
ssh -p 2222 root@localhost
# remove the tunnel when done:
adb forward --remove tcp:2222
```

### Over WiFi

```bash
ssh root@192.168.2.1            # while joined to the robot's own AP RMS1-cdf8d5
ssh root@<robot-lan-ip>         # while robot is joined to your LAN (wpa_cli, see below)
```

> No mDNS/DNS on the robot — `ssh root@robomaster` only works if you add a hosts entry
> on the client (one-time, needs sudo):
> `echo "192.168.2.1 robomaster" | sudo tee -a /etc/hosts` (update IP when on LAN).
> (This table once said `192.168.239.1` for the AP — that address appears nowhere in
> the current post-0801 firmware backup; `dji_network` runs `ifconfig wlan0
> 192.168.2.1 up`. If an older firmware really used 239.1, treat it as a fallback.)

### Managing keys

```bash
# append a new public key (authorized_keys must stay mode 600 — dropbear checks perms):
adb push ~/.ssh/id_ed25519.pub /data/local/tmp/new.pub
adb shell "cat /data/local/tmp/new.pub >> /data/dropbear/authorized_keys; chmod 600 /data/dropbear/authorized_keys; rm /data/local/tmp/new.pub"
```

Currently authorized: `markwinap@mac` (ed25519), `markw@marmarti_pc` (RSA 2048).
Host key: ed25519 (`/data/dropbear/dropbear_ed25519_host_key`).
Manual start (if not at boot): `/data/dropbear/dropbear -R` — `-R` regenerates missing
host keys; `-F` runs foreground for debugging.

## Hardware

### SoC / CPU / GPU
- **Leadcore (Innopower) LC1860**, `ro.board.platform=lc1860`, `ro.hardware=leadcoreinnopower`
- ARMv7 Cortex-A7 (CPU part 0xc07, v7l, NEON/vfpv4), **5 CPUs online (cpu0–cpu4)**
- Kernel cmdline `isolcpus=2,3,4` — cores 2–4 reserved for RT tasks (video/vision)
- GPU: **Vivante** (fb0 driver name `galcore`); GLESv1/v2/v3 + EGL libs present
- `vmalloc=412M`; MemTotal ≈ **265 MiB** visible to Android (rest reserved for co-processors)

### Storage
- **eMMC 4 GB** (`mmcblk0`, 7 651 328 × 512 B, product `P1J94M`, CID `fe014e50314a39344d…`)
  + hardware boot areas `mmcblk0boot0/1` + RPMB
- **microSD 64 GB** (`mmcblk1`, 122 204 160 × 512 B, mounted at `/sdcard`)
- `zram0` swap device (swap not enabled)

Partition map (from `lcpart=` in /proc/cmdline, sectors of 512 B):

| Partition | Start:Len | Mount / notes |
|---|---|---|
| gpt | 0:2000 | |
| ddr | 2000:2000 | |
| env | 4000:2000 | u-boot env (`env` tool: board, wipe_counter, crash_counter) |
| panic | 6000:2000 | pstore/panic logs |
| amt | 8000:20000 | mounted at `/amt` (2.5 MB used) |
| factory | 28000:4000 | |
| factory_out | 2c000:4000 | |
| recovery | 30000:8000 | |
| normal | 38000:8000 | (`/data/normal-backup.img` = 8 MB normal-boot backup) |
| system | 40000:80000 | `/system` 248 MB (224 MB used) |
| vendor | c0000:20000 | `/vendor` 59 MB |
| cache | e0000:80000 | `/cache` 248 MB |
| blackbox | 160000:3c0000 | `/blackbox` 1.8 GB (bind-mounted into `/data/ftp/blackbox`) |
| userdata | 520000:228000 | `/data` 992 MB |

by-name symlinks: `/dev/block/platform/comip-mmc.1/by-name/{amt,blackbox,cache,ddr,env,factory,factory_out,gpt,normal,panic,recovery,system,userdata,vendor}`
(`comip-mmc.0` exists but its by-name dir is empty — eMMC is host **1**)

### Wireless
- WiFi: **Qualcomm Atheros ath6kl** SDIO card — `mmc2:0001`, vendor `0x0271` device `0x0402`,
  driver `ath6kl_sdio` + `cfg80211` + `hostap` (AP mode capable)
- `wlan0` MAC `60:60:1f:cd:f8:d5` (DJI OUI) — runs as **SoftAP** (hostapd)
- `rndis0` MAC `2e:a4:df:79:49:25` — USB RNDIS gadget
- SDR link (`lmi42` netdev, `dji_net.sh`, 192.168.41.x) **not present** on this unit —
  `/data/wl_link.cfg` = `WIFI`, so wl-link type = WiFi (vs SDR on other DJI platforms)

### Camera / audio / misc peripherals
- Sensor driver: **OmniVision OV5695** (`ov5695.ko`) on `comip_cam` platform driver; `/dev/video0`
- Audio: `lc186x_snd_soc.ko` (speaker + 2 mics, configured via `tinymix` in boot script)
- UART: `/dev/ttyS0–ttyS3`; **debug console = ttyS1 @ 921600** (`console=ttyS1,921600`)
- I2C: `/dev/i2c-0,1,3,4` · SPI: `/dev/spidev0.0,1.0,2.0`
- Battery/PMIC: no `/sys/class/power_supply` — battery handled by flight-controller side via `dji_sys`

### Network interfaces & addresses (set by `start_dji_system.sh`)
| Interface | IP | Role |
|---|---|---|
| wlan0 | 192.168.2.1 (AP mode) — DHCP pool `192.168.2.20-254` (`/etc/udhcpd_wifi.conf`) | Robot SoftAP `RMS1-cdf8d5` (SSID suffix = wlan0 MAC tail). **Correction (2026-12-07):** an earlier table here said `192.168.239.1`; no binary or script in the backup contains that address — `dji_network`'s own strings run `busybox ifconfig wlan0 192.168.2.1 up` (AP) / `192.168.1.2` (STA fallback), and NOTES/08 measured 239.1 unreachable |
| rndis0 | 192.168.42.2 | USB RNDIS to host PC |
| usb0 | 192.168.1.10 | second USB interface (set in boot script) |
| lmi42 | 192.168.41.1/24 | SDR link (absent on this unit) |

- DHCP server: `busybox udhcpd` (leases at `/var/lib/misc/udhcpd.lease`)
- FTP server: `busybox tcpsvd -vE 0 21 busybox ftpd -w /ftp` (root login, writes under `/ftp`)

### Robot SoftAP (hostapd)
```
ssid=RMS1-cdf8d5   wpa2-psk passphrase=12341234   channel=2 (2.4G 802.11n)
country_code=MX    max_num_sta=1    beacon_int=200
config: /data/misc/wifi/hostapd.conf (ctrl_interface /data/misc/wifi/hostapd)
```
`wpa_supplicant.conf` also holds previously joined station networks (e.g. SSID `SIMPLE`) —
credentials in `/data/misc/wifi/wpa_supplicant.conf`.

## Listening ports (observed, owner verified via `/proc/net/tcp` inode → fd scan)

| Port | Proto | Owner | Service |
|---|---|---|---|
| 21 | TCP | busybox ftpd | `-w /ftp` |
| 22 | TCP | dropbear v2024.85 | **auto-starts at boot** (sitecustomize hook), key-only auth |
| 67 | UDP ×3 | udhcpd | per-interface DHCP (SoftAP/rndis) |
| 5037 | TCP 127.0.0.1 | adbd | local adb |
| 8905 | TCP | dji_monitor | blackbox log stream (`output_port` in `/system/etc/dji.json`) |
| 8906 | TCP | dji_sys | blackbox log stream |
| 8907 | TCP | dji_camera | blackbox log stream |
| 8909 | TCP | dji_vision | blackbox log stream |
| 8910 | TCP | dji_hdvt_uav | blackbox log stream |
| 8912 | TCP | dji_network | blackbox log stream |
| 8913 | TCP | dji_sw_uav | blackbox log stream |
| 8916 | TCP | dji_blackbox | blackbox aggregator — **streams obfuscated log records immediately on connect** (first bytes are not `0x55` DUML SOF; payload contains shifted/obfuscated ASCII) |
| 8911, 8914, 8915, 8919, 8925 | TCP | `dji_mb_ctrl`, `sdrs`, `sdrs_log`, global misc, `dji_perception` | declared in `dji.json` (`process.*.blackbox.output_port`) — not seen listening in the earlier scan (those processes had no log sink active at the time) |
| 10607 | UDP | dji_sw_uav | **the RoboMaster app's own door** — `vtair_service.mb_route_table.vt_sdr_mdl.31/32`: `iwlan0`, `server: true`, `protocol: sw_v2_proto`, `priority: HIGHEST`, `flags: 1`, `status: 1`. Carries DUML v2 **plus plaintext 1280×720 H.264**, and **actuation** — the app's own `00/01` stick frame; the SAAK key ladder guards the air link, **not** this channel — see the correction below |
| 44514, 53268, 53331, 53986 | UDP | dji_camera | camera service sockets |
| 53053, 36963, 47812, 48525 | UDP | (wpa/hostapd/sdrs) | wireless-link related |

**Correction (verified):** ports 8905–8916 are NOT "internal RPC" and not plain DUML command
channels — they are per-process **blackbox log output ports** (`process.<name>.blackbox.output_port`
in `dji.json`, exact match), all bound `0.0.0.0` → log records readable by anything on the LAN.
The internal DUML message bus is **abstract Unix DGRAM sockets** (`@/duss/mb/0x…`), not TCP.

**Correction (verified):** the earlier `20212 — RoboMaster SDK TCP` row was unfounded. A
`connect()` sweep shows 20212 **closed**, no `dji.json` route item mentions it, and no binary
contains the literal. Removed.

### Declared in `dji.json` but not listening (fw 00.06.0521, STA mode)

| Port | Proto | Route item | Shipped `status` |
|---|---|---|---|
| 22350 | TCP | `system_service.mb_route_table.system.31` — `target: pc`, `protocol: tcp`, `server: true` | **0 (disabled)** |
| 20002 | TCP | `download_service.mb_route_table.download.1.wl` — fixed peer `192.168.1.3` | 1, never bound |
| 9001 | UDP | `camera_service.mb_route_table.camera_sdr.2.wl` — `protocol: dmp` | 1, never bound (SDR radio absent) |
| 20000, 20001 | TCP | `*.mb_route_table.*.ip` on `usb0` → `192.168.1.3` (DJI Assistant 2 / RNDIS) | 0 (disabled) |
| **20020, 30030** | UDP | **no route item exists at all** — the network SDK server is absent from this build's config, not merely unstarted | — |

The last row is the reason an on-device bus bridge is required: `dji_hdvt_uav`'s
`rm_sdk_proxy.cpp` creates the SDK channel by looking up an existing route item by
`(protocol, port)`, and there is nothing to find.  Full analysis, including the
enabled `/dev/ttyGS0 @ 8000000` USB-CDC DUML channel (`target: pc`, plain `v1`) that
*is* a bridge-free entry point, in [`NOTES/16_route_table.md`](NOTES/16_route_table.md).
Re-run the sweep with `tools/probe_robot_surface.py <robot-ip>`.

That USB-CDC channel is no longer a paper finding: `tools/probe_usb_cdc.py` drives it
from a laptop with a plain USB-C cable, and LED and gimbal commands ACK and physically
actuate while telemetry streams, on stock firmware with **nothing installed on the
robot**.  So the bridge is what the *network* path needs, not what the protocol needs —
over the cable the robot speaks the same DUML the bridge was written to reach.  Video is
**not** on that channel (the camera stream is not DUML), so the cable covers control and
telemetry only.  Details in
[`NOTES/13_wire_driver_guide.md`](NOTES/13_wire_driver_guide.md) §2.3.

**Correction (verified, and it changes the picture):** UDP 10607 is **not** key-gated and
**does** carry video. The SAAK-rooted session-key ladder in `libdji_sdr_sec.so` guards the
SDR/air-link and module path; the app never runs that handshake over WiFi, and a third-party
client that completes the plain `sw_v2_proto` manage request gets telemetry **and** the
camera with no key. On that transport the robot sends **plaintext Annex-B H.264 at
1280×720**, 25 fps, alongside the DUML frames. So the camera needs neither TCP 40921 (closed
on current firmware) nor a robot-side bridge.

**Confirmed live, end to end.** A keyless `--manage` handshake alone is sufficient — no media
arm, nothing installed on the robot, no DJI app connected. A 20 s run at 10 acks/s yielded
5 019 341 B of Annex-B decoding to **566 distinct 1280×720 frames** at 2.0 Mbit/s. Two
mechanics make or break a receiver:

* **Flow control is a 99-packet stop-and-wait window.** The robot sends 99 type-2 packets and
  halts; the type-4 ack's channel slot 0 must carry the last received type-2 `seq_field`
  (which advances by exactly 8 per packet). Our ack rate is the throttle and the encoder
  rate-controls to it — 1 ack/s gives 1.0 Mbit/s, 10 ack/s gives 2.0 Mbit/s, at the same
  25 fps. Echo the robot's own counters instead and you get one window, then silence.
* **There is no IDR frame.** Main@L4.1, and a **45-frame (1.8 s) rolling intra refresh**
  that walks one slice per frame to `slice_type=I`. Slice geometry is not constant — 3 slices
  of 1 200 macroblocks in steady state, 5 slices of 720 during each refresh. A client can join
  mid-stream and decode immediately, and errors clear within 1.8 s — but it must wait for
  SPS/PPS, which the robot re-sends every 45 frames rather than at a keyframe.

Protocol, evidence and the reassembler:
[`NOTES/14_raw_protocol_spec.md`](NOTES/14_raw_protocol_spec.md) §1.3–§1.4,
`tools/sw_v2_client.py --video` / `--record-video`. Prefer the tool's `--pcap` over tcpdump:
it writes every datagram at socket length, so there is no snaplen to get wrong — a short
snaplen is what made this payload look encrypted in an earlier pass.

**And it drives the robot.** `00/01` is not the device-version poll it was read as: its idle
payload is the **all-centre stick set**, and the app never stops sending it. The payload is a
12-byte little-endian bitfield — seven 11-bit channels at bit `16+11k`, centre 1024, app travel
±660 — with a byte-1 **engaged-stick mask** (bits 8–9) that decides whether a deflected channel
actuates at all. Six forced-mask runs, judged by telemetry spread rather than by eye, show the
mask selects which channel group `dji_hdvt_uav` reads: ch1 with mask 0 is dead, ch6 with mask 1 is
dead, **mask 3 drives everything**. Map at ±660: **ch1 forward, ch0 strafe left, ch6 yaw
clockwise, ch4 gimbal up**; there is no gimbal-yaw channel, because the app turns the head by
rotating the chassis. So a keyless third party gets camera, telemetry **and** actuation from one
10607 session — stock firmware, nothing installed, and the official app can still be opened
afterwards. A stick frame is itself a type-4 packet, so it doubles as the flow-control ack.
Still unmeasured: stick travel → speed (nothing reports the speed hdvt wanted), and ch2/ch3/ch5,
which the app never deflects in any capture we hold. Details:
[`NOTES/14_raw_protocol_spec.md`](NOTES/14_raw_protocol_spec.md) §1.9.

## DJI software stack

### Binaries (`/system/bin`)
| Binary | Role |
|---|---|
| `dji_sys` | System service: battery/power, firmware version scan of all modules, upgrade orchestration |
| `dji_sw_uav` | Flight-controller protocol handler (DUML to ESCs/gimbal/shooter via internal bus) |
| `dji_hdvt_uav` | HD video transmission (H.264 encode + streaming) |
| `dji_camera` | Camera service (OV5695 pipeline) |
| `dji_vision` | Vision/AI service (CNN inference, markers, targets; uses `/data/vision`) |
| `dji_network` | Network service: SoftAP, client management, wl-link |
| `dji_monitor` | Watchdog/monitor |
| `dji_blackbox` | Blackbox logger (writes `/blackbox`) |
| `dji_mb_ctrl` / `dji_mb_parser` | **message-bus (DUML) control / blackbox-log parse** — CLI-recovered, see *Official DUML tooling* below and `NOTES/09_blackbox_logs.md` |
| `dji_derivekey`, `dji_chkotp` | Key derivation / OTP check |
| `dji_amt_board`, `dji_cpuburn` | Factory/AMT tooling |
| `start_dji_system.sh` | Master boot script (partition checks, wl-link judge, service start via `setprop dji.*_service 1`) |
| `dji_net.sh`, `dji_log_control.sh`, `wl_link_judge.sh`, `in_whitelist.sh`, `adb_en.sh`, `part_check.sh`, `recovery_update.sh` | Helpers |

Services are toggled by Android props: `dji.system_service`, `dji.network_service`,
`dji.sw_uav_service`, `dji.hdvt_service`, `dji.camera_service`, `dji.blackbox_service`,
`dji.vision_service`, `dji.monitor_service`, `dji.scratch_service`, `dji.sdrs`.

### Protocol

See **DUML protocol (verified end-to-end)** below — full packet format, addressing and
live-verified commands. The readable SDK framework (next subsection) is the source of
the codec; `tools/duml_codec.py` reproduces the SDK packer byte-for-byte.

### On-robot Python runtime
- **Python 3.6** at `/data/python_files/bin/python` (stdlib in `/data/python_files/lib/python3.6`)
  - quirk: bare `-c` fails (`getpwuid uid 0` KeyError — no passwd entry); use `HOME=/data`
    and/or `-S`, or write a script file and run it
- Scratch/Python SDK framework at `/data/dji_scratch`:
  - `bin/dji_scratch.py` — SDK entry
  - `framework/{script_framework.py,custom_skill_framework.py}`
  - `lib/{script_manage.py,dji_scratch_project_parser.py,rm_block_description.py,scratch_unittest.py}`
  - `src/robomaster/` — `duml_cmdset.py`, `duml_crc.py`, `rm_socket.py`, `rm_ctrl.py`,
    `rm_define.py`, `rm_module.py`, `rm_builtins.py`, `event_client.py`, `duss_event_msg.py`,
    `user_script_ctrl.py`, `multi_comm/{ir.py,multi_communication.py}`, `custom_ui/…`
- dropbear SSH server binary + `.ssh/authorized_keys` in `/data/dropbear` (also `env.bin`,
  `env-p3.bin` 4 MB dumps from earlier experiments)

### Firmware images on device (`/data/upgrade/backup/*.sig`)
Signed module firmware (name pattern `xw607_<moduleID>_v<ver>_<date>[_hwNN].pro.fw.sig`):

```
xw607_0000  cfg.sig                     SOC config
xw607_0306  v01.03.31.11 20200514 hw02
xw607_0400  v00.01.12.69 20200508 / v00.02.20.65 20200331 hw01
xw607_0401  v17.33.00.24 20190105 hw01
xw607_0801  v00.11.09.03 20200914
xw607_0805  v01.01.01.96 20200911
xw607_0902  v00.18.11.29 20181130
xw607_1100  v03.74.06.02 20200426
xw607_1200..1203  v01.02.01.17 20200430 hw02   (×4 — ESC/motor set)
xw607_2300  v00.01.04.48 20200601 hw03
xw607_2401..2406  v00.05.12.00 20190918 hw02   (×6 — shooter/trigger/servo set)
```

### Key data/config files
| Path | Contents |
|---|---|
| `/data/rm_user_setting.json` | user settings, `func_enable` scene flags, paired RC type `57920`, version 152141 |
| `/data/rm_game_para_setting.json` | game params (HP 800, damage, heat, bullet caps, speeds) |
| `/data/wl_link.cfg` | wl-link type: `WIFI` |
| `/data/SDK_ENABLE` | 0-byte marker. **Correction:** it is **inert** — `SDK_ENABLE` appears as a string in no binary or config in the firmware dumps, so nothing reads it. The earlier "SDK-mode enable flag" label was unfounded (`NOTES/16_route_table.md` §16.4) |
| `/data/vision/` | `appcfg.dat`, `cali/`, `cnn_model`, `cnn_model_version` (`cnn_model_version013`), `marker_scale.txt`, `model/`, `version` |
| `/data/dji/` | `amt/`, `cfg/`, `log/` (incl. `upgrade00.log` DUSS&63), `nvram/` (`nvram_sysconfig_{ba,da,ma}.bin`), `xw607.cfg.sig` |
| `/data/cs_user_settings/` | audio: `audio.ini`, `rm_audio_setting.json`, many `interconn_permanent-*.wav` |
| `/data/dji_scratch/` | Scratch projects + SDK framework (see above) |
| `/data/script/file` | user script slot |
| `/data/log`, `/data/tombstones`, `/data/upgrade` | logs, crashes, OTA staging |
| `/blackbox` (= `/data/ftp/blackbox`) | 1.8 GB rolling log corpus on `by-name/blackbox`: `vision/`, `flyctrl/` flight/video data **plus one dir per daemon** (`dji_mb_ctrl`, `dji_hdvt_uav`, `dji_system`, `dji_camera`, `dji_vision`, `dji_monitor`, `dji_network`, `dji_sw_uav_monitor`, `sdrs`, `sdrs_log`, `dji_perception`, `misc`) — DUML/transport records, parseable with `/system/bin/dji_mb_parser` (see `NOTES/09_blackbox_logs.md`) |
| `/sdcard/DCIM/Record` | recordings (rotated to `Record0` at boot) |

### Kernel modules (loaded)
`ath6kl_sdio`, `cfg80211`, `compat`, `hostap`, `michael_mic`, `lib80211*`,
`comip_cam`, `ov5695`, `lc186x_snd_soc` (all in `/system/lib/modules/`)

## Connected devices and modules (verified live)

Full write-up with tables: [`NOTES/06_devices.md`](NOTES/06_devices.md).
Two on-device tools produce it: `robot/scan_hardware.py` (kernel/peripheral
view from `/proc` + `/sys`) and `robot/probe_devices.py` (DUML view).

```sh
. /data/rmtools/rmenv
python /data/robotdev/robot/scan_hardware.py
python /data/robotdev/robot/probe_devices.py                # all host ids
python /data/robotdev/robot/probe_devices.py 0x400 0x1200    # just those two
```

Headline results:

- **16 DUSS endpoints**, each attributed to its daemon via `/proc/net/unix`
  socket inode → `/proc/<pid>/fd`: `dji_sys` owns the router (`@/duss/mb/0x0`)
  plus hosts 801/803/805/806/907/1002/3100, `dji_hdvt_uav` owns the FC gateway
  (900), `dji_camera` 100, `dji_vision` 1707, `dji_blackbox` 2900,
  `dji_network` 700, `dji_sw_uav` 701, `dji_scratch.py` 905, `dji_monitor`
  `@/duss/monitor`. Host id **906 is free** for our scripts.
- **12 module ids answer `GET_DEVICE_VERSION`** (cmdset 0x00/0x01) through the
  FC gateway: 100 `T0_V1.1_OV5695`, 300/305/306 `XW0607_FC_V2.0`, 400 `GB16`,
  401 `GB16ESC_V1.0`, 801 `XW0607_1860AC01`, 900 `DJI P1 HDVT`, 905
  `DJI SCRATCH SYS`, 1100 `XW0607BAT`, 1200 `XW0607_ESC_V2.2`, 1707 `XW607`,
  2300 `XW607_GUN_V3.0`, 2400-2406 `XW0607_ARM_V2.0`.
- The reply's tail carries the firmware version in the **same reversed 4-byte
  encoding as the container header field `0x64:0x68`**, so each running module
  can be matched to its exact `*.pro.fw.sig` file (gimbal `v00.01.12.69`,
  gimbal ESC `v17.33.00.24`, battery `v03.74.06.02`, ESC `v01.02.01.17`,
  shooter `v00.01.04.48`, FC `v01.03.32.00`, A805 `v00.11.09.03`).
- **The armor modules are still on `v00.05.12.00`** even though the
  `00.06.0521` package ships `v00.06.06.00` - the running versions are the ones
  in `/data/upgrade/backup/`.
- **FC link = `/dev/ttyS3` @ 921600**, held by `dji_hdvt_uav`; the external
  DUML serial is the USB gadget `/dev/ttyGS0` @ 9600, held by `dji_sys`.
- SoC-side peripherals: `usb3503` USB hub (i2c-0), `cyttsp2` touch (i2c-1),
  `apds990x` light/proximity (i2c-1), `ov5695` camera (i2c-3), `lc1160` audio
  codec (i2c-4), Himax `hx280enc`/`hx170dec` codecs, Vivante `galcore`,
  `comip-gpio-keys` on `/dev/input/event0` (read by `dji_hdvt_uav`).
- Passive listening yields **0 frames**: the FC only pushes after
  `SET_PUSH_PARAM`/`START_PUSH_PARAM`, which is a state change and deliberately
  not exercised yet.

## DUML protocol (verified end-to-end)

Reverse-engineered from the readable SDK (`duss_event_msg.py`, `duml_crc.py`) and
**confirmed live on-device** with a standalone client (`tools/duml_codec.py` output is
byte-identical to the SDK's own `pack()`).

### Transport: abstract Unix DGRAM sockets ("message bus", mb)

Each DUML host binds an abstract socket `@/duss/mb/0xNNN` where
`NNN = hex((host_id // 100) * 256 + host_id % 100)` (BCD-style: 900→`0x900`,
1707→`0x1107`). Observed bindings (`/proc/net/unix`): `0x0` (mb router, dji_sys),
`0x100` camera, `0x700/0x701`, `0x801/0x803/0x805/0x806` (ve_air family),
`0x900` **dji_hdvt_uav** (the SDK's `default_target_address`), `0x905` (scratch service —
it binds `system_host_id` 0x905, not 0x906!), `0xa02`, `0x1107` mvision,
`0x1d00` blackbox, `0x1f00`.

Host IDs (`rm_define.py`): camera 100, mobile 200, **chassis 306**, gimbal 400,
system 801, system_scratch 803, hdvt_uav 900, scratch_sys 905, scratch_script 906,
battery 1100, esc0–3 1200–1203, sensor_adapter 2200, gun 2300, armor 2400–2406,
vision 1707, blackbox 2900. Caveat: the wire encoding has a **3-bit index field**, so
only `x00–x07` survive a round-trip (908 silently becomes 900).

### Packet format (DUML v1 / "DUSS MB", little-endian)

```
0x00  0x55                  SOF
0x01  len_lo          \ total packet length incl. header + 2-byte crc16 (10 bits)
0x02  len_hi (2b)    /
0x03  crc8 over 0x00..0x02, init 0x77, poly 0x31 (reflected 0x8c)
0x04  sender packid     packid(h) = (h//100 & 0x1f) | (h%100 << 5)
0x05  receiver packid
0x06  seq_lo
0x07  seq_hi
0x08  cmd_type: bit7=ACK, bit6=NEED_ACK, bit5=NEED_ACK_NO_FINISH, bits0-2 enc
            (enc: 0 none, 1 AES-128, 2 custom, 3 XOR, 4/5 DES, 6/7 AES-192/256)
0x09  cmd_set (0x3f = RM, 0 = common, 0x48 = virtual-bus — 72 decimal; earlier
             revisions of this note had 0x16 here, which is wrong)
0x0a  cmd_id
0x0b.. payload
-2,-1 crc16 over everything before, init 0x3692, poly 0x1021 reflected (0x8408), lo,hi
```

**Independent confirmation from DJI's own source:** the OTA package ships the Scratch SDK
(`dji_scratch/src/robomaster/`), whose `duml_crc.py` contains the CRC8 and CRC16 tables —
**byte-identical, 256/256 entries each,** to `tools/duml_crc_tables.py`. Its routines are
`init_crc = crc16_table[(init_crc ^ b) & 0xff] ^ ((init_crc >> 8) & 0xff)` and
`init_crc = crc8_table[init_crc ^ b]`, matching `tools/duml_codec.py` exactly.
`duml_cmdset.py` supplies the header-byte constants used above (`REQ_PKG_TYPE 0x00` /
`ACK_PKG_TYPE 0x80`, `NEED_ACK_TYPE 0x40`, `NEED_ACK_NO_FINISH_TYPE 0x20`,
`NO_ENC_TYPE 0` … `AES_256_ENC_TYPE 7`) plus the full `DUSS_MB_CMDSET_*` list
(0 common, 2 camera, 3 FC, 4 gimbal, 9 hdvt, 12 esc, 13 smart-battery, 36 perception,
51 robotic-arm, **63 RM**, 72 virtual-bus) and a complete `DUSS_MB_CMD_RM_*` id table —
a ready-made enumeration of the RM cmdset. All observed traffic so far uses
`NO_ENC_TYPE`; `CUSTOM_ENC_TYPE (0x02)` is the candidate for the HDVT/wireless link
cipher and is **not** exercised.

### Live-verified exchanges (on-device, python3.6 + `duml_codec.py`)

```
TX 550d0433c9090100403f4750ef   REQ 906→900 cmdset 0x3f id 0x47 (GET_TANK_WORK_MODE)
RX 550f04a209c90100c03f470011cc95  ACK 900→906 data [0x00, 0x11]  (ret OK, work mode 17)
GET_SPEAKER_VOLUME (0x1c) → data [0x00, 0x50]  (volume 80)
```

Behavioral findings:

- **Sender filtering:** the responder only ACKs packets whose sender packid decodes to a
  host ID it knows (906 = script slot works; unknown 902 is silently dropped — no NACK).
  Binding a free `x00–x07` slot under the *script* category is enough; no auth on the mb.
- Chassis (306) has no socket of its own; SDK sends chassis/RM commands to the default
  target `0x900` (dji_hdvt_uav), which relays to the base module over the uart/wl
  channel (`dji.json` route channels: `local`, `uart`, `wl` (dmp_v2 / sw_v2_proto /
  udt / tcp), `ip`, `usb`, `spi`; route tables per service in `/system/etc/dji.json`,
  pulled to `tools/dji.json`).
- Actuation additionally requires **SDK work mode**, and the **receiver byte is the FC-side
  dispatcher** — both now VERIFIED on hardware (fw 00.06.0521, 2026-11-28): `3f/19` payload
  `u8 1` to receiver **306** first, then chassis cmds to 306, gimbal to **400**, gun to
  **2300**; with receiver 900 the same frames get a 1-byte ack `0xe0`
  (`DUSS_MB_RET_INVALID_CMD`) and nothing moves. Full loop (telemetry 10 Hz, mecanum drive,
  gimbal goto/velocity, LEDs) proven through the UDP↔bus bridge — see
  [`NOTES/13_wire_driver_guide.md`](NOTES/13_wire_driver_guide.md) §2.1.
- Telemetry uses the virtual-bus pub/sub (`VBUS_ADD_NODE`/`VBUS_ADD_MSG`, uuid lists,
  freq 1/5/10 Hz) — see `rm_module.py`.
- The mobile app/Studio reaches the robot through the wireless link (hdvt), not the
  TCP 89xx ports (those are blackbox log streams, see *Listening ports*).

The full API → opcode map is [`NOTES/12_sdk_api_map.md`](NOTES/12_sdk_api_map.md) and the
byte-level how-to for driving the robot over either transport — endpoints, handshake frames,
payload layouts, telemetry subscribe, and the traps in a hand-rolled driver — is
[`NOTES/13_wire_driver_guide.md`](NOTES/13_wire_driver_guide.md). Its frames are produced by
`tools/rm_move.py` and checked against DJI's own packers by `tools/check_rm_payloads.py`;
the network handshake itself is still **INFERENCE** (never observed on the wire — and the
network SDK ports are not served at all on current firmware, see
[`NOTES/16_route_table.md`](NOTES/16_route_table.md)). To build
an SDK in **another language or platform**, start from
[`NOTES/14_raw_protocol_spec.md`](NOTES/14_raw_protocol_spec.md) — the same protocol as a
language-neutral contract: ports, frame codec, per-opcode request/response payload structs,
telemetry data contracts and a porting checklist, with no Python class names.

### Tools

| File | What |
|---|---|
| `tools/duml_codec.py` | standalone pack/unpack (py3.6+, on-device OK); round-trip self-test |
| `tools/duml_crc_tables.py` | CRC8 (poly 0x8c refl, init 0x77) + CRC16 (0x8408 refl, init 0x3692) tables |
| `tools/duml_probe.py` | raw-socket client: bind `@/duss/mb/0x906`, send GET_TANK_WORK_MODE to `0x900`, print ACK |
| `tools/duml_sdk_test.py` | imports the real SDK `event_client` and proves byte-identical packing + `send_sync` results |
| `tools/rm_move.py` | **raw-socket driver for both transports**: `--robot IP` (UDP 30030 handshake → 20020 commands) or `--unix` (on-device mb); subcommands `handshake`/`frames`/`enable`/`disable`/`info`/`move`/`wheels`/`pos`/`gimbal`/`recenter`/`led`/`fire`/`subscribe`/`watch`/`drive`/`stop` (`subscribe` sends one `0x48/0x03` per subject with its own `msg_id`; `watch` decodes `0x48/0x08` pushes by `msg_id` with all 15 subject decoders, and the plain `0x3f/0x2a`/`0x3f/0xb1` action pushes), plus `--dry-run` that prints frames without sending |
| `tools/probe_robot_surface.py` | **read-only network-surface probe** (host side, py3): `tcp` connect sweep, `udp` probe that sends **real DUML frames** (`00/4f`, `00/01`, `3f/47`, `3f/d4`) at a port and decodes any reply, `bcast` listener on 40927/45678. `./probe_robot_surface.py 192.168.1.172 udp --port 10607 --cmd 00/4f` re-tests the app's door; frame builders byte-checked against the live `3f/47` reference (`NOTES/16_route_table.md` §16.8) |
| `tools/sw_v2_client.py` | **`sw_v2_proto` codec + live client for UDP 10607** (host side): the 8-byte slide-window header, the manage request that opens a peer session, the type-4/type-5 DUML bodies, the type-2 stream framing, and the DUML v2 CRC (reflected CRC-16/CCITT, init `0x3692`). `--selftest PCAP` validates it offline (26 336/26 336 packets, 1898/1898 CRCs, 62/62 and 2032/2032 byte-exact re-encodes); `--video PCAP --video-out out` reassembles the **plaintext 1280×720 H.264** into one Annex-B file per link; `--record-video` does the same live. **Drives the robot too**: `build_stick_payload()`/`parse_stick_payload()`/`stick_mask()`, `--stick-decode PCAP` (6131/6131 captured frames round-trip), live `--stick SPEC` / `--stick-demo` at `--stick-hz` with `--stick-mask`, and `--stick-calib` for the slow announced mapping run. Verified against the robot with no app connected and no key: manage → accept, then `00/01`, `40/48`, `00/02`, the H.264 stream, and motion |
| `tools/find_robot.py` | **which address is the robot at, on this interface** (host side, py3 stdlib): `arp` matches the robot's MAC after one broadcast ping (works in AP and STA mode, since the MAC is the same in both), `udp` sends a real sw_v2 **manage request** to every address in the /24 and reports who answers on 10607. Exists because discovery is dead on this firmware — 40927 advertises at 2 Hz, 45678 never (`NOTES/12_sdk_api_map.md` §1). Never configures or tears down an interface, so the laptop's existing default route is untouched |
| `tools/enable_probe.py` | bisects **what makes the robot accept our stick frame**: replays a captured connect sequence (or a filtered subset with `--only`/`--skip`) and then drives, judging the link by evidence rather than by absence — it counts `48/08` pushes and acked replies first and prints `NO-DATA` instead of a verdict when the robot answered nothing at all |
| `tools/cmd_probe.py` | sends one named command on the **reliable channel** (type 5, the only channel the robot acks) and prints the `cmd_type\|0x80` reply, so an unnamed id like `3f/77` can be asked rather than guessed at |
| `tools/usb_udp_bridge.py` | carries the 10607 session over **adb** (`adb forward`/`tcpdump`-free), so a laptop that must stay on its own WiFi for everything else can still reach the robot |
| `tools/gen_connect_setup.py` | regenerates the captured connect sequence as a **byte-exact table for both downstream ports** (TypeScript `connect_setup.ts` and C `connect_setup.h`) plus its SHA, from the pcap set — the table is capture facts, the skip list stays hand-written |
| `tools/sdr_sec_ladder.py` | the SAAK-rooted DUML session-key ladder from `libdji_sdr_sec.so`, reimplemented: `--selftest` against the on-device KDF oracle, `--saak`, `--otp`, `--session`, `--record`, `--build`, `--secret-pt`. Note this ladder guards the **air-link/module** path, not the app's WiFi channel |
| `tools/probe_usb_cdc.py` | **bridge-free driver over USB CDC** (host side, py3 stdlib only): opens the robot's CDC-ACM gadget as raw 8N1 `termios`, resyncs the DUML stream on SOF, and runs `scan`/`watch`/`info`/`handshake`/`sweep`/`talkers`/`probe`/`telem`/`move`/`cmd`/`raw` against it. `move` is a closed loop — it subscribes `gimbal_pos`, commands `3f/b0` yaw +20° with a fresh `action_id`, and reads the angle back from telemetry (measured 26.0° of a commanded 26.3°, then 0.0° after `3f/b2`). Host slot is fixed at `1000`/`0x0a`; `--dry-run` prints frames without sending; selfcheck asserts 3 byte-exact reference frames |
| `tools/check_note_frames.py` | frame-citation check for `NOTES/13`: every hex frame quoted there must come from `rm_move.py frames` or the two live captures in this file — 15 quoted, 0 problems |
| `tools/check_rm_payloads.py` | conformance test: compares every `rm_move.py` payload builder against the DJI SDK's own `pack_req()`, and every receive-only path — the two action pushes and all 15 vbus subject payloads — against its `unpack_resp()` and `decode()` — 45 checks, 0 failures against `dji-sdk/RoboMaster-SDK` master (`--sdk <path>/src`) |
| `tools/sec/dji_mb_ctrl` | **DJI's own DUML sender** (on-device): route table + sync request/reply |
| `tools/sec/dji_mb_parser` | **DJI's own blackbox-log analyzer** (on-device): per-host msg/Hz/BW stats |

Run on device: `HOME=/data /data/python_files/bin/python3.6m /data/local/tmp/duml_probe.py`
(the stock `python` binary is `/data/python_files/bin/python`; `HOME` must be set or
`site.py` crashes on `getpwuid(0)`).

### Official DUML tooling on the robot: `dji_mb_ctrl` and `dji_mb_parser`

The stock OTA ships two DUML front-ends (both link `libduml_{util,hal,frwk,osal}.so`, so
they only run **on the device**; copies in `tools/sec/`):

```
dji_mb_ctrl [-h] [-i] [-b batchfile] [-J json_file] [-S service_in_json] [-w event_timeout]
            [-R role_in_service] [-g target_type] [-t target_idx] [-q seq_id]
            [-s cmd_set] [-c cmd_id] [-a attrib]
            [-0] [-1 u8] [-2 u16] [-3 u32] [-4 u32] [-5 u64] [-6 u64] [-7 u64] [-8 u64]
            [long_hex_data]
```

It calls `duss_sketch_initialize` → `duss_mb_create_route_table` →
`duss_event_create_client/start_client` → `duss_event_send_sync`, and prints
`Send message, from %04x, to %04x, msg_id: %08x, attrib: %08x, len: %d, data:` /
`Resp message, len = %d, data:`. `-i` is an interactive menu (`Choose CmdSet [99 to quit]:`,
`Choose Cmd [99 to quit]:`), `-b` runs a batch file. So it is a **supported** way to probe
addressing (`-g target_type` / `-t target_idx`) through DJI's own routing code — same
read-only discipline as `tools/duml_codec.py` applies (no `SET_*`/actuation, and no push
enablement without asking).

`dji_mb_parser` reads a **blackbox log dump** and aggregates it:

```
dji_mb_parser [-C channel_type] [-P protocol] [-D direction] [-R result] [-T target_id]
              [-S source_id] [-A attribute] [-M message_id] [-L message_length]
              [-d duration_ms] input_dump_log_file
```

Its `.rodata` is a free gift — it names the transport taxonomy and the record fields:

```
Channel Local / IP / WL / UART / I2C / SPI / CAM / ADB / HPI / USB / IAP2   (channel_type)
Logic / NAL / Output / Input / Callback / Filtered / Forward                (record kind)
Target: ID = 0x%X.%X     Source: ID = 0x%X.%X     - Message: 0x%02X.%-2X
%s%s: (%d.%06dS -> %d.%06dS)                       (µs start → end stamps)
%s  .%-10s: %8d msg, %4lldHz, data%10lldB, BW:%8lld bps
Out of sync, break!   Log massage wrong, stop processing.
```

⇒ DUML addressing is **`id.type`** and message ids are **`cmdset.cmd`** (matching the header
and `duml_cmdset.py`), records carry direction + result + round-trip timestamps, and the 11
channel types match the wiring in *Connected devices* (Local = `@/duss/mb/*`, UART =
`/dev/ttyS3` FC link, USB = `/dev/ttyGS0`, WL = wireless link).

**Why this matters for the telemetry gap:** the robot already writes these records to the
1.8 GB `blackbox` partition (`by-name/blackbox` → `/blackbox`), one directory per daemon —
`/blackbox/dji_mb_ctrl` (the message bus, log port 8911), `/blackbox/dji_hdvt_uav` (FC link,
8910), plus `dji_system`, `dji_vision`, `dji_camera`, `misc`, `sdrs`, … Reading that corpus
is **read-only** and may already contain the ESC/gimbal/armor/app traffic we could not
observe passively — no `SET_PUSH_PARAM` needed. Capture helper:
`tools/blackbox_pull.sh` (list / `--pull` / `--all` / `--parse`). Full config map, channel
table and recipe: [`NOTES/09_blackbox_logs.md`](NOTES/09_blackbox_logs.md).

## Boot integrity (system_check / verified boot chain)

`init.rc` runs `start system_check` then `wait /tmp/sys_check_done` — init **blocks boot**
until the check passes (`start start_dji_system` comes *after* the `wait`, so the boot
script starts ~1–2 min after power-on — `system_check` digests ~700 files). `/sbin/system_check`
(ramdisk binary, pulled to `tools/system_check`, static ARM stripped) verifies `/system`
against the manifest **`/system.md5`** (ramdisk root, **697 entries**, format
`8-hex:/path`, space-separated single line, formatted with `%08x`). **The manifest name is
a misnomer — the digest is plain CRC-32, not MD5** (see *Manifest digest* below). Confirmed
via rizin strings/imports: it `mmap`s each file, digests it, `strncmp`s the 8-hex prefix,
and on mismatch it:

1. `puts("system check failed, enter recovery")`, `busybox timeout -s 1 sync`
2. writes `--update_package=/cache/ota.zip\n` to `/cache/recovery/command`
   (`mkdir /cache/recovery/` first)
3. runs `env boot.mode recovery` via `system()`
4. `sync` + `usleep` + `reboot()`/`__reboot()` — with a `/proc/sysrq-trigger` write as
   fallback hard-reset. It also runs `cat /proc/cmdline | grep production` (mode check)
   and `/sbin/dji_verify -n whitelist -o /tmp/whitelist.xml
   /data/wm330_debug_whitelist.xml.sig` (whitelist validation, see *Debug gating*).
   Success = `write` of `/tmp/sys_check_done` (init's `wait` gate).

Consequences (all confirmed on this unit):

- Patching any manifest-listed `/system` file (e.g. `start_dji_system.sh`) → bootloop
  into recovery reflash; the patch is silently reverted. **Don't do it.**
- Files **not** listed in the manifest (new files in `/system`) are not verified — safe
  to add, but nothing runs them at boot.
- `/data` is not restored by the OTA reflash → persistence hooks belong in `/data`
  (sitecustomize, see SSH section).
- `/system/firm/` holds master copies: `python_files.tar.gz` (21.5 MB) +
  `dji_scratch/` — byte-identical to the `/data` copies; re-extraction happens on
  upgrade, so only **new** files in `/data/dji_scratch` are durable.
- `system_check` also validates `/data/wm330_debug_whitelist.xml.sig` via
  `/sbin/dji_verify -n whitelist` (see *Debug gating & ADB enablement*).
- Ramdisk contents (`/init.rc`, `/system.md5`, `/sbin/*`) come from the `normal`
  partition boot image — modifying them needs a repacked boot image (signature
  enforcement by LK bootloader unknown — not attempted).
- `dji_verify` (ramdisk, pulled to `tools/dji_verify`) is the signature/decryption
  front-end: CLI `dji_verify -n <name> [-c chunk] [-H hdr] [-o out] <in.signed>`;
  links against the keymgr userspace lib (`dji_image_verify_init/update/final`,
  `dji_image_verify_header`, `dji_image_decrypt_scram_key`). Signed containers carry a
  `PUEK` public-key block + `PRAKIAEK` key-ID; auth/enc/scramble keys come from OTP via
  `derivekey` with the `board_sn=` cmdline param as key parameter (digests "param key").
  It also greps `/proc/cmdline` for `production` (checks relaxed in engineering mode)
  and mmaps `/dev/mem` for the keymgr path. `dji_derivekey` refuses to print any
  OTP-derived key unless given a `-c HEXKEY` check value ("must input check key for
  device") — keys never leave the secure keymgr path.

### Manifest digest: CRC-32, not MD5 (`tools/system_crc.py`)

`/sbin/system_check` has **no crypto import at all** (libc-only PLT: `fopen/fread/fseek/
ftell/calloc/mmap/fstat/strncmp/strstr/fscanf/system/reboot/sync/write/usleep`), so the
digest is inline. Capstone over `.text` (file off `0x9a8`, 0x644 B, ARM) shows the loop:

```
ldrb r1,[r2],#1 ; eor r1,r3 ; uxtb ip,r1
ldr  ip,[table,ip,lsl #2] ; eor r3,ip,r3,lsr #8
mvns r2,r3
```

— a reflected **CRC-32** code loop, and the 256-entry table is present in `.rodata` at
file offset **`0x123c`**, byte-identical to the standard zlib table (poly `0xEDB88320`).
Parameters: **init `0x00000000`, final complement**, printed `%08x` (`.rodata` `0x1117`).

**Verified end to end — the manifest is 100 % accounted for.** The manifest holds **697
digest-bearing entries** plus 19 empty-digest *directory* tokens (`:/system/lib/`,
`:/system/audio/langCN`, …). Against the stock OTA tree: **623 direct CRC matches,
0 mismatches**, and the **74 entries that are not files in the ZIP are all explained**:

| count | what | proof |
|---|---|---|
| 71 | `symlink("toolbox", "/system/bin/cat" … "/system/bin/wipe")` aliases, all stored as `d6a8b67b` | digest of `system/bin/toolbox` = `d6a8b67b` |
| 1 | `/system/bin/sh` | `symlink("mksh", …)` → `system/bin/mksh` = `9ee80757` ✓ |
| 1 | `/system/lib/libGLESv3.so` | `symlink("libGLESv2.so", …)` → `07af7718` ✓ |
| 1 | `system/firm/python_files.tar.gz/` (trailing slash) | placeholder entry, digest `00000000` |

so **697/697 entries reconcile** with the OTA package + the `updater-script` symlink block
(`/system/bin/toolbox` itself is listed too, hence 72 entries share `d6a8b67b`). Spot
values: `system/etc/hosts` `f403bf25`, `system/bin/bmgr` `04c03d8c`,
`system/etc/mkshrc` `0ab641ab`, `system/lib/libdji_sec.so` `d0ff8fe2`.

Reading of the security model: CRC-32 is **not** a MAC — anyone who can write `/system`
can compute a matching manifest value. The whole protection is that the *reference*
manifest lives in the **encrypted ramdisk** inside `normal.img` (§ *`normal.img` boot
image format*), which is also why `dji_verify`/`system_check`/`/system.md5` appear in no
OTA entry and in no manifest line: they are not in `/system`. Patching a listed file
therefore needs a regenerated manifest **and** a re-signed/re-encrypted `normal.img` —
`/data`-side persistence remains the practical route.

**Coverage gap (verified):** `system_check` iterates the *manifest*, so anything not listed
is never digested. Of the 711 non-empty `system/**` files in the stock OTA, **89 (50.1 MB)
are not covered**, including the largest and most useful ones:

```
21 560 481  system/firm/python_files.tar.gz   (the Python runtime dji_sys untars to /data)
 8 468 432  system/lib/libLLVM.so             2 173 420  system/lib/modules/comip_cam.ko
 1 284 985  system/lib/modules/hostap.ko        953 268  system/lib/libcrypto.so
  771 316  system/bin/dji_vision               249 536  system/lib/libssl.so
  186 363  system/lib/modules/ov5695.ko        149 076  system/lib/modules/lc186x-snd-soc.ko
    3 757  system/etc/config.xml                  628  system/etc/install-recovery.sh
```

(9 of the 13 `system/lib/modules/*.ko` are unlisted, and so is `system/lib/libx509ac.so`;
`system/etc/security/otacerts.zip`, `mac_permissions.xml` and `recovery-resource.dat`
**are** listed.) So an unlisted `/system` file can be replaced without tripping the
recovery-reflow (needs a rw `/system` remount — **not attempted here**). The most
interesting such path is `/system/firm/python_files.tar.gz`: `dji_sys` re-extracts it into
`/data/python_files` at runtime, i.e. an unverified input to the Python runtime that
`init.rc` starts. In total **623 of the 712 `system/**` files in the OTA are covered, 89
are not**; everything outside `/system` (the 26 `dji_scratch/**` entries that land in
`/data/dji_scratch`, `normal.img`, `recovery.img`, `bootarea.img`, `file_contexts`,
`META-INF/*`) is outside the manifest's scope — note the *same* SDK files are also shipped
under `/system/firm/dji_scratch/**` and those copies **are** manifest-listed (verified
byte-identical to the `/data` copies, 25/25). `/system/etc/recovery.img` is created by the
updater and is likewise unlisted; `dji_verify`/`system_check`/`/system.md5` themselves live
in the ramdisk, not in `/system`.

`system_check` `.rodata` string map (file offsets): `/tmp/sys_check_done` `0x1034`,
`cat /proc/cmdline | grep production` `0x104a`, the `dji_verify -n whitelist` command
`0x106e`, `/system/` `0x10ef`, `check.txt` `0x10f8`, `/system.md5` `0x1108`, `%08x`
`0x1117`, `system check failed, enter recovery` `0x111e`, `busybox timeout -s 1 sync`
`0x1143`, `/cache/recovery/command` `0x1171`, `--update_package=/cache/ota.zip` `0x1189`,
`env boot.mode recovery` `0x11aa`, `/proc/mounts` `0x11e8`, `/dev/block` `0x1216`,
`/proc/sysrq-trigger` `0x1224`, CRC table `0x123c`.

### The stock OTA package (`/cache/ota.zip`, pulled to `firmware_dump/`)

SignApk-signed AOSP-format full-image package, 749 files, build
`20200914.035134` (metadata says post-timestamp 2020-09-14; inner files dated 2018).
It is also shipped **inside** the module-firmware store as the `0801` "module image"
`xw607_0801_v00.11.09.03_20200914.pro.fw.sig` (141 861 248 B): an `IM*H` container with
key-name `PRAKPUEK` @0x28, id `"0801"` @0x40, version bytes `03 09 0b 00`, whose payload
@0x1e0 (141 860 768 B) is a **plaintext, unencrypted ZIP** — byte-identical to
`firmware_dump/ota.zip` plus **5 zero pad bytes** (payload padded to 256 B). So the only
encrypted `IM*H` images are the MCU images and the two boot images. Re-extract with
`python3 tools/extract_0801.py [--extract DIR | --dump NAME | --sig]`.

Signature chain (all `openssl`-verified): `META-INF/com/android/otacert` is **PEM**
(1 294 B), self-signed `C=CN, ST=Guangdong, L=Shenzhen, O=DJI, OU=DJI, CN=DJI`, RSA 2048,
sha256WithRSA, serial `8400D0C0F18BFB55`, valid 2018-06-07 → 2045-10-23, SHA-256
fingerprint `01:93:5A:43:B5:9B:6B:32:E4:B4:4A:84:7D:69:DC:7C:36:F7:65:90:A2:56:94:B3:B8:F3:73:2E:4A:C3:86:7D`;
`META-INF/CERT.RSA` is the PKCS#7 signer blob (1 385 B) carrying the same cert. But
`system/etc/security/otacerts.zip` — the store recovery verifies against — contains
**only** the AOSP `testkey.x509.pem` (`C=US,…,CN=Android`, serial `936EACBE07F201DF`).
The DJI cert is not in that store, so stock AOSP `Verifier` would reject the package →
the DJI `update-binary` must skip/replace verification. **Inference:** the jar signature
provides integrity, not device authentication. Untested whether recovery accepts a
package signed with another key.

`updater-script` (extracted) does, in order:

1. `mke2fs -F` on the **system** partition (!), mounts system + userdata
2. `rm -rf /data/dji_scratch` and `/data/script/file`, then
   `package_extract_dir("dji_scratch", "/data/dji_scratch")` — stock scratch framework
3. `package_extract_dir("system", "/system")` file-by-file (not a raw image)
4. Writes `normal.img` (3.8 MB, **Leadcore `IM*H` boot header**, `PRAKIAEK` signature
   field — not standard `ANDROID!`) to the `normal` partition
5. `recovery.img` → `/system/etc/recovery.img` (kept in sync to the recovery partition
   by `recovery_update.sh` at every boot)
6. `mmc_utils bootarea update /dev/block/mmcblk0` (writes `bootarea.img` = partition
   table/GPT), clears u-boot env `boot.mode` + `force_ota`, resets
   `crash_counter`/`wipe_counter`

`/data/python_files` is **not** touched by the reflash. Separately, `dji_sys` strings
show it can re-extract both masters at runtime: `rm -rf /data/python_files` +
`busybox tar -xzf /system/firm/python_files.tar.gz -C /data/`, and
`cp -rf /system/firm/dji_scratch /data/dji_scratch` (cp keeps extra files — only the
OTA's `rm -rf` removes them). u-boot env flags that route into recovery: `boot.mode`,
`force_ota`, plus `crash_counter` (panic-driven).

`/system/etc/install-recovery.sh` exists (stock AOSP recovery self-installer referencing
`ramdisk_recovery`/`kernel_recovery` partitions) but is **never executed** — no init.rc
service for it on this build. Dead code.

### `normal.img` / `recovery.img` boot image format (Leadcore signed container)

Header at `0x00` (0x120 bytes total): magic `IM*H` (not standard `ANDROID!`), version 1,
image name field `"normal"` @0x40, build date `14 09 2020` @0x68, `PRAKIAEK` key-ID
magic + 12-byte key hash @0x28, 32-byte signature @0xa0, then a section table:

| Section | File offset | Size | Load address |
|---|---|---|---|
| `TZOS` | 0x58c50 | (TrustZone OS) | 0x1f8000 |
| `KERN` | 0x58c60 | 0x2f44a8 | 0x06408000 |
| `LRFS` (ramdisk) | 0x34d120 | 0x5e9be | **0x07400000** (= `initrd=0x07400000` in /proc/cmdline) |

All section payloads are high-entropy and **do not decompress** (gzip/bz2/lzo/xz all
fail) → kernel + ramdisk are **encrypted with an OTP-derived key** (cf. `dji_derivekey`,
`dji_chkotp`, `dji_verify`'s `scram_key`/`keymgr` strings, u-boot env
`encrypt.stage=efuse_control`). Offline repacking of the ramdisk is not feasible without
the OTP key — persistence must live in `/data` (sitecustomize hook). The live `normal`
partition is byte-identical to the stock `ota.zip` image (verified with `cmp`).

**Key-name split (verified across all 47 `IM*H` containers on hand):** the 8-byte field
@0x28 is a *key-name selector*, not a constant — every MCU/`.cfg` image says `PRAKPUEK`
(the payload encryption key `dji_verify` derives from OTP), while `normal.img` and
`recovery.img` say **`PRAKIAEK`**. `recovery.img` (10 107 808 B) has the identical header
shape and section table (`TZOS` @0x58c50, `KERN` @0x58c60 size `0x2f44a8` load
`0x06408000`, `LRFS` @0x34d120 size `0x654368` load `0x07400000`), and both images are
byte-identical prefixes of the live 16 MB partition dumps in `firmware_dump/dump/`.

**Known-plaintext opportunity:** the plaintext of `normal.img`'s `LRFS` (ramdisk) is
already known — `tools/init.rc`, `tools/system.md5`, `tools/system_check`,
`tools/dji_verify` were pulled from the *decrypted* ramdisk on the running device. That
is a ~380 KB known-plaintext pair against the `PRAKIAEK` cipher; it only helps the MCU
(`PRAKPUEK`) images if the two families share the cipher code and the derivation scheme
(both go through `dji_verify`/keymgr). Tracked in `NOTES/08_ota_0801.md` §4/§12.

### eFuse / OTP access (`/system/bin/efuse`, `dji_chkotp`, factory provisioning)

`efuse` (9 620 B, ARM, imports `open/read/write/lseek/mmap` only — **no ioctl**) reaches
the SoC OTP through **`/dev/mem` + `mmap`**. Ghidra decompile of the binary's constant
pool decodes the exact call: `open("/dev/mem", O_RDWR|O_SYNC)` +
`mmap(0, 0x400, PROT_READ|PROT_WRITE, MAP_SHARED, fd, 0xa0820000)`, with area guards
requiring `offset+length <= 0x80` and word index `<= 0x68`. **On this rooted unit both MMIO
windows are firewalled from the application CPU**: `efuse -r` raises `Bus error` (rc 135),
and `mmap`/`dd` at either `0xa0820000` (keymgr control) or `0xe007c000` (OTP data) raises
`SIGBUS` / `Bad address`. The OTP is therefore read from its plaintext RAM copy (below), not
MMIO. The `efuse` usage text:

```
efuse -r                      read all efuse area, print to console
efuse -r -f efuse_data        read all efuse area to file
efuse -r -s 108 -l 4          read efuse_data_27 area
efuse -w -f src               write raw data to efuse area, WORD28 masked
efuse -w -f src -s 108 -l 4   write to efuse_data_27 area
efuse -r -H <128-byte hex>    (sample image shown in the usage string)
```

The area is **128 B = 32 words**, `efuse_data_N` = word *N* (byte offset `4N`):

| Word | Byte | Meaning (decoded by `efuse_enck.sh`) |
|---|---|---|
| 27 | 108 | `efuse_data_27` — named single-word field |
| 28 | 112 | status: bit0 `SE` secure boot (1 = enabled), bit1 `ST` JTAG (1 = **disabled**), bit3 `SET` OTP write-lock (1 = no further programming) |
| 5..27 | 20..111 | `efuse -r -s 20 -l 92` = the 92-byte OTP data region; all-zero ⇒ "The OTP data is empty!" |

Factory reference image quoted by the usage string (words): `4001778f 00282e05 0 … 0
0000000c ffffffff ffffffff ffffffff ffffffff 8000000d 0 …` — note the `0xffffffff` block
at words 12–16 and `8000000d` at word 17.

`dji_chkotp` (5 412 B) CRC-checks an OTP image — only substantive string
`calculated crc %x does not match with otp.crc %x` (also opens `/dev/urandom`).

Provisioning flow (`tools/ota_scripts/`): `efuse_enck.sh` reads word 28 and dumps the 92
OTP bytes to `/tmp/otp_dump.bin`, diffing against a 128-byte zero reference;
`efuse_step1.sh <otp.bin>` runs `dji_chkotp $1`, `dd`s 128 B to
`/dev/block/platform/comip-mmc.1/by-name/panic` (3 attempts), re-checks the read-back,
then sets u-boot env `encrypt.stage efuse_data`; `efuse_step2.sh` is a no-op ("for new
design, we do nothing here"); `otp_flag.sh get|set|clr` wraps `env otp_done`;
`test_enck.sh` equates "encrypted" with `grep production /proc/cmdline` succeeding.
**Verified on this unit:** `firmware_dump/dump/panic.img` (4 MB) is **all zero** — the OTP
image was never mirrored to the panic partition, so the OTP exists only in the SoC window;
read it with `efuse -r -s 20 -l 92 -f /tmp/otp_92.bin` (pending, device offline).

### OTP key ladder recovered from System RAM (`robot/dump_otp.py`)

Because the MMIO window is firewalled, the working route is the **plaintext copy the
keymgr driver leaves in System RAM**. Searching `/dev/mem` for the known `PUEK` value
locates two identical copies of the fusebox blob at physical `0x09e374f8` and
`0x0c4ac8b0`. The blob is a TLV stream — record = `tag(4 ASCII) | timestamp(4 LE) |
flags(4)=1 | length(4) | value` (16-byte header). Decoded records:

| Tag | Len | Value (hex) |
|---|---|---|
| `DAAK` | 16 | `0da987c4bd774b31b5a442f6ac004c47` |
| `DAEK` | 16 | `cc09f94c3b46453e5a2b196db5919f0f` |
| `DRAK` | 16 | `8461833100ba232ceb6ca109e667b62a` |
| `SAAK` | 16 | `0727ee9fc4c3132abbb4e8673b54d219` |
| `WAEK` | 4  | `aa75e2b2` |
| `PUEK` | 16 | `8120ca7f6cc9cb7f908a377ea0646c12` |
| `UAEK` | 16 | `a3867ec418c92d7e9b8145a7f055be21` |
| `RARK` | 16 | `5b1077615e19d5e4865503b2296940eb` |

…followed by a 256-byte untagged high-entropy block (starts `a9a4091f887e77ca…`).

### `dji_derivekey` KDF — fully recovered and confirmed on-device

The KDF is a single **AES-128-CBC encryption** (no hash, no iteration):

```
derived = AES-128-CBC-Encrypt(key = parent, iv = 0, plaintext)
plaintext = param[:ln] || (0x20-ln) repeated to 32 bytes      # ln = min(len(param),32)
output    = first `keylen` (default 16) bytes of the ciphertext
```

For the `-d <id>` form the param is a 16-byte ID zero-padded, so the CBC input is
`ID(16) || 0x10×16`. Confirmed against the device oracle (`rc=0` = match, `rc=253` =
mismatch):

```
dji_derivekey -P 8120ca7f6cc9cb7f908a377ea0646c12 -d test \
              -c 8830d3ba9a0c58ee788452baf294b853        # rc=0   (PUEK as parent)
dji_derivekey -P 00112233445566778899aabbccddeeff -d test \
              -c 94f9edee3b888c5ba0bae4db0bda1559        # rc=0
```

**But the body cipher is a true whitebox AES (WAES)**, not a plain AES under any OTP key:
no OTP key (raw or KDF-derived) maps the `ff`/`00` padding run of an encrypted image to its
ciphertext under standard AES-ECB, and the container `+0x30` field is not a bare key — it is
the **AES-CBC-wrapped per-image scramble key** (`+0x2c` is the key *identifier*: `IAEK` for
`normal.img`; unwrap chain in `NOTES/11_offline_harness_overnight.md` §10). The body
key is baked into the whitebox table in `libdji_sec.so`, so the OTP ladder authenticates /
derives but does not by itself decrypt the image bodies — confirmed by `tools/key_search.py`
(2304 OTP-raw / `derive_sym_key` image×key pairs, all at the random-key baseline). The module
MCU bodies use a *different* per-module-ID codebook than the boot body. See
`NOTES/07_cipher_mode.md` and `NOTES/11_offline_harness_overnight.md` §8.

## Module MCU firmware (`*.pro.fw.sig`) — `IM*H` container + encryption

The S1's peripheral MCUs (chassis, gimbal, ESCs, shooter, armor, battery, …) are
flashed over the DUML bus with signed image files named
`xw607_<moduleID>_v<ver>_<yyyymmdd>[_hwNN].pro.fw.sig`. A complete release store
(app build `00.06.0521`) was pulled from the macOS DJI RoboMaster Studio cache into
`module_firmware/` (the 141 MB `0801` Android OTA payload is intentionally not
copied; it is the same `ota.zip` family already in `firmware_dump/`).

### Module ID map (verified against SDK host IDs + file roles)

| ID | Role | ID | Role |
|---|---|---|---|
| `0306` | chassis / base | `1100` | battery |
| `0400` | gimbal | `1200`–`1203` | 4× ESC (motor drivers) |
| `0401` | gimbal aux (IMU/head?) | `2300` | shooter / feed |
| `0801` | main controller (Android SoC OTA) | `2401`–`2406` | 6× armor modules |
| `0805` | vision unit | `0902` | (plaintext, ARM vectors — see below) |
| `0000` | SoC config (`xw607.cfg.sig`) | | |

This map is now **confirmed over the wire**: `robot/probe_devices.py` asks each
host id for `GET_DEVICE_VERSION` and the reply's product string + reversed
version field name the exact container that is running (gimbal `GB16`
`v00.01.12.69`, gimbal ESC `GB16ESC_V1.0` `v17.33.00.24`, battery `XW0607BAT`
`v03.74.06.02`, ESC `XW0607_ESC_V2.2` `v01.02.01.17`, shooter `XW607_GUN_V3.0`
`v00.01.04.48`, armor `XW0607_ARM_V2.0` `v00.05.12.00`, FC `XW0607_FC_V2.0`
`v01.03.32.00`, A805 `XW0607_1860AC01` `v00.11.09.03`).  Note the armor modules
are still on the **older** `v00.05.12.00` images (which live in
`/data/upgrade/backup/`), not the `v00.06.06.00` in the `00.06.0521` package.
Full table in [`NOTES/06_devices.md`](NOTES/06_devices.md).

### Outer container — same `IM*H` format as `normal.img`

All `.sig` files (firmware, `xw607.cfg.sig`, even the Studio `applocalcfg.cfg`)
share the Leadcore-style `IM*H` header (224-byte header, then 256-byte signature,
payload at `0x1e0`):

| Offset | Field |
|---|---|
| `0x00` | magic `"IM*H"`, `u32 ver=1`, `u32 total_size`, `u32 hdr_size=224` |
| `0x14` | `u32 sig_size=256` (RSA-2048/PKCS#1 over header+payload, at `0xe0`) |
| `0x18` | `u32 payload_size` |
| `0x28` | key-ID tag: `"PRAKPUEK"` (firmware/config) or `"PRAKIAEK"` (`normal.img`) + 12-byte key hash |
| `0x30` | 16 per-file bytes (random-looking; differs per file) |
| `0x40` | ASCII module id, e.g. `"xw607_1200"` |
| `0x64` | version bytes + build date (ASCII, matches filename date) |
| `0xe0` | 256-byte signature |
| `0x1e0` | payload |

All 27 manifest entries verify: outer `file_md5 == md5` over the stored payload.

### Inner payload header (payload+0) — plaintext

Layout, identical for all 22 MCU images (`+0x0e..+0x11` zero, `+0x16` = `04`):

| Offset | Field |
|---|---|
| `+0x00` | `u32 hdr_size` (260/268/279/280/292/300/312/332/364/451) |
| `+0x04` | `u8 = 1` |
| `+0x05` | `u32` version-or-magic — `0400` stores the version (`0x00021441` = v00.02.20.65), but `0306` stores the magic `0x12345678` and `2300`/`2401` store `0`/`0x0a000000`. Use the **outer** `0x64:0x68` field instead: it matches the filename version for 26/26 images |
| `+0x09` | `u8 = 1` |
| `+0x0a` | `u32` size-ish, always a little above the body length (deltas 20/32/56/75/160/180/204/387 — unresolved) |
| `+0x12` | `u32` **Unix build timestamp**, matches the filename date (`0400` v02 `0x5e833cd8` = 2020-03-31; `0306` `0x63a51bac` = 2022-12-22) |
| `+0x16` | `u8 = 04` |
| `+0x17` | high-entropy blob, length `hdr_size - 0x17` |

The `+0x12` field is **not** a scramble key — it is a plain build date. Do not
use it as key material.

The `+0x17` blob is per-image, not per-family: `0400` v01 and v02 have
completely different blobs yet provably share the same body key (36 shared
ciphertext block values), so it cannot be the key. Its length is never a
multiple of 16. No 16-byte block of any inner header ever appears in that
image's body at the body's ECB alignment.

For plaintext modules the payload has no inner header at all and starts directly
with the image (`0902` v00 shows its ARM vector table, `SP=0x200017f8`, reset
`0x0800327d`) or with a tar/ELF/XML header.

### Encryption classification (verified: zero-run + entropy + ECB-block scan)

| Class | Modules | Evidence |
|---|---|---|
| **plaintext** | `0801` (ZIP OTA), `0805` (ustar tar, see below), `0902` v00 (bare ARM image, vectors `0x0800xxxx`/`0x0100xxxx` LE), `00.06.0521.cfg.sig` (XML) | long zero runs (10835 / 131), readable strings, valid tar/ELF headers |
| **encrypted** | `0306 0400 0401 1100 1200–1203 2300 2401–2406` | max zero-run ≤ 28, entropy 7.98–8.00, **repeated 16-byte blocks only at 16-aligned offsets from the body start** |

The body cipher is therefore **AES-ECB with a per-module-ID key**, not a stream
mode. An earlier revision of this document claimed "no repeated 16-byte blocks
⇒ CTR"; that scan was mis-aligned — it stepped 16 bytes from the *payload*
start, but the inner header sizes are not multiples of 16 (`0400`=260 ≡ 4,
`0306`=451 ≡ 3 mod 16), so every repeat was straddled. Aligned to
`payload[hdrsize:]` the repeats are obvious. `tools/fw_survey.py` does it
correctly.

Evidence for ECB (all reproducible with `tools/fw_survey.py`):

* `0400` v00.02.20.65 — 4 block values each repeated **276×** at stride exactly
  `0x100` from body `+0x3b30` (a 256-byte constant plaintext region ×276).
* `0306` — 168 repeated block values (top ×28, ×14, ×8, ×5).
* Position independence: comparing `0400` v01 vs v02 over their 23,779 common
  aligned blocks — 47 blocks match at the same offset, and there are 36 shared
  block *values*, of which **0** share a first offset. In CTR/CFB/CBC a
  ciphertext block repeating at two different positions is essentially
  impossible.

Key scope is **per module ID family**, proven by cross-image block
intersections (aligned), which are non-zero only within one ID:

```
0400 v01 ∩ 0400 v02              =   36
1200 ∩ 1201 / 1202 / 1203        = 1951 / 1949 / 1947   (of ~1955 blocks total)
2401..2406 v00.05 ∩ each other   = 1170  (all six bodies byte-identical)
2401..2406 v00.06 ∩ each other   = 2544  (all six bodies byte-identical)
any pair with different IDs      =    0
```

So one key covers the four ESCs (`1200–1203`), one covers the six armors
(`2401–2406`), and `0306`/`0400`/`0401`/`1100`/`2300` each have their own.

A third, decisive fingerprint: `0306` contains **runs of consecutive identical
ciphertext blocks** (29 pairs, longest 14 blocks at body `+0x7e2d0`, i.e. not on
a 256-byte boundary). That is impossible under CBC/CFB/CTR and rules out the
"AES-CBC per 256-byte segment with IV reset to 0" hypothesis an earlier revision
of these notes carried. Reproduce with `tools/mode_test.py`; reasoning in
[`NOTES/07_cipher_mode.md`](NOTES/07_cipher_mode.md).

### `0805` is not an MCU image — it is a plaintext ustar package

`xw607_0805_v01.01.02.01_20220209.pro.fw.sig`'s payload is a plain **ustar**
archive (owner `sirrine`, uid 1014, mtime 2022-02-09), extracted to
`module_firmware/extracted/0805_v01.01.02.01/`:

| member | size | notes |
|---|---|---|
| `dji_vision` | 787700 | ELF32 ARM `ET_EXEC` → `/system/bin/dji_vision` |
| `config.xml` | 3757 | → `/system/etc/config.xml` |
| `libcnn.so` | 510200 | ELF32 ARM `ET_DYN` → `/system/lib/libcnn.so` |
| `cnn_model.tar` | 1474560 | nested ustar → `/data/vision/` |
| `upgrade_flag` | 0 | → `/vendor/firmware/upgrade_flag` |
| `upgrade.sh` | 4518 | `/system/bin/sh` installer |

`upgrade.sh` remounts `/system` rw, copies `dji_vision`/`config.xml`/`libcnn.so`
into place, remounts ro, writes `/vendor/firmware/upgrade_flag`, then
`busybox tar -xvf cnn_model.tar -C /data/vision/` and `sync`. Commented-out
blocks reference `imx377_cali`, `trajectory.tar`, `face_model.tar`, `marker.tar`.

**Consequence:** the vision package is signed + MD5'd but **not encrypted** —
payload encryption is selective per image type, not a property of the `IM*H`
container.

### Ciphertext reuse (verified)

- `1200/1201/1202/1203` payloads are byte-identical except the inner hdr-size,
  two bytes at `0x27–0x28`, and 16 bytes at payload `0x7b29` (trailer region) →
  the *same key* encrypts all four ESC images, over near-identical plaintext.
- `2401…2406` hw02 bodies are byte-identical (only outer 16 B, module-id byte and
  the 256 B signature differ); same for hw03.
- Version pairs of one module (`0400` v1⊕v2, `0902` old⊕new, `2401` hw02⊕hw03,
  `2300` hw03⊕hw04) XOR to mostly-zero with long zero runs (max run 768). Under
  ECB this means **identical plaintext at identical offsets** (the earlier
  "identical keystream" reading was the same observation mis-attributed).
  Note the caveat: under ECB a known-plaintext pair does **not** leak the key or
  other blocks — it only confirms the codebook.

### Key hierarchy (from `dji_verify` / `libdji_sec.so` static analysis)

`dji_sys` shells out `dji_verify -n <name> -o <out> <in.sig>` to turn
`/data/upgrade/signimgs/*.sig` into `/data/upgrade/unsignimgs/*` before flashing.
Scope note: `-n` is only ever `normal` (boot) or `whitelist` — **module `.pro.fw.sig`
never passes through `dji_verify`** (they are flashed over DUML to the MCUs). The full
flow (now Ghidra-decompiled, `tools/ghidra/decompiled/dji_verify.c`; matched earlier to
`libdji_sec.so`'s exported symbols and its debug strings `dji_image_verify_init/_header/
_update/_final`, `dji_image_decrypt_scram_key`):

1. `dji_image_verify_init` (0x13a4): opens 3 files (`rb`, 524-byte buffers),
   `system("cat /proc/cmdline | grep production")`, then **mmaps `/dev/mem` at
   physical `0xe007c000` (SoC OTP/eFuse window)**, `SHA256` of the 524-byte OTP
   read → `param_set_key` (the *param master key*), then
   `param_str2tag("PUEK")` + `param_get(tag, out, 16)` → the **PUEK = payload
   encryption key**. `param_get` decrypts flagged param records with AES-CTR under
   that OTP-derived key.
2. The PUEK is set as the image enc key (`failed to get enc key: 0x%08x` /
   `failed to set enc key`), and a per-image **scramble key** is decrypted from a
   stored field by `dji_image_decrypt_scram_key` (`failed to set scramble key`,
   xrefs `0xe26`/`0xe4a`/`0xe84`). Now fully resolved by the Ghidra decompile
   (`NOTES/11` §10): the outer `+0x2c` key-ID (boot = `IAEK`, the 2nd half of the
   `PRAKIAEK` tag) selects a **hardcoded key blob** in the binary — gated by
   `system("cat /proc/cmdline | grep production")`, i.e. the production-vs-user
   `PRAKIAEK`/`PRAKPUEK` split — and **standard software AES** (not the white-box)
   CBC-decrypts the `+0x30` field (`9d7c5067…` for `normal.img`) into the 16-byte
   scramble key. So `+0x30` is the *encrypted* scramble key, not a bare identifier.
3. Body is decrypted block-wise (**AES-ECB**, see *Encryption classification*),
   payload SHA-256 digest checked (`payload digest is not consistent`). The
   digest is taken over the **encrypted** payload, and `dji_verify` writes the
   payload out **unchanged** — verified: its output entropy is 8.000 (`0306`) /
   7.994 (`1200`). `dji_verify` is a verifier, not a decryptor.

So the module payload key (**PUEK**) is stored in the device param store, wrapped
with a key derived from **chip OTP at phys `0xe007c000`**. The MMIO window is
firewalled, but the keymgr driver leaves a **plaintext copy of the fusebox TLV in
System RAM**, which we recovered (`firmware_dump/ram_plaintext/otp_ram.bin`, see
*OTP / eFuse key ladder*): `PUEK = 8120ca7f6cc9cb7f908a377ea0646c12`. That value is
confirmed as the real payload key — `dji_derivekey` accepts it as a KDF parent
(`rc=0`) — **yet it is not a standard-AES body key**: PUEK raw, and every
`derive_sym_key(PUEK, module-id)` form, fail to decrypt any module body
(`tools/key_search.py`, 2304 image×key pairs, all at the random-key baseline). The
body cipher is the **white-box** codebook that bakes the key into its tables, and
the module bodies use a *different* per-module-ID codebook than the boot/OTA body
(the `libdji_sec` WAES vectors don't appear in any module body). So the module body
key itself lives on the **target MCU**, not the S1 — see
`NOTES/11_offline_harness_overnight.md` §8. `UPEK` (a sibling
param) = white-box-AES of the `board_sn=` token from `/proc/cmdline`
(`derive_upek`: fopen → `strstr("board_sn=")` → `strtok` → pad/SHA to 32 B →
`WAES_encrypt_paek`). The white-box AES tables live in `.data` @0xa000
(160 aligned 256-byte T-tables, affine-masked S-boxes) in both `libdji_sec.so`
and `dji_verify`.

`dji_verify` also accepts **`-H <64-hex>`** = a pre-supplied param key (bypasses
OTP) and `-d <file>`; with the param key, offline decryption is possible.

**Param-master-key route (now blocked).** `dji_verify -H <64-hex>` accepts a pre-supplied
param master key and bypasses the OTP MMIO read. The key is
`SHA256(524-byte OTP read)`; the historical dump gave
`0671fd41a5daa677c277e5e16fac20d2bfe5d708c26b874c82da998bdc71e8c0`. **But that route no
longer works on this unit:** the keymgr MMIO windows (`0xe007c000`, `0xa0820000`) now
`SIGBUS`, `/tmp/otp_524.bin` is empty, and the OTP TLV blob left in System RAM
(`robot/dump_otp.py`) is *not* byte-identical to the old 524-byte MMIO read — no 524-byte
window in the RAM copy hashes to `0671fd41…`. So `param_set_key` cannot be reproduced.

**The plaintext is reachable without the cipher anyway.** `normal.img`/`recovery.img` carry
the kernel + initrd, which are decrypted into RAM and unpacked into the live rootfs at boot:

- Kernel: `/proc/iomem` `06408000-0698c68f Kernel code` + `069c6000-06b8eda7 Kernel data`.
  `robot/dump_kernel_ram.py` dumps both ranges → `firmware_dump/ram_plaintext/kernel_ram.bin`
  (7 656 504 B, banner `Linux version 3.10.62 (jenkins@APServer01) gcc 4.7 #1 SMP PREEMPT
  Mon Sep 14 03:56:13 CST 2020`, matching the `0801` OTA build date).
- Initrd: unpacked into the running `rootfs /` (`mount` → `rootfs / rootfs ro`); the
  `0x07400000` load region is freed after unpack.

The stored `KERN` is smaller than the live kernel (`0x2f44a8` stored vs `0x74d438`
live), so the pipeline is **compress-then-encrypt** (`stored = cipher(compress(kernel))`)
and the RAM copy is not a block-aligned ct/pt pair. The compressor is **deflate with a
16 KB window**: `zlib` at `wbits=14, memLevel=9` (zlib CMF `0x68`) lands within **0.24%**
of the stored size (`0x2f2717` vs `0x2f44a8`); the standard 32 KB window (`wbits=15`)
undershoots by 1.6% and `wbits=13` overshoots by 1%. The residual gap is the live RAM
kernel differing from the on-disk pre-compression plaintext (relocation / decompression-stub
artifacts), so block-level KPA finds no exact ct/pt pair. The decisive experiment — feed the
`wbits=14` compressed leading blocks through the `libdji_sec` WAES — gives **0/6 block
matches**, and the stored body's own block profile (**193 423 aligned blocks, only 141
repeats, max ×5**) is near-random, the signature of compress-then-encrypt: the deflate
stream is already entropy-coded, so unlike the module bodies (×276 repeats) there are almost
no repeated blocks for a codebook attack to leverage. The boot-body KPA is therefore blocked
by an *unknown plaintext* (the exact pre-compression kernel is never stored on-device), not
by the cipher. The WAES tables in `libdji_sec.so` **emulate and execute cleanly**
(`tools/waes_emu.py`); whether the boot body uses this same instance cannot be confirmed or
denied from a KPA. Full status in `NOTES/11_offline_harness_overnight.md` §9; extraction
plan in `NOTES/10_waes_whitebox.md`. Earlier `dji_verify` runs produced entropy-8.0 output
(no decryption); its body path is a verifier, not a decryptor (see step 3 above).

### Tooling

- `tools/fw_survey.py` — read-only `*.pro.fw.sig` survey: container + inner
  header fields, body entropy, AES-ECB repeated-block fingerprint, cross-image
  block intersections. Backs every number in the two sections above.
- `tools/waes_emu.py` — Unicorn ARM emulator for the white-box `WAES_encrypt_real`
  (segment-derived mappings, full `R_ARM_RELATIVE`/`GLOB_DAT`/`GOT_BREL`/`JUMP_SLOT`
  relocation, Python-side libc over a range-limited code hook, reusable `Waes()`
  that snapshots/restores the writable image). **Now executes cleanly** (~21
  encryptions/s); `WAES(00*16)=cab13702…`, `WAES(ff*16)=057812b2…`.
- `tools/re_job.py` + `re_static.py` / `re_kpa.py` / `re_waes.py` / `re_common.py`
  — offline RE harness: ELF recon of the security binaries, the boot-image
  compress-then-encrypt KPA sweep, and the white-box battery + AES-ECB body-key
  oracle. `re_job.py` orchestrates them as time-boxed subprocesses for a detached
  run (see `NOTES/11_offline_harness_overnight.md`).
- `tools/key_search.py` — searches for the per-module-ID AES-ECB body key among the
  extracted OTP ladder: every OTP key raw + every `derive_sym_key(parent, label)`
  over module-id / container-field labels. 2304 image×key pairs, all at the
  random-key baseline → the module body key is not OTP-derivable (MCU-side).
- `tools/ghidra/DumpFuncs.java` + `tools/ghidra/decompiled/` — Ghidra 12.2 headless
  post-script that dumps every function's decompilation + string xrefs; committed
  output for `libdji_sdr_sec.so` (the SAAK-rooted DUML session-key protocol) and
  `dji_verify` (the boot/whitelist scramble-key path). Run: `JAVA_HOME=<jdk>
  GHIDRA_HEADLESS_MAXMEM=3G DUMP_OUTDIR=<dir> analyzeHeadless <projdir> <proj> -import
  <bin> -scriptPath tools/ghidra -postScript DumpFuncs.java -disable "Operand Reference
  Analyzer" -deleteProject` (the heap bump + analyzer disable are needed: the operand-
  reference analyzer OOMs on the white-box `.data` at the default headless heap).
- `tools/arm_re.py` — stripped-ELF ARM helper: repairs zeroed section headers
  (brute-force `shoff`), lists functions from `.ARM.exidx` prel31 entries,
  vaddr↔file mapping, Thumb-2 disasm.
- `tools/arm_strings.py` — per-function xrefs: resolves the
  `ldr [pc,#lit]; add rN,pc; ldr/add [rN,#imm]` `.rodata`-base idiom into strings,
  constants and `bl` targets (PLT stubs resolved via `.rel.plt`).
- `dji_verify` function map (41 functions, all Thumb-2 except ARM `entry0`):
  `0xb44` main, `0x13a4` key-derivation/init, `0x11e4` verify-file wrapper,
  `0xf0c` verify-header, `0xdf0` RSA-verify, `0x1e38` `AES_set_encrypt_key`,
  `0x2110` `AES_set_decrypt_key`, `0x29c4` `AES_cbc_encrypt`,
  `0x2b94`/`0x2efc` `AES_ctr128_encrypt`/`aes_ctr`, `0x32a8` white-box
  `WAES_encrypt_real` (7280 B), `0x4f24` `derive_upek`, `0x2fcc` hash dispatcher.
- `tools/sec/` — `libdji_sec.so` (byte-identical to `/system/lib/libdji_sec.so`),
  `dji_derivekey`, `dji_sys`, `xw607.cfg.sig`.
  `libdji_sec.so` exports: `aes_ctr@0x1f38`, `aes_cbc_encrypt@0x2008`,
  `aes_cbc_decrypt@0x20d0`, `derive_sym_key@0x22a0`, `param_str2tag@0x3c42`,
  `param_init/import/import_user/get/set/set_key`, `rsa_load_{priv,pub}key`,
  `WAES_encrypt_real@0x41d4`, `WAES_encrypt_paek@0x5e44`.
  `WAES_encrypt_paek(in=r0, out=r1, table=r2)` is a thunk
  (`ldr r2,[pc,#4]; add r2,pc; b.w WAES_encrypt_real`) resolving the table to
  **vaddr `0xb00a`** (file off `0xa00a`) — i.e. statically baked in, not derived
  from the device. `WAES_encrypt_real` is flattened: `muls`/`sdiv`/`mls` modulus
  dispatch plus a `0x268`-entry jump table at `0x4230`.
- **On-device `dlopen` is unusable** — `/system/lib/libdl.so` aliases `dlopen`,
  `dlsym`, `dladdr`, `dlerror` all at `0x54c`; every `dlopen` returns NULL and
  then segfaults (even `libm.so`). Hence the local-emulation path.

### Working notes

`NOTES/` holds the session snapshots (status, module-firmware detail, DUML
status, plan, and the disproved-hypotheses list). Start with
[`NOTES/05_dead_ends.md`](NOTES/05_dead_ends.md) before re-trying anything.

## Debug gating & ADB enablement (secure_debug / DAAK)

How ADB/UART get enabled — full chain, all scripts in `/system/bin` (pulled):

`start_dji_system.sh` (boot, ~2 min after power-on):

```sh
debug=false
grep production /proc/cmdline || debug=true        # engineering chip → adb always on
# production chip (this unit):
in_whitelist.sh                                    # needs /data/wm330_debug_whitelist.xml.sig
if $debug; then adb_en.sh
else setprop sys.usb.config rndis,mass_storage,bulk,acm   # NO adb
fi
```

- `in_whitelist.sh`: `dji_verify -n whitelist` on the signed XML → `/tmp/whitelist.xml`,
  greps `board sn="159CG9B00504BN"`, extracts `level="..."` → `/tmp/dji/secure_debug`.
  **This unit has no `.sig` file** → gate returns false (verified live: `DEBUG=false`).
- `secure_debug.sh <user> <level> <password>`: production chips only; verifies
  `dji_derivekey -s user:level -k DAAK -c password` (DAAK = *Debug Application
  Authentication Key*, an OTP key; derived with `board_sn`). Comment example:
  `thomas.edison NonSecurePrivilege deadbeef…` — **not valid** on this unit
  ("invalid input key"). On success → `adb_en.sh $level`. The script also parses a
  **`daak=` token out of `/proc/cmdline`** (`temp=${cmdline##*daak=}; daak=${temp%% *}`)
  as a second derivation parameter — **open:** never captured on this unit, so it is
  unknown whether `daak=` is actually present in the live cmdline. If it is, the DAAK
  derivation parameter is world-readable and the gate reduces to the 32-hex-char
  `password` checked against a derived key.
- `adb_en.sh [level]` — the only writer of the observed state:
  `echo $level > /tmp/dji/secure_debug`; `service.adb.root=1`, `secure.debug=true`,
  `sys.usb.config=rndis,mass_storage,bulk,acm,adb` (init.usb.rc trigger → `start adbd`);
  iSerial from `/data/dji/cfg/adb_serial` if present (absent here → kernel default
  `0123456789ABCDEF`); **enables the debug UART via pinmux**:
  `devmem 0xe10093d0 8 0x40` + `devmem 0xe10093d4 8 0x48`; then `busybox udhcpd`.
- `dji_sys` imports `duss_in_secure_debug` from `libduml_frwk.so` and has the string
  `secure_debug.sh` in `.data` + `route table: turn on adb/usbmuxd/aoa channel` +
  `/tmp/debugger_connected` — the DUML protocol has a secure-debug command the DJI
  app/RoboMaster Studio sends after authenticating (it knows the DAAK-derived password).

**Observed on this unit:** `/tmp/dji/secure_debug` (`NonSecurePrivilege`) is written
~2 min after every reboot even though the whitelist gate is false and no app was
manually connected.

> **Retraction (2026-12-01).** The explanation offered here earlier — that the paired
> app/Studio *auto-issues* the secure-debug DUML command with a valid DAAK-derived
> password — is **wrong**, and the DAAK route was already shown to fail on this unit
> ("invalid input key"). The marker is written by **our own code execution**: the app's
> LAB → DIY programming → Python runner executes as **root** and calls
> `/system/bin/adb_en.sh` with no argument, which is exactly why the file contains
> `NonSecurePrivilege`, that script's default `$level`. Confirmed live: marker mtime
> tracks the DIY script run, not boot, and the DIY interpreter is visible as
> `root 543 1 /data/python_files/bin/python`. See *Enabling ADB on a production unit*
> above for the procedure. The DAAK path remains unexploited and is not needed.

(The stock script's "disable uart" `devmem` lines are commented out, so the ttyS1
console pinmux stays enabled regardless — and `adb_en.sh` actively enables it.)

## Workspace contents

- `robomaster_backup/system/`, `robomaster_backup/vendor/` — full pulls of `/system` +
  `/vendor` (238 MB, **git-ignored** — re-create locally with
  `adb pull /system robomaster_backup/system && adb pull /vendor robomaster_backup/vendor`)
- `tools/sec/` — the security-relevant binaries kept in-repo for analysis
  (`libdji_sec.so`, `libdji_sdr_sec.so`, `libx509ac.so`, `libdji_auth.so`,
  `dji_derivekey`, `dji_sys`, `efuse`, `dji_chkotp`, `test_multi_enc`, `dji_mb_ctrl`,
  `dji_mb_parser`, `su`, `xw607.cfg.sig`)
- `tools/ota_scripts/` — the security/factory scripts that exist **only** in the OTA
  package (`secure_debug.sh`, `in_whitelist.sh`, `efuse_enck.sh`, `efuse_step1/2.sh`,
  `efuse_dump_check.sh`, `otp_flag.sh`, `test_enck.sh`, `test_ATAES132_link_for_xw607.sh`,
  `test_boardsn.sh`, `test_keys_xw607.sh`, `test_multi_enc.sh`, `test_can_mcu.sh`,
  `test_m0.sh`, `check_1860_state.sh`, `check_i2c_link.sh`, `test_arms_link.sh`,
  `test_link_xw607.sh`, `test_hardware.sh`, `recovery_update.sh`, `part_check.sh`,
  `test_emmc_xw607.sh`, `adb_en.sh`) plus the OTA signing artifacts (`metadata`,
  `otacert`, `MANIFEST.MF`, `CERT.SF`, `CERT.RSA`). The other 102 scripts in the OTA are
  byte-identical to `robomaster_backup/system/bin/` (git-ignored) and not duplicated here.
- `tools/sitecustomize.py` — boot-persistence hook (push to `/data/dji_scratch/lib/`)
- `tools/system_check`, `tools/dji_verify` — ramdisk integrity binaries (for Ghidra/rizin)
- `tools/system.md5` — `/system` integrity manifest (697 entries, 8-hex **CRC-32** values)
- `tools/system_crc.py` — the manifest digest (reflected CRC-32, poly `0xEDB88320`, init
  0, final complement, `%08x`): `file` / `check <manifest> <root>` / `gen <root>`
- `tools/extract_0801.py` — re-extract the plaintext OTA ZIP carried by the 141 MB `0801`
  container (`--sig`, `--dump NAME`, `--extract DIR`)
- `tools/init.rc` — boot ramdisk init script; `tools/start_dji_system.orig.sh` — stock boot script
- `tools/init.usb.rc` — USB gadget config triggers (`sys.usb.config` → `start adbd`)
- `tools/dji.json` — `/system/etc/dji.json`: per-service mb route tables (channels:
  local/uart/wl/ip/usb/spi), blackbox `output_port` map, HAL attach table
- `tools/duml_codec.py` / `tools/duml_crc_tables.py` / `tools/duml_probe.py` /
  `tools/duml_sdk_test.py` — standalone DUML v1 codec + live probes (see *DUML protocol*)
- `tools/blackbox_pull.sh` — read-only capture of the robot's `/blackbox` log corpus
  (+ runs the on-device `dji_mb_parser`), see `NOTES/09_blackbox_logs.md`
- `dji_sdk_src/robomaster/` — pull of `/data/dji_scratch/src/robomaster` (readable SDK:
  `duml_cmdset.py`, `duss_event_msg.py`, `duml_crc.py`, `rm_module.py`, `rm_ctrl.py`, …)
- `dji_sdk_src/scratch_lib/` — pull of `/data/dji_scratch/lib` (`script_manage.py`, …)
- `module_firmware/00.06.0521/` — DJI Studio release store: 26 `*.pro.fw.sig` module
  images + `00.06.0521.cfg.sig` (141 MB `0801` OTA omitted); `module_firmware/applocalcfg.cfg`
  — Studio manifest (itself an `IM*H`/`PRAKPUEK` container)
- `module_firmware/extracted/0805_v01.01.02.01/` — the plaintext ustar package unpacked
  out of the `0805` image (`dji_vision`, `libcnn.so`, `config.xml`, `cnn_model.tar`,
  `upgrade.sh`)
- `NOTES/` — session snapshots: status, module-firmware detail, DUML status, plan,
  the disproved-hypotheses list, the connected-device inventory, the cipher-mode
  decision, the `0801` OTA / `/system.md5` digest / efuse-tooling findings, the
  `blackbox` log corpus (official `dji_mb_ctrl`/`dji_mb_parser` tooling), the
  white-box-AES extraction plan, and the offline RE harness + detached overnight
  job (see [`NOTES/README.md`](NOTES/README.md))
- `robot/` — scripts that run **on** the S1 (deployed by `git push rm main` to
  `/data/robotdev`): `probe_devices.py` (DUML device discovery: bus endpoints +
  owners, liveness probes, version decode), `scan_hardware.py` (`/proc` + `/sys`
  peripheral inventory), `push_devices.py` if present
- `tools/rmsh` — Mac-side `ssh` wrapper used by `git`/`rsync`: runs
  `adb forward tcp:2222 tcp:22`, injects `PATH=/data/rmtools/shim` on the robot
- `tools/rmtools_setup.sh` — idempotent device installer: busybox applet shims,
  Alpine `git`/`rsync` under `/data/rmtools`, `/data/rmtools/rmenv`, bare repo
  `/data/git/robotdev.git` + `post-receive` deploy hook to `/data/robotdev`
- `tools/rmtools_mkstage.py` — repoints every Alpine ELF's `PT_INTERP` to
  `/data/rmtools/ldm` (the rootfs is read-only, there is no `/lib`) and builds the
  tree that gets tar-pushed to the device
- `tools/fw_survey.py` — read-only `*.pro.fw.sig` survey (container/inner-header
  fields, entropy, AES-ECB fingerprint, cross-image block intersections)
- `tools/mode_test.py` — mode-of-operation decision for the body cipher
  (consecutive-identical-block runs vs 256-byte repeat units, see
  [`NOTES/07_cipher_mode.md`](NOTES/07_cipher_mode.md))
- `tools/waes_emu.py` — Unicorn emulator for `WAES_encrypt_paek` (WIP)
- `tools/dji_verify` — on-device verify/decrypt tool (statically linked `libdji_sec.so`);
  analyzed with `tools/arm_re.py` + `tools/arm_strings.py` (see *Module MCU firmware*)
- `firmware_dump/ota.zip` — stock factory OTA (SignApk-signed, 749 files)
- `firmware_dump/dump/{ddr,env,panic,factory,factory_out,normal,recovery}.img` — raw
  partition dumps; `firmware_dump/bootarea.img` — eMMC partition table/GPT
- `firmware_dump/dump/env.img` — u-boot env: `board=XW607_AP_V4`, `encrypt.stage=efuse_control`,
  `wipe_counter`, `crash_counter` (two redundant copies)
- Inspect binaries locally: `strings -a tools/sec/dji_sys | grep …`
  (device has no `strings`)

## Connect device to WiFi (station mode helper)

```bash
wpa_cli -i wlan0 scan
wpa_cli -i wlan0 scan_results
wpa_cli -i wlan0 add_network
wpa_cli -i wlan0 set_network 1 ssid '"MY_WIFI"'
wpa_cli -i wlan0 set_network 1 psk '"MY_PSW"'
wpa_cli -i wlan0 enable_network 1
wpa_cli -i wlan0 status
wpa_cli -i wlan0 save_config
```

## Run python scripts option 1 on device

```bash
cat > /data/dropbear/check.py
Ctrl+D
/data/python_files/bin/python /data/dropbear/check.py
```

## Run python scripts option 2 on device

```bash
HOME=/data /data/python_files/bin/python -S -c "
import sys
print(sys.version)
"
```

## Copy data to SD Card on device

```bash
mount | grep mmcblk1
cp /data/dropbear/env.bin /sdcard/env.bin
```

## Copy data to device using ftp

```bash
ftp 192.168.2.1          # robot SoftAP IP (or rndis0: 192.168.42.2 over USB)
Name: root  (password: any/none)
ftp> put filename        # lands under /ftp (maps to device root)
```

## Notes / gotchas

- Root over ADB is immediate (`uid=0`); production image enables ADB only for whitelisted
  board SNs (`in_whitelist.sh` + `adb_en.sh`).
- `start_dji_system.sh` exits early in factory/aging/factory_out boot modes (amt state /
  `env boot.mode`).
- **Never patch files listed in `/system.md5`** (see *Boot integrity*) — `system_check`
  reboots into recovery and reflashes the stock OTA from `/cache/ota.zip`. New files
  added to `/system` are not in the manifest and are safe, but nothing executes them at
  boot; use the `/data/dji_scratch/lib/sitecustomize.py` hook instead.
- SoftAP allows only **1 station** (`max_num_sta=1`, `ap_max_inactivity=10`).
- eMMC IRQ affinity pins dw_mci to CPU1; ap_dma to CPU3; cores 2–4 isolated for RT.
