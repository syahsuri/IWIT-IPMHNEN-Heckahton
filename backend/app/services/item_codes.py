"""The official item_code catalog (handbook Lampiran A), loaded from docs/hackathon-303/item_codes.json.

That JSON is the single source of truth for codes, points, classes and scoring rules. Codes marked
``allowed: false`` (all ``DEEP_*``: unauthorized access) are never accepted anywhere in the app.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import PROJECT_DIR

CATALOG_FILE = PROJECT_DIR / "docs" / "hackathon-303" / "item_codes.json"
CATEGORY_CLAIMS = ("judol", "penipuan", "ilegal_lain", "tidak_yakin")


@dataclass(frozen=True, slots=True)
class ItemCode:
    code: str
    points: int
    cls: str  # AUTO | SEMI | JURI
    group: str
    basis: str
    allowed: bool
    milestone: bool = False
    needs_ref_id: bool = False


@lru_cache(maxsize=4)
def _load(path: Path = CATALOG_FILE) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def catalog() -> dict[str, ItemCode]:
    data = _load()
    return {
        item["code"]: ItemCode(
            code=item["code"], points=int(item["points"]), cls=item["class"], group=item["group"], basis=item["basis"],
            allowed=bool(item["allowed"]), milestone=bool(item.get("milestone")), needs_ref_id=bool(item.get("needs_ref_id")),
        )
        for item in data["items"]
    }


def scoring_rules() -> dict[str, Any]:
    return dict(_load()["scoring_rules"])


def get(code: str) -> ItemCode | None:
    return catalog().get(code)


def validate_code(code: str) -> str | None:
    """Error message for an unusable code, or None when it can be claimed."""
    item = get(code)
    if item is None:
        return f"Unknown item code '{code}': codes must be used exactly as in the handbook (Lampiran A)."
    if not item.allowed:
        return f"{code} is not supported: deep-access items are unauthorized access (UU ITE) and are never claimed by this team."
    return None


# IWIT categories -> handbook category_claim.
CATEGORY_MAP = {
    "Judi Online": "judol",
    "Phishing/Penipuan": "penipuan",
    "Investasi Bodong": "penipuan",
    "Pinjol Ilegal": "ilegal_lain",
    "Pornografi": "ilegal_lain",
}


def category_claim_for(category: str) -> str:
    return CATEGORY_MAP.get(category, "tidak_yakin")
