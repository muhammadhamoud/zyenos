import { Component, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { DjangoField, FormField, FormValues, formValues } from '../../shared/django-field';
import { PropertyAdminApi, SetupPage } from './admin.api';
import { FilePick } from '../../shared/file-pick';

/** Load properties from Excel (templates/properties/property_setup.html), site owner only: 1. generate the locked
 *  setup workbook for existing and new properties; 2. check or load the filled workbook (all or nothing). */
@Component({
  selector: 'app-property-setup',
  imports: [RouterLink, FilePick, DjangoField],
  template: `
    @let d = data();
    <div class="mx-auto max-w-5xl space-y-4">
      @if (refused()) { <div class="dm-note"><i class="fas fa-lock"></i> {{ refused() }}</div> }
      @if (d) {
        @if (d.failure) { <p class="rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950 dark:text-rose-200"><i class="fas fa-circle-exclamation"></i> {{ d.failure }}</p> }
        @if (d.report; as r) {
          <div class="card"><div class="card-body">
            @if (r.errors.length) {
              <h2 class="font-semibold text-rose-700 dark:text-rose-300"><i class="fas fa-circle-xmark"></i> {{ r.error_count }} problem{{ r.error_count === 1 ? '' : 's' }}: nothing was saved</h2>
              <p class="mt-1 text-sm text-slate-500">Correct them in the workbook and load it again.</p>
              <ul class="setup-errors mt-3">@for (e of r.errors; track $index) { <li>{{ e }}</li> }</ul>
              @if (r.error_count > 150) { <p class="mt-2 text-xs text-slate-500">… and {{ r.error_count - 150 }} more.</p> }
            } @else {
              @if (d.checked) { <h2 class="font-semibold text-emerald-700 dark:text-emerald-300"><i class="fas fa-circle-check"></i> The file is correct. Nothing saved yet: this is what loading it would do.</h2> }
              @else { <h2 class="font-semibold text-emerald-700 dark:text-emerald-300"><i class="fas fa-circle-check"></i> Loaded: {{ r.created }} created, {{ r.updated }} updated, {{ r.unchanged }} unchanged.</h2> }
              <ul class="setup-lines mt-3">@for (l of r.lines; track $index) { <li>{{ l }}</li> }</ul>
            }
          </div></div>
        }

        <form class="card" (submit)="generate($event)">
          <div class="card-body">
            <h2 class="font-semibold"><span class="setup-step">1</span> Generate the template</h2>
            <p class="mt-1 text-sm text-slate-500">A locked workbook: only the input cells can be typed in. Required columns are amber (marked *), and every header has a note. Existing properties come with what is stored; new properties come pre-filled with the standards they would get.</p>
            @if (d.gen.errors.length) { <p class="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{{ d.gen.errors.join(' ') }}</p> }
            @if (genError()) { <p class="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{{ genError() }}</p> }
            <div class="mapping-form cols-3 mt-4">
              @if (gf('properties'); as f) { <div class="sm:col-span-2"><app-django-field [field]="f" [value]="gen()[f.name]" (changed)="setGen(f, $event)" /></div> }
              @if (gf('new_count'); as f) { <div><app-django-field [field]="f" [value]="gen()[f.name]" (changed)="setGen(f, $event)" /></div> }
            </div>
            @if (+gen()['new_count'] > 0) {
              <div class="mt-4 space-y-4">
                @if (gf('organization'); as f) { <div class="max-w-xl"><app-django-field [field]="f" [value]="gen()[f.name]" (changed)="setGen(f, $event)" /></div> }
                <div>
                  <p class="mb-1 text-sm font-medium">Standards for new properties <span class="font-normal text-slate-500">(also for existing properties that have none in a domain)</span></p>
                  <div class="pl-map-sources">
                    @for (m of d.mapping_sources; track m.key) {
                      <label class="pl-map-source" [class.is-on]="gen()['mapping_source'] === m.key">
                        <input type="radio" name="mapping_source" [checked]="gen()['mapping_source'] === m.key" (change)="setGen(gf('mapping_source')!, m.key)">
                        <span><span class="block text-sm font-medium">{{ m.label }}</span><span class="block text-xs text-slate-500">{{ m.hint }}</span></span>
                      </label>
                    }
                  </div>
                </div>
                @if (gen()['mapping_source'] === 'property' && gf('mapping_from'); as f) { <div class="max-w-xl"><app-django-field [field]="f" [value]="gen()[f.name]" (changed)="setGen(f, $event)" /></div> }
              </div>
            }
            @if (gf('domains'); as f) {
              <div class="mt-4"><app-django-field [field]="f" [value]="gen()[f.name]" (changed)="setGen(f, $event)" />
                <p class="mt-1 text-xs text-slate-500">Rate codes run to thousands per property and come from the PMS with their market and origin: tick them only to change those links.</p></div>
            }
          </div>
          <div class="flex justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
            <button type="submit" class="btn btn-primary" [disabled]="busy()"><i class="fas fa-file-arrow-down text-xs"></i> Download template</button>
          </div>
        </form>

        <form class="card" #up (submit)="$event.preventDefault()">
          <div class="card-body">
            <h2 class="font-semibold"><span class="setup-step">2</span> Load the filled template</h2>
            <p class="mt-1 text-sm text-slate-500">All or nothing: any problem and nothing is saved. An empty cell keeps what is stored, and nothing is deleted. <em>Check</em> shows what loading would do without saving.</p>
            <div class="mt-4 max-w-xl">
              <input type="file" name="file" accept=".xlsx" class="field w-full" aria-label="Filled template (.xlsx)">
              @for (e of uf('file')?.errors; track e) { <p class="mt-1 text-xs text-rose-600">{{ e }}</p> }
            </div>
            @if (uf('fill_gaps'); as f) {
              <label class="mt-3 flex items-start gap-2 text-sm"><input type="checkbox" name="fill_gaps" [checked]="fillGaps()" (change)="fillGaps.set($any($event.target).checked)">
                <span><span class="font-medium">{{ f.label }}</span><span class="block text-xs text-slate-500">{{ f.help }}</span></span></label>
            }
          </div>
          <div class="flex items-center justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
            @if (confirmLoad()) {
              <span class="mr-auto text-sm">Create and update the properties in this file, with their standards and mappings?</span>
              <button type="button" class="btn btn-primary" [disabled]="busy()" (click)="send(up, 'load')">Load</button>
              <button type="button" class="btn btn-ghost" (click)="confirmLoad.set(false)">No</button>
            } @else {
              <a routerLink="/properties/new" [queryParams]="{ add: 'excel' }" class="btn btn-secondary">Back</a>
              <button type="button" class="btn btn-secondary" [disabled]="busy()" (click)="send(up, 'check')"><i class="fas fa-magnifying-glass text-xs"></i> Check</button>
              <button type="button" class="btn btn-primary" [disabled]="busy()" (click)="confirmLoad.set(true)"><i class="fas fa-upload text-xs"></i> Load</button>
            }
          </div>
        </form>
      }
    </div>`,
})
export class PropertySetupPage {
  private api = inject(PropertyAdminApi);
  readonly data = signal<SetupPage | null>(null);
  readonly gen = signal<FormValues>({});
  readonly fillGaps = signal(true);
  readonly busy = signal(false);
  readonly confirmLoad = signal(false);
  readonly genError = signal('');
  readonly refused = signal('');

  constructor() {
    this.api.setup().subscribe({
      next: d => this.show(d, true),
      error: (e: HttpErrorResponse) => this.refused.set(e.error?.detail ?? 'Only the site owner loads properties from the setup workbook.'),
    });
  }

  private show(d: SetupPage, fresh = false) {
    this.data.set(d);
    if (fresh) { this.gen.set(formValues(d.gen)); this.fillGaps.set(!!formValues(d.upload)['fill_gaps']); }
  }

  gf(name: string) { return this.data()?.gen.fields.find(f => f.name === name); }
  uf(name: string) { return this.data()?.upload.fields.find(f => f.name === name); }
  setGen(f: FormField, v: string | boolean | string[]) { this.gen.update(x => ({ ...x, [f.name]: v })); }

  generate(e: Event) {
    e.preventDefault();
    this.busy.set(true);
    this.genError.set('');
    this.api.generate(this.gen()).subscribe({
      next: res => {
        this.busy.set(false);
        const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? 'property_setup.xlsx';
        const a = document.createElement('a');
        a.href = URL.createObjectURL(res.body!);
        a.download = name;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      },
      error: async (err: HttpErrorResponse) => {
        this.busy.set(false);
        try {
          const body = JSON.parse(await (err.error as Blob).text());
          if (body.gen) { const keep = this.gen(); this.show(body); this.gen.set(keep); }
          else this.genError.set(body.detail ?? 'The template could not be built.');
        } catch { this.genError.set('The template could not be built.'); }
      },
    });
  }

  send(form: HTMLFormElement, action: 'check' | 'load') {
    const fd = new FormData();
    const file = (form.querySelector('input[type=file]') as HTMLInputElement).files?.[0];
    if (file) fd.append('file', file);
    if (this.fillGaps()) fd.append('fill_gaps', 'on');
    fd.append('action', action);
    this.busy.set(true);
    this.confirmLoad.set(false);
    this.api.load(fd).subscribe({
      next: d => { this.busy.set(false); this.show(d); },
      error: (err: HttpErrorResponse) => { this.busy.set(false); if (err.error?.upload) this.show(err.error); else this.refused.set(err.error?.detail ?? 'Not loaded.'); },
    });
  }
}
