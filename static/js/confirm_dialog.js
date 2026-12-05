/*
 * In-page confirmation dialog: use this instead of the browser's confirm() pop-up, anywhere on the site.
 *
 * Declarative (no script needed):
 *   <form data-confirm="Delete this version?" data-confirm-title="Delete version"
 *         data-confirm-ok="Delete" data-confirm-tone="danger"> ... </form>
 *   <button type="submit" name="action" value="lock" data-confirm="Lock this version?">Lock</button>
 *   <a href="..." data-confirm="Leave this page?">...</a>
 *   htmx: hx-confirm="..." also opens this dialog.
 * The attributes on the clicked submit button win over those on its form.
 * Tones: danger (red, for deleting), warning (amber), info (default).
 *
 * From script: askConfirm({ title, message, ok, cancel, tone }).then(function (yes) { ... });
 */
(function () {
    'use strict';

    var dlg = null, settle = null;
    var ICON = { danger: 'fa-exclamation-triangle', warning: 'fa-exclamation-circle', info: 'fa-question-circle' };

    function build() {
        dlg = document.createElement('dialog');
        dlg.className = 'cf-dialog';
        dlg.setAttribute('aria-labelledby', 'cf-title');
        dlg.setAttribute('aria-describedby', 'cf-msg');
        dlg.innerHTML =
            '<form method="dialog" class="cf-box">' +
            '  <div class="cf-head"><span class="cf-icon"><i class="fas" aria-hidden="true"></i></span>' +
            '    <div><h2 id="cf-title" class="cf-title"></h2><p id="cf-msg" class="cf-msg"></p></div></div>' +
            '  <div class="cf-actions">' +
            '    <button type="submit" value="cancel" class="btn btn-secondary btn-sm cf-cancel"></button>' +
            '    <button type="submit" value="ok" class="btn btn-primary btn-sm cf-ok"></button>' +
            '  </div>' +
            '</form>';
        document.body.appendChild(dlg);
        dlg.addEventListener('close', function () {
            var done = settle;
            settle = null;
            if (done) done(dlg.returnValue === 'ok');
        });
        dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close('cancel'); });   // click outside
    }

    function askConfirm(opts) {
        opts = opts || {};
        if (!dlg) build();
        if (settle) { settle(false); settle = null; }
        var tone = ICON[opts.tone] ? opts.tone : 'info';
        dlg.dataset.tone = tone;
        dlg.querySelector('.cf-icon i').className = 'fas ' + ICON[tone];
        dlg.querySelector('.cf-title').textContent = opts.title || 'Please confirm';
        dlg.querySelector('.cf-msg').textContent = opts.message || 'Are you sure?';
        var ok = dlg.querySelector('.cf-ok');
        ok.textContent = opts.ok || 'OK';
        ok.className = 'btn btn-sm cf-ok ' + (tone === 'danger' ? 'btn-danger' : 'btn-primary');
        dlg.querySelector('.cf-cancel').textContent = opts.cancel || 'Cancel';
        dlg.returnValue = '';
        return new Promise(function (resolve) {
            settle = resolve;
            if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', '');
            (tone === 'danger' ? dlg.querySelector('.cf-cancel') : ok).focus();
        });
    }
    window.askConfirm = askConfirm;

    function optsOf() {
        var o = {};
        for (var i = 0; i < arguments.length; i++) {
            var el = arguments[i];
            if (!el || !el.getAttribute) continue;
            [['message', 'data-confirm'], ['title', 'data-confirm-title'], ['ok', 'data-confirm-ok'],
             ['cancel', 'data-confirm-cancel'], ['tone', 'data-confirm-tone']].forEach(function (pair) {
                if (o[pair[0]] === undefined && el.hasAttribute(pair[1])) o[pair[0]] = el.getAttribute(pair[1]);
            });
        }
        return o;
    }

    // forms (and their submit buttons) with data-confirm
    document.addEventListener('submit', function (e) {
        var form = e.target, btn = e.submitter || null;
        if (!(form instanceof HTMLFormElement)) return;
        var asks = (btn && btn.hasAttribute('data-confirm')) || form.hasAttribute('data-confirm');
        if (!asks) return;
        if (form.__confirmed) { form.__confirmed = false; return; }
        e.preventDefault();
        e.stopImmediatePropagation();
        askConfirm(optsOf(btn, form)).then(function (yes) {
            if (!yes) return;
            // The form may have been replaced while the dialog was open (htmx polling swaps the
            // part of the page it sits in): submit its replacement, found by id.
            if (!form.isConnected && form.id) {
                var fresh = document.getElementById(form.id);
                if (fresh) {
                    form = fresh;
                    btn = btn && btn.name ? form.querySelector('[name="' + btn.name + '"]') : form.querySelector('[type="submit"], button:not([type])');
                }
            }
            if (!form.isConnected) return;
            form.__confirmed = true;
            if (typeof form.requestSubmit === 'function') {
                form.requestSubmit(btn && btn.form === form ? btn : undefined);
            } else {
                if (btn && btn.name) {
                    var h = document.createElement('input');
                    h.type = 'hidden'; h.name = btn.name; h.value = btn.value;
                    form.appendChild(h);
                }
                form.submit();
            }
        });
    }, true);

    // links with data-confirm
    document.addEventListener('click', function (e) {
        var a = e.target.closest && e.target.closest('a[data-confirm]');
        if (!a || e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey) return;
        e.preventDefault();
        askConfirm(optsOf(a)).then(function (yes) { if (yes) window.location.href = a.href; });
    }, true);

    // htmx hx-confirm
    document.addEventListener('htmx:confirm', function (e) {
        var q = e.detail && e.detail.question;
        if (!q) return;
        e.preventDefault();
        askConfirm(Object.assign(optsOf(e.detail.elt), { message: q }))
            .then(function (yes) { if (yes) e.detail.issueRequest(true); });
    });
})();
