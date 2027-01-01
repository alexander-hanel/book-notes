#!/usr/bin/env python3
"""Build a standalone, horizontally scrolling book companion."""

from __future__ import annotations

import argparse
from collections import defaultdict
from html import escape
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit


ROOT = Path(__file__).resolve().parent
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtube-nocookie.com", "www.youtube-nocookie.com"}


class InputError(ValueError):
    """An error in the user's companion file."""


def text_field(data, key, path, *, required=False, default=""):
    value = data.get(key, default)
    if not isinstance(value, str) or (required and not value.strip()):
        raise InputError(f"{path}.{key} must be {'a non-empty' if required else 'a'} string.")
    return value.strip()


def check_keys(data, allowed, path):
    if not isinstance(data, dict):
        raise InputError(f"{path} must be an object / YAML mapping.")
    unknown = set(data) - set(allowed)
    if unknown:
        raise InputError(f"{path}: unknown field(s): {', '.join(sorted(map(str, unknown)))}.")


def safe_url(value, path):
    if not isinstance(value, str) or not value or re.search(r"[\s\x00-\x1f\x7f\\]", value):
        raise InputError(f"{path} must be an absolute HTTP or HTTPS URL without whitespace.")
    try:
        parts = urlsplit(value)
        port = parts.port
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None or parts.password is not None:
            raise ValueError
    except ValueError:
        raise InputError(f"{path} must be an absolute HTTP or HTTPS URL without credentials.") from None
    return value


def youtube_id(url, path):
    parts = urlsplit(url)
    host = parts.hostname
    segments = parts.path.strip("/").split("/")
    video_id = ""
    if host in {"youtu.be", "www.youtu.be"} and len(segments) == 1:
        video_id = segments[0]
    elif host in YOUTUBE_HOSTS:
        if parts.path == "/watch":
            video_id = parse_qs(parts.query).get("v", [""])[0]
        elif len(segments) == 2 and segments[0] in {"embed", "shorts", "live"}:
            video_id = segments[1]
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise InputError(f"{path} must be a YouTube video URL (watch, youtu.be, embed, shorts, or live).")
    return video_id


def validate(data):
    check_keys(data, {"book", "references"}, "input")
    book = data.get("book")
    check_keys(book, {"title", "author", "description", "edition", "links"}, "book")
    normalized = {"book": {
        key: text_field(book, key, "book", required=key == "title")
        for key in ("title", "author", "description", "edition")
    }, "references": []}
    links = book.get("links", [])
    if not isinstance(links, list):
        raise InputError("book.links must be a list (an empty list is allowed).")
    normalized["book"]["links"] = []
    for index, link in enumerate(links):
        path = f"book.links[{index}]"
        check_keys(link, {"label", "url"}, path)
        normalized["book"]["links"].append({
            "label": text_field(link, "label", path, required=True),
            "url": safe_url(text_field(link, "url", path, required=True), f"{path}.url"),
        })
    references = data.get("references")
    if not isinstance(references, list):
        raise InputError("references must be a list (an empty list is allowed).")
    for index, ref in enumerate(references):
        path = f"references[{index}]"
        check_keys(ref, {"page", "title", "quote", "kind", "subtitle", "description", "note", "tags", "resources"}, path)
        page = ref.get("page")
        if type(page) is not int or page < 1:
            raise InputError(f"{path}.page must be a positive integer.")
        result = {"page": page}
        for key in ("title", "quote", "kind", "subtitle", "description", "note"):
            result[key] = text_field(ref, key, path, required=key == "kind", default="reference" if key == "kind" else "")
        tags = ref.get("tags", [])
        if not isinstance(tags, list) or any(not isinstance(tag, str) or not tag.strip() for tag in tags):
            raise InputError(f"{path}.tags must be a list of non-empty strings.")
        result["tags"] = [tag.strip() for tag in tags]
        resources = ref.get("resources", [])
        if not isinstance(resources, list):
            raise InputError(f"{path}.resources must be a list.")
        result["resources"] = []
        for resource_index, resource in enumerate(resources):
            rpath = f"{path}.resources[{resource_index}]"
            check_keys(resource, {"type", "title", "url", "description", "alt", "image"}, rpath)
            item = {key: text_field(resource, key, rpath, required=key == "url", default="link" if key == "type" else "") for key in ("type", "title", "url", "description", "alt", "image")}
            if item["type"] not in {"link", "youtube", "image"}:
                raise InputError(f"{rpath}.type must be link, youtube, or image.")
            item["url"] = safe_url(item["url"], f"{rpath}.url")
            if "image" in resource:
                if item["type"] != "link":
                    raise InputError(f"{rpath}.image is only supported for link resources.")
                item["image"] = safe_url(item["image"], f"{rpath}.image")
            if item["type"] == "youtube":
                item["video_id"] = youtube_id(item["url"], f"{rpath}.url")
            result["resources"].append(item)
        if not any(result[key] for key in ("title", "quote", "subtitle", "description", "note")) and not result["resources"]:
            raise InputError(f"{path} must include text, a link, an image, or a video.")
        normalized["references"].append(result)
    normalized["references"].sort(key=lambda ref: ref["page"])
    return normalized


def load_data(source):
    try:
        content = source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise InputError(f"Cannot read {source}: {exc}") from None
    if source.suffix.lower() not in {".yaml", ".yml"}:
        raise InputError("Input file must end in .yaml or .yml.")
    try:
        import yaml
    except ImportError:
        raise InputError("The Python build tools need PyYAML. Run: python3 -m pip install -r requirements.txt. Or use editor.html directly.") from None
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise InputError(f"Invalid YAML: {exc}") from None
    return validate(data)


def external_link(url, body, class_name=""):
    return f'<a class="{class_name}" href="{escape(url)}" target="_blank" rel="noopener noreferrer">{body}</a>'


def render_resource(resource):
    display_title = resource["title"] or {"youtube": "YouTube video", "image": "Image"}.get(resource["type"], resource["url"])
    title = escape(display_title)
    description = f'<span class="resource-description">{escape(resource["description"])}</span>' if resource["description"] else ""
    domain = escape(urlsplit(resource["url"]).hostname.removeprefix("www."))
    if resource["type"] == "youtube":
        video = resource["video_id"]
        return f'''<div class="video-resource">
            <div class="video-stage" data-video-id="{video}">
              <button class="video-play js-only" type="button" aria-label="Load video: {title}" data-title="{title}">
                <span class="play-symbol" aria-hidden="true">▶</span>
                <strong>{title}</strong><span class="video-action">Load video</span>
              </button>
              <noscript><p>{title}</p></noscript>
            </div>
            <div class="video-caption">{external_link(resource["url"], 'Watch on YouTube <span aria-hidden="true">↗</span>')}{description}</div>
          </div>'''
    if resource["type"] == "image":
        alt = escape(resource["alt"] or display_title)
        body = f'<img src="{escape(resource["url"])}" alt="{alt}" loading="lazy" referrerpolicy="no-referrer">'
        caption = f'<figcaption>{escape(resource["title"])}{description}</figcaption>' if resource["title"] or description else ""
        return f'<figure class="image-resource">{external_link(resource["url"], body)}{caption}</figure>'
    if resource["image"]:
        alt = escape(resource["alt"] or display_title)
        return external_link(resource["url"], f'''<span class="link-preview-image">
          <img src="{escape(resource["image"])}" alt="{alt}" loading="lazy" decoding="async" referrerpolicy="no-referrer">
        </span><span class="link-preview-caption"><span class="resource-domain">{domain}</span>
          <strong>{title}</strong>{description}
        </span>''', "link-preview")
    return external_link(resource["url"], f'''<span class="resource-copy"><span class="resource-domain">{domain}</span><strong>{title}</strong>{description}</span>
        <span class="resource-arrow" aria-hidden="true">↗</span>''', "resource-link")


def render_reference(ref, number):
    search_values = [str(ref["page"]), ref["title"], ref["quote"], ref["kind"], ref["subtitle"], ref["description"], ref["note"], *ref["tags"]]
    for resource in ref["resources"]:
        search_values.extend([resource["title"], resource["description"], resource["url"]])
    search = escape(" ".join(search_values).lower())
    tags = "".join(f'<span class="tag">{escape(tag)}</span>' for tag in ref["tags"])
    resources = "".join(render_resource(item) for item in ref["resources"])
    quote = f'<blockquote class="reference-quote"><p>{escape(ref["quote"])}</p></blockquote>' if ref["quote"] else ""
    subtitle = f'<p class="subtitle">{escape(ref["subtitle"])}</p>' if ref["subtitle"] else ""
    description = f'<p class="description">{escape(ref["description"])}</p>' if ref["description"] else ""
    note = f'<aside class="reading-note"><span>Note</span><p>{escape(ref["note"])}</p></aside>' if ref["note"] else ""
    kind = f'<p class="kind-label">{escape(ref["kind"])}</p>' if ref["kind"] != "reference" else ""
    title = f'<h3 id="ref-{number}">{escape(ref["title"])}</h3>' if ref["title"] else ""
    label = f'aria-labelledby="ref-{number}"' if ref["title"] else f'aria-label="{"Quote" if ref["quote"] else "Reference"} on page {ref["page"]}"'
    return f'''<article class="reference-card" data-kind="{escape(ref["kind"])}" data-search="{search}" {label}>
        {kind}{title}{quote}{subtitle}{description}
        {f'<div class="resources">{resources}</div>' if resources else ''}{note}
        {f'<div class="tags">{tags}</div>' if tags else ''}
      </article>'''


def render(data):
    book = data["book"]
    references = data["references"]
    grouped = defaultdict(list)
    for number, ref in enumerate(references, 1):
        grouped[ref["page"]].append((number, ref))
    columns = []
    for page, refs in grouped.items():
        cards = "".join(render_reference(ref, number) for number, ref in refs)
        count = f'{len(refs)} reference{"s" if len(refs) != 1 else ""}'
        columns.append(f'''<section class="page-column" id="page-{page}" data-page="{page}" aria-labelledby="heading-{page}">
          <div class="page-heading"><h2 id="heading-{page}"><span>Page</span> {page}</h2><span class="page-count">{count}</span></div>
          <div class="page-cards">{cards}</div></section>''')
    if not columns:
        columns.append('<div class="initial-empty"><h2>No references yet.</h2><p>Add a reference in the editor or your YAML file, then export or rebuild this page.</p></div>')
    kinds = sorted({ref["kind"] for ref in references})
    page_links = "".join(f'<a href="#page-{page}" data-page="{page}"><span class="sr-only">Page </span>{page}</a>' for page in grouped)
    book_links = "".join(
        f'<li>{external_link(link["url"], escape(link["label"]), "book-link")}</li>'
        for link in book["links"]
    )
    replacements = {
        "TITLE": escape(book["title"]),
        "BYLINE": f'<p class="book-author">{escape(book["author"])}</p>' if book["author"] else "",
        "BOOK_LINKS": f'<nav aria-label="Book links"><ul class="book-links">{book_links}</ul></nav>' if book_links else "",
        "DESCRIPTION": f'<p class="book-description">{escape(book["description"])}</p>' if book["description"] else "",
        "EDITION": f'<p class="book-edition">{escape(book["edition"])}</p>' if book["edition"] else "",
        "PAGE_COUNT": str(len(grouped)),
        "REFERENCE_COUNT": str(len(references)),
        "KIND_OPTIONS": "".join(f'<option value="{escape(kind)}">{escape(kind.capitalize())}</option>' for kind in kinds),
        "COLUMNS": "".join(columns),
        "PAGE_LINKS": page_links,
        "CSS": (ROOT / "web" / "styles.css").read_text(encoding="utf-8"),
        "JS": (ROOT / "web" / "app.js").read_text(encoding="utf-8"),
    }
    template = (ROOT / "web" / "template.html").read_text(encoding="utf-8")
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda match: replacements[match.group(1)], template)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=ROOT / "examples" / "book.yaml", help="YAML source (default: examples/book.yaml)")
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "index.html", help="Output HTML (default: index.html in the project directory)")
    args = parser.parse_args(argv)
    try:
        if args.source.resolve() == args.output.resolve():
            raise InputError("Input and output must be different files.")
        data = load_data(args.source)
        html = render(data)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(html, encoding="utf-8")
    except (InputError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Built {args.output} ({len(data['references'])} references). Open it in your browser.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
