#!/usr/bin/env python3
"""Offline regression fixtures for the Warframe Wiki catalog updater."""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import update_catalog


def _promo_row(
    code: str,
    dates: str = "2026-12-01 to 2027-01-01",
    *,
    reward_type: str = "Glyph",
) -> str:
    return (
        "<tr>"
        f'<td><a href="https://www.warframe.com/promocode?code={quote(code)}">{code}</a></td>'
        f"<td>{reward_type}</td><td>Test source</td>"
        f"<td>{dates}</td>"
        "</tr>"
    )


def _promo_page(
    active: tuple[tuple[str, str], ...] = (),
    inactive: tuple[tuple[str, str], ...] = (),
    *,
    non_glyph_active: tuple[tuple[str, str], ...] = (),
    inactive_first: bool = False,
) -> str:
    headers = (
        "<thead><tr><th>Code</th><th>Type</th><th>Context</th>"
        "<th>Dates Active</th><th>Reward(s)</th><th>References</th></tr></thead><tbody>"
    )
    active_section = (
        "<h2>Active Codes</h2><table>"
        + headers
        + "".join(_promo_row(code, dates) for code, dates in active)
        + "".join(
            _promo_row(code, dates, reward_type="Decoration")
            for code, dates in non_glyph_active
        )
        + "</tbody></table>"
    )
    inactive_section = (
        "<h2>Inactive Codes</h2><table>"
        + headers
        + "".join(_promo_row(code, dates) for code, dates in inactive)
        + "</tbody></table>"
    )
    return inactive_section + active_section if inactive_first else active_section + inactive_section


def _glyph_page(*, creators: tuple[str, ...] = (), community: tuple[str, ...] = ()) -> str:
    parts = ["<h2>Creator Glyphs</h2>"]
    if creators:
        parts.append("<ul>")
        parts.extend(
            f'<li><a href="https://www.warframe.com/promocode?code={quote(code)}">{code}</a></li>'
            for code in creators
        )
        parts.append("</ul>")
    parts.append("<h3>Community Glyphs</h3>")
    if community:
        parts.append("<ul>")
        parts.extend(
            f'<li><a href="https://www.warframe.com/promocode?code={quote(code)}">{code}</a></li>'
            for code in community
        )
        parts.append("</ul>")
    return "".join(parts)


def _item_promo_row(
    code: str,
    *,
    reward_type: str,
    rewards: str,
    dates: str = "",
    context: str = "",
) -> str:
    return (
        "<tr>"
        f'<td><a href="https://www.warframe.com/promocode?code={quote(code)}">{code}</a></td>'
        f"<td>{reward_type}</td><td>{context}</td><td>{dates}</td>"
        f"<td>{rewards}</td><td></td></tr>"
    )


def _item_promo_page(
    active: tuple[tuple[str, str, str, str, str], ...] = (),
    inactive: tuple[tuple[str, str, str, str, str], ...] = (),
) -> str:
    headers = (
        "<thead><tr><th>Code</th><th>Type</th><th>Context</th>"
        "<th>Dates Active</th><th>Reward(s)</th><th>References</th></tr></thead><tbody>"
    )
    active_rows = "".join(
        _item_promo_row(code, reward_type=kind, context=context, dates=dates, rewards=rewards)
        for code, kind, context, dates, rewards in active
    )
    inactive_rows = "".join(
        _item_promo_row(code, reward_type=kind, context=context, dates=dates, rewards=rewards)
        for code, kind, context, dates, rewards in inactive
    )
    return (
        "<h2>Active Codes</h2><table>" + headers + active_rows + "</tbody></table>"
        + "<h2>Inactive Codes</h2><table>" + headers + inactive_rows + "</tbody></table>"
    )


def _record(code: str, *, category: str = "creator", status: str = "unknown",
            expires_at: str | None = None) -> dict:
    return {
        "code": code,
        "category": category,
        "status": status,
        "expiresAt": expires_at,
        "sources": [],
        "firstSeenAt": "2026-01-01",
        "lastVerifiedAt": "2026-01-01",
    }


def _large_baseline(*extra: dict) -> list[dict]:
    records = [_record(f"FixtureExisting{i:03d}") for i in range(200 - len(extra))]
    records.extend(extra)
    return records


class UpdaterFixtureTests(unittest.TestCase):
    def run_update(
        self,
        records: list[dict],
        promo_html: str,
        glyph_html: str,
    ) -> tuple[dict, dict]:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog_path = root / "glyphs.json"
            history_path = root / "history.json"
            catalog_path.write_text(json.dumps({
                "schemaVersion": 1,
                "generatedAt": "2026-01-01T00:00:00+00:00",
                "lastCheckedAt": "2026-01-01",
                "records": records,
            }), encoding="utf-8")
            history_path.write_text(json.dumps({
                "schemaVersion": 1,
                "events": [],
            }), encoding="utf-8")

            with (
                mock.patch.object(update_catalog, "CATALOG_PATH", catalog_path),
                mock.patch.object(update_catalog, "HISTORY_PATH", history_path),
                mock.patch.object(update_catalog, "fetch_page", side_effect=[promo_html, glyph_html]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                update_catalog.main()

            return (
                json.loads(catalog_path.read_text(encoding="utf-8")),
                json.loads(history_path.read_text(encoding="utf-8")),
            )

    def test_parser_extracts_official_creator_promo_links(self) -> None:
        rows, links = update_catalog.parse_wiki_page(_glyph_page(creators=("FixtureCreator",)))
        self.assertEqual(rows, [])
        self.assertEqual(len(links), 1)
        self.assertEqual(update_catalog.code_from_link(links[0]), "FixtureCreator")


    def test_untrusted_link_does_not_fall_back_to_visible_code_text(self) -> None:
        cell = {
            "text": "FakeCode",
            "links": ["https://evil.example/x?code=FakeCode"],
        }
        self.assertIsNone(update_catalog.code_from_cell(cell, allow_plain_text=True))

    def test_plain_text_is_accepted_only_when_explicitly_enabled(self) -> None:
        cell = {"text": "FixtureGlobalCode", "links": []}
        self.assertIsNone(update_catalog.code_from_cell(cell))
        self.assertEqual(update_catalog.code_from_cell(cell, allow_plain_text=True), "FixtureGlobalCode")

    def test_promo_page_requires_both_structured_tables(self) -> None:
        page = update_catalog.parse_wiki_document(
            "<h2>Active Codes</h2><table><tr><th>Code</th><th>Type</th>"
            "<th>Dates Active</th></tr></table>"
        )
        with self.assertRaisesRegex(RuntimeError, "structure is incomplete"):
            update_catalog.validate_promo_structure(page)

    def test_expiry_requires_a_confirmed_date_range(self) -> None:
        self.assertIsNone(update_catalog.extract_expiry_date([{}, {}, {}, {"text": "2026-12-01"}]))
        self.assertEqual(
            update_catalog.extract_expiry_date([{}, {}, {}, {"text": "2026-12-01 to 2027-01-01"}]),
            "2027-01-01",
        )

    def test_expiry_boundary_uses_utc_calendar_date(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        yesterday = (today - dt.timedelta(days=1)).isoformat()
        today_text = today.isoformat()
        tomorrow = (today + dt.timedelta(days=1)).isoformat()
        self.assertTrue(update_catalog.is_expiry_date_past(yesterday, today))
        self.assertFalse(update_catalog.is_expiry_date_past(today_text, today))
        self.assertFalse(update_catalog.is_expiry_date_past(tomorrow, today))
        self.assertFalse(update_catalog.is_expiry_date_past(None, today))

    def test_absent_record_without_expiry_is_not_expired(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        records = _large_baseline(
            _record("NoExpiryAnnouncement", category="temporary", status="active", expires_at=None)
        )
        promo = _promo_page(active=(("CurrentTemporary", f"{today.isoformat()} to {future}"),))
        glyphs = _glyph_page(creators=("FixtureCreator",))
        catalog, _ = self.run_update(records, promo, glyphs)
        item = next(row for row in catalog["records"] if row["code"] == "NoExpiryAnnouncement")
        self.assertEqual(item["status"], "active")
        self.assertIsNone(item["expiresAt"])

    def test_external_promo_link_is_rejected(self) -> None:
        self.assertIsNone(update_catalog.code_from_link("https://evil.example/x?code=FakeCode"))

    def test_non_promo_path_on_official_host_is_rejected(self) -> None:
        self.assertIsNone(update_catalog.code_from_link("https://www.warframe.com/other?code=FakeCode"))

    def test_arbitrary_cell_words_are_not_promo_codes(self) -> None:
        self.assertIsNone(update_catalog.code_from_cell({"text": "TBD", "links": []}))
        self.assertIsNone(update_catalog.code_from_cell({"text": "Creator", "links": []}))

    def test_zero_temporary_codes_is_a_valid_source_state(self) -> None:
        records = _large_baseline()
        promo = _promo_page(active=(("GlobalGlyph", "2026-12-01 to Indefinite"),))
        glyphs = _glyph_page(creators=("FixtureCreator",))
        catalog, _ = self.run_update(records, promo, glyphs)
        self.assertIn("GlobalGlyph", {item["code"] for item in catalog["records"]})

    def test_absent_record_with_past_confirmed_expiry_becomes_expired(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        yesterday = (today - dt.timedelta(days=1)).isoformat()
        tomorrow = (today + dt.timedelta(days=7)).isoformat()
        records = _large_baseline(
            _record("OldTemporary", category="temporary", status="active", expires_at=yesterday)
        )
        promo = _promo_page(active=(("CurrentTemporary", f"{today.isoformat()} to {tomorrow}"),))
        glyphs = _glyph_page(creators=("FixtureCreator",))
        catalog, _ = self.run_update(records, promo, glyphs)
        old = next(item for item in catalog["records"] if item["code"] == "OldTemporary")
        self.assertEqual(old["status"], "expired")

    def test_active_indefinite_row_reactivates_old_temporary_record(self) -> None:
        yesterday = (
            dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
        ).isoformat()
        records = _large_baseline(
            _record("ReactivatedGlyph", category="temporary", status="expired", expires_at=yesterday)
        )
        promo = _promo_page(active=(("ReactivatedGlyph", "2026-12-01 to Indefinite"),))
        glyphs = _glyph_page(creators=("FixtureCreator",))
        catalog, _ = self.run_update(records, promo, glyphs)
        item = next(row for row in catalog["records"] if row["code"] == "ReactivatedGlyph")
        self.assertEqual(item["status"], "active")
        self.assertIsNone(item["expiresAt"])

    def test_active_table_wins_when_code_also_appears_in_inactive_table(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        past = (today - dt.timedelta(days=7)).isoformat()
        records = _large_baseline(
            _record("OverlappingGlyph", category="temporary", status="expired", expires_at=past)
        )
        promo = _promo_page(
            active=(("OverlappingGlyph", f"{today.isoformat()} to {future}"),),
            inactive=(("OverlappingGlyph", f"2026-01-01 to {past}"),),
            inactive_first=True,
        )
        glyphs = _glyph_page(creators=("FixtureCreator",))
        catalog, _ = self.run_update(records, promo, glyphs)
        item = next(row for row in catalog["records"] if row["code"] == "OverlappingGlyph")
        self.assertEqual(item["status"], "active")

    def test_new_community_subsection_is_collected(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        records = _large_baseline()
        promo = _promo_page(active=(("CurrentTemporary", f"{today.isoformat()} to {future}"),))
        glyphs = _glyph_page(creators=("FixtureCreator",), community=("FreshCommunityCode",))
        catalog, _ = self.run_update(records, promo, glyphs)
        community = next(
            row for row in catalog["records"] if row["code"] == "FreshCommunityCode"
        )
        self.assertEqual(community["category"], "community")

    def test_parser_extracts_nested_community_promo_links(self) -> None:
        page = update_catalog.parse_wiki_document(
            _glyph_page(community=("FreshCommunityCode",))
        )
        self.assertIn("community glyphs", page.headings)
        self.assertIn(
            "https://www.warframe.com/promocode?code=FreshCommunityCode",
            page.community_links,
        )
        self.assertNotIn(
            "https://www.warframe.com/promocode?code=FreshCommunityCode",
            page.creator_links,
        )

    def test_creator_community_subsection_extracts_only_structured_code_links(self) -> None:
        html = """
        <h2>Community Glyphs</h2>
        <ul><li><a href="/w/TopLevelCommunityGlyph">TopLevelCommunityGlyph</a></li></ul>
        <h2>Creator Glyphs</h2>
        <ul><li><a href="https://www.warframe.com/promocode?code=FixtureCreator">FixtureCreator</a></li></ul>
        <h3>Community Glyphs</h3>
        <p>The following glyphs are for the various warframe communities.</p>
        <a href="https://wiki.warframe.com/w/File:WarframeWikiGlyph.png"></a>
        <a href="https://warframe.com/promocode?code=BrazilCommunityDiscord">BrazilCommunityDiscord</a>
        <a href="https://wiki.warframe.com/w/File:BRDiscordGlyph.png"></a>
        <a href="https://warframe.com/promocode?code=WarframeWiki">WarframeWiki</a>
        <a href="https://warframe.com/promocode?code=ConclaveDiscord">ConclaveDiscord</a>
        <a href="https://wiki.warframe.com/w/File:FRCommunityDiscordGlyph.png"></a>
        <a href="https://wiki.warframe.com/w/File:GermanDiscordGlyphW26.png"></a>
        <a href="https://warframe.com/promocode?code=GermanCommunityDiscord">GermanCommunityDiscord</a>
        <a href="https://wiki.warframe.com/w/File:KoreanCommunityDiscordGlyph.png"></a>
        <a href="https://wiki.warframe.com/w/File:RedditGlyphW11.png"></a>
        <a href="https://warframe.com/promocode?code=r/warframe">r/warframe</a>
        <a href="https://wiki.warframe.com/w/File:WarframeRunwayGlyph.png"></a>
        <a href="https://warframe.com/promocode?code=WarframeRunway">WarframeRunway</a>
        <a href="https://wiki.warframe.com/w/File:WarframeCommunityDiscordGlyphW9.png"></a>
        <a href="https://warframe.com/promocode?code=WarframeCommunityDiscord">WarframeCommunityDiscord</a>
        <a href="https://evil.example/promocode?code=FakeCommunityCode">FakeCommunityCode</a>
        """
        page = update_catalog.parse_wiki_document(html)
        self.assertEqual(
            set(page.community_codes),
            set(update_catalog.COMMUNITY_CODE_FALLBACKS),
        )
        self.assertNotIn(
            "https://wiki.warframe.com/w/FixtureCreator",
            page.community_links,
        )
        self.assertIn(
            "https://www.warframe.com/promocode?code=FixtureCreator",
            page.creator_links,
        )
        self.assertNotIn(
            "https://wiki.warframe.com/w/TopLevelCommunityGlyph",
            page.community_links,
        )
        self.assertNotIn(
            "https://evil.example/promocode?code=FakeCommunityCode",
            page.community_links,
        )
        self.assertNotIn(
            "https://wiki.warframe.com/w/File:WarframeWikiGlyph.png",
            page.community_links,
        )

        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        promo = _promo_page(
            active=(("CurrentTemporary", f"{today.isoformat()} to {future}"),)
        )
        catalog, history = self.run_update(_large_baseline(), promo, html)
        by_code = {item["code"]: item for item in catalog["records"]}
        self.assertEqual(
            history["events"][0]["verifiedCommunityCodes"],
            sorted(update_catalog.COMMUNITY_CODE_FALLBACKS, key=str.casefold),
        )
        for code in update_catalog.COMMUNITY_CODE_FALLBACKS:
            self.assertEqual(by_code[code]["category"], "community")
            self.assertEqual(by_code[code]["lastVerifiedAt"], today.isoformat())
            self.assertIn(
                {"name": "Warframe Wiki — Glyph / Community Glyphs", "url": update_catalog.GLYPH_URL},
                by_code[code]["sources"],
            )

    def test_community_parser_does_not_infer_codes_from_unstructured_page_text(self) -> None:
        html = """
        <h2>Community Glyphs</h2>
        <h3>Community Promo Codes</h3>
        <p>NewCommunityX</p>
        <ul><li>AnotherCommunityY</li></ul>
        <div><span>NestedCommunityZ</span></div>
        <p>100 communities each.</p>
        <h2>Creator Glyphs</h2>
        <ul><li><a href="https://www.warframe.com/promocode?code=FixtureCreator">FixtureCreator</a></li></ul>
        """
        page = update_catalog.parse_wiki_document(html)
        self.assertEqual(page.community_codes, [])
        self.assertEqual(
            {
                update_catalog.code_from_link(link)
                for link in page.community_links
            },
            set(),
        )

    def test_previous_community_parser_false_positives_are_removed(self) -> None:
        false_labels = sorted(update_catalog.COMMUNITY_NON_CODE_LABELS, key=str.casefold)
        records = _large_baseline(
            *(_record(code, category="community") for code in false_labels),
        )
        records.extend(
            _record(f"ExtraBaseline{i:03d}")
            for i in range(len(false_labels))
        )
        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        promo = _promo_page(
            active=(("CurrentTemporary", f"{today.isoformat()} to {future}"),)
        )
        glyphs = """
        <h2>Community Glyphs</h2>
        <p>BrazilCommunityDiscord</p>
        <p>100 communities each.</p>
        <h2>Creator Glyphs</h2>
        <ul><li><a href="https://www.warframe.com/promocode?code=FixtureCreator">FixtureCreator</a></li></ul>
        """
        catalog, history = self.run_update(records, promo, glyphs)
        codes = {item["code"].casefold() for item in catalog["records"]}
        for label in false_labels:
            self.assertNotIn(label.casefold(), codes)
        self.assertIn("brazilcommunitydiscord", codes)
        self.assertEqual(
            history["events"][0]["removedInvalidCommunityLabels"],
            false_labels,
        )

    def test_known_community_fallbacks_are_reverified_when_listed(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        community_codes = tuple(update_catalog.COMMUNITY_CODE_FALLBACKS)
        records = _large_baseline()
        promo = _promo_page(
            active=(("CurrentTemporary", f"{today.isoformat()} to {future}"),)
        )
        glyphs = _glyph_page(creators=("FixtureCreator",), community=community_codes)
        catalog, _ = self.run_update(records, promo, glyphs)
        community = next(
            item for item in catalog["records"] if item["code"] == "BrazilCommunityDiscord"
        )
        self.assertEqual(community["lastVerifiedAt"], today.isoformat())
        self.assertIn(
            {"name": "Warframe Wiki — Glyph / Community Glyphs", "url": update_catalog.GLYPH_URL},
            community["sources"],
        )

    def test_known_community_fallbacks_are_preserved(self) -> None:
        records = _large_baseline(
            _record("BrazilCommunityDiscord", category="creator"),
        )
        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        promo = _promo_page(
            active=(("CurrentTemporary", f"{today.isoformat()} to {future}"),)
        )
        catalog, _ = self.run_update(records, promo, _glyph_page(creators=("FixtureCreator",)))
        community = next(
            item for item in catalog["records"] if item["code"] == "BrazilCommunityDiscord"
        )
        self.assertEqual(community["category"], "community")
        self.assertIn(
            update_catalog.COMMUNITY_FALLBACK_SOURCE,
            community["sources"],
        )
        self.assertIn(
            "WarframeWiki",
            {item["code"] for item in catalog["records"]},
        )

    def test_global_glyphs_are_not_creators_and_non_glyph_rewards_are_removed(self) -> None:
        records = _large_baseline(
            _record("SPECIALEFFECT", category="creator"),
            _record("Golden", category="creator"),
            _record("CARRYTHEFIRE", category="creator"),
            _record("Parvos", category="creator"),
        )
        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        promo = _promo_page(
            active=(
                ("SPECIALEFFECT", "2026-12-01 to Indefinite"),
                ("Golden", "2026-12-01 to Indefinite"),
                ("CARRYTHEFIRE", "2026-10-01 to Indefinite"),
                ("CurrentTemporary", f"{today.isoformat()} to {future}"),
            ),
            non_glyph_active=(("Parvos", "2026-12-01 to Indefinite"),),
        )
        glyphs = _glyph_page(
            creators=("SPECIALEFFECT", "Golden", "CARRYTHEFIRE", "Parvos", "FixtureCreator"),
            community=("FreshCommunityCode", "CARRYTHEFIRE"),
        )
        catalog, history = self.run_update(records, promo, glyphs)
        updated = {item["code"].casefold(): item for item in catalog["records"]}

        for code in ("SPECIALEFFECT", "Golden", "CARRYTHEFIRE"):
            self.assertEqual(updated[code.casefold()]["category"], "permanent")
            self.assertEqual(updated[code.casefold()]["status"], "active")
        self.assertIsNone(updated["carrythefire"]["expiresAt"])
        self.assertNotIn("CARRYTHEFIRE", {
            item["code"] for item in catalog["records"] if item["category"] == "community"
        }, "A global Promo Codes entry must remain permanent even if it appears under Community Glyphs")
        self.assertEqual(updated["parvos"]["catalogType"], "items")
        self.assertEqual(updated["parvos"]["category"], "permanent")
        self.assertEqual(updated["parvos"]["rewards"], [])
        self.assertEqual(updated["freshcommunitycode"]["category"], "community")
        self.assertEqual(
            history["events"][0]["removedNonGlyph"],
            ["Parvos"],
        )

    def test_item_reward_extractor_handles_temporary_permanent_expired_and_mixed_codes(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        page = update_catalog.parse_wiki_document(_item_promo_page(
            active=(
                ("KULLERVO-PRIME", "Display; Captura Scene", "Kullervo Prime", "2026-12-09 to 2026-12-31",
                 "Brothers In Arms Prime Display, Kullervo's Hold Captura Scene"),
                ("Parvos", "Decoration", "", "", "Adds Golden Hand decoration"),
                ("Pride2026", "Glyph; Displays", "Pride Year 2026", "2026-07-01 to 2027-05-31",
                 "Pride Lotus Symbol Glyph, Pride Frame Display, Pride Qorvex Fusion Display"),
            ),
            inactive=(
                ("QTCC10kBundle", "Glyph; Decoration", "Quest to Conquer Cancer", "",
                 "Display Glyph, Bird 3 Floof, Conquera Glyph 7"),
            ),
        ))
        records: list[dict] = []
        verified = update_catalog.update_item_records(page, records, {}, today)
        by_code = {item["code"]: item for item in records}

        self.assertEqual(verified, {"kullervo-prime", "parvos", "pride2026", "qtcc10kbundle"})
        self.assertEqual(by_code["KULLERVO-PRIME"]["category"], "temporary")
        self.assertEqual(by_code["KULLERVO-PRIME"]["expiresAt"], "2026-12-31")
        self.assertEqual(by_code["KULLERVO-PRIME"]["rewards"], [
            "Brothers In Arms Prime Display", "Kullervo's Hold Captura Scene"
        ])
        self.assertEqual(by_code["Parvos"]["category"], "permanent")
        self.assertEqual(by_code["Parvos"]["rewards"], ["Adds Golden Hand decoration"])
        self.assertEqual(by_code["Pride2026"]["category"], "temporary")
        self.assertEqual(by_code["Pride2026"]["rewards"], [
            "Pride Lotus Symbol Glyph", "Pride Frame Display", "Pride Qorvex Fusion Display"
        ])
        self.assertEqual(by_code["QTCC10kBundle"]["status"], "expired")
        self.assertEqual(by_code["QTCC10kBundle"]["category"], "temporary")
        self.assertEqual(by_code["QTCC10kBundle"]["catalogType"], "items")

    def test_item_refresh_preserves_rewards_confirmed_by_another_source(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        official_scene = "Kullervo's Hold Captura Scene"
        record = {
            "code": "KULLERVO-PRIME",
            "catalogType": "items",
            "category": "temporary",
            "status": "active",
            "expiresAt": "2026-12-31",
            "type": "Display; Captura Scene",
            "context": "Kullervo Prime",
            "rewards": [official_scene],
            "sources": [{
                "name": "Warframe — Tau Events",
                "url": "https://www.warframe.com/en/tau/events",
            }],
        }
        records = [record]
        by_code = {record["code"].casefold(): record}
        page = update_catalog.parse_wiki_document(_item_promo_page(
            active=(("KULLERVO-PRIME", "Display", "Kullervo Prime",
                     "2026-12-09 to 2026-12-31", "Brothers In Arms Prime Display by Kirdy"),)
        ))

        update_catalog.update_item_records(page, records, by_code, today)

        self.assertEqual(
            by_code["kullervo-prime"]["rewards"],
            ["Kullervo's Hold Captura Scene", "Brothers In Arms Prime Display by Kirdy"],
        )
        self.assertEqual(
            by_code["kullervo-prime"]["sources"][0]["url"],
            "https://www.warframe.com/en/tau/events",
        )
        self.assertEqual(len(by_code["kullervo-prime"]["sources"]), 2)

    def test_item_reward_extractor_keeps_pure_glyph_codes_in_glyph_category(self) -> None:
        self.assertFalse(update_catalog.is_item_reward_row("Glyph", "Special Effect Glyph"))
        self.assertFalse(update_catalog.is_item_reward_row("Glyph", "Golden Parvos Glyph"))
        self.assertTrue(update_catalog.is_item_reward_row(
            "Glyph; Displays",
            "Pride Lotus Symbol Glyph, Pride Frame Display",
        ))
        self.assertTrue(update_catalog.is_item_reward_row("Decoration", "Golden Hand decoration"))

    def test_parser_separates_adjacent_wiki_links_in_a_single_code_cell(self) -> None:
        html = """
        <h2>Active Codes</h2>
        <table><thead><tr><th>Code</th><th>Type</th><th>Context</th>
        <th>Dates Active</th><th>Reward(s)</th></tr></thead><tbody>
        <tr><td><a href="/w/Old_Peace">OLDPEACE-QQKXJ</a><a href="/w/Old_Peace">OLDPEACE-UAH6A</a></td>
        <td></td><td>The Old Peace promo</td><td>2025-12-10 to 2026-02-04</td>
        <td>Nikana, Nikana Dax Skin, Dax Portrait</td></tr>
        </tbody></table>
        <h2>Inactive Codes</h2>
        <table><thead><tr><th>Code</th><th>Type</th><th>Dates Active</th></tr></thead><tbody></tbody></table>
        """
        page = update_catalog.parse_wiki_document(html)
        row = next(row for row in page.rows if row["section"] == "active codes")
        codes = update_catalog.codes_from_cell(row["cells"][0], allow_plain_text=True)
        self.assertEqual(codes, ["OLDPEACE-QQKXJ", "OLDPEACE-UAH6A"])
        self.assertTrue(update_catalog.is_item_reward_row("", row["cells"][4]["text"]))
        self.assertEqual(
            update_catalog.split_reward_items(row["cells"][4]["text"]),
            ["Nikana", "Nikana Dax Skin", "Dax Portrait"],
        )

    def test_blank_type_item_rewards_receive_a_safe_type_label(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        page = update_catalog.parse_wiki_document(_item_promo_page(
            active=(("FixtureOldPeace", "", "The Old Peace promo", "2025-12-10 to 2026-02-04",
                     "Nikana, Nikana Dax Skin, Dax Portrait"),)
        ))
        records: list[dict] = []
        update_catalog.update_item_records(page, records, {}, today)
        record = records[0]
        self.assertEqual(record["catalogType"], "items")
        self.assertEqual(record["type"], "Items")
        self.assertEqual(record["status"], "expired")

    def test_item_code_cell_can_contain_multiple_official_codes(self) -> None:
        cell = {
            "text": "OLDPEACE-QQKXJ OLDPEACE-UAH6A",
            "links": [
                "https://www.warframe.com/promocode?code=OLDPEACE-QQKXJ",
                "https://www.warframe.com/promocode?code=OLDPEACE-UAH6A",
            ],
        }
        self.assertEqual(
            update_catalog.codes_from_cell(cell),
            ["OLDPEACE-QQKXJ", "OLDPEACE-UAH6A"],
        )
        self.assertEqual(
            update_catalog.split_reward_items("Nikana, Nikana Dax Skin, Dax Portrait"),
            ["Nikana", "Nikana Dax Skin", "Dax Portrait"],
        )

    def test_item_reward_extraction_rejects_truncated_existing_set(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        old_records = [
            {
                "code": code, "catalogType": "items", "category": "temporary",
                "status": "active", "expiresAt": None, "rewards": [],
                "sources": [{"name": "Wiki", "url": update_catalog.PROMO_URL}],
            }
            for code in ("KnownItemA", "KnownItemB", "KnownItemC", "KnownItemD")
        ]
        by_code = {item["code"].casefold(): item for item in old_records}
        page = update_catalog.parse_wiki_document(_item_promo_page(
            active=(("KnownItemA", "Decoration", "", "", "A decoration"),)
        ))
        with self.assertRaisesRegex(RuntimeError, "Item-code extraction appears truncated"):
            update_catalog.update_item_records(page, old_records, by_code, today)

    def test_truncated_creator_source_is_rejected_against_previous_catalog(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        records = _large_baseline()
        for item in records:
            item["sources"] = [{"name": "Warframe Wiki — Glyph / Creator Glyphs", "url": update_catalog.GLYPH_URL}]
        promo = _promo_page(active=(("CurrentTemporary", f"{today.isoformat()} to {future}"),))
        glyphs = _glyph_page(creators=("OnlyOneCreatorSurvived",))
        with self.assertRaisesRegex(RuntimeError, "looks truncated"):
            self.run_update(records, promo, glyphs)

    def test_impossible_date_does_not_abort_other_valid_rows(self) -> None:
        today = dt.datetime.now(dt.timezone.utc).date()
        future = (today + dt.timedelta(days=7)).isoformat()
        promo = _promo_page(active=(
            ("BrokenDateGlyph", "2026-13-01 to 2026-14-01"),
            ("CurrentTemporary", f"{today.isoformat()} to {future}"),
        ))
        glyphs = _glyph_page(creators=("FixtureCreator",))
        catalog, _ = self.run_update(_large_baseline(), promo, glyphs)
        self.assertIn("CurrentTemporary", {item["code"] for item in catalog["records"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
