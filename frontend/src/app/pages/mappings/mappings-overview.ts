import { Component, DestroyRef, effect, inject, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { GoLink } from '../../shared/go-link';
import { TimeAgoPipe } from '../../shared/time-ago';
import { MappingsApi, MappingsOverview } from './mappings.api';
import { ImportWatch, MappingExcelTools, MappingImportResult } from './excel-tools';
import { Snackbar } from '../../shared/snackbar';
import { CardGuide } from '../../shared/card-guide';

const compactFmt = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });

/** Mappings overview (templates/settings/mappings/overview.html): the working scope, totals, one card per mapping type
 *  with its coverage, sync from the database, Excel export / import (with the import's result), exchange rates. */
@Component({
  selector: 'app-mappings-overview',
  imports: [DatePipe, RouterLink, GoLink, TimeAgoPipe, MappingExcelTools, MappingImportResult, CardGuide],
  template: `
    @let d = data();
    <div class="space-y-4">
      <app-mapping-import-result />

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
            <app-mapping-excel-tools [exportUrl]="d.links.export" [domains]="d.excel_domains" [choice]="d.excel_export" [canImport]="d.can_manage" />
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
            <div class="group lift-card relative flex flex-col">
              <div class="card-accent" [class]="m.bar"></div>
              <app-card-guide [guide]="m.guide" [title]="m.label" />
              <a [appGo]="m.list" class="flex flex-1 flex-col p-4">
                <div class="flex items-start gap-3">
                  <div class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl text-xl" [class]="m.icon_bg + ' ' + m.icon_text"><i [class]="m.icon"></i></div>
                  <div class="min-w-0 pr-6">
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
                  <div class="mt-1 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"><div class="h-full" [class]="m.progress_bar" [style.width.%]="m.pct ?? 0"></div></div>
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

          <div class="group lift-card relative flex flex-col">
            <div class="card-accent bg-teal-500"></div>
            <app-card-guide [guide]="d.guides.exchange" title="Exchange rates" />
            <a routerLink="/exchange" class="flex flex-1 flex-col p-4">
              <div class="flex items-start gap-3">
                <div class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-teal-100 text-xl text-teal-700 dark:bg-teal-500/10 dark:text-teal-400"><i class="fas fa-coins"></i></div>
                <div class="min-w-0 pr-6">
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
            <div class="relative flex">
              <app-card-guide [guide]="d.guides.copy" title="Copy mappings" />
              <a [appGo]="d.links.bulk_copy" class="flex flex-1 flex-col justify-center rounded-xl border border-dashed border-slate-300 p-4 text-center transition hover:border-blue-400 hover:bg-blue-50/40 dark:border-slate-700 dark:hover:bg-blue-500/5">
                <i class="fas fa-copy text-2xl text-blue-500"></i>
                <span class="mt-2 font-semibold">Copy mappings between properties</span>
                <span class="mt-1 text-sm text-slate-500">Reuse one property's standard codes and mappings for another.</span>
              </a>
            </div>
          }
        </div>
      }
    </div>`,
})
export class MappingsOverviewPage {
  private api = inject(MappingsApi);
  private session = inject(SessionStore);
  readonly data = signal<MappingsOverview | null>(null);
  private snack = inject(Snackbar);
  readonly busy = signal(false);
  private watch = inject(ImportWatch);

  constructor() {
    effect(() => { this.session.scopeVersion(); untracked(() => this.load()); });   // reload when the scope changes
    this.watch.onFinished(() => this.load());   // an import ended: new figures
    inject(DestroyRef).onDestroy(() => this.watch.stop());
  }

  private load() {
    this.api.overview().subscribe(d => { this.data.set(d); this.watch.apply(d.import); });
  }

  compact(n: number | null | undefined) { return compactFmt.format(n ?? 0); }
  withQuery(l: { route: string | null; href: string | null }, q: string) {
    return { route: l.route ? `${l.route}?${q}` : null, href: l.href ? `${l.href}?${q}` : null };
  }
  sync(domain: string) {
    this.busy.set(true);
    this.api.sync(domain).subscribe({
      next: r => { this.busy.set(false); this.snack.show(r.message, r.level ?? 'success'); },
      error: (e: HttpErrorResponse) => { this.busy.set(false); this.snack.info(e.error?.detail ?? 'The sync could not be started.'); },
    });
  }
}
