#!/usr/bin/env python3
"""Decrypt my own HN8010Ts-20 config export (hw_ctree.xml, user-key export, V5R022).

File layout observed on my unit (2026-12-02):
  outer header (0x148 = 328 bytes): magic 0x20211207, ver 2, type 1, 24-char salt,
      header len, payload len, HMAC(32) @0x40, iterations 10005 @0x60 — wraps the inner container.
  inner container @0x148 (public "version-2" Huawei backup format, as documented by
  github.com/back1ply/huawei-dn8245v-decrypt):
      [0:4] 02 00 00 00 | [4:8] crc | [8:12] N | [12:12+N] $2...$ block (base-93 "Mode 2")
      body = salt/IV(16) || AES-256-CBC ciphertext || HMAC-SHA256(32)
      key = SHA-256 iterated 8192x over (salt || 16*00 || fixed_str); IV = salt; gzip inside.
Usage: hwcfg_v2.py decrypt <export.bin> <out.xml>
"""
import gzip, hashlib, hmac, struct, sys, zlib
from Cryptodome.Cipher import AES

# Public Huawei "Mode 2" field-encryption key (from the documented format above).
MODE2_KEY = bytes.fromhex("6fc6e3436a53b6310dc09a475494ac774e7afb21b9e58fc8e58b5660e48e2498")
OUTER_MAGIC, INNER_OFF = 0x20211207, 0x148


def b93_vals(text):
    return [0x1E if ord(c) == 0x7E else ord(c) - 0x21 for c in text]


def b93_group(g):
    out = b""
    for i in range(4):
        v = sum(g[i * 5 + j] * 93 ** j for j in range(5))
        out += struct.pack("<I", v & 0xFFFFFFFF)
    return out


def mode2_decode(s):
    assert s.startswith("$2") and s.endswith("$")
    v = b93_vals(s[2:-1]); n = len(v) // 20
    assert len(v) % 20 == 0 and n >= 2
    iv = b93_group(v[(n - 1) * 20:])
    ct = b"".join(b93_group(v[i * 20:(i + 1) * 20]) for i in range(n - 1))
    d = AES.new(MODE2_KEY, AES.MODE_CBC, iv).decrypt(ct)
    return d.split(b"\0", 1)[0]


def derive(salt, fixed, iters=8192):
    km = salt + b"\0" * 16
    for _ in range(iters):
        km = hashlib.sha256(km + fixed).digest()
    return km


def decrypt(path_in, path_out):
    data = open(path_in, "rb").read()
    outer = struct.unpack("<I", data[:4])[0]
    inner = data[INNER_OFF:] if outer == OUTER_MAGIC else data
    magic, crc, n = struct.unpack("<3I", inner[:12])
    assert magic == 2, f"inner magic {magic}"
    fixed = mode2_decode(inner[12:12 + n].decode("latin1"))
    body = inner[12 + n:]
    salt, ct, sig = body[:16], body[16:-32], body[-32:]
    key = derive(salt, fixed)
    ok = hmac.compare_digest(hmac.new(key, ct, hashlib.sha256).digest(), sig)
    print("fixed_str:", fixed, "| HMAC", "OK" if ok else "MISMATCH", "| ct", len(ct))
    plain = AES.new(key, AES.MODE_CBC, salt).decrypt(ct)
    if plain[:2] == b"\x1f\x8b":
        z = zlib.decompressobj(wbits=31)  # single gzip member; ignore trailing AES padding
        xml = z.decompress(plain)
    else:
        xml = plain
    open(path_out, "wb").write(xml)
    print("wrote", len(xml), "bytes ->", path_out, "| starts:", xml[:60])
    return ok


CRC_T = []
for _i in range(256):
    _c = _i << 24
    for _ in range(8):
        _c = ((_c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if _c & 0x80000000 else (_c << 1) & 0xFFFFFFFF
    CRC_T.append(_c)


def chunked_crc(data, chunk=1024):
    """Huawei custom CRC-32 (augmented, MSB-first, 4 zero bytes flushed per 1 KiB chunk)."""
    crc = 0
    for i in range(0, len(data), chunk):
        for x in data[i:i + chunk]:
            crc = (((crc << 8) | x) ^ CRC_T[(crc >> 24) & 0xFF]) & 0xFFFFFFFF
        for _ in range(4):
            crc = ((crc << 8) ^ CRC_T[(crc >> 24) & 0xFF]) & 0xFFFFFFFF
    return crc


def build(orig_path, xml_path, out_path):
    """Re-encrypt an edited XML reusing the original export's outer header and $2 block.
    Updates: inner container (new IV, ciphertext, HMAC, custom CRC), outer payload length
    @0x38 and outer CRC32(inner) @0x140. Leaves 0x40 (32 B) and 0x144 (4 B) untouched —
    assumed to verify the user key/salt only (unconfirmed; device rejects the file otherwise)."""
    import os
    orig = open(orig_path, "rb").read()
    assert struct.unpack("<I", orig[:4])[0] == OUTER_MAGIC
    hdr = bytearray(orig[:INNER_OFF]); inner0 = orig[INNER_OFF:]
    n = struct.unpack("<I", inner0[8:12])[0]; block = inner0[12:12 + n]
    fixed = mode2_decode(block.decode("latin1"))
    xml = open(xml_path, "rb").read()
    gz = gzip.compress(xml, mtime=0)
    iv = bytearray(os.urandom(16)); iv[15] = (iv[15] & 0xF0) | (len(gz) & 0x0F); iv = bytes(iv)
    padded = gz + b"\0" * ((16 - len(gz) % 16) % 16)
    key = derive(iv, fixed)
    ct = AES.new(key, AES.MODE_CBC, iv).encrypt(padded)
    body = iv + ct + hmac.new(key, ct, hashlib.sha256).digest()
    inner = struct.pack("<3I", 2, chunked_crc(body), n) + block + body
    struct.pack_into("<I", hdr, 0x38, len(inner))
    struct.pack_into("<I", hdr, 0x140, zlib.crc32(inner) & 0xFFFFFFFF)
    open(out_path, "wb").write(bytes(hdr) + inner)
    print("built", out_path, len(hdr) + len(inner), "bytes; gz", len(gz), "inner", len(inner))


def verify_crc(path):
    data = open(path, "rb").read(); inner = data[INNER_OFF:]
    n = struct.unpack("<I", inner[8:12])[0]; body = inner[12 + n:]
    ok_in = chunked_crc(body) == struct.unpack("<I", inner[4:8])[0]
    ok_out = (zlib.crc32(inner) & 0xFFFFFFFF) == struct.unpack("<I", data[0x140:0x144])[0]
    ok_len = len(inner) == struct.unpack("<I", data[0x38:0x3C])[0]
    print("inner custom CRC", ok_in, "| outer CRC32(inner)", ok_out, "| outer len", ok_len)
    return ok_in and ok_out and ok_len


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "decrypt":
        sys.exit(0 if decrypt(sys.argv[2], sys.argv[3]) else 2)
    if len(sys.argv) == 5 and sys.argv[1] == "build":
        build(sys.argv[2], sys.argv[3], sys.argv[4]); sys.exit(0)
    if len(sys.argv) == 3 and sys.argv[1] == "verify":
        sys.exit(0 if verify_crc(sys.argv[2]) else 2)
    print(__doc__); sys.exit(1)
