# Dead ends and disproved hypotheses

**Read this before re-trying anything.** Each entry was tested and is closed.

---

## 1. "The bodies are not ECB — zero repeated 16-byte blocks" — **WRONG**

This was an earlier conclusion in `README.md` and it is a **tooling bug**, not a
finding. The block scan was aligned from the **payload** start instead of from
the **body** start. The inner header sizes are not multiples of 16
(`0400` = 260 ≡ 4 mod 16, `0306` = 451 ≡ 3 mod 16, …), so an aligned-from-payload
scan misses every repeated block.

Aligned from the body start, repeats appear immediately:
`0400` v02 has 4 blocks repeated 276× at stride `0x100`; `0306` has 168 repeated
blocks. See [`02_module_firmware.md`](02_module_firmware.md) §4.

**Any future block-level scan must use `payload[hdrsize:]`, not `payload[0x1e0:]`.**

---

## 2. "Inner header `+0x12` is a scramble key" — **DISPROVED**

That u32 is a plain **Unix build timestamp** and matches the filename date for
every image checked:

```
0400 v01  0x5eb5621e = 2020-05-08   (file: 20200508)
0400 v02  0x5e833cd8 = 2020-03-31   (file: 20200331)
0306      0x63a51bac = 2022-12-22   (file: 20221223)
1200      0x5ea997fe = 2020-04-29   (file: 20200430)
```

Do not use it as key material.

---

## 3. "`dji_verify` decrypts the payload" — **DISPROVED**

`dji_verify` verifies the digest over the **encrypted** payload and emits the
payload **unchanged**:

```
/tmp/out_0306.bin   entropy 8.000
/tmp/out_1200.bin   entropy 7.994
```

It is a verifier, not a decryptor. Do not expect plaintext out of it without
the `-H` param-key path (see `04_next_steps.md` §1).

---

## 4. On-device `dlopen` / `dlsym` — **UNUSABLE**

`/system/lib/libdl.so` exports `dlopen`, `dlsym`, `dladdr` and `dlerror` all at
the **same address `0x54c`** (stub aliasing). Every `dlopen` call returns NULL
and then segfaults — including for plain `libm.so`.
`CDLL('libc.so').dlopen` also segfaults. `dlinfo` is absent.

Evidence files: `/tmp/dev_libdl.so`, `/tmp/dev_libc.so`, `/tmp/dev_libdji_sec.so`.
Failed probe scripts: `/tmp/waes_probe.py`, `/tmp/waes2.py` … `/tmp/w7.py`.

⇒ The only way to run `WAES_encrypt_paek` is **local emulation** (Unicorn) or
static table extraction.

---

## 5. Wider OTP reads — **FAILED**

Only the original 524-byte dump at physical `0xe007c000` exists
(`/tmp/otp_524.bin`). Every attempt to read more failed:

* `0xe007e000` and `0xe007c000 + 0x4000` mmap attempts → `OverflowError`,
  `Errno 22`, "offset must be positive"
* libc `mmap` via ctypes → `MAP_FAILED`
* direct `/dev/mem` reads without mmap → *Bad address*

---

## 6. `dji_derivekey` — **BLOCKED**

* `dji_derivekey -d <id>` always requires a `-c` check key.
* Every candidate check key tried → `invalid input key`
  (header `0x30` blob as 16 B and as 32 B, all-zero, PUEK hex passed via `-P`).
* `-k PUEK -s/-H … -x` → `ERROR: must input check key for device`.

Disassembly: `/tmp/dk_xref.asm` (2763 lines).

---

## 7. Key sweeps that produced **zero** hits

Do not repeat these without a genuinely new idea:

* Every OTP key (`DAAK`, `DAEK`, `DRAK`, `SAAK`, `WAEK`, `PUEK`, `UAEK`, `RARK`).
* Every 16-byte sliding window of the OTP dump.
* All pairwise XORs of OTP keys.
* Outer header `0x30` blobs (all 26 files), as key directly, and as
  `sha256(blob)[:16]`, `md5(blob)`, `AES-ECB-dec(PUEK, blob)`,
  `AES-ECB-enc(PUEK, blob)`.
* Outer `0xa0:0xb0` (sha256 prefix) and `0xe0:0xf0` (RSA prefix), same
  transforms.
* A 661,986-candidate `derive_sym_key`-style sweep:
  `AES-256-ECB-enc(parent||parent, digest(param)[:32])` over
  {md5, sha1, sha224, sha256, sha384, sha512} ×
  {module name, u32 LE, hex string, `board_sn`, header blob} ×
  {zero pad, 0xff pad, repeat pad} × {enc, dec, second block}.
* A 35-candidate targeted sweep (PUEK / per-file `0x30` / `0xa0` / `0xe0` ×
  raw / sha256 / md5 / ECB-dec-under-PUEK / ECB-enc-under-PUEK) tested against
  the known repeated blocks — **0 hits** (re-run 2026-11-23, still 0).

---

## 8. The inner-header high-entropy blob is **not** the per-module key

Evidence: `0400` v01 and v02 have **completely different** `+0x17` blobs, yet
the two images provably share the same body key (36 shared ciphertext block
values). So the blob cannot be the key itself.

Also: no 16-byte block of any inner header ever appears in that image's body at
the body's ECB alignment (tested on 0306, 0400, 1200, 1203, 2300, 2401).

---

## 9. Ports 8905–8916 are **not** RPC / DUML endpoints

They are per-process **blackbox log output** ports declared in `dji.json`
(pulled to `tools/dji.json`). Settled — do not chase them as an internal API.

---

## 10. Never patch manifest-listed `/system` files

The ramdisk `system_check` compares `/system` against `/system.md5`; a mismatch
triggers a **recovery reflash**. All persistence must go through the
`sitecustomize.py` hook (`tools/sitecustomize.py`), which is outside `/system`.

---

## 11. Unverified artifact — ignore

An earlier `adb shell find` printed
`/usr/local/lib/python3.6/dist-packages/...` paths that exist on **neither** the
Mac nor the robot. Treat as a spurious artifact.

---

## 12. `test_multi_enc` is **not** crypto — and `dji_mb_*` need the device

* `test_multi_enc` (in `tools/sec/`) looks like "multi-**enc**ryption" but its strings are
  all Hantro video-codec calls: `JpegEncInit`, `H264EncStrmEncode`, `VP8EncStrmEncode`,
  `PPInit`, `OSAL_AllocatorInit`, linking `libOMX.hantro.*.so` + `libGAL.so`. It is the
  factory **encoder** test — no key material, do not spend time on it.
* `dji_mb_ctrl` / `dji_mb_parser` link `libduml_{util,hal,frwk,osal}.so`, which exist only
  on the device (`/system/lib/`, 17–728 KB each). They cannot run on the Mac without an ARM
  sysroot — run them **on the robot** (`/data/robotdev/tools/sec/…`).

---

## 12. ELF parsing gotchas (not dead ends, but they cost time)

* Both `dji_verify` and `libdji_sec.so` have **scrambled `e_phnum`/`e_shnum`**
  (anti-RE, header claims `e_shnum=40`). Real values: `dji_verify` phnum=8,
  **shnum=27**, `shoff=0x1418c`, `e_entry=0xa90`, `.shstrtab` off `0x14078` size `0x112`;
  `libdji_sec.so` phnum=8, **shnum=24**, `shoff=0x14168`,
  `.shstrtab` off `0x14084` size `0xe3`. (Earlier notes used `shnum=27`/`0xa4` for both —
  wrong for `libdji_sec.so`; see `10_waes_whitebox.md` §3.)
* `.ARM.exidx` in `libdji_sec.so` reports size 0 in its section header but is
  really `0x1f0` bytes at `0x5f84`.
* `dji_verify`: first PT_LOAD `off=0 vaddr=0 filesz=0x8ff4` R+X ⇒ vaddr == file
  offset for text/rodata; RW segment `off=0x9dc4 vaddr=0xadc4` (delta `0x1000`).
* `libdji_sec.so`: text `addr == off`; `.data addr=0xb000 off=0xa000`
  (delta `0x1000`).
* Both are Thumb-2 — `0x5e44` and `0x41d4` must be disassembled with
  `CS_MODE_THUMB`.
* macOS `grep` treats a pattern starting with `--` as an option: use
  `grep -e "---- func"`.
* Device busybox has **no `head`/`sed`/`tail`** — pipe through the Mac.
* Device python needs `export HOME=/data` first.
