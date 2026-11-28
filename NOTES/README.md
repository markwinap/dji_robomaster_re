# Working notes

Scratch pad for the reverse-engineering session. These files are **snapshots of
working state**, not polished documentation — the polished reference lives in
[`../README.md`](../README.md).

| File | Contents |
|---|---|
| [`01_status.md`](01_status.md) | Where the session stands: what is verified, what is in progress, what is blocked |
| [`02_module_firmware.md`](02_module_firmware.md) | `*.pro.fw.sig` container + inner header layout, per-image table, encryption evidence |
| [`03_duml_protocol.md`](03_duml_protocol.md) | DUML v1 frame format, CRCs, socket endpoints, verification status |
| [`04_next_steps.md`](04_next_steps.md) | Prioritised plan for the remaining work |
| [`05_dead_ends.md`](05_dead_ends.md) | Hypotheses that were tested and **disproved** — read before re-trying anything |
| [`06_devices.md`](06_devices.md) | Connected devices: DUSS endpoints + owning daemons, module inventory with live firmware versions, SoC peripherals, bus wiring |
| [`07_cipher_mode.md`](07_cipher_mode.md) | Decisive test for the body cipher's mode of operation (ECB, not CBC-with-IV-reset) |
| [`08_ota_0801.md`](08_ota_0801.md) | `0801` = plaintext jar-signed OTA ZIP; `/system.md5` digest = CRC-32 (manifest fully reconciled) + coverage gap; `PRAKPUEK` vs `PRAKIAEK` key split; OTA signature chain; `efuse`/OTP tooling |
| [`09_blackbox_logs.md`](09_blackbox_logs.md) | The `blackbox` log subsystem as a **passive** DUML corpus: `dji.json` channel/port map, `dji_mb_parser` (official log analyzer, record-field vocabulary recovered from `.rodata`), `dji_mb_ctrl` (official DUML sender CLI), capture recipe |
| [`10_waes_whitebox.md`](10_waes_whitebox.md) | The body cipher is **white-box AES**: where the white-box lives in `libdji_sec.so`/`dji_verify`, the corrected (de-scrambled) ELF section table, the two extraction routes (Unicorn emulation vs affine-mask removal), the `waes_emu.py` blocker, and an honest effort/risk assessment |
| [`11_offline_harness_overnight.md`](11_offline_harness_overnight.md) | White-box emulation **now executes** (reloc/libc fixes, reusable `Waes()`); static proof that every S1 crypto path is **encryption-only** (no decrypt routine / no module body key S1-side); boot KPA is **compress-then-encrypt** with deflate as the compressor; the detached Docker overnight job and how to read its log; the overnight results (Route-A falsified, 16 KB-window deflate); `libdji_sdr_sec.so` decompiled as the SAAK-rooted **DUML session-key protocol** (not a body cipher); and the OTP-ladder key search (`key_search.py`) that falsifies the last offline route to the module body key; and the `wbits=14` WAES block test + boot-body block profile (max ×5 repeats) that closes the boot-body KPA as blocked by an unknown pre-compression plaintext, not the cipher; and the `dji_verify` decompile showing the scramble-key path is boot/whitelist-only (module firmware never reaches it) |
| [`12_sdk_api_map.md`](12_sdk_api_map.md) | The **Python SDK API surface mapped onto DUML commands**: the two SDK generations (deployed `rm_ctrl.py`/`rm_module.py`/`duml_cmdset.py` vs GitHub-master DDS `protocol.py`/`dds.py`), the session handshake that must precede actuation, the `0x48` virtual-bus subscribe/publish wire format with its uuid table, per-subsystem tables for chassis / gimbal / blaster / LEDs / camera-video-audio / vision / TOF / arm-gripper-servo / armor / serial, a generated **97-row opcode cross-reference** against `jeguzzi/robomaster_sim`, which sim commands are registered vs push-only vs absent, gen-A's second telemetry path (the 15 `async_req_register` push handlers, ten of them sim gaps), and the SDK/sim bugs found along the way (`0x33/0xb7` wrong cmdset, `set_servo_angle_task_stop` raising `KeyError`, dead `set_data_mode`, the sim's off-by-one `0x3f/0xf0` response) |
| [`13_wire_driver_guide.md`](13_wire_driver_guide.md) | **Operational**: how to drive the robot from a raw socket — the two transports (on-device `@/duss/mb/0x906` → `0x900` vs network UDP 30030/20020), frame anatomy with the live-verified hex, the byte-exact connect → vbus-node → heartbeat → SDK-mode handshake, movement in all three control modes with the sign/scale traps (double wheel negation, deg-not-rad yaw, affine speed caps), actions + progress pushes, LEDs/blaster/gimbal, `0x48/0x03` subscribe and `0x48/0x08` push decoding — uuid table, all 15 subject payload layouts, the one-subject-per-request trap and push cadence — video/audio endpoint behaviour, a 29-item gotcha checklist, and the verification status of every claim; backed by the runnable `tools/rm_move.py` and the byte-conformance test `tools/check_rm_payloads.py` (45/45 identical to DJI's own packers and unpackers) |
| [`14_raw_protocol_spec.md`](14_raw_protocol_spec.md) | **Language-neutral wire contract** for building an SDK on another platform: transports + port table, frame codec with CRC parameters, packid addressing, session state machine, a per-opcode request/response payload reference for every cmdset (`00` `02` `04` `0a` `24` `33` `3f` `48`) with units, ranges and enums — no SDK class names — all 15 telemetry subject structs, media stream contracts, response/error conventions, and a porting checklist |

Conventions used throughout:

* **VERIFIED** — reproduced by a command in this repo or by a tool under `tools/`.
* **INFERENCE** — strong statistical/structural evidence, no direct proof yet.
* **GUESS** — plausible, untested.
