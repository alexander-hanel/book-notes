#!/usr/bin/env python3
"""Package the standalone editor; no build tools are needed to use editor.html."""

import argparse
import json
from pathlib import Path
import re
import sys

import build


def script_json(value):
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def editor_config(source):
    data = build.load_data(source)
    for reference in data["references"]:
        for resource in reference["resources"]:
            resource.pop("video_id", None)
            if not resource["image"]:
                del resource["image"]
    return data


def editor_html(source):
    data = editor_config(source)
    web = build.ROOT / "web"
    read = lambda filename: (web / filename).read_text(encoding="utf-8")
    bundle = {
        "initial": data,
        "sourceName": source.name,
        "reader": {"template": read("template.html"), "css": read("styles.css"), "js": read("app.js")},
    }
    # Recognize the old automatically saved example without replacing edited drafts.
    previous_example = build.ROOT / "examples/six-math-essentials.yaml"
    if source.resolve() == (build.ROOT / "examples/book.yaml").resolve() and previous_example.exists():
        bundle["previousExamples"] = [editor_config(previous_example)]
    replacements = {
        "EDITOR_CSS": read("editor.css"),
        "EDITOR_DATA": script_json(bundle),
        "YAML_JS": "/*\n" + read("vendor/js-yaml.LICENSE") + "*/\n" + read("vendor/js-yaml.min.js"),
        "CORE_JS": read("editor-core.js"),
        "EDITOR_JS": read("editor.js"),
    }
    for name in ("YAML_JS", "CORE_JS", "EDITOR_JS"):
        replacements[name] = re.sub(r"</script", r"<\\/script", replacements[name], flags=re.I)
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda match: replacements[match[1]], read("editor-template.html"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=build.ROOT / "examples/book.yaml")
    parser.add_argument("-o", "--output", type=Path, default=build.ROOT / "editor.html")
    args = parser.parse_args()
    try:
        if args.source.resolve() == args.output.resolve():
            raise build.InputError("Input and output must be different files.")
        html = editor_html(args.source)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(html, encoding="utf-8")
    except (build.InputError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Built {args.output}. Open it directly in your browser.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
