/* Budget / Forecast page: month chart of the plan against actual (+ on the books) and last year.
 * The metric cards switch the measure; the property table filters the chart (click to pick, several allowed).
 * Data: #plan-chart-data (apps/planning/budget/trend.py). Sums only: nights, revenue, capacity per month. */
(function () {
  'use strict';
  var dataEl = document.getElementById('plan-chart-data');
  var root = document.querySelector('.pc');
  if (!dataEl || !root) return;
  var D = JSON.parse(dataEl.textContent);
  var LABEL = root.dataset.label || 'Budget';
  var NOUN = root.dataset.noun || 'budget';
  var props = D.properties || [];
  var byId = {};
  props.forEach(function (p) { byId[p.id] = p; });

  var METRICS = {
    revenue:   { title: 'Room revenue', unit: 'money', dp: 0 },
    occupancy: { title: 'Occupancy', unit: '%', dp: 1 },
    adr:       { title: 'ADR', unit: 'money', dp: 2 },
    revpar:    { title: 'RevPAR', unit: 'money', dp: 2 },
    nights:    { title: 'Room nights', unit: 'n', dp: 0 }
  };
  var asOf = D.as_of ? new Date(D.as_of + 'T00:00:00') : null;
  var state = { metric: 'revenue', picked: new Set(), table: false, view: 'month',
                month: asOf && asOf.getFullYear() === D.year ? asOf.getMonth() : 0 };
  var dayCache = {}, DAYS_URL = root.dataset.daysUrl;
  var MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

  // ------------------------------------------------------------------ numbers
  function zero() { return [0, 0, 0]; }
  function add(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
  function value(t, metric) {          // t = [nights, revenue, capacity]
    if (!t) return null;
    switch (metric) {
      case 'revenue': return t[1] || t[0] ? t[1] : null;
      case 'nights': return t[0] || t[1] ? t[0] : null;
      case 'occupancy': return t[2] ? 100 * t[0] / t[2] : null;
      case 'adr': return t[0] ? t[1] / t[0] : null;
      case 'revpar': return t[2] ? t[1] / t[2] : null;
    }
    return null;
  }
  function selected() {
    return state.picked.size ? props.filter(function (p) { return state.picked.has(p.id); }) : props;
  }
  // per month sums of one kind (budget / actual / ly) over properties; null when none has it
  function months(list, kind) {
    var any = false, out = [];
    for (var m = 0; m < 12; m++) out.push(zero());
    list.forEach(function (p) {
      if (!p[kind]) return;
      any = true;
      for (var m = 0; m < 12; m++) out[m] = add(out[m], p[kind][m]);
    });
    return any ? out : null;
  }
  function budgeted(list) { return list.filter(function (p) { return p.budget; }); }
  function partial(list) {             // some properties with actuals have no budget: compare like for like
    var b = budgeted(list).length;
    return b > 0 && b < list.length ? b : 0;
  }
  function year(ms, upto) {
    if (!ms) return null;
    var t = zero();
    for (var m = 0; m < ms.length && (upto === undefined || m <= upto); m++) t = add(t, ms[m]);
    return t;
  }
  function currencies(list) {
    var s = {};
    list.forEach(function (p) { s[p.currency] = 1; });
    return Object.keys(s).sort();
  }
  function fmt(v, metric, short) {
    if (v === null || v === undefined || isNaN(v)) return '–';
    var m = METRICS[metric];
    if (m.unit === '%') return v.toFixed(1) + '%';
    if (short && Math.abs(v) >= 1e6) return (v / 1e6).toFixed(Math.abs(v) >= 1e7 ? 1 : 2) + 'M';
    if (short && Math.abs(v) >= 1e4) return Math.round(v / 1e3) + 'k';
    return v.toLocaleString(undefined, { minimumFractionDigits: m.dp, maximumFractionDigits: m.dp });
  }
  function pct(a, b, metric) {          // variance of a against b
    if (a === null || b === null || !b) return null;
    return METRICS[metric].unit === '%' ? a - b : 100 * (a - b) / Math.abs(b);
  }
  function fmtPct(v, metric) {
    if (v === null || isNaN(v)) return '–';
    var s = (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1);
    return s + (METRICS[metric].unit === '%' ? ' pts' : '%');
  }
  function tone(v) { return v === null || isNaN(v) ? '' : v >= 0 ? 'pc-up' : 'pc-down'; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  // ------------------------------------------------------------------ cards + table
  function renderCards(list) {
    var b = months(list, 'budget'), a = months(list, 'actual'), l = months(list, 'ly');
    var ab = months(budgeted(list), 'actual'), part = partial(list);
    root.querySelectorAll('.pc-card').forEach(function (card) {
      var metric = card.dataset.metric;
      var vb = value(year(b), metric), va = value(year(a), metric), vl = value(year(l), metric);
      var vab = value(year(ab), metric);
      card.classList.toggle('is-active', metric === state.metric);
      card.setAttribute('aria-selected', metric === state.metric ? 'true' : 'false');
      card.querySelector('[data-v=budget]').textContent = vb !== null ? fmt(vb, metric) : fmt(va, metric);
      var ea = card.querySelector('[data-v=actual]'), el = card.querySelector('[data-v=ly]');
      if (vb !== null) {
        var d = pct(vab, vb, metric);
        ea.innerHTML = 'Actual + OTB ' + esc(fmt(part ? vab : va, metric)) + (d !== null ? ' <b class="' + tone(d) + '">' + esc(fmtPct(d, metric)) + '</b>' : '') +
          (part ? ' <span title="Only the properties with a ' + esc(NOUN) + ' are compared">(' + part + ' with a ' + esc(NOUN) + ')</span>' : '');
      } else {
        ea.textContent = 'Actual + OTB (no active ' + NOUN + ')';
      }
      el.textContent = 'Last year ' + fmt(vl, metric);
    });
  }

  function renderTable(list) {
    var metric = state.metric;
    root.querySelectorAll('.pc-mh').forEach(function (th, i) {
      th.textContent = [LABEL, 'Actual + OTB', 'Last year'][i] + ' · ' + METRICS[metric].title;
    });
    root.querySelectorAll('.pc-table tbody tr').forEach(function (tr) {
      var p = byId[tr.dataset.id];
      var picked = state.picked.has(p.id);
      tr.classList.toggle('is-picked', picked);
      tr.classList.toggle('is-dim', state.picked.size > 0 && !picked);
      tr.setAttribute('aria-pressed', picked ? 'true' : 'false');
      fill(tr, value(year(p.budget), metric), value(year(p.actual), metric), value(year(p.ly), metric), metric);
    });
    var foot = root.querySelector('.pc-table tfoot tr');
    var cur = currencies(list);
    foot.querySelector('.pc-foot-label').textContent = (state.picked.size ? 'Selected · ' : 'Total · ') + list.length + ' propert' + (list.length === 1 ? 'y' : 'ies');
    foot.querySelector('.pc-foot-cur').textContent = cur.join(', ');
    var money = METRICS[metric].unit === 'money';
    if (money && cur.length > 1) {
      ['budget', 'actual', 'vb', 'ly', 'vly'].forEach(function (k) { foot.querySelector('[data-c=' + k + ']').textContent = k === 'budget' ? 'different currencies' : ''; });
    } else {
      fill(foot, value(year(months(list, 'budget')), metric), value(year(months(list, 'actual')), metric), value(year(months(list, 'ly')), metric), metric,
           value(year(months(budgeted(list), 'actual')), metric));
    }
    root.querySelector('.pc-clear').hidden = state.picked.size === 0;
  }
  function fill(tr, vb, va, vl, metric, vab) {
    tr.querySelector('[data-c=budget]').textContent = fmt(vb, metric);
    tr.querySelector('[data-c=actual]').textContent = fmt(va, metric);
    tr.querySelector('[data-c=ly]').textContent = fmt(vl, metric);
    var d1 = pct(vab === undefined ? va : vab, vb, metric), d2 = pct(va, vl, metric);
    var c1 = tr.querySelector('[data-c=vb]'), c2 = tr.querySelector('[data-c=vly]');
    c1.textContent = fmtPct(d1, metric); c1.className = tone(d1);
    c2.textContent = fmtPct(d2, metric); c2.className = tone(d2);
  }

  // ------------------------------------------------------------------ chart (SVG)
  var chartEl = root.querySelector('.pc-chart');
  var tip = document.createElement('div');
  tip.className = 'pc-tip'; tip.hidden = true;
  chartEl.appendChild(tip);

  function niceMax(v) {
    if (!(v > 0)) return 1;
    var p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p;
    return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p;
  }

  // the chart's buckets: the 12 months, or the days of one month (fetched once per month)
  function days(list, kind) {
    var dd = dayCache[state.month];
    if (!dd || dd === 'loading') return null;
    var any = false, out = [];
    for (var i = 0; i < dd.days; i++) out.push(zero());
    list.forEach(function (p) {
      var x = dd.properties[p.id];
      if (!x || !x[kind]) return;
      any = true;
      for (var i = 0; i < dd.days; i++) out[i] = add(out[i], x[kind][i]);
    });
    return any ? out : null;
  }
  function buckets(list, kind) { return state.view === 'day' ? days(list, kind) : months(list, kind); }
  function lastActual(n) {               // index of the last bucket with actuals (after it: on the books)
    if (state.view === 'month') return D.last_actual;
    if (!asOf) return -1;
    var y = asOf.getFullYear(), m = asOf.getMonth();
    if (y > D.year || (y === D.year && m > state.month)) return n - 1;
    if (y < D.year || m < state.month) return -1;
    return asOf.getDate() - 1;
  }
  function loadDays(month) {
    if (dayCache[month]) return;
    dayCache[month] = 'loading';
    fetch(DAYS_URL + '?year=' + D.year + '&month=' + (month + 1), { headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
      .then(function (d) { dayCache[month] = d; if (state.view === 'day' && state.month === month) renderChart(selected()); })
      .catch(function () {
        delete dayCache[month];
        var ld = chartEl.querySelector('.pc-loading');
        if (ld) ld.textContent = 'Could not load the days: try again.';
      });
  }

  function renderChart(list) {
    var metric = state.metric, M = METRICS[metric], isDay = state.view === 'day';
    syncNav();
    if (isDay && (!dayCache[state.month] || dayCache[state.month] === 'loading')) {
      loadDays(state.month);
      chartEl.querySelectorAll('svg').forEach(function (s) { s.remove(); });
      if (!chartEl.querySelector('.pc-loading')) chartEl.insertAdjacentHTML('afterbegin', '<p class="pc-loading">Loading the days\u2026</p>');
      root.querySelector('.pc-title').textContent = M.title + ' by day, ' + MONTH_NAMES[state.month] + ' ' + D.year;
      return;
    }
    var ld = chartEl.querySelector('.pc-loading'); if (ld) ld.remove();
    var dd = isDay ? dayCache[state.month] : null;
    var N = isDay ? dd.days : 12;
    var labels = isDay ? Array.apply(null, { length: N }).map(function (_, i) { return String(i + 1); }) : D.months;
    var b = buckets(list, 'budget'), a = buckets(list, 'actual'), l = buckets(list, 'ly');
    var vb = b ? b.map(function (t) { return value(t, metric); }) : null;
    var va = a ? a.map(function (t) { return value(t, metric); }) : null;
    var vl = l ? l.map(function (t) { return value(t, metric); }) : null;
    var ab = buckets(budgeted(list), 'actual'), part = partial(list);
    var vab = ab ? ab.map(function (t) { return value(t, metric); }) : null;
    var last = lastActual(N);
    var cur = currencies(list);
    function name(m) { return isDay ? WD[dd.weekdays[m]] + ' ' + (m + 1) + ' ' + D.months[state.month] + ' ' + D.year : D.months[m] + ' ' + D.year; }

    root.querySelector('.pc-title').textContent = M.title + (isDay ? ' by day, ' + MONTH_NAMES[state.month] + ' ' + D.year : ' by month, ' + D.year);
    root.querySelector('.pc-sub').textContent =
      (state.picked.size ? list.map(function (p) { return p.resort; }).join(', ') : 'All ' + list.length + ' propert' + (list.length === 1 ? 'y' : 'ies')) +
      (M.unit === 'money' ? ' · ' + cur.join(', ') : '') +
      (part ? ' · ' + LABEL + ' for ' + part + ' of ' + list.length + ': compared with those only' : '') +
      (D.as_of ? ' · actual to ' + new Date(D.as_of + 'T00:00:00').toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) + ', on the books after' : '');
    var warn = root.querySelector('.pc-warn');
    warn.hidden = !(M.unit === 'money' && cur.length > 1);
    warn.textContent = 'These properties report in different currencies (' + cur.join(', ') + '): money is added as it is. Pick properties of one currency in the table below for a true total.';

    var W = Math.max(chartEl.clientWidth, 320), H = 300;
    var pad = { l: 56, r: 12, t: 12, b: 28 };
    var iw = W - pad.l - pad.r, ih = H - pad.t - pad.b, cw = iw / N;
    var all = [].concat(vb || [], va || [], vl || []).filter(function (v) { return v !== null; });
    var top = niceMax(Math.max.apply(null, all.concat([0])) * 1.05);
    var y = function (v) { return pad.t + ih - (v / top) * ih; };
    var x = function (m) { return pad.l + cw * m + cw / 2; };
    var svg = ['<svg width="' + W + '" height="' + H + '" role="img" aria-label="' + esc(M.title) + ' by ' + state.view + '">'];
    for (var i = 0; i <= 4; i++) {
      var gv = top * i / 4, gy = y(gv);
      svg.push('<line x1="' + pad.l + '" x2="' + (W - pad.r) + '" y1="' + gy + '" y2="' + gy + '" class="pc-grid"/>');
      svg.push('<text x="' + (pad.l - 8) + '" y="' + (gy + 4) + '" class="pc-ax" text-anchor="end">' + esc(fmt(gv, metric, true)) + '</text>');
    }
    if (isDay) {
      for (var w = 0; w < N; w++) if (dd.weekdays[w] >= 5) svg.push('<rect x="' + (pad.l + cw * w) + '" y="' + pad.t + '" width="' + cw + '" height="' + ih + '" class="pc-weekend"/>');
    }
    if (asOf && last < N - 1) {
      var sx = pad.l + cw * (last + 1);
      svg.push('<rect x="' + sx + '" y="' + pad.t + '" width="' + (W - pad.r - sx) + '" height="' + ih + '" class="pc-future"/>');
      svg.push('<text x="' + (sx + 6) + '" y="' + (pad.t + 12) + '" class="pc-ax pc-ax-note">on the books</text>');
    }
    var every = isDay && cw < 22 ? 2 : 1;
    for (var m = 0; m < N; m++) {
      if (m % every) continue;
      svg.push('<text x="' + x(m) + '" y="' + (H - 8) + '" class="pc-ax' + (isDay && dd.weekdays[m] >= 5 ? ' pc-ax-we' : '') + '" text-anchor="middle">' + labels[m] + '</text>');
    }
    function path(vals, from, to) {
      var d = '', pen = false;
      for (var m = from; m <= to; m++) {
        if (vals[m] === null) { pen = false; continue; }
        d += (pen ? 'L' : 'M') + x(m).toFixed(1) + ',' + y(vals[m]).toFixed(1);
        pen = true;
      }
      return d;
    }
    function dots(vals, cls, from, to) {
      for (var m = from; m <= to; m++) if (vals[m] !== null) svg.push('<circle cx="' + x(m) + '" cy="' + y(vals[m]) + '" r="' + (isDay ? 2.2 : 3) + '" class="' + cls + '"/>');
    }
    var E = N - 1;
    if (vl) { svg.push('<path d="' + path(vl, 0, E) + '" class="pc-line pc-line-ly"/>'); dots(vl, 'pc-dot-ly', 0, E); }
    if (vb) { svg.push('<path d="' + path(vb, 0, E) + '" class="pc-line pc-line-budget"/>'); dots(vb, 'pc-dot-budget', 0, E); }
    if (va) {
      if (last >= 0) { svg.push('<path d="' + path(va, 0, Math.min(last, E)) + '" class="pc-line pc-line-actual"/>'); dots(va, 'pc-dot-actual', 0, Math.min(last, E)); }
      if (last < E) {
        svg.push('<path d="' + path(va, Math.max(last, 0), E) + '" class="pc-line pc-line-otb"/>');
        dots(va, 'pc-dot-otb', last + 1, E);
      }
    }
    for (m = 0; m < N; m++) svg.push('<rect x="' + (pad.l + cw * m) + '" y="' + pad.t + '" width="' + cw + '" height="' + ih + '" class="pc-hit" data-m="' + m + '"/>');
    svg.push('</svg>');
    chartEl.querySelectorAll('svg').forEach(function (s) { s.remove(); });
    chartEl.insertAdjacentHTML('afterbegin', svg.join(''));

    chartEl.querySelectorAll('.pc-hit').forEach(function (r) {
      r.addEventListener('mouseenter', function () {
        var m = +r.dataset.m;
        chartEl.querySelectorAll('.pc-hit').forEach(function (o) { o.classList.toggle('is-hover', o === r); });
        var rows = [];
        if (vb) rows.push(['pc-sw-budget', LABEL, vb[m]]);
        if (va) rows.push([m <= last ? 'pc-sw-actual' : 'pc-sw-otb', m <= last ? (m === last && !isDay ? 'Actual + on the books' : 'Actual') : 'On the books', va[m]]);
        if (vl) rows.push(['pc-sw-ly', isDay ? 'Last year, same weekday' : 'Last year', vl[m]]);
        var html = '<strong>' + esc(name(m)) + ' · ' + esc(M.title) + '</strong>';
        if (!isDay) html += '<em class="pc-tip-hint">Click to see the days</em>';
        rows.forEach(function (row) { html += '<div><i class="pc-sw ' + row[0] + '"></i>' + esc(row[1]) + '<b>' + esc(fmt(row[2], metric)) + '</b></div>'; });
        if (vab && vb) html += '<div class="pc-tip-var">vs ' + esc(NOUN) + (part ? ' (' + part + ' with one)' : '') + '<b class="' + tone(pct(vab[m], vb[m], metric)) + '">' + esc(fmtPct(pct(vab[m], vb[m], metric), metric)) + '</b></div>';
        if (va && vl) html += '<div class="pc-tip-var">vs last year<b class="' + tone(pct(va[m], vl[m], metric)) + '">' + esc(fmtPct(pct(va[m], vl[m], metric), metric)) + '</b></div>';
        tip.innerHTML = html; tip.hidden = false;
        var left = x(m) + 14;
        if (left + 230 > W) left = x(m) - 244;
        tip.style.left = Math.max(left, 0) + 'px'; tip.style.top = '16px';
      });
    });
    if (!isDay) chartEl.querySelectorAll('.pc-hit').forEach(function (r) {
      r.classList.add('is-link');
      r.addEventListener('click', function () { state.view = 'day'; state.month = +r.dataset.m; tip.hidden = true; renderChart(selected()); });
    });
    chartEl.onmouseleave = function () {
      tip.hidden = true;
      chartEl.querySelectorAll('.pc-hit').forEach(function (o) { o.classList.remove('is-hover'); });
    };

    // numbers under the chart
    var tbl = root.querySelector('.pc-month-table');
    var head = '<tr><th>' + esc(M.title) + '</th>' + labels.map(function (n) { return '<th>' + n + '</th>'; }).join('') + '<th>' + (isDay ? D.months[state.month] : 'Year') + '</th></tr>';
    function row(name, vals, ms, cls) {
      if (!vals) return '';
      return '<tr class="' + (cls || '') + '"><td>' + esc(name) + '</td>' + vals.map(function (v) { return '<td>' + esc(fmt(v, metric)) + '</td>'; }).join('') + '<td><strong>' + esc(fmt(value(year(ms), metric), metric)) + '</strong></td></tr>';
    }
    function varRow(name, a1, b1, ma, mb) {
      if (!a1 || !b1) return '';
      var cells = a1.map(function (v, k) { var d = pct(v, b1[k], metric); return '<td class="' + tone(d) + '">' + esc(fmtPct(d, metric)) + '</td>'; }).join('');
      var dy = pct(value(year(ma), metric), value(year(mb), metric), metric);
      return '<tr class="fc-sub"><td>' + esc(name) + '</td>' + cells + '<td class="' + tone(dy) + '">' + esc(fmtPct(dy, metric)) + '</td></tr>';
    }
    tbl.innerHTML = '<table class="pl-table"><thead>' + head + '</thead><tbody>' +
      row(LABEL, vb, b) + row('Actual + on the books', va, a) + varRow('vs ' + NOUN + (part ? ' (' + part + ' with one)' : ''), vab, vb, ab, b) +
      row(isDay ? 'Last year (same weekday)' : 'Last year', vl, l) + varRow('vs last year', va, vl, a, l) + '</tbody></table>';
    tbl.hidden = !state.table;
  }

  function syncNav() {
    root.querySelectorAll('.pc-view button').forEach(function (b) { b.classList.toggle('is-active', b.dataset.view === state.view); });
    var nav = root.querySelector('.pc-month-nav');
    nav.hidden = state.view !== 'day';
    nav.querySelector('.pc-month-label').textContent = D.months[state.month] + ' ' + D.year;
    nav.querySelector('[data-step="-1"]').disabled = state.month === 0;
    nav.querySelector('[data-step="1"]').disabled = state.month === 11;
  }

  function render() {
    var list = selected();
    renderCards(list);
    renderTable(list);
    renderChart(list);
  }

  // ------------------------------------------------------------------ events
  root.querySelectorAll('.pc-card').forEach(function (card) {
    card.addEventListener('click', function () { state.metric = card.dataset.metric; render(); });
  });
  root.querySelectorAll('.pc-table tbody tr').forEach(function (tr) {
    function toggle() {
      var id = +tr.dataset.id;
      if (state.picked.has(id)) state.picked.delete(id); else state.picked.add(id);
      if (state.picked.size === props.length) state.picked.clear();
      render();
    }
    tr.addEventListener('click', toggle);
    tr.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } });
  });
  root.querySelector('.pc-clear').addEventListener('click', function () { state.picked.clear(); render(); });
  root.querySelector('.pc-toggle-table').addEventListener('click', function (e) {
    state.table = !state.table;
    e.currentTarget.querySelector('span').textContent = state.table ? 'Hide numbers' : 'Show numbers';
    root.querySelector('.pc-month-table').hidden = !state.table;
  });
  root.querySelectorAll('.pc-view button').forEach(function (b) {
    b.addEventListener('click', function () { state.view = b.dataset.view; renderChart(selected()); });
  });
  root.querySelectorAll('.pc-month-nav [data-step]').forEach(function (b) {
    b.addEventListener('click', function () { state.month = Math.min(11, Math.max(0, state.month + +b.dataset.step)); renderChart(selected()); });
  });
  var timer;
  window.addEventListener('resize', function () { clearTimeout(timer); timer = setTimeout(function () { renderChart(selected()); }, 150); });
  render();
})();
