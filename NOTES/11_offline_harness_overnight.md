# 11 — Offline RE harness + detached overnight job

Captures the white-box emulation unlock, the two new offline findings, and how
to read the overnight run. Companion to `10_waes_whitebox.md`.

## 1. White-box emulation now executes (the unlock)

`tools/waes_emu.py` runs `WAES_encrypt_real` from `tools/sec/libdji_sec.so`
under Unicorn with **no faults** and deterministic output:

```
WAES(00*16) = cab1370226804768c52b4cc94b54cf69
WAES(ff*16) = 057812b2153b702f0e1fa0ae96b04810
```

Fixes that unblocked it:
- Relocation handling: the binary uses `R_ARM_GOT_BREL` (21), `R_ARM_GLOB_DAT`
  (23) and `R_ARM_RELATIVE` (2) — the old code only handled 2/6/22, so GOT
  slots (`__stack_chk_guard`, `__sF`, `optarg`) stayed zero and the first call
  faulted on a null load. Data imports are now backed by zeroed scratch objects;
  function imports by callable stubs.
- Python-side libc over a range-limited `UC_HOOK_CODE` (memcpy/memset/strcmp/
  malloc-bump-heap/`__aeabi_llsr`/stdio-over-MemFS), `RET_ADDR` sentinel.
- Reusable `Waes()` class: loads the `.so` once, snapshots the writable image +
  `.bss`, restores before each call. Throughput ~21 encryptions/s locally.

Entry points: thunk `0x5e44` → `WAES_encrypt_real` at `0x41d4`; white-box table
vaddr `0xb00a` (file `0xa00a`) — the thunk recomputes `r2` itself
(`ldr r2,[pc,#4]` literal `0x51be` + `add r2,pc` ⇒ `0xb00a`), so the harness
`--table` argument is ignored when calling the thunk; it only matters for a
direct `0x41d4` call. Call as `e.base + 0x5e44`. (Earlier revision of this
note said `0xb008` — wrong; `02`/`10` had it right.)

## 2. Static finding: every S1 crypto path is encryption-only

`tools/re_static.py` scans all `tools/sec/*` + `tools/dji_verify` for AES
artefacts. Result across all 12 ELF binaries:

- **no plaintext forward S-box, no inverse S-box, no decrypt T-table** anywhere;
- the encrypt T0 marker (`a5 63 63 c6`) appears only in `dji_derivekey`,
  `libdji_sec.so`, `dji_verify` — all encryption paths.

Conclusion: there is **no AES-decrypt routine and no plaintext module body key
on the S1 side**. The S1 relays the encrypted module image; the target MCU
decrypts it. A module body key is therefore not recoverable by S1-side software
RE — consistent with `10_waes_whitebox.md`. (Binaries are stripped: no
`.symtab`, only 3 dynsym exports each, so function names are not statically
available.)

## 3. Boot-image KPA: compress-then-encrypt, compressor is deflate

From `normal.img` (`IM*H`) segment table at `0xc0`, stride `0x20`:

| tag  | file_off | file_size | load       |
|------|----------|-----------|------------|
| TZOS | 0x0      | 0x58c50   | 0x1f800000 |
| KERN | 0x58c60  | 0x2f44a8  | 0x6408000  |
| LRFS | 0x34d120 | 0x5e9be   | 0x7400000  |

Stored KERN (`0x2f44a8`) is **smaller** than the live kernel dumped from RAM at
`0x6408000` (`0x74d438`), and matches no standard codec directly → the pipeline
is **compress-then-encrypt**: `stored = cipher(compress(kernel))`.

`zlib.compress(kernel, 9)` yields `0x2e636a` — within **2%** of the stored size,
so the compressor is deflate. `tools/re_kpa.py` sweeps the zlib grid
(level × wbits × memLevel × strategy) and tests whether
`WAES(compressed_block) == stored_block`. So far no first-block match: either
the boot body uses a **different white-box instance** than `libdji_sec`'s WAES,
or the live RAM kernel differs from the on-disk pre-compression plaintext
(relocation / decompression-stub differences). This is an open search, not a
dead end — the size match strongly implicates deflate.

## 4. The detached overnight job

Runs on `docker-server` inside Docker (host has Python 3.14, no pip). Image
`rmdev:1` (Dockerfile: `python:3.11-slim` + pinned unicorn/capstone/pycryptodome).

```
docker run -d --name rmdev-overnight \
  -v "$HOME/rmdev:/work" -w /work rmdev:1 \
  python3 -u tools/re_job.py --all --budget 28800 --out out
```

`tools/re_job.py` runs three phases as isolated subprocesses (a crash/hang in one
cannot lose the others), each time-boxed off the total budget:

| phase  | script         | budget | what it does |
|--------|----------------|--------|--------------|
| static | `re_static.py` | 600s   | ELF recon + boot KPA confirmation |
| kpa    | `re_kpa.py`    | 7200s  | deflate-compressor sweep vs stored KERN |
| waes   | `re_waes.py`   | 14400s | white-box battery + AES-ECB body-key oracle over all module images |

Outputs (bind-mounted, host-readable at `~/rmdev/out/`):
- `progress.log` — timestamped START/END/TIMEOUT per phase
- `summary.json` — rc + seconds per phase
- `static.out`, `kpa.out`, `waes.out` — full phase stdout
- `static_recon.json`, `kpa.json`, `kpa_deflate.json`, `waes_battery.json`

### Morning check

```
ssh markwinap@docker-server.local
cd ~/rmdev && cat out/progress.log out/summary.json
docker ps -a --filter name=rmdev-overnight
```

Look for:
- `waes.out` — any `forward_hit` (WAES output == a body's repeated block) or
  `key_hits` (a WAES output used as an AES-ECB key decrypts a body to boring
  plaintext). The oracle floor is run-length ≤3 for random keys vs threshold 96,
  so a hit is unambiguous.
- `kpa.out` / `kpa_deflate.json` — any `block0_match` (deflate variant whose
  first block white-boxes to the stored first block) and the closest size delta.
- `summary.json` — confirm no phase hit its timeout or errored.

## 5. Status / loose ends

- WAES emulation: **works** (Route A harness is live).
- Module body key: **not S1-recoverable** (static proof, §2). Route A battery is
  still worth running as a falsification, but a hit is not expected.
- Boot body cipher: deflate confirmed as the compressor; the exact white-box
  instance / plaintext alignment is the open question the kpa phase searches.
- `tools/waes_emu.py` + the `re_*.py` harness committed locally. **Push to `rm`
  pending**: the robot is not currently on adb and the `rmsh` LAN fallback uses
  the USB-gadget IP, so `git push rm main` fails until the S1 is reconnected.

## 6. Morning results (overnight run, 2026-11-24)

Job ran clean: all phases rc=0, container `Exited (0)`, total 2493 s.

| phase | time | outcome |
|---|---|---|
| static | 0 s | full ELF recon of 12 binaries (see §2 + §7) |
| kpa | 99 s | 450 deflate variants, **0** block0 matches |
| waes | 2393 s | **20 000** white-box inputs, **0** body-key hits |

**Route A falsified as expected**: 20 000 white-box outputs, none used as an
AES-ECB key decrypts any module body to boring plaintext, and none equals a
body's repeated block. The `libdji_sec` white-box is **not** the module body
cipher — consistent with the MCU-decrypts-its-own model.

**Boot compressor narrowed**: the kpa grid bracketed the stored size between
wbits=13 (+32 KB) and wbits=15 (−57 KB). Adding **wbits=14 (16 KB window)**
locally lands at **−0.24%** (`0x2f2717` vs target `0x2f44a8`) — the boot body is
deflate with a **16 KB window**, not the standard 32 KB. The residual 7.5 KB gap
is the live RAM kernel differing from the on-disk pre-compression plaintext
(runtime relocation / decompression-stub artifacts), so block-level matching
still fails.

## 7. New lead: the key-unwrapping path (corrects §2's overstatement)

§2 said "no decrypt path." That was true only for the *body cipher* (white-box
encrypt). The recon's import/string scan found real **key-decrypt** functions:

- **`libdji_sdr_sec.so`** (9 KB) — the strongest candidate:
  `dji_sdr_module_key_create`, `dji_sdr_session_key_create`,
  `dji_sdr_session_key_decrypt`; strings `"sdr_sec, module key gen:"`,
  `"session_key_dec plain: %s"`, `"session_key_dec chiper:"`,
  `"session_key_gen plain/chiper:"`, `"warnning! session-key rollback"`.
  Imports `AES_encrypt`, `AES_set_encrypt_key`, `derive_sym_key`,
  `param_set_key`, `lrand48`/`srand48` (standard AES + a nonce, not white-box).
- **`dji_verify`** — `dji_image_decrypt_scram_key` (image scramble-key decrypt),
  plus `"failed to set enc key"` / `"failed to set scramble key"`.
- **`libdji_sec.so`** — standard `AES_decrypt`, `aes_cbc_decrypt`,
  `AES_set_decrypt_key` alongside the white-box `WAES_encrypt_real`.

So the model refines to: **body = white-box encrypt (not invertible S1-side),
but module/session/image *keys* are unwrapped with standard AES** via
`dji_sdr_module_key_create` / `dji_sdr_session_key_decrypt` /
`dji_image_decrypt_scram_key`.

### 7.1 `libdji_sdr_sec.so` decompiled (Ghidra 12.2) — it is a *session* protocol

I decompiled the 9 KB `libdji_sdr_sec.so` (68 functions; full dump committed at
`tools/ghidra/decompiled/libdji_sdr_sec.so.c` + `.xrefs.txt`). It is **not** a
firmware body cipher — it is the **DUML secure-session key exchange for the SDR
module**, rooted in SAAK, with random time-seeded nonces. The whole ladder:

```
UAEK        = derive_upek()                         # from OTP (already extracted)
SAAK        = param_get("SAAK", key=UAEK)           # 16 B, read from the encrypted param store
secret_key  = derive_sym_key(SAAK, "secret code")   # 16 B   (FUN_00010afc)
secret_rec  = fopen("data/sdr_sec_record")          # 28 B on-device file, NOT in our dumps
secret_pt   = keystream_xor(secret_rec.enc, key=secret_key, ctr)   # 20 B  (FUN_000109d0)
module_key  = derive_sym_key(SAAK, secret_pt[:16])  # 16 B   "module key gen: %s" (FUN_00010f08)
```

The two crypto primitives it uses (both standard, not white-box):

- `FUN_000109b0(out,in,key)` = `AES-128-ECB-Encrypt(in)` (`AES_set_encrypt_key(...,0x80)`).
- `FUN_000109d0(out,in,key,ctr)` = a **reversible XOR-keystream cipher**: `ctr[0]+=1;
  ks=AES-ECB-Enc(key,ctr); out[0:16]=in[0:16]^ks`, then `ctr[0]+=1` again and
  `out[16:20]=in[16:20]^ks[0:4]`. The *same* call encrypts and decrypts, which is
  why `session_key_create` and `session_key_decrypt` both call it.

Why this is a **session** key, not a firmware body key:

- `dji_sdr_secret_code_generate` / `dji_sdr_session_key_create` seed with
  `srand48(time(0))` + `lrand48()` — **random, per-run nonces**. A static flashed
  firmware image cannot be encrypted with a per-session random key.
- The record carries a **monotonic counter + crc32** and the code logs
  `"warnning! session-key rollback"` — a replay/rollback guard, i.e. a live
  key-exchange state machine, not a one-time image unwrap.
- Root is **SAAK** (a session/auth key in the OTP ladder), not a firmware key.

**Conclusion**: emulating this path cannot yield a `*.pro.fw.sig` body key, and it
would additionally need the on-device `data/sdr_sec_record` (absent from every
dump). So the planned overnight emulation is **not** worth running — it targets
the wrong key. This is a *third* independent confirmation (after the static
no-decrypt-routine scan and the 20k-input Route-A falsification) that the module
body key lives on the **target MCU**, not the S1.

`dji_verify`'s `dji_image_decrypt_scram_key` is the only remaining S1-side
*image*-key path, but it unwraps the boot/OTA **scramble** key (the obfuscation
layer on the white-box-encrypted boot body), not a module body key.

### 7.2 `dji_hdvt_uav` decompiled (Ghidra 12.2) — the session-key handshake, mapped

To answer "what is missing to generate the keys that talk to the robot over WiFi",
I decompiled the 735 KB `dji_hdvt_uav` (2203 functions; full dump at
`tools/ghidra/decompiled/dji_hdvt_uav.c` + `.xrefs.txt`). It is the **only** binary
that links `libdji_sdr_sec.so` — so it, not the 13 KB `dji_sw_uav` the route table
credits with the 10607 socket, is what actually runs the SAAK-rooted session ladder.
(`dji_sw_uav` imports no `dji_sdr_*` symbol and only links the duml libs; it is an
OSD/stream helper.)

**This ladder is not on the WiFi path.** Both captures show zero `0x3f/0x99` → `0x22`
frames on UDP 10607, and the robot's `/data/sdr_sec_record` was byte-identical before and
after our live WiFi sessions. The handshake runs on the hdvt duss channel for the SDR
air link / module path. A third party on UDP 10607 needs none of it — see
[`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) §1.3–§1.4.

The four handshake handlers (all on the hdvt duss channel `0x56`, dispatched by msg
id inside `FUN_000503e0`):

| handler | duss req id | response msg | payload | what it calls |
|---|---|---|---|---|
| `hdvt_secret_code_prepare` `FUN_00043828` | — | — | 28 B (0x1c) record | `dji_sdr_secret_code_read`/`_generate` |
| `hdvt_secret_code_install` `FUN_00043d44` | (wire 0x1d = ctrl+28) | — | 28 B record | `dji_sdr_secret_code_save` |
| `hdvt_session_key_create` `FUN_00043fdc` | **0x99** | **0x22** | 48 B = key(16)\|record(32) | `dji_sdr_session_key_create` |
| `hdvt_session_key_decrypt` `FUN_00044248` | **0x9a** (len≥0x21) | **0x23** | key(16) | `dji_sdr_session_key_decrypt` |

`dji_sdr_session_key_create` (libdji_sdr_sec.so) mints a **fresh random** session key
(`srand48(time(0))` then 16× `lrand48()`), wraps it into the 32 B record
`version(4)|counter(4)|ctr(4)|enc_key(16)|enc_crc(4)` under `module_key` with the
keystream cipher, and returns *both* the plaintext key (kept locally to encrypt
frames) and the encrypted record (sent to the peer, which decrypts it with the same
`module_key`). A monotonic `counter` + `ctr` and the `"session-key rollback"` guard
make it replay-resistant. This confirms `tools/sdr_sec_ladder.py`'s
`decrypt_session_record` layout byte-for-byte.

**So the complete "keys to talk to the robot" picture is:**
1. `module_key` = offline ladder from SAAK + the on-device `data/sdr_sec_record`.
2. `session_key` = **cannot be precomputed** (random per session); it is obtained by
   running the `0x99`/`0x22` handshake against `dji_hdvt_uav` on 10607, or recovered
   from a captured `0x22` blob with `decrypt_session_record`.
3. The remaining unknown is the **network `sw_v2_proto` framing** that carries these
   duss msg ids over UDP 10607 (the duss ids above are on the internal bus; the
   on-wire DUML frame wrapper + the `attri` cipher-id ≠ 0 payload cipher are still
   not captured). USB-CDC (`/dev/ttyGS0`) remains the key-free control path.

### 7.3 On-device live session (robot back on adb) — record provisioned, `module_key` derived

The robot was reachable on adb (root, `xw607_dz_ap0002_v4`). Findings:

* **`/data/sdr_sec_record` did not exist** — `find` is absent from the stock shell
  (RC=127), so earlier "absent" results were partly false negatives, but a direct
  `ls /data/sdr_sec_record` confirms it is genuinely missing: no app/SDR pairing has
  ever run on this unit, so the secret code was never generated. hdvt's CWD is `/`,
  so the lib's relative `data/sdr_sec_record` resolves to `/data/sdr_sec_record`.
* Because we have root + SAAK + the primitives, we **provisioned** the artifact
  instead of pulling it: `tools/sdr_sec_ladder.py --build` writes a fresh, crc-valid
  60-byte record (the offline twin of `hdvt_secret_code_install`/`dji_sdr_secret_code_save`),
  `adb push`ed to `/data/sdr_sec_record`, pulled back, and re-verified with
  `--record` (crc_ok=True). This yields the long-lived per-robot secret:
  **`module_key = c340d3620adc887dd47c759c3ad371db`** (secret_pt random, secret_key
  `c3365f6e…`). The robot's lib reads the same file and derives the same `module_key`.
* **Transport inventory** (from `strace`/`/proc/net/unix`): the duss message bus is
  **abstract unix sockets `@/duss/mb/0xNNNN`**. hdvt (pid 236) owns `@/duss/mb/0x900`
  (host 900 / packid `0x09`); sw_uav (pid 242) owns `@/duss/mb/0x701` and holds the
  UDP **10607** socket (route items `vt_sdr_mdl.31/32`, `mobile`, `sw_v2_proto`). So
  the route table's 10607→sw_uav credit is correct at the *socket* level; sw_uav
  relays to hdvt where the crypto runs. `tcpdump` and `strace` are both on-device.
* **Injector attempt (negative result):** `dji_mb_ctrl -S test -R local -g 2 -t 0
  -s 0x3f -c 0x99` (the `test`/`local` route item `2` = `vt_air` idx 0) emits
  `msg_id 003f0099 … to 0200` but returns `duss_event_send_sync() error: -1007` and
  the record is **byte-identical** afterwards — the ladder did not run, so that route
  did not deliver to hdvt's `0x99` handler. hdvt also logs at level `error`, so the
  `sdr_sec, module key gen: %s` / `session_key_gen plain:` lines are suppressed by
  default (raise via `dji_log_control.sh`, which itself rides `dji_mb_ctrl -c 0xfa`).
  A clean live capture still needs either the real app handshake on 10607 (then
  `decrypt_session_record` on the `0x22` blob) or the correct bus addressing that
  reaches hdvt's dispatcher.

## 8. OTP-ladder key search — the last offline route, falsified

The module bodies are position-independent block-encrypted with a **per-module-ID
key** (README *Encryption classification*). Since we already extracted the whole
OTP TLV ladder from System RAM (`otp_ram.bin`: DAAK/DAEK/DRAK/SAAK/PUEK/UAEK/RARK),
the one untested hypothesis was that the per-module key is derivable from it. I
built `tools/key_search.py` to test exactly that:

- **raw**: key == an OTP key verbatim (all 7 16-byte keys + `WAEK×4`).
- **kdf**: `key = derive_sym_key(parent, label)` — the recovered KDF
  (`AES-128-CBC-Enc(key=parent, iv=0, PKCS7pad(label→32))[:16]`) — for every
  parent × label, where label ∈ {module ID as ASCII / hex-BE / hex-LE / int32-LE /
  int32-BE / decimal, container tag, the `+0x30` key-hash, filename stem, "PUEK",
  "UPEK"}.

Result over **24 images × 96 candidate keys = 2304 (image,key) pairs**, scored on a
0x2000-byte body sample: **every** best candidate scores `run=3, ent=7.98` — the
random-key baseline floor. Zero plaintext hits. The module body key is **not**
derivable from the extracted OTP ladder under standard AES-ECB.

Two facts pin the model down:

1. **PUEK is the payload key but not a standard-AES body key.** The RAM-TLV PUEK
   `8120ca7f6cc9cb7f908a377ea0646c12` is the same value `dji_derivekey` accepts as
   a parent on-device (README *dji_derivekey KDF*, `rc=0`), so it *is* the logical
   payload-encryption key — yet it (and every KDF form of it) fails to decrypt any
   module body as AES-ECB. The body cipher is the **white-box** codebook that bakes
   the key into its tables, not AES under PUEK.
2. **The module codebook is a *different* instance than the boot codebook.** The
   `libdji_sec` WAES test vectors `WAES(00·16)=cab13702…` / `WAES(ff·16)=057812b2…`
   do **not** appear as repeated blocks in any module body, so the module bodies use
   a separate per-module-ID codebook that is not present on the S1.

**Net**: boot/OTA body = the `libdji_sec` WAES instance (emulated, encrypt-only);
module MCU bodies = a distinct per-module-ID codebook held on the **target MCU**.
Three independent offline proofs now agree the module body key is not S1-side:
static (no decrypt routine), Route-A battery (20k WAES outputs, 0 hits), and this
OTP-ladder search (2304 pairs, all at baseline). Recovering a module body needs the
MCU's own codebook (SWD/JTAG flash extraction — JTAG is fused off), which is out of
scope. The S1-side crypto surface is otherwise fully mapped.

## 9. Boot-body KPA, closed — `wbits=14` WAES test + block profile

The overnight KPA grid used `wbits ∈ (15,-15,9,11,13,31)` and **never tried 14**.
My post-run size sweep put `wbits=14, mem=9` (a 16 KB deflate window, zlib CMF
`0x68`) at **−0.24%** of the stored KERN (`0x2f2717` vs `0x2f44a8`) — the closest
compressor variant found, beating the overnight best (`wbits=13`, +1.03%). So I ran
the one decisive experiment the grid missed: feed the `wbits=14` compressed stream's
leading blocks through the `libdji_sec` WAES and compare to the stored body.

- Emulator sanity first: `WAES(00·16)=cab13702…`, `WAES(ff·16)=057812b2…` — both
  reproduce, so the oracle is live.
- `wbits=14` (mem 9 and 8) and `wbits=-14`: **0/6 leading blocks match** the stored
  body through the `libdji_sec` WAES.

A second, independent signal confirms *why* the boot body resists the codebook
attack that the module structure invites: the stored boot body has **193 423 aligned
16-byte blocks, only 141 repeated values, max repeat ×5** — a near-random profile
(birthday expectation for 3 MB is ~1 collision; 141 is a mild anomaly). That is the
signature of **compress-then-encrypt**: the deflate stream is already entropy-coded,
so ECB has almost no repeated blocks to exploit — unlike the module bodies (×276 for
`0400`), whose uncompressed plaintext gives the codebook huge repeated-block leverage.

**Net on the boot body**: the compressor is now pinned to deflate with a 16 KB window
(`wbits=14`), but the KPA is **blocked by an unknown plaintext**, not by the cipher —
the live RAM kernel (`0x74d438`) is not the on-disk pre-compression image, so no exact
ct/pt pair can be generated, and the `libdji_sec` instance can be neither confirmed nor
denied as the boot body's codebook from a KPA. Cracking the boot body would need the
exact pre-compression kernel image (which is not stored on the device — only the
compressed-then-encrypted form and the decompressed-in-RAM form are available). This is
the same wall as the module body: the S1 holds only ciphertext and white-box encryptors,
never the plaintext+key pair a KPA requires.

## 10. `dji_verify` decompiled — the scramble-key path is boot/whitelist-only

Ghidra 12.2 headless decompiled `dji_verify` (114 functions; full dump at
`tools/ghidra/decompiled/dji_verify.c` + `.xrefs.txt`). (Note: the operand-reference
analyzer OOMs on this binary's white-box `.data`; run headless with
`GHIDRA_HEADLESS_MAXMEM=3G` and `-disable "Operand Reference Analyzer"`.)

**The decisive relevance result first:** `dji_verify -n <name>` is only ever invoked
with `normal` (the boot image) and `whitelist` — confirmed across every script in the
backup (`in_whitelist.sh`, `test_ota.sh`). Module `.pro.fw.sig` files **never pass
through `dji_verify`**; they are flashed over the DUML/CAN bus to the target MCUs,
which decrypt internally. So the scramble-key machinery below is a **boot/OTA-only**
path and cannot yield a module body key.

The scramble-key chain (`FUN_00010df0`, the `dji_image_decrypt_scram_key` wrapper):

```
+0x2c key-ID  (boot: "IAEK", the 2nd half of the "PRAKIAEK" tag at +0x28)
   └─ FUN_00011484: selects a HARDCODED key blob in dji_verify's .data,
      gated by system("cat /proc/cmdline | grep production")  → production vs
      user blob (this is the PRAKIAEK / PRAKPUEK split)
FUN_00012110: standard AES (key schedule FUN_00011e38, 128/192/256-bit) over the blob
FUN_000129c4: AES-CBC-decrypt the +0x30 field (normal.img: 9d7c5067ff8a4a9dae081eb47c49326d)
              with that key  →  the per-image SCRAMBLE KEY (16 B)
```

Two corrections to earlier notes:

1. The outer `+0x30` 16-byte field is **not** a bare key identifier — `+0x2c` is the
   identifier; `+0x30` is the **encrypted scramble key**, unwrapped by standard AES
   under a hardcoded production/user blob. (The earlier "swept +0x30 as a key, no hit"
   was correct that it isn't *itself* a key — it is ciphertext.)
2. The AES primitives here (`FUN_00012638` T-tables, `FUN_00011e38` key schedule) are
   **standard software AES, not the white-box**. The white-box (`WAES_encrypt_real`)
   is used for the signature/digest path, not the scramble unwrap.

**Net for the goal:** the scramble key is offline-derivable in principle (hardcoded
blob + container `+0x2c`/`+0x30`, no live OTP needed for the unwrap itself), but it
unlocks nothing new — the boot kernel is already recovered in plaintext from RAM
(`kernel_ram.bin`), and the boot *body* is separately white-box-encrypted (the
scramble layer is not the body cipher). And it has zero bearing on module firmware,
which never reaches `dji_verify`. The module body key stays MCU-side.

## 11. Scope correction: the SAAK ladder does not guard the app channel

The ladder in §7.2 is real and now fully derived — `tools/sdr_sec_ladder.py` reproduces the
on-device KDF oracle and the whole chain from the unit's actual SAAK
(`0727ee9f…` → `module_key = c340d3620adc887dd47c759c3ad371db`). But two captures of the
official app on UDP 10607 contain **zero** `0x3f/0x99` create and `0x3f/0x9a` decrypt
frames, and `/data/sdr_sec_record` stayed byte-identical to the file we provisioned
ourselves — the robot never wrote it.

So the ladder belongs to the SDR/air-link and module-firmware path, not to the mobile
app's DUML session. What gates UDP 10607 is the `sw_v2_proto` manage exchange: the robot
allocates peer session state only for a manage request and drops everything else in
silence. A third-party client that sends its own manage request is served plaintext DUML
v2 and live telemetry with no key material at all. See `14` §1.3 and
`tools/sw_v2_client.py`; that is the practical route to "talk to the robot".
