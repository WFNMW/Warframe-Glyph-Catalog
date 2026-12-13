#!/usr/bin/env python3
"""Validate catalog JSON and static-site integration before publication."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
catalog = json.loads((ROOT / "data/glyphs.json").read_text(encoding="utf-8"))
history = json.loads((ROOT / "data/history.json").read_text(encoding="utf-8"))
assert catalog.get("schemaVersion") == 1
assert isinstance(catalog.get("records"), list)
records = catalog["records"]
codes = [item.get("code", "").strip() for item in records]
assert len(records) >= 200, f"Unexpectedly small catalog: {len(records)}"
assert all(codes), "Blank code found"
assert len({code.casefold() for code in codes}) == len(codes), "Duplicate code found"
allowed_categories = {"temporary", "creator", "community", "unclassified"}
allowed_statuses = {"unknown", "active", "expired"}
for item in records:
    assert item.get("category") in allowed_categories, f"Invalid category: {item}"
    assert item.get("status") in allowed_statuses, f"Invalid status: {item}"
    assert isinstance(item.get("sources"), list)
    if item.get("expiresAt") is not None:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", item["expiresAt"])
assert history.get("schemaVersion") == 1 and isinstance(history.get("events"), list)
for page in ("index.html", "Warframe Glyph Catalog.html"):
    text = (ROOT / page).read_text(encoding="utf-8")
    assert "data/glyphs.json" in text, f"{page} does not load the JSON catalog"
    assert "CATEGORY_LABELS" in text, f"{page} is missing category labels"
assert (ROOT / "data/glyphs.json").is_file()
print(f"Validated {len(records)} unique glyph codes.")
