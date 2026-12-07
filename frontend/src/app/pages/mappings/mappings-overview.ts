import { Component, DestroyRef, effect, inject, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { ClickOutside } from '../../shared/click-outside';
import { GoLink } from '../../shared/go-link';
import { TimeAgoPipe } from '../../shared/time-ago';
import { ImportStatus, MappingsApi, MappingsOverview } from './mappings.api';

const compactFmt = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });

/** Mappings overview (templates/settings/mappings/overview.html): the working scope, totals, one card per mapping type
 *  with its coverage, sync from the database, Excel export / import (with the import's result), exchange rates. */
@Component({
  selector: 'app-mappings-overview',
  imports: [DatePipe, RouterLink, ClickOutside, GoLink, TimeAgoPipe],
  template: `
    @let d = data();
    <div class="space-y-4">
      @if (notice()) { <div class="dm-note"><i class="fas fa-info-circle text-sky-500"></i> {{ notice() }}</div> }
      @if (importing()) { <div class="dm-note"><i class="fas fa-spinner fa-spin text-sky-500"></i> The import is running: the result shows here when it is done.</div> }
      @if (result(); as r) {
        <div class="xl-result" [class.is-ok]="r.ok" [class.is-err]="!r.ok">
          <div class="xl-result-head">
            <i class="fas" [class.fa-check-circle]="r.ok" [class.fa-exclamation-triangle]="!r.ok"></i>
            <span>
              @if (!r.ok) { {{ r.file }} was not {{ r.check_only ? 'checked clean' : 'imported' }}: {{ r.error_count }} problem{{ r.error_count === 1 ? '' : 's' }} to fix. Nothing was saved. }
              @else if (r.check_only) { {{ r.file }} checked: {{ r.updated }} propert{{ r.updated === 1 ? 'y' : 'ies' }} would change, {{ r.unchanged }} unchanged. Nothing was saved; import it without <em>Only check</em> to save. }
              @else { {{ r.file }} imported: {{ r.updated }} propert{{ r.updated === 1 ? 'y' : 'ies' }} changed, {{ r.unchanged }} unchanged. }
            </span>
            <button type="button" class="xl-result-x" (click)="result.set(null)" aria-label="Close"><i class="fas fa-times"></i></button>
          </div>
          @if (r.errors?.length) {
            <ol class="xl-result-list">@for (e of r.errors; track $index) { <li>{{ e }}</li> }</ol>
            @if (r.error_count > r.errors.length) { <p class="xl-result-more">… and {{ r.error_count }} in all; fix these first.</p> }
          } @else if (r.lines?.length) {
            <ul class="xl-result-list">@for (l of r.lines; track $index) { <li>{{ l }}</li> }</ul>
          }
        </div>
      }

      @if (d) {
        <div class="card map-scope p-4">
          <div>
            <p class="text-xs font-medium uppercase tracking-wide text-slate-500">Working on</p>
            <p class="mt-1 text-lg font-semibold">{{ d.scope.label }}
              <span class="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium dark:bg-slate-800">{{ d.scope.count }} propert{{ d.scope.count === 1 ? 'y' : 'ies' }}</span></p>
            <p class="mt-1 text-sm text-slate-500">Switch scope at the top · <a class="link" routerLink="/portfolios">Portfolios</a> · <a class="link" routerLink="/properties">Profiles</a></p>
          </div>
          <div class="map-scope-actions">
            <a routerLink="/mappings/audit" class="btn btn-secondary"><i class="fas fa-clipboard-check text-xs"></i> Mapping audit</a>
            <div class="relative inline-flex gap-2" (clickOutside)="pop.set('')" (escape)="pop.set('')">
              <button type="button" class="btn btn-secondary" (click)="toggle('export')" [attr.aria-expanded]="pop() === 'export'">
                <i class="fas fa-file-excel text-xs"></i> <span>Export to Excel</span> <i class="fas fa-chevron-down text-[10px]"></i></button>
              @if (pop() === 'export') {
                <form class="xl-pop" (submit)="exportExcel($event, exportForm)" #exportForm>
                  <p class="xl-pop-title">Export mappings to Excel</p>
                  <p class="xl-pop-text">Every property of your working scope, the property code on every row. Change mappings or add codes, then import the file.</p>
                  <div class="xl-pop-tools"><button type="button" class="link" (click)="checkAll(exportForm, true)">All</button> · <button type="button" class="link" (click)="checkAll(exportForm, false)">None</button></div>
                  <div class="xl-dom">
                    @for (x of d.excel_domains; track x.key) {
                      <label><input type="checkbox" name="domain" [value]="x.key" [checked]="x.default"> {{ x.label }}@if (!x.default) { <em> large</em> }</label>
                    }
                  </div>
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
              @if (d.can_manage) {
                <button type="button" class="btn btn-secondary" (click)="toggle('import')" [attr.aria-expanded]="pop() === 'import'">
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
            </div>
            @if (d.can_manage) {
              <a [appGo]="d.links.standard" class="btn btn-secondary" title="Copy the standard groups, categories and standard codes to properties and map their codes like the others">
                <i class="fas fa-clone text-xs"></i> Standard mappings</a>
              <button type="button" class="btn btn-primary" [disabled]="busy()" (click)="sync('')"
                      [title]="'Pulls new codes for the ' + d.scope.count + ' properties in your working scope (' + d.scope.label + ') only'">
                <i class="fas fa-sync-alt"></i> Sync codes from Database</button>
            }
          </div>
        </div>

        <div class="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <div class="card p-4"><p class="text-sm text-slate-500">Mapped codes</p><p class="mt-2 text-2xl font-semibold">{{ compact(d.totals.mapped) }}</p></div>
          <div class="card p-4"><p class="text-sm text-slate-500">Unmapped codes</p>
            <p class="mt-2 text-2xl font-semibold" [class]="d.totals.unmapped ? 'text-amber-600 dark:text-amber-400' : ''">{{ compact(d.totals.unmapped) }}</p></div>
          <div class="card p-4"><p class="text-sm text-slate-500">New from PMS, needs review</p><p class="mt-2 text-2xl font-semibold">{{ compact(d.totals.review) }}</p></div>
          <div class="card p-4"><p class="text-sm text-slate-500">Inactive</p><p class="mt-2 text-2xl font-semibold">{{ compact(d.totals.inactive) }}</p></div>
        </div>

        <div class="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          @for (m of d.domains; track m.key) {
            <div class="group lift-card relative flex flex-col overflow-hidden">
              <div class="card-accent" [class]="m.bar"></div>
              <a [appGo]="m.list" class="flex flex-1 flex-col p-4">
                <div class="flex items-start gap-3">
                  <div class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl text-xl" [class]="m.icon_bg + ' ' + m.icon_text"><i [class]="m.icon"></i></div>
                  <div class="min-w-0">
                    <h2 class="text-lg font-semibold">{{ m.label }}</h2>
                    <p class="mt-1 text-sm text-slate-600 dark:text-slate-400">{{ m.description }}</p>
                  </div>
                </div>
                <div class="mt-auto pt-4">
                  <p class="text-xs text-slate-500"><i class="fas fa-database mr-1"></i>{{ m.source }}@if (m.last_synced) { · synced {{ m.last_synced | timeAgo }} }</p>
                  <div class="mt-2 flex items-center justify-between text-xs text-slate-500">
                    <span>{{ compact(m.mapped) }} of {{ compact(m.total) }} mapped</span>
                    <span class="font-semibold">{{ m.pct !== null ? m.pct + '%' : '—' }}</span>
                  </div>
                  <div class="mt-1 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"><div class="h-full" [class]="m.bar" [style.width.%]="m.pct ?? 0"></div></div>
                </div>
              </a>
              <div class="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-5 py-3 dark:border-slate-800">
                <div class="flex flex-wrap gap-2 text-xs">
                  @if (m.unmapped) { <a [appGo]="withQuery(m.list, 'unmapped=on')" class="rounded-full bg-amber-50 px-2 py-1 font-medium text-amber-700 hover:bg-amber-100 dark:bg-amber-950 dark:text-amber-300">{{ compact(m.unmapped) }} unmapped</a> }
                  @if (m.review) { <a [appGo]="withQuery(m.list, 'review_required=yes')" class="rounded-full bg-sky-50 px-2 py-1 font-medium text-sky-700 hover:bg-sky-100 dark:bg-sky-950 dark:text-sky-300">{{ compact(m.review) }} to review</a> }
                </div>
                <div class="flex items-center gap-1">
                  @if (d.can_manage && m.syncable) {
                    <button type="button" class="btn btn-ghost btn-sm btn-icon" [disabled]="busy()" [title]="'Sync ' + m.label + ' codes from the database for ' + d.scope.label" (click)="sync(m.key)"><i class="fas fa-sync-alt"></i></button>
                  }
                  <a [appGo]="m.hierarchy" class="btn btn-ghost btn-sm">Hierarchy</a>
                  <a [appGo]="m.list" class="btn btn-primary btn-sm">Map codes</a>
                </div>
              </div>
            </div>
          }

          <div class="group lift-card relative flex flex-col overflow-hidden">
            <div class="card-accent bg-teal-500"></div>
            <a routerLink="/exchange" class="flex flex-1 flex-col p-4">
              <div class="flex items-start gap-3">
                <div class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-teal-100 text-xl text-teal-700 dark:bg-teal-500/10 dark:text-teal-400"><i class="fas fa-coins"></i></div>
                <div class="min-w-0">
                  <h2 class="text-lg font-semibold">Exchange rates</h2>
                  <p class="mt-1 text-sm text-slate-600 dark:text-slate-400">Convert each property's currency into USD, EUR, constant USD or any other currency, month by month, per portfolio.</p>
                </div>
              </div>
              <div class="mt-4 text-xs text-slate-500 dark:text-slate-400">
                @if (d.exchange.count) { <i class="fas fa-table mr-1"></i>{{ d.exchange.count }} table{{ d.exchange.count === 1 ? '' : 's' }}@if (d.exchange.latest) { · latest as of {{ d.exchange.latest | date: 'dd MMM y' }} } }
                @else { <i class="fas fa-info-circle mr-1"></i>No table yet: a sample one is created when you open it }
                @if (d.exchange.currencies) { · {{ d.exchange.currencies }} currenc{{ d.exchange.currencies === 1 ? 'y' : 'ies' }} in {{ d.scope.label }} }
              </div>
            </a>
            <div class="flex items-center justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
              <a routerLink="/exchange/currencies" class="btn btn-ghost btn-sm">Currencies</a>
              <a routerLink="/exchange" class="btn btn-primary btn-sm">Open rates</a>
            </div>
          </div>

          @if (d.multiple_properties && d.can_manage) {
            <a [appGo]="d.links.bulk_copy" class="flex flex-col justify-center rounded-xl border border-dashed border-slate-300 p-4 text-center transition hover:border-blue-400 hover:bg-blue-50/40 dark:border-slate-700 dark:hover:bg-blue-500/5">
              <i class="fas fa-copy text-2xl text-blue-500"></i>
              <span class="mt-2 font-semibold">Copy mappings between properties</span>
              <span class="mt-1 text-sm text-slate-500">Reuse one property's standard codes and mappings for another.</span>
            </a>
          }
        </div>
      }
    </div>`,
})
export class MappingsOverviewPage {
  private api = inject(MappingsApi);
  private session = inject(SessionStore);
  readonly data = signal<MappingsOverview | null>(null);
  readonly pop = signal<'' | 'export' | 'import'>('');
  readonly notice = signal<string>(history.state?.notice ?? '');   // e.g. the result of Copy between properties
  readonly exportError = signal('');
  readonly busy = signal(false);
  readonly importing = signal(false);
  readonly result = signal<ImportStatus['result']>(null);
  private timer: ReturnType<typeof setInterval> | undefined;

  constructor() {
    effect(() => { this.session.scopeVersion(); untracked(() => this.load()); });   // reload when the scope changes
    inject(DestroyRef).onDestroy(() => clearInterval(this.timer));
  }

  private load() {
    this.api.overview().subscribe(d => { this.data.set(d); this.applyImport(d.import); });
  }

  /** A running import: ask every 4 s until its result is there, then reload the figures. */
  private applyImport(s: ImportStatus) {
    if (s.result) this.result.set(s.result);
    this.importing.set(s.running.length > 0);
    clearInterval(this.timer);
    if (s.running.length) {
      this.timer = setInterval(() => this.api.importStatus().subscribe(n => {
        if (!n.running.length) { clearInterval(this.timer); this.importing.set(false); this.load(); }
        if (n.result) this.result.set(n.result);
      }), 4000);
    }
  }

  compact(n: number | null | undefined) { return compactFmt.format(n ?? 0); }
  withQuery(l: { route: string | null; href: string | null }, q: string) {
    return { route: l.route ? `${l.route}?${q}` : null, href: l.href ? `${l.href}?${q}` : null };
  }
  toggle(which: 'export' | 'import') { this.exportError.set(''); this.pop.update(p => p === which ? '' : which); }
  checkAll(form: HTMLFormElement, on: boolean) { form.querySelectorAll<HTMLInputElement>('.xl-dom input').forEach(i => i.checked = on); }

  sync(domain: string) {
    this.busy.set(true);
    this.api.sync(domain).subscribe({
      next: r => { this.busy.set(false); this.notice.set(r.message); },
      error: (e: HttpErrorResponse) => { this.busy.set(false); this.notice.set(e.error?.detail ?? 'The sync could not be started.'); },
    });
  }

  exportExcel(e: Event, form: HTMLFormElement) {
    e.preventDefault();
    const url = this.data()?.links.export;
    if (!url) return;
    this.busy.set(true);
    this.exportError.set('');
    this.api.exportFile(url, new FormData(form)).subscribe({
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
    this.busy.set(true);
    this.api.importFile(new FormData(form)).subscribe({
      next: r => { this.busy.set(false); this.pop.set(''); this.notice.set(r.level === 'success' ? '' : r.message); this.result.set(null); this.applyImport(r); },
      error: (err: HttpErrorResponse) => { this.busy.set(false); this.pop.set(''); this.notice.set(err.error?.message ?? err.error?.detail ?? 'The file could not be imported.'); },
    });
  }
}
