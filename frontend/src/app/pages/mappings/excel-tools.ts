import { Component, Injectable, OnDestroy, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { ClickOutside } from '../../shared/click-outside';
import { FilePick } from '../../shared/file-pick';
import { ExcelExportChoice, ImportStatus, MappingsApi } from './mappings.api';

/** A mapping import running in the background (settings/mappings/partials/import_result.html): asks every 4 s until
 *  its result is there. Shared by the overview and the code lists; `finished` goes up when one ends, so the page
 *  reloads its figures. */
@Injectable({ providedIn: 'root' })
export class ImportWatch implements OnDestroy {
  private api = inject(MappingsApi);
  readonly importing = signal(false);
  readonly result = signal<ImportStatus['result']>(null);
  readonly notice = signal('');
  readonly finished = signal(0);
  private timer: ReturnType<typeof setInterval> | undefined;

  apply(s: ImportStatus) {
    if (s.result) this.result.set(s.result);
    this.importing.set(s.running.length > 0);
    clearInterval(this.timer);
    if (s.running.length) {
      this.timer = setInterval(() => this.api.importStatus().subscribe(n => {
        if (n.result) this.result.set(n.result);
        if (!n.running.length) { clearInterval(this.timer); this.importing.set(false); this.finished.update(v => v + 1); }
      }), 4000);
    }
  }

  /** Leaving the page: stop asking and forget the shown result (the next page that shows imports asks again). */
  stop() { clearInterval(this.timer); this.importing.set(false); this.result.set(null); this.notice.set(''); }

  /** Calls `reload` each time an import ends while the page is open (call in a constructor). */
  onFinished(reload: () => void) {
    let seen = this.finished();
    effect(() => { const n = this.finished(); if (n !== seen) { seen = n; untracked(reload); } });
  }
  ngOnDestroy() { this.stop(); }
}

/** The import's progress and result, above the page (the same xl-result box as the Django pages). */
@Component({
  selector: 'app-mapping-import-result',
  template: `
    @if (watch.notice()) { <div class="dm-note"><i class="fas fa-info-circle text-sky-500"></i> {{ watch.notice() }}</div> }
    @if (watch.importing()) { <div class="dm-note"><i class="fas fa-spinner fa-spin text-sky-500"></i> The import is running: the result shows here when it is done.</div> }
    @if (watch.result(); as r) {
      <div class="xl-result" [class.is-ok]="r.ok" [class.is-err]="!r.ok">
        <div class="xl-result-head">
          <i class="fas" [class.fa-check-circle]="r.ok" [class.fa-exclamation-triangle]="!r.ok"></i>
          <span>
            @if (!r.ok) { {{ r.file }} was not {{ r.check_only ? 'checked clean' : 'imported' }}: {{ r.error_count }} problem{{ r.error_count === 1 ? '' : 's' }} to fix. Nothing was saved. }
            @else if (r.check_only) { {{ r.file }} checked: {{ r.updated }} propert{{ r.updated === 1 ? 'y' : 'ies' }} would change, {{ r.unchanged }} unchanged. Nothing was saved; import it without <em>Only check</em> to save. }
            @else { {{ r.file }} imported: {{ r.updated }} propert{{ r.updated === 1 ? 'y' : 'ies' }} changed, {{ r.unchanged }} unchanged. }
          </span>
          <button type="button" class="xl-result-x" (click)="watch.result.set(null)" aria-label="Close"><i class="fas fa-times"></i></button>
        </div>
        @if (r.errors?.length) {
          <ol class="xl-result-list">@for (e of r.errors; track $index) { <li>{{ e }}</li> }</ol>
          @if (r.error_count > r.errors.length) { <p class="xl-result-more">… and {{ r.error_count }} in all; fix these first.</p> }
        } @else if (r.lines?.length) {
          <ul class="xl-result-list">@for (l of r.lines; track $index) { <li>{{ l }}</li> }</ul>
        }
      </div>
    }`,
})
export class MappingImportResult {
  readonly watch = inject(ImportWatch);
}

/** Export to Excel / Import from Excel (settings/mappings/partials/excel_tools.html): on the overview a choice of
 *  mapping types, on a code list that one type. One property per file (bandwidth, build time); the site owner may
 *  also export every property of the working scope in one file. */
@Component({
  selector: 'app-mapping-excel-tools',
  imports: [ClickOutside, FilePick],
  template: `
    <div class="relative inline-flex gap-2" (clickOutside)="pop.set('')" (escape)="pop.set('')">
      <button type="button" class="btn btn-secondary" [class.btn-sm]="small()" (click)="toggle('export')" [attr.aria-expanded]="pop() === 'export'"
              [title]="domain() ? 'This mapping type for every property of your working scope: standards and codes, with the property code on every row' : ''">
        <i class="fas fa-file-excel text-xs"></i> <span>Export to Excel</span> <i class="fas fa-chevron-down text-[10px]"></i></button>
      @if (pop() === 'export') {
        <form class="xl-pop" (submit)="exportExcel($event, exportForm)" #exportForm>
          @if (domain(); as dk) {
            <input type="hidden" name="domain" [value]="dk">
            <p class="xl-pop-title">Export {{ domainLabel() || 'this mapping type' }} to Excel</p>
          } @else {
            <p class="xl-pop-title">Export mappings to Excel</p>
          }
          <label class="xl-filter-title mt-2 block" for="xl-prop">Property</label>
          <select id="xl-prop" name="property" class="field xl-prop" required>
            @if (choice().properties.length > 1) { <option value="" disabled [selected]="!picked()">Choose a property</option> }
            @if (choice().all) { <option value="all">All {{ choice().properties.length }} properties of my working scope (large)</option> }
            @for (p of choice().properties; track p.id) { <option [value]="p.id" [selected]="picked() === '' + p.id">{{ p.code }} · {{ p.name }}</option> }
          </select>
          <p class="xl-pop-text">One property per file@if (choice().all) { (or all of them: site owner only)}. Change mappings or add codes, then import the file.</p>
          @if (!domain()) {
            <div class="xl-pop-tools"><button type="button" class="link" (click)="checkAll(exportForm, true)">All</button> · <button type="button" class="link" (click)="checkAll(exportForm, false)">None</button></div>
            <div class="xl-dom">
              @for (x of domains(); track x.key) {
                <label><input type="checkbox" name="domain" [value]="x.key" [checked]="x.default"> {{ x.label }}@if (!x.default) { <em> large</em> }</label>
              }
            </div>
          }
          <div class="xl-filter">
            <p class="xl-filter-title">Codes to include</p>
            <label class="xl-check"><input type="checkbox" name="review" value="1" checked> Only codes that need review</label>
            <label class="xl-check"><input type="checkbox" name="active" value="1" checked> Only active codes</label>
            <p class="xl-filter-note">The standards are always complete. Codes left out are not changed by an import.</p>
          </div>
          @if (exportError()) { <p class="help-error">{{ exportError() }}</p> }
          <div class="xl-pop-foot"><button type="submit" class="btn btn-primary btn-sm" [disabled]="busy()">
            <i class="fas text-xs" [class.fa-download]="!busy()" [class.fa-spinner]="busy()" [class.fa-spin]="busy()"></i> Export</button></div>
        </form>
      }
      @if (canImport()) {
        <button type="button" class="btn btn-secondary" [class.btn-sm]="small()" (click)="toggle('import')" [attr.aria-expanded]="pop() === 'import'">
          <i class="fas fa-file-upload text-xs"></i> <span>Import from Excel</span> <i class="fas fa-chevron-down text-[10px]"></i></button>
        @if (pop() === 'import') {
          <form class="xl-pop" (submit)="importExcel($event, importForm)" #importForm>
            <p class="xl-pop-title">Import mappings from Excel</p>
            <ul class="xl-pop-steps">
              <li>Export the mappings first, so the file has the right sheets and columns.</li>
              <li>Change the standard code of a source code, rename standards, or add rows for new codes, groups, categories and standard codes.</li>
              <li>The whole file is checked first: any problem and nothing is saved. Nothing is ever deleted.</li>
            </ul>
            <input type="file" name="file" accept=".xlsx" required class="xl-file">
            <label class="xl-check"><input type="checkbox" name="check_only" value="1"> Only check: show what would change, save nothing</label>
            <div class="xl-pop-foot"><button type="submit" class="btn btn-primary btn-sm" [disabled]="busy()"><i class="fas fa-file-upload text-xs"></i> Import</button></div>
          </form>
        }
      }
    </div>`,
})
export class MappingExcelTools {
  private api = inject(MappingsApi);
  private watch = inject(ImportWatch);
  /** The Django export URL (settings_mappings:excel-export). */
  readonly exportUrl = input.required<string>();
  /** One mapping type (a code list), or none: the choice of `domains` (the overview). */
  readonly domain = input<string | null>(null);
  readonly domainLabel = input('');
  readonly domains = input<{ key: string; label: string; default: boolean }[]>([]);
  readonly canImport = input(false);
  /** The properties to choose from (one per file; `all` for the site owner). */
  readonly choice = input<ExcelExportChoice>({ properties: [], all: false });
  /** The code list's property filter (an id): chosen first. */
  readonly property = input('');
  /** The property chosen when the box opens: the list's filter, else the only one there is. */
  readonly picked = computed(() => {
    const c = this.choice(), id = this.property();
    if (id && c.properties.some(p => String(p.id) === id)) return id;
    return c.properties.length === 1 ? String(c.properties[0].id) : '';
  });
  readonly small = input(false);
  readonly pop = signal<'' | 'export' | 'import'>('');
  readonly exportError = signal('');
  readonly busy = signal(false);

  toggle(which: 'export' | 'import') { this.exportError.set(''); this.pop.update(p => p === which ? '' : which); }
  checkAll(form: HTMLFormElement, on: boolean) { form.querySelectorAll<HTMLInputElement>('.xl-dom input').forEach(i => i.checked = on); }

  exportExcel(e: Event, form: HTMLFormElement) {
    e.preventDefault();
    this.busy.set(true);
    this.exportError.set('');
    this.api.exportFile(this.exportUrl(), new FormData(form)).subscribe({
      next: res => {
        this.busy.set(false);
        const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? 'mappings.xlsx';
        const a = document.createElement('a');
        a.href = URL.createObjectURL(res.body!);
        a.download = name;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 10000);
        this.pop.set('');
      },
      error: async (err: HttpErrorResponse) => {
        this.busy.set(false);
        let text = 'The export failed.';
        try { text = JSON.parse(await (err.error as Blob).text()).error ?? text; } catch { /* not JSON */ }
        this.exportError.set(text);
      },
    });
  }

  importExcel(e: Event, form: HTMLFormElement) {
    e.preventDefault();
    const body = new FormData(form);
    body.set('next', location.pathname + location.search);
    this.busy.set(true);
    this.api.importFile(body).subscribe({
      next: r => {
        this.busy.set(false); this.pop.set('');
        this.watch.notice.set(r.level === 'success' ? '' : r.message);
        this.watch.result.set(null);
        this.watch.apply(r);
      },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false); this.pop.set('');
        this.watch.notice.set(err.error?.message ?? err.error?.detail ?? 'The file could not be imported.');
      },
    });
  }
}
