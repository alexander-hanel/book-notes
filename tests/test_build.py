import copy
from html.parser import HTMLParser
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build


class ResourceElements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "book": {"title": "A test book"},
            "references": [{"page": 5, "title": "Ada", "resources": []}],
        }

    def test_sorts_and_groups_pages_preserving_order_within_a_page(self):
        self.data["references"] = [
            {"page": 25, "title": "Later"},
            {"page": 5, "title": "First"},
            {"page": 5, "title": "Second"},
        ]
        html = build.render(build.validate(self.data))
        self.assertEqual(html.count('class="page-column"'), 2)
        self.assertLess(html.index('id="page-5"'), html.index('id="page-25"'))
        self.assertLess(html.index('>First</h3>'), html.index('>Second</h3>'))

    def test_input_is_escaped_in_text_attributes_and_metadata(self):
        payload = '</script><script>alert("hello")</script>'
        self.data["book"]["title"] = payload
        self.data["book"]["links"] = [{"label": payload, "url": "https://example.com/?x=%22&y=1"}]
        ref = self.data["references"][0]
        ref.update(title=payload, quote=payload, kind='" onclick="alert(1)', note=payload, tags=[payload])
        ref["resources"] = [{"title": payload, "url": "https://example.com/?x=%22&y=1"}]
        html = build.render(build.validate(self.data))
        self.assertNotIn(payload, html)
        self.assertNotIn('kind="" onclick=', html)
        self.assertIn('&lt;/script&gt;', html)
        self.assertIn('x=%22&amp;y=1', html)

    def test_user_content_cannot_expand_template_tokens(self):
        self.data["book"]["title"] = "{{CSS}} {{JS}}"
        html = build.render(build.validate(self.data))
        self.assertIn('<h1 id="book-title">{{CSS}} {{JS}}</h1>', html)

    def test_invalid_pages_are_rejected(self):
        for page in [0, -1, 2.5, "5", True, None]:
            with self.subTest(page=page):
                self.data["references"][0]["page"] = page
                with self.assertRaisesRegex(build.InputError, r"references\[0\].page"):
                    build.validate(self.data)

    def test_invalid_shapes_and_unknown_fields_are_rejected(self):
        for data in [[], {}, {"book": "title", "references": []}, {"book": {"title": " "}, "references": []}, {"book": {"title": "A", "typo": 1}, "references": []}, {"book": {"title": "A"}, "references": "not a list"}]:
            with self.subTest(data=data), self.assertRaises(build.InputError):
                build.validate(data)

    def test_invalid_optional_fields_are_rejected(self):
        for field, value in [("tags", "one"), ("tags", [None]), ("resources", {}), ("description", 42), ("quote", 42), ("quote", None), ("kind", ""), ("resouces", [])]:
            data = copy.deepcopy(self.data)
            data["references"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(build.InputError):
                build.validate(data)

    def test_book_links_validate_labels_and_destinations(self):
        invalid = [
            None, "https://example.com", {}, [None], [{}],
            [{"label": " ", "url": "https://example.com"}],
            [{"label": 42, "url": "https://example.com"}],
            [{"label": "Publisher", "url": "javascript:alert(1)"}],
            [{"label": "Publisher", "url": "/relative"}],
            [{"label": "Publisher", "url": "https://user:password@example.com"}],
            [{"label": "Publisher", "url": "https://example.com", "typo": True}],
        ]
        for links in invalid:
            self.data["book"]["links"] = links
            with self.subTest(links=links), self.assertRaisesRegex(build.InputError, r"book\.links"):
                build.validate(self.data)

    def test_book_links_follow_author_and_preserve_order(self):
        self.data["book"].update(author="An author", edition="An edition", links=[
            {"label": "Buy the book", "url": "https://example.com/buy?edition=1&format=paper"},
            {"label": "Publisher", "url": "https://example.com/publisher"},
        ])
        html = build.render(build.validate(self.data))
        links = [attrs for tag, attrs in ResourceElements(html).elements if tag == "a" and attrs.get("class") == "book-link"]
        self.assertEqual([link["href"] for link in links], [link["url"] for link in self.data["book"]["links"]])
        self.assertTrue(all(link["target"] == "_blank" and "noopener" in link["rel"] for link in links))
        self.assertLess(html.index('class="book-author"'), html.index('<nav aria-label="Book links">'))
        self.assertLess(html.index('<nav aria-label="Book links">'), html.index('class="book-edition"'))
        del self.data["book"]["author"]
        self.assertIn('<nav aria-label="Book links">', build.render(build.validate(self.data)))
        self.data["book"]["links"] = []
        self.assertNotIn('<nav aria-label="Book links">', build.render(build.validate(self.data)))
        del self.data["book"]["links"]
        self.assertNotIn('<nav aria-label="Book links">', build.render(build.validate(self.data)))

    def test_only_absolute_http_urls_without_credentials_are_allowed(self):
        for url in ["javascript:alert(1)", "data:text/html,hello", "//example.com", "/local.png", "https://", "https://example.com\n.evil", "https://user:pass@example.com", "https://[bad", "https://example.com:bad", "https://example.com\\@evil.com"]:
            with self.subTest(url=url), self.assertRaises(build.InputError):
                build.safe_url(url, "resource.url")
        self.assertEqual(build.safe_url("https://example.com/a?q=1", "url"), "https://example.com/a?q=1")

    def test_supported_youtube_urls(self):
        video = "KBuJqUfO4-w"
        for url in [f"https://www.youtube.com/watch?v={video}&t=30", f"https://youtu.be/{video}", f"https://www.youtube.com/embed/{video}", f"https://www.youtube-nocookie.com/embed/{video}", f"https://m.youtube.com/shorts/{video}", f"https://www.youtube.com/live/{video}"]:
            with self.subTest(url=url):
                self.assertEqual(build.youtube_id(url, "url"), video)

    def test_youtube_hosts_and_ids_are_validated(self):
        for url in ["https://youtube.com.evil.com/watch?v=KBuJqUfO4-w", "https://evil.com/KBuJqUfO4-w", "https://youtube.com/playlist?list=123", "https://youtu.be/short", "https://youtube.com/embed/a%22onclick="]:
            with self.subTest(url=url), self.assertRaises(build.InputError):
                build.youtube_id(url, "url")

    def test_resource_types_and_text_fields_are_validated(self):
        for resource in [{"type": "video", "title": "Hello", "url": "https://example.com"}, {"type": "link", "title": 123, "url": "https://example.com"}, {"type": "youtube", "title": "Video", "url": "https://example.com"}]:
            self.data["references"][0]["resources"] = [resource]
            with self.subTest(resource=resource), self.assertRaises(build.InputError):
                build.validate(self.data)

    def test_images_have_alt_text_and_videos_have_external_fallbacks(self):
        self.data["references"][0]["resources"] = [
            {"type": "image", "title": "Portrait", "url": "https://example.com/image.png", "alt": 'A "portrait"'},
            {"type": "youtube", "title": "Demonstration", "url": "https://youtu.be/KBuJqUfO4-w"},
        ]
        html = build.render(build.validate(self.data))
        self.assertIn('alt="A &quot;portrait&quot;"', html)
        self.assertIn('data-video-id="KBuJqUfO4-w"', html)
        self.assertIn('href="https://youtu.be/KBuJqUfO4-w"', html)
        self.assertNotIn('<iframe', html)

    def test_link_preview_opens_destination_instead_of_image(self):
        resource = {
            "title": "Read about Ada",
            "url": "https://example.com/article?x=1&y=2",
            "image": "https://images.example.com/portrait.jpg?size=400&format=jpg",
            "alt": 'Ada’s "portrait"',
            "description": "More about Ada",
        }
        self.data["references"][0]["resources"] = [resource]
        normalized = build.validate(self.data)["references"][0]["resources"][0]
        html = build.render_resource(normalized)
        elements = ResourceElements(html).elements
        links = [attrs for tag, attrs in elements if tag == "a"]
        images = [attrs for tag, attrs in elements if tag == "img"]
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["href"], resource["url"])
        self.assertEqual(links[0]["target"], "_blank")
        self.assertIn("noopener", links[0]["rel"])
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0]["src"], resource["image"])
        self.assertEqual(images[0]["alt"], resource["alt"])
        self.assertEqual(images[0]["loading"], "lazy")
        self.assertIn(resource["title"], html)
        self.assertIn(resource["description"], html)

    def test_preview_escapes_attributes_and_defaults_alt_to_title(self):
        payload = '\"><script>alert(1)</script>'
        self.data["references"][0]["resources"] = [{
            "type": "link", "title": payload, "description": payload,
            "url": "https://example.com/article", "image": 'https://example.com/a"b.png',
        }]
        resource = build.validate(self.data)["references"][0]["resources"][0]
        html = build.render_resource(resource)
        elements = ResourceElements(html).elements
        self.assertNotIn("script", [tag for tag, _ in elements])
        image = next(attrs for tag, attrs in elements if tag == "img")
        self.assertEqual(image["alt"], payload)
        self.assertEqual(image["src"], resource["image"])
        self.assertNotIn(payload, html)

    def test_preview_image_validation_identifies_the_field(self):
        for image in [None, 42, "", " ", "javascript:alert(1)", "data:image/png;base64,abc", "//example.com/image.png", "local.png", "https://user:pass@example.com/image.png"]:
            self.data["references"][0]["resources"] = [{"type": "link", "title": "Preview", "url": "https://example.com", "image": image}]
            with self.subTest(image=image), self.assertRaisesRegex(build.InputError, r"references\[0\]\.resources\[0\]\.image"):
                build.validate(self.data)
        for kind in ("image", "youtube"):
            self.data["references"][0]["resources"] = [{"type": kind, "title": "Preview", "url": "https://youtu.be/KBuJqUfO4-w", "image": "https://example.com/image.png"}]
            with self.subTest(kind=kind), self.assertRaisesRegex(build.InputError, "only supported for link"):
                build.validate(self.data)

    def test_empty_companion_renders(self):
        self.data["references"] = []
        html = build.render(build.validate(self.data))
        self.assertIn("No references yet.", html)
        self.assertIn("0 references across 0 pages", html)

    def test_quote_follows_title_is_searchable_and_can_be_omitted(self):
        self.data["references"][0].update(quote="A recorded observation.\nA second line.", subtitle="Subtitle")
        ref = build.validate(self.data)["references"][0]
        html = build.render_reference(ref, 1)
        self.assertIn('</h3><blockquote class="reference-quote"><p>A recorded observation.\nA second line.</p></blockquote><p class="subtitle">', html)
        article = ResourceElements(html).elements[0][1]
        self.assertIn('a recorded observation.\na second line.', article['data-search'])
        for quote in ("", "  \n  "):
            self.data["references"][0]["quote"] = quote
            ref = build.validate(self.data)["references"][0]
            self.assertNotIn('<blockquote', build.render_reference(ref, 1))
        del self.data["references"][0]["quote"]
        ref = build.validate(self.data)["references"][0]
        self.assertNotIn('<blockquote', build.render_reference(ref, 1))

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "Optional PyYAML not installed")
    def test_yaml_preserves_quotes_links_and_preview_fields(self):
        import yaml
        self.data["book"]["links"] = [{"label": "Publisher", "url": "https://example.com/publisher"}]
        self.data["references"][0]["quote"] = "A quoted passage.\nA second line."
        self.data["references"][0]["resources"] = [{
            "type": "link", "title": "Preview", "url": "https://example.com/article",
            "image": "https://example.com/portrait.jpg", "alt": "A portrait",
        }]
        with tempfile.TemporaryDirectory() as directory:
            yaml_path = Path(directory) / "book.yaml"
            yaml_path.write_text(yaml.safe_dump(self.data), encoding="utf-8")
            self.assertEqual(build.load_data(yaml_path), build.validate(self.data))

    def test_quote_without_title_renders_without_an_empty_heading(self):
        quote = 'First line with <markup> & "quotes".\nSecond line.'
        for fields in ({}, {"title": ""}, {"title": "  \n  "}):
            with self.subTest(fields=fields):
                self.data["references"] = [{"page": 5, "quote": quote, **fields}]
                ref = build.validate(self.data)["references"][0]
                self.assertEqual(ref["title"], "")
                html = build.render_reference(ref, 1)
                self.assertIn('<blockquote class="reference-quote">', html)
                self.assertIn('&lt;markup&gt; &amp; &quot;quotes&quot;', html)
                self.assertNotIn('<h3', html)
                self.assertNotIn('aria-labelledby=', html)
                self.assertNotIn('class="resources"', html)
                article = ResourceElements(html).elements[0][1]
                self.assertEqual(article["aria-label"], "Quote on page 5")
                self.assertIn(quote.lower(), article["data-search"])

    def test_reference_requires_some_content(self):
        for fields in ({}, {"title": "", "quote": ""}, {"title": " \n", "quote": " \n"}, {"note": "  ", "tags": ["tag"]}):
            with self.subTest(fields=fields):
                self.data["references"] = [{"page": 5, **fields}]
                with self.assertRaisesRegex(build.InputError, r"references\[0\] must include text"):
                    build.validate(self.data)

    def test_reference_can_contain_notes_or_media_without_titles(self):
        for content in (
            {"note": "Notes without a title."},
            {"description": "Context without a title."},
            {"resources": [{"type": "link", "url": "https://example.com/article?a=1&b=2"}]},
            {"resources": [{"type": "image", "url": "https://example.com/image.png"}]},
            {"resources": [{"type": "youtube", "url": "https://youtu.be/KBuJqUfO4-w"}]},
        ):
            with self.subTest(content=content):
                self.data["references"] = [{"page": 5, **content}]
                ref = build.validate(self.data)["references"][0]
                html = build.render_reference(ref, 1)
                self.assertNotIn('<h3', html)
                self.assertIn('aria-label="Reference on page 5"', html)
                if ref["resources"]:
                    self.assertEqual(ref["resources"][0]["title"], "")

    def test_one_reference_renders_text_and_all_media_together(self):
        self.data["references"] = [{"page": 5, "quote": "A passage.", "note": "My notes.", "resources": [
            {"type": "link", "url": "https://example.com/article?a=1&b=2"},
            {"type": "image", "url": "https://example.com/image.png", "alt": "An illustration"},
            {"type": "youtube", "url": "https://youtu.be/KBuJqUfO4-w"},
        ]}]
        html = build.render_reference(build.validate(self.data)["references"][0], 1)
        self.assertEqual(html.count('<article'), 1)
        for value in ('A passage.', 'My notes.', 'class="resource-link"', 'class="image-resource"', 'class="video-resource"'):
            self.assertIn(value, html)
        self.assertIn('>https://example.com/article?a=1&amp;b=2</strong>', html)
        self.assertIn('aria-label="Load video: YouTube video"', html)
        self.assertNotIn('<figcaption', html)

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "Optional PyYAML not installed")
    def test_unsafe_yaml_tags_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "unsafe.yaml"
            source.write_text('!!python/object/apply:builtins.str ["test"]', encoding="utf-8")
            with self.assertRaisesRegex(build.InputError, "Invalid YAML"):
                build.load_data(source)

    def test_cli_builds_from_another_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested" / "companion.html"
            result = subprocess.run([sys.executable, str(build.ROOT / "build.py"), str(build.ROOT / "tests/fixtures/book.yaml"), "-o", str(output)], cwd=directory, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Ada Lovelace", output.read_text(encoding="utf-8"))

    def test_invalid_input_leaves_existing_output_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid.yaml"
            output = Path(directory) / "existing.html"
            source.write_text('{"broken":', encoding="utf-8")
            output.write_text("Keep this output", encoding="utf-8")
            result = subprocess.run([sys.executable, str(build.ROOT / "build.py"), str(source), "-o", str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Invalid YAML", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(output.read_text(), "Keep this output")

    def test_cli_refuses_to_overwrite_its_input(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "book.yaml"
            contents = 'book:\n  title: A book\nreferences: []\n'
            source.write_text(contents, encoding="utf-8")
            result = subprocess.run([sys.executable, str(build.ROOT / "build.py"), str(source), "-o", str(source)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(source.read_text(), contents)


if __name__ == "__main__":
    unittest.main()
