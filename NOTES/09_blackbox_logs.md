# Blackbox log subsystem — a **passive** DUML corpus (new lead)

Snapshot: 2026-11-23. Driven by two binaries recovered from the stock OTA and now in
`tools/sec/`: **`dji_mb_ctrl`** and **`dji_mb_parser`** (see `08_ota_0801.md` §2).

Why this matters: passive listening on the DUML sockets gave **0 frames** (the FC only
answers requests; telemetry pushes need `SET_PUSH_PARAM`, a state change we have not done).
But the robot has been **writing its own DUML/transport records to disk for years** — the
`blackbox` partition (1.8 GB, `by-name/blackbox`, mounted `/blackbox`) is a rolling log
corpus, and DJI ships the official analyzer for it. Reading it is read-only.

---

## 1. Configuration map (from `/system/etc/dji.json`, comments stripped)

Global (`blackbox`): `active=2`, `base_dir=/blackbox/misc`, `output_port=8919`,
`file_num_limit=100`, `file_max_size_m=2`, `space_limit_m=16`, `cache_size_m=1`, `demuxed=0`.

Global **channels** (id = blackbox channel index, not a DUML id):

| id | channel | active | file prefix | limits |
|---|---|---|---|---|
| 0 | `duss_file_id` | 0 | — | 10 × 2 MB |
| 1 | `duss_osal_info` | 0 | — | 10 × 2 MB |
| 3 | `duss_tm_msg` | 0 | — | 10 × 2 MB |
| 5 | `duss_data_info` | 0 | — | 10 × 2 MB |
| 7 | `gimbal` | **1** | `GIMBAL` | 20 × 30 MB / 100 MB |
| 2,4,6,8,9,11 | `armor3,armor4,armor5,armor6,armor1,armor2` | **1** | `ARMOR1..6` | 20 × 10 MB / 30 MB |
| 10 | `gamesystem` | **1** | `GAMESYSTEM` | 20 × 30 MB / 100 MB |
| 12 | `gun` | **1** | `GUN` | 20 × 10 MB / 100 MB |
| 13 | `vision` | **1** | `VISION` | 20 × 10 MB / 100 MB |
| 14 | `camera` | **1** | `CAMERA` | 20 × 10 MB / 50 MB |
| 15 | `scratch_sys` | **1** | `SCRATCH_SYS` | 20 × 10 MB / 100 MB |
| 16 | `scratch_script` | **1** | `SCRATCH_SCRIPT` | 20 × 10 MB / 100 MB |
| 17 | `chassis` | **1** | `CHASSIS` | 20 × 10 MB / 100 MB |
| 18 | `network` | **1** | `NETWORK` | 20 × 30 MB / 100 MB |
| 19 | `dji_system` | **1** | `SYSTEM` | 20 × 30 MB / 100 MB |
| 20 | `stick` | **1** | `STICK` | 20 × 10 MB / 200 MB |

Per-process (`process.<name>.blackbox`) — this is where the ports 8905…8919 come from, and
it **confirms and extends** the ports table in the README:

| process | `output_port` | `base_dir` | active | demuxed |
|---|---|---|---|---|
| `dji_monitor` | 8905 | `/blackbox/dji_monitor` | 3 | 1 |
| `dji_sys` | 8906 | `/blackbox/dji_system` | 3 | 1 |
| `dji_camera` | 8907 | `/blackbox/dji_camera` | 3 | 1 |
| `dji_vision` | 8909 | `/blackbox/dji_vision` | 3 | 1 |
| `dji_hdvt_uav` | 8910 | `/blackbox/dji_hdvt_uav` | 3 | 1 |
| **`dji_mb_ctrl`** | **8911** | **`/blackbox/dji_mb_ctrl`** | 3 | 1 |
| `dji_network` | 8912 | `/blackbox/dji_network` | 3 | 1 |
| `dji_sw_uav` | 8913 | `/blackbox/dji_sw_uav_monitor` | 3 | 1 |
| `sdrs` | 8914 | `/blackbox/sdrs` | 3 | 1 |
| `sdrs_log` | 8915 | `/blackbox/sdrs_log` | 3 | 1 |
| `dji_blackbox` | 8916 | `/blackbox` (prefix `FLY`) | 3 | 1 |
| `dji_perception` | 8925 | `/blackbox/dji_perception` | 3 | 1 |
| *(global misc)* | 8919 | `/blackbox/misc` | 2 | 0 |

**The one to read is `/blackbox/dji_mb_ctrl`** — `dji_mb_ctrl` is the DUML message-bus
controller, so its blackbox records are the bus's own transport/message log. `active=3`
(both file + port sinks) vs the global `active=2`.

Also relevant: `init.rc` gates the writer (`on property:dji.blackbox_service=1 → start
dji_blackbox`, service `/system/bin/dji_blackbox`), `start_dji_system.sh` sets that
property and bind-mounts `/blackbox/vision → /data/ftp/blackbox/vision`, and the partition
is 1.8 GB with a rolling `file_num_limit`/`space_limit_m` policy — so old records get
evicted, but the corpus still covers recent sessions.

---

## 2. `dji_mb_parser` — the official analyzer (9 572 B, `tools/sec/`)

Links `libduml_{util,hal,frwk,osal}.so`; uses only `open/read/close` (no decompression),
so the dump is a flat record stream. Full recovered CLI:

```
dji_mb_parser [-h] [-C channel_type] [-P protocol] [-D direction] [-R result]
              [-T target_id] [-S source_id] [-A attribute] [-M message_id]
              [-L message_length] [-d duration_ms] input_dump_log_file
getopt string: hC:P:D:R:T:S:A:M:L:d:
```

Recovered output vocabulary (`.rodata`) — this is effectively the **field enumeration of the
record format**, straight from DJI's own strings:

```
Channel Local / Channel IP / Channel WL / Channel UART / Channel I2C / Channel SPI
Channel CAM  / Channel ADB / Channel HPI / Channel USB / Channel IAP2      <- channel_type
Logic / NAL / Output / Input / Callback / Filtered / Forward               <- record kind
Protocol                                                                 <- protocol
Target: ID = 0x%X.%X        Source: ID = 0x%X.%X                          <- id . type
- Message: 0x%02X.%-2X                                                    <- cmdset . cmd
%s%s: (%d.%06dS -> %d.%06dS)                                             <- start/end µs stamps
%s  .%-10s: %8d msg, %4lldHz, data%10lldB, BW:%8lld bps                  <- per-host summary
info_list is not enough! %d / The direction larger than the MAX: %d > %d!
Out of sync, break! / Log massage wrong, stop processing. %d, %d, 0x%x, 0x%x, 0x%x
```

Reading of these strings (VERIFIED as strings, INFERENCE as semantics):

* **Channel taxonomy** — 11 named transports: Local (the `@/duss/mb/*` unix sockets),
  IP, WL (wireless link), UART (`/dev/ttyS3` = FC link), I2C, SPI, CAM, ADB, HPI, USB
  (`/dev/ttyGS0`), IAP2. Matches the observed wiring in `06_devices.md`.
* **DUML addressing is `id.type`** (`0x%X.%X`) — consistent with the module ids we use in
  the header receiver, split into a device id and a type/sub-index.
* **Message id is `cmdset.cmd`** (`0x%02X.%-2X`) — matches the header's two nibble/byte
  cmdset+cmd split and the SDK's `duml_cmdset.py` enumeration.
* Records carry **direction** (`Input`/`Output`/`Callback`/`Filtered`/`Forward`), a
  **result**, µs-resolution **start→end** timestamps, **attribute**, **message length** —
  i.e. a per-message log with round-trip timing. `NAL` is the video/encoder channel kind.
* `Out of sync, break!` ⇒ each record has a sync/marker the parser hunts for.

## 3. `dji_mb_ctrl` — the official DUML **sender** (on-device)

Links the same `libduml_*` stack and calls `duss_sketch_initialize`,
`duss_mb_create_route_table`, `duss_event_create_client`, `duss_event_start_client`,
`duss_event_send_sync`, `duss_mb_destroy_route_table`, `duss_log_gen_head`, `duss_log_print`.

```
dji_mb_ctrl [-h] [-i] [-b batchfile] [-J json_file] [-S service_in_json] [-w event_timeout]
            [-R role_in_service] [-g target_type] [-t target_idx] [-q seq_id]
            [-s cmd_set] [-c cmd_id] [-a attrib]
            [-0] [-1 u8] [-2 u16] [-3 u32] [-4 u32] [-5 u64] [-6 u64] [-7 u64] [-8 u64]
            [long_hex_data]
```

Traces: `Send message, from %04x, to %04x, msg_id: %08x, attrib: %08x, len: %d, data:`,
`Resp message, len = %d, data:`, `duss_event_send_sync() error: %d`,
`Choose CmdSet [99 to quit]:` / `Choose Cmd [99 to quit]:` (⇒ `-i` is an interactive menu),
`Create route table fail! %d`, plus `Create Dir %s` / `open %s fail` (it writes output).

Value: it is a **supported** way to issue DUML requests through the real stack — route table
and addressing handled by DJI's code, synchronous request/response with the reply printed.
That is strictly better than hand-rolled `sendto()` for probing odd `target_type`/`idx`
combinations, and `-b batchfile` makes scripted read-only sweeps possible.

**Policy:** still read-only commands only (`GET_DEVICE_VERSION` etc.). `-c/-s` can encode
*any* command, including writes — so this tool must be used with the same discipline as
`tools/duml_codec.py`: no actuator/ESC/LED/`SET_*` commands, and **ask before** any
`SET_PUSH_PARAM`/`START_PUSH_PARAM`.

---

## 4. Capture recipe (once the device is reachable again)

Everything below is **read-only**; nothing writes to the device. Wrapped in
**`tools/blackbox_pull.sh`** (transport comes from `tools/rmsh`):

```sh
adb kill-server; adb start-server; adb forward tcp:2222 tcp:22

tools/blackbox_pull.sh                 # ls -l /blackbox + per-dir sizes
tools/blackbox_pull.sh --pull blackbox_logs    # tar dji_mb_ctrl, dji_hdvt_uav,
                                               # misc, dji_system, dji_sw_uav_monitor
tools/blackbox_pull.sh --all blackbox_logs     # every subdirectory
tools/blackbox_pull.sh --parse /blackbox/dji_mb_ctrl/<file>   # DJI's parser, on-device
```

Manual equivalent (what the script runs):

```sh
ssh -p 2222 root@localhost 'ls -l /blackbox /blackbox/* 2>/dev/null'
ssh -p 2222 root@localhost '/system/xbin/busybox tar cf - -C /blackbox dji_mb_ctrl dji_hdvt_uav misc' \
  | tar xf - -C blackbox_logs/
ssh -p 2222 root@localhost '/system/bin/dji_mb_parser <file-on-device>'
```

`dji_mb_parser` needs `libduml_*.so`, so it must run **on the robot** against a path that
exists there (the parser takes only `open`/`read`/`close` — no decompression). If the
on-device run hits a loader problem, fall back to reading the record stream offline with our
own parser — §2 gives the field layout to implement.

Also worth one probe: `nc 192.168.239.1 8911` (the `dji_mb_ctrl` log port) — the README
already shows 8916 streams records immediately on connect, so the bus controller's port may
give a **live** DUML log stream with zero device-side state change.

## 5. Open questions

1. Are the file records plain or obfuscated? The 8916 TCP stream showed shifted/obfuscated
   ASCII, so the sinks may apply a transform; `dji.json` says `checksum: "no"` for the
   channels, which argues against per-record CRCs.
2. Do the blackbox records contain **full DUML payloads** (the `data:` bytes) or only
   headers/statistics? `dji_mb_parser`'s `-L message_length` + `BW bps` maths suggests at
   least lengths, and `-M/-A/-S/-T` filters imply full header fields per record.
3. Retention: with `file_num_limit`/`space_limit_m` rolling, how far back does
   `/blackbox/dji_mb_ctrl` reach on this unit?
4. `dji_mb_ctrl` as a *process* also owns a DUSS endpoint — its blackbox dir may contain
   the route table dump (`duss_mb_create_route_table`), which would give the authoritative
   id↔type map for every module.
