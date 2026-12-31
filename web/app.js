(() => {
  'use strict';

  const track = document.querySelector('#references');
  const columns = [...track.querySelectorAll('.page-column')];
  const cards = [...track.querySelectorAll('.reference-card')];
  const pageLinks = [...document.querySelectorAll('.page-index a')];
  const search = document.querySelector('#search');
  const kind = document.querySelector('#kind');
  const clear = document.querySelector('#clear-filters');
  const previous = document.querySelector('#previous');
  const next = document.querySelector('#next');
  const status = document.querySelector('#jump-status');
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  let activePage = null;
  let scheduled = false;

  const visibleColumns = () => columns.filter(column => !column.hidden);
  const leftPadding = () => parseFloat(getComputedStyle(track).paddingLeft) || 0;
  const offset = column => column.getBoundingClientRect().left - track.getBoundingClientRect().left - leftPadding();

  function updatePosition() {
    const visible = visibleColumns();
    const nearest = visible.reduce((best, column) => !best || Math.abs(offset(column)) < Math.abs(offset(best)) ? column : best, null);
    activePage = nearest;
    const index = visible.indexOf(nearest);
    previous.disabled = index <= 0;
    next.disabled = index < 0 || index >= visible.length - 1;
    for (const link of pageLinks) {
      if (nearest && link.dataset.page === nearest.dataset.page) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
  }

  function navigate(column, { instant = false, setHash = true } = {}) {
    if (!column) return;
    track.scrollTo({ left: track.scrollLeft + offset(column), behavior: instant || reducedMotion.matches ? 'instant' : 'smooth' });
    if (setHash) {
      // Some browsers restrict History API calls on local files.
      try { history.replaceState(null, '', `#${column.id}`); } catch { /* Scrolling still works. */ }
    }
    updatePosition();
  }

  function applyFilters() {
    const terms = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    for (const card of cards) {
      card.hidden = !terms.every(term => card.dataset.search.includes(term)) || (kind.value !== '' && card.dataset.kind !== kind.value);
    }
    for (const column of columns) {
      const count = [...column.querySelectorAll('.reference-card')].filter(card => !card.hidden).length;
      column.hidden = count === 0;
      column.classList.remove('last-visible');
      column.querySelector('.page-count').textContent = `${count} reference${count === 1 ? '' : 's'}`;
    }
    const visible = visibleColumns();
    visible.at(-1)?.classList.add('last-visible');
    const count = cards.filter(card => !card.hidden).length;
    document.querySelector('#result-count').textContent = `${count} reference${count === 1 ? '' : 's'} across ${visible.length} page${visible.length === 1 ? '' : 's'}`;
    document.querySelector('#search-empty').hidden = count > 0 || cards.length === 0;
    clear.hidden = terms.length === 0 && kind.value === '';
    for (const link of pageLinks) link.hidden = !visible.some(column => column.dataset.page === link.dataset.page);
    status.textContent = '';
    track.scrollTo({ left: 0, behavior: 'instant' });
    updatePosition();
  }

  function resetFilters() {
    search.value = '';
    kind.value = '';
    applyFilters();
  }

  search.addEventListener('input', applyFilters);
  kind.addEventListener('change', applyFilters);
  for (const button of [clear, document.querySelector('#reset-search')]) {
    button.addEventListener('click', () => { resetFilters(); search.focus(); });
  }

  document.querySelector('#jump-form').addEventListener('submit', event => {
    event.preventDefault();
    const number = Number(document.querySelector('#jump-page').value);
    if (!Number.isSafeInteger(number) || number < 1) return;
    if (!columns.length) {
      status.textContent = 'There are no referenced pages yet.';
      return;
    }
    const target = columns.find(column => Number(column.dataset.page) >= number) || columns.at(-1);
    const hadFilters = search.value !== '' || kind.value !== '';
    if (hadFilters) resetFilters();
    navigate(target);
    const explanation = Number(target.dataset.page) === number ? `Page ${number}.` : `No reference on page ${number}. Showing ${number > Number(target.dataset.page) ? 'the last referenced' : 'the next referenced'} page, ${target.dataset.page}.`;
    status.textContent = explanation + (hadFilters ? ' Filters cleared.' : '');
  });

  for (const link of pageLinks) {
    link.addEventListener('click', event => {
      event.preventDefault();
      navigate(columns.find(column => column.dataset.page === link.dataset.page));
    });
  }
  function step(direction) {
    const visible = visibleColumns();
    const index = visible.indexOf(activePage);
    navigate(visible[Math.max(0, Math.min(visible.length - 1, index + direction))]);
  }
  previous.addEventListener('click', () => step(-1));
  next.addEventListener('click', () => step(1));
  track.addEventListener('keydown', event => {
    if (event.target !== track || event.altKey || event.ctrlKey || event.metaKey) return;
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    if (event.key === 'Home') navigate(visibleColumns()[0]);
    else if (event.key === 'End') navigate(visibleColumns().at(-1));
    else step(event.key === 'ArrowRight' ? 1 : -1);
  });
  track.addEventListener('wheel', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || Math.abs(event.deltaX) >= Math.abs(event.deltaY)) return;
    const scale = event.deltaMode === 1 ? 20 : event.deltaMode === 2 ? track.clientWidth : 1;
    const delta = event.deltaY * scale;
    const max = track.scrollWidth - track.clientWidth;
    if ((delta > 0 && track.scrollLeft < max - 1) || (delta < 0 && track.scrollLeft > 1)) {
      event.preventDefault();
      track.scrollBy({ left: delta, behavior: 'instant' });
    }
  }, { passive: false });
  track.addEventListener('scroll', () => {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(() => { scheduled = false; updatePosition(); });
  }, { passive: true });
  window.addEventListener('resize', updatePosition);

  function followHash() {
    if (!/^#page-\d+$/.test(location.hash)) return;
    const target = columns.find(column => `#${column.id}` === location.hash);
    if (target) {
      if (target.hidden) resetFilters();
      navigate(target, { instant: true, setHash: false });
    }
  }
  window.addEventListener('hashchange', followHash);

  document.querySelectorAll('.video-play').forEach(button => {
    button.addEventListener('click', () => {
      const stage = button.closest('.video-stage');
      const iframe = document.createElement('iframe');
      iframe.src = `https://www.youtube-nocookie.com/embed/${stage.dataset.videoId}`;
      iframe.title = button.dataset.title;
      iframe.allow = 'encrypted-media; picture-in-picture; fullscreen';
      iframe.allowFullscreen = true;
      iframe.referrerPolicy = 'strict-origin-when-cross-origin';
      stage.replaceChildren(iframe);
      iframe.focus();
    });
  });

  applyFilters();
  if (track.dataset.startPage && !location.hash) {
    navigate(columns.find(column => column.dataset.page === track.dataset.startPage), { instant: true, setHash: false });
  }
  followHash();
})();
