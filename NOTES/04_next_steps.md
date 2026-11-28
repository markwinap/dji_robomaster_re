# Plan / next steps

Ordered by expected value. Items 1–3 are the decryption critical path.

> **Status update (later sessions):** items 1–3 are closed. §1 is moot — the
> `dji_verify` decompile shows module `.pro.fw.sig` files never reach
> `dji_verify` (`11_offline_harness_overnight.md` §10); §2 shipped and Route A
> ran and was falsified (§6 there); §3 needs the MCU-side codebook, out of
> reach (JTAG fused). The OTP-ladder route (§8 there) was also falsified.
> What remains open here: §5–§6 items and the §7 git wrap-up.

---

## 0. Housekeeping status

* [x] `README.md` now states the **ECB** finding (the old "CTR family, no
      repeated blocks" claim came from a mis-aligned scan, see
      [`05_dead_ends.md`](05_dead_ends.md) §1) and carries the third, decisive
      fingerprint (consecutive identical blocks) - see
      [`07_cipher_mode.md`](07_cipher_mode.md).
* [x] `0805` plaintext-tar and `0902` plaintext-ARM findings are in
      `README.md` §"Encryption classification".
* [x] `README.md` §"Workspace contents" points at `NOTES/` and lists the
      on-device tooling (`robot/`, `tools/rmsh`, `rmtools_*.sh|py`).
* [x] Device inventory written up: [`06_devices.md`](06_devices.md) plus a
      "Connected devices and modules" section in `README.md`.
* [x] Push workflow: `git push rm main` deploys to `/data/robotdev` on the
      robot (bare repo + `post-receive` hook, Alpine git/rsync under
      `/data/rmtools`).
* [x] `/system.md5` digest **resolved**: it is **CRC-32** (poly `0xEDB88320`,
      init 0, final complement, `%08x`), not MD5 — the manifest now **fully
      reconciles** with the stock OTA (623 direct matches + 73 symlink aliases +
      1 placeholder = 697/697, 0 mismatches); tool `tools/system_crc.py`. See
      [`08_ota_0801.md`](08_ota_0801.md) §5/§6.
* [x] `0801` container characterised: an **unencrypted** `IM*H`-wrapped,
      jar-signed OTA ZIP (749 entries) — same bytes as `firmware_dump/ota.zip`
      + 5 pad bytes. Tool `tools/extract_0801.py`.
* [x] Key-name split found: MCU images carry `PRAKPUEK` @0x28, boot images
      (`normal.img`, `recovery.img`) carry **`PRAKIAEK`** — two different keys.
* [x] DUML CRC tables cross-checked against DJI's own `duml_crc.py` shipped in
      the OTA: **byte-identical, 256/256 entries** for both CRC8 and CRC16.
* [x] eFuse/OTP tooling documented (`/system/bin/efuse` = `/dev/mem` mmap of
      the `0xe007c000` window, 128 B / 32 words, word 28 = SE/JTAG/OTP-lock
      flags; `dji_chkotp` = OTP CRC check; `efuse_step1.sh` provisioning).

### Open decisions / next actions

* [ ] **Ask the user before enabling telemetry pushes.** `SET_PUSH_PARAM`
      (0x02) / `START_PUSH_PARAM` (0x04) on cmdset 0 is a state change; without
      it the FC pushes nothing, so ESC/gimbal/armor sensor streams stay
      invisible (passive listen = 0 frames, verified).
      **Better first move (§0.7):** read the robot's own `blackbox` log corpus —
      it may already contain that traffic with no state change at all.
* [ ] Pull `/blackbox/dji_mb_ctrl` + `/blackbox/dji_hdvt_uav` and run the
      official `dji_mb_parser` on them (§0.7, see `09_blackbox_logs.md`).
* [ ] Use `dji_mb_ctrl` (official on-device DUML sender, now in `tools/sec/`)
      for read-only requests instead of hand-rolled `sendto()`.
* [ ] ESC `1201-1203` are physically present but silent to
      `GET_DEVICE_VERSION` (only ESC 0 answers). Find the per-ESC query the SDK
      uses (`rm_module.py` / `duml_cmdset.py`) if we want all four.
* [ ] `tools/rm_push.sh` rsync path variant
      (`--rsync-path=/data/rmtools/shim/rsync`) as a second push method.
* [ ] Git history squash into one fresh commit authored by `markwinap`
      (pending user instruction on when).
* [ ] `ota_0801/` (working extraction dir) is **git-ignored** — the tracked
      copies live in `tools/ota_scripts/` and `tools/sec/`, and the whole tree
      is re-extractable with `tools/extract_0801.py --extract ota_0801`.

---

## 0.5 New critical-path item: known-plaintext against `PRAKIAEK`  ← highest value

`normal.img` / `recovery.img` are encrypted under the `PRAKIAEK` key, but their
**plaintext is already known**: the outer header names the sections and load
addresses (`LRFS` ramdisk @ payload `0x34d120`, size `0x5e9be`, load
`0x07400000`), and the *decrypted* ramdisk is what we pulled live from the
running device (`tools/init.rc`, `tools/system.md5`, `tools/system_check`,
`tools/dji_verify`). That is a ~380 KB known-plaintext pair.

Steps:

1. **Get the exact plaintext from RAM instead of reconstructing it.** The header gives the
   load addresses, and `/dev/mem` is readable (the `efuse` binary mmaps it):
   `KERN` @ `0x06400000+0x8000` size `0x2f44a8`, `LRFS` @ `0x07400000` size `0x5e9be`.
   `dd if=/dev/mem …` at those addresses gives byte-exact plaintext, and the matching
   ciphertext is at payload offset `0x34d120` inside `normal.img`/`recovery.img`.
   (Fallback: the live ramdisk files `tools/init.rc`, `tools/system.md5`,
   `tools/system_check`, `tools/dji_verify` are the same content but not raw-aligned.)
2. Run `tools/mode_test.py` on `normal.img`/`recovery.img` — if the same
   codebook-ECB fingerprint appears, the two families share the construction.
3. If ECB: recover the codebook mapping for the known blocks, then test whether
   the *derivation* is shared with `PUEK` (both go through `dji_verify`/keymgr,
   and `dji_derivekey` accepts a parent key as `-p file` / `-P hexstring`, i.e.
   offline derivation is supported by design).
4. Also read the efuse area on-device (`efuse -r -f /tmp/efuse_all.bin`,
   `efuse -r -s 20 -l 92 -f /tmp/otp_92.bin`, `efuse -r -s 112 -l 4`) — the
   panic partition is all-zero on this unit, so the OTP only exists in the SoC
   window. `dji_chkotp` will tell us its CRC layout.
5. Capture `/proc/cmdline` in full and check for the **`daak=`** token that
   `secure_debug.sh` parses (never captured yet).

---

## 0.6 New lead: 89 `/system` files are outside the integrity check

`system_check` iterates the manifest, so unlisted files are never digested. **89 of the 712
`system/**` files in the stock OTA (50.1 MB) have no manifest entry** — including
`/system/firm/python_files.tar.gz` (21.5 MB, the tarball `dji_sys` extracts into
`/data/python_files`, the interpreter `init.rc` starts), `system/bin/dji_vision`,
`libcrypto.so`, `libssl.so`, `libx509ac.so`, `system/etc/config.xml`,
`install-recovery.sh` and 9 of the 13 `system/lib/modules/*.ko`.

*Documented as a finding only* — patching any of them needs a rw `/system` remount and is a
write to the verified partition; the `/data`-side sitecustomize hook stays the chosen
persistence mechanism. Full list: `NOTES/08_ota_0801.md` §6.

---

## 0.7 New lead: the `blackbox` corpus = passive DUML capture (no state change)

The FC only answers requests, so our passive listen saw 0 frames. But the robot writes its
own transport/message records to the **`blackbox` partition** (1.8 GB, `by-name/blackbox`,
mounted `/blackbox`, rolling 20 × 10–30 MB per channel), and DJI ships the analyzer:
`dji_mb_parser` (now in `tools/sec/`). The message-bus controller's own log dir is
**`/blackbox/dji_mb_ctrl`** (`output_port` 8911), the FC-link daemon's is
`/blackbox/dji_hdvt_uav` (8910).

`dji_mb_parser`'s `.rodata` hands us the record vocabulary for free: 11 channel types
(`Local/IP/WL/UART/I2C/SPI/CAM/ADB/HPI/USB/IAP2`), record kinds
(`Logic/NAL/Output/Input/Callback/Filtered/Forward`), ids as `0x%X.%X` (**id.type**) and
message ids as `0x%02X.%-2X` (**cmdset.cmd**), µs start→end stamps, and per-host
`msg / Hz / bytes / bps` summaries. Full details + capture recipe:
[`09_blackbox_logs.md`](09_blackbox_logs.md).

Also new: **`dji_mb_ctrl`** is an official DUML *sender* (`-s cmd_set -c cmd_id -t target_idx
-g target_type -q seq_id -a attrib`, `-i` interactive menu, `-b batchfile`, synchronous
`duss_event_send_sync()` with the reply printed) — a supported way to probe addressing
through the real stack. Read-only commands only, same discipline as `tools/duml_codec.py`.

---

## 1. Try `dji_verify -H <param key>` offline  ← highest value, untested

`README.md` records that `dji_verify` accepts **`-H <64-hex>`** = a
pre-supplied param master key, bypassing the OTP read. And `dji_verify`'s init
computes that master key as:

```
param_master_key = SHA256( the 524-byte OTP read from phys 0xe007c000 )
```

We already have that exact 524-byte dump in `/tmp/otp_524.bin`, so:

```
SHA256(/tmp/otp_524.bin) = 0671fd41a5daa677c277e5e16fac20d2bfe5d708c26b874c82da998bdc71e8c0
```

**Action:** once the robot is back on USB ADB (it was unplugged at the time of
writing), run on-device:

```sh
adb push module_firmware/00.06.0521/xw607_0400_v00.02.20.65_20200331_hw01.pro.fw.sig /data/local/tmp/
adb shell 'export HOME=/data; /system/bin/dji_verify \
   -H 0671fd41a5daa677c277e5e16fac20d2bfe5d708c26b874c82da998bdc71e8c0 \
   -n 0400 -o /data/local/tmp/out.bin \
   /data/local/tmp/xw607_0400_v00.02.20.65_20200331_hw01.pro.fw.sig'
```

Then check `out.bin` entropy. If it drops to ~6–7 and ARM vectors appear, the
body key is reachable and we can extract the PUEK + per-image scramble key
directly. Also try without `-H` (native OTP path) and with `-d <file>`.

Note: earlier runs of `dji_verify` produced entropy-8.0 output, i.e. it did not
decrypt — but those runs may have failed the key setup silently. Check stderr
and the `failed to get enc key: 0x%08x` / `failed to set scramble key` strings.

---

## 2. Fix `tools/waes_emu.py` ELF loading

`libdji_sec.so` has scrambled `e_phnum` / `e_shnum`. Real values:

```
phnum = 8     shnum = 24     shoff = 0x14168     (header lies: e_shnum = 40)
.shstrtab: off 0x14084, size 0xe3
```

The `So.__init__` recovery loop (search for the record with
`sh_type==3, sh_flags==0, sh_offset==e_shoff, sh_size==n*40`) still yields
`size=0x0`. Fix it and confirm:

```
.text  size=0x4a7c
.data  addr=0xb000  off=0xa000  size=0xa008
.bss   addr=0x15008 size=0x14d8
```

Then call `WAES_encrypt_paek(in=r0, out=r1, table=r2)` with `r2 = 0xb00a`
(the thunk `ldr r2,[pc,#4]; add r2,pc; b.w WAES_encrypt_real` resolves the
table to vaddr `0xb00a`, file offset `0xa00a`).

Test vectors to try, in order:

1. input `00…00` (16 B) — sanity, and check the output is stable/deterministic;
2. each outer-header `0x30:0x40` 16-byte blob (26 files);
3. each inner-header `+0x17` blob prefix.

Feed every result back as an AES-128-ECB key and test against the known
repeated blocks:

```
0400 v00.02.20.65  e3fdf364ab24b90318e37eed570c6554   (×276, stride 0x100)
0306               f1ca709be2cd5eb30a8dc3f9d6c318a5   (×28)
```

A hit = decrypting that block yields `00*16` / `ff*16` (or an ARM-vector-ish
block).

Environment: `unicorn 2.1.4` + `capstone 5.0.7` + `pycryptodome` in
`/tmp/csvenv/bin/python`. Unicorn 2.x uses `UC_ARM_REG_*`, not `UC_REG_*`.
`libdji_sec.so` is Thumb-2 — disassemble `0x5e44` / `0x41d4` with
`CS_MODE_THUMB`.

---

## 3. Fallback: pull the round keys out of the whitebox tables

If the obfuscated dispatch in `WAES_encrypt_real` can't be emulated, extract
the tables from `.data` (`0xa00a`, ~40 KB, entropy 7.94) and recover the
AES-128 round keys directly. Check for standard T-tables first:

```
T0[x] = S[x^rk0[0]]·02 | S[x^rk0[1]] | S[x^rk0[2]] | S[x^rk0[3]]
```

`README.md` describes them as "160 aligned 256-byte T-tables, affine-masked
S-boxes" — so expect affine masking; unmasking needs the known
`WAES_encrypt_paek` I/O pairs from step 2.

---

## 4. ECB known-plaintext shortcut (cheap, try in parallel)

Because the mode is ECB, a single known 16-byte plaintext/ciphertext pair does
**not** give the key — but it does let us *recognise* structure. Two cheap wins:

* [ ] Build a **block-frequency decoder**: assume the most common ciphertext
      block in an STM32 image = `00*16` or `ff*16` (erased flash / BSS). Then
      every occurrence of that block is a known plaintext block. Combined with
      the 0400 `256-byte region repeated 276×` pattern, this may reveal the
      image layout without the key.
* [ ] Use the **identical bodies** as an oracle: `2401..2406` bodies are
      byte-identical, and `1200..1203` bodies differ by ~nothing. So one
      plaintext recovery solves 6 images.
* [ ] Cross-check whether the ESC/armor/chassis/gimbal families share a key by
      testing whether a candidate key that works for one family also produces
      plausible blocks for another.

---

## 5. `dji_derivekey` (currently blocked)

`dji_derivekey -d <id>` always demands a `-c` check key and returns
`invalid input key` for every candidate tried so far (header `0x30` 16 B and
32 B, zeros, PUEK-hex via `-P`). `-k PUEK -s/-H … -x` returns
`ERROR: must input check key for device`.

Disassembly is at `/tmp/dk_xref.asm` (2763 lines). Next idea: trace what
`-c` is checked *against* — if it is compared to a value derived from the
param store, we can satisfy it from the OTP dump instead of guessing.

---

## 6. Remaining lower-priority RE

* [ ] Verify the RSA-2048 signature: modulus candidates at `0x5b12`, `0x5d1e`,
      `0x5f2a` (524-byte stride), exponent `01 00 01` at `0x5c12`.
* [ ] Capture live upgrade / module-flash traffic
      (`dji_sys`: `FW transfering fw_size:%d`, `fw_flash_program`).
* [ ] Re-attempt a wider OTP read. All attempts beyond the original 524 bytes
      failed (`OverflowError`, `Errno 22`, "offset must be positive", libc
      `mmap` → `MAP_FAILED`). Try `dd` of `/dev/mem` with `bs=1 skip=…`, or a
      second mmap at `0xe007c000+0x800` with `PROT_READ` only.
* [ ] Enumerate the param store records (`param_get`/`param_set` layout) to
      read PUEK/UPEK directly instead of via OTP.
* [ ] `0902` v01 and `1100`: figure out their non-standard inner headers.

---

## 7. Git wrap-up (explicit user request, do at the end)

```sh
git config --global user.name  "markwinap"
git config --global user.email "markwinap@gmail.com"
```

Then reset history to a single fresh commit (orphan branch or
`git reset --soft` root squash) and force-push. Current state: local commit
`6e1dd57`, **not pushed**, so a clean squash is safe.
