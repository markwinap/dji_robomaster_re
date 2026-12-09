#!/usr/bin/env python3
"""extract_win_native_commands.py — wire-level commands from unitybridge.dll.

The C# `DJIKeys` enum (out/winapp_commands.json) is the app's *parameter API*
namespace — keys like 0x08000002 are NOT (cmd_set, cmd_id) pairs.  The wire
pairs live in the statically linked C++ RDK inside the native bridge DLL
(`RoboMaster_Data/Plugins/unitybridge.dll`, PE32+ x86-64, exports only
CreateUnityBridge/DestroyUnityBridge — no symbol table).

KEY RULE (same as the Android arm64 extraction, verified there):
  the SDK builds each command key as a u32 whose little-endian bytes are
  `01 <cmd_set> <cmd_id> <flag>` — value & 0xFF == 0x01,
  cmd_set = (v>>8)&0xFF, cmd_id = (v>>16)&0xFF, flag = (v>>24)&0xFF.
  Verified example from libunitybridge.so: 0x02010101 = pair 01/01.

ATTRIBUTION (the part the naive immediate scan gets wrong):
  `mov $1` alone is key-shaped (00/00 = PING) and there are thousands — bare
  constants drown the signal.  The DLL carries demangled C++ names
  ("dji::core::SessionMgr::SendData", "dji::sdk::Robomaster...") as .rdata
  strings, and the code references them with rip-relative `lea` (log/trace
  calls).  So:
    1. collect every `dji::`/`UnityBridge::`/`json_dto::` name string + its
       absolute address;
    2. find the `lea`s that reference them (objdump prints `# 0x<target>`);
       for strings only reachable through a .rdata pointer table, resolve one
       level of indirection the same way;
    3. each reference site is an anchor inside that named function;
    4. a key-shaped `mov $imm` within ±0x800 bytes of an anchor is attributed
       to that function name.  Unattributed hits are kept but flagged.

Usage: python3 tools/extract_win_native_commands.py [--dll PATH] [--out PATH]
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "tools"))
from sw_v2_client import load_cmd_names  # noqa: E402

DLL_DEFAULT = BASE / "out/winapp/app/RoboMaster_Data/Plugins/unitybridge.dll"

MOV_IMM = re.compile(r"\bmov[lq]?\s+\$0x([0-9a-fA-F]{1,8}),\s*%[a-z0-9]+")
ADDR_RE = re.compile(r"^\s*([0-9a-f]+):")
COMMENT_RE = re.compile(r"#\s*0x([0-9a-f]+)\s*$")
NAME_PREFIXES = (b"dji::", b"UnityBridge::", b"json_dto::")


def key_shape(v: int):
    """Return (cmd_set, cmd_id, flag) if v is a command key, else None."""
    if v == 0 or v == 0x01 or (v & 0xFF) != 0x01:
        return None
    return (v >> 8) & 0xFF, (v >> 16) & 0xFF, (v >> 24) & 0xFF


def parse_pe(path: Path):
    d = path.read_bytes()
    e_lfanew = struct.unpack_from("<I", d, 0x3C)[0]
    nsec = struct.unpack_from("<H", d, e_lfanew + 6)[0]
    szopt = struct.unpack_from("<H", d, e_lfanew + 20)[0]
    opt = e_lfanew + 24
    magic = struct.unpack_from("<H", d, opt)[0]
    image_base = (struct.unpack_from("<Q", d, opt + 0x18)[0] if magic == 0x20B
                  else struct.unpack_from("<I", d, opt + 0x1C)[0])
    secs = []
    so = opt + szopt
    for i in range(nsec):
        b = so + i * 40
        name = d[b:b + 8].rstrip(b"\0").decode()
        vs, va, rs, pr = struct.unpack_from("<IIII", d, b + 8)
        secs.append((name, va, vs, pr, rs))
    return d, secs, image_base


def off2rva(secs, off):
    for _name, va, _vs, pr, rs in secs:
        if pr <= off < pr + rs:
            return va + (off - pr)
    return None


def find_name_strings(d, secs, image_base):
    """Every NUL-terminated dji::/UnityBridge::/json_dto:: name -> absolute addr."""
    names = {}
    # scan the whole image for candidate strings; cheap enough (13 MB)
    for m in re.finditer(rb"(?:dji::|UnityBridge::|json_dto::)[\x20-\x7e]{4,300}\x00", d):
        s = m.group(0)[:-1]
        off = m.start()
        rva = off2rva(secs, off)
        if rva is None:
            continue
        names[s.decode()] = image_base + rva
    return names


def scan_disasm(dll: Path, name_addrs: set):
    """One pass: mov-immediates + lea/comment targets that hit name addresses."""
    proc = subprocess.Popen(
        ["objdump", "-d", "--no-show-raw-insn", str(dll)],
        stdout=subprocess.PIPE, text=True, errors="replace")
    imms = []          # (addr, value)
    anchors = []       # (addr, target_abs)  lea -> name string
    for line in proc.stdout:
        am = ADDR_RE.match(line)
        if not am:
            continue
        addr = int(am.group(1), 16)
        cm = COMMENT_RE.search(line)
        if cm and "lea" in line:
            tgt = int(cm.group(1), 16)
            if tgt in name_addrs:
                anchors.append((addr, tgt))
        mm = MOV_IMM.search(line)
        if mm:
            imms.append((addr, int(mm.group(1), 16)))
    proc.wait()
    return imms, anchors


def find_table_anchors(d, secs, image_base, names):
    """Strings referenced only through a .rdata pointer table: each 8-byte
    table entry pointing at a name string yields the table address as an
    anchor target (the code leas the table, not the string)."""
    tables = collections.defaultdict(list)   # table_absv -> [names]
    for name, absv in names.items():
        needle = struct.pack("<Q", absv)
        start = 0
        while True:
            off = d.find(needle, start)
            if off < 0:
                break
            start = off + 1
            rva = off2rva(secs, off)
            if rva is None:
                continue
            tables[image_base + rva].append(name)
    return tables


def parse_pdata(d, secs, image_base):
    """.pdata RUNTIME_FUNCTION table -> sorted [(begin_abs, end_abs)] per function."""
    for name, va, vs, pr, rs in secs:
        if name != ".pdata":
            continue
        funcs = []
        for off in range(pr, pr + rs - 11, 12):
            b, e, _u = struct.unpack_from("<III", d, off)
            if b == 0 and e == 0:
                continue
            funcs.append((image_base + b, image_base + e))
        funcs.sort()
        return funcs
    return []


def func_of(funcs, addrs, addr):
    """Index of the function containing addr, or None (funcs/addrs parallel)."""
    import bisect
    i = bisect.bisect_right(addrs, addr) - 1
    if i >= 0 and funcs[i][0] <= addr < funcs[i][1]:
        return i
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dll", default=str(DLL_DEFAULT))
    ap.add_argument("--out", default=str(BASE / "out/winapp_native_commands.json"))
    ap.add_argument("--window", type=int, default=0x800,
                    help="attribution window around an anchor, bytes")
    a = ap.parse_args()
    dll = Path(a.dll)

    cmdsets, by_id = load_cmd_names()
    valid_pairs = set(by_id)
    valid_sets = set(cmdsets)
    print(f"SDK table: {len(cmdsets)} cmdsets, {len(by_id)} named pairs")

    d, secs, image_base = parse_pe(dll)
    names = find_name_strings(d, secs, image_base)
    print(f"name strings: {len(names)}")
    tables = find_table_anchors(d, secs, image_base, names)
    print(f"pointer tables referencing names: {len(tables)}")

    targets = set(names.values()) | set(tables)
    print("streaming objdump ...")
    imms, anchors = scan_disasm(dll, targets)
    print(f"  mov-immediates: {len(imms)},  lea anchors: {len(anchors)}")

    addr2name = dict(names)
    for table_absv, nms in tables.items():
        addr2name[table_absv] = "+".join(sorted(nms)[:3]) + \
            (f" (+{len(nms)-3})" if len(nms) > 3 else "")

    # .pdata gives every function boundary in the DLL (x64 exception table).
    funcs = parse_pdata(d, secs, image_base)
    func_addrs = [f[0] for f in funcs]
    print(f"  .pdata functions: {len(funcs)}")

    # name each function that contains a lea anchor
    import bisect
    func_names = collections.defaultdict(set)
    for faddr, tabsv in anchors:
        nm = addr2name.get(tabsv)
        if nm is None:
            continue
        fi = func_of(funcs, func_addrs, faddr)
        if fi is not None:
            func_names[fi].add(nm)
    print(f"  named functions via anchors: {len(func_names)}")

    per_func = collections.defaultdict(lambda: collections.Counter())  # fi -> pair counts
    func_key_sites = collections.Counter()
    unattributed = collections.Counter()
    flagsets = collections.defaultdict(set)

    for addr, v in imms:
        ks = key_shape(v)
        if ks is None:
            continue
        cs, ci, flag = ks
        if cs not in valid_sets:
            continue
        pair = (cs, ci)
        flagsets[pair].add(flag)
        fi = func_of(funcs, func_addrs, addr)
        if fi is not None:
            per_func[fi][pair] += 1
            func_key_sites[fi] += 1
        else:
            unattributed[pair] += 1

    attributed = collections.defaultdict(lambda: {"sites": 0, "fns": collections.Counter()})
    for fi, pairs in per_func.items():
        nms = func_names.get(fi)
        for pair, n in pairs.items():
            if nms:
                for nm in nms:
                    attributed[pair]["sites"] += n
                    attributed[pair]["fns"][nm] += n
            else:
                attributed[pair]["fns"][f"<anon func {funcs[fi][0]:x}>"] += n
                attributed[pair]["sites"] += n

    commands = []
    for pair in sorted(set(attributed) | set(unattributed)):
        cs, ci = pair
        att = attributed.get(pair)
        un = unattributed.get(pair, 0)
        commands.append({
            "cmd_set": cs, "cmd_id": ci, "pair": f"{cs:02x}/{ci:02x}",
            "sdk_name": by_id.get(pair),
            "sdk_match": pair in valid_pairs,
            "attributed_sites": att["sites"] if att else 0,
            "attributed_fns": dict(att["fns"].most_common(6)) if att else {},
            "unattributed_sites": un,
            "flags": sorted(flagsets.get(pair, [])),
        })

    att_pairs = sum(1 for c in commands if c["attributed_sites"])
    out = {
        "generated_from": f"{dll.name} (PE32+ x86-64, Unity Mono plugin, "
                          f"statically linked C++ RDK)",
        "key_rule": "u32 LE bytes = 01 <cmd_set> <cmd_id> <flag>; value & 0xFF == 0x01",
        "method": "mov-immediate scan + lea-anchor attribution via the DLL's own "
                  "demangled C++ name strings (log/trace sites)",
        "counts": {
            "name_strings": len(names),
            "mov_immediates": len(imms),
            "direct_anchors": len(anchors),
            "pairs_total": len(commands),
            "pairs_attributed": att_pairs,
            "pairs_sdk_matched": sum(1 for c in commands if c["sdk_match"]),
        },
        "commands": commands,
    }
    Path(a.out).write_text(json.dumps(out, indent=1))
    print(f"written {a.out}")

    print(f"\npairs: {len(commands)} total, {att_pairs} attributed, "
          f"{sum(1 for c in commands if c['sdk_match'])} SDK-matched")

    print("\nfunctions carrying key-shaped immediates (top 15):")
    for fi, n in func_key_sites.most_common(15):
        nms = func_names.get(fi)
        label = "; ".join(sorted(nms)) if nms else f"<anon {funcs[fi][0]:x}>"
        pairs = ", ".join(f"{c:02x}/{i:02x}x{k}" for (c, i), k in
                          per_func[fi].most_common(5))
        print(f"  {label[:70]:70s} {n:>4d}  {pairs}")

    print("\nattributed pairs (top by sites):")
    rows = [c for c in commands if c["attributed_sites"]]
    rows.sort(key=lambda c: -c["attributed_sites"])
    for c in rows[:25]:
        fns = ", ".join(list(c["attributed_fns"])[:2])
        print(f"  {c['pair']} x{c['attributed_sites']:<4d} "
              f"{(c['sdk_name'] or '?'):<28s} [{fns[:60]}]")
    print("\nSDK-matched but unattributed (low confidence):")
    for c in commands:
        if c["sdk_match"] and not c["attributed_sites"]:
            print(f"  {c['pair']} x{c['unattributed_sites']:<4d} {c['sdk_name']}")


if __name__ == "__main__":
    main()