#!/usr/bin/env python3
"""cross_reference_commands.py — one unified command table from every source.

Sources, by what they actually prove:

  1. SDK (`dji_sdk_src/robomaster/duml_cmdset.py`, via sw_v2_client.load_cmd_names)
     GROUND TRUTH for (cmd_set, cmd_id) -> name.  29 cmdsets, 748 named pairs.
     The earlier version of this script re-parsed the file with prefix guessing
     and mis-filed every un-prefixed name (VBUS/HDVT/... all defaulted to RM);
     load_cmd_names does per-block attribution and is the same parser the wire
     tool uses, so labels cannot drift.

  2. Wire capture (`out/wire_inventory.json`, from captures/app_all.pcap via
     tools/pcap_cmds.py --dump).  What the official app ACTUALLY sent on UDP
     10607 — 35 distinct pairs, with direction, rates, payload lengths.

  3. Android native (`out/apk_re/app_commands.json`, libunitybridge.so arm64):
     `census` = all 1645 key-shaped pairs with site counts; `commands` = the
     112 attributed to dji::/UnityBridge:: classes and methods.

  4. Windows native (`out/winapp_native_commands.json`, unitybridge.dll x86-64):
     key-shaped mov immediates.  No symbol table and the .pdata section is
     obfuscated (random bytes; the DLL carries a custom encrypted .dji0
     section), so sites are counted but NOT attributed to functions.  Treat
     these as low-confidence corroboration only.

  5. Windows C# (`out/winapp_commands.json`, Assembly-CSharp.dll): 276
     DJIKeys.  IMPORTANT: these are NOT wire pairs — the key is
     (module << 24) | parameter-index, the MSDK characteristic-parameter
     namespace (e.g. DJIWiFiLinkSSID = 0x08000004).  The native RDK translates
     them to wire commands internally.  Kept in a separate section; they are
     the app's operation surface, not its wire traffic.

Output: out/unified_commands.json + a printed summary with the gaps
(wire pairs the SDK does not name, Android pairs with no SDK name, ...).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "tools"))
from sw_v2_client import load_cmd_names  # noqa: E402


def pair_key(cs: int, ci: int) -> str:
    return f"{cs:02x}/{ci:02x}"


def main() -> None:
    cmdsets, by_id = load_cmd_names()

    wire = json.loads((BASE / "out/wire_inventory.json").read_text())
    apk = json.loads((BASE / "out/apk_re/app_commands.json").read_text())
    win = json.loads((BASE / "out/winapp_commands.json").read_text())
    winnat = json.loads((BASE / "out/winapp_native_commands.json").read_text())

    unified: dict[str, dict] = {}

    def entry(cs: int, ci: int) -> dict:
        k = pair_key(cs, ci)
        if k not in unified:
            unified[k] = {
                "cmd_set": cs, "cmd_id": ci,
                "cmdset_name": cmdsets.get(cs),
                "sdk_name": by_id.get((cs, ci)),
                "wire": None, "android": None, "windows_native": None,
            }
        return unified[k]

    # 2. wire capture
    for rec in wire.values():
        e = entry(rec["cmdset"], rec["cmd"])
        e["wire"] = {
            "n": rec["n"],
            "app_to_robot": rec["app_to_robot"],
            "robot_to_app": rec["robot_to_app"],
            "cmd_name_from_tool": rec["cmd_name"],
            "arg_lens": rec["arg_lens"],
            "cmd_types": rec["cmd_types"],
        }

    # 3. android census + attributed commands
    for rec in apk["census"]:
        e = entry(rec["cmd_set"], rec["cmd_id"])
        e["android"] = {
            "census_sites_total": rec["sites_total"],
            "census_sites_dji_code": rec["sites_in_dji_code"],
            "sdk_name_in_apk_tool": rec.get("sdk_name"),
        }
    for rec in apk["commands"]:
        e = entry(rec["cmd_set"], rec["cmd_id"])
        a = e["android"] or {"census_sites_total": 0, "census_sites_dji_code": 0}
        a.update({
            "app_classes": rec["app_classes"],
            "app_methods": rec["app_methods"],
            "app_verbs": rec.get("app_verbs"),
            "name_match": rec.get("name_match"),
            "sdk_name_in_apk_tool": rec.get("sdk_name"),
        })
        e["android"] = a

    # 4. windows native (low confidence, unattributed)
    for rec in winnat["commands"]:
        e = entry(rec["cmd_set"], rec["cmd_id"])
        e["windows_native"] = {
            "attributed_sites": rec["attributed_sites"],
            "unattributed_sites": rec["unattributed_sites"],
            "functions": list(rec["attributed_fns"])[:3],
        }

    # ---- stats & gaps ----------------------------------------------------
    wire_pairs = {k for k, e in unified.items() if e["wire"]}
    android_pairs = {k for k, e in unified.items() if e["android"]}
    android_attr = {k for k, e in unified.items()
                    if e["android"] and e["android"].get("app_methods")}
    sdk_pairs = {k for k, e in unified.items() if e["sdk_name"]}
    winnat_pairs = {k for k, e in unified.items() if e["windows_native"]}

    wire_unnamed = sorted(k for k in wire_pairs if not unified[k]["sdk_name"])
    android_unnamed = sorted(
        k for k in android_pairs
        if not unified[k]["sdk_name"] and unified[k]["android"]["census_sites_dji_code"] > 0)
    wire_not_android = sorted(wire_pairs - android_pairs)
    android_not_wire = sorted(android_attr - wire_pairs)

    out = {
        "generated": "2026-12-09",
        "sources": {
            "sdk": {"path": "dji_sdk_src/robomaster/duml_cmdset.py",
                    "named_pairs": len(by_id), "cmdsets": len(cmdsets)},
            "wire": {"path": "out/wire_inventory.json",
                     "capture": "captures/app_all.pcap", "pairs": len(wire_pairs)},
            "android": {"path": "out/apk_re/app_commands.json",
                        "census_pairs": len(apk["census"]),
                        "attributed_commands": len(apk["commands"])},
            "windows_native": {"path": "out/winapp_native_commands.json",
                               "pairs": len(winnat_pairs),
                               "caveat": "no symbols, .pdata obfuscated — unattributed"},
            "windows_csharp": {"path": "out/winapp_commands.json",
                               "keys": len(win["commands"]),
                               "caveat": "parameter API namespace (module<<24|index), NOT wire pairs"},
        },
        "counts": {
            "unified_entries": len(unified),
            "sdk_named": len(sdk_pairs),
            "wire_seen": len(wire_pairs),
            "android_census": len(android_pairs),
            "android_attributed": len(android_attr),
            "windows_native": len(winnat_pairs),
            "in_wire_and_android_attributed": len(wire_pairs & android_attr),
        },
        "gaps": {
            "wire_pairs_sdk_unnamed": wire_unnamed,
            "android_dji_sites_sdk_unnamed": android_unnamed,
            "wire_pairs_absent_from_android_binary": wire_not_android,
            "android_attributed_not_seen_on_wire": android_not_wire,
        },
        "cmdsets": {str(k): v for k, v in sorted(cmdsets.items())},
        "unified_commands": dict(sorted(unified.items())),
        "windows_csharp_keys": {
            c["key_name"]: {"value": c["hex"], "category": c["category"],
                            "data_type": c["data_type"], "access_type": c["access_type"]}
            for c in win["commands"]},
    }
    dest = BASE / "out/unified_commands.json"
    dest.write_text(json.dumps(out, indent=1))

    c = out["counts"]
    print(f"unified entries: {c['unified_entries']}")
    print(f"  SDK-named:        {c['sdk_named']}")
    print(f"  wire-seen:        {c['wire_seen']}")
    print(f"  android census:   {c['android_census']}")
    print(f"  android attributed: {c['android_attributed']}")
    print(f"  windows native:   {c['windows_native']} (unattributed, low confidence)")
    print(f"  wire AND android-attributed: {c['in_wire_and_android_attributed']}")
    print(f"\nwire pairs the SDK does NOT name ({len(wire_unnamed)}):")
    for k in wire_unnamed:
        e = unified[k]
        print(f"  {k}  n={e['wire']['n']:<6d} lens={list(e['wire']['arg_lens'])}")
    print(f"\nandroid dji-code sites, SDK-unnamed ({len(android_unnamed)}):")
    for k in android_unnamed[:20]:
        e = unified[k]
        print(f"  {k}  sites={e['android']['census_sites_dji_code']}")
    print(f"\nandroid-attributed but not on the wire ({len(android_not_wire)}): "
          f"{', '.join(android_not_wire[:15])}{' ...' if len(android_not_wire) > 15 else ''}")
    print(f"\nwritten {dest}")


if __name__ == "__main__":
    main()