"""Проверки адаптера Made-in-China на локальном HTML-снимке."""

import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

from collectors.made_in_china import (
    DEFAULT_HTML_PATH,
    DEFAULT_LIVE_URL,
    USER_AGENT,
    extract_products,
    fetch_live,
    find_next_page,
    parse_file,
    parse_html,
)


class MadeInChinaParserTests(unittest.TestCase):
    def make_mock_page(self, *, status: int = 200, body: str = "Product results"):
        page = MagicMock()
        response = MagicMock()
        response.status = status
        page.goto.return_value = response

        body_locator = MagicMock()
        body_locator.inner_text.return_value = body
        next_locator = MagicMock()
        next_locator.count.return_value = 0

        cards = MagicMock()
        cards.count.return_value = 1
        card = MagicMock()
        cards.nth.return_value = card
        title_locator = MagicMock()
        title_locator.count.return_value = 1
        title_locator.inner_text.return_value = "Original English Product"
        title_link = MagicMock()
        title_link.count.return_value = 1
        title_link.get_attribute.return_value = "https://example.test/product"
        title_locator.locator.return_value.first = title_link
        price_locator = MagicMock()
        price_locator.count.return_value = 1
        price_locator.first.inner_text.return_value = "US$ 12.00"
        card.locator.side_effect = lambda selector: {
            "h2.product-name": title_locator,
            "strong.price": price_locator,
        }[selector]
        page.locator.side_effect = lambda selector: {
            "body": body_locator,
            "a.main.nextpage[rel='nofollow']": next_locator,
            "div.products-item": cards,
        }[selector]
        return page, response, cards, card, title_locator, price_locator

    def test_local_snapshot_yields_30_records_with_expected_fields(self) -> None:
        records = parse_html(DEFAULT_HTML_PATH.read_text(encoding="utf-8"))

        self.assertEqual(len(records), 30)
        for record in records:
            self.assertEqual(
                set(record),
                {"original_text", "price", "source_url", "fetched_at", "raw_values"},
            )
            self.assertIsInstance(record["original_text"], str)
            self.assertIsInstance(record["fetched_at"], str)
            datetime.fromisoformat(record["fetched_at"])
            self.assertIsInstance(record["raw_values"], dict)
            self.assertEqual(record["raw_values"]["title"], record["original_text"])
            self.assertEqual(record["raw_values"]["price"], record["price"])
            if record["price"] is not None:
                self.assertIsInstance(record["price"], str)
            if record["source_url"] is not None:
                self.assertTrue(record["source_url"].startswith("https://"))

    def test_missing_price_is_none_and_empty_price_remains_empty_string(self) -> None:
        html = """
        <div class="products-item">
          <h2 class="product-name"><a href="https://example.invalid/a">A</a></h2>
        </div>
        <div class="products-item">
          <h2 class="product-name"><a href="https://example.invalid/b">B</a></h2>
          <strong class="price"></strong>
        </div>
        """
        records = parse_html(html, fetched_at="2026-12-07T00:00:00+00:00")

        self.assertIsNone(records[0]["price"])
        self.assertEqual(records[1]["price"], "")

    def test_parse_file_writes_records_via_json_store(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "parsed_items.json"
            records = parse_file(DEFAULT_HTML_PATH, output_path)
            self.assertTrue(output_path.exists())
            self.assertEqual(len(records), 30)

    def test_local_snapshot_contains_next_page_link(self) -> None:
        html = DEFAULT_HTML_PATH.read_text(encoding="utf-8")

        self.assertEqual(
            find_next_page(html),
            "https://www.made-in-china.com/products-search/find-china-products/0b0nolimit/X-Ray_Tube-2.html",
        )

    def test_missing_next_page_link_returns_none(self) -> None:
        html = '<div class="pager"><a class="main" rel="nofollow" href="/not-next">1</a></div>'

        self.assertIsNone(find_next_page(html))

    def test_parse_file_logs_next_page_url(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "parsed_items.json"
            with self.assertLogs("collectors.made_in_china", level="INFO") as captured:
                parse_file(DEFAULT_HTML_PATH, output_path)

        self.assertTrue(
            any("Found next page: https://www.made-in-china.com/" in line for line in captured.output)
        )

    def test_extract_products_uses_mocked_page_locators(self) -> None:
        page, _, _, _, _, _ = self.make_mock_page()

        records = extract_products(page, fetched_at="2026-12-07T00:00:00+00:00")

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["original_text"], "Original English Product")
        self.assertEqual(records[0]["price"], "US$ 12.00")
        self.assertEqual(records[0]["source_url"], "https://example.test/product")
        self.assertEqual(records[0]["fetched_at"], "2026-12-07T00:00:00+00:00")

    @patch("collectors.made_in_china.sync_playwright")
    def test_fetch_live_uses_visible_playwright_without_real_browser(self, mocked_sync_playwright) -> None:
        manager = mocked_sync_playwright.return_value
        playwright = manager.__enter__.return_value
        browser = playwright.chromium.launch.return_value
        page, _, _, _, _, _ = self.make_mock_page()
        browser.new_page.return_value = page

        records = fetch_live()

        self.assertEqual(len(records), 1)
        playwright.chromium.launch.assert_called_once_with(headless=False)
        browser.new_page.assert_called_once_with(user_agent=USER_AGENT)
        page.goto.assert_called_once_with(
            DEFAULT_LIVE_URL,
            wait_until="domcontentloaded",
            timeout=15_000,
        )
        page.wait_for_timeout.assert_called_once_with(3_000)
        browser.close.assert_called_once()

    @patch("collectors.made_in_china.sync_playwright")
    def test_fetch_live_stops_on_http_403(self, mocked_sync_playwright) -> None:
        manager = mocked_sync_playwright.return_value
        browser = manager.__enter__.return_value.chromium.launch.return_value
        page, _, _, _, _, _ = self.make_mock_page(status=403)
        browser.new_page.return_value = page

        with self.assertLogs("collectors.made_in_china", level="ERROR"):
            self.assertEqual(fetch_live(), [])
        page.wait_for_timeout.assert_not_called()
        browser.close.assert_called_once()

    @patch("collectors.made_in_china.sync_playwright")
    def test_fetch_live_stops_on_cloudflare_challenge(self, mocked_sync_playwright) -> None:
        manager = mocked_sync_playwright.return_value
        browser = manager.__enter__.return_value.chromium.launch.return_value
        page, _, _, _, _, _ = self.make_mock_page(body="Checking your browser - Cloudflare")
        browser.new_page.return_value = page

        with self.assertLogs("collectors.made_in_china", level="ERROR"):
            self.assertEqual(fetch_live(), [])
        browser.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
