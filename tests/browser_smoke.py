"""Optional real-browser checks; requires the Playwright Python package."""

import os
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build


def main():
    output = build.ROOT / "output"
    output.mkdir(exist_ok=True)
    sample = output / "browser-test.html"
    sample.write_text(build.render(build.load_data(build.ROOT / "tests/fixtures/book.yaml")), encoding="utf-8")
    errors = []
    with sync_playwright() as playwright:
        options = {"headless": True}
        if os.environ.get("BOOK_NOTES_CHROMIUM"):
            options["executable_path"] = os.environ["BOOK_NOTES_CHROMIUM"]
        browser = playwright.chromium.launch(**options)
        page = browser.new_page(viewport={"width": 1440, "height": 1100}, reduced_motion="reduce")
        page.on("pageerror", lambda error: errors.append(str(error)))
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        page.goto(sample.as_uri())
        expect(page.locator('.reference-card')).to_have_count(6)
        expect(page.locator('.page-column')).to_have_count(5)
        assert not [url for url in requests if url.startswith("http")], "Initial page must work without external requests"
        assert page.locator('#references').evaluate('(el) => el.scrollWidth > el.clientWidth')
        page.screenshot(path=str(output / "desktop.png"), full_page=True)

        page.locator('#next').click()
        expect(page.locator('.page-index [aria-current]')).to_have_attribute('data-page', '25')
        page.locator('#previous').click()
        expect(page.locator('.page-index [aria-current]')).to_have_attribute('data-page', '5')
        page.locator('#references').focus()
        page.keyboard.press('End')
        expect(page.locator('.page-index [aria-current]')).to_have_attribute('data-page', '112')
        expect(page.locator('#next')).to_be_disabled()
        page.keyboard.press('Home')
        expect(page.locator('.page-index [aria-current]')).to_have_attribute('data-page', '5')
        box = page.locator('#references').bounding_box()
        page.mouse.move(box['x'] + 120, box['y'] + 80)
        page.mouse.wheel(0, 450)
        page.wait_for_function("document.querySelector('#references').scrollLeft > 100")

        page.locator('#search').fill('Ada')
        expect(page.locator('.reference-card:not([hidden])')).to_have_count(1)
        expect(page.locator('#result-count')).to_have_text('1 reference across 1 page')
        page.locator('#search').fill('no such person 99999')
        expect(page.locator('#search-empty')).to_be_visible()
        expect(page.locator('#next')).to_be_disabled()
        page.locator('#reset-search').click()
        expect(page.locator('.reference-card:not([hidden])')).to_have_count(6)
        page.locator('#kind').select_option('invention')
        expect(page.locator('.reference-card:not([hidden])')).to_have_count(2)
        expect(page.locator('.page-column:not([hidden])')).to_have_count(1)
        page.locator('#jump-page').fill('25')
        page.locator('#jump-form button').click()
        expect(page.locator('#kind')).to_have_value('')
        expect(page.locator('.page-index [aria-current]')).to_have_attribute('data-page', '25')
        expect(page.locator('#jump-status')).to_contain_text('Filters cleared')
        page.locator('#jump-page').fill('26')
        page.locator('#jump-form button').click()
        expect(page.locator('.page-index [aria-current]')).to_have_attribute('data-page', '48')
        expect(page.locator('#jump-status')).to_contain_text('No reference on page 26')
        page.locator('#jump-page').fill('999')
        page.locator('#jump-form button').click()
        expect(page.locator('.page-index [aria-current]')).to_have_attribute('data-page', '112')

        page.goto(sample.as_uri() + '#page-25')
        expect(page.locator('.page-index [aria-current]')).to_have_attribute('data-page', '25')
        expect(page.locator('iframe')).to_have_count(0)
        # Test embed wiring without relying on YouTube's network or playback policy.
        page.route('https://www.youtube-nocookie.com/**', lambda route: route.fulfill(status=200, body='<p>Video placeholder</p>'))
        page.locator('.video-play').click()
        expect(page.locator('iframe')).to_have_count(1)
        expect(page.locator('iframe')).to_have_attribute('src', 'https://www.youtube-nocookie.com/embed/KBuJqUfO4-w')
        expect(page.get_by_role('link', name='Watch on YouTube')).to_have_attribute('href', 'https://www.youtube.com/watch?v=KBuJqUfO4-w')

        mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, reduced_motion="reduce")
        mobile.on("pageerror", lambda error: errors.append(str(error)))
        mobile.goto(sample.as_uri())
        assert mobile.evaluate('document.documentElement.scrollWidth <= innerWidth'), "Mobile document must not overflow horizontally"
        mobile.screenshot(path=str(output / 'mobile.png'), full_page=True)
        mobile.locator('#next').click()
        expect(mobile.locator('.page-index [aria-current]')).to_have_attribute('data-page', '25')
        mobile.locator('#search').fill('Grace')
        expect(mobile.locator('.reference-card:not([hidden])')).to_have_count(1)
        mobile.locator('#clear-filters').click()

        no_js = browser.new_page(java_script_enabled=False)
        no_js.goto(sample.as_uri())
        expect(no_js.locator('.reference-card')).to_have_count(6)
        expect(no_js.get_by_role('link', name='Watch on YouTube')).to_have_attribute('target', '_blank')
        expect(no_js.locator('.toolbar')).not_to_be_visible()

        empty = output / 'empty-test.html'
        empty.write_text(build.render(build.validate({'book': {'title': 'Empty book'}, 'references': []})), encoding='utf-8')
        page.goto(empty.as_uri())
        expect(page.locator('.initial-empty')).to_be_visible()
        expect(page.locator('#next')).to_be_disabled()
        page.locator('#jump-page').fill('5')
        page.locator('#jump-form button').click()
        expect(page.locator('#jump-status')).to_have_text('There are no referenced pages yet.')

        preview = output / 'preview-test.html'
        preview.write_text(build.render(build.validate({
            'book': {'title': 'Preview book'},
            'references': [{'page': 1, 'title': 'A reference', 'quote': 'An observation from the text.', 'resources': [{
                'type': 'link', 'title': 'Read the article', 'url': 'https://example.com/article',
                'image': 'https://images.example.com/portrait.svg', 'alt': 'Example portrait',
            }]}],
        })), encoding='utf-8')
        # Use a local response to verify rendering and clicking without the network.
        image_body = '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><rect width="100" height="100" fill="green"/></svg>'
        page.route('https://images.example.com/**', lambda route: route.fulfill(content_type='image/svg+xml', body=image_body))
        page.context.route('https://example.com/article', lambda route: route.fulfill(body='<p>Destination article</p>'))
        page.goto(preview.as_uri())
        expect(page.locator('.reference-card h3 + .reference-quote')).to_have_text('An observation from the text.')
        page.locator('#search').fill('observation')
        expect(page.locator('.reference-card:not([hidden])')).to_have_count(1)
        page.locator('#search').fill('missing quote text')
        expect(page.locator('#search-empty')).to_be_visible()
        page.locator('#reset-search').click()
        expect(page.get_by_alt_text('Example portrait')).to_be_visible()
        page.wait_for_function("document.querySelector('.link-preview img').naturalWidth > 0")
        with page.expect_popup() as popup_info:
            page.get_by_alt_text('Example portrait').click()
        popup = popup_info.value
        popup.wait_for_url('https://example.com/article')
        popup.close()
        no_js.route('https://images.example.com/**', lambda route: route.abort())
        no_js.goto(preview.as_uri())
        expect(no_js.locator('.link-preview')).to_be_visible()
        expect(no_js.locator('.link-preview')).to_have_attribute('href', 'https://example.com/article')
        expect(no_js.locator('.link-preview strong')).to_have_text('Read the article')
        assert not errors, errors
        browser.close()
    print('Browser checks passed: desktop, mobile, navigation, filtering, video wiring, link previews, no JavaScript, and empty state.')
    print(f'Screenshots: {output / "desktop.png"} and {output / "mobile.png"}')


if __name__ == '__main__':
    main()
