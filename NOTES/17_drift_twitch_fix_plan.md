# 17 — Chassis twitch / CCW creep under web control: diagnosis, tools, fix plan

Session 2026-11-30. Symptom: the S1 **rotates left (CCW) with no input** while
connected to the web controller (`~/repos/research/robomaster_web`), and has
occasionally shown a lurch–stop–lurch "twitch" instead. This note records the
diagnosis, the tools built to measure each candidate, and the fix plan. The
wire facts it leans on live in [`13_wire_driver_guide.md`](13_wire_driver_guide.md)
§5.1 and §10 rows 36/38; the protocol contract in
[`14_raw_protocol_spec.md`](14_raw_protocol_spec.md).

## 1. What the wire already establishes (VERIFIED, prior sessions)

1. **`attitude.yaw` is gyro-integrated with no zero-rate correction.** 70 s of
   silence: yaw fell 78.6° → 4.6° at a steady **−1.25°/s**; pitch/roll stable;
   no wheel rpm. No yaw-reset opcode exists anywhere in the frame table.
   (§10 row 36, VERIFIED)
2. **The FC latches `3f/21` forever.** Nothing on the robot times a speed out;
   a SIGKILLed driver left the wheels turning 13 s later. The driver owns the
   keepalive *and* the explicit zero. (§5.1, VERIFIED)
3. **`3f/21` z is deg/s, CCW-positive** (±600), and the chassis only accepts
   drive frames after `3f/19` work mode = 1 (receiver 306). The web controller
   arms that mode on connect and keeps it armed while idle. (§5.1, VERIFIED)
4. **A throttled client produces exactly the "twitch" waveform** — keepalive
   bursts vs the gateway's 500 ms staleness zero: three `z=60.0`, a zero, three
   more. Already fixed on both ends (`robomaster_web` `525e4cb`, `b139779`):
   hidden tabs stop driving, and a client that trips the failsafe 3× in 3 s is
   locked out of non-zero drive for 2 s. (§10 row 38, VERIFIED)

## 2. Diagnosis — two drifts, one per end of the wire

The symptom is *no commanded input, yet motion*. With row 38's lurch pattern
already fixed, two candidates remain, and they are separable:

**D1 — client drift (gamepad).** A stick at rest is not exactly zero. The
portal applied one hard-coded deadzone (0.12) to every pad; a worn stick biased
past it sends a small non-zero `z` at 20 Hz forever. The keepalive is healthy,
so no gateway failsafe ever fires — the robot just turns, smoothly, in whatever
direction the stick leans. **Status: plausible, unit-level; not yet measured on
the reported pad.**

**D2 — robot drift (FC heading loop vs its own gyro).** Once `3f/19`=1 and
`3f/21` are in play, the FC's velocity loop holds a yaw estimate that slides at
−1.25°/s on a *stationary* robot (row 36). If that loop holds yaw, a `z=0`
command means "hold the drifting estimate", and the only way the FC can do that
is to **physically rotate the chassis CCW** — chasing a heading that was never
lost. Sign matches the report (CCW/left). **Status: KILLED by probe run
2026-11-30 — see §6.**

The two are told apart by whether the wheels move while the yaw *reading* holds
steady (D2: reading steady, wheels busy) or the yaw reading keeps sliding at
the phase-A rate with idle wheels (D1 absent, D2 absent — look elsewhere).

## 3. Tools built (in `robomaster_web`, 2026-11-30)

| Tool | What it measures |
|---|---|
| `packages/gateway/tools/drift-probe.ts` (`npm run drift`) | Robot-side drift, four phases: **A quiet** — no command: fit `attitude.yaw` slope (deg/s), mean `imu.gyro_z` (rad/s → deg/s, the unit cross-check of §8.2), `esc` idle p95. **B zero-drive** — `3f/21 (0,0,0)` at 20 Hz in SDK work mode, the portal's exact idle state: if yaw holds while signed `esc` means show the CCW pattern (RF/LF/LR/RR = + − − +), **D2 is confirmed**. **C work-off** (`--work-mode-off`) — `3f/19`=0 then quiet: rotation gone here = the idle work-mode release is the workaround. **D spin** (`--spin`) — +30°/s burst, stop, watch 5 s for post-stop creep/oversight. Prints a verdict + suggested floors; `--out <file>` saves JSON. |
| `packages/web/src/padcal.ts` | Client-side pad calibration: sample the pad at rest 5 s, per-axis bias (mean) + noise (sd, worst excursion), derive deadzone = worst + 3σ (floor 0.12, cap 0.5), persist in `localStorage`. |
| portal **Gamepad panel** | Calibrate button + live raw-axis readout (at rest these must read 0.000), manual deadzone slider, per-axis offsets applied before the deadzone in `input.ts`. |
| portal **min turn floor** | `input.minWz` (default 2 deg/s) + `minXY` (0.02 m/s): the final summed vector below the floor is sent as exact zero — after *all* sources are summed, so keyboard+pad can't sneak a drift-sized vector through. |
| gateway `--drive-deadzone-xy <m/s>` / `--drive-deadzone-z <deg/s>` | Same floor on the gateway side, applied inside `RobotLink.drive()` before the wire — covers every client, not just the portal. Default 0 = off; the probe prints the numbers that justify turning it on (≥2 deg/s, twice measured gyro bias). Covered by an e2e test (sub-threshold → exact zeros, per-axis). |
| gateway `work_mode` WS command + `link.setWorkMode()` | Moves the chassis in/out of `3f/19` mode 1 — the only lever this protocol has over the FC's yaw loop (no gyro reset exists). Needed by probe phase C and by the idle-release fix. |

## 4. Fix plan

Order matters: measure before enabling floors, and confirm D2 before shipping
the work-mode release.

1. **Run the probe** (gateway stopped, robot on clear floor, sticks untouched):
   `npm run drift -- --serial auto --seconds 30 --work-mode-off`. Record phase A
   drift rate (expect ≈ −1.25°/s if row 36 reproduces on this unit) and the
   phase B/C verdict.
2. **Calibrate the pad** in the portal (Gamepad panel → calibrate, 5 s hands
   off). If the live readout shows a bias > ~0.05 at rest, D1 was real; the
   offsets + measured deadzone kill it at the source.
3. **Set the floors from the measurements**, not defaults: client `minWz` and
   gateway `--drive-deadzone-z` at ≈ 2× the measured gyro bias (never < 2
   deg/s — below that a command is indistinguishable from drift on the wire);
   `--drive-deadzone-xy` at ≈ 2× the `esc` idle p95 converted to m/s, or 0 if
   the client calibration is trusted.
4. **If phase B confirms D2** (yaw reading steady + signed wheel pattern while
   `z=0` is commanded): add an **idle work-mode release** — after N seconds of
   all-zero drive, the gateway sends `3f/19`=0 and drops back to 1 on the next
   non-zero command. Phase C is the acceptance test for exactly this. Cost:
   one extra `3f/19` round-trip before first motion (~100 ms); the latch rules
   (§5.1) mean the release itself must be followed by a zero speed *before*
   leaving mode 1, in case a speed is still latched.
   **→ Not needed: phase B killed D2 on 2026-11-30 (§6). Do not ship this.**
5. **If phase B shows no chase** (yaw keeps sliding, wheels idle): D2 is out —
   the robot is not fighting its own estimate — and the remaining fix is purely
   client-side (steps 2–3). Update this note and row 36's guidance: the drift
   stays a *measurement* hazard (never home on `attitude.yaw`), not an actuation
   hazard.
   **→ This is the branch that happened. Steps 2–3 are the fix; rows 39/40
   added to NOTES/13 §10 record the robot-side findings.**
6. **Re-run row 38's regression** (the lockout test already covers it) after
   any change, so the two fixes cannot trade twitch for lockout.

## 6. Hardware run, 2026-11-30 (VERIFIED) — D2 killed

USB CDC (`/dev/cu.usbmodem1305`), robot still on level ground, fw 00.06.0521.
Probe phases A/B/C, 20–30 s each, three runs. (First run exposed a 2× bug in
the probe's slope unwrap — fixed; the numbers below are the corrected fits.)

| Phase | `attitude.yaw` slope | pushed `imu.gyro_z` | `esc` |
|---|---|---|---|
| A quiet, work mode 1 | **−1.36°/s** | mean 0.02, sd 3.1 | idle (p95 8 rpm) |
| B `3f/21 (0,0,0)` @ 20 Hz, work mode 1 | **−1.37°/s** | mean 0.02, sd 2.9 | idle, no +−−+ pattern |
| C quiet, work mode 0 | **−0.00°/s** | mean **+1.35, sd 0.08** | idle |

Findings, in order of importance:

1. **The FC does not chase its drifting yaw estimate.** With `z=0` commanded at
   20 Hz in SDK work mode — the portal's exact idle state — the yaw *reading*
   slid at the phase-A rate and the wheels stayed idle. (One transient
   same-sign wheel capture appeared ~3 min after a heavy driving session that
   evening — §6b — but never recurred in any post-drive soak; the reported
   "rotation" itself turned out to be the drifting yaw *readout* on screen.)
2. **Row 36's drift is work-mode-specific** (new row 39 in NOTES/13 §10):
   −1.36°/s at `3f/19`=1, steady at `3f/19`=0. The integrator that drifts runs
   only in SDK mode.
3. **Pushed `imu.gyro_z` is a different signal per work mode** (new row 40):
   raw bias (+1.35°/s, sd 0.08) in fpv mode; a looped signal (mean ≈ 0,
   sd ≈ 3°/s) in SDK mode. The zero-rate bias must be measured in a work-off
   phase.
4. One anomaly, unexplained: the very first session after the robot sat idle
   showed the *work-off signature* (yaw steady, gyro showing the bias) even in
   work mode 1; every later phase/run showed the SDK signature. The estimator
   state appears to depend on session history. Not operationally relevant —
   wheels idle either way — but recorded so a future reader does not chase it.

Consequences for the fix: the client-side calibration + floors (§3) stay —
the floors are justified by the measured 1.35°/s gyro bias
(`--drive-deadzone-z 3`) — but §6b revives the robot-side branch: the idle
work-mode release is back on the table, pending the soak test.

## 6b. Live incident, same evening (VERIFIED) — the chase is real, and delayed

The user drove with the keyboard (portal, `z=±36`, `x/y` taps, PS5 pad gimbal
frames), pressed Stop, and ~3 min later reported "the robot is moving, wheels
are pulsating." Captured through the gateway WS while it happened:

- WS tap: **no client frames at all** since the last `stop` — the client was
  silent.
- `esc.rpm`: `[−17,−14,−7,−17]`, `[−18,−12,−19,−7]` — all four wheels the
  same sign, well past idle noise (p95 8): the chassis was rotating slowly,
  matching the original CCW complaint.
- A `3f/19` cycle (1→0→1, the probe's phase-C lever) **stopped it**: wheels
  back to idle noise, and the yaw estimate re-anchored — drift went from
  −1.19°/s to 0.00°/s.

Scripted reproduction the same night: `z=36` for 2 s (all four wheels −13 rpm,
yaw 34.3°/s — the drive path works), then silence. **No creep for 35 s**; the
drift resumed at −1.30°/s and the velocity estimate kept a −0.03 m/s phantom
bias. So the chase is not immediate — it appeared ~3 min after driving, by
which time the drifting estimate had accumulated ~250° of error. **INFERENCE**:
the FC's hold engages on accumulated estimate error, not on command state.

**The soak killed that inference too (VERIFIED).** Two WS watches, ~20 min of
telemetry (esc/attitude/velocity/gimbalPos at 10 Hz), including a drive-then-
idle cycle and the user's live "it's turning CCW at 5°/s" report:

- drive-then-idle watch: 4 drive bursts, then 4595 idle esc samples over
  465 s — **longest sustained same-sign wheel run: 1 sample** (noise);
- "it's turning now" watch: no commands at all, 2620 esc samples — **zero
  sustained same-sign runs**; velocity means |v| < 0.04 m/s;
- the only moving signal in every window: `attitude.yaw`, −1.28…−1.93°/s.

A real 5°/s mecanum turn (~2 rpm/wheel sustained, all four same sign) cannot
hide from four 10 Hz encoders. **The robot was physically still while the user
watched it "rotate"** — what moved was the portal's `attitude yaw` readout
(`main.ts:66` prints it as live heading). The ghost rotation is a display
artifact of row 36's drift, not actuation. The single real wheel-motion
capture above ([−17,−14,−7,−17]) was transient, cleared by the `3f/19` cycle,
and never recurred across the watches.

Final fix set: (a) portal must not present `attitude.yaw` as heading — show
change-since-reset, or label it relative; (b) command floors stand
(`--drive-deadzone-z 3`); (c) the idle work-mode release stays in the toolbox
unshipped — it is the proven remedy if the transient creep ever returns.

## 5. Open questions

- [x] Does the FC's velocity loop actually hold yaw in `3f/21` mode, or only
      x/y? **Answered 2026-11-30: only x/y — no yaw hold, no chase (§6).**
- [ ] Is the −1.35°/s bias temperature/uptime dependent? Probe with
      `--out drift-<cold|warm>.json` across a session.
- [ ] Does `3f/19`=0 while a non-zero speed is latched stop the wheels, or
      keep them running under the old latch? Test on the mock first
      (`mock-robot.ts` models work mode), then hardware.
- [x] `imu.gyro_z` unit: §8.2 says rad/s per the sim's code; the probe prints
      its mean next to the fitted yaw slope — agreement is the confirmation.
      **Confirmed rad/s (1.35°/s raw bias vs the same order of yaw slope), and
      the subject itself is mode-dependent — NOTES/13 row 40.**
- [ ] Which client is actually sending the rotation? Run the gateway with
      `RMW_TAP_WS=1` and watch for non-zero `drive`/`gimbal_speed` frames while
      the user believes no input is applied; then calibrate that pad in the
      portal's Gamepad panel.
