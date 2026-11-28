# 07 - Mode of operation of the module body cipher (decisive test)

Short version: the body cipher is **ECB-like with position-independent block
codebook**, *not* CBC with a per-segment IV reset.  The CBC-with-IV-reset
hypothesis recorded in the working notes is contradicted by two reproducible
observations.  Re-run with `tools/mode_test.py`.

## What the repeat structure actually is

Aligned to `payload[hdrsize:]` (the body start), the encrypted images show:

| image | identical 16-block runs | identical 256-byte units at stride 256 |
|---|---|---|
| `0306 v01.03.32.00` | 29 consecutive pairs, longest run **14 blocks** at body `+0x7e2d0` | 0 |
| `0306 v01.03.31.11` (on-device backup) | 21 consecutive pairs, longest run **14 blocks** at body `+0x7de40` | 0 |
| `0400 v00.02.20.65` | 0 | **274 units**, first at body `+0x500` |
| `0400 v00.01.12.69` | 0 | 4 units, first at body `+0x500` |
| `0401 1200-1203 2300 2401-2406` | 0 | 0 |

A side observation from the same scan: the four ESC images `1200..1203` have
inner header sizes 268/300/332/364 and body lengths that step by exactly 32
bytes, while the *files* are all 32032 bytes - the header absorbs the
difference, which is consistent with one key and one build serving all four.

Two independent fingerprints, and they cannot both come from the same CBC
construction:

1. **Consecutive identical ciphertext blocks** (`0306`).  In CBC decryption
   `P_i = D(C_i) ^ C_{i-1}`, so `C_i == C_{i+1}` would require
   `P_{i+1} = D(C_i) ^ C_i`, i.e. `C_i` is a fixed point of
   `x -> D_k(x) ^ x`.  For a real AES key that happens with probability
   ~2^-128 per position; we see 29 of them, in runs up to 14 blocks, at
   offsets that are *not* multiples of 256 (`0x7e2d0 mod 256 = 0xd0`,
   `0x7de40 mod 256 = 0x40`).  A 14-block run of such fixed points is
   impossible.  In ECB it is simply a 224-byte run of one plaintext block
   (flash padding / erased region), which is exactly what it looks like.
2. **256-byte repeat units** (`0400` v02).  274 consecutive 256-byte units are
   byte-identical, the first pair starting at body `+0x500` (which *is*
   256-aligned, so on its own this observation does not discriminate).  In the
   same image the repeated block values sit at offsets `48, 64, 80, 96, 112,
   128 mod 256` - i.e. the 256-byte period is a property of the *plaintext* (a
   long constant region), not of a cipher segment boundary.  The `0400` v01
   image has the same structure with only 4 units.

Position independence was already proven for `0400` v01 vs v02: 36 shared
ciphertext block *values*, of which **0** share a first offset.  Under any
chained mode (CBC/CFB/CTR/OFB) a ciphertext value produced at offset A cannot
reappear at offset B in a different file, and certainly not in the same file at
a different position.

## Consequences for the key hunt

* Treat the body as a straight block-codebook: **any** 16-byte plaintext guess
  at **any** 16-aligned body offset is a valid known-plaintext pair for the same
  key.  We do not need to know segment boundaries.
* The `0306` padding runs are the cheapest oracle: a 14-block run of `ff` or
  `00` plaintext (STM32/AT32 flash is erased `0xff`) gives 14 free known
  plaintext/ciphertext pairs at once, at arbitrary positions.
* The `0400` v02 constant region gives 274 x 16 more pairs, all with the same
  16 values.
* Because the codebook is position independent, cross-image block intersections
  (already measured: `1200 ∩ 1201/1202/1203` = 1951/1949/1947 of ~1955 blocks)
  are a *codebook equality* test, which is why they are non-zero only inside one
  module-ID family.

## What is still open

The key itself.  Everything in `05_dead_ends.md` still stands: no candidate
(OTP windows, PUEK, `sha256(otp)`, outer `0x30` blobs, `derive_sym_key` sweep,
the two `K1`/`K2` values) decrypts any of these known-plaintext pairs.  The
practical route is still to make `dji_verify`/`libdji_sec.so` hand over the key:
either run `dji_verify -H <sha256(otp)> -n 0400 -o out.bin <image>` on the
device, or emulate `WAES_encrypt_paek` in `tools/waes_emu.py` (the `So` section
recovery for `libdji_sec.so` was still broken at the time of this note —
scrambled `e_phnum`/`e_shnum`. The real `libdji_sec.so` values are **8/24**,
`shoff=0x14168`; the `27` recorded here is the *`dji_verify`* value, wrongly
applied to both. Corrected tables + the working harness: `10_waes_whitebox.md`
§3, `11_offline_harness_overnight.md` §1.)
