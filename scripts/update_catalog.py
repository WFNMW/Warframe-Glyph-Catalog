#!/usr/bin/env python3
"""Safely refresh Warframe glyph records from the public Warframe Wiki."""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import re
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "data" / "glyphs.json"
HISTORY_PATH = ROOT / "data" / "history.json"
PROMO_URL = "https://wiki.warframe.com/w/Promo_Codes"
GLYPH_URL = "https://wiki.warframe.com/w/Glyph"
API_URL = "https://wiki.warframe.com/api.php"
COMMUNITY_CODE_FALLBACKS = (
    "BrazilCommunityDiscord",
    "GermanCommunityDiscord",
    "ConclaveDiscord",
    "WarframeCommunityDiscord",
    "WarframeWiki",
    "WarframeRunway",
    "r/warframe",
)
COMMUNITY_CODES = {code.casefold() for code in COMMUNITY_CODE_FALLBACKS}
# Text fragments observed in the live Wiki HTML that are not promo codes.
# Community extraction intentionally does not infer codes from arbitrary page text.
COMMUNITY_NON_CODE_LABELS = {
    "edit", "market", "platinum", "100", "150", "20", "25", "30", "40",
    "50", "60", "70", "75", "90", "communities", "each.", "for",
    "ph_glyph", "the",
}
COMMUNITY_FALLBACK_SOURCE = {
    "name": "Warframe Forum — Glyph Codes",
    "url": "https://forums.warframe.com/topic/992008-free-promocodes-and-content-creator-glyphs/",
}
CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{1,63}$")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
PROMO_CODE_HOSTS = {"warframe.com", "www.warframe.com"}
ALLOWED_SOURCE_HOSTS = {
    "wiki.warframe.com", "warframe.com", "www.warframe.com", "forums.warframe.com"
}
RESERVED_CODE_TEXT = {
    "active", "code", "creator", "inactive", "n/a", "na", "none",
    "not available", "not applicable", "pending", "tbd", "unknown",
}
REQUIRED_PROMO_COLUMNS = {"code", "type", "dates active"}
MIN_CREATOR_COVERAGE = 0.80
MAX_NEW_CREATOR_RATIO = 0.25
MIN_NEW_CREATOR_ALLOWANCE = 25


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


def normalize_section(value: str) -> str:
    return " ".join(value.casefold().split())


def normalize_header(value: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.casefold()).split())


@dataclass
class ParsedWikiPage:
    rows: list[dict]
    creator_links: list[str]
    community_links: list[str]
    community_codes: list[str]
    headings: set[str]
    table_headers: dict[str, list[list[str]]]


class WikiPageParser(HTMLParser):
    """Extract table rows with their headers and links from the current section."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.heading = ""
        self.heading_buffer: list[str] = []
        self.heading_tag = "h2"
        self.heading_stack: list[tuple[int, str]] = []
        self.in_heading = False
        self.in_cell = False
        self.cell_buffer: list[str] = []
        self.cell_links: list[str] = []
        self.current_cell_tag = ""
        self.current_row: list[dict] | None = None
        self.current_row_is_header = True
        self.table_headers: list[str] = []
        self.rows: list[dict] = []
        self.creator_links: list[str] = []
        self.community_links: list[str] = []
        self.community_codes: list[str] = []
        self.headings: set[str] = set()
        self.table_headers_by_section: dict[str, list[list[str]]] = {}

    def in_creator_community_code_section(self) -> bool:
        """The promo-code list is the Community Glyphs subsection under Creator Glyphs.

        The separate top-level Community Glyphs section documents purchasable packs
        and contains unrelated edit, price, and navigation links.
        """
        return (
            bool(self.heading_stack)
            and self.heading_stack[-1][1] == "community glyphs"
            and any(
                level == 2 and title == "creator glyphs"
                for level, title in self.heading_stack[:-1]
            )
        )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag in {"h2", "h3", "h4"}:
            self.in_heading = True
            self.heading_tag = tag
            self.heading_buffer = []
        elif tag == "table":
            self.table_headers = []
        elif tag == "tr":
            self.current_row = []
            self.current_row_is_header = True
        elif tag in {"td", "th"} and self.current_row is not None:
            self.in_cell = True
            self.current_cell_tag = tag
            if tag != "th":
                self.current_row_is_header = False
            self.cell_buffer = []
            self.cell_links = []
        elif tag == "br" and self.in_cell:
            self.cell_buffer.append("\n")
        elif tag == "a":
            section_titles = [title for _, title in self.heading_stack]
            in_community_code_section = self.in_creator_community_code_section()
            href = attrs_dict.get("href")
            if href:
                full_url = urllib.parse.urljoin("https://wiki.warframe.com", href)
                if in_community_code_section:
                    community_code = code_from_link(full_url)
                    if community_code:
                        self.community_links.append(full_url)
                        self.community_codes.append(community_code)
                elif any("creator glyph" in title for title in section_titles):
                    self.creator_links.append(full_url)
                if self.in_cell:
                    self.cell_links.append(full_url)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"h2", "h3", "h4"} and self.in_heading:
            self.heading = normalize_section(" ".join("".join(self.heading_buffer).split()))
            level = int(self.heading_tag[1])
            while self.heading_stack and self.heading_stack[-1][0] >= level:
                self.heading_stack.pop()
            self.heading_stack.append((level, self.heading))
            self.headings.add(self.heading)
            self.in_heading = False
        elif tag == "a" and self.in_cell:
            self.cell_buffer.append(" ")
        elif tag in {"td", "th"} and self.in_cell:
            cell = {
                "text": " ".join("".join(self.cell_buffer).split()),
                "links": list(self.cell_links),
                "tag": self.current_cell_tag,
            }
            if self.current_row is not None:
                self.current_row.append(cell)
            self.in_cell = False
            self.current_cell_tag = ""
        elif tag == "tr" and self.current_row is not None:
            if self.current_row:
                if self.current_row_is_header and all(cell["tag"] == "th" for cell in self.current_row):
                    headers = [normalize_header(cell["text"]) for cell in self.current_row]
                    self.table_headers = headers
                    self.table_headers_by_section.setdefault(self.heading, []).append(headers)
                else:
                    self.rows.append({
                        "section": self.heading,
                        "headers": list(self.table_headers),
                        "cells": [
                            {"text": cell["text"], "links": cell["links"]}
                            for cell in self.current_row
                        ],
                    })
            self.current_row = None
            self.current_row_is_header = True

    def handle_data(self, data: str) -> None:
        if self.in_heading:
            self.heading_buffer.append(data)
        if self.in_cell:
            self.cell_buffer.append(data)


def parse_wiki_document(html_text: str) -> ParsedWikiPage:
    parser = WikiPageParser()
    parser.feed(html_text)
    parser.close()
    return ParsedWikiPage(
        rows=parser.rows,
        creator_links=parser.creator_links,
        community_links=parser.community_links,
        community_codes=parser.community_codes,
        headings=parser.headings,
        table_headers=parser.table_headers_by_section,
    )


def parse_wiki_page(html_text: str) -> tuple[list[dict], list[str]]:
    """Backward-compatible tuple wrapper used by existing lightweight checks."""
    page = parse_wiki_document(html_text)
    return page.rows, page.creator_links


def has_required_promo_columns(headers: list[str]) -> bool:
    return REQUIRED_PROMO_COLUMNS.issubset({normalize_header(value) for value in headers})


def validate_promo_structure(page: ParsedWikiPage) -> None:
    """Require both expected sections and their Code/Type/Dates Active table headers."""
    required_sections = {"active codes", "inactive codes"}
    missing_sections = required_sections - page.headings
    missing_tables = {
        section for section in required_sections
        if not any(has_required_promo_columns(headers) for headers in page.table_headers.get(section, []))
    }
    if missing_sections or missing_tables:
        raise RuntimeError(
            "Promo Codes page structure is incomplete "
            f"(missing_sections={sorted(missing_sections)}, "
            f"missing_table_headers={sorted(missing_tables)}); no files changed."
        )


def header_index(headers: list[str], name: str) -> int | None:
    aliases = {
        "code": {"code"},
        "type": {"type"},
        "dates active": {"dates active", "date active"},
        "context": {"context"},
        "rewards": {"reward", "rewards", "reward s"},
    }
    accepted = aliases.get(name, {name})
    for index, header in enumerate(headers):
        if normalize_header(header) in accepted:
            return index
    return None


def codes_from_cell(cell: dict, *, allow_plain_text: bool = False) -> list[str]:
    """Extract every exact public promo code in a structured Wiki Code cell."""
    links = cell.get("links", [])
    linked = list(dict.fromkeys(
        code for link in links if (code := code_from_link(link)) is not None
    ))
    if linked:
        return linked
    if not allow_plain_text:
        return []
    for link in links:
        try:
            parsed = urllib.parse.urlparse(link)
            trusted = (
                parsed.scheme.casefold() == "https"
                and (parsed.hostname or "").casefold() in ALLOWED_SOURCE_HOSTS
            )
        except (TypeError, ValueError):
            trusted = False
        if not trusted:
            return []
    raw = html.unescape(cell.get("text", "")).strip()
    candidates = re.split(r"[\s,;]+", raw)
    return list(dict.fromkeys(
        candidate for part in candidates
        if is_valid_code_text(candidate := part.strip())
    ))


ITEM_REWARD_KEYWORDS = re.compile(
    r"\b(display|displays|decoration|decorations|booster|boosters|weapon|weapons|emote|mod|mods|palette|floof|floofs|syandana|skin|"
    r"portrait|captura|credits|kuva|sigil|noggle|bust|scene|wings|hikou|braton|"
    r"nikana|karak|skana|zylok|color)\b",
    re.IGNORECASE,
)


def is_item_reward_row(type_text: str, rewards_text: str) -> bool:
    """Classify mixed Glyph + non-Glyph bundles as Items; pure Glyph rewards stay separate."""
    type_parts = [
        normalize_header(part)
        for part in re.split(r"[;,|]", type_text)
        if normalize_header(part)
    ]
    rewards = rewards_text or ""
    has_item_reward = bool(ITEM_REWARD_KEYWORDS.search(rewards))
    has_non_glyph_type = any(part not in {"glyph", "glyphs"} for part in type_parts)
    if not type_parts:
        return bool(rewards.strip()) and (
            has_item_reward or not re.search(r"\bglyphs?\b", rewards, re.IGNORECASE)
        )
    return has_non_glyph_type or has_item_reward


def split_reward_items(value: str) -> list[str]:
    """Turn the Wiki reward cell into readable individual entries."""
    text = " ".join(html.unescape(value or "").split())
    if not text:
        return []
    return list(dict.fromkeys(
        part.strip(" \t\r\n•")
        for part in re.split(r"\s*[,;]\s*", text)
        if part.strip(" \t\r\n•")
    ))


def is_valid_code_text(value: str) -> bool:
    candidate = html.unescape(value).strip()
    return bool(CODE_RE.fullmatch(candidate)) and candidate.casefold() not in RESERVED_CODE_TEXT


def code_from_link(url: str) -> str | None:
    """Accept only HTTPS links to the official Warframe promo-code endpoint."""
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme.casefold() != "https":
            return None
        if (parsed.hostname or "").casefold() not in PROMO_CODE_HOSTS:
            return None
        if parsed.username or parsed.password or parsed.port not in (None, 443):
            return None
        if parsed.path.rstrip("/").casefold() != "/promocode":
            return None
        code_values = [
            values
            for key, values in urllib.parse.parse_qs(parsed.query, keep_blank_values=True).items()
            if key.casefold() == "code"
        ]
        if len(code_values) != 1 or len(code_values[0]) != 1:
            return None
        candidate = code_values[0][0].strip()
    except (TypeError, ValueError):
        return None
    return candidate if is_valid_code_text(candidate) else None


def code_from_cell(cell: dict, *, allow_plain_text: bool = False) -> str | None:
    """Read an official link, or plain text only from a verified Code column.

    If a cell contains a link but it is not an approved official redemption URL,
    never fall back to its visible text. That prevents third-party links from
    being reinterpreted as trusted codes.
    """
    links = cell.get("links", [])
    for link in links:
        candidate = code_from_link(link)
        if candidate:
            return candidate
    if links or not allow_plain_text:
        return None
    text = html.unescape(cell.get("text", "")).strip()
    return text if is_valid_code_text(text) else None


def is_active_codes_section(section: str) -> bool:
    """Avoid treating 'inactive codes' as an active section."""
    return normalize_section(section) == "active codes"


def parse_iso_dates(text: str) -> list[dt.date]:
    values = DATE_RE.findall(text)
    parsed: list[dt.date] = []
    for value in values:
        try:
            parsed.append(dt.date.fromisoformat(value))
        except ValueError as exc:
            raise ValueError(f"Invalid ISO date in Wiki row: {value}") from exc
    return parsed


def is_time_limited_active_code(cells: list[dict], date_index: int = 3) -> bool:
    """A dated active promo is time-limited unless its end is explicitly indefinite."""
    if len(cells) <= date_index:
        return False
    active_dates = cells[date_index].get("text", "").casefold()
    if "indefinite" in active_dates:
        return False
    return bool(parse_iso_dates(active_dates))


def extract_expiry_date(
    cells: list[dict], *, inactive: bool = False, date_index: int = 3
) -> str | None:
    """Return a confirmed end date only when the source provides a valid date range."""
    if len(cells) <= date_index:
        return None
    dates = parse_iso_dates(cells[date_index].get("text", ""))
    return dates[-1].isoformat() if len(dates) >= 2 else None


def is_expiry_date_past(expires_at: str | None, today_utc: dt.date) -> bool:
    """Return true only when a confirmed ISO expiry is before the current UTC date."""
    if not expires_at:
        return False
    return dt.date.fromisoformat(expires_at) < today_utc


def source_record(name: str, url: str) -> dict:
    return {"name": name, "url": url}


def update_item_records(
    promo_page: ParsedWikiPage,
    records: list[dict],
    by_code: dict[str, dict],
    today: dt.date,
) -> set[str]:
    """Merge non-Glyph and mixed-reward promo codes into the shared catalog."""
    today_text = today.isoformat()
    source = source_record("Warframe Wiki — Promo Codes", PROMO_URL)
    verified_codes: set[str] = set()
    previous_item_codes = {
        item["code"].casefold()
        for item in records
        if item.get("catalogType") == "items"
    }

    for row in promo_page.rows:
        section = normalize_section(row.get("section", ""))
        active = is_active_codes_section(section)
        inactive = section == "inactive codes"
        if not active and not inactive:
            continue

        headers = row.get("headers", [])
        if not has_required_promo_columns(headers):
            continue
        code_index = header_index(headers, "code")
        type_index = header_index(headers, "type")
        date_index = header_index(headers, "dates active")
        context_index = header_index(headers, "context")
        rewards_index = header_index(headers, "rewards")
        if code_index is None or type_index is None or date_index is None:
            continue
        cells = row.get("cells", [])
        if len(cells) <= max(code_index, type_index, date_index):
            continue

        type_text = cells[type_index].get("text", "").strip()
        context = (
            cells[context_index].get("text", "").strip()
            if context_index is not None and len(cells) > context_index else ""
        )
        rewards_text = (
            cells[rewards_index].get("text", "").strip()
            if rewards_index is not None and len(cells) > rewards_index else ""
        )
        if not is_item_reward_row(type_text, rewards_text):
            continue
        if not type_text:
            type_text = "Items"

        codes = codes_from_cell(cells[code_index], allow_plain_text=True)
        if not codes:
            continue

        active_dates = cells[date_index].get("text", "")
        try:
            expiry = extract_expiry_date(cells, inactive=inactive, date_index=date_index)
            time_limited = active and is_time_limited_active_code(cells, date_index)
        except ValueError as exc:
            raise RuntimeError(f"Invalid item-reward dates in Wiki source: {exc}") from exc

        rewards = split_reward_items(rewards_text)
        for code in codes:
            folded = code.casefold()
            verified_codes.add(folded)
            record = by_code.get(folded)

            if inactive:
                category = "temporary"
                status = "expired"
                effective_expiry = expiry or (record.get("expiresAt") if record else None)
            else:
                indefinite = "indefinite" in active_dates.casefold()
                temporary = time_limited or (
                    record is not None
                    and record.get("catalogType") == "items"
                    and record.get("category") == "temporary"
                    and not indefinite
                )
                category = "temporary" if temporary else "permanent"
                effective_expiry = None if indefinite else (
                    expiry or (
                        record.get("expiresAt")
                        if record and record.get("catalogType") == "items" and temporary
                        else None
                    )
                )
                status = "expired" if is_expiry_date_past(effective_expiry, today) else "active"

            if record is None:
                record = {
                    "code": code,
                    "sources": [],
                    "firstSeenAt": today_text,
                }
                records.append(record)
                by_code[folded] = record

            existing_rewards = (
                record.get("rewards", [])
                if record.get("catalogType") == "items" and isinstance(record.get("rewards"), list)
                else []
            )
            combined_rewards = list(dict.fromkeys([
                *(reward for reward in existing_rewards if isinstance(reward, str) and reward.strip()),
                *rewards,
            ]))
            record.update({
                "code": code,
                "catalogType": "items",
                "category": category,
                "status": status,
                "expiresAt": effective_expiry,
                "type": type_text or record.get("type") or "Items",
                "context": context or record.get("context", ""),
                "rewards": combined_rewards,
                "lastVerifiedAt": today_text,
            })
            if source not in record.setdefault("sources", []):
                record["sources"].append(source)

    if previous_item_codes:
        minimum_expected = math.ceil(len(previous_item_codes) * 0.65)
        if len(verified_codes & previous_item_codes) < minimum_expected:
            raise RuntimeError(
                "Item-code extraction appears truncated "
                f"(found={len(verified_codes & previous_item_codes)}, "
                f"expected_at_least={minimum_expected}, previous={len(previous_item_codes)}); "
                "refusing to update."
            )

    for record in records:
        if record.get("catalogType") == "items":
            if record.get("category") == "temporary" and is_expiry_date_past(record.get("expiresAt"), today):
                record["status"] = "expired"
            if record.get("category") not in {"temporary", "permanent"}:
                raise RuntimeError(f"Invalid item-code category for {record.get('code')}")
            if record.get("status") not in {"active", "expired", "unknown"}:
                raise RuntimeError(f"Invalid item-code status for {record.get('code')}")

    return verified_codes


def validate_creator_coverage(
    verified_creator: set[str], records: list[dict], by_code: dict[str, dict]
) -> None:
    """Reject empty/truncated lists and unusually large sudden additions."""
    existing_creator_codes = {
        item["code"].casefold()
        for item in records
        if item.get("category") == "creator"
        and any(source.get("url") == GLYPH_URL for source in item.get("sources", []))
    }
    existing_count = len(existing_creator_codes)
    if not verified_creator:
        raise RuntimeError("Creator Glyphs source returned no official redemption links; no files changed.")

    if existing_count:
        minimum_expected = math.ceil(existing_count * MIN_CREATOR_COVERAGE)
        if len(verified_creator) < minimum_expected:
            raise RuntimeError(
                "Creator Glyphs extraction looks truncated "
                f"(found={len(verified_creator)}, expected_at_least={minimum_expected} "
                f"from_previous={existing_count}); no files changed."
            )

        new_codes = {code.casefold() for code in verified_creator} - set(by_code)
        maximum_new = max(
            MIN_NEW_CREATOR_ALLOWANCE,
            math.ceil(existing_count * MAX_NEW_CREATOR_RATIO),
        )
        if len(new_codes) > maximum_new:
            raise RuntimeError(
                "Creator Glyphs extraction contains an unusually large number of new codes "
                f"(new={len(new_codes)}, allowed={maximum_new}, previous={existing_count}); "
                "review the source before publishing."
            )


def main() -> None:
    today = dt.datetime.now(dt.timezone.utc).date()
    today_text = today.isoformat()
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    history = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    if catalog.get("schemaVersion") != 1 or not isinstance(catalog.get("records"), list):
        raise RuntimeError("Unsupported catalog schema; refusing to update.")
    records = catalog["records"]
    removed_community_labels = []
    for item in list(records):
        if (
            item.get("category") == "community"
            and item.get("code", "").casefold() in COMMUNITY_NON_CODE_LABELS
        ):
            records.remove(item)
            removed_community_labels.append(item["code"])
    by_code = {item["code"].casefold(): item for item in records}
    if len(by_code) != len(records) or len(records) < 200:
        raise RuntimeError("Existing catalog failed safety checks; refusing to update.")

    promo_page = parse_wiki_document(fetch_page("Promo_Codes"))
    glyph_page = parse_wiki_document(fetch_page("Glyph"))
    validate_promo_structure(promo_page)
    if not any("creator glyph" in heading for heading in glyph_page.headings):
        raise RuntimeError("Glyph page is missing its Creator Glyphs section; no files changed.")
    if not any("community glyph" in heading for heading in glyph_page.headings):
        raise RuntimeError("Glyph page is missing its Community Glyphs section; no files changed.")

    additions: list[str] = []
    expirations: list[str] = []
    warnings: list[str] = []
    linked_creator = {
        candidate
        for link in glyph_page.creator_links
        if (candidate := code_from_link(link)) is not None
    }
    linked_community = {
        candidate
        for link in glyph_page.community_links
        if (candidate := code_from_link(link)) is not None
    }
    community_text_codes = set(glyph_page.community_codes)
    dynamically_verified_community_folds = (
        {code.casefold() for code in linked_community}
        | {code.casefold() for code in community_text_codes}
    )
    community_candidate_codes = (
        dynamically_verified_community_folds
        | COMMUNITY_CODES
        | {
            item["code"].casefold()
            for item in records
            if item.get("category") == "community"
        }
    )

    inactive_rows: list[tuple[str, str | None]] = []
    active_codes_seen: set[str] = set()
    promo_glyph_codes: set[str] = set()
    promo_non_glyph_codes: set[str] = set()

    # Process active entries immediately, but defer inactive entries until the
    # entire source has been scanned. This guarantees that an active row wins
    # even if the Wiki changes the order of its tables.
    for row in promo_page.rows:
        section = normalize_section(row["section"])
        is_active = is_active_codes_section(section)
        is_inactive = section == "inactive codes"
        if not is_active and not is_inactive:
            continue

        headers = row.get("headers", [])
        if not has_required_promo_columns(headers):
            continue
        code_index = header_index(headers, "code")
        type_index = header_index(headers, "type")
        date_index = header_index(headers, "dates active")
        if code_index is None or type_index is None or date_index is None:
            continue
        cells = row["cells"]
        if len(cells) <= max(code_index, type_index, date_index):
            continue

        code_candidates = codes_from_cell(cells[code_index], allow_plain_text=True)
        if not code_candidates:
            continue
        first = code_candidates[0]
        type_text = cells[type_index]["text"].casefold()
        rewards_index = header_index(headers, "rewards")
        rewards_text = cells[rewards_index].get("text", "") if rewards_index is not None and len(cells) > rewards_index else ""
        folded = first.casefold()
        if is_item_reward_row(type_text, rewards_text):
            promo_non_glyph_codes.update(code.casefold() for code in code_candidates)
            continue
        promo_glyph_codes.add(folded)

        try:
            if is_active:
                time_limited = is_time_limited_active_code(cells, date_index)
                expiry = extract_expiry_date(cells, date_index=date_index)
            else:
                time_limited = False
                expiry = extract_expiry_date(cells, inactive=True, date_index=date_index)
        except ValueError as exc:
            warnings.append(f"Skipped {first}: {exc}")
            continue

        if is_inactive:
            inactive_rows.append((first, expiry))
            continue

        active_codes_seen.add(folded)
        item = by_code.get(folded)
        source = source_record("Warframe Wiki — Promo Codes", PROMO_URL)
        is_temporary = time_limited or (item is not None and item.get("category") == "temporary")

        if is_temporary:
            previous_status = item.get("status") if item else None
            active_dates = cells[date_index].get("text", "").casefold()
            explicitly_indefinite = "indefinite" in active_dates
            if explicitly_indefinite:
                effective_expiry = None
            else:
                effective_expiry = expiry or (item.get("expiresAt") if item else None)

            status = "expired" if is_expiry_date_past(effective_expiry, today) else "active"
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
            # Undated or explicitly indefinite entries in the global Promo Codes
            # table are permanent promo codes. Community-only entries retain their
            # separate classification and are not mixed into this section.
            global_category = (
                "community"
                if folded in community_candidate_codes and folded not in promo_glyph_codes
                else "permanent"
            )
            if item is None:
                item = {
                    "code": first, "category": global_category, "status": "active",
                    "expiresAt": None, "sources": [], "firstSeenAt": today_text,
                    "lastVerifiedAt": today_text,
                }
                records.append(item)
                by_code[folded] = item
                additions.append(first)
            else:
                if item.get("category") != "community" or global_category == "community":
                    item["category"] = global_category
                item["status"] = "active"
                item["expiresAt"] = None
                item["lastVerifiedAt"] = today_text

        if source not in item["sources"]:
            item["sources"].append(source)

    # The active table always has precedence over stale inactive-table rows.
    for first, expiry in inactive_rows:
        folded = first.casefold()
        if folded in active_codes_seen:
            continue
        item = by_code.get(folded)
        if item is None:
            continue
        was_expired = item.get("status") == "expired"
        item["category"] = "temporary"
        item["status"] = "expired"
        if expiry:
            item["expiresAt"] = expiry
        item["lastVerifiedAt"] = today_text
        source = source_record("Warframe Wiki — Promo Codes", PROMO_URL)
        if source not in item["sources"]:
            item["sources"].append(source)
        if not was_expired:
            expirations.append(first)

    # The Promo Codes table is authoritative for global codes. Remove records
    # that the current source explicitly identifies as non-Glyph rewards.
    confirmed_non_glyph_codes = promo_non_glyph_codes - promo_glyph_codes
    removed_non_glyphs: list[str] = []
    for folded in sorted(confirmed_non_glyph_codes):
        item = by_code.get(folded)
        if item is not None:
            item["catalogType"] = "items"
            removed_non_glyphs.append(item["code"])

    # A code appearing in the global Promo Codes table must not be re-added
    # as a creator merely because it also appears in the Creator Glyphs list.
    linked_creator_by_fold = {
        code.casefold(): code for code in linked_creator
    }
    verified_creator_folds = (
        set(linked_creator_by_fold)
        - promo_glyph_codes
        - confirmed_non_glyph_codes
        - community_candidate_codes
    )
    verified_creator = {
        linked_creator_by_fold[folded] for folded in verified_creator_folds
    }
    validate_creator_coverage(verified_creator, records, by_code)

    community_code_by_fold: dict[str, str] = {}
    for code in (*linked_community, *community_text_codes, *COMMUNITY_CODE_FALLBACKS):
        community_code_by_fold.setdefault(code.casefold(), code)
    verified_community_folds = (
        set(community_code_by_fold)
        - confirmed_non_glyph_codes
        - promo_glyph_codes
    )
    verified_community_codes = {
        community_code_by_fold[folded] for folded in verified_community_folds
    }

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
        elif item["category"] not in {"temporary", "permanent", "community"} and folded not in COMMUNITY_CODES:
            item["category"] = "creator"
        item["lastVerifiedAt"] = today_text
        source = source_record("Warframe Wiki — Glyph / Creator Glyphs", GLYPH_URL)
        if source not in item["sources"]:
            item["sources"].append(source)

    for code in sorted(verified_community_codes, key=str.casefold):
        folded = code.casefold()
        item = by_code.get(folded)
        dynamically_verified = folded in dynamically_verified_community_folds
        if item is None:
            item = {
                "code": code, "category": "community", "status": "unknown",
                "expiresAt": None, "sources": [], "firstSeenAt": today_text,
                "lastVerifiedAt": today_text if dynamically_verified else None,
            }
            records.append(item)
            by_code[folded] = item
            additions.append(code)
        else:
            if item.get("category") != "temporary":
                item["category"] = "community"
            if dynamically_verified:
                item["lastVerifiedAt"] = today_text

        source = (
            source_record("Warframe Wiki — Glyph / Community Glyphs", GLYPH_URL)
            if dynamically_verified
            else COMMUNITY_FALLBACK_SOURCE
        )
        if source not in item["sources"]:
            item["sources"].append(source)

    # Expire every temporary record whose confirmed expiry has passed,
    # including records no longer listed in either Wiki table. Missing dates
    # are intentionally not interpreted as expired.
    for item in records:
        if item.get("category") == "temporary" and is_expiry_date_past(item.get("expiresAt"), today):
            if item.get("status") != "expired":
                item["status"] = "expired"
                expirations.append(item["code"])

    # Existing community classifications are deliberately preserved.
    for item in records:
        if item["code"].casefold() in COMMUNITY_CODES:
            item["category"] = "community"

    update_item_records(promo_page, records, by_code, today)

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
        "removedNonGlyph": sorted(set(removed_non_glyphs), key=str.casefold),
        "removedInvalidCommunityLabels": sorted(set(removed_community_labels), key=str.casefold),
        "verifiedCommunityCodes": sorted(
            (
                community_code_by_fold[folded]
                for folded in dynamically_verified_community_folds
                if folded in verified_community_folds
            ),
            key=str.casefold,
        ),
        "totalRecords": len(records),
        "totalItemRecords": sum(item.get("catalogType") == "items" for item in records),
    }
    history.setdefault("events", []).insert(0, event)
    history["events"] = history["events"][:500]

    CATALOG_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    HISTORY_PATH.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(event, ensure_ascii=False, indent=2))
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Catalog update aborted: {exc}", file=sys.stderr)
        raise
