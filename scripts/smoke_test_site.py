#!/usr/bin/env python3
"""Browser-level smoke tests for the deployed static catalog."""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "data" / "glyphs.json").read_text(encoding="utf-8"))
GLYPH_EXPECTED_COUNT = sum(item.get("catalogType") != "items" for item in CATALOG["records"])
ITEM_EXPECTED_COUNT = sum(item.get("catalogType") == "items" for item in CATALOG["records"])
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

CATALOG_CATEGORY_LABELS = {
    "en": {"group": "Catalog categories", "glyphs": "Glyphs", "items": "Items", "switch_to_items": "Go to item codes"},
    "zh": {"group": "目录类别", "glyphs": "浮印", "items": "道具", "switch_to_items": "前往道具代码"},
    "hi": {"group": "कैटलॉग श्रेणियाँ", "glyphs": "ग्लिफ़", "items": "आइटम", "switch_to_items": "आइटम कोड पर जाएँ"},
    "es": {"group": "Categorías del catálogo", "glyphs": "Glifos", "items": "Objetos", "switch_to_items": "Ir a los códigos de objetos"},
    "fr": {"group": "Catégories du catalogue", "glyphs": "Glyphes", "items": "Objets", "switch_to_items": "Voir les codes d’objets"},
    "ar": {"group": "فئات الكتالوج", "glyphs": "الرموز", "items": "العناصر", "switch_to_items": "الانتقال إلى أكواد العناصر"},
    "bn": {"group": "ক্যাটালগের বিভাগ", "glyphs": "গ্লিফ", "items": "আইটেম", "switch_to_items": "আইটেম কোডে যান"},
    "pt": {"group": "Categorias do catálogo", "glyphs": "Glifos", "items": "Itens", "switch_to_items": "Ir para os códigos de itens"},
    "ru": {"group": "Категории каталога", "glyphs": "Глифы", "items": "Предметы", "switch_to_items": "Перейти к кодам предметов"},
    "ja": {"group": "カタログのカテゴリ", "glyphs": "グリフ", "items": "アイテム", "switch_to_items": "アイテムコードへ移動"},
}

GLYPH_SIZE_LABELS = {
    "en": {"group": "Glyph display size", "small": "Small glyphs", "medium": "Medium glyphs", "large": "Large glyphs"},
    "zh": {"group": "浮印大小", "small": "小型浮印", "medium": "中型浮印", "large": "大型浮印"},
    "hi": {"group": "ग्लिफ़ आकार", "small": "छोटे ग्लिफ़", "medium": "मध्यम ग्लिफ़", "large": "बड़े ग्लिफ़"},
    "es": {"group": "Tamaño de glifos", "small": "Glifos pequeños", "medium": "Glifos medianos", "large": "Glifos grandes"},
    "fr": {"group": "Taille des glyphes", "small": "Petits glyphes", "medium": "Glyphes moyens", "large": "Grands glyphes"},
    "ar": {"group": "حجم الرموز", "small": "رموز صغيرة", "medium": "رموز متوسطة", "large": "رموز كبيرة"},
    "bn": {"group": "গ্লিফের আকার", "small": "ছোট গ্লিফ", "medium": "মাঝারি গ্লিফ", "large": "বড় গ্লিফ"},
    "pt": {"group": "Tamanho dos glifos", "small": "Glifos pequenos", "medium": "Glifos médios", "large": "Glifos grandes"},
    "ru": {"group": "Размер глифов", "small": "Маленькие глифы", "medium": "Средние глифы", "large": "Большие глифы"},
    "ja": {"group": "グリフサイズ", "small": "小さいグリフ", "medium": "中サイズのグリフ", "large": "大きいグリフ"},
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
                    arg=GLYPH_EXPECTED_COUNT,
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
            assert page.locator("#search").get_attribute("aria-label") == page.locator("#search").get_attribute("placeholder"), "Search field must have a descriptive accessible name"
            assert page.locator("#clearSearch").get_attribute("aria-label") == page.locator("#clearSearch").get_attribute("title"), "Clear-search button must have a descriptive accessible name"
            assert page.locator("#stats").locator("xpath=..").get_attribute("class") == "header-meta"
            assert page.locator("#lastUpdated").locator("xpath=..").get_attribute("class") == "header-meta"
            assert page.locator("#categoryStepper").locator("xpath=..").get_attribute("class") == "controls-bar"
            assert page.locator("#currentCategory").get_attribute("aria-live") == "polite"
            assert page.locator("#currentCategory").get_attribute("class") == "category-stepper-current"
            assert page.locator("#glyphSizeControl").is_visible(), "Floating glyph size control is missing"
            assert page.locator("#glyphSizeControl [data-size]").count() == 3, "Expected small, medium, and large controls"
            assert page.locator("body").get_attribute("data-glyph-size") == "medium", "Medium must be the default glyph size"
            assert page.locator("#glyphSizeControl").get_attribute("aria-label") == GLYPH_SIZE_LABELS["en"]["group"]

            # Compact main category tabs sit below the header and remain separate from floating controls.
            assert page.locator("#catalogTabs").is_visible()
            assert page.locator("#glyphsTab").inner_text().strip() == "Glyphs"
            assert page.locator("#itemsTab").inner_text().strip() == "Items"
            assert page.locator("#glyphsTab").get_attribute("aria-pressed") == "true"
            assert page.locator("#itemsTab").get_attribute("aria-pressed") == "false"
            assert page.locator("#catalogSwitch").is_visible()
            assert page.locator("#catalogSwitch").inner_text().strip() == "›"
            tab_layout = page.evaluate("""() => ({
              header: document.querySelector("header").getBoundingClientRect(),
              tabs: document.querySelector("#catalogTabs").getBoundingClientRect(),
              position: getComputedStyle(document.querySelector("#catalogTabs")).position,
              buttons: [...document.querySelectorAll(".catalog-tab")].map(el => el.getBoundingClientRect())
            })""")
            assert tab_layout["position"] == "static"
            assert tab_layout["tabs"]["top"] >= tab_layout["header"]["bottom"]
            assert max(box["height"] for box in tab_layout["buttons"]) <= 40

            # Both the compact tabs and the floating directional arrow switch the main category.
            page.locator("#itemsTab").click()
            assert page.locator("#itemsTab").get_attribute("aria-pressed") == "true"
            assert page.locator("#glyphsTab").get_attribute("aria-pressed") == "false"
            assert page.locator("#catalogSwitch").inner_text().strip() == "‹"
            assert page.locator("#catalogSwitch").get_attribute("aria-label") == "Go to glyph codes"
            assert page.locator("#list article.card").count() == ITEM_EXPECTED_COUNT
            assert page.locator("#categoryStepper").is_visible()

            # Item codes share the same card controls and expose the complete reward list.
            pride_card = page.locator("#list article[data-code='Pride2026']")
            assert pride_card.locator(".item-placeholder").count() == 1
            assert pride_card.locator(".reward-details-btn").count() == 1
            assert pride_card.locator(".copy-btn").count() == 1
            assert pride_card.locator(".redeem-btn").count() == 1
            assert pride_card.locator(".wiki-btn").get_attribute("href") == "https://wiki.warframe.com/w/Promo_Codes#Active_Codes"
            assert pride_card.locator(".actions > *").count() == 3
            pride_card.locator(".reward-details-btn").click()
            assert page.locator("#rewardModal").is_visible()
            assert page.locator("#rewardModalList").inner_text().count("Pride") >= 2
            page.locator("#rewardModalClose").click()
            assert page.locator("#rewardModal").is_hidden()

            kullervo_card = page.locator("#list article[data-code='KULLERVO-PRIME']")
            assert kullervo_card.locator(".reward-details-btn").count() == 1
            kullervo_card.locator(".reward-details-btn").click()
            assert "Brothers In Arms Prime Display" in page.locator("#rewardModalList").inner_text()
            assert "Kullervo's Hold Captura Scene" in page.locator("#rewardModalList").inner_text()
            page.keyboard.press("Escape")
            assert page.locator("#rewardModal").is_hidden()

            parvos_card = page.locator("#list article[data-code='Parvos']")
            assert parvos_card.locator(".copy-btn").count() == 1
            assert parvos_card.locator(".wiki-btn").count() == 1
            assert parvos_card.locator(".reward-details-btn").count() == 1

            for expired_item_code in ("QTCC5kReward", "QTCC10kBundle"):
                expired_item = page.locator(f"#list article[data-code='{expired_item_code}']")
                assert expired_item.locator(".copy-btn").count() == 0
                assert expired_item.locator(".redeem-btn").count() == 0
                assert expired_item.locator(".wiki-btn").count() == 1

            # Searching by a reward name should find its associated promo code.
            page.locator("#search").fill("Pride Frame Display")
            assert page.locator("#list article.card").count() == 1
            assert page.locator("#list article.card").get_attribute("data-code") == "Pride2026"
            page.locator("#search").fill("")

            page.locator("#catalogSwitch").click()
            page.wait_for_function("(expected) => document.querySelectorAll('#list article.card').length === expected", arg=GLYPH_EXPECTED_COUNT)

            # A rejected clipboard API plus a failed legacy fallback must never show success.
            first_card = page.locator(".card").first
            first_code = first_card.get_attribute("data-code")
            first_copy = first_card.locator(".copy-btn")
            first_redeem = first_card.locator(".redeem-btn")
            assert first_copy.get_attribute("aria-label") == f"Copy: {first_code}", "Copy button must identify its glyph code"
            assert first_redeem.get_attribute("aria-label") == f"Redeem: {first_code}", "Redeem link must identify its glyph code"
            page.evaluate("""() => {
              Object.defineProperty(navigator, "clipboard", {
                configurable: true,
                value: { writeText: () => Promise.reject(new Error("permission denied")) }
              });
              document.execCommand = () => false;
            }""")
            first_copy.click()
            page.wait_for_function(
                "() => document.querySelector('.card .copy-btn').classList.contains('copy-failed')"
            )
            assert first_copy.inner_text().strip() == "Copy"
            assert first_copy.get_attribute("aria-label") == f"Copy: {first_code}"
            assert not first_copy.evaluate("(el) => el.classList.contains('copied')")
            page.evaluate("""() => {
              Object.defineProperty(navigator, "clipboard", {
                configurable: true,
                value: { writeText: () => Promise.resolve() }
              });
            }""")

            language_count = page.locator("#langSelect option").count()
            assert language_count == 10, f"Expected 10 languages, found {language_count}"

            # All ten translated action labels must fit without horizontal overflow.
            for language, copy_label in COPY_LABELS.items():
                page.locator("#langSelect").select_option(language)
                page.wait_for_timeout(50)
                actual_copy = page.locator(".card .copy-btn").first.inner_text().strip()
                actual_redeem = page.locator(".card .redeem-btn").first.inner_text().strip()
                actual_code = page.locator(".card").first.get_attribute("data-code")
                assert page.locator("#search").get_attribute("aria-label") == page.locator("#search").get_attribute("placeholder"), (
                    f"{language}: search accessible name did not follow the selected language"
                )
                assert page.locator("#clearSearch").get_attribute("aria-label") == page.locator("#clearSearch").get_attribute("title"), (
                    f"{language}: clear-search accessible name did not follow the selected language"
                )
                assert page.locator(".card .copy-btn").first.get_attribute("aria-label") == f"{copy_label}: {actual_code}", (
                    f"{language}: Copy accessible name did not include its code"
                )
                assert page.locator(".card .redeem-btn").first.get_attribute("aria-label") == f"{REDEEM_LABELS[language]}: {actual_code}", (
                    f"{language}: Redeem accessible name did not include its code"
                )
                assert actual_copy == copy_label, (
                    f"{language}: copy label mismatch: {actual_copy!r}"
                )
                assert actual_redeem == REDEEM_LABELS[language], (
                    f"{language}: redeem label mismatch: {actual_redeem!r}"
                )
                assert page.locator(".card .code-meta a").count() == 0, (
                    f"{language}: individual source links should not be displayed on glyph cards"
                )
                copy_box = page.locator(".card .copy-btn").first.bounding_box()
                redeem_box = page.locator(".card .redeem-btn").first.bounding_box()
                assert copy_box and redeem_box and copy_box["y"] < redeem_box["y"], (
                    f"{language}: Copy must be positioned above Redeem"
                )
                assert abs(copy_box["x"] - redeem_box["x"]) <= 1, (
                    f"{language}: Copy and Redeem must share the same column"
                )
                assert page.locator("#previousCategory").get_attribute("aria-label") == PREVIOUS_CATEGORY_LABELS[language]
                assert page.locator("#nextCategory").get_attribute("aria-label") == NEXT_CATEGORY_LABELS[language]
                assert page.locator("#backToTop").get_attribute("aria-label") == BACK_TO_TOP_LABELS[language]
                assert page.locator("#glyphSizeControl").get_attribute("aria-label") == GLYPH_SIZE_LABELS[language]["group"]
                category_labels = CATALOG_CATEGORY_LABELS[language]
                assert page.locator("#catalogTabs").get_attribute("aria-label") == category_labels["group"]
                assert page.locator("#glyphsTab").inner_text().strip() == category_labels["glyphs"]
                assert page.locator("#itemsTab").inner_text().strip() == category_labels["items"]
                assert page.locator("#catalogSwitch").get_attribute("aria-label") == category_labels["switch_to_items"]
                for size in ("small", "medium", "large"):
                    size_button = page.locator(f'#glyphSizeControl [data-size="{size}"]')
                    assert size_button.get_attribute("aria-label") == GLYPH_SIZE_LABELS[language][size]
                    assert size_button.get_attribute("title") == GLYPH_SIZE_LABELS[language][size]

                for width in (1440, 375, 320):
                    page.set_viewport_size({"width": width, "height": 900})
                    page.wait_for_timeout(40)
                    metrics = page.evaluate("""() => {
                      const viewport = window.innerWidth;
                      const overflow = [...document.querySelectorAll(
                        '.official-link, .info-pill, .catalog-tabs, .catalog-tab, .catalog-switch, .controls-bar, .category-stepper, .category-stepper-button, .category-stepper-current, .card, .btn, .back-to-top, .glyph-size-control, .glyph-size-button'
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
                      const switchButton = document.querySelector('#catalogSwitch').getBoundingClientRect();
                      const sizeControl = document.querySelector('#glyphSizeControl').getBoundingClientRect();
                      const topButton = document.querySelector('#backToTop').getBoundingClientRect();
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
                        })),
                        catalogSwitch: {
                          left: switchButton.left, right: switchButton.right,
                          top: switchButton.top, bottom: switchButton.bottom,
                          width: switchButton.width, height: switchButton.height
                        },
                        sizeControl: {
                          left: sizeControl.left, right: sizeControl.right, top: sizeControl.top, width: sizeControl.width
                        },
                        topButton: {
                          left: topButton.left, right: topButton.right, width: topButton.width,
                          height: topButton.height
                        }
                      };
                    }""")
                    assert metrics["documentWidth"] <= width + 1, (
                        f"{language} at {width}px: document overflow {metrics}"
                    )
                    assert abs(metrics["catalogSwitch"]["left"] - metrics["sizeControl"]["left"]) <= 1, (
                        f"{language} at {width}px: category switch left edge is misaligned: {metrics}"
                    )
                    assert abs(metrics["catalogSwitch"]["right"] - metrics["sizeControl"]["right"]) <= 1, (
                        f"{language} at {width}px: category switch right edge is misaligned: {metrics}"
                    )
                    expected_control_width = 42 if width > 640 else 40
                    expected_switch_height = 68 if width > 640 else 64
                    assert metrics["catalogSwitch"]["width"] == expected_control_width, (
                        f"{language} at {width}px: floating controls should be thinner: {metrics}"
                    )
                    assert metrics["catalogSwitch"]["height"] == expected_switch_height, (
                        f"{language} at {width}px: category arrow height is incorrect: {metrics}"
                    )
                    assert metrics["sizeControl"]["width"] == expected_control_width, (
                        f"{language} at {width}px: size selector width is not aligned with the arrow: {metrics}"
                    )
                    assert metrics["topButton"]["width"] == expected_control_width, (
                        f"{language} at {width}px: back-to-top width is not aligned: {metrics}"
                    )
                    assert metrics["topButton"]["height"] == expected_control_width, (
                        f"{language} at {width}px: back-to-top button must remain square: {metrics}"
                    )
                    assert metrics["catalogSwitch"]["height"] > metrics["catalogSwitch"]["width"], (
                        f"{language} at {width}px: category switch should be slightly taller than wide: {metrics}"
                    )
                    assert metrics["catalogSwitch"]["bottom"] <= metrics["sizeControl"]["top"] - 7, (
                        f"{language} at {width}px: category switch overlaps size controls: {metrics}"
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

            assert page.locator("#list article.card").count() == GLYPH_EXPECTED_COUNT

            # Active cards retain Copy, Redeem and Wiki, with category-specific Wiki destinations.
            active_action_cases = {
                "CARRYTHEFIRE": "https://wiki.warframe.com/w/Promo_Codes#Active_Codes",
                "4MORI4N": "https://wiki.warframe.com/w/Glyph#Creator_Glyphs",
                "BrazilCommunityDiscord": "https://wiki.warframe.com/w/Glyph#Community_Glyphs",
            }
            for code, wiki_url in active_action_cases.items():
                card = page.locator(f"#list article[data-code='{code}']")
                assert card.locator(".copy-btn").count() == 1, f"{code} should have Copy"
                assert card.locator(".redeem-btn").count() == 1, f"{code} should have Redeem"
                assert card.locator(".wiki-btn").count() == 1, f"{code} should have Wiki"
                assert card.locator(".actions > *").count() == 3, f"{code} should have exactly three actions"
                assert card.locator(".wiki-btn").get_attribute("href") == wiki_url, (
                    f"{code} opened the wrong Wiki section"
                )
                assert card.locator(".wiki-btn").evaluate(
                    "(wiki) => wiki.previousElementSibling?.classList.contains('redeem-btn')"
                ), f"{code}: Wiki must appear directly below Redeem"

            # Each size preset keeps the original artwork intact and the floating control
            # Each size preset keeps the original artwork intact and the floating control
            # stays directly above, aligned with, and clear of the back-to-top button.
            page.locator("#langSelect").select_option("en")
            expected_icon_sizes = {
                1440: {"small": 76, "medium": 112, "large": 144},
                375: {"small": 64, "medium": 88, "large": 108},
                320: {"small": 58, "medium": 80, "large": 96},
            }
            for width in (1440, 375, 320):
                page.set_viewport_size({"width": width, "height": 900})
                for size in ("small", "medium", "large"):
                    page.locator(f'#glyphSizeControl [data-size="{size}"]').click()
                    page.wait_for_timeout(25)
                    metrics = page.evaluate("""() => {
                      const selector = document.querySelector('#glyphSizeControl').getBoundingClientRect();
                      const topButton = document.querySelector('#backToTop').getBoundingClientRect();
                      const glyphBox = document.querySelector('.card .glyph-box').getBoundingClientRect();
                      const glyphImage = document.querySelector('.card .glyph-img');
                      const bodyStyle = getComputedStyle(document.body);
                      return {
                        documentWidth: document.documentElement.scrollWidth,
                        glyphSize: document.body.dataset.glyphSize,
                        imageWidth: glyphBox.width,
                        objectFit: getComputedStyle(glyphImage).objectFit,
                        cardMin: bodyStyle.getPropertyValue('--glyph-card-min').trim(),
                        selectorLeft: selector.left,
                        selectorRight: selector.right,
                        selectorTop: selector.top,
                        selectorBottom: selector.bottom,
                        selectorWidth: selector.width,
                        selectorHeight: selector.height,
                        topButtonLeft: topButton.left,
                        topButtonRight: topButton.right,
                        topButtonTop: topButton.top,
                         topButtonWidth: topButton.width,
                         topButtonHeight: topButton.height,
                         topButtonBorderRadius: getComputedStyle(document.querySelector('#backToTop')).borderRadius
                      };
                    }""")
                    assert metrics["glyphSize"] == size, f"{width}px: {size} selection did not apply: {metrics}"
                    assert abs(metrics["imageWidth"] - expected_icon_sizes[width][size]) <= 1, (
                        f"{width}px: {size} glyph artwork size is incorrect: {metrics}"
                    )
                    assert metrics["objectFit"] == "contain", (
                        f"{width}px: glyph artwork must not be cropped: {metrics}"
                    )
                    assert metrics["documentWidth"] <= width + 1, (
                        f"{width}px: {size} preset caused horizontal overflow: {metrics}"
                    )
                    assert metrics["selectorLeft"] >= 0 and metrics["selectorRight"] <= width + 1, (
                        f"{width}px: floating size selector escaped the viewport: {metrics}"
                    )
                    assert abs(metrics["selectorRight"] - metrics["topButtonRight"]) <= 1, (
                        f"{width}px: size selector is not aligned with the back-to-top button: {metrics}"
                    )
                    assert abs(metrics["selectorWidth"] - metrics["topButtonWidth"]) <= 1, (
                        f"{width}px: back-to-top button does not match the size selector width: {metrics}"
                    )
                    assert abs(metrics["topButtonWidth"] - metrics["topButtonHeight"]) <= 1, (
                        f"{width}px: back-to-top button is not square: {metrics}"
                    )
                    assert metrics["topButtonBorderRadius"] == "10px", (
                        f"{width}px: back-to-top button should use a square shape with rounded corners: {metrics}"
                    )
                    assert metrics["selectorBottom"] <= metrics["topButtonTop"] - 7, (
                        f"{width}px: size selector overlaps the back-to-top button: {metrics}"
                    )
                    assert metrics["selectorWidth"] <= 112 and metrics["selectorHeight"] <= 112, (
                        f"{width}px: floating size selector is too intrusive: {metrics}"
                    )
                    assert metrics["selectorHeight"] > metrics["selectorWidth"], (
                        f"{width}px: floating size selector should remain vertically stacked: {metrics}"
                    )
                    expected_min = {"small": "155px", "medium": "210px", "large": "260px"}[size]
                    assert metrics["cardMin"] == expected_min, (
                        f"{width}px: card density did not follow {size} mode: {metrics}"
                    )

            # The chosen size survives reloads and does not reset the visitor's preference.
            page.locator('#glyphSizeControl [data-size="large"]').click()
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function(
                "(expected) => document.querySelectorAll('#list article.card').length === expected",
                arg=GLYPH_EXPECTED_COUNT,
                timeout=20000,
            )
            assert page.locator("body").get_attribute("data-glyph-size") == "large", (
                "The selected glyph size was not restored after reload"
            )
            page.locator('#glyphSizeControl [data-size="medium"]').click()
            assert page.locator("body").get_attribute("data-glyph-size") == "medium"
            assert not errors, f"JavaScript runtime errors: {errors}"
            assert not console_errors, f"Browser console errors: {console_errors}"
            assert not failed_requests, f"Failed network requests: {failed_requests}"

            # Reset the viewport after the translation/responsive matrix.
            page.set_viewport_size({"width": 1440, "height": 1000})

            # Return to English for deterministic category-heading assertions.
            page.locator("#langSelect").select_option("en")

            # Derive the visible category sequence from the current catalog. Global
            # codes can add the "Permanent Promo Codes" section, and an empty
            # expired section is intentionally omitted by the page.
            today_utc = dt.datetime.now(dt.timezone.utc).date().isoformat()
            temporary_active = any(
                item.get("category") == "temporary"
                and item.get("status") != "expired"
                and not (
                    isinstance(item.get("expiresAt"), str)
                    and re.fullmatch(r"\d{4}-\d{2}-\d{2}", item["expiresAt"])
                    and item["expiresAt"] < today_utc
                )
                for item in CATALOG["records"]
            )
            temporary_expired = any(
                item.get("category") == "temporary"
                and (
                    item.get("status") == "expired"
                    or (
                        isinstance(item.get("expiresAt"), str)
                        and re.fullmatch(r"\d{4}-\d{2}-\d{2}", item["expiresAt"])
                        and item["expiresAt"] < today_utc
                    )
                )
                for item in CATALOG["records"]
            )
            expected_categories = []
            if temporary_active:
                expected_categories.append("Temporary Promo Codes")
            if any(item.get("category") == "permanent" for item in CATALOG["records"]):
                expected_categories.append("Permanent Promo Codes")
            if any(item.get("category") == "creator" for item in CATALOG["records"]):
                expected_categories.append("Content Creator Glyphs")
            if any(item.get("category") == "community" for item in CATALOG["records"]):
                expected_categories.append("Community Glyphs")
            if temporary_expired:
                expected_categories.append("Expired Promo Codes")

            stepper = page.locator("#categoryStepper")
            previous_button = page.locator("#previousCategory")
            next_button = page.locator("#nextCategory")
            current_category = page.locator("#currentCategory")
            assert len(expected_categories) >= 2, (
                f"Smoke fixture must contain at least two visible categories: {expected_categories}"
            )
            assert stepper.is_visible(), "Category stepper is not visible when multiple sections exist"
            assert (current_category.text_content() or "").strip() == expected_categories[0]
            assert previous_button.is_disabled(), "Previous arrow should be disabled at the first category"
            assert not next_button.is_disabled(), "Next arrow should be enabled at the first category"

            for expected_label in expected_categories[1:]:
                next_button.click()
                page.wait_for_function(
                    "(label) => document.querySelector('#currentCategory')?.textContent === label",
                    arg=expected_label,
                )
                assert not previous_button.is_disabled()

            assert next_button.is_disabled(), (
                "Next arrow should be disabled at the last visible category"
            )
            previous_button.click()
            page.wait_for_function(
                "(label) => document.querySelector('#currentCategory')?.textContent === label",
                arg=expected_categories[-2],
            )

            # The floating top button appears only after scrolling and returns to the top.
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_function("document.querySelector('#backToTop').classList.contains('is-visible')")
            assert page.locator("#backToTop").is_visible()
            page.locator("#backToTop").click()
            page.wait_for_function("window.scrollY < 10")
            page.wait_for_function("getComputedStyle(document.querySelector('#backToTop')).visibility === 'hidden'")
            assert not page.locator("#backToTop").is_visible()

            # A search result in one category hides the category arrows.
            page.locator("#search").fill("CARRYTHEFIRE")
            assert page.locator("#list article.card").count() == 1, (
                "Search did not filter the glyph catalog"
            )
            assert page.locator("#categoryStepper").is_hidden()

            # Mobile keeps the same compact up/down category controls.
            page.set_viewport_size({"width": 375, "height": 900})
            page.locator("#search").fill("")
            assert page.locator("#categoryStepper").is_visible()
            assert page.locator("#previousCategory").is_disabled()
            page.locator("#nextCategory").click()
            page.wait_for_function(
                "(label) => document.querySelector('#currentCategory')?.textContent === label",
                arg=expected_categories[1],
            )
            page.locator("#previousCategory").click()
            page.wait_for_function(
                "(label) => document.querySelector('#currentCategory')?.textContent === label",
                arg=expected_categories[0],
            )

            # Verify that a stale active status is overridden by a confirmed
            # expiration date using the browser's UTC calendar date.
            today_utc = dt.datetime.now(dt.timezone.utc).date()
            yesterday_utc = (today_utc - dt.timedelta(days=1)).isoformat()
            today_text = today_utc.isoformat()
            tomorrow_utc = (today_utc + dt.timedelta(days=1)).isoformat()
            expiry_fixture = {
                "schemaVersion": 1,
                "generatedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                "lastCheckedAt": today_text,
                "records": [
                    {"code": "StaleActiveExpiry", "category": "temporary", "status": "active", "expiresAt": yesterday_utc},
                    {"code": "ExpiresToday", "category": "temporary", "status": "active", "expiresAt": today_text},
                    {"code": "ExpiresTomorrow", "category": "temporary", "status": "active", "expiresAt": tomorrow_utc},
                    {"code": "NoAnnouncedExpiry", "category": "temporary", "status": "active", "expiresAt": None},
                    {"code": "WikiMarkedExpired", "category": "temporary", "status": "expired", "expiresAt": tomorrow_utc},
                    {"code": "ExpiredCreatorGlyph", "category": "creator", "status": "expired", "expiresAt": None},
                    {"code": "ExpiredCommunityGlyph", "category": "community", "status": "expired", "expiresAt": None},
                ],
            }
            # Keep the site's existing minimum-record safety check intact.
            expiry_fixture["records"].extend(
                {
                    "code": f"FixtureCreator{i:03d}",
                    "category": "creator",
                    "status": "unknown",
                    "expiresAt": None,
                }
                for i in range(257)
            )
            expiry_page = browser.new_page(viewport={"width": 1440, "height": 1000})
            expiry_page.emulate_media(reduced_motion="reduce")
            expiry_page.route(
                "**/data/glyphs.json",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(expiry_fixture),
                ),
            )
            expiry_page.route(
                "https://wiki.warframe.com/api.php**",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body='{"query":{"pages":{}}}',
                ),
            )
            expiry_page.route(
                "https://wiki.warframe.com/images/**",
                lambda route: route.fulfill(
                    status=200,
                    content_type="image/svg+xml",
                    body='<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"></svg>',
                ),
            )
            expiry_response = expiry_page.goto(base_url, wait_until="domcontentloaded")
            assert expiry_response and expiry_response.status == 200
            expiry_page.wait_for_function(
                "document.querySelectorAll('#list article.card').length === 264",
                timeout=20000,
            )

            def rendered_category(code: str) -> str | None:
                card = expiry_page.locator(f"#list article[data-code='{code}']")
                return card.evaluate("""card => {
                  let heading = card.previousElementSibling;
                  while (heading && heading.tagName !== 'H2') heading = heading.previousElementSibling;
                  return heading?.id || null;
                }""")

            assert rendered_category("StaleActiveExpiry") == "category-expired", (
                "A record with a confirmed past expiry remained in the active category"
            )
            assert expiry_page.locator(
                "#list article[data-code='StaleActiveExpiry'] .status-pill"
            ).get_attribute("class").endswith("status-expired"), (
                "The stale active status pill was not corrected in the browser"
            )
            assert rendered_category("WikiMarkedExpired") == "category-expired", (
                "A Wiki-confirmed expired record was moved back to the active category"
            )

            # Expired promo codes and explicitly expired glyph records expose Wiki only.
            expired_wiki_cases = {
                "StaleActiveExpiry": "https://wiki.warframe.com/w/Promo_Codes#Inactive_Codes",
                "WikiMarkedExpired": "https://wiki.warframe.com/w/Promo_Codes#Inactive_Codes",
                "ExpiredCreatorGlyph": "https://wiki.warframe.com/w/Glyph#Creator_Glyphs",
                "ExpiredCommunityGlyph": "https://wiki.warframe.com/w/Glyph#Community_Glyphs",
            }
            for code, wiki_url in expired_wiki_cases.items():
                card = expiry_page.locator(f"#list article[data-code='{code}']")
                assert card.locator(".copy-btn").count() == 0, f"{code} must not have Copy"
                assert card.locator(".redeem-btn").count() == 0, f"{code} must not have Redeem"
                assert card.locator(".wiki-btn").count() == 1, f"{code} must retain Wiki"
                assert card.locator(".actions > *").count() == 1, f"{code} must expose Wiki as its only action"
                assert card.locator(".wiki-btn").get_attribute("href") == wiki_url, (
                    f"{code} opened the wrong Wiki destination"
                )

            for code in ("ExpiresToday", "ExpiresTomorrow", "NoAnnouncedExpiry"):
                assert rendered_category(code) == "category-temporary", (
                    f"{code} should remain active in the UTC expiry boundary test"
                )
            assert expiry_page.locator(
                "#list article[data-code='ExpiresToday'] .status-pill"
            ).get_attribute("class").endswith("status-active")
            active_fixture_card = expiry_page.locator("#list article[data-code='ExpiresToday']")
            assert active_fixture_card.locator(".copy-btn").count() == 1
            assert active_fixture_card.locator(".redeem-btn").count() == 1
            assert active_fixture_card.locator(".wiki-btn").count() == 1
            assert active_fixture_card.locator(".wiki-btn").get_attribute("href") == (
                "https://wiki.warframe.com/w/Promo_Codes#Active_Codes"
            )
            expiry_page.close()

            browser.close()
            print(
                f"Browser smoke test passed: {GLYPH_EXPECTED_COUNT} glyph cards + {ITEM_EXPECTED_COUNT} item cards, 10 languages, "
                "two visible category arrows with screen-reader-only active category, "
                "back-to-top, desktop 1440px and mobile 375px/320px, search, no JS errors."
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    main()
