"""Optional end-to-end editor checks. Supports Chromium, Firefox, and WebKit."""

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
        engine = os.environ.get('BOOK_NOTES_BROWSER', 'chromium')
        if engine not in ('chromium', 'firefox', 'webkit'):
            raise ValueError('BOOK_NOTES_BROWSER must be chromium, firefox, or webkit')
        options = {"headless": True}
        if engine == 'chromium' and os.environ.get("BOOK_NOTES_CHROMIUM"):
            options["executable_path"] = os.environ["BOOK_NOTES_CHROMIUM"]
        browser = getattr(playwright, engine).launch(**options)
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
        expect(page.locator('#copy-export')).to_be_disabled()
        page.locator('#load-example').click()
        expect(page.locator('#field-book-title')).to_have_value('The Shape of an Idea')
        expect(page.locator('#download')).to_be_enabled()
        page.locator('#undo').click()
        expect(page.locator('#field-book-title')).to_have_value('')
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
        expect(page.locator('#validation-error')).to_contain_text('must include text')
        assert not page.locator('#field-references-0-title').evaluate('(field) => field.required')
        page.locator('#field-references-0-quote').fill('First quoted line.\nSecond quoted line.')
        page.locator('#field-references-0-note').fill('My notes about this passage.')
        expect(page.locator('#reference-list')).to_contain_text('First quoted line.')
        page.locator('#reference-more > summary').click()
        page.locator('#field-references-0-tags').fill('history\none, two')
        for action in ('#add-link', '#add-image', '#add-youtube'):
            expect(page.locator('#reference-editor').locator(action)).to_be_visible()
        page.locator('#add-link').click()
        expect(page.locator('#field-references-0-resources-0-url')).to_be_focused()
        page.locator('#field-references-0-resources-0-url').fill('https://example.com/article')
        page.locator('#field-references-0-resources-0-title').fill('An article')
        page.locator('#resources .item').nth(0).locator('details > summary').click()
        page.locator('#field-references-0-resources-0-image').fill('https://example.com/image.png')
        page.locator('#field-references-0-resources-0-alt').fill('Image description')
        page.evaluate("window.referenceControls = [...document.querySelectorAll('#reference-editor input, #reference-editor textarea')]")
        page.locator('#add-youtube').click()
        expect(page.locator('#field-references-0-resources-1-url')).to_be_focused()
        page.locator('#field-references-0-resources-1-url').fill('https://youtu.be/KBuJqUfO4-w')
        page.locator('#field-references-0-resources-1-title').fill('A video')
        page.locator('#resources .item').nth(1).locator('details > summary').click()
        page.locator('#field-references-0-resources-1-description').fill('Video caption')
        page.locator('#add-image').click()
        expect(page.locator('#field-references-0-resources-2-url')).to_be_focused()
        page.locator('#field-references-0-resources-2-url').fill('https://example.com/illustration.png')
        page.locator('#field-references-0-resources-2-alt').fill('An illustration')
        assert page.evaluate('window.referenceControls.every(control => control.isConnected && document.getElementById(control.id) === control)'), 'Adding content must keep existing fields attached'
        assert page.locator('#resources .item').evaluate_all('(items) => items.map(item => item.dataset.resourceType)') == ['link', 'youtube', 'image']
        expect(page.locator('#field-references-0-note')).to_have_value('My notes about this passage.')
        expect(page.locator('#field-references-0-resources-0-image')).to_have_value('https://example.com/image.png')
        video_url = page.locator('#field-references-0-resources-1-url')

        video_url.click()
        expect(video_url).to_be_focused()
        video_url.press('End')
        video_url.press_sequentially('?t=30')
        expect(page.locator('#preview-status')).to_have_text('Preview is up to date.')
        expect(video_url).to_be_focused()
        expect(video_url).to_have_value('https://youtu.be/KBuJqUfO4-w?t=30')
        assert video_url.evaluate('(input) => input.selectionStart === input.value.length && input.selectionEnd === input.value.length'), 'Preview updates must preserve the caret'
        for width, height in ((1440, 1000), (1024, 768), (820, 600)):
            page.set_viewport_size({'width': width, 'height': height})
            video_url.click()
            expect(video_url).to_be_focused()
            assert video_url.evaluate('(input) => { const r = input.getBoundingClientRect(); return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === input; }'), 'Pointer hit testing must match the visible URL input'
            assert page.evaluate('document.documentElement.scrollHeight <= innerHeight + 1'), 'Desktop form and preview must fit beneath the actual header height'
        page.set_viewport_size({'width': 1440, 'height': 1000})
        expect(page.locator('#download')).to_be_enabled()
        preview = page.frame_locator('#preview')
        expect(preview.locator('.reference-quote')).to_have_text('First quoted line.\nSecond quoted line.')
        expect(preview.locator('.reference-card h3')).to_have_count(0)
        expect(preview.locator('.book-link')).to_have_text('Publisher')
        expect(preview.locator('.link-preview')).to_have_count(1)
        expect(preview.locator('.video-play')).to_have_count(1)
        expect(preview.locator('.image-resource')).to_have_count(1)
        expect(preview.locator('.reference-card')).to_have_count(1)
        page.screenshot(path=str(output / 'editor-desktop.png'), full_page=True)

        page.locator('#duplicate-reference').click()
        expect(page.locator('#field-references-1-title')).to_have_value('')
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
        assert 'title' not in exported_data['references'][0]
        assert exported_data['references'][0]['quote'] == 'First quoted line.\nSecond quoted line.'
        assert exported_data['references'][0]['tags'] == ['history', 'one, two']
        assert exported_data['references'][0]['resources'][0]['image'] == 'https://example.com/image.png'
        assert 'image' not in exported_data['references'][0]['resources'][1]
        assert exported_data['references'][0]['note'] == 'My notes about this passage.'
        assert exported_data['references'][0]['resources'][2]['type'] == 'image'
        assert 'title' not in exported_data['references'][0]['resources'][2]

        # Exercise both clipboard outcomes without changing the system clipboard.
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async text => { window.copiedExport = text; }}})")
        page.locator('#copy-export').click()
        expect(page.locator('#file-status')).to_contain_text('Copied YAML')
        copied_yaml = page.evaluate('window.copiedExport')
        assert copied_yaml == exported_yaml.read_text()
        assert yaml.safe_load(copied_yaml) == exported_data
        expect(page.locator('#copy-dialog')).not_to_be_visible()

        for unavailable in (False, True):
            page.evaluate("unavailable => Object.defineProperty(navigator, 'clipboard', {configurable: true, value: unavailable ? undefined : {writeText: async () => { throw new Error('Clipboard denied'); }}})", unavailable)
            page.locator('#copy-export').click()
            expect(page.locator('#copy-dialog')).to_be_visible()
            expect(page.locator('#copy-output')).to_have_value(copied_yaml)
            assert page.locator('#copy-output').evaluate('(field) => field.readOnly && field.selectionStart === 0 && field.selectionEnd === field.value.length')
            page.locator('#select-copy').click()
            expect(page.locator('#copy-output')).to_be_focused()
            page.locator('#copy-dialog').get_by_role('button', name='Close', exact=True).click()
            expect(page.locator('#copy-export')).to_be_focused()

        page.locator('#export-format').select_option('html')
        expect(page.locator('#copy-export')).to_have_text('Copy HTML')
        with page.expect_download() as pending:
            page.locator('#download').click()
        exported_html = output / 'editor-export.html'
        pending.value.save_as(exported_html)
        reader = context.new_page()
        reader.on('pageerror', lambda error: errors.append(str(error)))
        reader.goto(exported_html.as_uri())
        expect(reader.locator('#book-title')).to_have_text('A new reading list')
        expect(reader.locator('.reference-quote')).to_have_text('First quoted line.\nSecond quoted line.')
        expect(reader.locator('.reference-card h3')).to_have_count(0)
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

        page.locator('#paste-config').click()
        expect(page.locator('#paste-yaml')).to_be_focused()
        page.get_by_role('button', name='Load YAML', exact=True).click()
        expect(page.locator('#paste-error')).to_contain_text('Paste a YAML config first')
        for invalid in ('book: [broken', 'book: {title: Invalid}\nreferences: [{page: 5}]',
                        'book: {title: Invalid, links: [{label: Bad, url: "javascript:alert(1)"}]}\nreferences: []'):
            page.locator('#paste-yaml').fill(invalid)
            page.get_by_role('button', name='Load YAML', exact=True).click()
            expect(page.locator('#paste-error')).to_contain_text('has not been replaced')
            expect(page.locator('#field-book-title')).to_have_value('A new reading list')
            expect(page.locator('#paste-yaml')).to_have_value(invalid)
        page.locator('#cancel-paste').click()
        expect(page.locator('#paste-dialog')).not_to_be_visible()
        expect(page.locator('#paste-config')).to_be_focused()
        page.locator('#paste-config').click()
        page.keyboard.press('Escape')
        expect(page.locator('#paste-dialog')).not_to_be_visible()

        pasted = yaml.safe_load(copied_yaml)
        pasted['book']['title'] = 'Pasted reading list'
        page.locator('#paste-config').click()
        page.locator('#paste-yaml').fill(yaml.safe_dump(pasted, allow_unicode=True))
        page.get_by_role('button', name='Load YAML', exact=True).click()
        expect(page.locator('#paste-dialog')).not_to_be_visible()
        expect(page.locator('#field-book-title')).to_have_value('Pasted reading list')
        expect(preview.locator('#book-title')).to_have_text('Pasted reading list')
        expect(preview.locator('.reference-card h3')).to_have_count(0)
        page.locator('#export-format').select_option('yaml')
        with page.expect_download() as pending:
            page.locator('#download').click()
        pasted_export = output / 'pasted-export.yaml'
        pending.value.save_as(pasted_export)
        assert build.load_data(pasted_export) == build.validate(pasted)
        page.locator('#undo').click()
        expect(page.locator('#field-book-title')).to_have_value('A new reading list')

        page.locator('#preview-size').select_option('phone')
        assert page.locator('#preview').bounding_box()['width'] <= 391
        if page.evaluate("(() => { try { return !!localStorage.getItem('book-reference-editor:draft:v1'); } catch { return false; } })()"):
            page.reload()
            expect(page.locator('#field-book-title')).to_have_value('A new reading list')
            expect(page.locator('#file-status')).to_contain_text('Restored')

            updated_editor = output / 'updated-editor-test.html'
            updated_editor.write_text(build_editor.editor_html(build.ROOT / 'examples/book.yaml'), encoding='utf-8')
            updated = context.new_page()
            updated.on('pageerror', lambda error: errors.append(str(error)))
            updated.goto(updated_editor.as_uri())
            legacy = build_editor.editor_config(build.ROOT / 'examples/six-math-essentials.yaml')
            updated.evaluate("config => localStorage.setItem('book-reference-editor:draft:v1', JSON.stringify({version: 1, config, selected: 0, sourceName: 'book.yaml'}))", legacy)
            updated.reload()
            expect(updated.locator('#field-book-title')).to_have_value('Example book')
            expect(updated.frame_locator('#preview').locator('#book-title')).to_have_text('Example book')
            expect(updated.locator('#file-status')).to_contain_text('updated example')
            updated.locator('#undo').click()
            expect(updated.locator('#field-book-title')).to_have_value('Six Math Essentials')
            updated.reload()
            expect(updated.locator('#field-book-title')).to_have_value('Six Math Essentials')
            legacy['references'][0]['quote'] = 'A quote added by the reader.'
            updated.evaluate("config => localStorage.setItem('book-reference-editor:draft:v1', JSON.stringify({version: 1, config, selected: 0, sourceName: 'book.yaml'}))", legacy)
            updated.reload()
            expect(updated.locator('#field-book-title')).to_have_value('Six Math Essentials')
            expect(updated.locator('#field-references-0-quote')).to_have_value('A quote added by the reader.')
            updated.close()

        mobile = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=engine != 'firefox', has_touch=True)
        mobile.route('https://**', lambda route: route.abort())
        phone = mobile.new_page()
        phone.on('pageerror', lambda error: errors.append(str(error)))
        phone.goto(editor.as_uri())
        expect(phone.locator('#field-book-title')).to_be_visible()
        phone.locator('#paste-config').click()
        expect(phone.locator('#paste-yaml')).to_be_focused()
        assert phone.locator('#paste-dialog').bounding_box()['width'] <= 390
        phone.locator('#cancel-paste').click()
        phone.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: undefined})")
        phone.locator('#copy-export').click()
        expect(phone.locator('#copy-output')).to_be_visible()
        assert phone.locator('#copy-dialog').bounding_box()['width'] <= 390
        phone.locator('#copy-dialog').get_by_role('button', name='Close', exact=True).click()
        assert phone.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Editor must fit a narrow screen'
        phone.screenshot(path=str(output / 'editor-mobile.png'), full_page=True)

        if engine != 'firefox':
            tablet_context = browser.new_context(viewport={'width': 820, 'height': 1180}, is_mobile=True, has_touch=True)
            tablet_context.route('https://**', lambda route: route.abort())
            tablet_context.route('http://**', lambda route: route.abort())
            tablet = tablet_context.new_page()
            tablet.on('pageerror', lambda error: errors.append(str(error)))
            tablet.goto(editor.as_uri())
            tablet.locator('#reference-list button').first.click()
            tablet.locator('#add-youtube').tap()
            group = tablet.locator('#resources .item').last
            group.get_by_label('Video title (optional)', exact=True).fill('Tablet video')
            tablet_url = group.locator('input[type="url"]').first
            tablet_url.fill('https://youtu.be/KBuJqUfO4-w')
            for width, height in ((820, 1180), (1180, 820)):
                tablet.set_viewport_size({'width': width, 'height': height})
                assert tablet.evaluate("matchMedia('(any-pointer: coarse)').matches")
                tablet_url.tap()
                expect(tablet_url).to_be_focused()
                expect(group.locator('input[type="url"]')).to_have_count(1)
                assert tablet_url.evaluate('(input) => parseFloat(getComputedStyle(input).fontSize) >= 16')
                assert tablet.evaluate("getComputedStyle(document.querySelector('.form-pane')).overflowY === 'visible'"), 'Tablets should scroll the document, not a nested form pane'
                assert tablet.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Tablet editor must not overflow sideways'
                tablet_url.press('End')
                tablet_url.press_sequentially('?t=30' if width == 820 else '&feature=share')
                expect(tablet.locator('#preview-status')).to_have_text('Preview is up to date.')
                expect(tablet_url).to_be_focused()
                assert tablet_url.evaluate('(input) => input.selectionStart === input.value.length'), 'Tablet preview updates must preserve the caret'
            tablet.screenshot(path=str(output / 'editor-tablet.png'), full_page=True)
            tablet_context.close()
        assert not errors, errors
        browser.close()
    print('Editor browser checks passed: forms, quotes without titles, preview, undo, file/paste imports, YAML/HTML downloads and copying, drafts, and mobile layout.')


if __name__ == '__main__':
    main()
