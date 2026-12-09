# Session status snapshot

Snapshot date: 2026-11-23. Target: DJI RoboMaster S1 (S/N `202517BN0V0DCE00A19X`),
firmware `00.06.0521`, connected over USB ADB as root.

> **Status update (later sessions):** the §4/§5 crypto items below are superseded.
> `waes_emu.py` now runs (Route A executed and falsified), the module body key is
> proven not S1-recoverable, and the `dji_verify -H` idea in §1 is moot for module
> firmware — `dji_verify` never sees `.pro.fw.sig` files. Current state:
> [`10_waes_whitebox.md`](10_waes_whitebox.md) and
> [`11_offline_harness_overnight.md`](11_offline_harness_overnight.md) §6–§10.
>
> **Status update (2026-12-07):** app RE + STA discovery + the 3DS client fix
> are in flight and uncommitted — full handoff, resume steps and blocked items
> in [`22_work_in_progress.md`](22_work_in_progress.md).

---

## 1. Environment / access — VERIFIED, working

| Item | State |
|---|---|
| USB ADB | works, serial `0123456789ABCDEF` |
| Root | `u0_a0@vm_wfc607:/ #` — full root, `mount -o remount,rw /system` works |
| Persistent SSH | works across reboots (verified twice) |
| Hostname persistence | works — `robomaster` |
| SSH over USB | `adb forward tcp:2222 tcp:22` then `ssh -p 2222 root@127.0.0.1` |
| SSH over WiFi | `ssh root@<ip>` after `ifconfig wlan0 up && dhcpcd wlan0` |

### How ADB actually gets enabled — VERIFIED (corrects an earlier inference)

A production unit boots with **no `adb` function** on the USB gadget, so `adb devices` is
empty after a cold boot. The route that works here is the official app's DIY-programming
**Python runner**, which executes user code **as root**:

1. Robot in **AP mode**, join `RMS1-cdf8d5` / `12341234`, connect the DJI app.
2. **LAB → DIY programming → Python**, then run:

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

The DIY runner restricts `__builtins__`, but the SDK module `rm_define` still holds the
real `__import__` in its globals — taking it from there escapes the sandbox, and
`subprocess` inherits the runner's uid, which is **root**.

Verified live (2026-12-01, uptime 1334 s, marker mtime 18:49 = the script run, not boot):

| Check | Result |
|---|---|
| `/tmp/dji/secure_debug` | `NonSecurePrivilege` — `adb_en.sh`'s default `$level`, i.e. called with **no argument** |
| `init.svc.adbd` / `service.adb.root` | `running` / `1` |
| `service.adb.tcp.port` | `-1` → USB only, no TCP adb |
| `sys.usb.config` = `sys.usb.state` | `rndis,mass_storage,bulk,acm,adb` |
| DIY interpreter | `root 543 1 /data/python_files/bin/python` — started at boot by `init.svc.dji_scratch` (`dji.scratch_service=1`), **not** spawned per script |

Consequences worth keeping:

* **Arbitrary root code execution on the robot through the official app** — no hardware
  mod, no signature bypass, no `/system` patch. This is the entry point every other
  on-device result in this repo depends on.
* The earlier claim that the app *auto-issues* a secure-debug command with a valid DAAK
  password is **retracted** (see `README.md` *Debug gating & ADB enablement*); the DAAK
  path was never used here.
* `adb_en.sh` also writes the pinmux that **enables the debug UART**
  (`devmem 0xe10093d0 8 0x40`, `0xe10093d4 8 0x48`) — so every session in which ADB was
  enabled also had UART available.
* The marker lives in `/tmp`, so expect ADB to be gone after a reboot and re-run the
  script. (In one suite, five `adb shell reboot` cycles kept ADB up — the gadget config
  evidently persisted across a warm reboot — but a cold boot does not carry it.)

Persistence mechanism (see `tools/sitecustomize.py`):

* `python3.6` auto-imports `sitecustomize.py` at interpreter start.
* Installed in **two** locations plus a backup, self-healing:
  * `/data/data/org.firststrata.roboreaper.python.static/libs/python/lib/python3.6/site-packages/`
  * `/data/data/org.firststrata.roboreaper.python.static/libs/python/lib/python3.6/lib-dynload/`
  * backup at `/data/local/tmp/.sc_backup.py`
* Hook sets hostname to `robomaster` and starts `dropbear -E -p 22`.

**Do not patch any file listed in `/system.md5`** — the ramdisk `system_check`
compares `/system` against `/system.md5` and a mismatch triggers a recovery
reflash. `system_check` and `system.md5` are copied into `tools/`.

Update (same day): the manifest digest is **CRC-32, not MD5** — `tools/system_crc.py`
reproduces all 697 entries against the stock OTA (`check` → 623 match / 0 mismatch, the
remaining 74 are the `toolbox`/`mksh`/`libGLESv3` symlink aliases + one placeholder).
Regenerating the manifest is therefore trivial (`gen`), but the manifest itself lives in
the **encrypted** `normal.img` ramdisk, so patching a listed file still needs the boot
image re-signed. See [`08_ota_0801.md`](08_ota_0801.md) §5/§6.

---

## 2. Firmware dump — DONE

`firmware_dump/` (git-ignored, reproducible with the commands in `README.md`):

* `ota.zip` — full 00.06.0521 OTA package
* 7 partition images + `bootarea.img`

Device upgrade layout observed at `/data/upgrade/`:

```
backup/  config.xml  libcnn.so  incomptb/  unsignimgs/  wm330_0000.cfg.sig  xw607.cfg.sig
```

`/data/upgrade/unsignimgs/` holds 2020-era `.pro.fw.sig` files, including
`xw607_0801_v00.11.09.03` (~141 MB).

---

## 3. DUML protocol — DONE and live-verified

See [`03_duml_protocol.md`](03_duml_protocol.md). Codec is
`tools/duml_codec.py`, byte-identical to the official SDK output.

---

## 4. Module firmware (`*.pro.fw.sig`) — IN PROGRESS

Container format fully parsed, encryption mode identified as **AES-ECB with a
per-module-ID key**. The missing piece is the key. Details in
[`02_module_firmware.md`](02_module_firmware.md). All numbers are reproducible
with `tools/fw_survey.py`.

Sub-status:

| Piece | State |
|---|---|
| `IM*H` outer container (480 B header + RSA-2048 blob) | VERIFIED |
| Outer version field `0x64:0x68` | VERIFIED, matches filename for 26/26 |
| Manifest MD5s (all 27 entries) | VERIFIED OK |
| Inner per-module header layout (all 22 MCU images) | VERIFIED |
| Body encryption mode = AES-**ECB**, per-module-ID key | INFERENCE, very strong |
| Key scope: 1200–1203 share one key, 2401–2406 share one key | VERIFIED (block intersections) |
| `0805` = plaintext ustar package (`dji_vision`, `libcnn.so`, `upgrade.sh`) | **NEW, VERIFIED** |
| `0902` v00 = plaintext bare ARM image (no inner header) | VERIFIED |
| `dji_verify` decrypts bodies | **DISPROVED** — it emits the payload unchanged |
| "`+0x12` is a scramble key" | **DISPROVED** — it is a Unix build timestamp |
| `WAES_encrypt_paek` / `WAES_encrypt_real` in `libdji_sec.so` | located, whitebox-style |
| PAEK table pointer | vaddr `0xb00a` (file off `0xa00a`, in `.data`) |
| Per-module body key | **NOT RECOVERED — the blocker** |

### Single highest-value next action (untested)

`dji_verify -H <64-hex>` takes a pre-supplied **param master key**, and that key
is `SHA256(524-byte OTP read)` — which we already have on disk:

```
SHA256(/tmp/otp_524.bin) = 0671fd41a5daa677c277e5e16fac20d2bfe5d708c26b874c82da998bdc71e8c0
```

Full command in [`04_next_steps.md`](04_next_steps.md) §1. This has **not** been
tried yet; earlier `dji_verify` runs were without `-H`.

### Corrected this snapshot

`README.md` previously stated the bodies were **not** ECB ("zero repeated
16-byte blocks") and used a CTR/keystream-reuse narrative. That was a
**mis-aligned scan**: blocks were stepped 16 bytes from the payload start, but
the inner header sizes are not multiples of 16 (`0400` = 260 ≡ 4, `0306` = 451
≡ 3 mod 16), so every repeat was straddled. `README.md` has been rewritten to
the ECB finding; see [`05_dead_ends.md`](05_dead_ends.md) §1.

### New tools added this snapshot

* `tools/fw_survey.py` — the reproducible survey behind all of §4.
* `tools/extract_0805.py` — unpacks the plaintext `0805` ustar package.

---

## 5. Blocked / broken right now

0. **The robot is not connected right now** (`adb devices` → *no
   devices/emulators found*). Every on-device step in
   [`04_next_steps.md`](04_next_steps.md) waits on re-plugging USB ADB.

1. **`tools/waes_emu.py` does not run yet.** `libdji_sec.so` has scrambled
   `e_phnum` / `e_shnum` (anti-RE; the header lies `e_shnum=40`). Real values for
   `libdji_sec.so`: `phnum=8`, **`shnum=24`**, `shoff=0x14168`, `.shstrtab` at off
   `0x14084` size `0xe3`. (The old `shnum=27` was the *`dji_verify`* value, wrongly
   applied here — that mismatch is exactly why the loader returns `size=0x0`.)
   The `So.__init__` section-table recovery loop still returns `size=0x0` for
   sections — needs fixing. Expected sane result: `.text size=0x4a7c`,
   `.data addr=0xb000 off=0xa000 size=0xa008`, `.bss addr=0x15008 size=0x14d8`.
   Full extraction plan + corrected tables: `10_waes_whitebox.md`.

2. **On-device `dlopen`/`dlsym` is unusable.** `/system/lib/libdl.so` exports
   `dlopen`, `dlsym`, `dladdr`, `dlerror` all at the *same* address `0x54c`;
   every `dlopen` (even `libm.so`) returns NULL and then segfaults.
   `CDLL('libc.so').dlopen` segfaults too. `dlinfo` absent. So we cannot call
   `WAES_encrypt_paek` on the device — hence the Unicorn emulation path.

3. **Wide OTP re-read failed.** Only the original 524-byte dump at
   `0xe007c000` exists (`/tmp/otp_524.bin`). Attempts at `0xe007e000` and
   `0xe007c000 + 0x4000` all fail (`OverflowError`, `Errno 22`,
   "offset must be positive", libc `mmap` → `MAP_FAILED`).

4. **`dji_derivekey -d <id>` needs a check key.** Every candidate tried returns
   `invalid input key`; `-k PUEK -s/-H ... -x` returns
   `ERROR: must input check key for device`.

---

## 6. Loose ends / unverified oddities

* **Corrected, was: "the media cipher on UDP 10607 is unbroken".** There is no media
  cipher. The bulk type-2 payload on UDP 10607 is **plaintext Annex-B H.264 at 1280×720**,
  on two independent links, no key required. The earlier negative result was an artifact of
  the captures' `snaplen 512`: a parser that rejects a packet whose declared length exceeds
  the bytes on disk drops 16 613 of 20 779 robot→client packets — the whole video. The
  corrected evidence, the format invariants that settle it, and the `--video` reassembler
  are in [`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) §1.4. **Lesson for any future
  capture on this transport: `tcpdump -s 0`.**
* Unverified: whether a third party needs the `40/00` + `40/3f` media arm, or whether a
  bare manage already makes the robot stream type-2. Live sessions did show 1472-byte
  type-2 floods, but none has been checked against a full-snaplen capture. The two-run
  experiment that settles it (bare vs `--media`, with `--record-video`) is written out in
  [`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) §1.4.
* Unidentified: the `00/3f` frames from `0x01`→`0x02` (1611 frames, every payload prefixed
  `1d f8`). Not video, not compressed, not the H.264 stream.
* An earlier `adb shell find` printed `/usr/local/lib/python3.6/dist-packages/...`
  paths that exist on **neither** machine. Treat as an unverified artifact, not
  a finding.
* `tools/arm_strings.py` is still weak (per-function string/const/call resolver
  incomplete).

---

## 7. Repo / git state

* Local commit `6e1dd57` "Document DUML protocol + module MCU firmware
  (IM*H/PUEK) analysis" — **not pushed**.
* `.gitignore` excludes `firmware_dump/` and `robomaster_backup/` (both
  reproducible via `adb pull`); security binaries are kept in `tools/sec/`.
* **Pending user request:** once the RE work wraps up, reset the git history to
  a single fresh commit authored by:

  ```sh
  git config --global user.name  "markwinap"
  git config --global user.email "markwinap@gmail.com"
  ```

---

## 8. Firmware version landscape (researched 2026-11-28)

**Our robot runs `00.06.0521` (live `00/4f` read) and that is the newest S1
firmware publicly available — there is no newer release to diff against.**

Official version history (DJI release-notes PDF, still the newest doc on the
download center as of 2026-11-28 —
`https://dl.djicdn.com/downloads/robomaster-s1/20200916/RoboMaster%20S1%20release%20note%20EN%202020.9.16.pdf`):

| Date | Firmware | App |
|---|---|---|
| 2019-06-30 | v00.05.0020 | v1.0.2 |
| 2019-07-19 | v00.05.0026 | v1.0.2 |
| 2019-08-30 | v00.05.0028 | v1.0.4/1.0.5 |
| 2019-09-29 / 10-12 | v00.05.0038 | v1.0.6/1.0.7 |
| 2019-11-28 | v00.05.0046 | v1.0.8 |
| 2020-03-23 | v00.05.0100 | v1.1.0/1.1.1 |
| 2020-05-18 | v00.06.0100 | v1.1.2 |
| 2020-07-01 | v00.06.0300 | v1.1.2 |
| 2020-09-16 | v00.06.0500 (Education Hub support) | v1.1.4 |

Why `00.06.0521` is the last one:

* DJI's download center (`dji.com/downloads/products/robomaster-s1`, checked
  2026-11-28) offers **no firmware files at all** for the S1 — only manuals,
  and the newest release note is still the 2020-09-16 PDF. S1 updates shipped
  only through the RoboMaster app OTA; the product is EOL and no OTA newer
  than 0521 has ever been reported.
* Our own dump matches a post-2020 maintenance build: the `0801` system module
  is `v00.11.09.03_20200914` (Android base build
  `eng.jenkins.20200914.035134`, see `08_ota_0801.md`), while MCU module
  binaries in `module_firmware/00.06.0521/` run as late as
  `xw607_0306_v01.03.32.00_20221223` (Dec 2022). So 0521 = 2020 base +
  refreshed MCU images, rolled out ~2022-2023.
* Community corroboration: a Nov-2025 CSDN write-up ("Robomaster S1 更新后没有
  sdk 功能了", blog.csdn.net/iceeer/article/details/154611776) states the
  current firmware is `00.06.0521` and its SDK test is exactly our finding —
  TCP `40923` closed on the robot IP ⇒ network SDK unusable; the fix paths
  offered are the `dji_scratch/sdk` + patched `dji_hdvt_uav` hack or a
  firmware downgrade (mid-2025 Reddit threads). The
  `pierluigizagaria/robomaster-s1-preservation` project (docs updated Oct 2026)
  also treats `00.06.0521` as the reference build.

What changed vs the last *documented* release (0500): DJI never published
notes for 0521. Observed/known deltas:

* **Network SDK service removed** — no listener on 40921/40922/40923
  (VERIFIED on our robot, see `13_wire_driver_guide.md`); earlier firmware
  served the Python SDK there. This is the reason `robomaster_web` needs the
  `--bridge` bus fallback on this unit.
* MCU module image refreshes (e.g. module `0306` at `v01.03.32.00`, built
  2022-12-23) — contents not publicly documented.
