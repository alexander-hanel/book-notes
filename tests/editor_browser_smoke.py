"""Optional end-to-end editor checks. Requires Playwright and Chromium."""

import os
from pathlib import Path
import sys

import yaml
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import build_editor


def main():
    output = build.ROOT / "output"
    output.mkdir(exist_ok=True)
    editor = output / "editor-test.html"
    editor.write_text(build_editor.editor_html(build.ROOT / "tests/fixtures/book.yaml"), encoding="utf-8")
    errors = []
    with sync_playwright() as playwright:
        options = {"headless": True}
        if os.environ.get("BOOK_NOTES_CHROMIUM"):
            options["executable_path"] = os.environ["BOOK_NOTES_CHROMIUM"]
        browser = playwright.chromium.launch(**options)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True, reduced_motion="reduce")
        context.route("https://**", lambda route: route.abort())
        context.route("http://**", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(editor.as_uri())
        expect(page.locator('#field-book-title')).to_have_value('The Shape of an Idea')
        expect(page.frame_locator('#preview').locator('#book-title')).to_have_text('The Shape of an Idea')
        page.locator('#new-book').click()
        expect(page.locator('#download')).to_be_disabled()
        page.locator('#field-book-title').fill('A new reading list')
        page.locator('#field-book-author').fill('An author')
        page.locator('#add-book-link').click()
        page.locator('#field-book-links-0-label').fill('Publisher')
        page.locator('#field-book-links-0-url').fill('javascript:alert(1)')
        expect(page.locator('#download')).to_be_disabled()
        expect(page.locator('#validation-error')).to_contain_text('URL')
        page.locator('#field-book-links-0-url').fill('https://example.com/book')
        page.locator('#add-reference').click()
        page.locator('#field-references-0-page').fill('25')
        page.locator('#field-references-0-title').fill('An example person')
        page.locator('#field-references-0-quote').fill('First quoted line.\nSecond quoted line.')
        page.locator('#field-references-0-tags').fill('history\none, two')
        page.locator('#add-resource').click()
        page.locator('#field-references-0-resources-0-title').fill('An article')
        page.locator('#field-references-0-resources-0-url').fill('https://example.com/article')
        page.locator('#field-references-0-resources-0-image').fill('https://example.com/image.png')
        page.locator('#field-references-0-resources-0-alt').fill('Image description')
        page.locator('#add-resource').click()
        page.locator('#field-references-0-resources-1-type').select_option('youtube')
        page.locator('#field-references-0-resources-1-title').fill('A video')
        page.locator('#field-references-0-resources-1-url').fill('https://youtu.be/KBuJqUfO4-w')
        expect(page.locator('#download')).to_be_enabled()
        preview = page.frame_locator('#preview')
        expect(preview.locator('.reference-quote')).to_have_text('First quoted line.\nSecond quoted line.')
        expect(preview.locator('.book-link')).to_have_text('Publisher')
        expect(preview.locator('.link-preview')).to_have_count(1)
        expect(preview.locator('.video-play')).to_have_count(1)
        page.screenshot(path=str(output / 'editor-desktop.png'), full_page=True)

        page.locator('#duplicate-reference').click()
        expect(page.locator('#reference-count')).to_have_text('(2)')
        page.locator('#remove-reference').click()
        expect(page.locator('#reference-count')).to_have_text('(1)')
        page.locator('#undo').click()
        expect(page.locator('#reference-count')).to_have_text('(2)')
        page.locator('#remove-reference').click()
        expect(page.locator('#download')).to_be_enabled()

        with page.expect_download() as pending:
            page.locator('#download').click()
        exported_yaml = output / 'editor-export.yaml'
        pending.value.save_as(exported_yaml)
        exported_data = yaml.safe_load(exported_yaml.read_text())
        build.validate(exported_data)
        assert exported_data['references'][0]['quote'] == 'First quoted line.\nSecond quoted line.'
        assert exported_data['references'][0]['tags'] == ['history', 'one, two']
        assert exported_data['references'][0]['resources'][0]['image'] == 'https://example.com/image.png'
        assert 'image' not in exported_data['references'][0]['resources'][1]

        page.locator('#export-format').select_option('html')
        with page.expect_download() as pending:
            page.locator('#download').click()
        exported_html = output / 'editor-export.html'
        pending.value.save_as(exported_html)
        reader = context.new_page()
        reader.on('pageerror', lambda error: errors.append(str(error)))
        reader.goto(exported_html.as_uri())
        expect(reader.locator('#book-title')).to_have_text('A new reading list')
        expect(reader.locator('.reference-quote')).to_have_text('First quoted line.\nSecond quoted line.')
        expect(reader.locator('iframe')).to_have_count(0)
        reader.close()

        for source in (exported_yaml, exported_html):
            page.locator('#new-book').click()
            page.locator('#config-file').set_input_files(source)
            expect(page.locator('#field-book-title')).to_have_value('A new reading list')
            expect(page.locator('#reference-count')).to_have_text('(1)')
            expect(page.locator('#download')).to_be_enabled()

        malformed = output / 'invalid-editor.yaml'
        malformed.write_text('book: [broken', encoding='utf-8')
        page.locator('#config-file').set_input_files(malformed)
        expect(page.locator('#file-error')).to_contain_text('has not been replaced')
        expect(page.locator('#field-book-title')).to_have_value('A new reading list')

        page.locator('#preview-size').select_option('phone')
        assert page.locator('#preview').bounding_box()['width'] <= 391
        if page.evaluate("(() => { try { return !!localStorage.getItem('book-reference-editor:draft:v1'); } catch { return false; } })()"):
            page.reload()
            expect(page.locator('#field-book-title')).to_have_value('A new reading list')
            expect(page.locator('#file-status')).to_contain_text('Restored')

        mobile = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        mobile.route('https://**', lambda route: route.abort())
        phone = mobile.new_page()
        phone.on('pageerror', lambda error: errors.append(str(error)))
        phone.goto(editor.as_uri())
        expect(phone.locator('#field-book-title')).to_be_visible()
        assert phone.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Editor must fit a narrow screen'
        phone.screenshot(path=str(output / 'editor-mobile.png'), full_page=True)
        assert not errors, errors
        browser.close()
    print('Editor browser checks passed: forms, preview, undo, imports, YAML/HTML exports, drafts, and mobile layout.')


if __name__ == '__main__':
    main()
