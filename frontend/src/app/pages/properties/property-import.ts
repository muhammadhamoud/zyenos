import { Component, computed, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { GoLink } from '../../shared/go-link';
import { FilePick } from '../../shared/file-pick';
import { ImportPage, ImportResult, PropertyAdminApi } from './admin.api';

/** Import properties from Excel (apps/api/app/property_import.py), site owner only: 1. download the template of an
 *  organization (detail columns + one column per attribute of that organization); 2. check or load the filled file
 *  (.xlsx, or .csv with the same headers), all or nothing. Replaces the old import_properties command. */
@Component({
  selector: 'app-property-import',
  imports: [RouterLink, FilePick, GoLink],
  template: `
    @let d = data();
    <div class="mx-auto max-w-5xl space-y-4">
      @if (refused()) { <div class="dm-note"><i class="fas fa-lock"></i> {{ refused() }}</div> }
      @if (d) {
        @if (result(); as res) {
          @if (res.failure) { <p class="rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950 dark:text-rose-200"><i class="fas fa-circle-exclamation"></i> {{ res.failure }}</p> }
          @if (res.report; as r) {
            <div class="card"><div class="card-body">
              @if (r.errors.length) {
                <h2 class="font-semibold text-rose-700 dark:text-rose-300"><i class="fas fa-circle-xmark"></i> {{ r.error_count }} problem{{ r.error_count === 1 ? '' : 's' }}: nothing was saved</h2>
                <p class="mt-1 text-sm text-slate-500">Correct them in the file and load it again.</p>
                <ul class="setup-errors mt-3">@for (e of r.errors; track $index) { <li>{{ e }}</li> }</ul>
                @if (r.error_count > 150) { <p class="mt-2 text-xs text-slate-500">… and {{ r.error_count - 150 }} more.</p> }
              } @else {
                @if (res.checked) { <h2 class="font-semibold text-emerald-700 dark:text-emerald-300"><i class="fas fa-circle-check"></i> The file is correct. Nothing saved yet: loading it would create {{ r.created }}, update {{ r.updated }}, leave {{ r.unchanged }} unchanged.</h2> }
                @else { <h2 class="font-semibold text-emerald-700 dark:text-emerald-300"><i class="fas fa-circle-check"></i> Imported: {{ r.created }} created, {{ r.updated }} updated, {{ r.unchanged }} unchanged.</h2> }
                <ul class="setup-lines mt-3">@for (l of r.lines; track $index) { <li>{{ l }}</li> }</ul>
              }
            </div></div>
          }
        }

        <div class="card">
          <div class="card-body">
            <h2 class="font-semibold"><span class="setup-step">1</span> Download the organization's template</h2>
            <p class="mt-1 text-sm text-slate-500">One row per property. After the property details (resort code, name, code, cluster, type, city, country, currency, time zone, rooms, active) comes one column per active attribute of the organization, so each organization's template has its own attribute columns. Add or change attributes on <a class="link" [appGo]="d.links.attributes">Attributes</a> first.</p>
            <div class="mt-4 grid gap-4 sm:grid-cols-3">
              <label class="block sm:col-span-2"><span class="mb-1 block text-sm font-medium">Organization</span>
                <select class="field w-full" [value]="org()" (change)="org.set(+$any($event.target).value)" aria-label="Organization">
                  <option value="0">Choose…</option>
                  @for (o of d.organizations; track o.id) { <option [value]="o.id">{{ o.name }} ({{ o.code }})</option> }
                </select>
              </label>
              <label class="flex items-end gap-2 pb-2 text-sm"><input type="checkbox" [checked]="existing()" (change)="existing.set($any($event.target).checked)">
                Include its properties ({{ chosen()?.properties ?? 0 }})</label>
            </div>
            @if (chosen(); as o) {
              <p class="mt-2 text-xs text-slate-500">{{ o.attributes }} attribute column{{ o.attributes === 1 ? '' : 's' }}. Existing properties come with what is stored, so the same file updates them.</p>
            }
            @if (genError()) { <p class="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{{ genError() }}</p> }
          </div>
          <div class="flex justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
            <button type="button" class="btn btn-primary" [disabled]="busy() || !org()" (click)="download()"><i class="fas fa-file-arrow-down text-xs"></i> Download template</button>
          </div>
        </div>

        <form class="card" #up (submit)="$event.preventDefault()">
          <div class="card-body">
            <h2 class="font-semibold"><span class="setup-step">2</span> Load the filled template</h2>
            <p class="mt-1 text-sm text-slate-500">A row matches a property by its code: properties of the organization are updated, a new or empty code creates a property. Several properties may share a resort code. For a new property, empty cells take the PMS values when the loader already knows the resort. An empty cell keeps what is stored, nothing is deleted, and any problem means nothing is saved. <em>Check</em> shows what loading would do. A .csv with the template's headers works too (choose its organization above).</p>
            <div class="mt-4 max-w-xl">
              <input type="file" name="file" accept=".xlsx,.csv" class="field w-full" aria-label="Filled template (.xlsx or .csv)">
            </div>
            <label class="mt-3 flex items-start gap-2 text-sm"><input type="checkbox" [checked]="mappings()" (change)="mappings.set($any($event.target).checked)">
              <span><span class="font-medium">Set up mappings for new properties</span><span class="block text-xs text-slate-500">The organization's standard hierarchy, and their codes mapped the way the other properties map them (as on New property). Codes are synced from the database either way.</span></span></label>
          </div>
          <div class="flex items-center justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
            @if (confirmLoad()) {
              <span class="mr-auto text-sm">Create and update the properties in this file?</span>
              <button type="button" class="btn btn-primary" [disabled]="busy()" (click)="send(up, 'load')">Import</button>
              <button type="button" class="btn btn-ghost" (click)="confirmLoad.set(false)">No</button>
            } @else {
              <a routerLink="/properties/new" [queryParams]="{ add: 'excel' }" class="btn btn-secondary">Back</a>
              <button type="button" class="btn btn-secondary" [disabled]="busy()" (click)="send(up, 'check')"><i class="fas fa-magnifying-glass text-xs"></i> Check</button>
              <button type="button" class="btn btn-primary" [disabled]="busy()" (click)="confirmLoad.set(true)"><i class="fas fa-upload text-xs"></i> Import</button>
            }
          </div>
        </form>
      }
    </div>`,
})
export class PropertyImportPage {
  private api = inject(PropertyAdminApi);
  readonly data = signal<ImportPage | null>(null);
  readonly result = signal<ImportResult | null>(null);
  readonly org = signal(0);
  readonly existing = signal(true);
  readonly mappings = signal(true);
  readonly busy = signal(false);
  readonly confirmLoad = signal(false);
  readonly genError = signal('');
  readonly refused = signal('');
  readonly chosen = computed(() => this.data()?.organizations.find(o => o.id === this.org()) ?? null);

  constructor() {
    this.api.importPage().subscribe({
      next: d => { this.data.set(d); if (d.organizations.length === 1) this.org.set(d.organizations[0].id); },
      error: (e: HttpErrorResponse) => this.refused.set(e.error?.detail ?? 'Only the site owner imports properties.'),
    });
  }

  download() {
    this.busy.set(true);
    this.genError.set('');
    this.api.importTemplate(this.org(), this.existing()).subscribe({
      next: res => {
        this.busy.set(false);
        const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? 'property_import.xlsx';
        const a = document.createElement('a');
        a.href = URL.createObjectURL(res.body!);
        a.download = name;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      },
      error: async (err: HttpErrorResponse) => {
        this.busy.set(false);
        try { this.genError.set(JSON.parse(await (err.error as Blob).text()).detail ?? 'The template could not be built.'); }
        catch { this.genError.set('The template could not be built.'); }
      },
    });
  }

  send(form: HTMLFormElement, action: 'check' | 'load') {
    const fd = new FormData();
    const file = (form.querySelector('input[type=file]') as HTMLInputElement).files?.[0];
    if (file) fd.append('file', file);
    if (this.org()) fd.append('organization', String(this.org()));
    if (this.mappings()) fd.append('mappings', 'on');
    fd.append('action', action);
    this.busy.set(true);
    this.confirmLoad.set(false);
    this.api.importFile(fd).subscribe({
      next: r => { this.busy.set(false); this.result.set(r); },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.status === 400 && err.error && 'failure' in err.error) this.result.set({ report: null, checked: false, ...err.error });
        else this.refused.set(err.error?.detail ?? 'Not imported.');
      },
    });
  }
}
