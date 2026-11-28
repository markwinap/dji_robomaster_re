# Session status snapshot

Snapshot date: 2026-11-23. Target: DJI RoboMaster S1 (S/N `202517BN0V0DCE00A19X`),
firmware `00.06.0521`, connected over USB ADB as root.

> **Status update (later sessions):** the §4/§5 crypto items below are superseded.
> `waes_emu.py` now runs (Route A executed and falsified), the module body key is
> proven not S1-recoverable, and the `dji_verify -H` idea in §1 is moot for module
> firmware — `dji_verify` never sees `.pro.fw.sig` files. Current state:
> [`10_waes_whitebox.md`](10_waes_whitebox.md) and
> [`11_offline_harness_overnight.md`](11_offline_harness_overnight.md) §6–§10.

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
