"""Pure-Python MurmurHash3 (x86, 32-bit), compatible with ``mmh3.hash`` (signed result).

Used for the Shodan-style favicon hash: ``mmh3.hash(base64.encodebytes(favicon_bytes))``. The C
``mmh3`` package ships a native DLL, which Smart App Control blocks on the team laptop.
"""

from __future__ import annotations

import base64

_C1 = 0xCC9E2D51
_C2 = 0x1B873593
_MASK = 0xFFFFFFFF


def _rotl(x: int, r: int) -> int:
    return ((x << r) | (x >> (32 - r))) & _MASK


def murmur3_32(data: bytes | str, seed: int = 0, signed: bool = True) -> int:
    if isinstance(data, str):
        data = data.encode("utf-8")
    length = len(data)
    h = seed & _MASK
    rounded = length - (length % 4)
    for i in range(0, rounded, 4):
        k = int.from_bytes(data[i : i + 4], "little")
        k = (k * _C1) & _MASK
        k = _rotl(k, 15)
        k = (k * _C2) & _MASK
        h ^= k
        h = _rotl(h, 13)
        h = (h * 5 + 0xE6546B64) & _MASK
    tail = data[rounded:]
    k = 0
    if len(tail) >= 3:
        k ^= tail[2] << 16
    if len(tail) >= 2:
        k ^= tail[1] << 8
    if len(tail) >= 1:
        k ^= tail[0]
        k = (k * _C1) & _MASK
        k = _rotl(k, 15)
        k = (k * _C2) & _MASK
        h ^= k
    h ^= length
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & _MASK
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & _MASK
    h ^= h >> 16
    if signed and h & 0x80000000:
        return h - 0x100000000
    return h


def favicon_hash(content: bytes) -> int:
    """Shodan ``http.favicon.hash`` of the icon bytes (base64 with a newline every 76 characters)."""
    return murmur3_32(base64.encodebytes(content))
