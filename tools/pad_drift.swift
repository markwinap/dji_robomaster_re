#!/usr/bin/env swift
/*
 * pad_drift.swift — measure gamepad stick drift at the OS level (macOS
 * GameController), no browser involved. Companion to the web controller's
 * in-page calibrator (robomaster_web packages/web/src/padcal.ts): this reads
 * the raw axes with the OS deadzone disabled, so a biased stick shows up even
 * when every browser would hide it.
 *
 *   swift pad_drift.swift [seconds]
 *
 * Leave the sticks untouched while it runs. A `mean` past ~0.05 or a `worst`
 * past 0.12 means the stick sends real drive input at rest — the portal's old
 * fixed 0.12 deadzone would not stop it, and a biased RY (turn axis) is a
 * robot that rotates with nobody touching it.
 */
import Foundation
import GameController

let seconds = CommandLine.arguments.count > 1 ? (Double(CommandLine.arguments[1]) ?? 5.0) : 5.0

GCController.startWirelessControllerDiscovery {}
let waitUntil = Date().addingTimeInterval(3)
while GCController.controllers().isEmpty && Date() < waitUntil { usleep(100_000) }

let pads = GCController.controllers()
if pads.isEmpty {
    print("no gamepad visible to GameController — plug it in, or press the wireless pairing button")
    exit(1)
}

for (i, pad) in pads.enumerated() {
    print("[\(i)] \(pad.vendorName ?? "?") \(pad.productName ?? "?")")
    guard let gp = pad.extendedGamepad else { print("    (not an extended gamepad)"); continue }
    // raw values: the OS thumbstick deadzone would hide exactly what we measure
    gp.leftThumbstick.deadzone = 0
    gp.rightThumbstick.deadzone = 0
    let axes: [(String, () -> Float)] = [
        ("LX", { gp.leftThumbstick.xAxis.value }),
        ("LY", { gp.leftThumbstick.yAxis.value }),
        ("RX", { gp.rightThumbstick.xAxis.value }),
        ("RY", { gp.rightThumbstick.yAxis.value }),   // the portal's turn axis
        ("L2", { gp.leftTrigger.value }),
        ("R2", { gp.rightTrigger.value }),
    ]
    var vals: [[Double]] = axes.map { _ in [] }
    let t0 = Date()
    while Date().timeIntervalSince(t0) < seconds {
        for (j, (_, get)) in axes.enumerated() { vals[j].append(Double(get())) }
        usleep(16_000)  // ~60 Hz
    }
    print("    \(vals[0].count) samples over \(seconds)s — sticks at rest")
    for (j, (name, _)) in axes.enumerated() {
        let v = vals[j]
        let mean = v.reduce(0, +) / Double(v.count)
        let sd = (v.reduce(0) { $0 + ($1 - mean) * ($1 - mean) } / Double(v.count)).squareRoot()
        let worst = v.map(abs).max() ?? 0
        let flag = (abs(mean) > 0.05 || worst > 0.12) ? "   <-- would drive the robot at rest" : ""
        print(String(format: "    %@  mean %+.3f  sd %.3f  worst %+.3f%@", name, mean, sd, worst, flag))
    }
}
