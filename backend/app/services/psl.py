"""Public Suffix List (offline snapshot) -> registrable domain (eTLD+1).

The snapshot ``app/data/public_suffix_list.dat`` comes from https://publicsuffix.org/list/ (MPL 2.0)
and includes the PRIVATE section, so ``something.pages.dev`` or ``x.blogspot.com`` stay separate
units (each is a different owner), while ``a.b.toko.co.id`` becomes ``toko.co.id``.

Refresh it with: ``curl -o backend/app/data/public_suffix_list.dat https://publicsuffix.org/list/public_suffix_list.dat``
(never during tests; the app works fully offline).
"""

from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path

PSL_FILE = Path(__file__).resolve().parent.parent / "data" / "public_suffix_list.dat"

_lock = threading.Lock()
_rules: tuple[frozenset[str], frozenset[str], frozenset[str]] | None = None


def _load() -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """``(normal, wildcard, exception)`` rules, all punycode/lower case. Empty sets if the file is missing."""
    global _rules
    with _lock:
        if _rules is not None:
            return _rules
        normal: set[str] = set()
        wildcard: set[str] = set()
        exception: set[str] = set()
        try:
            text = PSL_FILE.read_text(encoding="utf-8")
        except OSError:
            text = ""
        for raw in text.splitlines():
            line = raw.strip().split(" ", 1)[0]
            if not line or line.startswith("//"):
                continue
            rule = _to_ascii(line.lstrip("!*.").lower()) if line[0] in "!*" else _to_ascii(line.lower())
            if not rule:
                continue
            if line.startswith("!"):
                exception.add(rule)
            elif line.startswith("*."):
                wildcard.add(rule)
            else:
                normal.add(rule)
        _rules = (frozenset(normal), frozenset(wildcard), frozenset(exception))
        return _rules


def _to_ascii(name: str) -> str:
    try:
        return ".".join(label.encode("idna").decode("ascii") if not label.isascii() else label for label in name.split(".") if label)
    except UnicodeError:
        return ""


def available() -> bool:
    return bool(_load()[0])


@lru_cache(maxsize=20000)
def public_suffix(host: str) -> str:
    """The public suffix of ``host`` (e.g. ``co.id``, ``pages.dev``); unknown TLDs count as one label."""
    normal, wildcard, exception = _load()
    labels = host.lower().strip(".").split(".")
    for i in range(len(labels)):
        candidate = ".".join(labels[i:])
        if candidate in exception:  # "!www.ck": the suffix is one label shorter
            return ".".join(labels[i + 1 :])
        if candidate in normal:
            return candidate
        parent = ".".join(labels[i + 1 :])
        if i + 1 <= len(labels) - 1 and parent in wildcard:  # "*.ck" matches "x.ck"
            return candidate
    return labels[-1]


def registrable_domain(host: str) -> str:
    """eTLD+1 of ``host``: the public suffix plus one label (the host itself when it is a suffix)."""
    host = host.lower().strip(".")
    suffix = public_suffix(host)
    if host == suffix:
        return host
    labels = host[: -len(suffix) - 1].split(".")
    return f"{labels[-1]}.{suffix}"
