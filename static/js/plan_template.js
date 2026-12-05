/*
 * Budget / Forecast: "Download template" builds the file in the background.
 * A click on a form.js-tpl (submit) or a.js-tpl asks the server to start the job; the progress card in the
 * corner (job_toasts.js) follows it and downloads the file when it is ready, also after moving to another page.
 */
(function () {
  'use strict';
  if (window.__planTemplate) return;
  window.__planTemplate = true;

  function busy(trigger, on) {
    if (!trigger) return;
    trigger.classList.toggle('is-busy', on);
    if (on) trigger.setAttribute('aria-disabled', 'true'); else trigger.removeAttribute('aria-disabled');
    if (trigger.tagName === 'BUTTON') trigger.disabled = on;
  }

  function start(url, trigger) {
    busy(trigger, true);
    fetch(url, { headers: { 'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest' }, credentials: 'same-origin' })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (!res.ok || res.d.error) { window.JobToasts && JobToasts.error(res.d.error || 'The template could not be started.', 'Template'); return; }
        if (window.JobToasts) JobToasts.watch(res.d.job, { download: true });
        else location.href = res.d.file_url;
      })
      .catch(function () { window.JobToasts && JobToasts.error('The template could not be started. Try again.', 'Template'); })
      .then(function () { setTimeout(function () { busy(trigger, false); }, 1500); });
  }

  document.addEventListener('submit', function (e) {
    var f = e.target;
    if (!(f instanceof HTMLFormElement) || !f.classList.contains('js-tpl')) return;
    e.preventDefault();
    var q = new URLSearchParams(new FormData(f)).toString();
    start(f.action + (f.action.indexOf('?') < 0 ? '?' : '&') + q, f.querySelector('[type=submit]'));
  });

  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a.js-tpl');
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    if (a.getAttribute('aria-disabled') === 'true') return;
    start(a.href, a);
  });
})();
