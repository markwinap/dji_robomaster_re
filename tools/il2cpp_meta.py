#!/usr/bin/env python3
"""il2cpp_meta.py — read the names out of a Unity il2cpp `global-metadata.dat`.

The RoboMaster app is a Unity player: all its C# game code is compiled into
`libil2cpp.so`, which is stripped, but the *names* of every type, method, field,
property and every C# string literal live in
`assets/bin/Data/Managed/Metadata/global-metadata.dat`. So this file, not the
.so, is the app's C# API table of contents.

  il2cpp_meta.py <global-metadata.dat> stats              table sizes
  il2cpp_meta.py <global-metadata.dat> dump [--out DIR]   write metadata_*.txt
  il2cpp_meta.py <global-metadata.dat> find <pattern>     grep every name class
  il2cpp_meta.py <global-metadata.dat> literals <pattern> string literals only
  il2cpp_meta.py <global-metadata.dat> type <name>        one type's members
  il2cpp_meta.py <global-metadata.dat> consts [pattern]   const field values

Stdlib only. Tested on this APK's file: metadata version 24, header length 0x108
(which Il2CppInspector calls sub-version 24.2 — 24.0/24.1 have a 0x110 header).

THE FORMAT, as read off this file (little endian throughout):

  header: uint32 magic 0xFAB11BAF, uint32 version, then (offset,size) u32 pairs
  in a fixed order. The first table starts immediately after the header, so the
  header length IS `stringLiteralOffset` — that is how the pair count is derived
  instead of hard-coding it (0x108 -> 32 pairs for v24.2).

  `string` is NOT an index table: it is one NUL-terminated UTF-8 blob, and a
  StringIndex is a *byte offset into it*. (Verified: the typeDefinition for
  LANBroadcastService carries nameIndex 0xE74C7, and stringOffset+0xE74C7 is
  exactly that name.) `stringLiteralData` is the same idea for C# literals, but
  reached through the `stringLiteral` table of {uint32 length; uint32 dataIndex}
  records — there, `length` is a byte count (checked: dataIndex advances by it).

  Record sizes used here, each one confirmed against the file rather than
  assumed — the record's `token` field must be 0x<tab>000000|rid, which is what
  pins both the size and the token offset:

    typeDefinitions  92 B  token u32 @ +88  tab 0x02   (v24 layout)
    methods          32 B  token u32 @ +20  tab 0x06
    fields           12 B  token u32 @ +8   tab 0x04
    parameters       12 B  token u32 @ +4   tab 0x08
    properties       20 B  token u32 @ +16  tab 0x17
    events           24 B  token u32 @ +20  tab 0x14

  Field order inside those records is the upstream il2cpp v24 order. The
  typeDefinition count words are pinned the same way: the method window
  [methodStart, methodStart+method_count) has to agree with each method record's
  own `declaringType` for all 7819 types, and it does only for
  method_count = low u16 of word 17, property_count = high of 17, field_count =
  low of 18, event_count = high of 18, nested_type_count = low of 19,
  interfaces_count = high of 19, vtable_count = low of 20.

  `fieldDefaultValues` is 12-byte records {int32 fieldIndex; int32 typeIndex;
  int32 dataIndex}, sorted by dataIndex, and the values live in
  `fieldAndParameterDefaultValueData`. The middle word is a TypeIndex into a
  table this tool does not read (it is 166 for every int and 78 for every
  string), so the value's size comes from the gap to the next dataIndex. A
  string value is {uint32 length; utf8 bytes} at that offset.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import struct
import sys

MAGIC = 0xFAB11BAF

# (offset,size) pair order for metadata v24. Only the first 20 are named: each of
# those is either read by this tool (and so validated by the token rule below) or
# is identified by its size/shape. The rest are `tableNN` on purpose — this file
# gives no way to tell what they are, and a wrong name is worse than none.
V24_FIELDS = [
    "stringLiteral", "stringLiteralData", "string", "events", "properties",
    "methods", "parameterDefaultValues", "fieldDefaultValues",
    "fieldAndParameterDefaultValueData", "fieldMarshaledSizes", "parameters",
    "fields", "genericParameters", "genericParameterConstraints",
    "genericContainers", "nestedTypes", "interfaces", "vtableMethods",
    "interfaceOffsets", "typeDefinitions",
    "table20", "table21", "table22", "table23", "table24", "table25",
    "table26", "table27", "table28", "table29", "table30", "table31",
]

# name -> (record size, token field offset, expected metadata-table byte)
RECORDS = {
    "typeDefinitions": (92, 88, 0x02),
    "methods": (32, 20, 0x06),
    "fields": (12, 8, 0x04),
    "parameters": (12, 4, 0x08),
    "properties": (20, 16, 0x17),
    "events": (24, 20, 0x14),
}


class Metadata:
    def __init__(self, path: str):
        self.path = path
        self.d = open(path, "rb").read()
        magic, self.version = struct.unpack_from("<II", self.d, 0)
        if magic != MAGIC:
            raise SystemExit(f"{path}: bad magic {magic:#x}, expected {MAGIC:#x}")
        self.header_len = struct.unpack_from("<I", self.d, 8)[0]
        if self.header_len < 24 or self.header_len > 0x400 or self.header_len % 8:
            raise SystemExit(f"{path}: implausible header length {self.header_len}")
        names = V24_FIELDS if self.version == 24 else []
        self.tables: dict[str, tuple[int, int]] = {}
        for i in range((self.header_len - 8) // 8):
            off, size = struct.unpack_from("<II", self.d, 8 + i * 8)
            name = names[i] if i < len(names) else f"table{i}"
            self.tables[name] = (off, size)
        self._check_records()

    # ---- tables -----------------------------------------------------------
    def _check_records(self) -> None:
        """Verify each record size by its token rule; drop the ones that fail."""
        self.ok: dict[str, tuple[int, int, int]] = {}
        for name, (rsz, tokoff, tab) in RECORDS.items():
            off, size = self.tables.get(name, (0, 0))
            if not size or size % rsz:
                continue
            n = size // rsz
            probe = min(n, 500)
            good = sum(1 for i in range(probe)
                       if struct.unpack_from("<I", self.d, off + i * rsz + tokoff)[0]
                       >> 24 == tab)
            if good >= probe * 0.95:
                self.ok[name] = (off, n, rsz)

    def count(self, name: str) -> int:
        return self.ok.get(name, (0, 0, 0))[1]

    # ---- strings ----------------------------------------------------------
    def string(self, idx: int) -> str:
        """StringIndex -> name. idx is a byte offset into the `string` blob."""
        off, size = self.tables["string"]
        if idx < 0 or idx >= size:
            return ""
        end = self.d.index(b"\0", off + idx)
        return self.d[off + idx:end].decode("utf-8", "replace")

    def string_literals(self) -> list[str]:
        """Every C# string literal, in table order."""
        toff, tsize = self.tables["stringLiteral"]
        doff, dsize = self.tables["stringLiteralData"]
        blob = self.d[doff:doff + dsize]
        out = []
        for i in range(tsize // 8):
            length, data = struct.unpack_from("<II", self.d, toff + i * 8)
            out.append(blob[data:data + length].decode("utf-8", "replace"))
        return out

    # ---- records ----------------------------------------------------------
    def record(self, name: str, i: int) -> tuple[int, ...]:
        off, _n, rsz = self.ok[name]
        return struct.unpack_from(f"<{rsz // 4}I", self.d, off + i * rsz)

    def type_name(self, i: int) -> tuple[str, str]:
        r = self.record("typeDefinitions", i)
        return self.string(r[1]), self.string(r[0])       # (namespace, name)

    def full_name(self, i: int) -> str:
        ns, nm = self.type_name(i)
        return f"{ns}.{nm}" if ns else nm

    def _type_of(self, idx: int) -> str:
        return self.full_name(idx) if 0 <= idx < self.count("typeDefinitions") else ""

    def _counts(self, ti: int) -> dict[str, tuple[int, int]]:
        """(start, count) into each member table for one typeDefinition."""
        r = self.record("typeDefinitions", ti)
        w17, w18, w19, w20 = r[17:21]
        return {
            "field": (r[9], w18 & 0xFFFF),
            "method": (r[10], w17 & 0xFFFF),
            "event": (r[11], w18 >> 16),
            "property": (r[12], w17 >> 16),
            "nested": (r[13], w19 & 0xFFFF),
            "interface": (r[14], w19 >> 16),
            "vtable": (r[15], w20 & 0xFFFF),
        }

    def _members(self, kind: str, table: str) -> list[str]:
        out = []
        for ti in range(self.count("typeDefinitions")):
            start, cnt = self._counts(ti)[kind]
            for i in range(start, start + cnt):
                out.append(f"{self.full_name(ti)}::{self.string(self.record(table, i)[0])}")
        return out

    def types(self) -> list[str]:
        return [self.full_name(i) for i in range(self.count("typeDefinitions"))]

    def methods(self) -> list[str]:
        return self._members("method", "methods")

    def fields(self) -> list[str]:
        """`Il2CppFieldDefinition` carries no declaring type (name/type/token
        only), so ownership comes from the typeDefinition window."""
        return self._members("field", "fields")

    def properties(self) -> list[str]:
        return self._members("property", "properties")

    def events(self) -> list[str]:
        return self._members("event", "events")

    def find_types(self, needle: str) -> list[int]:
        rx = re.compile(needle, re.I)
        return [i for i in range(self.count("typeDefinitions")) if rx.search(self.full_name(i))]

    def const_fields(self) -> list[dict]:
        """`const`/`static readonly` compile-time values.

        `fieldDefaultValues` is 12-byte records {int32 fieldIndex; int32
        typeIndex; int32 dataIndex} — in v24 the middle word is a TypeIndex, not
        a type enum (it reads 166 for every int field here, so it is useless for
        sizing). The value size comes from the data blob instead: dataIndex
        values are laid out in increasing order, so a record's span is
        [dataIndex, next dataIndex).
        """
        off, size = self.tables["fieldDefaultValues"]
        blob_off, _bsz = self.tables["fieldAndParameterDefaultValueData"]
        recs = [struct.unpack_from("<III", self.d, off + i * 12)
                for i in range(size // 12)]
        # dataIndex values are laid out in increasing order, so a record's span
        # is [dataIndex, next dataIndex). Records are sorted by dataIndex (checked).
        order = sorted(set(r[2] for r in recs))
        rawspan = {v: (order[i + 1] - v if i + 1 < len(order) else 4)
                   for i, v in enumerate(order)}
        f2t = {}
        for ti in range(self.count("typeDefinitions")):
            start, cnt = self._counts(ti)["field"]
            for i in range(start, start + cnt):
                f2t[i] = ti
        out = []
        for fi, _ti, di in recs:
            if fi not in f2t:
                continue
            span = rawspan.get(di, 4)
            n = span if 0 < span <= 8 else 4
            raw = self.d[blob_off + di:blob_off + di + n]
            val: object = int.from_bytes(raw, "little", signed=False)
            # A string constant is stored as {uint32 length; utf8 bytes} and the
            # length is exact, which is checkable: the *next* record's dataIndex
            # has to land exactly 4+length bytes later. Without that equality the
            # check fires on every enum whose first word happens to look like a
            # length (e.g. ENCODE_START_OFFSET = 20).
            slen = struct.unpack_from("<I", self.d, blob_off + di)[0]
            if span == 4 + slen and 0 < slen <= 512:
                s = self.d[blob_off + di + 4:blob_off + di + 4 + slen]
                if s.isascii() and s.strip():
                    val, n = s.decode("utf-8"), span
            out.append({"type": self.full_name(f2t[fi]),
                        "field": self.string(self.record("fields", fi)[0]),
                        "bytes": n, "value": val, "raw": raw.hex()})
        return out

    def type_members(self, ti: int) -> dict[str, list[str]]:
        c = self._counts(ti)
        out: dict[str, list[str]] = {"type": [self.full_name(ti)], "token":
                                     [f"0x{self.record('typeDefinitions', ti)[22]:08x}"]}
        for kind, table in (("field", "fields"), ("method", "methods"),
                            ("property", "properties"), ("event", "events")):
            start, cnt = c[kind]
            out[kind] = [self.string(self.record(table, i)[0]) for i in range(start, start + cnt)]
        ntab, nsize = self.tables["nestedTypes"]
        start, cnt = c["nested"]
        out["nested"] = [self.full_name(struct.unpack_from("<I", self.d, ntab + 4 * i)[0])
                         for i in range(start, start + cnt) if 4 * i < nsize]
        return out


# ---- output ---------------------------------------------------------------
HOT = re.compile(r"(?i)(broadcast|duml|sw_v2|wifi|sdr|10607|40927|45678|56789|"
                 r"5678|192\.168|pair|robot|udp|port|ip)")


def dump(md: Metadata, outdir: str) -> None:
    os.makedirs(outdir, exist_ok=True)
    lits = md.string_literals()
    uniq = sorted(x for x in set(lits) if x)
    _write(os.path.join(outdir, "metadata_strings.txt"),
           [x for x in uniq if HOT.search(x)] + ["# ---- rest ----"] +
           [x for x in uniq if not HOT.search(x)])
    _write(os.path.join(outdir, "metadata_types.txt"), md.types())
    _write(os.path.join(outdir, "metadata_methods.txt"), md.methods())
    _write(os.path.join(outdir, "metadata_fields.txt"), md.fields())
    _write(os.path.join(outdir, "metadata_properties.txt"), md.properties())
    _write(os.path.join(outdir, "metadata_events.txt"), md.events())
    summary = {
        "file": md.path,
        "version": md.version,
        "header_len": md.header_len,
        "tables": {k: v[1] for k, v in sorted(md.tables.items())},
        "record_sizes": {k: v[2] for k, v in sorted(md.ok.items())},
        "counts": {
            "string_literals": len(lits),
            "unique_string_literals": len(uniq),
            "types": md.count("typeDefinitions"),
            "methods": md.count("methods"),
            "fields": md.count("fields"),
            "properties": md.count("properties"),
            "events": md.count("events"),
            "parameters": md.count("parameters"),
        },
    }
    with open(os.path.join(outdir, "metadata_summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
        f.write("\n")
    print(json.dumps(summary["counts"], indent=1))
    print("wrote metadata_{strings,types,methods,fields,properties,events}.txt "
          "+ metadata_summary.json")


def _write(path: str, lines: list[str]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"  {path}  {len(lines)} lines")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("meta")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("dump"); p.add_argument("--out", default="out/apk_re")
    p = sub.add_parser("find"); p.add_argument("pattern")
    p = sub.add_parser("stats")
    p = sub.add_parser("literals"); p.add_argument("pattern")
    p = sub.add_parser("type"); p.add_argument("name")
    p = sub.add_parser("consts"); p.add_argument("pattern", nargs="?", default="")
    a = ap.parse_args()

    md = Metadata(a.meta)
    if a.cmd == "stats":
        print(f"{a.meta}: magic ok, version {md.version}, header {md.header_len} bytes")
        for k, (off, size) in sorted(md.tables.items(), key=lambda kv: kv[1][0]):
            rec = RECORDS.get(k)
            n = md.count(k) if k in md.ok else size
            print(f"  {k:38s} off 0x{off:07x} size {size:8d} "
                  f"{('rec %d x %d' % (rec[0], n)) if rec else ''}")
        print("counts:", json.dumps({
            "string_literals": len(md.string_literals()),
            "types": md.count("typeDefinitions"),
            "methods": md.count("methods"),
            "fields": md.count("fields"),
            "properties": md.count("properties"),
            "events": md.count("events"),
        }))
    elif a.cmd == "dump":
        dump(md, a.out)
    elif a.cmd == "literals":
        rx = re.compile(a.pattern, re.I)
        for x in sorted(set(md.string_literals())):
            if rx.search(x):
                print(repr(x))
    elif a.cmd == "consts":
        rx = re.compile(a.pattern or r".", re.I)
        rows = [r for r in md.const_fields()
                if rx.search(r["type"] + "::" + r["field"])]
        for r in sorted(rows, key=lambda r: (r["type"], r["field"])):
            print(f"{r['type']}::{r['field']} = {r['value']} "
                  f"({r['bytes']}B {r['raw']})")
        print(f"{len(rows)} const fields")
    elif a.cmd == "type":
        hits = md.find_types(a.name)
        if not hits:
            raise SystemExit(f"no type matches {a.name!r}")
        for ti in hits[:20]:
            for kind, items in md.type_members(ti).items():
                print(f"{kind}: {len(items)}")
                for x in items:
                    print(f"  {x}")
            print()
    else:
        rx = re.compile(a.pattern, re.I)
        groups = {
            "literal": sorted(set(md.string_literals())),
            "type": md.types(),
            "method": md.methods(),
            "field": md.fields(),
            "property": md.properties(),
            "event": md.events(),
        }
        for kind, items in groups.items():
            hits = [x for x in items if rx.search(x)]
            if hits:
                print(f"== {kind}: {len(hits)}")
                for h in hits[:200]:
                    print(f"  {h}")


if __name__ == "__main__":
    main()
