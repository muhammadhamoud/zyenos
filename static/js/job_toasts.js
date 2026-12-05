/*
 * Background jobs: a progress card in the bottom-right corner of every page, for each job the user started
 * (sync codes from the database, standard mappings, system forecast, load into database, load a file,
 * download a template). Reads /jobs/feed/ while a job runs; a finished job is shown once.
 *
 *   JobToasts.watch(id, {download: true})   follow a job just started (download its file when ready)
 *   JobToasts.error(text)                   a card with an error (e.g. a job that could not start)
 *
 * Downloads and "show once" survive moving to another page (localStorage), so the user can keep working.
 */
(function () {
  'use strict';
  var root = document.getElementById('job-toasts');
  if (!root || window.JobToasts) return;
  var FEED = root.dataset.feed, CSRF = root.dataset.csrf;
  var POLL_MS = 1500, LS_SEEN = 'jobs:seen', LS_DL = 'jobs:autodl';

  function load(k) { try { return JSON.parse(localStorage.getItem(k) || '[]'); } catch (e) { return []; } }
  function save(k, v) { try { localStorage.setItem(k, JSON.stringify(v.slice(-50))); } catch (e) { /* private mode */ } }
  function add(k, id) { var v = load(k); if (v.indexOf(id) < 0) { v.push(id); save(k, v); } }
  function drop(k, id) { save(k, load(k).filter(function (x) { return x !== id; })); }
  function has(k, id) { return load(k).indexOf(id) >= 0; }
  // finished cards stay on screen across pages: {id: hide at (ms), 0 = until closed}
  var LS_PIN = 'jobs:pin', SHOW_MS = 15000;
  function pins() { try { return JSON.parse(localStorage.getItem(LS_PIN) || '{}'); } catch (e) { return {}; } }
  function pin(id, until) { var p = pins(); p[id] = until; try { localStorage.setItem(LS_PIN, JSON.stringify(p)); } catch (e) { /* */ } }
  function unpin(id) { var p = pins(); delete p[id]; try { localStorage.setItem(LS_PIN, JSON.stringify(p)); } catch (e) { /* */ } }
  function pinned(id) { var u = pins()[id]; return u !== undefined && (u === 0 || u > Date.now()); }
  (function prune() { var p = pins(), now = Date.now(); Object.keys(p).forEach(function (k) { if (p[k] && p[k] <= now) unpin(k); }); })();

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  var cards = {}, watched = {}, sawActive = {}, timer = null;
  var reloadIds = [];
  Array.prototype.forEach.call(document.querySelectorAll('[data-job-reload]'), function (e) {
    (e.dataset.jobReload || '').split(',').forEach(function (x) { if (+x) reloadIds.push(+x); });
  });

  function card(id, title) {
    if (cards[id]) return cards[id];
    var t = el('div', 'job-toast');
    var head = el('div', 'job-toast-head');
    var icon = el('i', 'fas fa-circle-notch fa-spin'); icon.setAttribute('aria-hidden', 'true');
    var name = el('span', null, title); name.title = title;
    var x = el('button', 'job-toast-x'); x.type = 'button'; x.setAttribute('aria-label', 'Hide'); x.title = 'Hide (it keeps running; the bell tells you when it is done)';
    x.innerHTML = '&times;';
    x.addEventListener('click', function () { t.remove(); delete cards[id]; if (id > 0) { add(LS_SEEN, id); unpin(id); } });
    head.appendChild(icon); head.appendChild(name); head.appendChild(x);
    var msg = el('div', 'job-toast-msg');
    var bar = el('div', 'job-toast-bar'); var fill = el('b'); bar.appendChild(fill);
    var acts = el('div', 'job-toast-actions');
    t.appendChild(head); t.appendChild(msg); t.appendChild(bar); t.appendChild(acts);
    root.appendChild(t);
    cards[id] = { node: t, icon: icon, name: name, msg: msg, bar: bar, fill: fill, acts: acts };
    return cards[id];
  }

  function link(c, text, href, cls) {
    var a = el('a', cls || null, text); a.href = href; c.acts.appendChild(a); return a;
  }

  function download(href) {
    var a = document.createElement('a');
    a.href = href; a.style.display = 'none';
    document.body.appendChild(a); a.click(); a.remove();
  }

  function stop(j) {
    var body = new URLSearchParams({ csrfmiddlewaretoken: CSRF, next: location.pathname });
    fetch(j.cancel, { method: 'POST', body: body, credentials: 'same-origin', headers: { 'X-CSRFToken': CSRF } })
      .then(function () { tick(); });
  }

  function show(j) {
    if (j.active) {
      sawActive[j.id] = true;
      var c = card(j.id, j.title);
      var pct = j.total ? Math.max(4, Math.round(100 * j.done / j.total)) : 4;
      c.fill.style.width = pct + '%';
      c.msg.textContent = (j.status === 'queued' ? 'Waiting for a free worker' : (j.message || 'Working…')) +
        (j.stopping ? ' · stopping…' : ' · runs in the background, you can keep working');
      c.acts.textContent = '';
      if (j.stoppable) {
        var b = el('button', 'is-stop', 'Stop'); b.type = 'button';
        b.addEventListener('click', function () { b.disabled = true; stop(j); });
        c.acts.appendChild(b);
      }
      return true;
    }
    // finished: show it once
    if (cards[j.id] && cards[j.id].node.classList.contains('is-ok')) return false;
    // the page waits for this job (data-job-reload): reload it to show the outcome
    if (reloadIds.indexOf(j.id) >= 0) {
      add(LS_SEEN, j.id);
      if (j.kind !== 'plan_upload') sessionStorage.setItem('jobs:after', String(j.id));   // the upload shows its own result
      setTimeout(function () { location.reload(); }, 400);
      return false;
    }
    var onScreen = cards[j.id];
    if (onScreen && (onScreen.node.classList.contains('is-ok') || onScreen.node.classList.contains('is-err'))) return false;   // finished card already shown
    var after = sessionStorage.getItem('jobs:after') === String(j.id);
    if (after) sessionStorage.removeItem('jobs:after');
    var again = has(LS_SEEN, j.id);
    if (again && !after && !onScreen && !pinned(j.id)) return false;   // shown before and its time is up (or closed)
    // this page already shows the outcome (rendered after the job ended)
    if (!again && !after && !onScreen && j.reload && j.link && new URL(j.link, location.href).pathname === location.pathname) { add(LS_SEEN, j.id); return false; }
    add(LS_SEEN, j.id);
    if (!again || after) pin(j.id, j.status === 'done' ? Date.now() + SHOW_MS : 0);
    var c2 = card(j.id, j.title);
    var ok = j.status === 'done';
    c2.node.classList.add(ok ? 'is-ok' : 'is-err');
    c2.icon.className = ok ? 'fas fa-check-circle' : (j.status === 'cancelled' ? 'fas fa-ban' : 'fas fa-exclamation-circle');
    c2.fill.style.width = '100%';
    if (!ok) c2.bar.remove();
    c2.msg.textContent = j.message || (ok ? 'Done.' : 'Stopped.');
    c2.acts.textContent = '';
    if (j.download) {
      var auto = has(LS_DL, j.id);
      if (auto) { drop(LS_DL, j.id); download(j.download); c2.msg.textContent = 'Downloaded: see your browser downloads. The file is kept for 24 hours.'; }
      link(c2, auto ? 'Download again' : 'Download', j.download);
    } else if (j.link && new URL(j.link, location.href).pathname !== location.pathname) {
      link(c2, 'Open', j.link);
    }
    if (!ok) link(c2, 'Details', j.detail);
    if (ok) setTimeout(function () { c2.node.remove(); delete cards[j.id]; unpin(j.id); }, Math.max(1000, (pins()[j.id] || Date.now() + SHOW_MS) - Date.now()));
    return false;
  }

  function tick() {
    clearTimeout(timer);
    var ids = Object.keys(watched).concat(load(LS_DL).map(String), Object.keys(pins()));
    fetch(FEED + (ids.length ? '?ids=' + ids.join(',') : ''), { headers: { 'Accept': 'application/json' }, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) {
        var any = false;
        (d.jobs || []).forEach(function (j) { if (show(j)) any = true; else delete watched[j.id]; });
        if (any || Object.keys(watched).length) timer = setTimeout(tick, POLL_MS);
      })
      .catch(function () { timer = setTimeout(tick, POLL_MS * 4); });
  }

  window.JobToasts = {
    watch: function (id, opts) {
      watched[id] = true;
      if (opts && opts.download) add(LS_DL, id);
      tick();
    },
    error: function (text, title) {
      var id = -Date.now();
      var c = card(id, title || 'Could not start');
      c.node.classList.add('is-err'); c.icon.className = 'fas fa-exclamation-circle'; c.bar.remove();
      c.msg.textContent = text;
    },
  };
  // <form data-job-form="download"> starts a job without leaving the page (the view answers {job} to JSON);
  // the card follows it and downloads its file when it is ready.
  document.addEventListener('submit', function (e) {
    var f = e.target;
    if (!(f instanceof HTMLFormElement) || !f.hasAttribute('data-job-form')) return;
    e.preventDefault();
    var btn = f.querySelector('[type=submit]');
    if (btn) btn.disabled = true;
    fetch(f.action, { method: 'POST', body: new FormData(f), credentials: 'same-origin',
                      headers: { 'Accept': 'application/json', 'X-CSRFToken': CSRF } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (!res.ok || res.d.error || !res.d.job) { window.JobToasts.error(res.d.error || 'It could not be started.'); return; }
        window.JobToasts.watch(res.d.job, { download: f.getAttribute('data-job-form') === 'download' });
      })
      .catch(function () { window.JobToasts.error('It could not be started. Try again.'); })
      .then(function () { if (btn) setTimeout(function () { btn.disabled = false; }, 1500); });
  });
  document.addEventListener('visibilitychange', function () { if (!document.hidden) tick(); });
  tick();
})();
