import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { MappingFormApi, MappingRecord, listQuery } from './mappings.api';

/** A source code or a standard code (templates/settings/mappings/domain_detail.html): its property, where it sits in
 *  the hierarchy, review and dates; a standard code also lists the source codes mapped to it. */
@Component({
  selector: 'app-mapping-record',
  imports: [RouterLink, DatePipe],
  template: `
    @let d = data();
    @if (d) {
      <div class="grid gap-4 xl:grid-cols-12">
        <div class="space-y-4 xl:col-span-4">
          <section class="card p-4">
            <div class="flex items-start justify-between gap-4">
              <div>
                <p class="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{{ d.domain.label }} · {{ d.level === 'detail' ? 'source code' : 'standard code' }}</p>
                <h2 class="mt-1 text-xl font-bold">{{ d.code }}</h2>
                <p class="mt-2 text-sm text-slate-600 dark:text-slate-300">{{ d.name || 'No name' }}</p>
              </div>
              @if (d.active) { <span class="badge badge-success"><i class="fas fa-check-circle text-[10px]"></i> Active</span> }
              @else { <span class="badge badge-danger"><i class="fas fa-times-circle text-[10px]"></i> Inactive</span> }
            </div>
            <div class="mt-6 grid gap-3 text-sm">
              <div class="rounded-xl bg-slate-50 px-4 py-3 dark:bg-slate-800/70"><p class="rec-k">Property</p><p class="mt-1 font-medium">{{ d.property }}</p></div>
              @if (d.level === 'detail') {
                <div class="rounded-xl bg-slate-50 px-4 py-3 dark:bg-slate-800/70"><p class="rec-k">Source system</p><p class="mt-1 font-medium">{{ d.source_system || '—' }}</p></div>
              }
              <div class="rounded-xl bg-slate-50 px-4 py-3 dark:bg-slate-800/70"><p class="rec-k">Description</p><p class="mt-1">{{ d.description || '—' }}</p></div>
            </div>
            <div class="mt-6 flex flex-wrap gap-2">
              @if (d.can_manage && d.edit) { <a [routerLink]="path(d.edit)" [queryParams]="params(d.edit)" class="btn btn-primary"><i class="fas fa-pen text-xs"></i> Edit</a> }
              @if (d.back) { <a [routerLink]="path(d.back)" [queryParams]="params(d.back)" class="btn btn-secondary"><i class="fas fa-arrow-left text-xs"></i> Back to the list</a> }
            </div>
          </section>

          <section class="card p-4">
            <h3 class="text-sm font-semibold">Classification path</h3>
            <div class="mt-4 space-y-3 text-sm">
              @for (p of d.path; track p.label) {
                <div class="flex items-center justify-between gap-4 rounded-xl border border-slate-200 px-4 py-3 dark:border-slate-800">
                  <span class="text-slate-500 dark:text-slate-400">{{ p.label }}</span>
                  <span class="text-right font-medium" [class.text-amber-600]="!p.value">@if (p.value) { <code class="text-xs text-slate-500">{{ p.value.code }}</code> {{ p.value.name }} } @else { Not mapped }</span>
                </div>
              } @empty { <p class="text-slate-500">This mapping type has no levels above the standard code.</p> }
            </div>
          </section>
        </div>

        <div class="space-y-4 xl:col-span-8">
          @if (d.level === 'detail') {
            <section class="card p-4">
              <h2 class="text-lg font-semibold">Mapping overview</h2>
              <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">Core mapping, review, and lifecycle information.</p>
              <div class="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                <div class="rec-box"><p class="rec-k">Mapped to</p><p class="rec-v" [class.text-amber-600]="!d.mapped">{{ d.mapped || 'Not mapped' }}</p></div>
                <div class="rec-box"><p class="rec-k">Review required</p><p class="rec-v">{{ d.review ? 'Yes' : 'No' }}</p></div>
                <div class="rec-box"><p class="rec-k">Sort order</p><p class="rec-v">{{ d.sort_order }}</p></div>
                <div class="rec-box"><p class="rec-k">Effective from</p><p class="rec-v">{{ d.effective_from ? (d.effective_from | date: 'd MMM y') : '—' }}</p></div>
                <div class="rec-box"><p class="rec-k">Effective to</p><p class="rec-v">{{ d.effective_to ? (d.effective_to | date: 'd MMM y') : '—' }}</p></div>
                <div class="rec-box"><p class="rec-k">From the PMS</p><p class="rec-v">{{ d.from_database ? ('Last seen ' + (d.synced_at | date: 'd MMM y')) : 'No, added by hand' }}</p></div>
                @if (d.rooms !== null && d.rooms !== undefined) { <div class="rec-box"><p class="rec-k">Rooms</p><p class="rec-v">{{ d.rooms }}</p></div> }
              </div>
            </section>
            <section class="card p-4">
              <h2 class="text-lg font-semibold">Notes</h2>
              <p class="mt-3 rounded-xl bg-slate-50 px-4 py-4 text-sm leading-6 text-slate-700 dark:bg-slate-800/70 dark:text-slate-300">{{ d.notes || 'No notes recorded.' }}</p>
            </section>
          } @else {
            <section class="card p-4">
              <div class="flex items-center justify-between gap-4">
                <div>
                  <h2 class="text-lg font-semibold">Source codes mapped to it</h2>
                  <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">
                    @if (d.has_details) { {{ d.codes_total }} code{{ d.codes_total === 1 ? '' : 's' }}@if ((d.codes_total ?? 0) > (d.codes?.length ?? 0)) {, the first {{ d.codes?.length }} shown} }
                    @else { This mapping type has no source codes. }
                  </p>
                </div>
                <span class="text-sm text-slate-500">Sort order {{ d.sort_order }}</span>
              </div>
              @if (d.codes?.length) {
                <div class="table-wrap mt-4">
                  <table class="data-table">
                    <thead><tr><th>Code</th><th>Name</th><th>Status</th></tr></thead>
                    <tbody>
                      @for (c of d.codes; track c.id) {
                        <tr [class]="c.review ? 'bg-sky-50/60 dark:bg-sky-500/5' : ''">
                          <td class="col-nowrap">@if (c.route) { <a class="pl-link" [routerLink]="c.route">{{ c.code }}</a> } @else { {{ c.code }} }</td>
                          <td>{{ c.name || '—' }}</td>
                          <td>{{ c.active ? 'Active' : 'Inactive' }}@if (c.review) { · needs review }</td>
                        </tr>
                      }
                    </tbody>
                  </table>
                </div>
              }
            </section>
          }
        </div>
      </div>
    }`,
  styles: [`.rec-k { font-size: .75rem; font-weight: 500; text-transform: uppercase; letter-spacing: .025em; color: rgb(100 116 139); }
            .rec-box { border-radius: .75rem; border: 1px solid rgb(226 232 240); padding: 1rem; }
            :host-context(.dark) .rec-box { border-color: rgb(30 41 59); }
            .rec-v { margin-top: .5rem; font-size: .875rem; font-weight: 600; }`],
})
export class MappingRecordPage {
  private api = inject(MappingFormApi);
  private heading = inject(PageHeading);
  readonly domain = input<string>('');
  readonly level = input<string>('');
  readonly id = input<string>('');
  readonly q = input<string>(); readonly property = input<string>(); readonly is_active = input<string>();
  readonly review_required = input<string>(); readonly unmapped = input<string>();
  readonly data = signal<MappingRecord | null>(null);

  constructor() {
    effect(() => {
      const domain = this.domain(), level = this.level(), id = Number(this.id());
      const query = listQuery({ q: this.q(), property: this.property(), is_active: this.is_active(),
                                review_required: this.review_required(), unmapped: this.unmapped() });
      untracked(() => this.api.record(domain, level, id, query).subscribe(d => {
        this.data.set(d);
        this.heading.set(d.code, d.name || (d.level === 'detail' ? 'No source label' : d.domain.label));
      }));
    });
  }

  path(url: string) { return url.split('?')[0]; }
  params(url: string) { return Object.fromEntries(new URLSearchParams(url.split('?')[1] ?? '')); }
}
