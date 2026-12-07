import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router } from '@angular/router';
import { GoLink } from '../../shared/go-link';
import { AttributeList, PropertyAdminApi } from './admin.api';

const FILTERS = ['q', 'organization', 'data_type', 'filter', 'status'] as const;
type Filters = Record<(typeof FILTERS)[number], string>;

/** Property attributes (templates/properties/attribute_list.html): search, organization, type, filter and status
 *  filters; Owners and Admins add, edit, and delete ticked attributes with their values. */
@Component({
  selector: 'app-attributes',
  imports: [GoLink],
  template: `
    @let d = data();
    <div class="space-y-4">
      <p class="text-sm text-slate-500">Attributes filter properties by a shared value, such as region. Add only the ones you need.
        Set values on @if (d) { <a class="link" [appGo]="d.profiles">property profiles</a> } @else { property profiles }.</p>
      @if (notice()) { <div class="dm-note"><i class="fas fa-info-circle"></i> {{ notice() }}</div> }
      @if (d) {
        <div class="card">
          <form class="toolbar flex-wrap" (submit)="$event.preventDefault(); go()">
            <input type="search" class="field w-64" placeholder="Search label, key, organization" aria-label="Search" [value]="f().q" (input)="set('q', $any($event.target).value)">
            @for (fl of selects(); track fl.name) {
              <select class="field w-48" [attr.aria-label]="fl.label" (change)="set(fl.name, $any($event.target).value); go()">
                <option value="">{{ fl.empty || fl.label }}</option>
                @for (c of fl.choices; track c.value) { <option [value]="c.value" [selected]="c.value === f()[fl.name]">{{ c.label }}</option> }
              </select>
            }
            <button type="submit" class="btn btn-secondary btn-sm"><i class="fas fa-search"></i> Search</button>
            <span class="toolbar-meta">{{ d.meta }}</span>
            @if (d.create) { <div class="toolbar-actions"><a [appGo]="d.create" class="btn btn-primary btn-sm"><i class="fas fa-plus text-xs"></i> New attribute</a></div> }
          </form>
        </div>

        @if (d.can_manage && selected().size) {
          <div class="flex flex-wrap items-center gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200">
            <span><strong>{{ selected().size }}</strong> selected</span>
            <button type="button" class="link text-rose-700 dark:text-rose-300" (click)="selectAll(false)">Clear selection</button>
            @if (confirming()) {
              <span class="ml-auto">The {{ selected().size === 1 ? 'selected attribute and every value' : selected().size + ' selected attributes and every value' }} set for them are deleted. This cannot be undone.</span>
              <button type="button" class="btn btn-danger btn-sm" [disabled]="busy()" (click)="remove()">Delete</button>
              <button type="button" class="btn btn-ghost btn-sm" (click)="confirming.set(false)">No</button>
            } @else { <button type="button" class="btn btn-danger btn-sm ml-auto" (click)="confirming.set(true)"><i class="fas fa-trash text-xs"></i> Delete selected</button> }
          </div>
        }

        @if (d.rows.length) {
          <div class="card table-wrap">
            <table class="data-table">
              <thead><tr>
                @if (d.can_manage) { <th class="w-10"><input type="checkbox" aria-label="Select all shown" [checked]="allSelected()" (change)="selectAll($any($event.target).checked)"></th> }
                <th>Attribute</th><th>Key</th><th>Type</th><th>PMS default</th><th>Filter</th><th>Values set</th><th>Organization</th><th class="col-actions"></th>
              </tr></thead>
              <tbody>
                @for (a of d.rows; track a.id) {
                  <tr [class.opacity-50]="!a.active">
                    @if (d.can_manage) { <td><input type="checkbox" [attr.aria-label]="'Select ' + a.label" [checked]="selected().has(a.id)" (change)="toggle(a.id, $any($event.target).checked)"></td> }
                    <td class="font-medium">{{ a.label }}@if (a.description) { <div class="text-xs font-normal text-slate-500">{{ a.description }}</div> }</td>
                    <td><code>{{ a.key }}</code></td>
                    <td>{{ a.type }}@if (a.choices.length) { <div class="text-xs text-slate-500">{{ a.choices.join(', ') }}</div> }</td>
                    <td>{{ a.opera || '—' }}</td>
                    <td>@if (a.filter) { <i class="fas fa-check text-emerald-600"></i> }</td>
                    <td>{{ a.values }}</td>
                    <td class="text-slate-500">{{ a.organization }}</td>
                    <td class="col-actions">@if (a.edit) { <a class="btn btn-ghost btn-sm btn-icon" title="Edit" [appGo]="a.edit"><i class="fas fa-pen text-xs"></i></a> }</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        } @else if (d.total) {
          <div class="rounded-xl border border-dashed border-slate-300 p-10 text-center text-sm text-slate-500 dark:border-slate-700">
            No attribute matches the search or filters. <button type="button" class="link" (click)="clear()">Show all {{ d.total }}</button>.</div>
        } @else {
          <div class="rounded-xl border border-dashed border-slate-300 p-10 text-center text-sm text-slate-500 dark:border-slate-700">
            No attributes yet. Add one, e.g. <strong>Region</strong> (choice: GCC, Europe) or <strong>Legal owner</strong> (default from the PMS).</div>
        }
      }
    </div>`,
})
export class AttributesPage {
  private api = inject(PropertyAdminApi);
  private router = inject(Router);
  readonly q = input<string>(); readonly organization = input<string>(); readonly data_type = input<string>();
  readonly filter = input<string>(); readonly status = input<string>();
  readonly data = signal<AttributeList | null>(null);
  readonly f = signal<Filters>({ q: '', organization: '', data_type: '', filter: '', status: '' });
  readonly selected = signal(new Set<number>());
  readonly confirming = signal(false);
  readonly busy = signal(false);
  readonly notice = signal<string>(history.state?.notice ?? '');
  readonly selects = computed(() => (this.data()?.filters.fields ?? []).filter(x => x.kind === 'select') as
    { name: keyof Filters; label: string; empty?: string; choices: { value: string; label: string }[] }[]);
  readonly allSelected = computed(() => { const d = this.data(); return !!d?.rows.length && d.rows.every(r => this.selected().has(r.id)); });

  constructor() {
    effect(() => {
      const f: Filters = { q: this.q() ?? '', organization: this.organization() ?? '', data_type: this.data_type() ?? '',
                           filter: this.filter() ?? '', status: this.status() ?? '' };
      untracked(() => { this.f.set(f); this.load(); });
    });
  }

  private load() {
    const query: Record<string, string> = {};
    for (const [k, v] of Object.entries(this.f())) if (v) query[k] = v;
    this.api.attributes(query).subscribe(d => { this.data.set(d); this.selected.set(new Set()); this.confirming.set(false); });
  }

  set(k: keyof Filters, v: string) { this.f.update(x => ({ ...x, [k]: v })); }
  go() { const q: Record<string, string | null> = {}; for (const [k, v] of Object.entries(this.f())) q[k] = v.trim() || null; this.router.navigate([], { queryParams: q }); }
  clear() { this.router.navigate([], { queryParams: {} }); }
  toggle(id: number, on: boolean) { this.selected.update(s => { const n = new Set(s); on ? n.add(id) : n.delete(id); return n; }); }
  selectAll(on: boolean) { this.selected.set(on ? new Set(this.data()?.rows.map(r => r.id)) : new Set()); }

  remove() {
    this.busy.set(true);
    this.api.deleteAttributes([...this.selected()]).subscribe({
      next: r => { this.busy.set(false); this.notice.set(r.message); this.load(); },
      error: (e: HttpErrorResponse) => { this.busy.set(false); this.notice.set(e.error?.message ?? 'Not deleted.'); },
    });
  }
}
