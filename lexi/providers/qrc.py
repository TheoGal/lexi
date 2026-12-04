"""QQ Music QRC lyrics: Triple-DES (QQ's non-standard DES) + zlib, hex encoded.

Ported from the Navidrome lyrics plugin's qqmusic/qrc.rs (MIT).
"""

from __future__ import annotations

import re
import zlib

QRC_KEY = b"!@#)(*$%123ZXC!@!@#)(NHL"
ENCRYPT, DECRYPT = 1, 0
M32 = 0xFFFFFFFF

SBOX = [
    [14, 4, 13, 1, 2, 15, 11, 8, 3, 10, 6, 12, 5, 9, 0, 7,
     0, 15, 7, 4, 14, 2, 13, 1, 10, 6, 12, 11, 9, 5, 3, 8,
     4, 1, 14, 8, 13, 6, 2, 11, 15, 12, 9, 7, 3, 10, 5, 0,
     15, 12, 8, 2, 4, 9, 1, 7, 5, 11, 3, 14, 10, 0, 6, 13],
    [15, 1, 8, 14, 6, 11, 3, 4, 9, 7, 2, 13, 12, 0, 5, 10,
     3, 13, 4, 7, 15, 2, 8, 15, 12, 0, 1, 10, 6, 9, 11, 5,
     0, 14, 7, 11, 10, 4, 13, 1, 5, 8, 12, 6, 9, 3, 2, 15,
     13, 8, 10, 1, 3, 15, 4, 2, 11, 6, 7, 12, 0, 5, 14, 9],
    [10, 0, 9, 14, 6, 3, 15, 5, 1, 13, 12, 7, 11, 4, 2, 8,
     13, 7, 0, 9, 3, 4, 6, 10, 2, 8, 5, 14, 12, 11, 15, 1,
     13, 6, 4, 9, 8, 15, 3, 0, 11, 1, 2, 12, 5, 10, 14, 7,
     1, 10, 13, 0, 6, 9, 8, 7, 4, 15, 14, 3, 11, 5, 2, 12],
    [7, 13, 14, 3, 0, 6, 9, 10, 1, 2, 8, 5, 11, 12, 4, 15,
     13, 8, 11, 5, 6, 15, 0, 3, 4, 7, 2, 12, 1, 10, 14, 9,
     10, 6, 9, 0, 12, 11, 7, 13, 15, 1, 3, 14, 5, 2, 8, 4,
     3, 15, 0, 6, 10, 10, 13, 8, 9, 4, 5, 11, 12, 7, 2, 14],
    [2, 12, 4, 1, 7, 10, 11, 6, 8, 5, 3, 15, 13, 0, 14, 9,
     14, 11, 2, 12, 4, 7, 13, 1, 5, 0, 15, 10, 3, 9, 8, 6,
     4, 2, 1, 11, 10, 13, 7, 8, 15, 9, 12, 5, 6, 3, 0, 14,
     11, 8, 12, 7, 1, 14, 2, 13, 6, 15, 0, 9, 10, 4, 5, 3],
    [12, 1, 10, 15, 9, 2, 6, 8, 0, 13, 3, 4, 14, 7, 5, 11,
     10, 15, 4, 2, 7, 12, 9, 5, 6, 1, 13, 14, 0, 11, 3, 8,
     9, 14, 15, 5, 2, 8, 12, 3, 7, 0, 4, 10, 1, 13, 11, 6,
     4, 3, 2, 12, 9, 5, 15, 10, 11, 14, 1, 7, 6, 0, 8, 13],
    [4, 11, 2, 14, 15, 0, 8, 13, 3, 12, 9, 7, 5, 10, 6, 1,
     13, 0, 11, 7, 4, 9, 1, 10, 14, 3, 5, 12, 2, 15, 8, 6,
     1, 4, 11, 13, 12, 3, 7, 14, 10, 15, 6, 8, 0, 5, 9, 2,
     6, 11, 13, 8, 1, 4, 10, 7, 9, 5, 0, 15, 14, 2, 3, 12],
    [13, 2, 8, 4, 6, 15, 11, 1, 10, 9, 3, 14, 5, 0, 12, 7,
     1, 15, 13, 8, 10, 3, 7, 4, 12, 5, 6, 11, 0, 14, 9, 2,
     7, 11, 4, 1, 9, 12, 14, 2, 0, 6, 10, 13, 15, 3, 5, 8,
     2, 1, 14, 7, 4, 10, 8, 13, 15, 12, 9, 0, 3, 5, 6, 11],
]

KEY_PERM_C = [56, 48, 40, 32, 24, 16, 8, 0, 57, 49, 41, 33, 25, 17,
              9, 1, 58, 50, 42, 34, 26, 18, 10, 2, 59, 51, 43, 35]
KEY_PERM_D = [62, 54, 46, 38, 30, 22, 14, 6, 61, 53, 45, 37, 29, 21,
              13, 5, 60, 52, 44, 36, 28, 20, 12, 4, 27, 19, 11, 3]
KEY_COMPRESSION = [13, 16, 10, 23, 0, 4, 2, 27, 14, 5, 20, 9, 22, 18, 11, 3,
                   25, 7, 15, 6, 26, 19, 12, 1, 40, 51, 30, 36, 46, 54, 29, 39,
                   50, 44, 32, 47, 43, 48, 38, 55, 33, 52, 45, 41, 49, 35, 28, 31]
KEY_RND_SHIFT = [1, 1, 2, 2, 2, 2, 2, 2, 1, 2, 2, 2, 2, 2, 2, 1]

IP0 = [57, 49, 41, 33, 25, 17, 9, 1, 59, 51, 43, 35, 27, 19, 11, 3,
       61, 53, 45, 37, 29, 21, 13, 5, 63, 55, 47, 39, 31, 23, 15, 7]
IP1 = [56, 48, 40, 32, 24, 16, 8, 0, 58, 50, 42, 34, 26, 18, 10, 2,
       60, 52, 44, 36, 28, 20, 12, 4, 62, 54, 46, 38, 30, 22, 14, 6]
P_OUT = [15, 6, 19, 20, 28, 11, 27, 16, 0, 14, 22, 25, 4, 17, 30, 9,
         1, 7, 23, 13, 31, 26, 2, 8, 18, 12, 29, 5, 21, 10, 3, 24]


def _bitnum(a: bytes, b: int, c: int) -> int:
    return ((a[(b // 32) * 4 + 3 - (b % 32) // 8] >> (7 - b % 8)) & 1) << c


def _intr(a: int, b: int, c: int) -> int:
    return ((a >> (31 - b)) & 1) << c


def _intl(a: int, b: int, c: int) -> int:
    return (((a << b) & M32) & 0x80000000) >> c


def _sbox_bit(a: int) -> int:
    return (a & 32) | ((a & 31) >> 1) | ((a & 1) << 4)


def _initial_permutation(data: bytes) -> tuple[int, int]:
    s0 = 0
    s1 = 0
    for i in range(32):
        s0 |= _bitnum(data, IP0[i], 31 - i)
        s1 |= _bitnum(data, IP1[i], 31 - i)
    return s0, s1


def _inverse_permutation(s0: int, s1: int) -> bytes:
    d = bytearray(8)
    # byte index -> base bit; matches the d[3], d[2], d[1], d[0], d[7]... order of qrc.rs
    for idx, base in ((3, 7), (2, 6), (1, 5), (0, 4), (7, 3), (6, 2), (5, 1), (4, 0)):
        v = 0
        for k in range(4):
            v |= _intr(s1, base + 8 * k, 7 - 2 * k)
            v |= _intr(s0, base + 8 * k, 6 - 2 * k)
        d[idx] = v & 0xFF
    return bytes(d)


def _feistel(state: int, key: list[int]) -> int:
    t1 = (_intl(state, 31, 0) | ((state & 0xF0000000) >> 1) | _intl(state, 4, 5)
          | _intl(state, 3, 6) | ((state & 0x0F000000) >> 3) | _intl(state, 8, 11)
          | _intl(state, 7, 12) | ((state & 0x00F00000) >> 5) | _intl(state, 12, 17)
          | _intl(state, 11, 18) | ((state & 0x000F0000) >> 7) | _intl(state, 16, 23))
    t2 = (_intl(state, 15, 0) | (((state & 0x0000F000) << 15) & M32) | _intl(state, 20, 5)
          | _intl(state, 19, 6) | (((state & 0x00000F00) << 13) & M32) | _intl(state, 24, 11)
          | _intl(state, 23, 12) | (((state & 0x000000F0) << 11) & M32) | _intl(state, 28, 17)
          | _intl(state, 27, 18) | (((state & 0x0000000F) << 9) & M32) | _intl(state, 0, 23))
    lrg = [
        ((t1 >> 24) & 0xFF) ^ key[0], ((t1 >> 16) & 0xFF) ^ key[1], ((t1 >> 8) & 0xFF) ^ key[2],
        ((t2 >> 24) & 0xFF) ^ key[3], ((t2 >> 16) & 0xFF) ^ key[4], ((t2 >> 8) & 0xFF) ^ key[5],
    ]
    state = ((SBOX[0][_sbox_bit(lrg[0] >> 2)] << 28)
             | (SBOX[1][_sbox_bit(((lrg[0] & 0x03) << 4) | (lrg[1] >> 4))] << 24)
             | (SBOX[2][_sbox_bit(((lrg[1] & 0x0F) << 2) | (lrg[2] >> 6))] << 20)
             | (SBOX[3][_sbox_bit(lrg[2] & 0x3F)] << 16)
             | (SBOX[4][_sbox_bit(lrg[3] >> 2)] << 12)
             | (SBOX[5][_sbox_bit(((lrg[3] & 0x03) << 4) | (lrg[4] >> 4))] << 8)
             | (SBOX[6][_sbox_bit(((lrg[4] & 0x0F) << 2) | (lrg[5] >> 6))] << 4)
             | SBOX[7][_sbox_bit(lrg[5] & 0x3F)])
    out = 0
    for i, b in enumerate(P_OUT):
        out |= _intl(state, b, i)
    return out


def _crypt(data: bytes, schedule: list[list[int]]) -> bytes:
    s0, s1 = _initial_permutation(data)
    for rnd in schedule[:15]:
        prev = s1
        s1 = _feistel(s1, rnd) ^ s0
        s0 = prev
    s0 ^= _feistel(s1, schedule[15])
    return _inverse_permutation(s0, s1)


def _key_schedule(key: bytes, mode: int) -> list[list[int]]:
    schedule = [[0] * 6 for _ in range(16)]
    c = sum(_bitnum(key, KEY_PERM_C[i], 31 - i) for i in range(28))
    d = sum(_bitnum(key, KEY_PERM_D[i], 31 - i) for i in range(28))
    for i, shift in enumerate(KEY_RND_SHIFT):
        c = (((c << shift) & M32) | (c >> (28 - shift))) & 0xFFFFFFF0
        d = (((d << shift) & M32) | (d >> (28 - shift))) & 0xFFFFFFF0
        rnd = schedule[15 - i if mode == DECRYPT else i]
        for j in range(24):
            rnd[j // 8] |= _intr(c, KEY_COMPRESSION[j], 7 - (j % 8))
        for j in range(24, 48):
            rnd[j // 8] |= _intr(d, KEY_COMPRESSION[j] - 27, 7 - (j % 8))
    return schedule


def _triple_setup(key: bytes, mode: int):
    k0, k1, k2 = key[0:8], key[8:16], key[16:24]
    if mode == ENCRYPT:
        return [_key_schedule(k0, ENCRYPT), _key_schedule(k1, DECRYPT), _key_schedule(k2, ENCRYPT)]
    return [_key_schedule(k2, DECRYPT), _key_schedule(k1, ENCRYPT), _key_schedule(k0, DECRYPT)]


_DECRYPT_SCHEDULE = None


def decrypt(hex_text: str) -> str:
    global _DECRYPT_SCHEDULE
    try:
        data = bytes.fromhex(hex_text.strip())
    except ValueError as e:
        raise ValueError("qrc payload is not valid hex") from e
    if not data or len(data) % 8:
        raise ValueError("qrc payload length is not a multiple of 8")
    if _DECRYPT_SCHEDULE is None:
        _DECRYPT_SCHEDULE = _triple_setup(QRC_KEY, DECRYPT)
    out = bytearray()
    for i in range(0, len(data), 8):
        block = data[i:i + 8]
        for des in _DECRYPT_SCHEDULE:
            block = _crypt(block, des)
        out += block
    try:
        return zlib.decompress(bytes(out)).decode("utf-8")
    except (zlib.error, UnicodeDecodeError) as e:
        raise ValueError(f"qrc inflate failed: {e}") from e


def encrypt(plain: str) -> str:
    """Only used by the tests, to check that decrypt() reverses it."""
    data = zlib.compress(plain.encode("utf-8"))
    data += b"\0" * (-len(data) % 8)
    schedule = _triple_setup(QRC_KEY, ENCRYPT)
    out = bytearray()
    for i in range(0, len(data), 8):
        block = data[i:i + 8]
        for des in schedule:
            block = _crypt(block, des)
        out += block
    return out.hex().upper()


_LYRIC_CONTENT = re.compile(r'LyricContent="([\s\S]*?)"\s*/>')
_IS_QRC = re.compile(r"(?m)^\[\d+,\d+\]")


def extract_lyric_content(xml: str) -> str | None:
    m = _LYRIC_CONTENT.search(xml)
    if not m or not m.group(1).strip():
        return None
    import html
    return html.unescape(m.group(1))


def is_qrc(content: str) -> bool:
    return bool(_IS_QRC.search(content))
