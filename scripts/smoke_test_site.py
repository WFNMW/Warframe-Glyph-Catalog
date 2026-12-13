#!/usr/bin/env python3
"""Browser-level smoke tests for the deployed static catalog."""
from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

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

NAV_CATEGORY_LABELS = {
    "en": "Categories",
    "zh": "分类",
    "hi": "श्रेणियाँ",
    "es": "Categorías",
    "fr": "Catégories",
    "ar": "الفئات",
    "bn": "বিভাগ",
    "pt": "Categorias",
    "ru": "Категории",
    "ja": "カテゴリー",
}
BACK_TO_TOP_LABELS = {
    "en": "Back to top",
    "zh": "返回顶部",
    "hi": "ऊपर जाएँ",
    "es": "Volver arriba",
    "fr": "Retour en haut",
    "ar": "العودة إلى الأعلى",
    "bn": "উপরে ফিরে যান",
    "pt": "Voltar ao topo",
    "ru": "Наверх",
    "ja": "トップへ戻る",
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
    console_errors: list[str] = []
    failed_requests: list[str] = []
    catalog_responses: list[dict[str, object]] = []

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
            page.on("requestfailed", lambda request: failed_requests.append(
                f"{request.url}: {request.failure}"
            ) if "wiki.warframe.com" not in request.url else None)
            page.on("response", lambda response: catalog_responses.append({
                "url": response.url,
                "status": response.status
            }) if "glyphs.json" in response.url else None)

            # Keep the browser test deterministic without producing failed-resource
            # console messages: return an empty Wiki image index and a valid 1px SVG.
            page.route(
                "https://wiki.warframe.com/api.php**",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body='{"query":{"pages":{}}}',
                ),
            )
            page.route(
                "https://wiki.warframe.com/images/**",
                lambda route: route.fulfill(
                    status=200,
                    content_type="image/svg+xml",
                    body='<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"></svg>',
                ),
            )

            base_url = f"http://127.0.0.1:{server.server_port}/"
            response = page.goto(base_url, wait_until="domcontentloaded")
            assert response and response.status == 200, "index.html did not return HTTP 200"

            try:
                page.wait_for_function(
                    "(expected) => document.querySelectorAll('#list article.card').length === expected",
                    arg=EXPECTED_COUNT,
                    timeout=20000,
                )
            except PlaywrightTimeoutError as error:
                diagnostics = page.evaluate("""() => ({
                  stats: document.querySelector('#stats')?.textContent,
                  lastUpdated: document.querySelector('#lastUpdated')?.textContent,
                  cardCount: document.querySelectorAll('#list article.card').length,
                  headings: [...document.querySelectorAll('#list h2')].map(x => x.textContent),
                  listText: document.querySelector('#list')?.innerText?.slice(0, 1000),
                  loadingState: document.querySelector('#loadingState')?.outerHTML,
                  listHtml: document.querySelector('#list')?.innerHTML?.slice(0, 2000)
                })""")
                raise AssertionError(
                    "Catalog rendering timed out. "
                    + json.dumps({
                        "diagnostics": diagnostics,
                        "pageErrors": errors,
                        "consoleErrors": console_errors,
                        "failedRequests": failed_requests[:20],
                        "catalogResponses": catalog_responses
                    }, ensure_ascii=False)
                ) from error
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
                assert page.locator("#categoryNavLabel").text_content().strip() == NAV_CATEGORY_LABELS[language]
                assert page.locator("#categoryNav").get_attribute("aria-label") == NAV_CATEGORY_LABELS[language]
                assert page.locator("#backToTop").get_attribute("aria-label") == BACK_TO_TOP_LABELS[language]

                for width in (1440, 375, 320):
                    page.set_viewport_size({"width": width, "height": 900})
                    page.wait_for_timeout(40)
                    metrics = page.evaluate("""() => {
                      const viewport = window.innerWidth;
                      const overflow = [...document.querySelectorAll(
                        '.official-link, .info-pill, .controls-bar, .category-nav, .category-nav-button, .category-nav-select, .card, .btn, .back-to-top'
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
            assert not console_errors, f"Browser console errors: {console_errors}"
            assert not failed_requests, f"Failed network requests: {failed_requests}"

            # Reset the viewport after the translation/responsive matrix.
            page.set_viewport_size({"width": 1440, "height": 1000})

            # Desktop category shortcuts scroll to the matching section.
            assert page.locator("#categoryNavButtons .category-nav-button").count() >= 3
            creator_button = page.locator('#categoryNavButtons .category-nav-button[data-target-id="category-creator"]')
            assert creator_button.count() == 1, "Creator category shortcut is missing"
            creator_button.click()
            page.wait_for_function(
                "document.querySelector('#category-creator') && document.querySelector('#category-creator').getBoundingClientRect().top <= 240"
            )
            assert creator_button.get_attribute("aria-current") == "location"

            # The floating top button appears only after scrolling and returns to the top.
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_function("document.querySelector('#backToTop').classList.contains('is-visible')")
            assert page.locator("#backToTop").is_visible()
            page.locator("#backToTop").click()
            page.wait_for_function("window.scrollY < 10")
            assert not page.locator("#backToTop").is_visible()

            # Verify the search field still filters after changing languages.
            page.locator("#search").fill("Pride2026")
            assert page.locator("#list article.card").count() == 1, (
                "Search did not filter the catalog"
            )
            assert page.locator("#categoryNavButtons .category-nav-button").count() == 1

            # Mobile uses a compact category selector instead of a row of buttons.
            page.set_viewport_size({"width": 375, "height": 900})
            page.locator("#search").fill("")
            mobile_select = page.locator("#categoryNavSelect")
            assert mobile_select.is_visible(), "Mobile category selector is not visible"
            assert not page.locator("#categoryNavButtons").is_visible()
            mobile_select.select_option("category-community")
            page.wait_for_function(
                "document.querySelector('#category-community') && document.querySelector('#category-community').getBoundingClientRect().top <= 260"
            )
            assert mobile_select.input_value() == "category-community"

            browser.close()
            print(
                f"Browser smoke test passed: {EXPECTED_COUNT} cards, 10 languages, "
                "category navigation, back-to-top, desktop 1440px and mobile 375px/320px, search, no JS errors."
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    main()
