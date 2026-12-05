/*
 * Every <input type="file"> on the site becomes a "Choose file" button (no browser "No file chosen" text).
 * After a pick the button shows the file name (or "3 files"), in green. Applies to inputs in templates,
 * Django form widgets (FileInput, ClearableFileInput) and inputs added later (htmx, Alpine).
 *
 * Skipped: inputs with class "hidden" or the attribute data-file-plain (they have their own trigger).
 * Already wrapped: <label class="btn ... dm-file"><input type="file" class="dm-file-input"> <i> <span data-file-name>.
 * Button text: data-file-label on the input (default "Choose file").
 */
(function () {
    'use strict';

    function labelText(input) {
        return input.getAttribute('data-file-label') || (input.multiple ? 'Choose files' : 'Choose file');
    }

    function hint(input) {
        var accept = (input.getAttribute('accept') || '').split(',').map(function (s) { return s.trim(); })
            .filter(function (s) { return s.charAt(0) === '.'; });
        return 'Choose ' + (input.multiple ? 'files' : 'a file') + (accept.length ? ' (' + accept.join(', ') + ')' : '');
    }

    function render(input) {
        var label = input.closest('label.dm-file');
        if (!label) return;
        var name = label.querySelector('[data-file-name]'), icon = label.querySelector('i');
        var files = input.files ? Array.prototype.slice.call(input.files) : [];
        if (name) name.textContent = files.length > 1 ? files.length + ' files' : (files[0] ? files[0].name : labelText(input));
        if (icon) icon.className = 'fas text-xs ' + (files.length ? 'fa-file-alt' : 'fa-folder-open');
        label.classList.toggle('is-picked', files.length > 0);
        label.title = files.length ? files.map(function (f) { return f.name; }).join(', ') + ' · click to choose another' : hint(input);
    }

    function enhance(input) {
        if (input.__filePick || input.classList.contains('hidden') || input.hasAttribute('data-file-plain')) return;
        input.__filePick = true;
        var label = input.closest('label.dm-file');
        if (!label) {
            label = document.createElement('label');
            label.className = 'btn btn-secondary btn-sm dm-file';
            input.parentNode.insertBefore(label, input);
            label.appendChild(input);
            var icon = document.createElement('i');
            icon.setAttribute('aria-hidden', 'true');
            var name = document.createElement('span');
            name.setAttribute('data-file-name', '');
            label.appendChild(icon);
            label.appendChild(name);
        }
        input.classList.add('dm-file-input');
        input.addEventListener('change', function () { render(input); });
        if (input.form) input.form.addEventListener('reset', function () { setTimeout(function () { render(input); }); });
        render(input);
    }

    function scan(root) {
        if (!root || !root.querySelectorAll) return;
        if (root.matches && root.matches('input[type="file"]')) enhance(root);
        root.querySelectorAll('input[type="file"]').forEach(enhance);
    }

    function start() {
        scan(document);
        new MutationObserver(function (records) {
            records.forEach(function (r) { r.addedNodes.forEach(scan); });
        }).observe(document.body, { childList: true, subtree: true });
    }

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
    else start();
})();
