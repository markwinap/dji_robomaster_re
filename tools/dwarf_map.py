#!/usr/bin/env python3.10
"""Parse a dwarfdump text dump and print a function map for one compile unit.

Usage: dwarf_map.py <dwarf.txt> <cu_name_substring>

For every DW_TAG_subprogram in the named compile unit that has a low_pc,
print: name  decl_line  low_pc  high_pc.  This reconstructs a subsystem's API
from DWARF without any ELF parsing.
"""
import re
import sys

def blocks(text):
    cur = []
    for ln in text.splitlines():
        if ln.strip() == "":
            if cur:
                yield cur
                cur = []
        else:
            cur.append(ln)
    if cur:
        yield cur

def attr(blk, name):
    for ln in blk:
        if re.search(r'DW_AT_%s\b' % name, ln):
            m = re.search(r'\((.*)\)\s*$', ln)
            return m.group(1) if m else ln
    return None

def main():
    path, cu = sys.argv[1], sys.argv[2]
    text = open(path, errors='replace').read()
    # find the compile-unit block whose name contains cu, then read until next CU
    lines = text.splitlines()
    # locate CU start line index
    start = None
    for i, ln in enumerate(lines):
        if 'DW_TAG_compile_unit' in ln:
            j = i
            while j < len(lines) and j < i + 6:
                if cu in lines[j]:
                    start = i
                    break
                j += 1
            if start is not None:
                break
    if start is None:
        print("CU not found:", cu)
        return
    # end = next compile unit
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if 'DW_TAG_compile_unit' in lines[j]:
            end = j
            break
    # reassemble blocks within [start,end)
    seg = "\n".join(lines[start:end])
    rows = []
    for blk in blocks(seg):
        if not any('DW_TAG_subprogram' in l for l in blk):
            continue
        name = attr(blk, 'name')
        low = attr(blk, 'low_pc')
        high = attr(blk, 'high_pc')
        line = attr(blk, 'decl_line')
        if low and name:
            rows.append((name, line, low, high))
    for name, line, low, high in rows:
        print("%-40s line=%-5s low=%s high=%s" % (name, line, low, high))

if __name__ == '__main__':
    main()
