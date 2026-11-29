# Connected devices: bus endpoints, modules, sensors, peripherals

Everything here was read off the running robot with the two tools in `robot/`
(`scan_hardware.py` for the kernel/peripheral view, `probe_devices.py` for the
DUML/DUSS view).  Both run **on** the S1 and are read-only:

```sh
. /data/rmtools/rmenv
python /data/robotdev/robot/scan_hardware.py
python /data/robotdev/robot/probe_devices.py            # all host ids
python /data/robotdev/robot/probe_devices.py 0x400 0x1200   # just those two
```

## 1. The SoC side of the house

| item | value |
|---|---|
| SoC | Leadcore Innopower (MIPS-free ARMv7, `CPU part 0xc07` = Cortex-A7, 5 cores) |
| kernel | `3.10.62`, android 4.4.4 userland (`ro.build.version.sdk=19`) |
| board | `board_id=0xe6070105`, `board_sn=159CG9B00504BN`, `chip_sn=52bc7d40`, `ro.product.hardware.version=Ver0606` |
| platform id | `XW0607_1860AC01` (`dji.json` `platform.dev_info.hw_str`, also the version string of host 801) |
| rootfs | `/system` read-only (manifest-checked, see `01_status.md`), `/data` ext4 on `mmcblk0p…/userdata` |

Boot partition map comes straight from `bootargs` (`lcpart=mmcblk0=…`):
`gpt, ddr, env, panic, amt, factory, factory_out, recovery, normal, system,
vendor, cache, blackbox, userdata`.  The `blackbox` partition is mounted twice
(`/blackbox`, `/data/ftp/blackbox`, plus `…/vision`) - that is where the
`dji_blackbox` daemon and the 8905-8916 log ports land.

### Peripherals wired to the SoC

| bus | device | what it is |
|---|---|---|
| i2c-0 @0x08 | `usb3503` | Microchip USB 2.0 hub - the internal hub the camera/OTG hang off |
| i2c-1 @0x20 | `cyttsp2-i2c` | Cypress CapTouch TS2 touch panel controller |
| i2c-1 @0x39 | `apds990x` | Avago ambient light + proximity sensor (the "water level"/light sensor the SDK exposes) |
| i2c-3 @0x36 | `ov5695` | the camera sensor (module id 100, `T0_V1.1_OV5695`) |
| i2c-4 @0x33 | `lc1160` | Leadcore audio codec (`comip_snd_soc` card, `pcmC0D0c` capture used by `dji_camera`, `pcmC0D0p` playback used by `dji_hdvt_uav`) |
| v4l2 | `/dev/video0` = `comip-camera` (`comip_cam` + `ov5695` modules) | ISP/capture path |
| codec | `/dev/hx280enc`, `/dev/hx280enc_h1`, `/dev/hx170dec` | Himax H.264 encoder/decoder - `dji_camera` and `dji_vision` share `hx280enc_h1` |
| GPU | `/dev/graphics/galcore` (Vivante, `galcore` kernel threads) | used by `dji_camera` |
| memory | `/dev/on2psm`, `/dev/on2map`, `/dev/lcmem`, `/dev/uio0-2` | On2/Leadcore ION-style carveouts for the codec + vision |
| input | `/dev/input/event0` = `comip-gpio-keys` | the physical power/function buttons, read by `dji_hdvt_uav` |
| wifi | `ath6kl_sdio` (Atheros AR600x SDIO) + `hostap` | SoftAP `RMS1-cdf8d5` / station mode on `wlan0` |
| usb | `rndis0` + `g_serial` (`/dev/ttyGS0`), `f_mtp`, `file-storage` | the USB gadget facing the controller/PC |
| spi | `spi0.0`, `spi1.0`, `spi2.0` (`/dev/spidev*`) | present, no user-space client seen |
| sd | `/sdcard` = `mmcblk1p1` exfat | the S1's SD card slot (blackbox/log export) |

### Serial ports

`comip-serial` owns `ttyS0..ttyS3` (64-67).  Only two have a user-space owner:

* `/dev/ttyS3` @ **921600** - `dji_hdvt_uav`.  This is the **FC link**: every
  module behind the flight controller (chassis, gimbal, ESCs, shooter, armor,
  battery) is reached through it.
* `/dev/ttyGS0` @ **8000000** - `dji_sys`, the USB gadget serial port (the DUML
  "external" port the controller/APP normally uses).  Baud from
  `system_service.mb_route_table.system.28/29.uart` in `dji.json` - an earlier
  pass of this note had 9600, which was wrong.  Both route items are `status: 1`
  (**enabled as shipped**) with `target: pc`, `protocol: v1` (plain DUML), so this
  is a bridge-free entry point to the bus; see
  [`16_route_table.md`](16_route_table.md) §16.5.  The gadget function list is
  `rndis,mass_storage,bulk,acm` (ACM present) and `android0/state` is
  `DISCONNECTED` until a USB host attaches, which is why nothing holds the node.

`ttyS0` is the kernel console (`console=ttyS1,921600` in `bootargs` says ttyS1,
`watchdog_thresh=3`), `ttyS2` is idle.

## 2. DUSS bus endpoints and their owners

`probe_devices.py` pass 1 lists the abstract sockets and maps each socket inode
from `/proc/net/unix` to the process holding it (`/proc/<pid>/fd`).  The
endpoint name is `hex()` of the encoded id, so `0x1107` is host 1707 and
`0x1d00` is host 2900.

| socket | host id | owner (pid) | role |
|---|---|---|---|
| `@/duss/mb/0x0` | 0 | `dji_sys` (246) | message-bus router / name registry |
| `@/duss/mb/0x100` | 100 | `dji_camera` (5227) | camera service |
| `@/duss/mb/0x700` | 700 | `dji_network` (240) | network/WiFi/SDR service (also shared with `wpa_supplicant`, `udhcpd`) |
| `@/duss/mb/0x701` | 701 | `dji_sw_uav` (242) | software/switch service |
| `@/duss/mb/0x801` | 801 | `dji_sys` (246) | main controller (the A805 itself) |
| `@/duss/mb/0x803` | 803 | `dji_sys` (246) | `ve_air` - the scratch/education endpoint |
| `@/duss/mb/0x805` | 805 | `dji_sys` (246) | A805 vision module id (firmware `xw607_0805_…`) |
| `@/duss/mb/0x806` | 806 | `dji_sys` (246) | spare `dji_sys` endpoint |
| `@/duss/mb/0x900` | 900 | `dji_hdvt_uav` (233) | **FC gateway** (`vt_air`), the HDVT/UART bridge to the FC |
| `@/duss/mb/0x905` | 905 | `python` (459) = `dji_scratch.py` | the Scratch/education runtime |
| `@/duss/mb/0x907` | 907 | `dji_sys` (246) | spare `dji_sys` endpoint |
| `@/duss/mb/0xa02` | 1002 | `dji_sys` (246) | spare `dji_sys` endpoint |
| `@/duss/mb/0x1107` | 1707 | `dji_vision` (250) | mvision (the CV engine, `XW607`) |
| `@/duss/mb/0x1d00` | 2900 | `dji_blackbox` (248) | blackbox recorder |
| `@/duss/mb/0x1f00` | 3100 | `dji_sys` (246) | spare `dji_sys` endpoint |
| `@/duss/monitor` | - | `dji_monitor` (244) | watchdog/monitor, not an `mb` endpoint |

Useful consequences:

* `dji_sys` binds the router (`0x0`) **and** six of the "A805-side" ids, so it
  is the process that owns the bus.  Anything not locally bound is proxied to
  the FC through `@/duss/mb/0x900`.
* Host id **906 is free** - that is what our scripts bind as.
* Only camera (100), `ve_air` (803), `vt_air` (900) and mvision (1707) have
  direct routes in `dji.json` (`scratch_service.mb_route_table.scratch_client`);
  for everything else put the module id in the DUML header receiver and send to
  `@/duss/mb/0x900` - exactly what `event_client.default_target_address` does.

## 3. Modules behind the flight controller

Pass 2 of `probe_devices.py` sends the two read-only liveness commands the stock
SDK uses (`cmdset 0x00`: `PING 0x00`, `GET_DEVICE_VERSION 0x01`, plus
`GET_MODULE_SYS_STATUS 0x4C`) to 60 plausible host ids and decodes the replies.
12 ids answer; the product string plus the version field identifies the exact
firmware container in `module_firmware/`.

| host | product string | live fw | container that matches | physical device |
|---|---|---|---|---|
| 100 | `T0_V1.1_OV5695` | 00.11.09.03 | (camera module, in the 0801/0805 package) | gimbal-top camera, OV5695 |
| 300 | `XW0607_FC_V2.0` | 01.03.31.11 | - (see note) | FC core |
| 305 | `XW0607_FC_V2.0` | 01.03.31.11 | - | FC aux/IMU board |
| 306 | `XW0607_FC_V2.0` | **01.03.32.00** | `xw607_0306_v01.03.32.00_20221223_hw02` | FC / chassis MCU |
| 400 | `GB16` | **00.01.12.69** | `xw607_0400_v00.01.12.69_20200508` | gimbal control MCU (GM4016 family) |
| 401 | `GB16ESC_V1.0` | **17.33.00.24** | `xw607_0401_v17.33.00.24_20190105_hw01` | gimbal ESC |
| 801 | `XW0607_1860AC01` | 00.11.09.03 | `xw607_0801_v00.11.09.03_20200914` (141 MB) | the A805 main controller itself |
| 900 | `DJI P1 HDVT` | 00.01.00.01 | - | HDVT gateway inside `dji_hdvt_uav` |
| 905 | `DJI SCRATCH SYS` | 00.00.01.00 | - | scratch runtime (`dji_scratch.py`) |
| 1100 | `XW0607BAT` | **03.74.06.02** | `xw607_1100_v03.74.06.02_20200426` | smart battery |
| 1200 | `XW0607_ESC_V2.2` | **01.02.01.17** | `xw607_1200..1203_v01.02.01.17_20200430_hw02` | wheel ESC 0 (of 4) |
| 1707 | `XW607` | 01.01.01.75 | `xw607_0805_v01.01.01.96` is *close* - mvision reports its own build | mvision CV engine |
| 2300 | `XW607_GUN_V3.0\n` | **00.01.04.48** | `xw607_2300_v00.01.04.48_20200601_hw03` | shooter/trigger module |
| 2400 | `XW0607_ARM_V2.0` | **00.05.12.00** | `xw607_240x_v00.05.12.00_20190918_hw02` | armor hub |
| 2401-2406 | `XW0607_ARM_V2.0` | **00.05.12.00** | same | the six armor markers |

Two findings worth writing down:

* **The armor modules were never upgraded.**  The 00.06.0521 package ships
  `v00.06.06.00` for 2401-2406, but the hardware still reports `v00.05.12.00`.
  The running versions live in `/data/upgrade/backup/` (see §6).
* **The 0801 container is the A805's own 141 MB firmware image** and host 801
  reports exactly `v00.11.09.03`.  That makes it the largest single cryptotext
  sample we have, and its version is confirmed by an independent channel.

### `GET_DEVICE_VERSION` reply layout (31 bytes)

```
+0x00  2   u16 prefix, seen 0x0012 / 0x0000 / 0x0001 / 0x0010
+0x02  16  ASCII product string, NUL padded (2300 keeps a trailing '\n')
+0x12  13  tail:
      +0x00..0x03  boot/hardware related, per-module
      +0x04..0x07  firmware version, 4 bytes in REVERSE order - the same
                   encoding as the outer header field 0x64:0x68 of the
                   *.pro.fw.sig containers (verified against 8 containers)
      +0x08..0x0c  small trailer (09 00 00 00 00 / 05 00 00 00 00 style)
```

`dji_ver()` in `probe_devices.py` prints the version in DJI dotted form:
`45 0c 01 00` -> `v00.01.12.69` for host 400, `11 01 02 01` -> `v01.02.01.17`
for host 1200, `02 06 4a 03` -> `v03.74.06.02` for the battery, and so on.  This
is the same byte order the container header uses, so the wire and the files
agree - which is what lets us name the running container for each module.

`PING` (0x00) is answered by 100, 300, 305, 306, 400, 801, 900, 1707; the
MCU-only modules (armor, battery, ESC, shooter, gimbal ESC) answer only
`GET_DEVICE_VERSION`.  `GET_MODULE_SYS_STATUS` (0x4C) is answered by the four
SoC-side services plus the gimbal (`400` returns 5 zero bytes).

### Silent host ids

No reply at all (probed, nothing back): 0, 200, 301-304, 307, 402, 700, 701,
802-804, 806, 807, 906, 907, 1000-1003, 1101, 1201-1205, 1900, 2000, 2100,
2200, 2500-2800, 2900, 3000, 3100, 3101.  Note that 1201-1203 *do* have
firmware containers and are physically present (four wheel ESCs) - the FC only
answers `GET_DEVICE_VERSION` on ESC 0, so the other three are addressed but not
reported.  700/701 have local sockets but their owners do not implement
cmdset 0.

## 4. What is still not observable

* **Passive listen gets nothing.**  Six seconds on a bound host yields 0 frames:
  the FC does not push telemetry to a host that never asked.  Capturing
  ESC/gimbal/armor sensor streams needs `SET_PUSH_PARAM` (0x02) or
  `START_PUSH_PARAM` (0x04) on cmdset 0 - a state change, so it is deliberately
  not run yet.
* `scan_hardware.py` finds **no exported GPIO sysfs labels** for the pairing
  GPIO (185) or the 1860 module - `dji.json` names them, sysfs does not export
  them.
* The three SPI chip-selects (`spi0.0`, `spi1.0`, `spi2.0`) have no user-space
  client; nothing on the SoC side talks SPI to a module.

## 5. Firmware staging directories on `/data`

```
/data/upgrade/config.xml                      upgrade manifest (3.7 KB)
/data/upgrade/backup/*.pro.fw.sig             the images that were running BEFORE the last upgrade
/data/upgrade/unsignimgs/                     staging, unsigned
/data/upgrade/incomptb/                       incompatible/stashed
/data/upgrade/wm330_0000.cfg.sig              config signature for another board id (wm330)
/data/upgrade/libcnn.so                       510 KB, dropped by the upgrade tooling
/data/ftp/upgrade/upgrade/signimgs/xw607.cfg.sig   the FTP upload landing area (APP/Assistant path)
/data/xw607_0306_…, /data/xw607_0902_…, /data/xw607_1200_…   loose single-module images
/data/dji/xw607.cfg.sig                       current board config signature
```

`/data/upgrade/backup/` is the interesting one: it is the pre-upgrade snapshot,
so it contains the containers for the versions the hardware actually reports
(armor `v00.05.12.00`, FC `v01.03.31.11`, A805 `v00.11.09.03`, 0805
`v01.01.01.96`).

## 6. Cryptanalysis consequence of the backup directory

We pulled the whole directory (`tar` over the dropbear pipe) into
`module_firmware/ondevice_backup/` (git-ignored, 149 MB).  Comparing it against
`module_firmware/00.06.0521/`:

* 16 of the 19 overlapping files are **byte-identical** - the upgrade did not
  touch them, so there is no old/new ciphertext pair to exploit there.
* Only 0306, 0805, 0902, 2300, 2401-2406 actually changed between the two
  packages, and their inner-header magic (`0x48395009` at `+0x00`) is the same.
* Comparing the two 0400 gimbal images (`v00.01.12.69` vs `v00.02.20.65`) gives
  an LCP of only 9 bytes and 54 aligned (same-offset) identical 16-byte blocks
  out of 23 826 — i.e. essentially no *position-correlated* structure. That is
  consistent with the current model: one per-module-ID codebook, position
  independent — the two images do share 36 ciphertext block *values*, but at
  different offsets (`05_dead_ends.md` §8, `07_cipher_mode.md`). Same for the
  0902 / 2300 / 240x pairs (7 blocks each, i.e. noise).

So the backup directory does **not** give us a known-plaintext pair.  It does
give us the exact containers for the running firmware, which is what §3 needed,
and it adds a 141 MB sample (0801) to the corpus.

## 7. Reproduce

```sh
# on the Mac, robot plugged in
git push rm main
ssh -p 2222 root@localhost '. /data/rmtools/rmenv; python /data/robotdev/robot/scan_hardware.py'
ssh -p 2222 root@localhost '. /data/rmtools/rmenv; python /data/robotdev/robot/probe_devices.py'
# firmware snapshot
ssh -p 2222 root@localhost '/system/xbin/busybox tar cf - -C /data/upgrade/backup .' \
  | tar xf - -C module_firmware/ondevice_backup
```
