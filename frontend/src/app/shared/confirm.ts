/** The themed confirm dialog of the Django pages (static/js/confirm_dialog.js, the same cf-* classes):
 *  askConfirm({ title, message, ok, tone }) resolves true when confirmed. One <dialog> for the whole app. */
export interface ConfirmOptions { title?: string; message?: string; ok?: string; cancel?: string; tone?: 'danger' | 'warning' | 'info'; }

const ICON = { danger: 'fa-exclamation-triangle', warning: 'fa-exclamation-circle', info: 'fa-question-circle' };
let dlg: HTMLDialogElement | null = null;
let settle: ((yes: boolean) => void) | null = null;

function build(): HTMLDialogElement {
  const d = document.createElement('dialog');
  d.className = 'cf-dialog';
  d.setAttribute('aria-labelledby', 'cf-title');
  d.setAttribute('aria-describedby', 'cf-msg');
  d.innerHTML =
    '<form method="dialog" class="cf-box">' +
    '  <div class="cf-head"><span class="cf-icon"><i class="fas" aria-hidden="true"></i></span>' +
    '    <div><h2 id="cf-title" class="cf-title"></h2><p id="cf-msg" class="cf-msg"></p></div></div>' +
    '  <div class="cf-actions">' +
    '    <button type="submit" value="cancel" class="btn btn-secondary btn-sm cf-cancel"></button>' +
    '    <button type="submit" value="ok" class="btn btn-primary btn-sm cf-ok"></button>' +
    '  </div>' +
    '</form>';
  document.body.appendChild(d);
  d.addEventListener('close', () => { const done = settle; settle = null; done?.(d.returnValue === 'ok'); });
  d.addEventListener('click', e => { if (e.target === d) d.close('cancel'); });
  return d;
}

export function askConfirm(opts: ConfirmOptions = {}): Promise<boolean> {
  const d = dlg ??= build();
  if (settle) { settle(false); settle = null; }
  const tone = opts.tone && ICON[opts.tone] ? opts.tone : 'info';
  d.dataset['tone'] = tone;
  d.querySelector('.cf-icon i')!.className = 'fas ' + ICON[tone];
  d.querySelector('.cf-title')!.textContent = opts.title || 'Please confirm';
  d.querySelector('.cf-msg')!.textContent = opts.message || 'Are you sure?';
  const ok = d.querySelector<HTMLButtonElement>('.cf-ok')!;
  ok.textContent = opts.ok || 'OK';
  ok.className = 'btn btn-sm cf-ok ' + (tone === 'danger' ? 'btn-danger' : 'btn-primary');
  d.querySelector('.cf-cancel')!.textContent = opts.cancel || 'Cancel';
  d.returnValue = '';
  return new Promise(resolve => {
    settle = resolve;
    d.showModal();
    (tone === 'danger' ? d.querySelector<HTMLButtonElement>('.cf-cancel')! : ok).focus();
  });
}
