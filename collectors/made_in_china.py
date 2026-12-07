"""Извлечение согласованных полей из локального снимка Made-in-China."""

from __future__ import annotations

import argparse
import logging
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from common.logging_config import configure_logging
from storage.json_store import save_records


logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HTML_PATH = PROJECT_ROOT / "data" / "raw" / "source_page.html"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "processed" / "parsed_items.json"
DEFAULT_LIVE_URL = (
    "https://www.made-in-china.com/products-search/hot-china-products/X-Ray_Tube.html"
)
USER_AGENT = "ChinaIntelligencePlatform/0.1"
PAGE_LOAD_TIMEOUT_MS = 15_000
JAVASCRIPT_SETTLE_MS = 3_000


class _Node:
    def __init__(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tag = tag
        self.attrs = dict(attrs)
        self.children: list[_Node] = []
        self.text_parts: list[str] = []

    def text(self) -> str:
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.text())
        return " ".join(" ".join(parts).split())

    def descendants(self):
        for child in self.children:
            yield child
            yield from child.descendants()


class _DocumentParser(HTMLParser):
    _void_tags = {
        "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "param", "source", "track", "wbr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("document", [])
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = _Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in self._void_tags:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(_Node(tag, attrs))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].text_parts.append(data)


def _has_class(node: _Node, class_name: str) -> bool:
    return class_name in (node.attrs.get("class") or "").split()


def parse_html(html: str, fetched_at: str | None = None) -> list[dict[str, Any]]:
    """Разобрать HTML-снимок в записи с оригинальными значениями трёх полей."""
    parser = _DocumentParser()
    parser.feed(html)
    collected_at = fetched_at or datetime.now(timezone.utc).isoformat()
    records: list[dict[str, Any]] = []

    cards = [
        node for node in parser.root.descendants()
        if node.tag == "div" and _has_class(node, "products-item")
    ]
    for card in cards:
        descendants = list(card.descendants())
        title_node = next(
            (node for node in descendants if node.tag == "h2" and _has_class(node, "product-name")),
            None,
        )
        if title_node is None:
            logger.warning("Skipping a card without h2.product-name")
            continue

        title = title_node.text()
        title_link = next(
            (node for node in title_node.descendants() if node.tag == "a"),
            None,
        )
        price_node = next(
            (node for node in descendants if node.tag == "strong" and _has_class(node, "price")),
            None,
        )
        price = price_node.text() if price_node is not None else None
        source_url = title_link.attrs.get("href") if title_link is not None else None

        records.append(
            {
                "original_text": title,
                "price": price,
                "source_url": source_url,
                "fetched_at": collected_at,
                "raw_values": {"title": title, "price": price},
            }
        )

    logger.info("Parsed %d records from %d product cards", len(records), len(cards))
    return records


def find_next_page(html: str) -> str | None:
    """Найти URL ссылки следующей страницы в переданном HTML."""
    parser = _DocumentParser()
    parser.feed(html)
    for node in parser.root.descendants():
        if (
            node.tag == "a"
            and _has_class(node, "main")
            and _has_class(node, "nextpage")
            and "nofollow" in (node.attrs.get("rel") or "").split()
        ):
            return node.attrs.get("href")
    return None


def extract_products(page: Any, fetched_at: str | None = None) -> list[dict[str, Any]]:
    """Извлечь согласованные поля из карточек, доступных через Playwright Page."""
    collected_at = fetched_at or datetime.now(timezone.utc).isoformat()
    cards = page.locator("div.products-item")
    records: list[dict[str, Any]] = []

    for index in range(cards.count()):
        card = cards.nth(index)
        title_locator = card.locator("h2.product-name")
        if title_locator.count() == 0:
            logger.warning("Skipping a card without h2.product-name")
            continue

        title = title_locator.inner_text().strip()
        title_link = title_locator.locator("a").first
        source_url = title_link.get_attribute("href") if title_link.count() else None
        price_locator = card.locator("strong.price")
        price = price_locator.first.inner_text().strip() if price_locator.count() else None

        records.append(
            {
                "original_text": title,
                "price": price,
                "source_url": source_url,
                "fetched_at": collected_at,
                "raw_values": {"title": title, "price": price},
            }
        )

    logger.info("Extracted %d records from %d product cards", len(records), cards.count())
    return records


def _find_next_page_on_page(page: Any) -> str | None:
    """Получить URL следующей страницы из локально отрендерованной страницы."""
    locator = page.locator("a.main.nextpage[rel='nofollow']").first
    return locator.get_attribute("href") if locator.count() else None


def fetch_live(url: str = DEFAULT_LIVE_URL) -> list[dict[str, Any]]:
    """Открыть одну страницу в видимом браузере и извлечь карточки.

    При блокировке, challenge или ошибке браузера остановиться и вернуть [].
    Защитные механизмы не обходятся; пагинация только обнаруживается.
    """
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=False)
            try:
                page = browser.new_page(user_agent=USER_AGENT)
                response = page.goto(url, wait_until="domcontentloaded", timeout=PAGE_LOAD_TIMEOUT_MS)
                status = response.status if response is not None else None
                if status in (403, 503):
                    logger.error("Access blocked with HTTP %s at %s; stopping without retries", status, url)
                    return []

                page.wait_for_timeout(JAVASCRIPT_SETTLE_MS)
                body_text = page.locator("body").inner_text().lower()
                challenge_markers = ("cloudflare", "verify you are human", "checking your browser", "captcha")
                if any(marker in body_text for marker in challenge_markers):
                    logger.error("Access challenge detected at %s; stopping without bypass", url)
                    return []

                next_page_url = _find_next_page_on_page(page)
                if next_page_url:
                    logger.info("Found next page: %s", next_page_url)
                return extract_products(page)
            finally:
                browser.close()
    except PlaywrightError as error:
        logger.error("Browser request failed for %s: %s", url, error)
        return []


def parse_file(
    html_path: Path = DEFAULT_HTML_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> list[dict[str, Any]]:
    """Прочитать только локальный HTML и сохранить результаты в JSON."""
    logger.info("Reading local snapshot: %s", html_path)
    html = html_path.read_text(encoding="utf-8")
    next_page_url = find_next_page(html)
    if next_page_url:
        logger.info("Found next page: %s", next_page_url)
    else:
        logger.info("No next-page link found in local snapshot")
    records = parse_html(html)
    save_records(records, output_path)
    logger.info("Saved %d records: %s", len(records), output_path)
    return records


def main(argv: list[str] | None = None) -> None:
    configure_logging()
    argument_parser = argparse.ArgumentParser(description="Parse Made-in-China listings")
    argument_parser.add_argument(
        "--live",
        action="store_true",
        help="Open the configured page once in visible Chromium (no pagination requests)",
    )
    args = argument_parser.parse_args(argv)

    if not args.live:
        parse_file()
        return

    records = fetch_live()
    if not records:
        logger.warning("No records fetched; existing JSON output was left untouched")
        return
    save_records(records, DEFAULT_OUTPUT_PATH)
    logger.info("Saved %d records: %s", len(records), DEFAULT_OUTPUT_PATH)


if __name__ == "__main__":
    main()
