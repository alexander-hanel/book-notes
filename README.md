# Book references

**Clankered together Alexander Hanel**

Create and edit a horizontally scrolling book reference page in your browser.
The editor and the finished reader page are each a single HTML file.

## Use the editor

Open **`editor.html`** directly in a browser. Nothing needs to be installed and no
server or account is required. The supplied editor starts with the populated
`examples/book.yaml` sample: a fictional book with illustrative page numbers,
a quote without a title, and real resource links, an image preview, and a video.
Click **Load example** to return to the sample, or **New book** to start from scratch.

The original **Six Math Essentials** working example is kept in
[`examples/six-math-essentials.yaml`](examples/six-math-essentials.yaml).
Load it with **Open file**, or copy its contents into **Paste YAML**. It is not
the default starting book.

1. Edit the book title, author, edition, description, and purchase/publisher links.
2. Select a reference or click **Add reference**. Set its page, then add an optional
   title, quote, and notes in that reference's form.
3. Use **Add link**, **Add image**, or **Add YouTube video** inside the reference.
   A single reference can contain any combination and any number of these items.
   Category, subtitle, description, and tags are available under **More details**.
4. Check the live preview. Select **Phone width** to check the narrow layout.
5. Select **YAML config** or **HTML page**, then click **Download** or **Copy YAML** / **Copy HTML**.

**YAML config** is the editable source. **HTML page** is the finished reader you
can open or share. The HTML export also contains its source config, so either
format can be reopened through **Open file**. Older HTML files produced by the
Python-only generator do not contain a config; open their YAML source instead.

To store notes in a GitHub Gist, select **YAML config**, click **Copy YAML**, and
paste the contents into a Gist file named `notes.yaml`. Save the Gist to keep your
notes. To edit them later, copy the file's YAML text into **Paste YAML** and click
**Load YAML**. If automatic clipboard copying is unavailable, the editor shows
the exported text selected for manual copying with Ctrl+C or ⌘C.

**Open file** accepts `.yaml`, `.yml`, and HTML pages exported by this editor.
**Paste YAML** lets you paste a config directly in the browser, then click
**Load YAML** to edit it and update the preview. Invalid input shows an error
without replacing your current work. Files and pasted YAML may be up to 5 MB.
Imported YAML comments and formatting are not retained; the field values
are retained. Ordinary YAML mappings, lists, quoted strings, and multiline blocks
are supported. Custom tags and merge keys are not supported by the editor.

The editor saves a draft in browser storage when available. That draft is local
to the browser and may be unavailable if you move the HTML file, switch browsers,
use private browsing, or clear site data. Download a file to keep a durable copy.
Untouched examples update automatically when a rebuilt editor includes a new
sample. The original, unchanged Six Math Essentials sample is recognized too;
**Undo** can restore it after the update. Edited or explicitly imported drafts
are preserved. Click **Load example** to switch an edited draft to the bundled sample.
The root `index.html` reader has no draft storage; if that file shows old content, reopen
the current file or refresh the hosted page after publishing the rebuilt HTML.
Opening a config does not overwrite the original file; **Download** saves a new
copy. **Undo** restores the previous state after adding, removing, moving,
duplicating, creating a new book, loading the example, pasting YAML, or opening a
file. Text fields also support the browser's usual undo shortcut.

Required fields are marked with `*`. The editor identifies invalid or incomplete
fields and disables downloading and copying until they are fixed. During an incomplete edit, the
preview is explicitly marked as the last valid version.

Each reference is one container for its text, links, images, and videos. There
is no type picker: the add buttons create the appropriate fields directly.
Only the page number and some content are needed; a quote, notes, or a single
link, image, or video can stand alone without a reference title. Item titles
are optional too. Existing YAML files and their item order are preserved.
On touch devices, including iPads, the form and preview are stacked and the
whole page scrolls. Input text is larger to keep editing comfortable.

The editor contains all its scripts, styles, and YAML support. It works offline;
linked websites, remote images, and YouTube playback require internet access.
Reference and book content stays in your browser; opening a preview with remote
images or loading a video requests those resources from their respective hosts.

## YAML format

You can still edit the source file directly if you prefer:

```yaml
book:
  title: My book
  author: Book author
  edition: Paperback, 2026
  description: Notes and references for this edition.
  links:
    - label: Buy the book
      url: https://example.com/book
    - label: Publisher
      url: https://example.com/publisher

references:
  - page: 9
    title: Thales of Miletus
    quote: "" # Add your quoted passage, or leave empty.
    kind: person
    description: Context for this reference.
    note: Your notes.
    tags: [history, mathematics]
    resources:
      - type: link
        title: Thales of Miletus
        url: https://en.wikipedia.org/wiki/Thales_of_Miletus
        image: https://upload.wikimedia.org/wikipedia/commons/4/45/Thales.jpg
        alt: An engraved portrait of Thales
      - type: youtube
        title: The Difference Engine
        url: https://www.youtube.com/watch?v=KBuJqUfO4-w

  - page: 25
    quote: |
      Your quoted passage can stand alone without a title.
      Line breaks are preserved.
```

| Field | Required | Meaning |
| --- | --- | --- |
| `book.title` | Yes | Book title |
| `book.author`, `book.edition`, `book.description` | No | Book information |
| `book.links` | No | Links beneath the title and author; each has `label` and `url` |
| `references` | Yes | List of references; `[]` is a valid starting point |
| `page` | Yes | Positive integer; reader columns are sorted numerically |
| `title` | No | Reference title; hidden when omitted or empty |
| `quote` | No | Quoted text, beneath the title when there is one |
| `kind` | No | Any category, such as `person`; defaults to `reference` |
| `subtitle`, `description`, `note` | No | Additional context, in plain text |
| `tags` | No | List of strings, included in search |
| `resources` | No | List of links, YouTube videos, or images |

Repeat a page number to put references together in one column. References on the
same page keep their source order. Quotes preserve line breaks. Omit `quote` or
leave it empty to hide the section. A reference needs some text (title, quote,
notes, subtitle, or description) or at least one link, image, or video. For a
quote-only or media-only entry, omit `title` or leave it empty. Use YAML's `|`
syntax for a multiline quote:

```yaml
quote: |
  First line of your quoted passage.
  Second line of your quoted passage.
```

Every item in `resources` requires an absolute HTTP or HTTPS `url`. Its `title`
and `description` are optional. An untitled link displays its URL, an untitled
video uses the label “YouTube video,” and an image can be shown without a
caption. `type` defaults to `link`:

- `link`: A website, article, PDF, or other destination. Add `image` with a direct
  image URL to display a preview card. Clicking the card opens the destination.
- `youtube`: A YouTube `watch`, `youtu.be`, `embed`, `shorts`, or `live` URL with a
  video ID. Videos load on click. Playlist-only URLs are unsupported. Embedded
  playback starts at the beginning; the external link preserves the original URL.
- `image`: An image URL displayed inline. `alt` describes the image to screen
  readers and defaults to the title. `alt` also works with link preview images.

`image` is only valid on `link` resources. Preview images are supplied explicitly;
the application does not scrape websites for thumbnails. The link title and
caption remain available if an image cannot load.

## Read and share

The reader scrolls horizontally using a trackpad, a touchscreen, or the mouse
wheel over the collection. You can also use its page index, previous/next buttons,
or the Left, Right, Home, and End keys when the collection has keyboard focus.

Search includes titles, quotes, notes, tags, descriptions, page numbers, and
resource details. Jumping to an unannotated page selects the next annotated page,
or the last page if the requested number is beyond the end, and clears filters.
A URL ending in `#page-25` links directly to page 25. Printing produces a vertical
version of the full collection.

Some videos disallow embedding, and local HTML files may not provide the HTTP
referrer YouTube requires. Every video has a **Watch on YouTube** fallback.
Serving the exported reader over HTTP can help with local playback:

```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

Open `http://127.0.0.1:8000` and select the reader HTML. This is optional; editing
and exporting work by opening `editor.html` directly.

## Publish on GitHub Pages

`docs/index.html` is a ready-to-host copy of the standalone editor. Its scripts,
styles, YAML parser, and starting config are embedded; the hosted page does not
need the `web/` directory or Python. `docs/.nojekyll` tells GitHub Pages to serve
these static files without Jekyll processing.

Commit and push the project, then select **Settings → Pages → Deploy from a
branch**, choose your branch and the **`/docs`** folder, and save. See the
[GitHub Pages publishing instructions](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).

After changing the editor source or its starting book, refresh both editor copies:

```sh
python3 build_editor.py
python3 build_editor.py --output docs/index.html
```

Keep `editor.html`, `index.html`, and `docs/index.html` in Git so readers can use
them without building the project. `.gitignore` excludes local environments,
credentials, tool state, and test output. Each visitor's draft stays in their
browser; downloads do not change files in the repository.

## Maintain or rebuild the project

These commands are only for changing the templates or using the Python generator.
The editor itself needs no Python or Node.js installation.

Requires Python 3.10+ and PyYAML:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 build.py examples/book.yaml --output index.html
python3 build_editor.py examples/book.yaml --output editor.html
```

On Windows, use `py` if needed and activate `.venv\Scripts\Activate.ps1` in
PowerShell. Both build tools default to `examples/book.yaml`. Rebuilding the
editor changes its starting config; an existing edited browser draft takes precedence.
Open your YAML through **Open file** to replace that draft.

```text
editor.html              Standalone form editor; open this to edit content
index.html               Generated reader page
docs/index.html          Standalone editor for GitHub Pages
docs/.nojekyll           Serve the published files without Jekyll
examples/book.yaml       Current source config
build.py                 YAML validation and Python reader generation
build_editor.py          Packages the standalone editor
web/template.html        Reader HTML structure
web/styles.css           Reader layout and print styles
web/app.js               Reader search, navigation, and videos
web/editor-template.html Editor HTML structure
web/editor.css           Editor layout
web/editor.js            Forms, preview, imports, downloads, and drafts
web/editor-core.js       Browser validation, YAML conversion, and HTML export
web/vendor/              Embedded js-yaml and its MIT license
```

Edit files in `web/` and rebuild when changing the application. Generated HTML
files will be replaced by their respective build commands. No remote fonts,
analytics, or CDN scripts are used. The editor bundles js-yaml 4.1.1 with a
restricted core schema; its license is included in the generated file.

Run the automated checks (Node.js 18+ for the editor checks):

```sh
python3 build_editor.py
python3 -m unittest discover -s tests -v
node tests/editor_core.test.cjs
```

Optional browser checks require Playwright and Chromium:

```sh
python3 -m pip install playwright
python3 -m playwright install chromium
python3 tests/browser_smoke.py
python3 tests/editor_browser_smoke.py
```

To check the editor in WebKit (the engine used by Safari):

```sh
python3 -m playwright install webkit
BOOK_NOTES_BROWSER=webkit python3 tests/editor_browser_smoke.py
```

Set `BOOK_NOTES_CHROMIUM` to use an existing Chromium executable. Browser checks
include desktop/mobile/tablet layouts, adding mixed content to a reference, URL focus and caret
position, file import/export, previews, validation, and
operation from local HTML files. Generated test artifacts go in `output/`.
