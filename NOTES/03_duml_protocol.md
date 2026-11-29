# DUML protocol — status snapshot

The protocol work is **finished and live-verified**; the authoritative write-up
is `README.md` → "DUML protocol (verified end-to-end)". This file only records
status and what is still open.

## Done (VERIFIED)

* Codec reimplemented standalone in `tools/duml_codec.py` — output is
  **byte-identical** to the stock SDK `pack()`.
* CRC8: poly `0x31` reflected (`0x8c`), init `0x77`, over bytes `0x00..0x02`.
* CRC16: poly `0x1021` reflected (`0x8408`), init `0x3692`, appended little-endian.
* Transport: abstract Unix **DGRAM** sockets `@/duss/mb/0xNNN`,
  `NNN = hex((host//100)*256 + host%100)`.
* Live round-trip from a raw socket bound to `@/duss/mb/0x906`:
  `GET_TANK_WORK_MODE` (cmdset `0x3f`, id `0x47`) → ACK from `0x900`
  (`550f04a209c90100c03f470011cc95`, data `[0x00, 0x11]`).
  `GET_SPEAKER_VOLUME` (`0x1c`) → `[0x00, 0x50]` (volume 80).
* Sender filtering characterised: only packids decoding to a known host ID are
  answered; unknown senders are silently dropped (no NACK). No auth on the bus.
* Ports **8905–8916 are per-process blackbox log output ports** declared in
  `dji.json` — *not* internal RPC and *not* DUML endpoints. Settled.

## Still open (optional)

1. **Actuation path.** `WHEEL_SPEED_SET` (`0x3f/0x20`) needs SDK mode
   (`RM_SDK_MODE_SET 0x3f/0xD1`). Never exercised end-to-end.
2. **Encrypted DUML payloads.** `cmd_type` bits 0–2 select an cipher id
   (0 none, 1 AES-128, 2 custom, 3 XOR, 4/5 DES, 6/7 AES-192/256). Only
   `enc=0` (`0x40`/`0xc0` flags) has been observed — and now *explained*: the
   official app does not encrypt on UDP 10607 either. The AES-128 path and its
   key are unexercised, but the *key-exchange* side is fully mapped and closed:
   `libdji_sdr_sec.so` (§7.1) + the `dji_hdvt_uav` handshake handlers (§7.2)
   give the SAAK-rooted session ladder and the duss msg ids (create `0x99`→`0x22`,
   decrypt `0x9a`→`0x23`), reimplemented offline in `tools/sdr_sec_ladder.py`
   (selftest passes vs the on-device KDF oracle, and the ladder is confirmed
   against the unit's real SAAK). **The ladder turns out not to guard the app
   channel at all** — see `14` §1.3: no `0x3f/0x99` exchange ever appears on
   10607 and every frame there is plaintext.
3. **Wireless DUML (hdvt).** ~~Not captured~~ — **resolved**: the mobile path is
   `sw_v2_proto` on UDP 10607, fully decoded from `libduml_frwk.so` and driven
   end-to-end by `tools/sw_v2_client.py` (manage handshake → plaintext DUML v2 →
   live telemetry). See `14` §1.3.
4. **Virtual bus telemetry schema.** ~~uuid → signal map not enumerated~~ —
   **resolved**: the 15-subject uuid table and all payload layouts are
   enumerated in `13_wire_driver_guide.md` and `14_raw_protocol_spec.md` §7.
5. The 3-bit index field means only host IDs `x00–x07` round-trip
   (908 silently becomes 900). Any future tooling must pick a free slot in
   `x00–x07`.

## On-device run recipe

```sh
adb push tools/duml_codec.py tools/duml_crc_tables.py /data/local/tmp/
adb shell 'export HOME=/data; /data/python_files/bin/python3.6m /data/local/tmp/duml_probe.py'
```

`HOME` must be set or `site.py` crashes on `getpwuid(0)`. The device shell is
minimal busybox — **no `head`/`sed`/`tail`**, so pipe device output through the
Mac.
