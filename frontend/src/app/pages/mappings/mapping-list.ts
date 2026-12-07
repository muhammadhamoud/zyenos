import { Component, DestroyRef, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { SessionStore } from '../../core/session.store';
import { GoLink } from '../../shared/go-link';
import { Pager } from '../../shared/pager';
import { ListCell, ListRow, MappingList, MappingListApi } from './mappings.api';
import { ImportWatch, MappingExcelTools, MappingImportResult } from './excel-tools';
import { Snackbar } from '../../shared/snackbar';

type Filters = MappingList['filters'];
const EMPTY: Filters = { q: '', property: '', is_active: '', review_required: '', unmapped: '' };

/** One mapping type's codes (templates/settings/mappings/domain_list.html): its levels (groups, categories, standard
 *  codes, source codes), filters, the codes with the standard code each maps to, changed in place, and bulk mapping.
 *  The server runs the Django list view, so the rows, scope and choices are the same as on the Django page. */
@Component({
  selector: 'app-mapping-list',
  imports: [RouterLink, GoLink, Pager, MappingExcelTools, MappingImportResult],
  template: `
    @let d = data();
    <div class="space-y-4">
      <app-mapping-import-result />
      @if (d) {
        <div class="card p-4">
          <div class="flex flex-wrap items-end justify-between gap-3 border-b border-slate-200 dark:border-slate-800">
            <nav class="flex flex-wrap gap-6">
              @for (l of d.domain.levels; track l.key) {
                <a [routerLink]="'/mappings/' + d.domain.key + '/' + l.key" [queryParams]="keepQuery()"
                   class="relative pb-3 text-sm font-medium transition" [class]="l.key === d.level ? 'text-blue-600 dark:text-blue-400' : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'">
                  {{ l.label }}
                  @if (l.key === d.level) { <span class="absolute inset-x-0 -bottom-px h-0.5 rounded-full bg-blue-600 dark:bg-blue-400"></span> }
                </a>
              }
            </nav>
            <div class="flex flex-wrap items-center gap-2 pb-3">
              <a routerLink="/mappings" class="btn btn-ghost btn-sm"><i class="fas fa-arrow-left text-xs"></i> Mappings</a>
              @if (d.domain.calendar) { <a [appGo]="d.domain.calendar" class="btn btn-secondary btn-sm"><i class="fas fa-calendar-alt text-xs"></i> Calendar</a> }
              <a [appGo]="d.domain.hierarchy" class="btn btn-secondary btn-sm"><i class="fas fa-sitemap text-xs"></i> Hierarchy</a>
              <app-mapping-excel-tools [exportUrl]="d.domain.export" [domain]="d.domain.key" [domainLabel]="d.domain.label"
                                       [canImport]="d.can_manage" [choice]="d.excel_export" [property]="property() ?? ''" [small]="true" />
              @if (d.can_manage && (d.domain.create.route || d.domain.create.href)) { <a [appGo]="d.domain.create" class="btn btn-primary btn-sm"><i class="fas fa-plus text-xs"></i> {{ d.domain.create.label }}</a> }
            </div>
          </div>

          @if (d.related.length) {
            <div class="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-violet-200 bg-violet-50/60 px-3 py-2 text-sm text-slate-600 dark:border-violet-500/30 dark:bg-violet-500/5 dark:text-slate-300">
              <i class="fas fa-info-circle text-violet-500"></i>
              <span class="mr-1">Rate codes take their standard codes from their market segment and origin: remap those first.</span>
              @for (l of d.related; track l.label) {
                <a [appGo]="l" class="btn btn-secondary btn-sm"><i class="text-xs" [class]="l.icon"></i> {{ l.label }}</a>
              }
            </div>
          }

          <form class="mt-3 flex flex-wrap items-center gap-3" (submit)="$event.preventDefault(); go(1)">
            <div class="relative min-w-[14rem] flex-1">
              <i class="fas fa-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-xs text-slate-400"></i>
              <input type="search" placeholder="Code, name or standard code" aria-label="Search codes" [value]="f().q" (input)="set('q', $any($event.target).value)"
                     class="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm dark:border-slate-700 dark:bg-slate-900">
            </div>
            @if (d.properties.length > 1) {
              <select class="field w-56" aria-label="Property" (change)="set('property', $any($event.target).value); go(1)">
                <option value="">Working scope</option>
                @for (p of d.properties; track p.id) { <option [value]="p.id" [selected]="'' + p.id === f().property">{{ p.name }}</option> }
              </select>
            }
            <select class="field w-32" aria-label="Status" (change)="set('is_active', $any($event.target).value); go(1)">
              <option value="" [selected]="!f().is_active">All</option>
              <option value="active" [selected]="f().is_active === 'active'">Active</option>
              <option value="inactive" [selected]="f().is_active === 'inactive'">Inactive</option>
            </select>
            @if (d.review_filter) {
              <select class="field w-36" aria-label="Review" (change)="set('review_required', $any($event.target).value); go(1)">
                <option value="" [selected]="!f().review_required">Any review</option>
                <option value="yes" [selected]="f().review_required === 'yes'">Needs review</option>
                <option value="no" [selected]="f().review_required === 'no'">Ready</option>
              </select>
              <label class="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
                <input type="checkbox" [checked]="f().unmapped === 'on'" (change)="set('unmapped', $any($event.target).checked ? 'on' : ''); go(1)"> Unmapped only</label>
            }
            <button type="submit" class="btn btn-secondary btn-sm"><i class="fas fa-search"></i> Search</button>
            @if (filtered()) { <button type="button" class="btn btn-ghost btn-sm" (click)="clear()">Clear</button> }
            <span class="ml-auto text-xs text-slate-500">{{ d.page.count }} record{{ d.page.count === 1 ? '' : 's' }}</span>
          </form>
        </div>

        @if (d.level === 'detail' && d.can_manage && d.bulk.enabled && d.rows.length) {
          <div class="flex flex-wrap items-center gap-3 rounded-xl border border-blue-200 bg-blue-50/60 px-4 py-3 text-sm dark:border-blue-500/30 dark:bg-blue-500/5">
            <span class="font-medium">Bulk mapping</span>
            <span class="text-xs text-slate-500">{{ d.bulk.multi_property ? 'Rows from several properties: each is mapped to the standard code with the same code in its own property.' : 'Tick rows, pick a standard code, apply.' }}</span>
            <select class="field w-72" aria-label="Standard code for the ticked rows" (change)="bulkTarget.set(+$any($event.target).value || 0)">
              <option value="0">Standard code…</option>
              @for (o of d.bulk.options; track o.id) { <option [value]="o.id">{{ o.name }}@if (o.category_name) { ({{ o.category_name }}) }</option> }
            </select>
            <span class="text-xs text-slate-500">{{ selected().size }} selected</span>
            <button type="button" class="btn btn-primary btn-sm" [disabled]="!bulkTarget() || !selected().size || busy()" (click)="applyBulk()"><i class="fas fa-check text-xs"></i> Apply</button>
          </div>
        }

        <div class="card table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                @if (selectable()) { <th class="w-8"><input type="checkbox" aria-label="Select all rows" [checked]="allSelected()" (change)="selectAll($any($event.target).checked)"></th> }
                @for (h of d.headers; track h) { <th>{{ h }}</th> }
                <th>Active</th><th class="col-actions"></th>
              </tr>
            </thead>
            <tbody>
              @for (r of d.rows; track r.id) {
                <tr [class]="r.review ? 'bg-sky-50/60 dark:bg-sky-500/5' : ''">
                  @if (selectable()) { <td><input type="checkbox" [checked]="selected().has(r.id)" (change)="toggle(r.id, $any($event.target).checked)" [attr.aria-label]="'Select ' + r.cells[1].value"></td> }
                  @for (c of r.cells; track $index) {
                    <td [class.col-nowrap]="$index === 1">
                      @switch (c.type) {
                        @case ('rel') {
                          @if (d.can_manage && editing() === key(r, c)) {
                            <select class="field w-full min-w-[12rem]" (change)="saveRel(r, c, $any($event.target).value)" (blur)="editing.set('')" autofocus>
                              <option value="" disabled [selected]="!c.id">Choose…</option>
                              @for (o of optionsFor(c.field!, r.property_id); track o.id) { <option [value]="o.id" [selected]="o.id === c.id">{{ o.label }}</option> }
                            </select>
                          } @else if (d.can_manage) {
                            <button type="button" class="map-cell" [class.text-amber-600]="!c.id" (click)="editing.set(key(r, c))" [title]="'Change ' + c.field">
                              {{ c.id ? c.display : 'Not mapped' }} <i class="fas fa-pen text-[9px] opacity-40"></i></button>
                          } @else { <span [class.text-amber-600]="!c.id">{{ c.id ? c.display : 'Not mapped' }}</span> }
                        }
                        @case ('name') {
                          @if (d.can_manage && editing() === key(r, c)) {
                            <input class="field w-full" [value]="c.value" (keydown.enter)="saveName(r, c, $any($event.target).value)" (keydown.escape)="editing.set('')"
                                   (blur)="saveName(r, c, $any($event.target).value)" autofocus>
                          } @else if (d.can_manage) {
                            <button type="button" class="map-cell" (click)="editing.set(key(r, c))" title="Rename">{{ c.value || '—' }} <i class="fas fa-pen text-[9px] opacity-40"></i></button>
                          } @else { {{ c.value || '—' }} }
                        }
                        @case ('percent') {
                          @if (d.can_manage && editing() === key(r, c)) {
                            <span class="inline-flex items-center gap-1">
                              <input type="number" min="0" max="100" step="0.01" inputmode="decimal" class="field w-24" [value]="c.value" aria-label="Commission %"
                                     (keydown.enter)="savePercent(r, c, $any($event.target).value)" (keydown.escape)="editing.set('')"
                                     (blur)="savePercent(r, c, $any($event.target).value)" autofocus>%</span>
                          } @else if (d.can_manage) {
                            <button type="button" class="map-cell" (click)="editing.set(key(r, c))" title="Set the commission %">
                              @if (c.display) { {{ c.display }} } @else { <span class="text-slate-400">{{ c.hint || 'Set %' }}</span> }
                              <i class="fas fa-pen text-[9px] opacity-40"></i></button>
                          } @else { {{ c.display || c.hint || '—' }} }
                        }
                        @default { {{ c.value }} }
                      }
                      @if (errors()[key(r, c)]) { <span class="help-error block">{{ errors()[key(r, c)] }}</span> }
                    </td>
                  }
                  <td>
                    @if (r.active) { <span class="inline-flex items-center gap-1.5 rounded-full bg-green-50 px-2 py-0.5 text-xs font-medium text-green-700 dark:bg-green-500/10 dark:text-green-400"><i class="fas fa-check-circle text-[10px]"></i> Active</span> }
                    @else { <span class="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-2 py-0.5 text-xs font-medium text-red-700 dark:bg-red-500/10 dark:text-red-400"><i class="fas fa-times-circle text-[10px]"></i> Inactive</span> }
                  </td>
                  <td class="col-actions">
                    @if (d.can_manage && r.edit) { <a [appGo]="r.edit" class="btn btn-ghost btn-sm btn-icon" title="Edit"><i class="fas fa-pen text-xs"></i></a> }
                    @if (r.view) { <a [appGo]="r.view" class="btn btn-ghost btn-sm btn-icon" title="View"><i class="fas fa-eye text-xs"></i></a> }
                  </td>
                </tr>
              } @empty {
                <tr><td [attr.colspan]="d.headers.length + 3" class="py-10 text-center text-slate-500">No records found. Create a new mapping record or update your filters.</td></tr>
              }
            </tbody>
          </table>
        </div>
        <app-pager [info]="d.page" (go)="go($event)" />
      }
    </div>`,
  styles: [`.map-cell { display: inline-flex; align-items: center; gap: .35rem; text-align: left; border-radius: .375rem; padding: .1rem .35rem; margin: -.1rem -.35rem; }
            .map-cell:hover { background: rgb(148 163 184 / .15); }`],
})
export class MappingListPage {
  private api = inject(MappingListApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  private session = inject(SessionStore);
  readonly domain = input<string>('');
  readonly level = input<string>('detail');
  readonly q = input<string>(); readonly property = input<string>(); readonly is_active = input<string>();
  readonly review_required = input<string>(); readonly unmapped = input<string>(); readonly page = input<string>();

  readonly data = signal<MappingList | null>(null);
  readonly f = signal<Filters>({ ...EMPTY });
  readonly editing = signal('');
  readonly errors = signal<Record<string, string>>({});
  readonly selected = signal(new Set<number>());
  readonly bulkTarget = signal(0);
  private snack = inject(Snackbar);
  readonly busy = signal(false);
  readonly selectable = computed(() => { const d = this.data(); return !!d && d.level === 'detail' && d.can_manage && d.bulk.enabled; });
  readonly allSelected = computed(() => { const d = this.data(); return !!d?.rows.length && d.rows.every(r => this.selected().has(r.id)); });
  readonly filtered = computed(() => Object.values(this.f()).some(Boolean));
  /** The property the list shows (its filter, as loaded), for the Excel export. */
  private watch = inject(ImportWatch);

  constructor() {
    effect(() => {
      this.session.scopeVersion();
      const domain = this.domain(), level = this.level();
      const filters: Filters = { q: this.q() ?? '', property: this.property() ?? '', is_active: this.is_active() ?? '',
                                 review_required: this.review_required() ?? '', unmapped: this.unmapped() ?? '' };
      const page = this.page() ?? '';
      untracked(() => { this.f.set(filters); this.load(domain, level, { ...filters, page }); });
    });
    // An import started here ended: the codes may have changed.
    this.watch.onFinished(() => { const d = this.data(); if (d) this.load(d.domain.key, d.level, { ...this.f(), page: String(d.page.page) }); });
    inject(DestroyRef).onDestroy(() => this.watch.stop());
  }

  private load(domain: string, level: string, query: Record<string, string>) {
    this.api.list(domain, level, query).subscribe(d => {
      this.data.set(d);
      this.selected.set(new Set());
      this.editing.set('');
      this.errors.set({});
      const tab = d.domain.levels.find(l => l.key === d.level)?.label ?? d.domain.label;
      this.heading.set(tab, d.domain.description);
    });
  }

  key(r: ListRow, c: ListCell) { return `${r.id}:${c.field}`; }
  optionsFor(field: string, propertyId: number) { return this.data()?.options[field]?.[String(propertyId)] ?? []; }
  set(k: keyof Filters, v: string) { this.f.update(x => ({ ...x, [k]: v })); }
  keepQuery() { const f = this.f(); return { q: f.q || null, property: f.property || null, is_active: f.is_active || null }; }

  go(page: number) {
    const f = this.f();
    this.router.navigate([], { queryParams: { q: f.q.trim() || null, property: f.property || null, is_active: f.is_active || null,
      review_required: f.review_required || null, unmapped: f.unmapped || null, page: page > 1 ? page : null } });
  }
  clear() { this.f.set({ ...EMPTY }); this.go(1); }

  private patch(r: ListRow, c: ListCell, change: Partial<ListCell>, review?: boolean) {
    this.data.update(d => d && { ...d, rows: d.rows.map(x => x.id !== r.id ? x : {
      ...x, review: review ?? x.review, cells: x.cells.map(y => y === c ? { ...y, ...change } : y) }) });
  }
  private fail(r: ListRow, c: ListCell, e: HttpErrorResponse) {
    this.errors.update(x => ({ ...x, [this.key(r, c)]: e.error?.value?.[0] ?? e.error?.detail ?? 'Not saved.' }));
  }

  saveRel(r: ListRow, c: ListCell, value: string) {
    const d = this.data()!;
    this.editing.set('');
    this.api.saveCell(d.domain.key, d.level, r.id, c.field!, +value).subscribe({
      next: res => { this.errors.update(x => { const n = { ...x }; delete n[this.key(r, c)]; return n; }); this.patch(r, c, { id: res.id, display: res.display }, res.review); },
      error: e => this.fail(r, c, e),
    });
  }

  saveName(r: ListRow, c: ListCell, value: string) {
    if (this.editing() !== this.key(r, c)) return;   // Enter already saved it (blur follows)
    this.editing.set('');
    if (value.trim() === (c.value ?? '')) return;
    const d = this.data()!;
    this.api.saveCell(d.domain.key, d.level, r.id, 'name', value).subscribe({
      next: res => this.patch(r, c, { value: res.value }),
      error: e => this.fail(r, c, e),
    });
  }

  savePercent(r: ListRow, c: ListCell, value: string) {
    if (this.editing() !== this.key(r, c)) return;   // Enter already saved it (blur follows)
    this.editing.set('');
    if (value.trim() === (c.value ?? '')) return;
    const d = this.data()!;
    this.api.saveCell(d.domain.key, d.level, r.id, 'commission_percent', value.trim()).subscribe({
      next: res => { this.errors.update(x => { const n = { ...x }; delete n[this.key(r, c)]; return n; }); this.patch(r, c, { value: res.value, display: res.display }); },
      error: e => this.fail(r, c, e),
    });
  }

  toggle(id: number, on: boolean) { this.selected.update(s => { const n = new Set(s); on ? n.add(id) : n.delete(id); return n; }); }
  selectAll(on: boolean) { this.selected.set(on ? new Set(this.data()?.rows.map(r => r.id)) : new Set()); }

  applyBulk() {
    const d = this.data()!;
    this.busy.set(true);
    this.api.bulk(d.domain.key, this.bulkTarget(), [...this.selected()]).subscribe({
      next: r => { this.busy.set(false); this.snack.show(r.message, r.level ?? 'success'); this.load(d.domain.key, d.level, { ...this.f(), page: String(d.page.page) }); },
      error: (e: HttpErrorResponse) => { this.busy.set(false); this.snack.info(e.error?.message ?? 'Not mapped.'); },
    });
  }
}
