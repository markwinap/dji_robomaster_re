# Module firmware — `*.pro.fw.sig`

Source: `module_firmware/00.06.0521/` (27 manifest entries, 26 `*.pro.fw.sig`
plus one `.cfg.sig`), pulled from the robot and from the 00.06.0521 OTA package.
Some 2020-era images also live on-device in `/data/upgrade/unsignimgs/`.

---

## 1. Outer container — `IM*H` (VERIFIED)

Fixed 480-byte (`0x1e0`) header, then a 256-byte RSA blob, then the payload.

```
offset  size  meaning
------  ----  -----------------------------------------------------------
0x00    4     magic  "IM*H"
0x04    2     u16 = 0x0001 (format version)
0x08    4     u32 = total file size                       (0x6eb20)
0x10    4     u32 = 0x000000e0   RSA blob offset
0x14    4     u32 = 0x00000100   RSA blob length (256 B, RSA-2048)
0x18    4     u32 = payload length                        (0x6e940)
0x1c    4     u32 = total size again                      (0x6eb20)
0x20    4     u32 = 0
0x24    4     u32 = 1
0x28    8     ASCII key-ladder tag: "PRAKPUEK" — the +0x2c half ("PUEK"/"IAEK")
                is the key identifier used by dji_verify's unwrap selector
0x30   16     per-file wrapped scramble key (high entropy, differs per file;
                AES-CBC-decryptable under a hardcoded blob — 11 §10)
0x40   36     NUL-padded module ID, e.g. "0400"
0x64    4     firmware version, 4 bytes in reverse order
                   0400 v00.02.20.65 -> 41 14 02 00
                   0306 v01.03.32.00 -> 00 20 03 01
                   1200 v01.02.01.17 -> 11 01 02 01
0x68    4     date-ish field (unresolved)
0x6c   24     zero
0x84   32     mostly zero, u32 = 1 at +0x9c
0xa0   32     sha256(payload from 0x1e0 to EOF)   <-- VERIFIED
0xc0   32     zero
0xe0  256     RSA-2048 signature blob
0x1e0    -    payload begins
```

All 27 manifest entries satisfy `file_md5 == md5` (VERIFIED).

`dji_verify` computes the digest over the **encrypted** payload and writes the
payload out **unchanged** — VERIFIED by entropy of its output
(`/tmp/out_0306.bin` = 8.000 bits/byte, `/tmp/out_1200.bin` = 7.994). So
`dji_verify` is a verifier, not a decryptor.

---

## 2. Inner header (VERIFIED for 22 of 26 images)

`payload[0x00:0x04]` (u32 LE) is the inner header size for the 22 MCU images:

| module | hdrsize |
|---|---|
| 0306 | 451 |
| 0400 | 260 |
| 0401 | 292 |
| 1200 / 1201 / 1202 / 1203 | 268 / 300 / 332 / 364 |
| 2300 | 279 |
| 2401–2406 | 280 (v00.05.x) / 312 (v00.06.x) |

Body = `payload[hdrsize:]`.

Decoded plaintext fields (all offsets relative to payload start). This layout
holds for **all 22 MCU images** — `+0x0e..+0x11` are zero and `+0x16` is `04`
in every one of them:

```
+0x00  u32   inner header size
+0x04  u8    01
+0x05  u32   version-or-magic. For 0400 it is the version as u32 LE of the
                reverse-order version bytes (v00.01.12.69 -> 0x00010c45,
                v00.02.20.65 -> 0x00021441), but 0306 carries the magic
                0x12345678 and 2300/2401 carry 0/0x0a000000.
                => use the OUTER header 0x64:0x68 for the version instead.
+0x09  u8    01
+0x0a  u32   size-ish, always slightly larger than the body length
                deltas observed: 20, 32, 56, 75, 160, 180, 204, 387  (unresolved)
+0x0e  u16   0
+0x10  u16   0
+0x12  u32   Unix build timestamp  <-- VERIFIED against filename dates
                0400 v01 0x5eb5621e = 2020-05-08   (file says 20200508)
                0400 v02 0x5e833cd8 = 2020-03-31   (file says 20200331)
                0306     0x63a51bac = 2022-12-22   (file says 20221223)
                1200     0x5ea997fe = 2020-04-29   (file says 20200430)
+0x16  u8    04
+0x17  ..    high-entropy blob, length = hdrsize - 0x17
```

The **outer** header version field `0x64:0x68` (4 bytes, reverse order) matches
the filename version for **26/26** images — that is the reliable version field.

Reproduce every number in this file with:

```sh
python3 tools/fw_survey.py module_firmware/00.06.0521
```

**The "+0x12 scramble key" hypothesis is dead** — that u32 is a plain Unix build
timestamp. Do not use it as key material.

### Properties of the `+0x17` high-entropy blob

* **Per-image, not per-family.** 0400 v01 and v02 have completely different
  blobs, yet the two images share the same body key (see §4).
* **Constant across sibling module IDs.** The 1200/1201/1202/1203 blobs are
  byte-identical except at `+0x12` (timestamp, 1 s apart) and `+0x27..+0x28`
  (a u16 that differs per module).
* Length is never a multiple of 16 (233, 245, 434 …), so it is not a plain
  ECB ciphertext stream.
* No 16-byte block of the header ever appears in the body at the body's ECB
  alignment (tested for 0306, 0400, 1200, 1203, 2300, 2401).

Open question: is this blob a per-image wrapped DEK, an encrypted digest, or a
signature fragment? Unresolved.

---

## 3. Per-image inventory

`hdrsz` = inner header size; `ent` = Shannon entropy of the body.

| file | hdrsz | payload | body | body ent | state |
|---|---|---|---|---|---|
| `00.06.0521.cfg.sig` | — | 6624 | — | 4.99 | **plaintext XML** (`<dji><device id="xw607">`) |
| `xw607_0306_v01.03.32.00_20221223_hw02` | 451 | 517696 | 517245 | 8.000 | encrypted |
| `xw607_0400_v00.01.12.69_20200508` | 260 | 380736 | 380476 | 7.999 | encrypted |
| `xw607_0400_v00.02.20.65_20200331_hw01` | 260 | 452928 | 452668 | 7.981 | encrypted |
| `xw607_0401_v17.33.00.24_20190105_hw01` | 292 | 30272 | 29980 | 7.994 | encrypted |
| `xw607_0805_v01.01.02.01_20220209` | — | 2795520 | — | 7.36 | **plaintext tar** (see §5) |
| `xw607_0902_v00.18.11.29_20181130` | — | 15776 | — | 6.90 | **plaintext ARM binary** (see §6) |
| `xw607_0902_v01.00.00.02_20211117_hw01` | — | 28256 | — | 6.68 | partially encrypted |
| `xw607_1100_v03.74.06.02_20200426` | — | 89728 | — | 7.40 | structured header, then high entropy |
| `xw607_1200_v01.02.01.17_20200430_hw02` | 268 | 31552 | 31284 | 7.994 | encrypted |
| `xw607_1201_v01.02.01.17_20200430_hw02` | 300 | 31552 | 31252 | 7.994 | encrypted |
| `xw607_1202_v01.02.01.17_20200430_hw02` | 332 | 31552 | 31220 | 7.994 | encrypted |
| `xw607_1203_v01.02.01.17_20200430_hw02` | 364 | 31552 | 31188 | 7.994 | encrypted |
| `xw607_2300_v00.01.04.48_20200601_hw03` | 279 | 20544 | 20265 | 7.989 | encrypted |
| `xw607_2300_v01.01.04.51_20221212_hw04` | 279 | 25664 | 25385 | 7.993 | encrypted |
| `xw607_2401..2406_v00.05.12.00_20190918_hw02` | 280 | 19008 | 18728 | 7.991 | encrypted, **all 6 bodies identical** (md5 `8e916a7a…`) |
| `xw607_2401..2406_v00.06.06.00_20211109_hw03` | 312 | 41024 | 40712 | 7.995 | encrypted, **all 6 bodies identical** (md5 `a7d742f4…`) |

Module host IDs: `0801` main controller, `0805` vision, `0902`, `1100` battery,
`0306` chassis, `0400` gimbal, `0401`, `1200–1203` ESC, `2300` shooter,
`2401–2406` armor.

---

## 4. Encryption mode: AES-**ECB** with a per-module-ID key (INFERENCE, very strong)

Evidence:

1. **Repeated ciphertext blocks occur only at 16-aligned offsets** relative to
   the body start. That is the textbook ECB fingerprint (CBC/CTR/CFB would not
   repeat).
2. **0400 v00.02.20.65**: 4 distinct blocks each repeated **276×** with stride
   exactly `0x100`, starting at body `+0x3b30` — i.e. a 256-byte region of
   constant plaintext repeated 276 times.
   Repeated block: `e3fdf364ab24b90318e37eed570c6554`.
3. **0306**: 168 repeated blocks; top counts ×28, ×14, ×8, ×5.
   Top block: `f1ca709be2cd5eb30a8dc3f9d6c318a5` (×28, first at `+0x609f0`).
4. **Position independence**: comparing `0400` v01 vs v02 over their common
   23,779 aligned blocks — **47** blocks match at the *same* offset, and there
   are **36** shared block *values*, of which **0** share a first offset. The
   codebook does not depend on position ⇒ ECB (in CTR/CFB/CBC a ciphertext block
   repeating at two different positions is essentially impossible).
5. **Consecutive identical blocks** (`0306`): 29 pairs, longest run **14 blocks**
   at body `+0x7e2d0` (`mod 256 = 0xd0`). CBC decryption would need `C_i` to be a
   fixed point of `x -> D_k(x) ^ x`; a 14-block run of those is impossible, and
   the run is not on any segment boundary. This is what kills the
   "AES-CBC per 256-byte segment with IV reset to 0" hypothesis that an earlier
   revision of these notes carried — see [`07_cipher_mode.md`](07_cipher_mode.md)
   and reproduce with `tools/mode_test.py`.
6. **Key is per module-ID family.** Cross-image 16-byte block intersections
   (aligned) are non-zero **only within the same module ID**:

   ```
   0400 v01 ∩ 0400 v02                    =   36
   1200 ∩ 1201 / 1202 / 1203              = 1951 / 1949 / 1947   (of ~1955 blocks)
   2401..2406 v00.05 ∩ each other         = 1170  (all bodies identical)
   2401..2406 v00.06 ∩ each other         = 2544  (all bodies identical)
   any pair with different module IDs     =    0
   ```

   ⇒ one key shared by the 4 ESC images (1200–1203), one key shared by the 6
   armor images (2401–2406), one key for 0400, etc. Never shared across IDs.
6. `1200` vs `1203` payloads are **99.94 % byte-identical** — only 20 bytes
   differ: inner-header `0x0`, `0x12`, `0x27-28`, plus a 16-byte trailer at
   payload `0x7b29`.

Not yet proven: that the primitive is AES specifically (rather than another
16-block cipher) — that requires recovering a key.

---

## 5. `0805` is NOT an MCU image — it is a plaintext tar (VERIFIED, new)

`xw607_0805_v01.01.02.01_20220209.pro.fw.sig`'s payload is a plain **ustar**
archive (owner `sirrine`, uid 1014, mtime 1644378671 = 2022-02-09):

```
dji_vision     787700  0755  ELF32 ARM ET_EXEC   (/system/bin/dji_vision)
config.xml       3757  0775  XML, <root><main_ctr…
libcnn.so      510200  0775  ELF32 ARM ET_DYN
upgrade_flag        0  0644
cnn_model.tar 1474560  0664  nested ustar
upgrade.sh     4518    0775  shell script
```

Extracted to `module_firmware/extracted/0805_v01.01.02.01/`.

`upgrade.sh` is a plain `/system/bin/sh` script that does:

* `mount -o remount rw /system`
* `cp dji_vision /system/bin/dji_vision` + `chmod 755`
* `cp config.xml /etc/config.xml` + `chmod 644 /system/etc/config.xml`
* `cp libcnn.so /system/lib/libcnn.so` + `chmod 644`
* `mount -o remount ro /system`
* `mount -o remount rw /vendor`; `cp upgrade_flag /vendor/firmware/upgrade_flag`
* `rm -rf /data/vision/cnn_model/`; `cp cnn_model.tar /vendor/firmware/`;
  `busybox tar -xvf cnn_model.tar -C /data/vision/`
* `mount -o remount ro /vendor`; `busybox sync`

Commented-out blocks reference `imx377_cali`, `trajectory.tar`,
`face_model.tar`, `marker.tar`.

**Consequence:** the vision package is signed + MD5'd but **not encrypted**.
Encryption is applied selectively per image type, so the "module body
encryption" is a property of the MCU images, not of the container format.

---

## 6. Other plaintext images (VERIFIED)

* `xw607_0902_v00.18.11.29_20181130` — payload starts directly with an ARM
  vector table, **no inner header**: initial `SP = 0x200017f8`,
  reset handler `0x0800327d`, then the usual handler table. Cortex-M style.
* `xw607_0902_v01.00.00.02_20211117_hw01` — payload starts with a table of
  u32s in the `0x10095xx`–`0x101c2xx` range (looks like a jump/function table);
  entropy 6.68 ⇒ partially encrypted.
* `xw607_1100_v03.74.06.02_20200426` — payload starts
  `01 00 03 ff 04 00 05 00 …` then `ff`-filled padding then high entropy.
* `00.06.0521.cfg.sig` — plaintext XML config.

---

## 7. Key material found on the device

### OTP dump (`/tmp/otp_524.bin`, from `0xe007c000`, 524 bytes)

TLV-style layout:

```
0x10  DAAK
0x30  DAEK
0x50  DRAK
0x70  SAAK
0x90  WAEK   (len 4)  value aa75e2b2
0xa4  PUEK   -> 8120ca7f6cc9cb7f908a377ea0646c12
0xc4  UAEK
0xe0  RARK
0xf8  ..     256 bytes of high-entropy data (unknown)
```

No `GFAK` / `PRAK` / `RRAK` tags present.

### Key-ladder strings in `dji_verify`

* String table at `0x1510`: `RRAK GFAK PRAK PUEK`
* `strcmp` chain `0x14c0`–`0x1500`, byte-mixing KDF loop from `0x1540`

### `libdji_sec.so` exports (device copy == repo copy, byte-identical)

```
AES_set_encrypt_key  AES_set_decrypt_key  AES_encrypt  AES_decrypt
AES_cbc_encrypt  AES_ctr128_encrypt
aes_ctr            @ 0x1f38
aes_cbc_encrypt    @ 0x2008
aes_cbc_decrypt    @ 0x20d0
derive_sym_key     @ 0x22a0
param_str2tag      @ 0x3c42
param_init / param_import / param_import_user / param_get / param_set / param_set_key
rsa_load_privkey   rsa_load_pubkey
WAES_encrypt_real  @ 0x41d4
WAES_encrypt_paek  @ 0x5e44
```

* `derive_sym_key(r0=out, r8=inlen, r2=param, r3=?, [sp+0x78]=?, [sp+0x7c]=len)`
  = pad `digest(param)` to 32 B, then AES-256-CBC-encrypt with `key = iv =
  parent`, output the first 16 B.
* `WAES_encrypt_paek(in=r0, out=r1, table=r2)` is a thunk:
  `ldr r2,[pc,#4]; add r2,pc; b.w WAES_encrypt_real` ⇒ **table vaddr `0xb00a`**
  (file offset `0xa00a`, inside `.data`, i.e. statically baked in — not derived
  from the device).
* `.data` is ~40 KB of entropy-7.94 whitebox tables.
* `WAES_encrypt_real` is flattened/obfuscated: `muls`/`sdiv`/`mls` modulus
  dispatch, plus `adr r1,#8; ldr r2,[r1,r0,lsl#2]; add r1,r2; bx r1` jump table
  of `0x268` entries at `0x4230`, handlers from `0x4230 + 0x268*4`.

### `dji_verify` rodata anchors (resolved via `ldr [pc,#K]` + `add rN,pc` emulation)

```
0x5821  "cat /proc/cmdline | grep production"   (ref 0x1412)
0x5883  "PUEK"
0x588a  "/dev/mem"                              (ref 0x2dc4)
0x591c  "/proc/cmdline"
0x592c  "board_sn="
0x5938  "fail to calculate digest for param"
0x595b  "dji_image_verify_final"
0x5972  "dji_image_decrypt_scram_key"           (refs 0xe26 / 0xe4a / 0xe84)
0x598e  "dji_image_verify_header"
0x59a6  "dji_image_verify_update"
0x59be  "dji_image_verify_init"
0x59d4  "dji_image_verify_file"
0x8d90  "aes_ctr"     (config key name, in .data)
0x8d98  "digest"      (config key name, in .data)
```

RSA-2048 modulus candidates at `0x5b12`, `0x5d1e`, `0x5f2a` (524-byte stride,
exponent `01 00 01` at `0x5c12`) — signature not yet verified.

---

## 8. Decryption path being built

Because on-device `dlopen` is broken (see `01_status.md` §5.2), the plan is to
**emulate** `WAES_encrypt_paek` locally with Unicorn, using the static `.data`
tables from `tools/sec/libdji_sec.so`. See `tools/waes_emu.py`.

Status: **done** — the section-table recovery was fixed (real `shnum=24`,
`10_waes_whitebox.md` §3) and the emulator now runs cleanly
(`11_offline_harness_overnight.md` §1); the Route-A battery it enabled
falsified the "WAES output == body key" hypothesis (§6 there).
