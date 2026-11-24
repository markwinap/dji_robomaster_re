#!/usr/bin/env python3
"""Extract the stock Android OTA ZIP carried by the 141 MB `0801` module image.

`xw607_0801_v00.11.09.03_20200914.pro.fw.sig` (in the git-ignored
`module_firmware/ondevice_backup/`) is an `IM*H` container whose payload at 0x1e0 is a
*plaintext* jar-signed AOSP OTA ZIP - unlike the other module images it is not encrypted
(see NOTES/08_ota_0801.md).  The payload is byte-identical to `firmware_dump/ota.zip`
plus 5 zero pad bytes.

Usage:
  python3 tools/extract_0801.py                 # list entries + summary
  python3 tools/extract_0801.py --extract DIR   # write the whole tree under DIR
  python3 tools/extract_0801.py --dump NAME     # print one entry to stdout
  python3 tools/extract_0801.py --sig           # print container header fields
"""
import argparse
import io
import os
import struct
import sys
import zipfile

PAYLOAD_OFF = 0x1E0
DEFAULT_SRC = "module_firmware/ondevice_backup/" \
              "xw607_0801_v00.11.09.03_20200914.pro.fw.sig"


def load_payload(path):
    """(payload bytes, container bytes) for the 0801 OTA container."""
    data = open(path, "rb").read()
    if data[:4] != b"IM*H":
        raise SystemExit("%s: not an IM*H container" % path)
    return data[PAYLOAD_OFF:], data


def open_zip(payload):
    # The container pads the payload; zipfile scans back from the real EOCD, so the
    # trailing zero pad is harmless.
    return zipfile.ZipFile(io.BytesIO(payload))


def sig_fields(data):
    """The interesting outer-header fields (see NOTES/02_module_firmware.md)."""
    return {
        "magic": data[:4].decode("latin1"),
        "version": struct.unpack("<I", data[4:8])[0],
        "total_size": struct.unpack("<I", data[8:12])[0],
        "key_name@0x28": data[0x28:0x30].decode("latin1"),
        "blob@0x30": data[0x30:0x40].hex(),
        "id@0x40": data[0x40:0x60].split(b"\0")[0].decode("latin1"),
        "fw_version@0x64": ".".join(str(b) for b in reversed(data[0x64:0x68])),
        "payload@0x1e0": len(data) - PAYLOAD_OFF,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src", nargs="?", default=DEFAULT_SRC)
    ap.add_argument("--extract", metavar="DIR")
    ap.add_argument("--dump", metavar="NAME")
    ap.add_argument("--sig", action="store_true")
    args = ap.parse_args(argv)

    payload, data = load_payload(args.src)
    if args.sig:
        for k, v in sig_fields(data).items():
            print("%-18s %s" % (k, v))

    zf = open_zip(payload)
    infos = [i for i in zf.infolist() if not i.is_dir()]

    if args.dump:
        sys.stdout.buffer.write(zf.read(args.dump))
        return 0

    print("entries      : %d" % len(infos))
    print("uncompressed : %d" % sum(i.file_size for i in infos))
    print("compressed   : %d" % sum(i.compress_size for i in infos))
    print("crc test     : %s" % ("clean" if zf.testzip() is None else "FAILED"))
    top = {}
    for i in infos:
        key = i.filename.split("/")[0]
        top[key] = top.get(key, 0) + 1
    for k in sorted(top):
        print("  %-24s %d entries" % (k, top[k]))

    if args.extract:
        n = 0
        for i in infos:
            dst = os.path.join(args.extract, i.filename)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as fh:
                fh.write(zf.read(i.filename))
            n += 1
        print("extracted %d files -> %s" % (n, args.extract))
    return 0


if __name__ == "__main__":
    sys.exit(main())
