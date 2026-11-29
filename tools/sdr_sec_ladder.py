#!/usr/bin/env python3
"""Compute the SAAK-rooted DUML session keys from a pulled `data/sdr_sec_record`.

**Scope note, corrected.** This ladder guards the **SDR air link and the module
path**, not the app's WiFi channel.  The DJI app never runs the `0x3f/0x99` session
handshake over UDP 10607 -- zero such frames in either capture, and the robot's
`/data/sdr_sec_record` stayed byte-identical to our own self-provisioned file
across live WiFi sessions.  A third party on UDP 10607 needs **no key at all** for
control, telemetry or the 720p H.264: see NOTES/14_raw_protocol_spec.md §1.3-§1.4.
What this ladder does buy is `module_key`, the long-lived secret behind the
air-link/module crypto.

The ladder was decompiled from `tools/sec/libdji_sdr_sec.so` (see
`tools/ghidra/decompiled/libdji_sdr_sec.so.c` and
`NOTES/11_offline_harness_overnight.md` §7.1).  This tool reproduces the offline
part of it exactly:

    UAEK        = derive_upek()                         # from OTP  (already dumped)
    SAAK        = param_get("SAAK", key=UAEK)           # 16 B  (already dumped, README §OTP ladder)
    secret_key  = derive_sym_key(SAAK, "secret code")   # 16 B  (FUN_00010afc)
    secret_pt   = keystream_xor(rec[8:28], secret_key, ctr=rec[4:8])   # 16 B  (FUN_000109d0)
    module_key  = derive_sym_key(SAAK, secret_pt[:16])  # 16 B  (FUN_00010f08 / dji_sdr_module_key_create)

`module_key` is the long-lived per-robot secret.  The *session* key that actually
encrypts DUML frames on 10607 is fresh per handshake (`srand48(time(0))`+`lrand48()`),
so it cannot be precomputed — but once a handshake blob is captured, `session_key`
is recovered from it with `module_key` (see `decrypt_session_record`).

The on-device file `data/sdr_sec_record` is 60 bytes (0x3c): the secret-code record
(28 B) followed by the last session record (32 B).  Both use the same reversible
XOR-keystream cipher and a crc32 (zlib) over the plaintext head.

The handshake is run by `dji_hdvt_uav` (the wireless DUML server; it is the only
binary that links `libdji_sdr_sec.so`), NOT the 13 KB `dji_sw_uav` the route table
credits with the 10607 socket.  From the `dji_hdvt_uav` decompile
(`tools/ghidra/decompiled/dji_hdvt_uav.c`, see NOTES/11 §7.2) the wire exchange on
the hdvt duss channel (0x56) is:
  * secret-code provisioning: 28 B (0x1c) record, wire msg 0x1d = ctrl(1)+record(28)
    (hdvt_secret_code_prepare / _install)
  * session-key create: duss req id 0x99 -> resp msg 0x22, 48 B = key(16)|record(32)
    (hdvt_session_key_create -> dji_sdr_session_key_create)
  * session-key decrypt: duss req id 0x9a (len>=0x21) -> resp msg 0x23, key(16)
    (hdvt_session_key_decrypt -> dji_sdr_session_key_decrypt)
The 32 B session record layout is confirmed = version(4)|counter(4)|ctr(4)|
enc_key(16)|enc_crc(4), keystream-encrypted under module_key with ctr — exactly what
`decrypt_session_record` below parses.

Primitives (all standard AES, NOT the white-box WAES):
  derive_sym_key(parent,label) = AES-128-CBC-Enc(key=parent, iv=0,
                               label[:ln] || (32-ln)*pad)[:16]      # ln=min(len,32)
  keystream_xor(d20, key, ctr) : ctr_blk = 0*12 || ctr(u32 LE);
                               ctr_blk[0]+=1 -> ks1=AES-ECB(key,ctr_blk); d[0:16]^=ks1
                               ctr_blk[0]+=1 -> ks2=AES-ECB(key,ctr_blk); d[16:20]^=ks2[0:4]

Run:
  python3 tools/sdr_sec_ladder.py --selftest
  python3 tools/sdr_sec_ladder.py --record /path/to/sdr_sec_record
  python3 tools/sdr_sec_ladder.py --record rec.bin --saak 0727ee9f...   # override SAAK
"""
import argparse
import os
import re
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from Crypto.Cipher import AES  # noqa: E402

OTP = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   '..', 'firmware_dump', 'ram_plaintext', 'otp_ram.bin')

SECRET_CODE_LABEL = b'secret code'   # FUN_00010afc, len 0xb (xrefs line 9)
REC_LEN = 28                         # secret-code record (0x1c)
SESS_LEN = 32                        # session record (0x20)
FILE_LEN = 60                        # on-disk data/sdr_sec_record (0x3c = 28 + 32)


# --------------------------------------------------------------------------- #
# primitives
# --------------------------------------------------------------------------- #
def derive_sym_key(parent, label, keylen=16):
    """Recovered DJI KDF: AES-128-CBC-Enc(key=parent, iv=0, PKCS7pad(label->32))[:keylen]."""
    if len(parent) != 16:
        raise ValueError('parent key must be 16 bytes, got %d' % len(parent))
    ln = min(len(label), 32)
    pad = 32 - ln
    pt = label[:ln] + bytes([pad]) * pad
    ct = AES.new(parent, AES.MODE_CBC, iv=b'\x00' * 16).encrypt(pt)
    return ct[:keylen]


def keystream_xor(data, key, counter):
    """FUN_000109d0: reversible XOR-keystream over a 20-byte region.

    ctr block = 12 zero bytes || counter (u32 LE); the first byte is bumped to 1
    for the first 16-byte keystream block and to 2 for the next 4 bytes.  The same
    call encrypts and decrypts (that is why session_key_create/decrypt share it).
    """
    if len(data) != 20:
        raise ValueError('keystream region must be 20 bytes, got %d' % len(data))
    base = bytearray(16)
    base[12:16] = struct.pack('<I', counter & 0xffffffff)
    ecb = AES.new(key, AES.MODE_ECB)
    out = bytearray(data)
    base[0] = (base[0] + 1) & 0xff
    ks = ecb.encrypt(bytes(base))
    for i in range(16):
        out[i] ^= ks[i]
    base[0] = (base[0] + 1) & 0xff
    ks = ecb.encrypt(bytes(base))
    for i in range(4):
        out[16 + i] ^= ks[i]
    return bytes(out)


# --------------------------------------------------------------------------- #
# record parsing
# --------------------------------------------------------------------------- #
def load_otp(path=OTP):
    """Decode the OTP TLV ladder (tag|ts|flags|len|value) from the System-RAM dump."""
    d = open(path, 'rb').read()
    keys, i = {}, 0
    while i < len(d) - 16:
        tag = d[i:i + 4]
        if re.fullmatch(rb'[A-Z]{4}', tag):
            ts, flags, ln = struct.unpack_from('<III', d, i + 4)
            if 0 < ln <= 512 and i + 16 + ln <= len(d):
                keys[tag.decode()] = d[i + 16:i + 16 + ln]
                i += 16 + ln
                continue
        i += 1
    return keys


def build_secret_record(secret_pt, counter, version=1, secret_key=None):
    """Inverse of decrypt_secret_record — used by --selftest to make a valid record."""
    if secret_key is None:
        raise ValueError('secret_key required to build a record')
    head = struct.pack('<II', version, counter) + secret_pt[:16]   # 24 B plaintext head
    crc = zlib.crc32(head) & 0xffffffff
    region = keystream_xor(secret_pt[:16] + struct.pack('<I', crc), secret_key, counter)
    return head[:8] + region                                       # 8 + 20 = 28 B


def decrypt_secret_record(rec, secret_key):
    """Parse + keystream-decrypt the 28-byte secret-code record.

    Returns dict(version, counter, secret_pt, crc_ok).  Raises on short input.
    """
    if len(rec) < REC_LEN:
        raise ValueError('secret record too short: %d bytes (need %d)' % (len(rec), REC_LEN))
    version, counter = struct.unpack_from('<II', rec, 0)
    region = keystream_xor(rec[8:28], secret_key, counter)          # 20 B -> secret(16)+crc(4)
    plain_head = rec[0:8] + region[:16]                             # 24 B
    crc_ok = (zlib.crc32(plain_head) & 0xffffffff) == struct.unpack_from('<I', region, 16)[0]
    return {'version': version, 'counter': counter, 'secret_pt': region[:16], 'crc_ok': crc_ok}


def decrypt_session_record(sess, module_key):
    """Parse + keystream-decrypt the 32-byte session record with module_key.

    Layout: u32 version | u32 counter | u32 ctr(rollback) | enc session_key(16) | enc crc(4).
    Returns dict(version, counter, ctr, session_key, crc_ok).
    """
    if len(sess) < SESS_LEN:
        raise ValueError('session record too short: %d bytes (need %d)' % (len(sess), SESS_LEN))
    version, counter, ctr = struct.unpack_from('<III', sess, 0)
    region = keystream_xor(sess[12:32], module_key, ctr)            # 20 B -> key(16)+crc(4)
    plain_head = sess[0:12] + region[:16]                           # 28 B
    crc_ok = (zlib.crc32(plain_head) & 0xffffffff) == struct.unpack_from('<I', region, 16)[0]
    return {'version': version, 'counter': counter, 'ctr': ctr,
            'session_key': region[:16], 'crc_ok': crc_ok}


# --------------------------------------------------------------------------- #
# top-level ladder
# --------------------------------------------------------------------------- #
def compute_module_key(saak, record):
    """Full offline ladder: SAAK + secret-code record -> module_key."""
    secret_key = derive_sym_key(saak, SECRET_CODE_LABEL)
    sec = decrypt_secret_record(record, secret_key)
    module_key = derive_sym_key(saak, sec['secret_pt'][:16])
    return secret_key, sec, module_key


def build_full_record(saak, secret_pt=None, counter=1, session_key=None, ctr=1):
    """Provision a fresh, valid 60-byte data/sdr_sec_record (the missing artifact).

    This is the offline twin of `hdvt_secret_code_install`/`dji_sdr_secret_code_save`:
    it mints a random 16-byte secret-code, wraps it under secret_key=derive_sym_key
    (SAAK,"secret code") into the 28-byte secret record, and appends a valid 32-byte
    session record under module_key.  The robot reads this file, verifies the crc, and
    derives the *same* module_key — giving a shared long-lived secret.  Returns
    (60-byte blob, secret_key, secret_pt, module_key).
    """
    if secret_pt is None:
        secret_pt = os.urandom(16)
    secret_key = derive_sym_key(saak, SECRET_CODE_LABEL)
    sec_rec = build_secret_record(secret_pt, counter, secret_key=secret_key)   # 28 B
    module_key = derive_sym_key(saak, secret_pt[:16])
    if session_key is None:
        session_key = os.urandom(16)
    head = struct.pack('<III', 1, counter + 1, ctr) + session_key
    crc = zlib.crc32(head) & 0xffffffff
    enc = keystream_xor(session_key + struct.pack('<I', crc), module_key, ctr)
    sess_rec = struct.pack('<III', 1, counter + 1, ctr) + enc                  # 32 B
    return sec_rec + sess_rec, secret_key, secret_pt, module_key


def selftest():
    """Round-trip the primitives on a synthetic record (no real device needed)."""
    print('selftest: proving the primitives round-trip (synthetic, no device)')
    saak = bytes(range(16))
    secret_key = derive_sym_key(saak, SECRET_CODE_LABEL)
    print('  SAAK        =', saak.hex())
    print('  secret_key  =', secret_key.hex())

    # KDF sanity vs the on-device-confirmed vector (README §dji_derivekey KDF).
    # The `-d <id>` form zero-pads the ID to 16 bytes *before* the KDF, so the
    # label is b'test'+0x00*12 (ln=16, pad=0x10) -> CBC input ID(16)||0x10*16.
    puek = bytes.fromhex('8120ca7f6cc9cb7f908a377ea0646c12')
    got = derive_sym_key(puek, b'test'.ljust(16, b'\x00')).hex()
    exp = '8830d3ba9a0c58ee788452baf294b853'
    print('  KDF(PUEK,"test"->16) =', got, '== on-device oracle', exp, '->', got == exp)

    secret_pt = bytes((i * 7 + 3) & 0xff for i in range(16))
    counter = 0x0000_1234
    rec = build_secret_record(secret_pt, counter, secret_key=secret_key)
    back = decrypt_secret_record(rec, secret_key)
    print('  built record   =', rec.hex())
    print('  recovered secret =', back['secret_pt'].hex(),
          'match', back['secret_pt'] == secret_pt, 'crc_ok', back['crc_ok'])

    module_key = derive_sym_key(saak, secret_pt[:16])
    print('  module_key     =', module_key.hex())

    # session round-trip: build a session record under module_key, decrypt it back
    sess_key = bytes((0xff - i) & 0xff for i in range(16))
    ctr = 0x0000_9999
    head = struct.pack('<III', 1, counter + 1, ctr) + sess_key
    crc = zlib.crc32(head) & 0xffffffff
    enc = keystream_xor(sess_key + struct.pack('<I', crc), module_key, ctr)
    sess = struct.pack('<III', 1, counter + 1, ctr) + enc
    sb = decrypt_session_record(sess, module_key)
    print('  session_key    =', sb['session_key'].hex(),
          'match', sb['session_key'] == sess_key, 'crc_ok', sb['crc_ok'])

    ok = (got == exp and back['secret_pt'] == secret_pt and back['crc_ok']
          and sb['session_key'] == sess_key and sb['crc_ok'])
    print('selftest:', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--record', help='path to a pulled data/sdr_sec_record (28 or 60 bytes)')
    ap.add_argument('--build', metavar='OUT', help='provision a fresh valid 60-byte record to OUT (the missing artifact)')
    ap.add_argument('--secret-pt', help='fixed 16-byte secret-code (32 hex) for --build; default random')
    ap.add_argument('--saak', help='override SAAK (32 hex chars); default reads the OTP dump')
    ap.add_argument('--otp', default=OTP, help='OTP RAM dump (default: firmware_dump/ram_plaintext/otp_ram.bin)')
    ap.add_argument('--session', help='optional 32-byte session blob to decrypt with module_key')
    ap.add_argument('--selftest', action='store_true', help='prove the primitives round-trip and exit')
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not (args.record or args.build):
        ap.error('need --record, --build OUT, or --selftest')

    # SAAK
    if args.saak:
        saak = bytes.fromhex(args.saak)
    else:
        otp = load_otp(args.otp)
        if 'SAAK' not in otp:
            print('SAAK not found in', args.otp, '- pass --saak <hex>')
            return 2
        saak = otp['SAAK']
    if len(saak) != 16:
        print('SAAK must be 16 bytes, got', len(saak))
        return 2

    # provisioning path: create the missing data/sdr_sec_record
    if args.build:
        spt = bytes.fromhex(args.secret_pt) if args.secret_pt else None
        if spt is not None and len(spt) != 16:
            print('--secret-pt must be 16 bytes (32 hex), got', len(spt))
            return 2
        blob, secret_key, secret_pt, module_key = build_full_record(saak, secret_pt=spt)
        with open(args.build, 'wb') as f:
            f.write(blob)
        print('SAAK        =', saak.hex())
        print('wrote', args.build, '(%d bytes)' % len(blob))
        print('secret_key  =', secret_key.hex())
        print('secret_pt   =', secret_pt.hex(), '(random - the shared secret-code)')
        print('module_key  =', module_key.hex())
        print('\npush to the robot:  adb push %s /data/sdr_sec_record' % args.build)
        print('the robot reads it, verifies the crc, and derives the same module_key.')
        return 0

    raw = open(args.record, 'rb').read()
    if len(raw) < REC_LEN:
        print('record file too short:', len(raw), 'bytes')
        return 2

    print('SAAK        =', saak.hex())
    secret_key, sec, module_key = compute_module_key(saak, raw[:REC_LEN])
    print('secret_key  =', secret_key.hex())
    print('  record version=%d counter=%d  crc_ok=%s' % (sec['version'], sec['counter'], sec['crc_ok']))
    print('  secret_pt   =', sec['secret_pt'].hex())
    print('module_key  =', module_key.hex())
    if not sec['crc_ok']:
        print('  !! crc mismatch - wrong SAAK, wrong record, or record layout drift')

    # inline session record (the file is 60 B = 28 + 32)
    if len(raw) >= FILE_LEN:
        sb = decrypt_session_record(raw[REC_LEN:FILE_LEN], module_key)
        print('inline session record: version=%d counter=%d ctr=%d crc_ok=%s'
              % (sb['version'], sb['counter'], sb['ctr'], sb['crc_ok']))
        print('  last session_key =', sb['session_key'].hex(),
              '(stale - a live handshake mints a fresh one)')

    if args.session:
        sess = open(args.session, 'rb').read()
        sb = decrypt_session_record(sess, module_key)
        print('session blob: version=%d counter=%d ctr=%d crc_ok=%s'
              % (sb['version'], sb['counter'], sb['ctr'], sb['crc_ok']))
        print('  session_key =', sb['session_key'].hex())

    print('\nnext: capture a live session blob on UDP 10607 (dji_hdvt_uav duss req 0x99,')
    print('resp msg 0x22 -> the 32 B record at blob[16:48]), then decrypt_session_record()')
    print('gives the frame key.  See NOTES/11 §7.2 for the dji_hdvt_uav handshake map.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
