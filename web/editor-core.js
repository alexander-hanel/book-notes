/* Config and reader generation shared by the browser editor and Node tests. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.BookEditorCore = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const own = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
  const escape = value => String(value).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#x27;' }[c]));
  const scriptJSON = value => JSON.stringify(value).replace(/</g, '\\u003c').replace(/>/g, '\\u003e').replace(/&/g, '\\u0026');

  function keys(value, allowed, path) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw Error(`${path} must be an object.`);
    const unknown = Object.keys(value).filter(key => !allowed.includes(key));
    if (unknown.length) throw Error(`${path}: unknown field(s): ${unknown.join(', ')}.`);
  }
  function text(value, key, path, required = false, fallback = '', draft = false) {
    const result = own(value, key) ? value[key] : fallback;
    if (typeof result !== 'string' || (required && !draft && !result.trim())) throw Error(`${path}.${key} must be ${required ? 'a non-empty' : 'a'} string.`);
    return draft ? result : result.trim();
  }
  function list(value, path) {
    if (!Array.isArray(value)) throw Error(`${path} must be a list.`);
    return value;
  }
  function safeURL(value, path) {
    if (typeof value !== 'string' || !/^https?:\/\//i.test(value) || /[\s\x00-\x1f\x7f\\]/.test(value)) throw Error(`${path} must be an absolute HTTP or HTTPS URL without whitespace.`);
    let url;
    try { url = new URL(value); } catch { throw Error(`${path} must be an absolute HTTP or HTTPS URL.`); }
    const authority = value.split('://')[1].split(/[/?#]/)[0];
    if (!url.hostname || url.username || url.password || authority.includes('@')) throw Error(`${path} must not contain credentials.`);
    return value;
  }
  function youtubeId(value, path) {
    const url = new URL(value);
    const parts = url.pathname.replace(/^\/|\/$/g, '').split('/');
    let id = '';
    if (['youtu.be', 'www.youtu.be'].includes(url.hostname) && parts.length === 1) id = parts[0];
    else if (['youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtube-nocookie.com', 'www.youtube-nocookie.com'].includes(url.hostname)) {
      if (url.pathname === '/watch') id = url.searchParams.get('v') || '';
      else if (parts.length === 2 && ['embed', 'shorts', 'live'].includes(parts[0])) id = parts[1];
    }
    if (!/^[A-Za-z0-9_-]{11}$/.test(id)) throw Error(`${path} must be a YouTube video URL.`);
    return id;
  }

  function normalize(data, { draft = false } = {}) {
    keys(data, ['book', 'references'], 'input');
    keys(data.book, ['title', 'author', 'description', 'edition', 'links'], 'book');
    const book = {};
    for (const key of ['title', 'author', 'edition', 'description']) book[key] = text(data.book, key, 'book', key === 'title', '', draft);
    book.links = list(own(data.book, 'links') ? data.book.links : [], 'book.links').map((link, index) => {
      const path = `book.links[${index}]`;
      keys(link, ['label', 'url'], path);
      const result = { label: text(link, 'label', path, true, '', draft), url: text(link, 'url', path, true, '', draft) };
      if (!draft) safeURL(result.url, `${path}.url`);
      return result;
    });
    const references = list(data.references, 'references').map((ref, index) => {
      const path = `references[${index}]`;
      keys(ref, ['page', 'title', 'quote', 'kind', 'subtitle', 'description', 'note', 'tags', 'resources'], path);
      const validPage = draft ? ref.page === '' || (typeof ref.page === 'number' && Number.isFinite(ref.page)) : Number.isSafeInteger(ref.page) && ref.page > 0;
      if (!validPage) throw Error(`${path}.page must be a positive integer.`);
      const result = { page: ref.page };
      for (const key of ['title', 'quote', 'kind', 'subtitle', 'description', 'note']) result[key] = text(ref, key, path, key === 'kind', key === 'kind' ? 'reference' : '', draft);
      result.tags = list(own(ref, 'tags') ? ref.tags : [], `${path}.tags`).map(tag => {
        if (typeof tag !== 'string' || (!draft && !tag.trim())) throw Error(`${path}.tags must contain non-empty strings.`);
        return draft ? tag : tag.trim();
      });
      result.resources = list(own(ref, 'resources') ? ref.resources : [], `${path}.resources`).map((resource, resourceIndex) => {
        const rpath = `${path}.resources[${resourceIndex}]`;
        keys(resource, ['type', 'title', 'url', 'description', 'alt', 'image'], rpath);
        const item = {};
        for (const key of ['type', 'title', 'url', 'description', 'alt']) item[key] = text(resource, key, rpath, key === 'url', key === 'type' ? 'link' : '', draft);
        if (!['link', 'youtube', 'image'].includes(item.type)) throw Error(`${rpath}.type must be link, youtube, or image.`);
        if (!draft) safeURL(item.url, `${rpath}.url`);
        if (own(resource, 'image')) {
          if (item.type !== 'link') throw Error(`${rpath}.image is only supported for link resources.`);
          item.image = text(resource, 'image', rpath, true, '', draft);
          if (!draft) safeURL(item.image, `${rpath}.image`);
        }
        if (!draft && item.type === 'youtube') youtubeId(item.url, `${rpath}.url`);
        return item;
      });
      if (!draft && !['title', 'quote', 'subtitle', 'description', 'note'].some(key => result[key]) && !result.resources.length) throw Error(`${path} must include text, a link, an image, or a video.`);
      return result;
    });
    return { book, references };
  }

  function sameConfig(left, right) {
    // Keep whitespace and reference order: either may contain an unfinished edit.
    return JSON.stringify(normalize(left, { draft: true })) === JSON.stringify(normalize(right, { draft: true }));
  }

  function restoreDraft(saved, bundle) {
    if (saved?.version !== 1) return null;
    const config = normalize(saved.config, { draft: true });
    const selected = Number.isInteger(saved.selected) && saved.selected >= 0 && saved.selected < config.references.length ? saved.selected : -1;
    const sourceName = typeof saved.sourceName === 'string' ? saved.sourceName : 'Browser draft';
    const previous = { config, selected, sourceName };
    const untouchedExample = saved.isExample === true || (
      !own(saved, 'isExample') && sourceName === bundle.sourceName &&
      [bundle.initial, ...(bundle.previousExamples || [])].some(example => sameConfig(config, example))
    );
    if (untouchedExample && !sameConfig(config, bundle.initial)) {
      return { config: normalize(bundle.initial), selected: -1, sourceName: bundle.sourceName, isExample: true, previous };
    }
    return { ...previous, isExample: untouchedExample, previous: null };
  }

  function compact(data) {
    const normalized = normalize(data);
    // Keep source order: the reader sorts pages, while the editor preserves edits.
    for (const [key, value] of Object.entries(normalized.book)) if (value === '' || (Array.isArray(value) && !value.length)) delete normalized.book[key];
    for (const ref of normalized.references) {
      for (const resource of ref.resources) for (const [key, value] of Object.entries(resource)) if (value === '') delete resource[key];
      for (const [key, value] of Object.entries(ref)) if (value === '' || (Array.isArray(value) && !value.length) || (key === 'kind' && value === 'reference')) delete ref[key];
    }
    return normalized;
  }

  function parse(source, yaml) {
    source = source.replace(/^\uFEFF/, '');
    let data;
    try {
      // CORE_SCHEMA handles ordinary data without custom tags or merge keys.
      data = yaml.load(source, { schema: yaml.CORE_SCHEMA });
    } catch (error) { throw Error(`Invalid YAML: ${error.message}`); }
    return normalize(data);
  }
  function serialize(data, yaml) {
    const clean = compact(data);
    return yaml.dump(clean, { schema: yaml.CORE_SCHEMA, noRefs: true, lineWidth: 90, quotingType: '"', forceQuotes: true, sortKeys: false });
  }
  function link(url, body, className = '') {
    return `<a class="${className}" href="${escape(url)}" target="_blank" rel="noopener noreferrer">${body}</a>`;
  }
  function resourceHTML(item) {
    const displayTitle = item.title || ({ youtube: 'YouTube video', image: 'Image' }[item.type] || item.url);
    const title = escape(displayTitle);
    const description = item.description ? `<span class="resource-description">${escape(item.description)}</span>` : '';
    const domain = escape(new URL(item.url).hostname.replace(/^www\./, ''));
    if (item.type === 'youtube') return `<div class="video-resource"><div class="video-stage" data-video-id="${youtubeId(item.url, 'Video URL')}"><button class="video-play js-only" type="button" aria-label="Load video: ${title}" data-title="${title}"><span class="play-symbol" aria-hidden="true">▶</span><strong>${title}</strong><span class="video-action">Load video</span></button><noscript><p>${title}</p></noscript></div><div class="video-caption">${link(item.url, 'Watch on YouTube <span aria-hidden="true">↗</span>')}${description}</div></div>`;
    if (item.type === 'image') return `<figure class="image-resource">${link(item.url, `<img src="${escape(item.url)}" alt="${escape(item.alt || displayTitle)}" loading="lazy" referrerpolicy="no-referrer">`)}${item.title || description ? `<figcaption>${escape(item.title)}${description}</figcaption>` : ''}</figure>`;
    if (item.image) return link(item.url, `<span class="link-preview-image"><img src="${escape(item.image)}" alt="${escape(item.alt || displayTitle)}" loading="lazy" decoding="async" referrerpolicy="no-referrer"></span><span class="link-preview-caption"><span class="resource-domain">${domain}</span><strong>${title}</strong>${description}</span>`, 'link-preview');
    return link(item.url, `<span class="resource-copy"><span class="resource-domain">${domain}</span><strong>${title}</strong>${description}</span><span class="resource-arrow" aria-hidden="true">↗</span>`, 'resource-link');
  }
  function referenceHTML(ref, number) {
    const search = [ref.page, ref.title, ref.quote, ref.kind, ref.subtitle, ref.description, ref.note, ...ref.tags, ...ref.resources.flatMap(r => [r.title, r.description, r.url])].join(' ').toLowerCase();
    const label = ref.title ? `aria-labelledby="ref-${number}"` : `aria-label="${ref.quote ? 'Quote' : 'Reference'} on page ${ref.page}"`;
    return `<article class="reference-card" data-kind="${escape(ref.kind)}" data-search="${escape(search)}" ${label}>
      ${ref.kind === 'reference' ? '' : `<p class="kind-label">${escape(ref.kind)}</p>`}${ref.title ? `<h3 id="ref-${number}">${escape(ref.title)}</h3>` : ''}${ref.quote ? `<blockquote class="reference-quote"><p>${escape(ref.quote)}</p></blockquote>` : ''}${ref.subtitle ? `<p class="subtitle">${escape(ref.subtitle)}</p>` : ''}${ref.description ? `<p class="description">${escape(ref.description)}</p>` : ''}
      ${ref.resources.length ? `<div class="resources">${ref.resources.map(resourceHTML).join('')}</div>` : ''}${ref.note ? `<aside class="reading-note"><span>Note</span><p>${escape(ref.note)}</p></aside>` : ''}
      ${ref.tags.length ? `<div class="tags">${ref.tags.map(tag => `<span class="tag">${escape(tag)}</span>`).join('')}</div>` : ''}</article>`;
  }
  function renderHTML(data, assets, startPage) {
    const clean = compact(data);
    const { book, references } = normalize(clean);
    const groups = new Map();
    references.sort((a, b) => a.page - b.page).forEach((ref, index) => {
      if (!groups.has(ref.page)) groups.set(ref.page, []);
      groups.get(ref.page).push(referenceHTML(ref, index + 1));
    });
    const bookLinks = book.links.map(item => `<li>${link(item.url, escape(item.label), 'book-link')}</li>`).join('');
    const kinds = [...new Set(references.map(ref => ref.kind))].sort();
    const replacements = {
      TITLE: escape(book.title),
      BYLINE: book.author ? `<p class="book-author">${escape(book.author)}</p>` : '',
      BOOK_LINKS: bookLinks ? `<nav aria-label="Book links"><ul class="book-links">${bookLinks}</ul></nav>` : '',
      EDITION: book.edition ? `<p class="book-edition">${escape(book.edition)}</p>` : '',
      DESCRIPTION: book.description ? `<p class="book-description">${escape(book.description)}</p>` : '',
      PAGE_COUNT: groups.size, REFERENCE_COUNT: references.length,
      KIND_OPTIONS: kinds.map(kind => `<option value="${escape(kind)}">${escape(kind[0].toUpperCase() + kind.slice(1))}</option>`).join(''),
      PAGE_LINKS: [...groups.keys()].map(page => `<a href="#page-${page}" data-page="${page}"><span class="sr-only">Page </span>${page}</a>`).join(''),
      COLUMNS: [...groups].map(([page, cards]) => `<section class="page-column" id="page-${page}" data-page="${page}" aria-labelledby="heading-${page}"><div class="page-heading"><h2 id="heading-${page}"><span>Page</span> ${page}</h2><span class="page-count">${cards.length} reference${cards.length === 1 ? '' : 's'}</span></div><div class="page-cards">${cards.join('')}</div></section>`).join('') || '<div class="initial-empty"><h2>No references yet.</h2></div>',
      CSS: assets.css, JS: assets.js,
    };
    let html = assets.template.replace(/\{\{([A-Z_]+)\}\}/g, (_, key) => replacements[key]);
    if (Number.isSafeInteger(startPage) && startPage > 0) html = html.replace('id="references"', `id="references" data-start-page="${startPage}"`);
    // A reader export carries its config so it can be reopened in this editor.
    const config = `<script type="application/json" id="book-config">${scriptJSON(clean)}</` + 'script>';
    html = html.replace('</body>', config + '\n</body>');
    return html;
  }
  function filename(title, extension) {
    return (title.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/gi, '-').replace(/^-|-$/g, '').toLowerCase().slice(0, 80) || 'book') + '.' + extension;
  }
  return { normalize, sameConfig, restoreDraft, compact, parse, serialize, renderHTML, scriptJSON, filename };
});
