"""Pandas helpers for server-side filtering, sorting and pagination of table views."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import pandas as pd

PRIORITY_RANK = {"Low": 0, "Medium": 1, "High": 2}
DATETIME_COLUMNS = {
    "created_at", "updated_at", "submitted_at", "status_updated_at", "timestamp", "discovered_at",
    "site_checked_at", "ai_assessed_at",
}
DATE_COLUMNS = {"discovery_date"}
NUMERIC_COLUMNS = {"ai_confidence"}


def filter_frame(
    frame: pd.DataFrame,
    equals_any: Mapping[str, Iterable[str] | None],
    search: str | None = None,
    search_columns: Iterable[str] = (),
) -> pd.DataFrame:
    """Keep rows where each column matches one of the given values, and the
    (case-insensitive, literal) search text appears in any ``search_columns``."""
    mask = pd.Series(True, index=frame.index)
    for column, values in equals_any.items():
        wanted = [str(v) for v in values or []]
        if wanted:
            mask &= frame[column].isin(wanted)
    needle = (search or "").strip().lower()
    if needle:
        hit = pd.Series(False, index=frame.index)
        for column in search_columns:
            hit |= frame[column].str.lower().str.contains(needle, regex=False)
        mask &= hit
    return frame[mask]


def sort_frame(frame: pd.DataFrame, column: str, order: str) -> pd.DataFrame:
    """Stable sort (ties keep file order); blank values always last."""
    if frame.empty:
        return frame
    values = frame[column]
    if column in DATETIME_COLUMNS:
        key = pd.to_datetime(values.where(values != ""), utc=True, errors="coerce", format="ISO8601")
    elif column in DATE_COLUMNS:
        key = pd.to_datetime(values.where(values != ""), errors="coerce", format="ISO8601")
    elif column in NUMERIC_COLUMNS:
        key = pd.to_numeric(values.where(values != ""), errors="coerce")
    elif column == "priority":
        key = values.map(PRIORITY_RANK)
    else:
        key = values.str.lower().where(values != "")
    order_index = key.sort_values(ascending=order == "asc", kind="stable", na_position="last").index
    return frame.loc[order_index]


def page_slice(frame: pd.DataFrame, page: int, page_size: int) -> pd.DataFrame:
    start = (page - 1) * page_size
    return frame.iloc[start : start + page_size]
