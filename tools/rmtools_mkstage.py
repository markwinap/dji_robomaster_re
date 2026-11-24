#!/usr/bin/env python3
"""Stage the Alpine armhf toolchain for the RoboMaster S1 and repoint PT_INTERP.

The S1 rootfs is a read-only initramfs, so /lib/ld-musl-armhf.so.1 cannot exist.
Every shipped ELF is rewritten in place to use a short interpreter path that does
exist on the device (/data/rmtools/ldm).
"""
import os, shutil, struct, sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "root")
DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage")
LOADER_NAME = "ld-musl-armhf.so.1"
NEW_INTERP = b"/data/rmtools/ldm"

EM_ARM = 40
PT_INTERP = 3


def patch_interp(path):
    with open(path, "r+b") as f:
        if f.read(4) != b"\x7fELF":
            return False
        f.seek(0)
        hdr = f.read(52)
        e_machine, = struct.unpack_from("<H", hdr, 18)
        if e_machine != EM_ARM:
            return False
        e_phoff, = struct.unpack_from("<I", hdr, 28)
        e_phentsize, e_phnum = struct.unpack_from("<HH", hdr, 42)
        for i in range(e_phnum):
            f.seek(e_phoff + i * e_phentsize)
            ph = f.read(e_phentsize)
            p_type, p_offset, p_vaddr, p_paddr, p_filesz = struct.unpack_from("<IIIII", ph, 0)
            if p_type != PT_INTERP:
                continue
            f.seek(p_offset)
            old = f.read(p_filesz)
            if not old.startswith(b"/lib/"):
                continue
            if len(NEW_INTERP) + 1 > p_filesz:
                raise SystemExit("%s: interp %r does not fit in %d bytes"
                                 % (path, NEW_INTERP, p_filesz))
            f.seek(p_offset)
            f.write(NEW_INTERP + b"\0" * (p_filesz - len(NEW_INTERP)))
            return True
    return False


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    os.makedirs(DST)

    # bin/ + libexec/git-core/ keep Alpine's relative layout (symlinks ../../bin/git)
    for sub in ("bin", "libexec/git-core"):
        src = os.path.join(SRC, "usr", sub)
        if not os.path.isdir(src):
            continue
        dst = os.path.join(DST, sub)
        os.makedirs(dst)
        for name in sorted(os.listdir(src)):
            if name.endswith("-ssl"):        # rsync-ssl needs a shell/python we lack
                continue
            s, d = os.path.join(src, name), os.path.join(dst, name)
            if os.path.isdir(s) and not os.path.islink(s):
                continue                     # mergetools/ etc. are shell scripts
            if os.path.islink(s):
                os.symlink(os.readlink(s), d)
            else:
                shutil.copy2(s, d)
                os.chmod(d, 0o755)

    # one flat lib/ dir: musl loader + every DT_NEEDED we ship
    libdst = os.path.join(DST, "lib")
    os.makedirs(libdst)
    for sub in ("lib", "usr/lib"):
        src = os.path.join(SRC, sub)
        if not os.path.isdir(src):
            continue
        for name in sorted(os.listdir(src)):
            if name.startswith("engines-") or name.endswith(".a"):
                continue
            s = os.path.join(src, name)
            d = os.path.join(libdst, name)
            if os.path.isdir(s) and not os.path.islink(s):
                continue
            if os.path.islink(s):
                if not os.path.exists(d):
                    os.symlink(os.readlink(s), d)
            elif not os.path.exists(d):
                shutil.copy2(s, d)
                os.chmod(d, 0o755)

    # the loader, at the exact path the patched binaries ask for
    loader = os.path.join(libdst, LOADER_NAME)
    shutil.copy2(loader, os.path.join(DST, "ldm"))
    os.chmod(os.path.join(DST, "ldm"), 0o755)

    n = 0
    for root, _dirs, files in os.walk(DST):
        for name in files:
            p = os.path.join(root, name)
            if os.path.islink(p):
                continue
            if patch_interp(p):
                n += 1
    print("staged %s: %d ELF binaries repointed to %s"
          % (DST, n, NEW_INTERP.decode()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
