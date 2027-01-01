(() => {
  'use strict';
  const core = window.BookEditorCore;
  const yaml = window.jsyaml;
  const bundle = JSON.parse(document.querySelector('#editor-data').textContent);
  const $ = selector => document.querySelector(selector);
  const clone = value => JSON.parse(JSON.stringify(value));
  const STORAGE = 'book-reference-editor:draft:v1';
  let config = core.normalize(bundle.initial);
  let selected = -1;
  let sourceName = bundle.sourceName;
  let isExample = true;
  let unsaved = false;
  let draftSaved = false;
  let hasPreview = false;
  let copying = false;
  let timer;
  let importSequence = 0;
  const history = [];

  function blankBook() { return { book: { title: '', author: '', edition: '', description: '', links: [] }, references: [] }; }
  function blankReference(page = 1) { return { page, title: '', quote: '', kind: 'reference', subtitle: '', description: '', note: '', tags: [], resources: [] }; }
  function blankResource(type) { return { type, title: '', url: '', description: '', alt: '' }; }
  function showFileError(message = '') { $('#file-error').textContent = message; $('#file-error').hidden = !message; }
  function snapshot(label) {
    history.push({ config: clone(config), selected, sourceName, label });
    if (history.length > 20) history.shift();
    $('#undo').hidden = false;
    $('#undo').textContent = `Undo ${label}`;
  }
  function saveDraft() {
    try {
      localStorage.setItem(STORAGE, JSON.stringify({ version: 1, config, selected, sourceName, isExample }));
      draftSaved = true;
      $('#save-status').textContent = 'Draft saved in this browser. Download a file to keep a copy.';
    } catch {
      draftSaved = false;
      $('#save-status').textContent = 'Browser draft saving is unavailable. Download a file to save your work.';
    }
  }
  try {
    const restored = core.restoreDraft(JSON.parse(localStorage.getItem(STORAGE) || 'null'), bundle);
    if (restored) {
      if (restored.previous) {
        ({ config, selected, sourceName } = restored.previous);
        snapshot('update example');
      }
      ({ config, selected, sourceName, isExample } = restored);
      $('#file-status').textContent = restored.previous
        ? 'Loaded the updated example. Use Undo to restore the previous example.'
        : 'Restored your browser draft. Use Load example to see the bundled sample.';
    }
  } catch { /* A blocked or outdated browser draft does not prevent opening a file. */ }

  function friendly(error) {
    return error.message.replace(/references\[(\d+)\]/g, (_, n) => `Reference ${Number(n) + 1}`)
      .replace(/book\.links\[(\d+)\]/g, (_, n) => `Book link ${Number(n) + 1}`)
      .replace(/\.resources\[(\d+)\]/g, (_, n) => `, item ${Number(n) + 1}`)
      .replace(/book\.title/g, 'Book title').replace(/\.url/g, ' URL').replace(/\.image/g, ' image URL')
      .replace(/\.(title|quote|label|page|kind)/g, ' $1');
  }
  function updatePreview() {
    clearTimeout(timer);
    document.querySelectorAll('[aria-invalid="true"]').forEach(field => field.removeAttribute('aria-invalid'));
    try {
      const validated = core.normalize(config);
      $('#preview').srcdoc = core.renderHTML(validated, bundle.reader, config.references[selected]?.page);
      hasPreview = true;
      $('#preview-empty').hidden = true;
      $('#validation-error').hidden = true;
      $('#download').disabled = false;
      $('#copy-export').disabled = copying;
      $('#preview-status').textContent = 'Preview is up to date.';
    } catch (error) {
      $('#validation-error').textContent = friendly(error);
      $('#validation-error').hidden = false;
      $('#download').disabled = true;
      $('#copy-export').disabled = true;
      $('#preview-status').textContent = hasPreview ? 'Showing the last valid preview. Fix the field above to update it.' : 'Complete the required fields to preview and export.';
      const path = error.message.split(' ')[0].replace(/\[(\d+)\]/g, '.$1');
      [...document.querySelectorAll('[data-path]')].find(field => field.dataset.path === path)?.setAttribute('aria-invalid', 'true');
    }
  }
  function changed({ immediate = false, example = false } = {}) {
    isExample = example;
    unsaved = true;
    saveDraft();
    clearTimeout(timer);
    if (immediate) updatePreview();
    else {
      $('#preview-status').textContent = 'Updating preview…';
      // Do not offer an export of a previous version while the form is changing.
      $('#download').disabled = true;
      $('#copy-export').disabled = true;
      timer = setTimeout(updatePreview, 400);
    }
  }
  function get(path) { return path.split('.').reduce((value, key) => value[key], config); }
  function set(path, value) {
    const parts = path.split('.');
    const key = parts.pop();
    const object = parts.reduce((value, part) => value[part], config);
    if (key === 'image' && value === '') delete object[key];
    else object[key] = key === 'kind' && !value.trim() ? 'reference' : value;
  }
  function el(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  }
  function button(label, action, { disabled = false, danger = false, title = '' } = {}) {
    const result = el('button', danger ? 'danger' : '', label);
    result.type = 'button'; result.disabled = disabled;
    if (title) result.setAttribute('aria-label', title);
    result.addEventListener('click', action);
    return result;
  }
  function field(label, path, { type = 'text', required = false, rows = 3, placeholder = '', tags = false, hint = '' } = {}) {
    const wrapper = el('label', 'field');
    wrapper.append(el('span', '', label + (required ? ' *' : '')));
    const input = el(type === 'textarea' ? 'textarea' : 'input');
    input.id = 'field-' + path.replace(/\./g, '-');
    input.dataset.path = path;
    if (type === 'textarea') input.rows = rows;
    else { input.type = type; if (type === 'number') { input.min = '1'; input.step = '1'; input.inputMode = 'numeric'; } }
    if (path.endsWith('.kind')) input.setAttribute('list', 'reference-types');
    input.required = required;
    input.placeholder = placeholder;
    input.value = tags ? get(path).join('\n') : get(path) ?? '';
    input.addEventListener('input', () => {
      let value = type === 'number' ? (input.value === '' ? '' : Number(input.value)) : input.value;
      if (tags) value = value.split(/\r?\n/).map(tag => tag.trim()).filter(Boolean);
      set(path, value);
      if (/^references\.\d+\.(title|quote|note|description|subtitle|page)$/.test(path) || /^references\.\d+\.resources\.\d+\.(title|url)$/.test(path)) renderReferenceList();
      changed();
    });
    wrapper.append(input);
    if (hint) {
      const help = el('small', 'field-hint', hint); help.id = input.id + '-hint';
      input.setAttribute('aria-describedby', help.id); wrapper.append(help);
    }
    return wrapper;
  }
  function focusPath(path) { document.getElementById('field-' + path.replace(/\./g, '-'))?.focus(); }

  function renderBook() {
    $('#book-fields').replaceChildren(
      field('Title', 'book.title', { required: true }), field('Author', 'book.author'),
      field('Edition', 'book.edition', { placeholder: 'Optional edition or printing' }),
      field('Description', 'book.description', { type: 'textarea' })
    );
    renderBookLinks();
  }
  function itemControls(parent, index, path, renderItems, label) {
    const array = get(path);
    const controls = el('div', 'item-actions');
    for (const [caption, delta] of [['↑', -1], ['↓', 1]]) controls.append(button(caption, () => {
      snapshot(`move ${label}`);
      [array[index], array[index + delta]] = [array[index + delta], array[index]];
      renderItems(); renderReferenceList(); changed({ immediate: true }); focusPath(`${path}.${index + delta}.${label === 'link' ? 'label' : 'url'}`);
    }, { disabled: index + delta < 0 || index + delta >= array.length, title: `Move ${label} ${index + 1} ${delta < 0 ? 'up' : 'down'}` }));
    controls.append(button('Remove', () => {
      snapshot(`remove ${label}`); array.splice(index, 1); renderItems(); renderReferenceList(); changed({ immediate: true });
    }, { danger: true, title: `Remove ${label} ${index + 1}` }));
    parent.append(controls);
  }
  function renderBookLinks() {
    const container = $('#book-links'); container.replaceChildren();
    config.book.links.forEach((item, index) => {
      const group = el('div', 'item');
      const heading = el('div', 'item-heading'); heading.append(el('h4', '', `Link ${index + 1}`));
      itemControls(heading, index, 'book.links', renderBookLinks, 'link');
      const fields = el('div', 'fields'); fields.append(field('Label', `book.links.${index}.label`, { required: true, placeholder: 'Buy the book' }), field('URL', `book.links.${index}.url`, { type: 'url', required: true, placeholder: 'https://…' }));
      group.append(heading, fields); container.append(group);
    });
  }
  function renderReferenceList() {
    $('#reference-count').textContent = `(${config.references.length})`;
    $('#no-references').hidden = config.references.length > 0;
    const list = $('#reference-list'); list.replaceChildren();
    config.references.forEach((ref, index) => {
      const text = [ref.title, ref.quote, ref.note, ref.description, ref.subtitle, ...ref.resources.flatMap(item => [item.title, item.url])].find(value => value?.trim()) || 'New reference';
      const summary = text.trim().replace(/\s+/g, ' ');
      const caption = summary.length > 60 ? summary.slice(0, 60) + '…' : summary;
      const choice = button(`Page ${ref.page || '—'} · ${caption}`, () => {
        selected = index; $('#book-details').open = false; renderReferenceList(); renderReference(); saveDraft(); updatePreview();
        $('#reference-editor').scrollIntoView({ block: 'nearest', behavior: 'instant' });
      });
      if (selected === index) choice.setAttribute('aria-current', 'true');
      list.append(choice);
    });
    $('#selected-reference-title').textContent = selected < 0 ? 'Reference' : `Reference ${selected + 1}`;
  }
  function renderReference() {
    const ref = config.references[selected];
    $('#reference-editor').hidden = !ref;
    if (!ref) return;
    const path = `references.${selected}`;
    $('#move-up').disabled = selected === 0;
    $('#move-down').disabled = selected === config.references.length - 1;
    const heading = el('div', 'reference-heading-fields');
    heading.append(field('Page', `${path}.page`, { type: 'number', required: true }), field('Title (optional)', `${path}.title`));
    $('#reference-fields').replaceChildren(heading,
      field('Quote (optional)', `${path}.quote`, { type: 'textarea', rows: 4, placeholder: 'A passage from the book' }),
      field('Notes (optional)', `${path}.note`, { type: 'textarea', placeholder: 'Your notes about this reference' })
    );
    $('#reference-details-fields').replaceChildren(
      field('Category', `${path}.kind`), field('Subtitle', `${path}.subtitle`),
      field('Description', `${path}.description`, { type: 'textarea' }),
      field('Tags (one per line)', `${path}.tags`, { type: 'textarea', rows: 2, tags: true })
    );
    $('#reference-more').open = false;
    renderResources();
  }
  function renderResource(item, index) {
    const path = `references.${selected}.resources.${index}`;
    const name = { link: 'Link', youtube: 'YouTube video', image: 'Image' }[item.type];
    const group = el('div', 'item reference-attachment');
    group.dataset.resourceType = item.type;
    const heading = el('div', 'item-heading'); heading.append(el('h4', '', name));
    const fields = el('div', 'fields');
    fields.append(field(`${name === 'YouTube video' ? 'YouTube' : name} URL`, `${path}.url`, {
      type: 'url', required: true, placeholder: 'https://…',
      hint: item.type === 'image' ? 'Use a direct image file URL, not the page containing the image.' : '',
    }), field(item.type === 'link' ? 'Link text (optional)' : item.type === 'youtube' ? 'Video title (optional)' : 'Caption (optional)', `${path}.title`));
    if (item.type === 'image') fields.append(field('Image description (alt text)', `${path}.alt`));
    const details = el('details', 'item-details');
    details.append(el('summary', '', item.type === 'link' ? 'Image preview and description' : 'More details'));
    const extra = el('div', 'fields');
    if (item.type === 'link') extra.append(
      field('Preview image URL (optional)', `${path}.image`, { type: 'url', placeholder: 'https://…', hint: 'Use a direct image file URL. On Wikimedia Commons, copy the Original file link.' }),
      field('Image description (alt text)', `${path}.alt`)
    );
    extra.append(field('Description (optional)', `${path}.description`, { type: 'textarea', rows: 2 }));
    details.open = Boolean(item.description || (item.type === 'link' && (item.image || item.alt)));
    details.append(extra); group.append(heading, fields, details);
    return group;
  }
  function renderResourceControls() {
    [...$('#resources').children].forEach((group, index) => {
      const heading = group.querySelector('.item-heading');
      heading.querySelector('.item-actions')?.remove();
      itemControls(heading, index, `references.${selected}.resources`, renderResources, 'item');
    });
  }
  function renderResources() {
    const container = $('#resources'); container.replaceChildren();
    if (selected < 0) return;
    config.references[selected].resources.forEach((item, index) => container.append(renderResource(item, index)));
    renderResourceControls();
  }
  function renderAll() { renderBook(); renderReferenceList(); renderReference(); }
  function replaceConfig(next, name, action = 'open file') {
    snapshot(action); config = next; selected = -1; sourceName = name;
    $('#book-details').open = true; renderAll(); showFileError(); changed({ immediate: true, example: action === 'load example' });
    $('#file-status').textContent = `Opened ${name}.`;
  }

  $('#add-book-link').addEventListener('click', () => {
    snapshot('add link'); config.book.links.push({ label: '', url: '' });
    renderBookLinks(); changed(); focusPath(`book.links.${config.book.links.length - 1}.label`);
  });
  $('#add-reference').addEventListener('click', () => {
    snapshot('add reference'); const lastPage = config.references[selected]?.page || config.references.at(-1)?.page || 1;
    config.references.push(blankReference(lastPage)); selected = config.references.length - 1;
    $('#book-details').open = false; renderReferenceList(); renderReference(); changed(); focusPath(`references.${selected}.title`);
  });
  for (const type of ['link', 'image', 'youtube']) $(`#add-${type}`).addEventListener('click', () => {
    if (selected < 0) return;
    snapshot(`add ${type === 'youtube' ? 'video' : type}`);
    const item = blankResource(type);
    const index = config.references[selected].resources.push(item) - 1;
    $('#resources').append(renderResource(item, index)); renderResourceControls(); renderReferenceList(); changed();
    focusPath(`references.${selected}.resources.${index}.url`);
  });
  $('#remove-reference').addEventListener('click', () => {
    if (selected < 0) return;
    snapshot('remove reference'); config.references.splice(selected, 1); selected = Math.min(selected, config.references.length - 1);
    renderReferenceList(); renderReference(); changed({ immediate: true });
  });
  $('#duplicate-reference').addEventListener('click', () => {
    if (selected < 0) return;
    snapshot('duplicate reference'); const duplicate = clone(config.references[selected]);
    if (duplicate.title.trim()) duplicate.title += ' (copy)';
    config.references.splice(selected + 1, 0, duplicate); selected += 1;
    renderReferenceList(); renderReference(); changed({ immediate: true }); focusPath(`references.${selected}.title`);
  });
  for (const [id, delta] of [['#move-up', -1], ['#move-down', 1]]) $(id).addEventListener('click', () => {
    if (selected < 0 || !config.references[selected + delta]) return;
    snapshot('move reference'); const array = config.references;
    [array[selected], array[selected + delta]] = [array[selected + delta], array[selected]]; selected += delta;
    renderReferenceList(); renderReference(); changed({ immediate: true });
  });
  $('#new-book').addEventListener('click', () => {
    snapshot('new book'); config = blankBook(); selected = -1; sourceName = 'New book';
    hasPreview = false; $('#preview').srcdoc = ''; $('#preview-empty').hidden = false;
    $('#book-details').open = true; showFileError(); renderAll(); changed({ immediate: true }); focusPath('book.title');
    $('#file-status').textContent = 'New book. Use Undo to return to the previous book.';
  });
  $('#load-example').addEventListener('click', () => {
    replaceConfig(core.normalize(bundle.initial), bundle.sourceName, 'load example');
    $('#file-status').textContent = 'Loaded the example. Use Undo to return to the previous book.';
  });
  $('#undo').addEventListener('click', () => {
    const previous = history.pop(); if (!previous) return;
    ({ config, selected, sourceName } = previous); renderAll(); showFileError(); changed({ immediate: true });
    $('#undo').hidden = !history.length;
    if (history.length) $('#undo').textContent = `Undo ${history.at(-1).label}`;
    $('#file-status').textContent = `Undid ${previous.label}.`;
  });
  $('#open-config').addEventListener('click', () => $('#config-file').click());
  function clearPasteError() {
    $('#paste-error').textContent = ''; $('#paste-error').hidden = true;
    $('#paste-yaml').removeAttribute('aria-invalid');
  }
  $('#paste-config').addEventListener('click', () => {
    clearPasteError(); $('#paste-dialog').showModal();
  });
  $('#cancel-paste').addEventListener('click', () => $('#paste-dialog').close());
  $('#paste-yaml').addEventListener('input', clearPasteError);
  $('#paste-yaml-form').addEventListener('submit', event => {
    event.preventDefault();
    try {
      const source = $('#paste-yaml').value;
      if (!source.trim()) throw Error('Paste a YAML config first.');
      if (new Blob([source]).size > 5 * 1024 * 1024) throw Error('Pasted YAML must be smaller than 5 MB.');
      const next = core.parse(source, yaml);
      replaceConfig(next, 'Pasted YAML', 'paste YAML');
      $('#file-status').textContent = 'Loaded pasted YAML. Use Undo to return to the previous book.';
      $('#paste-dialog').close(); $('#paste-yaml').value = ''; clearPasteError();
    } catch (error) {
      $('#paste-error').textContent = `${friendly(error)} Your current work has not been replaced.`;
      $('#paste-error').hidden = false; $('#paste-yaml').setAttribute('aria-invalid', 'true'); $('#paste-yaml').focus();
    }
  });
  $('#config-file').addEventListener('change', async event => {
    const file = event.target.files[0]; event.target.value = ''; if (!file) return;
    const sequence = ++importSequence;
    $('#open-config').disabled = true;
    try {
      if (file.size > 5 * 1024 * 1024) throw Error('Choose a file smaller than 5 MB.');
      const source = await file.text(); if (sequence !== importSequence) return;
      let next;
      if (/\.ya?ml$/i.test(file.name)) next = core.parse(source, yaml);
      else if (/\.html?$/i.test(file.name)) {
        const doc = new DOMParser().parseFromString(source, 'text/html');
        const embedded = doc.querySelector('script#book-config[type="application/json"]');
        if (!embedded) throw Error('This HTML file has no editable config. Open a YAML file or an HTML page exported by this editor.');
        next = core.normalize(JSON.parse(embedded.textContent));
      } else throw Error('Choose a .yaml, .yml, or exported .html file.');
      replaceConfig(next, file.name);
    } catch (error) { showFileError(`Could not open ${file.name}. ${friendly(error)} Your current work has not been replaced.`); }
    finally { if (sequence === importSequence) $('#open-config').disabled = false; }
  });
  function exportFile() {
    const format = $('#export-format').value;
    const contents = format === 'html' ? core.renderHTML(config, bundle.reader) : core.serialize(config, yaml);
    const type = (format === 'html' ? 'text/html' : 'application/yaml') + ';charset=utf-8';
    return { format, contents, type, name: core.filename(config.book.title, format) };
  }
  function updateCopyLabel() { $('#copy-export').textContent = `Copy ${$('#export-format').value.toUpperCase()}`; }
  $('#export-format').addEventListener('change', updateCopyLabel);
  $('#download').addEventListener('click', () => {
    try {
      const file = exportFile();
      const url = URL.createObjectURL(new Blob([file.contents], { type: file.type }));
      const anchor = el('a'); anchor.href = url; anchor.download = file.name; document.body.append(anchor); anchor.click(); anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      unsaved = false; $('#file-status').textContent = `Downloaded ${file.name}.`;
    } catch (error) { showFileError(friendly(error)); }
  });
  function selectCopyText() { $('#copy-output').focus(); $('#copy-output').select(); }
  $('#select-copy').addEventListener('click', selectCopyText);
  $('#copy-export').addEventListener('click', async () => {
    let file;
    try { file = exportFile(); }
    catch (error) { showFileError(friendly(error)); return; }
    copying = true; $('#copy-export').disabled = true;
    try {
      await navigator.clipboard.writeText(file.contents);
      $('#file-status').textContent = `Copied ${file.format.toUpperCase()}. Paste it into your Gist or a text editor.`;
    } catch {
      $('#copy-title').textContent = `Copy ${file.format.toUpperCase()}`;
      $('#copy-output').value = file.contents;
      $('#copy-dialog').showModal(); selectCopyText();
    } finally { copying = false; $('#copy-export').disabled = $('#download').disabled; }
  });
  $('#preview-size').addEventListener('change', event => $('.preview-canvas').classList.toggle('phone', event.target.value === 'phone'));
  window.addEventListener('beforeunload', event => {
    if (unsaved && !draftSaved) { event.preventDefault(); event.returnValue = ''; }
  });
  updateCopyLabel(); renderAll(); saveDraft(); updatePreview();
})();
