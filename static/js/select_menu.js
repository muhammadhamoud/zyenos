/* Select menus: every native single-choice <select> on the page opens a styled menu like the navbar's
   property switcher instead of the browser's own list (styles: .select-menu-* in static/css/design.css).

   The real <select> stays in the page, invisible, and keeps its name, value, required, form and events:
   choosing an item sets select.value and fires "input" and "change", so form posts, onchange="...",
   htmx triggers and Alpine x-model work as before. The button takes the select's own classes, so it keeps
   its size and place in the layout.

   Left alone: <select multiple>, <select size="n">, selects inside the searchable pickers (.picker-select)
   and any select marked data-native. Selects added later (htmx swaps, Alpine templates, Angular views) are
   picked up too, and a select taken out of the page takes its button with it.
   Inside a popover or dropdown, choosing an item (or Esc) closes only this menu: the popover stays open.
   A long list (more than 8 items) gets a search box inside the menu.

   The Angular app bundles this same file (frontend/angular.json "scripts"), so both look and behave alike. */
(function () {
  'use strict';

  const SEARCH_FROM = 9;
  const menus = new Set();
  let openMenu = null;

  const skip = (s) =>
    s.multiple || s.size > 1 || s.dataset.native !== undefined || s.dataset.selectMenu === 'on' ||
    s.closest('.picker-select, [data-native-selects]') || s.closest('template');

  function enhance(select) {
    if (skip(select)) return;
    select.dataset.selectMenu = 'on';

    const button = document.createElement('button');
    button.type = 'button';
    button.className = (select.className + ' select-menu-button').trim();
    button.setAttribute('aria-haspopup', 'listbox');
    button.setAttribute('aria-expanded', 'false');
    const label = select.getAttribute('aria-label') || (select.labels && select.labels[0] && select.labels[0].textContent.trim());
    if (label) button.setAttribute('aria-label', label);
    if (select.title) button.title = select.title;
    const text = document.createElement('span');
    text.className = 'select-menu-text';
    button.appendChild(text);
    select.insertAdjacentElement('afterend', button);
    select.classList.add('select-menu-native');
    select.tabIndex = -1;

    const menu = { select, button, text, panel: null, active: -1, items: [], q: '' };
    menus.add(menu);
    sync(menu);

    button.addEventListener('click', () => (openMenu === menu ? close() : open(menu)));
    button.addEventListener('keydown', (e) => {
      if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key)) { e.preventDefault(); open(menu); }
    });
    select.addEventListener('change', () => sync(menu));
    select.addEventListener('focus', () => button.focus());           // <label for> and form errors
    select.addEventListener('invalid', () => button.classList.add('is-invalid'));
    new MutationObserver(() => sync(menu)).observe(select, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['disabled', 'style', 'class'] });
  }

  // Mirror the select into the button: chosen text, placeholder look, disabled, hidden.
  function sync(menu) {
    const { select, button, text } = menu;
    if (!select.isConnected) { button.remove(); menus.delete(menu); return; }
    const opt = select.options[select.selectedIndex];
    const label = opt ? opt.textContent.trim() : '';
    if (text.textContent !== label) text.textContent = label;
    button.classList.toggle('is-placeholder', !opt || opt.value === '');
    button.disabled = select.disabled;
    button.hidden = select.hidden || select.style.display === 'none';
    if (select.value) button.classList.remove('is-invalid');
  }

  function buildPanel(menu) {
    const panel = document.createElement('div');
    panel.className = 'select-menu-panel';
    // The panel lives at the end of <body> (or of the open modal dialog), outside any popover the select sits in (Export to Excel, filters, ...).
    // A click in it must not reach that popover's "click outside closes me" (Angular clickOutside, Alpine
    // @click.outside), or choosing an item would close the popover too.
    panel.addEventListener('click', (e) => e.stopPropagation());
    const many = menu.select.options.length >= SEARCH_FROM;
    if (many) {
      const box = document.createElement('div');
      box.className = 'select-menu-search';
      box.innerHTML = '<i class="fas fa-search" aria-hidden="true"></i>';
      const input = document.createElement('input');
      input.type = 'search';
      input.placeholder = 'Search…';
      input.autocomplete = 'off';
      input.setAttribute('aria-label', 'Search the list');
      input.dataset.native = '';
      box.appendChild(input);
      panel.appendChild(box);
      input.addEventListener('input', () => { menu.q = input.value; render(menu); });
      input.addEventListener('keydown', (e) => keys(menu, e));
      menu.search = input;
    } else {
      menu.search = null;
      panel.tabIndex = -1;
      panel.addEventListener('keydown', (e) => keys(menu, e));
    }
    const list = document.createElement('ul');
    list.className = 'select-menu-list';
    list.setAttribute('role', 'listbox');
    panel.appendChild(list);
    menu.list = list;
    return panel;
  }

  // The list: optgroup headers, then options; the chosen one ticked.
  function render(menu) {
    const words = menu.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const list = menu.list;
    list.innerHTML = '';
    menu.items = [];
    let group = null;
    Array.from(menu.select.options).forEach((opt) => {
      const label = opt.textContent.trim();
      const hay = (label + ' ' + (opt.dataset.code || '')).toLowerCase();
      if (!words.every((w) => hay.includes(w))) return;
      const og = opt.parentElement.tagName === 'OPTGROUP' ? opt.parentElement : null;
      if (og && og !== group) {
        const head = document.createElement('li');
        head.className = 'select-menu-group';
        head.textContent = og.label;
        list.appendChild(head);
      }
      group = og;
      const li = document.createElement('li');
      li.className = 'select-menu-option';
      li.setAttribute('role', 'option');
      const selected = opt.selected;
      li.setAttribute('aria-selected', selected ? 'true' : 'false');
      if (selected) li.classList.add('is-selected');
      if (opt.value === '') li.classList.add('is-placeholder');
      if (opt.disabled || (og && og.disabled)) { li.classList.add('is-disabled'); li.setAttribute('aria-disabled', 'true'); }
      const span = document.createElement('span');
      span.textContent = label;
      li.appendChild(span);
      if (opt.dataset.code) {
        const code = document.createElement('em');
        code.textContent = opt.dataset.code;
        li.appendChild(code);
      }
      if (selected) li.insertAdjacentHTML('beforeend', '<i class="fas fa-check" aria-hidden="true"></i>');
      const index = menu.items.length;
      li.addEventListener('mousemove', () => setActive(menu, index, false));
      li.addEventListener('mousedown', (e) => e.preventDefault());   // keep focus in the menu
      li.addEventListener('click', () => choose(menu, opt));
      menu.items.push({ li, opt });
      list.appendChild(li);
    });
    if (!menu.items.length) {
      const none = document.createElement('li');
      none.className = 'select-menu-empty';
      none.textContent = 'No match.';
      list.appendChild(none);
    }
    const chosen = menu.items.findIndex((it) => it.opt.selected);
    setActive(menu, words.length ? firstEnabled(menu, 0, 1) : (chosen >= 0 ? chosen : firstEnabled(menu, 0, 1)), true);
  }

  function firstEnabled(menu, from, step) {
    const n = menu.items.length;
    for (let k = 0; k < n; k++) {
      const i = (from + k * step + n * n) % n;
      if (!menu.items[i].opt.disabled) return i;
    }
    return -1;
  }

  function setActive(menu, i, scroll) {
    menu.items.forEach((it, k) => it.li.classList.toggle('is-active', k === i));
    menu.active = i;
    if (scroll && i >= 0) menu.items[i].li.scrollIntoView({ block: 'nearest' });
  }

  function keys(menu, e) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const step = e.key === 'ArrowDown' ? 1 : -1;
      setActive(menu, firstEnabled(menu, menu.active + step, step), true);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const it = menu.items[menu.active];
      if (it && !it.opt.disabled) choose(menu, it.opt);
    } else if (e.key === 'Escape') {
      e.preventDefault(); e.stopPropagation(); close(true);   // closes this menu only, not the popover around it
    } else if (e.key === 'Tab') {
      close(false);
    } else if (!menu.search && e.key.length === 1 && /\S/.test(e.key)) {
      // Short list without a search box: a letter jumps to the next item starting with it.
      const ch = e.key.toLowerCase();
      const n = menu.items.length;
      for (let k = 1; k <= n; k++) {
        const i = (menu.active + k) % n;
        if (menu.items[i].opt.textContent.trim().toLowerCase().startsWith(ch)) { setActive(menu, i, true); break; }
      }
    }
  }

  function choose(menu, opt) {
    if (opt.disabled) return;
    const changed = menu.select.value !== opt.value;
    menu.select.value = opt.value;
    close(true);
    if (changed) {
      menu.select.dispatchEvent(new Event('input', { bubbles: true }));
      menu.select.dispatchEvent(new Event('change', { bubbles: true }));
    }
    sync(menu);
  }

  // Fixed to the window, under the button (above it when there is no room), so a table or card that
  // clips its content never cuts the menu off.
  function place(menu) {
    const r = menu.button.getBoundingClientRect();
    const p = menu.panel;
    const width = Math.max(r.width, 200);
    p.style.minWidth = width + 'px';
    p.style.maxWidth = Math.max(width, Math.min(420, window.innerWidth - 16)) + 'px';
    const left = Math.min(Math.max(8, r.left), window.innerWidth - p.offsetWidth - 8);
    p.style.left = Math.max(8, left) + 'px';
    const below = window.innerHeight - r.bottom - 8;
    const above = r.top - 8;
    const h = p.offsetHeight;
    if (h > below && above > below) {
      p.style.top = Math.max(8, r.top - h - 6) + 'px';
      p.classList.add('is-above');
    } else {
      p.style.top = (r.bottom + 6) + 'px';
      p.classList.remove('is-above');
    }
  }

  function open(menu) {
    if (menu.select.disabled) return;
    close(false);
    openMenu = menu;
    menu.q = '';
    menu.panel = buildPanel(menu);
    // In a modal <dialog> the panel must go inside it: the dialog sits in the top layer, above anything at the
    // end of <body>, and the page behind it does not take clicks.
    (menu.button.closest('dialog[open]') || document.body).appendChild(menu.panel);
    render(menu);
    place(menu);
    menu.button.setAttribute('aria-expanded', 'true');
    menu.button.classList.add('is-open');
    (menu.search || menu.panel).focus({ preventScroll: true });
    if (menu.active >= 0) menu.items[menu.active].li.scrollIntoView({ block: 'nearest' });
  }

  function close(refocus) {
    const menu = openMenu;
    if (!menu) return;
    openMenu = null;
    if (menu.panel) menu.panel.remove();
    menu.panel = null;
    menu.button.setAttribute('aria-expanded', 'false');
    menu.button.classList.remove('is-open');
    if (refocus) menu.button.focus({ preventScroll: true });
  }

  document.addEventListener('mousedown', (e) => {
    if (openMenu && !openMenu.panel.contains(e.target) && !openMenu.button.contains(e.target)) close(false);
  }, true);
  window.addEventListener('resize', () => openMenu && place(openMenu));
  document.addEventListener('scroll', (e) => {
    if (openMenu && !openMenu.panel.contains(e.target)) place(openMenu);
  }, true);

  // A script may set select.value without an event (e.g. Alpine x-model): catch up after any click or key,
  // and every half second as a fallback.
  const syncAll = () => menus.forEach(sync);
  document.addEventListener('click', () => setTimeout(syncAll, 0));
  document.addEventListener('keyup', () => setTimeout(syncAll, 0));
  setInterval(syncAll, 500);

  function scan(root) {
    if (root.tagName === 'SELECT') enhance(root);
    else if (root.querySelectorAll) root.querySelectorAll('select').forEach(enhance);
  }
  function start() {
    scan(document);
    new MutationObserver((records) => {
      let removed = false;
      records.forEach((r) => {
        r.addedNodes.forEach((n) => n.nodeType === 1 && scan(n));
        removed = removed || r.removedNodes.length > 0;
      });
      if (removed) {
        if (openMenu && !openMenu.select.isConnected) close(false);
        syncAll();   // drops the buttons of selects that left the page
      }
    }).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
