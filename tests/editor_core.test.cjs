const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const os = require('node:os');
const { spawnSync } = require('node:child_process');
const core = require('../web/editor-core.js');
const yaml = require('../web/vendor/js-yaml.min.js');
const root = path.resolve(__dirname, '..');
const read = name => fs.readFileSync(path.join(root, name), 'utf8');
const assets = { template: read('web/template.html'), css: read('web/styles.css'), js: read('web/app.js') };
const sample = {
  book: { title: 'A book: notes & references', author: 'An author', edition: '2026 printing', description: 'First line.\nSecond line.', links: [{ label: 'Publisher', url: 'https://example.com/book?a=1&b=2' }] },
  references: [
    { page: 25, title: 'A person', quote: 'An observation.\nAnother line.', subtitle: 'A subtitle', kind: 'person', description: 'Details', note: 'My notes', tags: ['one, two', 'colon: tag', 'é'], resources: [
      { type: 'link', title: 'An article', url: 'https://example.com/article', image: 'https://example.com/photo.jpg', alt: 'A "portrait"', description: 'Image credit' },
      { type: 'youtube', title: 'A video', url: 'https://youtu.be/KBuJqUfO4-w?t=30', description: 'A caption' },
      { type: 'image', title: 'A photograph', url: 'https://example.com/image.png', alt: 'A description' },
    ] },
    { page: 5, title: 'Earlier page' },
    { page: 25, title: 'Another reference on the same page' },
    { page: 5, quote: 'A quote without a title.\nA second line.' },
  ],
};

test('YAML import/export preserves every field, multiline text, and input order', () => {
  const before = JSON.stringify(sample);
  const exported = core.serialize(sample, yaml);
  assert.deepEqual(core.parse(exported, yaml), core.normalize(sample));
  assert.deepEqual(core.parse(exported, yaml).references.map(ref => ref.page), [25, 5, 25, 5]);
  assert.equal(JSON.stringify(sample), before);
});

test('current config and fixture import without loss; the Python builder accepts editor exports', () => {
  for (const filename of ['examples/book.yaml', 'examples/six-math-essentials.yaml', 'tests/fixtures/book.yaml']) {
    const parsed = core.parse(read(filename), yaml);
    const exported = core.serialize(parsed, yaml);
    const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'book-editor-test-'));
    const input = path.join(temp, 'export.yaml');
    fs.writeFileSync(input, exported);
    const result = spawnSync('python3', ['-c', 'import sys,build; from pathlib import Path; data=build.load_data(Path(sys.argv[1])); print(len(data["references"]))', input], { cwd: root, encoding: 'utf8', timeout: 10000 });
    fs.rmSync(temp, { recursive: true, force: true });
    assert.equal(result.status, 0, result.stderr);
    assert.equal(Number(result.stdout.trim()), parsed.references.length);
    assert.deepEqual(core.parse(exported, yaml), parsed);
  }
});

test('HTML export uses the reader, sorts pages, preserves book links and quotes, and embeds editable config', () => {
  const html = core.renderHTML(sample, assets);
  assert.ok(html.indexOf('id="page-5"') < html.indexOf('id="page-25"'));
  assert.equal((html.match(/class="page-column"/g) || []).length, 2);
  assert.match(html, /<h3[^>]*>A person<\/h3><blockquote/);
  assert.match(html, /class="book-link" href="https:\/\/example.com\/book\?a=1&amp;b=2"/);
  assert.match(html, /data-video-id="KBuJqUfO4-w"/);
  assert.match(html, /class="link-preview"/);
  assert.match(html, /class="image-resource"/);
  const embedded = html.match(/<script type="application\/json" id="book-config">([\s\S]*?)<\/script>/)[1];
  assert.deepEqual(core.normalize(JSON.parse(embedded)), core.normalize(sample));
  assert.ok(!html.includes('{{CSS}}'));
  assert.ok(!/<script[^>]+src=/.test(html));
  const scripts = [...html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)];
  for (const [, attrs, script] of scripts) if (!attrs.includes('application/json')) new vm.Script(script);
});

test('untrusted text cannot escape HTML attributes or embedded config scripts', () => {
  const malicious = JSON.parse(JSON.stringify(sample));
  const payload = '</script><script>globalThis.INJECTED=true</script><img src=x onerror=alert(1)>';
  malicious.book.title = payload;
  malicious.book.links[0].label = payload;
  malicious.references[0].quote = payload;
  malicious.references[0].resources[0].alt = payload;
  const html = core.renderHTML(malicious, assets);
  assert.ok(!html.includes(payload));
  assert.ok(!html.includes('<script>globalThis.INJECTED'));
  assert.match(html, /&lt;\/script&gt;/);
  const config = JSON.parse(html.match(/id="book-config">([\s\S]*?)<\/script>/)[1]);
  assert.equal(config.book.title, payload);
  assert.equal(core.normalize(config).references[0].quote, payload);
});

test('quotes accept absent or empty titles and survive YAML and HTML exports without headings', () => {
  for (const fields of [{}, { title: '' }, { title: '  \n  ' }]) {
    const data = { book: { title: 'Quotes' }, references: [{ page: 5, quote: 'A <passage> & an observation.\nAnother line.', ...fields }] };
    const normalized = core.normalize(data);
    assert.equal(normalized.references[0].title, '');
    const exported = core.serialize(data, yaml);
    assert.ok(!Object.hasOwn(yaml.load(exported).references[0], 'title'));
    assert.deepEqual(core.parse(exported, yaml), normalized);
    const html = core.renderHTML(data, assets);
    const card = html.match(/<article class="reference-card"[\s\S]*?<\/article>/)[0];
    assert.match(card, /aria-label="Quote on page 5"/);
    assert.match(card, /<blockquote[^>]*><p>A &lt;passage&gt; &amp; an observation.\nAnother line./);
    assert.ok(!/<h3|aria-labelledby|class="resources"/.test(card));
    const embedded = JSON.parse(html.match(/id="book-config">([\s\S]*?)<\/script>/)[1]);
    assert.deepEqual(core.normalize(embedded), normalized);
  }
});

test('a reference needs content, while drafts can remain incomplete', () => {
  for (const fields of [{}, { title: '', quote: '' }, { title: '  \n', quote: '  \n' }, { note: '  ', tags: ['tag'] }]) {
    const data = { book: { title: 'Quotes' }, references: [{ page: 5, ...fields }] };
    assert.throws(() => core.normalize(data), /references\[0\] must include text/);
    assert.throws(() => core.serialize(data, yaml), /must include text/);
    assert.doesNotThrow(() => core.normalize(data, { draft: true }));
  }
});

test('references accept notes or media without a title and render useful labels', () => {
  for (const content of [
    { note: 'Notes without a title.' }, { description: 'Context without a title.' },
    { resources: [{ type: 'link', url: 'https://example.com/article?a=1&b=2' }] },
    { resources: [{ type: 'image', url: 'https://example.com/image.png' }] },
    { resources: [{ type: 'youtube', url: 'https://youtu.be/KBuJqUfO4-w' }] },
  ]) {
    const data = { book: { title: 'Notes' }, references: [{ page: 5, ...content }] };
    const exported = core.serialize(data, yaml);
    assert.deepEqual(core.parse(exported, yaml), core.normalize(data));
    const card = core.renderHTML(data, assets).match(/<article class="reference-card"[\s\S]*?<\/article>/)[0];
    assert.match(card, /aria-label="Reference on page 5"/);
    assert.ok(!card.includes('<h3'));
    if (content.resources?.[0].type === 'link') assert.match(card, />https:\/\/example.com\/article\?a=1&amp;b=2<\/strong>/);
    if (content.resources?.[0].type === 'youtube') assert.match(card, /aria-label="Load video: YouTube video"/);
    if (content.resources?.[0].type === 'image') assert.ok(!card.includes('<figcaption'));
  }
});

test('one reference combines quotes, notes, links, images and videos across YAML, HTML and Python', () => {
  const data = { book: { title: 'Combined notes' }, references: [{ page: 5, quote: 'A passage.\nAnother line.', note: 'My notes.', resources: [
    { type: 'link', url: 'https://example.com/article' },
    { type: 'image', url: 'https://example.com/image.png', alt: 'An illustration' },
    { type: 'youtube', url: 'https://youtu.be/KBuJqUfO4-w' },
  ] }] };
  const exported = core.serialize(data, yaml);
  assert.deepEqual(core.parse(exported, yaml), core.normalize(data));
  const html = core.renderHTML(data, assets);
  const card = html.match(/<article class="reference-card"[\s\S]*?<\/article>/)[0];
  for (const value of ['A passage.', 'My notes.', 'class="resource-link"', 'class="image-resource"', 'class="video-resource"']) assert.ok(card.includes(value));
  assert.equal((html.match(/<article class="reference-card"/g) || []).length, 1);
  assert.deepEqual(core.normalize(JSON.parse(html.match(/id="book-config">([\s\S]*?)<\/script>/)[1])), core.normalize(data));
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'book-content-test-'));
  try {
    const input = path.join(temp, 'notes.yaml'); fs.writeFileSync(input, exported);
    const result = spawnSync('python3', ['-c', 'import sys,build; from pathlib import Path; data=build.load_data(Path(sys.argv[1])); print(build.render(data))', input], { cwd: root, encoding: 'utf8', timeout: 10000 });
    assert.equal(result.status, 0, result.stderr);
    for (const value of ['A passage.', 'My notes.', 'class="resource-link"', 'class="image-resource"', 'class="video-resource"']) assert.ok(result.stdout.includes(value));
  } finally { fs.rmSync(temp, { recursive: true, force: true }); }
});

test('malformed configs and unsafe URLs fail with the field to fix', () => {
  // Deliberately invalid URL schemes and dummy credentials, never real resources.
  for (const url of ['javascript:alert(1)', '//example.com', 'file:blocked.html', 'https://user:pass@example.com', 'https://@example.com', 'https://example.com\\@evil.com']) {
    const data = structuredClone(sample); data.book.links[0].url = url;
    assert.throws(() => core.normalize(data), /book.links\[0\].url/);
  }
  for (const page of [0, -1, 1.5, true, '5', null]) {
    const data = structuredClone(sample); data.references[0].page = page;
    assert.throws(() => core.normalize(data), /references\[0\].page/);
  }
  const data = structuredClone(sample); data.references[0].resources[0].image = 'javascript:alert(1)';
  assert.throws(() => core.normalize(data), /resources\[0\].image/);
  assert.throws(() => core.parse('book: [broken', yaml), /Invalid YAML/);
  assert.throws(() => core.parse('!!js/function "function() {}"', yaml), /Invalid YAML/);
  assert.throws(() => core.parse('book: {title: X, typo: Y}\nreferences: []', yaml), /unknown field/);
  assert.throws(() => core.parse('book: {title: X, links: null}\nreferences: []', yaml), /book.links/);
  assert.throws(() => core.parse('book: {title: X}\nreferences: [{page: 1, title: X, tags: null}]', yaml), /tags/);
});

test('drafts preserve incomplete input while invalid drafts cannot be exported', () => {
  const draft = { book: { title: '' }, references: [{ page: '', title: '', quote: '  still typing\n', resources: [{ title: '', url: '' }] }] };
  const restored = core.normalize(draft, { draft: true });
  assert.equal(restored.references[0].quote, '  still typing\n');
  assert.equal(restored.references[0].page, '');
  assert.throws(() => core.serialize(restored, yaml), /book.title/);
  const empty = core.normalize({ book: { title: 'Empty book' }, references: [] });
  assert.match(core.renderHTML(empty, assets), /No references yet/);
});

test('an untouched legacy example loads the new sample and retains the old state for Undo', () => {
  const html = read('docs/index.html');
  const bundle = JSON.parse(html.match(/id="editor-data">([\s\S]*?)<\/script>/)[1]);
  const oldExample = core.parse(read('examples/six-math-essentials.yaml'), yaml);
  assert.ok(bundle.previousExamples.some(example => core.sameConfig(example, oldExample)));
  const saved = { version: 1, config: oldExample, sourceName: 'book.yaml', selected: 1 };
  const before = JSON.stringify(saved);
  const restored = core.restoreDraft(saved, bundle);
  assert.deepEqual(restored.config, core.normalize(bundle.initial));
  assert.equal(restored.config.book.title, 'Example book');
  assert.equal(restored.selected, -1);
  assert.equal(restored.isExample, true);
  assert.deepEqual(restored.previous, { config: oldExample, sourceName: 'book.yaml', selected: 1 });
  assert.equal(JSON.stringify(saved), before);
});

test('legacy migration preserves edited and explicitly imported drafts, including incomplete text', () => {
  const oldExample = core.parse(read('examples/six-math-essentials.yaml'), yaml);
  const bundle = { initial: sample, sourceName: 'book.yaml', previousExamples: [oldExample] };
  const edits = [
    config => { config.book.title = 'My book'; },
    config => { config.references[0].quote = 'My own quote'; },
    config => { config.references[0].title += ' '; },
    config => { config.references[0].page = ''; },
    config => { config.references[0].resources[0].url = ''; },
    config => { config.references.reverse(); },
  ];
  for (const edit of edits) {
    const config = structuredClone(oldExample); edit(config);
    const restored = core.restoreDraft({ version: 1, config, sourceName: 'book.yaml', selected: 0 }, bundle);
    assert.deepEqual(restored.config, config);
    assert.equal(restored.previous, null);
    assert.equal(restored.isExample, false);
  }
  for (const metadata of [{ sourceName: 'six-math-essentials.yaml' }, { sourceName: 'Pasted YAML' }, { sourceName: 'book.yaml', isExample: false }]) {
    const restored = core.restoreDraft({ version: 1, config: oldExample, ...metadata }, bundle);
    assert.deepEqual(restored.config, oldExample);
    assert.equal(restored.previous, null);
    assert.equal(restored.isExample, false);
  }
});

test('sample metadata handles future rebuilds while edited drafts and selections survive reloads', () => {
  const bundle = { initial: sample, sourceName: 'book.yaml' };
  const older = structuredClone(sample); older.book.title = 'Previous example';
  const restored = core.restoreDraft({ version: 1, config: older, sourceName: 'book.yaml', isExample: true }, bundle);
  assert.deepEqual(restored.config, core.normalize(sample));
  assert.deepEqual(restored.previous.config, core.normalize(older));
  const current = core.restoreDraft({ version: 1, config: sample, sourceName: 'book.yaml', selected: 2, isExample: true }, bundle);
  assert.equal(current.previous, null);
  assert.equal(current.selected, 2);
  const edited = core.restoreDraft({ version: 1, config: older, sourceName: 'book.yaml', isExample: false }, bundle);
  assert.deepEqual(edited.config, core.normalize(older));
  assert.equal(edited.previous, null);
  assert.equal(core.restoreDraft(null, bundle), null);
  assert.equal(core.restoreDraft({ version: 2 }, bundle), null);
});

test('preview can start at the selected page without affecting exported reader defaults', () => {
  assert.match(core.renderHTML(sample, assets, 25), /data-start-page="25"/);
  assert.ok(!core.renderHTML(sample, assets).includes('data-start-page="25"'));
  assert.equal(core.filename('A Book: / Notes?', 'yaml'), 'a-book-notes.yaml');
});

test('bundled editor contains all runtime dependencies and valid scripts', () => {
  const html = read('editor.html');
  assert.equal(read('docs/index.html'), html);
  assert.ok(!/<script[^>]+src=/.test(html));
  assert.ok(!/<link[^>]+rel="stylesheet"/.test(html));
  assert.ok(!html.includes('{{EDITOR_JS}}'));
  const scripts = [...html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)];
  const data = scripts.find(([, attrs]) => attrs.includes('id="editor-data"'));
  const bundle = JSON.parse(data[2]);
  assert.equal(core.normalize(bundle.initial).book.title, core.parse(read('examples/book.yaml'), yaml).book.title);
  assert.equal(bundle.reader.template, assets.template);
  assert.equal(bundle.reader.css, assets.css);
  assert.equal(bundle.reader.js, assets.js);
  assert.equal(scripts.length, 4);
  for (const [, attrs, script] of scripts) if (!attrs.includes('application/json')) new vm.Script(script);
});
