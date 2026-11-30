"""Crash-safe file writes: write to a temp file in the same directory, fsync, then rename."""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

REPLACE_ATTEMPTS = 6
RETRY_DELAY_SECONDS = 0.05


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Atomically replace ``path`` with ``data``.

    Readers see either the complete old file or the complete new file, never a
    partial write. On Windows ``os.replace`` fails while another program (e.g.
    Excel) holds the target open, so the rename is retried with backoff before
    the ``PermissionError`` is propagated.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        _replace_with_retry(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    atomic_write_bytes(path, text.encode(encoding))


def _replace_with_retry(src: Path, dst: Path) -> None:
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(RETRY_DELAY_SECONDS * (2**attempt))
