import { Directive, ElementRef, OnDestroy, OnInit, inject } from '@angular/core';

/** Every file input becomes a "Choose file" button, as on the Django pages (static/js/file_inputs.js, the same
 *  `btn btn-secondary btn-sm dm-file` classes): no browser "No file chosen" text; after a pick the button shows the
 *  file name (or "3 files") in green. Import it in a component and its plain `<input type="file">` get it.
 *
 *  Skipped: inputs with class "hidden" or the attribute data-file-plain (they have their own trigger), and inputs
 *  already inside a `label.dm-file` (their page renders the button itself). Button text: data-file-label. */
@Directive({ selector: 'input[type=file]:not(.hidden):not([data-file-plain])' })
export class FilePick implements OnInit, OnDestroy {
  private input = inject<ElementRef<HTMLInputElement>>(ElementRef).nativeElement;
  private label: HTMLLabelElement | null = null;
  private onReset = () => setTimeout(() => this.render());
  private form: HTMLFormElement | null = null;

  ngOnInit() {
    const input = this.input;
    if (input.closest('label.dm-file')) return;
    const label = this.label = document.createElement('label');
    label.className = 'btn btn-secondary btn-sm dm-file';
    input.parentNode!.insertBefore(label, input);
    label.appendChild(input);
    const icon = document.createElement('i');
    icon.setAttribute('aria-hidden', 'true');
    const name = document.createElement('span');
    name.setAttribute('data-file-name', '');
    label.append(icon, name);
    input.classList.add('dm-file-input');
    input.addEventListener('change', () => this.render());
    this.form = input.form;
    this.form?.addEventListener('reset', this.onReset);
    this.render();
  }

  ngOnDestroy() {
    this.form?.removeEventListener('reset', this.onReset);
    this.label?.remove();   // Angular removes the input it knows; the label around it is ours
  }

  private render() {
    const label = this.label, input = this.input;
    if (!label) return;
    const files = Array.from(input.files ?? []);
    const text = input.getAttribute('data-file-label') || (input.multiple ? 'Choose files' : 'Choose file');
    label.querySelector('[data-file-name]')!.textContent = files.length > 1 ? `${files.length} files` : files[0]?.name ?? text;
    label.querySelector('i')!.className = 'fas text-xs ' + (files.length ? 'fa-file-alt' : 'fa-folder-open');
    label.classList.toggle('is-picked', files.length > 0);
    const accept = (input.getAttribute('accept') ?? '').split(',').map(s => s.trim()).filter(s => s.startsWith('.'));
    label.title = files.length ? files.map(f => f.name).join(', ') + ' · click to choose another'
      : `Choose ${input.multiple ? 'files' : 'a file'}${accept.length ? ` (${accept.join(', ')})` : ''}`;
  }
}
