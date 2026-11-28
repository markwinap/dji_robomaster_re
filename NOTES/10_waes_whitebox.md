# 10 — WAES white-box AES: structure and the extraction plan

This is the **wrap-up reference** for the one crypto problem the project does not
solve by key recovery: the **body cipher** of the signed images (`*.pro.fw.sig`
module firmware, and the `PRAKIAEK` boot images `normal.img`/`recovery.img`). It is
a **white-box AES (WAES)** — the round keys are not stored anywhere in recoverable
form; they are baked, affine-masked, into a table blob inside the binary. This note
records exactly where the white-box lives, the two viable extraction routes, the
concrete blocker in `tools/waes_emu.py`, and a realistic effort/risk assessment.

It is documentation, not a working crack: the module bodies remain encrypted.

---

## 1. Why white-box, and why key recovery can't reach it

Established across `07_cipher_mode.md`, `08_ota_0801.md` and the OTP work:

* The body cipher is **position-independent block codebook** (ECB-like): identical
  plaintext blocks → identical ciphertext blocks (e.g. 14-block runs of erased-flash
  `ff` in `0306`, 274 stride-256 repeats in `0400`). See `07_cipher_mode.md`.
* **No OTP key decrypts it.** Every OTP key from the RAM fusebox blob
  (`DAAK DAEK DRAK SAAK WAEK PUEK UAEK RARK`, `robot/dump_otp.py`), raw or run
  through the confirmed `dji_derivekey` KDF
  (`AES-128-CBC-Enc(key=parent, iv=0, param‖pad-to-32)`, first 16 B), fails to map the
  `ff`/`00` padding block to its observed ciphertext under standard AES-ECB.
* The container outer-header `+0x30` 16-byte field is neither a key nor a KDF output —
  it is the **encrypted per-image scramble key** (`+0x2c` carries the key identifier;
  unwrap chain decompiled in `11_offline_harness_overnight.md` §10). Earlier notes
  called it a "key identifier" — superseded.
* The boot images' *payload* (kernel + initrd) is decrypted into RAM at boot, so its
  plaintext is reachable **without** the cipher (`robot/dump_kernel_ram.py`, live
  `rootfs /`) — but the stored `KERN` is compressed, so that RAM copy is **not** a
  block-aligned ct/pt pair for the stored ciphertext.
* There is **no plaintext module image anywhere**: the S1 forwards the encrypted
  `*.pro.fw.sig` over DUML and the target MCU decrypts it with its own key. So there
  is no known-plaintext shortcut for the module bodies.

⇒ The only way to decrypt module bodies is to **run or de-obfuscate the white-box
itself**. That is the whole content of this note.

---

## 2. Where the white-box lives

Two binaries carry it; both statically link the same `libdji_sec.so` code:

| binary | file | role |
|---|---|---|
| `libdji_sec.so` | `tools/sec/libdji_sec.so` (83 240 B) | the WAES implementation + the static table blob |
| `dji_verify` | `tools/dji_verify` (83 396 B) | boot/OTA verifier; embeds the same WAES + tables |

Exports / function map (`libdji_sec.so`, Thumb-2):

```
WAES_encrypt_real   @ 0x41d4   (7280 B, flattened/obfuscated)
WAES_encrypt_paek   @ 0x5e44   (thunk)
derive_upek         @ 0x4f24   (WAES of board_sn= token)
AES_set_encrypt_key @ 0x1e38   (plain AES path, for the param store, not the body)
```

`WAES_encrypt_paek(in=r0, out=r1, table=r2)` is a **thunk**:
`ldr r2,[pc,#4]; add r2,pc; b.w WAES_encrypt_real`, which resolves `table` to
**vaddr `0xb00a`** = **file offset `0xa00a`**, i.e. the table is *statically baked
into `.data`*, not derived from the device. So the white-box is fully present in the
repo copy of `libdji_sec.so` — no device needed to attempt extraction.

`WAES_encrypt_real` is deliberately obfuscated: `muls`/`sdiv`/`mls` modulus dispatch
plus an `adr r1,#8; ldr r2,[r1,r0,lsl#2]; add r1,r2; bx r1` jump table of `0x268`
entries at `0x4230`, handlers from `0x4230 + 0x268*4`.

---

## 3. Corrected ELF section table (the `waes_emu.py` blocker)

Both binaries have a **scrambled `e_shnum`** (anti-RE): the ELF header claims
`e_shnum = 40`, which overruns the file. The real counts differ per binary, and
`tools/waes_emu.py` was using the *wrong* one for `libdji_sec.so` — that is why its
`So` section recovery returns `size=0x0`.

Verified by parsing the section headers directly:

| binary | `e_shoff` | real `shnum` | `.shstrtab` off / size |
|---|---|---|---|
| `libdji_sec.so` | `0x14168` | **24** | `0x14084` / `0xe3` |
| `dji_verify` | `0x1418c` | **27** | `0x14078` / `0x112` |

(The old notes recorded `shnum=27` and `.shstrtab size 0xa4` for *both* — `27` is the
`dji_verify` value, wrongly applied to `libdji_sec.so`; `0xa4` is wrong for both.)

`libdji_sec.so` real sections (the ones that matter):

```
.text   addr 0x1508  off 0x1508  size 0x4a7c
.rodata addr 0x6174  off 0x6174  size 0x3a14
.data   addr 0xb000  off 0xa000  size 0xa008   <- WAES table blob (table @ 0xa00a)
.bss    addr 0x15008 off 0x14008 size 0x14d8
```

**Fix for `tools/waes_emu.py`:** load `libdji_sec.so` with `shoff=0x14168`,
`shnum=24` (not 27), map `.text`/`.data`/`.bss` at the addrs above, then call
`WAES_encrypt_paek` with `r2 = 0xb00a`.

---

## 4. Route A — emulate `WAES_encrypt_paek` (preferred)

Environment: `unicorn 2.1.4` + `capstone 5.0.7` + `pycryptodome` in
`/tmp/csvenv/bin/python`. Unicorn 2.x uses `UC_ARM_REG_*`. `libdji_sec.so` is Thumb-2 —
disassemble `0x5e44`/`0x41d4` with `CS_MODE_THUMB`. On-device `dlopen`/`dlsym` is
unusable (`/system/lib/libdl.so` exports resolve to `0x54c`), so local emulation is the
only way to *execute* the white-box.

Steps:
1. Fix the ELF load (section table above). Map `.text`, `.data`, `.bss`; stub
   `memcpy`/`memmove`/`memset`/`memcmp`/`strlen` (the emulator already has Thumb stubs).
2. Call `WAES_encrypt_paek(in=r0, out=r1, table=r2=0xb00a)` on chosen inputs.
3. Test vectors, in order:
   - `00…00` (16 B) — sanity + determinism check;
   - each outer-header `+0x30` 16-byte blob (the wrapped scramble-key ciphertext);
   - each inner-header `+0x17` 16-byte blob (per-family).
4. **Success criterion:** feed each WAES output back as an **AES-128-ECB key** and
   decrypt the known repeated body blocks; a hit yields `00×16` / `ff×16`:
   ```
   0400 v00.02.20.65  e3fdf364ab24b90318e37eed570c6554   (×276, stride 0x100)
   0306               f1ca709be2cd5eb30a8dc3f9d6c318a5   (×28)
   ```
   If WAES output *is* the body key, this both proves the construction and yields the
   key, after which the whole body decrypts with plain AES-ECB.

Caveat: WAES may be used only to *wrap* the body key (e.g. `derive_upek`-style), so the
output may need an extra step (hash/pad) before it is the AES key. The repeated-block
test is what disambiguates that.

---

## 5. Route B — static de-obfuscation of the tables (fallback)

If the flattened dispatch can't be emulated reliably, recover the AES round keys
directly from `.data` (`0xa00a`, ~40 KB, entropy ≈7.94):

* Look for standard T-tables first:
  `T0[x] = S[x^rk0[0]]·02 | S[x^rk0[1]] | S[x^rk0[2]] | S[x^rk0[3]]`.
* The tables are described as **160 aligned 256-byte T-tables with affine-masked
  S-boxes**, so expect input/output affine masks and inter-round external encodings.
  Removing affine masks needs known WAES I/O pairs — i.e. Route A's outputs feed
  Route B. So Route A is a prerequisite for a clean Route B, not an alternative.
* A cheaper partial win: even without full unmasking, if the body cipher is a pure
  block codebook, one can build a **codebook lookup** for the specific plaintext
  blocks that appear (e.g. the `ff`/`00` padding) by *emulating* WAES on those inputs —
  again requiring Route A to run.

---

## 6. Effort / risk assessment (honest)

* **Effort:** high. Route A needs a correct Unicorn harness for a flattened,
  jump-table-dispatched Thumb-2 routine with hand-written libc stubs; Route B needs
  affine-mask algebra. Realistically days, not hours.
* **Payoff:** decrypting module MCU firmware bodies (interesting for completeness /
  DUML flashing research). It does **not** unlock anything operationally new: the boot
  images' plaintext is already reachable via RAM, and the OTP ladder + KDF are already
  recovered and documented.
* **Risk:** low (fully offline, read-only; `libdji_sec.so` is in the repo).
* **Recommendation:** treat as optional. The crypto story is already complete as a
  *description* (white-box AES, key baked into tables, OTP ladder + KDF recovered, boot
  plaintext via RAM). Attempt Route A only if module-body plaintext is specifically
  wanted; the section-table fix in §3 is the concrete first step.

---

## 7. Cross-references

* `07_cipher_mode.md` — the codebook-ECB evidence (repeated-block statistics).
* `08_ota_0801.md` §12.3 — boot-image plaintext recovered from RAM; why it's not a KPA pair.
* `02_module_firmware.md` §7–8 — WAES export addresses, thunk, table vaddr, `derive_upek`.
* `04_next_steps.md` §2–3 — the original (partly wrong) `waes_emu.py` fix notes; superseded by §3 here.
* `robot/dump_otp.py` — OTP TLV blob from RAM; `robot/dump_kernel_ram.py` — live decrypted kernel.
* `tools/waes_emu.py` — the Unicorn harness to fix; `tools/mode_test.py` — cipher-mode test.
