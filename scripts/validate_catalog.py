#!/usr/bin/env python3
"""Validate catalog JSON and static-site integration before publication."""
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
catalog = json.loads((ROOT / "data/glyphs.json").read_text(encoding="utf-8"))
history = json.loads((ROOT / "data/history.json").read_text(encoding="utf-8"))

# Exercise the Wiki parser with a small fixture before relying on live source extraction.
sys.path.insert(0, str(ROOT / "scripts"))
from update_catalog import (
    CODE_RE,
    ALLOWED_SOURCE_HOSTS,
    code_from_cell,
    code_from_link,
    extract_expiry_date,
    is_active_codes_section,
    is_time_limited_active_code,
    parse_wiki_document,
    parse_wiki_page,
    parse_iso_dates,
    validate_promo_structure,
)

fixture = """
<h2>Creator Glyphs</h2>
<ul><li><a href="https://www.warframe.com/promocode?code=FixtureCreator">FixtureCreator</a></li></ul>
"""
fixture_rows, fixture_links = parse_wiki_page(fixture)
assert not fixture_rows, "The creator-list fixture should not need table rows"
assert any("code=FixtureCreator" in link for link in fixture_links), "Creator-list links were not extracted"
assert code_from_link("https://www.warframe.com/promocode?code=FixtureCreator") == "FixtureCreator"
assert code_from_link("https://evil.example/x?code=FakeCode") is None
assert code_from_link("https://www.warframe.com/other?code=FakeCode") is None
assert code_from_link("http://www.warframe.com/promocode?code=FakeCode") is None
assert code_from_cell({"text": "TBD", "links": []}) is None
assert code_from_cell({"text": "FakeCode", "links": ["https://evil.example/x?code=FakeCode"]}, allow_plain_text=True) is None

community_fixture = """
<h2>Community Glyphs</h2>
<ul><li><a href="/w/TopLevelCommunityNoise">TopLevelCommunityNoise</a></li></ul>
<h2>Creator Glyphs</h2>
<ul><li><a href="https://www.warframe.com/promocode?code=FixtureCreator">FixtureCreator</a></li></ul>
<h3>Community Glyphs</h3>
<a href="https://wiki.warframe.com/w/File:CommunityGlyph.png"></a>
<a href="https://www.warframe.com/promocode?code=FixtureCommunity">FixtureCommunity</a>
"""
community_page = parse_wiki_document(community_fixture)
assert "community glyphs" in community_page.headings
assert "creator glyphs" in community_page.headings
assert any("code=FixtureCommunity" in link for link in community_page.community_links)
assert set(community_page.community_codes) == {"FixtureCommunity"}
assert "TopLevelCommunityNoise" not in community_page.community_codes
assert not any("code=FixtureCommunity" in link for link in community_page.creator_links)
assert any("code=FixtureCreator" in link for link in community_page.creator_links)
assert not any("code=FixtureCreator" in link for link in community_page.community_links)

promo_fixture = """
<h2>Active Codes</h2>
<table><thead><tr><th>Code</th><th>Type</th><th>Context</th><th>Dates Active</th></tr></thead><tbody></tbody></table>
<h2>Inactive Codes</h2>
<table><thead><tr><th>Code</th><th>Type</th><th>Context</th><th>Dates Active</th></tr></thead><tbody></tbody></table>
"""
validate_promo_structure(parse_wiki_document(promo_fixture))
try:
    parse_iso_dates("2026-13-01")
except ValueError:
    pass
else:
    raise AssertionError("Impossible Wiki dates must be rejected at row level")

assert extract_expiry_date([{}, {}, {}, {"text": "2025-12-25"}]) is None, "A single active date must not be treated as an expiry"
assert extract_expiry_date([{}, {}, {}, {"text": "2024-12-18"}], inactive=True) is None, "A single inactive-table date may be a start date, not an expiry"
assert extract_expiry_date([{}, {}, {}, {"text": "2026-07-01 to 2027-05-31"}]) == "2027-05-31"
assert extract_expiry_date([{}, {}, {}, {"text": "2025-06-01 to 2026-06-30"}], inactive=True) == "2026-06-30"
assert extract_expiry_date([{}, {}, {}, {"text": "2026-12-01"}], inactive=True) is None
assert is_time_limited_active_code([{}, {}, {}, {"text": "2026-07-01 to 2027-05-31"}])
assert is_time_limited_active_code([{}, {}, {}, {"text": "2025-12-25"}])
assert not is_time_limited_active_code([{}, {}, {}, {"text": "2026-10-01 to Indefinite"}])
assert not is_time_limited_active_code([{}, {}, {}, {"text": ""}])
assert is_active_codes_section("active codes")
assert not is_active_codes_section("inactive codes"), "Inactive rows must never enter the active-code branch"
assert not is_active_codes_section("Archived inactive codes")

assert catalog.get("schemaVersion") == 1
assert isinstance(catalog.get("records"), list)
records = catalog["records"]
codes = [item.get("code", "").strip() for item in records]
assert len(records) >= 264, f"Unexpectedly small catalog: {len(records)}"
assert all(codes), "Blank code found"
assert len({code.casefold() for code in codes}) == len(codes), "Duplicate code found"
allowed_categories = {"temporary", "permanent", "creator", "community"}
allowed_statuses = {"unknown", "active", "expired"}
for item in records:
    assert item.get("category") in allowed_categories, f"Invalid category: {item}"
    assert item.get("status") in allowed_statuses, f"Invalid status: {item}"
    assert CODE_RE.fullmatch(item.get("code", "")), f"Malformed promo code: {item.get('code')!r}"
    assert isinstance(item.get("sources"), list) and item["sources"], f"Missing source provenance: {item.get('code')}"
    for source in item["sources"]:
        assert isinstance(source, dict) and source.get("url"), f"Malformed source entry: {item.get('code')}"
        from urllib.parse import urlparse
        parsed_source = urlparse(source["url"])
        assert parsed_source.scheme == "https" and parsed_source.hostname in ALLOWED_SOURCE_HOSTS, (
            f"Untrusted source URL for {item.get('code')}: {source['url']}"
        )
    if item.get("expiresAt") is not None:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", item["expiresAt"])
        date.fromisoformat(item["expiresAt"])
assert history.get("schemaVersion") == 1 and isinstance(history.get("events"), list)
pages = []
for page in ("index.html", "Warframe Glyph Catalog.html"):
    page_text = (ROOT / page).read_text(encoding="utf-8")
    pages.append(page_text)
    assert "data/glyphs.json" in page_text, f"{page} does not load the JSON catalog"
    assert "CATEGORY_LABELS" in page_text, f"{page} is missing category labels"
    assert re.search(r"\.actions\s*\{[^}]*display:\s*grid", page_text, re.S), f"{page} does not use adaptive action layout"
    assert re.search(r"\.btn\s*\{[^}]*min-width:\s*0", page_text, re.S), f"{page} buttons can still overflow narrow cards"
    assert "categoryRecords.sort" in page_text, f"{page} does not sort temporary codes by expiry"
    assert 'const categoryOrder = ["temporary", "permanent", "creator", "community", "expired"]' in page_text, (
        f"{page} must place permanent promo codes immediately after temporary promo codes"
    )
    assert "new Date().toISOString().slice(0, 10)" in page_text, f"{page} must use the UTC calendar date for expiry"
    assert "isRecordExpired" in page_text and "record.expiresAt < todayUTC" in page_text, (
        f"{page} must move stale active records with a confirmed past expiry into the expired category"
    )
    assert "effectiveStatus" in page_text, f"{page} must display the date-derived temporary status"
    assert page_text.count('wiki: "Wiki"') == 10, f"{page} must expose the Wiki label in all ten languages"
    assert "function getWikiUrl(record, isExpired)" in page_text, f"{page} is missing category-aware Wiki destinations"
    assert "Glyph#Creator_Glyphs" in page_text and "Glyph#Community_Glyphs" in page_text, (
        f"{page} must link Creator and Community Glyphs to their Wiki sections"
    )
    assert "Promo_Codes#${section}" in page_text, f"{page} must link promo codes to the correct Wiki section"
    assert 'class="btn wiki-btn"' in page_text, f"{page} is missing the Wiki button"
    assert 'record.status === "expired"' in page_text, f"{page} must suppress actions for explicitly expired glyphs"
    assert 'if (copyBtn) copyBtn.addEventListener' in page_text, f"{page} must handle cards without Copy"
    assert 'id="loadingState"' in page_text, f"{page} needs a visible initial loading state"
    assert "typeof window.IntersectionObserver" in page_text, f"{page} needs a fallback when IntersectionObserver is unavailable"
    assert 'id="categoryStepper"' in page_text, f"{page} is missing category step arrows"
    assert 'id="previousCategory"' in page_text and 'id="nextCategory"' in page_text, f"{page} is missing category direction controls"
    assert 'id="backToTop"' in page_text, f"{page} is missing the back-to-top control"
    assert 'id="glyphSizeControl"' in page_text, f"{page} is missing the floating glyph size selector"
    assert len(re.findall(r'data-size="(?:small|medium|large)"', page_text)) == 3, f"{page} must expose small, medium and large size options"
    assert "GLYPH_SIZE_KEY" in page_text, f"{page} does not persist the selected glyph size"
    assert "object-fit: contain" in page_text, f"{page} must preserve glyph image proportions"
    assert 'name="description"' in page_text, f"{page} is missing its SEO description"
    assert "copy-failed" in page_text and 'document.execCommand("copy") === true' in page_text, f"{page} must report clipboard failure without success styling"
    assert "imgEl.onload" in page_text and "imgEl.onerror" in page_text, f"{page} must recover from failed cached glyph images"
    assert "renderCategoryStepper(visibleCategories)" in page_text, f"{page} does not refresh category arrows with filtered results"
    assert "categoryNavSelect" not in page_text and "category-nav-select" not in page_text, f"{page} still contains the full category selector"
    assert chr(92) + "`" not in page_text and chr(92) + "${" not in page_text, f"{page} contains escaped JavaScript template syntax"
assert pages[0] == pages[1], "The two published HTML pages must remain identical"
assert (ROOT / "data/glyphs.json").is_file()
print(f"Validated {len(records)} unique glyph codes.")
