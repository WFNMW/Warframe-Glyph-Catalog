#!/usr/bin/env python3
"""Browser-level smoke tests for the deployed static catalog."""
from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "data" / "glyphs.json").read_text(encoding="utf-8"))
EXPECTED_COUNT = len(CATALOG["records"])

COPY_LABELS = {
    "en": "Copy",
    "zh": "复制",
    "hi": "कॉपी करें",
    "es": "Copiar",
    "fr": "Copier",
    "ar": "نسخ",
    "bn": "কপি",
    "pt": "Copiar",
    "ru": "Копировать",
    "ja": "コピー",
}
REDEEM_LABELS = {
    "en": "Redeem",
    "zh": "兑换",
    "hi": "रिडीम करें",
    "es": "Canjear",
    "fr": "Utiliser",
    "ar": "استرداد",
    "bn": "রিডিম",
    "pt": "Resgatar",
    "ru": "Активировать",
    "ja": "引き換え",
}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


def main() -> None:
    handler = partial(QuietHandler, directory=str(ROOT))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    errors: list[str] = []

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("pageerror", lambda error: errors.append(str(error)))

            # Images are not needed to verify catalog rendering. Abort external Wiki
            # requests so the test is deterministic and does not depend on image CDN.
            page.route("https://wiki.warframe.com/**", lambda route: route.abort())

            base_url = f"http://127.0.0.1:{server.server_port}/"
            response = page.goto(base_url, wait_until="domcontentloaded")
            assert response and response.status == 200, "index.html did not return HTTP 200"

            page.wait_for_function(
                "(expected) => document.querySelectorAll('#list article.card').length === expected",
                arg=EXPECTED_COUNT,
                timeout=20000,
            )
            assert page.locator("#stats").inner_text().strip(), "Catalog count is blank"
            assert "unavailable" not in page.locator("#stats").inner_text().lower()

            language_count = page.locator("#langSelect option").count()
            assert language_count == 10, f"Expected 10 languages, found {language_count}"

            # All ten translated action labels must fit without horizontal overflow.
            for language, copy_label in COPY_LABELS.items():
                page.locator("#langSelect").select_option(language)
                page.wait_for_timeout(50)
                actual_copy = page.locator(".card .copy-btn").first.inner_text().strip()
                actual_redeem = page.locator(".card .redeem-btn").first.inner_text().strip()
                assert actual_copy == copy_label, (
                    f"{language}: copy label mismatch: {actual_copy!r}"
                )
                assert actual_redeem == REDEEM_LABELS[language], (
                    f"{language}: redeem label mismatch: {actual_redeem!r}"
                )

                for width in (1440, 375, 320):
                    page.set_viewport_size({"width": width, "height": 900})
                    page.wait_for_timeout(40)
                    metrics = page.evaluate("""() => {
                      const viewport = window.innerWidth;
                      const overflow = [...document.querySelectorAll(
                        '.official-link, .info-pill, .controls-bar, .card, .btn'
                      )].filter(element => {
                        const rect = element.getBoundingClientRect();
                        return rect.left < -1 || rect.right > viewport + 1;
                      });
                      return {
                        viewport,
                        documentWidth: document.documentElement.scrollWidth,
                        overflow: overflow.slice(0, 5).map(element => ({
                          selector: element.className,
                          left: element.getBoundingClientRect().left,
                          right: element.getBoundingClientRect().right
                        }))
                      };
                    }""")
                    assert metrics["documentWidth"] <= width + 1, (
                        f"{language} at {width}px: document overflow {metrics}"
                    )
                    assert not metrics["overflow"], (
                        f"{language} at {width}px: component overflow {metrics}"
                    )

            assert page.locator("#list article.card").count() == EXPECTED_COUNT
            assert not errors, f"JavaScript runtime errors: {errors}"

            # Verify the search field still filters after changing languages.
            page.locator("#search").fill("Pride2026")
            assert page.locator("#list article.card").count() == 1, (
                "Search did not filter the catalog"
            )

            browser.close()
            print(
                f"Browser smoke test passed: {EXPECTED_COUNT} cards, 10 languages, "
                "desktop 1440px and mobile 375px/320px, search, no JS errors."
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    main()
