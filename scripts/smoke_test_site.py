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

PREVIOUS_CATEGORY_LABELS = {
    "en": "Previous category",
    "zh": "上一个分类",
    "hi": "पिछली श्रेणी",
    "es": "Categoría anterior",
    "fr": "Catégorie précédente",
    "ar": "الفئة السابقة",
    "bn": "আগের বিভাগ",
    "pt": "Categoria anterior",
    "ru": "Предыдущая категория",
    "ja": "前のカテゴリー",
}
NEXT_CATEGORY_LABELS = {
    "en": "Next category",
    "zh": "下一个分类",
    "hi": "अगली श्रेणी",
    "es": "Categoría siguiente",
    "fr": "Catégorie suivante",
    "ar": "الفئة التالية",
    "bn": "পরের বিভাগ",
    "pt": "Próxima categoria",
    "ru": "Следующая категория",
    "ja": "次のカテゴリー",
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
            page.emulate_media(reduced_motion="reduce")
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
            assert page.locator("#stats").locator("xpath=..").get_attribute("class") == "header-meta"
            assert page.locator("#lastUpdated").locator("xpath=..").get_attribute("class") == "header-meta"
            assert page.locator("#categoryStepper").locator("xpath=..").get_attribute("class") == "controls-bar"
            assert page.locator("#currentCategory").get_attribute("aria-live") == "polite"
            assert page.locator("#currentCategory").get_attribute("class") == "category-stepper-current"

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
                assert page.locator("#previousCategory").get_attribute("aria-label") == PREVIOUS_CATEGORY_LABELS[language]
                assert page.locator("#nextCategory").get_attribute("aria-label") == NEXT_CATEGORY_LABELS[language]
                assert page.locator("#backToTop").get_attribute("aria-label") == BACK_TO_TOP_LABELS[language]

                for width in (1440, 375, 320):
                    page.set_viewport_size({"width": width, "height": 900})
                    page.wait_for_timeout(40)
                    metrics = page.evaluate("""() => {
                      const viewport = window.innerWidth;
                      const overflow = [...document.querySelectorAll(
                        '.official-link, .info-pill, .controls-bar, .category-stepper, .category-stepper-button, .category-stepper-current, .card, .btn, .back-to-top'
                      )].filter(element => {
                        const rect = element.getBoundingClientRect();
                        return rect.left < -1 || rect.right > viewport + 1;
                      });
                      const search = document.querySelector('#search').getBoundingClientRect();
                      const language = document.querySelector('#langSelect').getBoundingClientRect();
                      const controls = document.querySelector('.controls-bar');
                      const controlsRect = controls.getBoundingClientRect();
                      const controlsStyle = getComputedStyle(controls);
                      const stepper = document.querySelector('#categoryStepper').getBoundingClientRect();
                      const button = document.querySelector('#previousCategory');
                      return {
                        viewport,
                        documentWidth: document.documentElement.scrollWidth,
                        overflow: overflow.slice(0, 5).map(element => ({
                          selector: element.className,
                          left: element.getBoundingClientRect().left,
                          right: element.getBoundingClientRect().right
                        })),
                        searchBottom: search.bottom,
                        languageTop: language.top,
                        languageBottom: language.bottom,
                        stepperTop: stepper.top,
                        stepperBottom: stepper.bottom,
                        stepperRight: stepper.right,
                        controlsInnerRight: controlsRect.right
                          - parseFloat(controlsStyle.borderRightWidth)
                          - parseFloat(controlsStyle.paddingRight),
                        buttonBorderRadius: getComputedStyle(button).borderRadius,
                        stepperDisplay: getComputedStyle(document.querySelector('#categoryStepper')).display,
                        categoryLabelPosition: getComputedStyle(document.querySelector('#currentCategory')).position,
                        categoryLabelWidth: document.querySelector('#currentCategory').getBoundingClientRect().width,
                        categoryLabelHeight: document.querySelector('#currentCategory').getBoundingClientRect().height,
                        stepperButtons: [...document.querySelectorAll('#categoryStepper button')].map(el => ({
                          left: el.getBoundingClientRect().left,
                          right: el.getBoundingClientRect().right
                        }))
                      };
                    }""")
                    assert metrics["documentWidth"] <= width + 1, (
                        f"{language} at {width}px: document overflow {metrics}"
                    )
                    assert not metrics["overflow"], (
                        f"{language} at {width}px: component overflow {metrics}"
                    )
                    assert abs(metrics["stepperRight"] - metrics["controlsInnerRight"]) <= 2, (
                        f"{language} at {width}px: category arrows are not at the far right edge of the floating bar: {metrics}"
                    )
                    if width <= 640:
                        assert metrics["searchBottom"] <= metrics["languageTop"] + 2, (
                            f"{language} at {width}px: search and secondary controls are not in two separate rows: {metrics}"
                        )
                        assert abs(metrics["languageTop"] - metrics["stepperTop"]) <= 2, (
                            f"{language} at {width}px: language and category arrows are not aligned: {metrics}"
                        )
                    assert metrics["buttonBorderRadius"] == "9px", (
                        f"{language} at {width}px: category arrows are not square-style buttons: {metrics}"
                    )
                    assert metrics["categoryLabelPosition"] == "absolute", (
                        f"{language} at {width}px: category label is still in the visual layout: {metrics}"
                    )
                    assert metrics["categoryLabelWidth"] <= 1 and metrics["categoryLabelHeight"] <= 1, (
                        f"{language} at {width}px: category label still occupies visible layout space: {metrics}"
                    )
                    assert len(metrics["stepperButtons"]) == 2, (
                        f"{language} at {width}px: expected only the two navigation arrows: {metrics}"
                    )
                    assert metrics["stepperButtons"][1]["left"] - metrics["stepperButtons"][0]["right"] <= 8, (
                        f"{language} at {width}px: category arrows are not directly adjacent: {metrics}"
                    )

            assert page.locator("#list article.card").count() == EXPECTED_COUNT
            assert not errors, f"JavaScript runtime errors: {errors}"
            assert not console_errors, f"Browser console errors: {console_errors}"
            assert not failed_requests, f"Failed network requests: {failed_requests}"

            # Reset the viewport after the translation/responsive matrix.
            page.set_viewport_size({"width": 1440, "height": 1000})

            # Return to English for deterministic category-heading assertions.
            page.locator("#langSelect").select_option("en")

            # Category arrows move one section at a time and update the active label.
            stepper = page.locator("#categoryStepper")
            previous_button = page.locator("#previousCategory")
            next_button = page.locator("#nextCategory")
            current_category = page.locator("#currentCategory")
            assert stepper.is_visible(), "Category stepper is not visible when multiple sections exist"
            assert (current_category.text_content() or "").strip() == "Temporary Promo Codes"
            assert previous_button.is_disabled(), "Previous arrow should be disabled at the first category"
            assert not next_button.is_disabled(), "Next arrow should be enabled at the first category"
            next_button.click()
            page.wait_for_function("document.querySelector('#currentCategory').textContent === 'Content Creator Glyphs'")
            assert not previous_button.is_disabled()
            next_button.click()
            page.wait_for_function("document.querySelector('#currentCategory').textContent === 'Community Glyphs'")
            next_button.click()
            page.wait_for_function("document.querySelector('#currentCategory').textContent === 'Expired Promo Codes'")
            assert next_button.is_disabled(), "Next arrow should be disabled at the last category"
            previous_button.click()
            page.wait_for_function("document.querySelector('#currentCategory').textContent === 'Community Glyphs'")

            # The floating top button appears only after scrolling and returns to the top.
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_function("document.querySelector('#backToTop').classList.contains('is-visible')")
            assert page.locator("#backToTop").is_visible()
            page.locator("#backToTop").click()
            page.wait_for_function("window.scrollY < 10")
            page.wait_for_function("getComputedStyle(document.querySelector('#backToTop')).visibility === 'hidden'")
            assert not page.locator("#backToTop").is_visible()

            # A search result in one category hides the category arrows.
            page.locator("#search").fill("Pride2026")
            assert page.locator("#list article.card").count() == 1, (
                "Search did not filter the catalog"
            )
            assert page.locator("#categoryStepper").is_hidden()

            # Mobile keeps the same compact up/down category controls.
            page.set_viewport_size({"width": 375, "height": 900})
            page.locator("#search").fill("")
            assert page.locator("#categoryStepper").is_visible()
            assert page.locator("#previousCategory").is_disabled()
            page.locator("#nextCategory").click()
            page.wait_for_function("document.querySelector('#currentCategory').textContent === 'Content Creator Glyphs'")
            page.locator("#previousCategory").click()
            page.wait_for_function("document.querySelector('#currentCategory').textContent === 'Temporary Promo Codes'")

            browser.close()
            print(
                f"Browser smoke test passed: {EXPECTED_COUNT} cards, 10 languages, "
                "two visible category arrows with screen-reader-only active category, "
                "back-to-top, desktop 1440px and mobile 375px/320px, search, no JS errors."
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    main()
