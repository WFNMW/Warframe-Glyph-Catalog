#!/usr/bin/env python3
"""Safely refresh Warframe glyph records from the public Warframe Wiki."""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "data" / "glyphs.json"
HISTORY_PATH = ROOT / "data" / "history.json"
PROMO_URL = "https://wiki.warframe.com/w/Promo_Codes"
GLYPH_URL = "https://wiki.warframe.com/w/Glyph"
API_URL = "https://wiki.warframe.com/api.php"
COMMUNITY_CODES = {
    "brazilcommunitydiscord", "germancommunitydiscord", "conclavediscord",
    "warframecommunitydiscord", "warframewiki", "warframerunway", "r/warframe",
}
CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{1,63}$")
ALLOWED_SOURCE_HOSTS = {"wiki.warframe.com", "warframe.com", "www.warframe.com", "forums.warframe.com"}


def fetch_page(title: str) -> str:
    params = urllib.parse.urlencode({
        "action": "parse", "page": title, "prop": "text", "format": "json",
        "formatversion": "2",
    })
    request = urllib.request.Request(
        f"{API_URL}?{params}",
        headers={"User-Agent": "WarframeGlyphCatalog/1.0 (GitHub Actions; public data refresh)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    parsed = payload.get("parse", {})
    if "text" not in parsed or not isinstance(parsed["text"], str):
        raise RuntimeError(f"Wiki did not return parsed HTML for {title}")
    return parsed["text"]


class WikiPageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.heading = ""
        self.heading_buffer: list[str] = []
        self.in_heading = False
        self.in_cell = False
        self.cell_buffer: list[str] = []
        self.cell_links: list[str] = []
        self.creator_links: list[str] = []
        self.cells: list[dict] = []
        self.rows: list[dict] = []
        self.current_row: list[dict] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag in {"h2", "h3", "h4"}:
            self.in_heading = True
            self.heading_buffer = []
        elif tag == "tr":
            self.current_row = []
        elif tag in {"td", "th"} and self.current_row is not None:
            self.in_cell = True
            self.cell_buffer = []
            self.cell_links = []
        elif tag == "a":
            href = attrs_dict.get("href")
            if href:
                full_url = urllib.parse.urljoin("https://wiki.warframe.com", href)
                if "creator glyph" in self.heading:
                    self.creator_links.append(full_url)
                if self.in_cell:
                    self.cell_links.append(full_url)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"h2", "h3", "h4"} and self.in_heading:
            self.heading = " ".join("".join(self.heading_buffer).split()).lower()
            self.in_heading = False
        elif tag in {"td", "th"} and self.in_cell:
            cell = {
                "text": " ".join("".join(self.cell_buffer).split()),
                "links": list(self.cell_links),
            }
            if self.current_row is not None:
                self.current_row.append(cell)
            self.in_cell = False
        elif tag == "tr" and self.current_row is not None:
            if self.current_row:
                self.rows.append({"section": self.heading, "cells": self.current_row})
            self.current_row = None

    def handle_data(self, data: str) -> None:
        if self.in_heading:
            self.heading_buffer.append(data)
        if self.in_cell:
            self.cell_buffer.append(data)


def code_from_link(url: str) -> str | None:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query)
    for key, values in query.items():
        if key.lower() == "code" and values:
            candidate = values[0].strip()
            if CODE_RE.fullmatch(candidate):
                return candidate
    return None


def code_from_cell(cell: dict) -> str | None:
    for link in cell["links"]:
        candidate = code_from_link(link)
        if candidate:
            return candidate
    text = html.unescape(cell["text"]).strip()
    # Prefer a whole-cell code; never guess from arbitrary prose.
    if CODE_RE.fullmatch(text):
        return text
    return None


def is_active_codes_section(section: str) -> bool:
    """Avoid treating 'inactive codes' as an active section."""
    normalized = " ".join(section.casefold().split())
    return "inactive codes" not in normalized and "active codes" in normalized


def is_time_limited_active_code(cells: list[dict]) -> bool:
    """A dated active promo is time-limited unless its end is explicitly indefinite."""
    if len(cells) <= 3:
        return False
    active_dates = cells[3].get("text", "").casefold()
    if "indefinite" in active_dates:
        return False
    return bool(re.search(r"\d{4}-\d{2}-\d{2}", active_dates))


def extract_expiry_date(cells: list[dict], *, inactive: bool = False) -> str | None:
    """Return a confirmed end date only when the source provides a date range.

    The Wiki column is named "Dates Active"; a single date can be a start date,
    even in its inactive table, and must not be mistaken for the expiration date.
    """
    if len(cells) <= 3:
        return None
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", cells[3].get("text", ""))
    return dates[-1] if len(dates) >= 2 else None


def parse_wiki_page(html_text: str) -> tuple[list[dict], list[str]]:
    parser = WikiPageParser()
    parser.feed(html_text)
    return parser.rows, parser.creator_links


def source_record(name: str, url: str) -> dict:
    return {"name": name, "url": url}


def main() -> None:
    today = dt.datetime.now(dt.timezone.utc).date()
    today_text = today.isoformat()
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    history = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    if catalog.get("schemaVersion") != 1 or not isinstance(catalog.get("records"), list):
        raise RuntimeError("Unsupported catalog schema; refusing to update.")
    records = catalog["records"]
    by_code = {item["code"].casefold(): item for item in records}
    if len(by_code) != len(records) or len(records) < 200:
        raise RuntimeError("Existing catalog failed safety checks; refusing to update.")

    promo_rows, _ = parse_wiki_page(fetch_page("Promo_Codes"))
    glyph_rows, creator_page_links = parse_wiki_page(fetch_page("Glyph"))
    if not promo_rows or not creator_page_links:
        raise RuntimeError(
            "One or more source pages returned no usable content "
            f"(promo_rows={len(promo_rows)}, creator_links={len(creator_page_links)})."
        )

    additions: list[str] = []
    expirations: list[str] = []
    verified_temp: set[str] = set()
    verified_creator: set[str] = set()

    for row in promo_rows:
        section = row["section"]
        cells = row["cells"]
        if len(cells) < 2:
            continue
        first = code_from_cell(cells[0])
        if not first:
            continue
        type_text = cells[1]["text"].casefold()
        if "glyph" not in type_text:
            continue
        folded = first.casefold()
        if is_active_codes_section(section):
            item = by_code.get(folded)
            source = source_record("Warframe Wiki — Promo Codes", PROMO_URL)
            time_limited = is_time_limited_active_code(cells)
            is_temporary = time_limited or (item is not None and item.get("category") == "temporary")

            if is_temporary:
                verified_temp.add(first)
                previous_status = item.get("status") if item else None
                expiry = extract_expiry_date(cells)
                effective_expiry = expiry or (item.get("expiresAt") if item else None)
                status = "expired" if effective_expiry and dt.date.fromisoformat(effective_expiry) < today else "active"
                if item is None:
                    item = {
                        "code": first, "category": "temporary", "status": status,
                        "expiresAt": effective_expiry, "sources": [], "firstSeenAt": today_text,
                        "lastVerifiedAt": today_text,
                    }
                    records.append(item)
                    by_code[folded] = item
                    additions.append(first)
                else:
                    item["category"] = "temporary"
                    item["status"] = status
                    item["expiresAt"] = effective_expiry
                    item["lastVerifiedAt"] = today_text
                if status == "expired" and previous_status != "expired":
                    expirations.append(first)
            else:
                # Undated or explicitly indefinite global codes are not put in the
                # limited-time section. Preserve an existing creator/community class.
                if item is None:
                    item = {
                        "code": first, "category": "unclassified", "status": "active",
                        "expiresAt": None, "sources": [], "firstSeenAt": today_text,
                        "lastVerifiedAt": today_text,
                    }
                    records.append(item)
                    by_code[folded] = item
                    additions.append(first)
                else:
                    if item.get("category") not in {"creator", "community"}:
                        item["category"] = "unclassified"
                    item["status"] = "active"
                    item["expiresAt"] = None
                    item["lastVerifiedAt"] = today_text

            if source not in item["sources"]:
                item["sources"].append(source)
        elif "inactive codes" in section:
            item = by_code.get(folded)
            if item is not None:
                was_expired = item.get("status") == "expired"
                item["category"] = "temporary"
                item["status"] = "expired"
                inactive_expiry = extract_expiry_date(cells, inactive=True)
                if inactive_expiry:
                    item["expiresAt"] = inactive_expiry
                item["lastVerifiedAt"] = today_text
                source = source_record("Warframe Wiki — Promo Codes", PROMO_URL)
                if source not in item["sources"]:
                    item["sources"].append(source)
                if not was_expired:
                    expirations.append(first)

    # Creator links are read only from the Creator Glyphs section.
    for row in glyph_rows:
        if "creator glyph" not in row["section"]:
            continue
        for cell in row["cells"]:
            candidates = [code_from_link(link) for link in cell["links"]]
            text_candidate = cell["text"].strip()
            if CODE_RE.fullmatch(text_candidate):
                candidates.append(text_candidate)
            for candidate in filter(None, candidates):
                verified_creator.add(candidate)

    for link in creator_page_links:
        candidate = code_from_link(link)
        if candidate:
            verified_creator.add(candidate)

    # A source-format change must not silently publish an empty/partial refresh.
    if not verified_temp or not verified_creator:
        raise RuntimeError(
            "Source extraction was incomplete "
            f"(temporary={len(verified_temp)}, creators={len(verified_creator)}); no files changed."
        )

    for code in sorted(verified_creator, key=str.casefold):
        folded = code.casefold()
        item = by_code.get(folded)
        if item is None:
            item = {
                "code": code, "category": "creator", "status": "unknown",
                "expiresAt": None, "sources": [], "firstSeenAt": today_text,
                "lastVerifiedAt": today_text,
            }
            records.append(item)
            by_code[folded] = item
            additions.append(code)
        elif item["category"] != "temporary" and folded not in COMMUNITY_CODES:
            item["category"] = "creator"
        item["lastVerifiedAt"] = today_text
        source = source_record("Warframe Wiki — Glyph / Creator Glyphs", GLYPH_URL)
        if source not in item["sources"]:
            item["sources"].append(source)

    # Existing community classifications are deliberately preserved.
    for item in records:
        if item["code"].casefold() in COMMUNITY_CODES:
            item["category"] = "community"

    if len({item["code"].casefold() for item in records}) != len(records):
        raise RuntimeError("Duplicate code detected after update; refusing to write.")

    catalog["records"] = sorted(records, key=lambda item: item["code"].casefold())
    catalog["lastCheckedAt"] = today_text
    catalog["generatedAt"] = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()

    event = {
        "type": "automatic-check",
        "date": today_text,
        "sources": [PROMO_URL, GLYPH_URL],
        "added": sorted(set(additions), key=str.casefold),
        "markedExpired": sorted(set(expirations), key=str.casefold),
        "totalRecords": len(records),
    }
    history.setdefault("events", []).insert(0, event)
    history["events"] = history["events"][:500]

    CATALOG_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    HISTORY_PATH.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(event, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Catalog update aborted: {exc}", file=sys.stderr)
        raise
