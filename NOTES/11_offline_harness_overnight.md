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
vaddr `0xb008` (file `0xa008`). Call as `e.base + 0x5e44`, table `e.base + 0xb008`.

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
