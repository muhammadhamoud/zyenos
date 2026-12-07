import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { PageInfo } from '../../core/models';
import { askConfirm } from '../../shared/confirm';
import { Pager } from '../../shared/pager';
import { Snackbar } from '../../shared/snackbar';

interface SubGroup { id: number; name: string; icon: string; color: string; is_active: boolean; reports: number; org_on: boolean; org_count: number; }
interface SubProperty { id: number; name: string; resort: string; is_active: boolean; on: number[]; left_out: number[]; }
interface SubData {
  groups: SubGroup[]; organizations: { id: number; name: string; properties: number }[];
  organization: { id: number; name: string; properties: number } | null; q: string;
  properties: SubProperty[]; page: PageInfo;
}

/** Subscriptions (site owner, account menu): which properties see which report groups. The organization row
 *  subscribes all its properties, also those added later; a property unticked under it stays left out.
 *  Rules: apps/powerbi/embedded/subscriptions.py. */
@Component({
  selector: 'app-subscriptions',
  imports: [Pager, RouterLink],
  template: `
    @let d = data();
    <div class="card">
      <div class="toolbar">
        <div class="flex flex-wrap items-center gap-2">
          <select class="field w-72" aria-label="Organization" (change)="go({ organization: $any($event.target).value, q: null, page: null })">
            @for (o of d?.organizations ?? []; track o.id) {
              <option [value]="o.id" [selected]="o.id === d?.organization?.id">{{ o.name }} ({{ o.properties }})</option>
            }
          </select>
          <input type="search" class="field w-64" placeholder="Find a property" [value]="d?.q ?? ''"
                 (keydown.enter)="go({ q: $any($event.target).value || null, page: null })" (search)="go({ q: $any($event.target).value || null, page: null })">
        </div>
        <div class="toolbar-actions text-xs text-slate-500">
          <span><i class="fas fa-check-square text-brand-600"></i> access</span>
          <span><i class="fas fa-square text-amber-400"></i> left out of the organization's subscription</span>
          <a routerLink="/report-admin" class="btn btn-secondary btn-sm"><i class="fas fa-folder-open"></i> Reports & groups</a>
        </div>
      </div>

      @if (d && !d.groups.length) {
        <p class="p-6 text-sm text-slate-500">No report group yet: create one on <a routerLink="/report-admin" class="link">Reports & groups</a>.</p>
      } @else if (d && !d.organization) {
        <p class="p-6 text-sm text-slate-500">No organization yet.</p>
      } @else if (d) {
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th class="sticky left-0 z-10 bg-white dark:bg-slate-900 min-w-80 align-bottom">Property <span class="ml-1 font-normal normal-case text-slate-400">· set a whole row with All, Default or None</span></th>
                @for (g of d.groups; track g.id) {
                  <th class="min-w-24 text-center align-bottom" [title]="g.name + ': ' + g.reports + ' report(s)'">
                    <span class="flex flex-col items-center gap-1 normal-case tracking-normal">
                      <i class="fas" [class]="g.icon + ' text-' + g.color + '-600 dark:text-' + g.color + '-400'"></i>
                      <span class="line-clamp-2 w-24 whitespace-normal text-[11px] leading-tight" [class.line-through]="!g.is_active">{{ g.name }}</span>
                      <span class="text-[10px] font-normal text-slate-400">{{ g.reports }} report{{ g.reports === 1 ? '' : 's' }}</span>
                    </span>
                  </th>
                }
              </tr>
            </thead>
            <tbody>
              <tr class="bg-slate-50 dark:bg-slate-800/60">
                <td class="sticky left-0 z-10 bg-slate-50 dark:bg-slate-800"><span class="font-semibold">{{ d.organization!.name }}</span><br>
                  <span class="text-xs text-slate-500">Whole organization: all {{ d.organization!.properties }} properties, and new ones</span></td>
                @for (g of d.groups; track g.id) {
                  <td class="text-center">
                    <input type="checkbox" class="h-4 w-4 accent-brand-600" [checked]="g.org_on" [disabled]="busy()"
                           [title]="(g.org_on ? 'Subscribed' : 'Not subscribed') + ' · ' + g.org_count + ' of ' + d.organization!.properties + ' properties have access'"
                           (change)="toggleOrg(g, $any($event.target))">
                    <div class="text-[11px] text-slate-500">{{ g.org_count }}/{{ d.organization!.properties }}</div>
                  </td>
                }
              </tr>
              @for (p of d.properties; track p.id) {
                <tr>
                  <td class="sticky left-0 z-10 bg-white dark:bg-slate-900">
                    <div class="flex items-center justify-between gap-3">
                      <span class="min-w-0"><span class="font-medium" [class.text-slate-400]="!p.is_active">{{ p.name }}</span>
                        @if (p.resort) { <code class="ml-1 text-xs text-slate-500">{{ p.resort }}</code> }
                        @if (!p.is_active) { <span class="badge badge-warning ml-1">Inactive</span> }</span>
                      <span class="inline-flex shrink-0 overflow-hidden rounded-lg border border-slate-200 text-[11px] dark:border-slate-700">
                        <button type="button" class="px-2 py-1 hover:bg-slate-100 dark:hover:bg-slate-800" title="Every report group" [disabled]="busy()" (click)="setAll(p, 'all')">All</button>
                        <button type="button" class="border-l border-slate-200 px-2 py-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800" title="The organization's subscriptions (clears left out)" [disabled]="busy()" (click)="setAll(p, 'default')">Default</button>
                        <button type="button" class="border-l border-slate-200 px-2 py-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800" title="No report group" [disabled]="busy()" (click)="setAll(p, 'none')">None</button>
                      </span>
                    </div>
                  </td>
                  @for (g of d.groups; track g.id) {
                    @let left = p.left_out.includes(g.id);
                    <td [class]="left ? 'text-center bg-amber-50 dark:bg-amber-500/10' : 'text-center'">
                      <input type="checkbox" class="h-4 w-4 accent-brand-600" [checked]="p.on.includes(g.id)"
                             [title]="left ? 'Left out: the organization subscribes, this property does not' : g.name"
                             (change)="toggle(p, g, $any($event.target).checked)">
                    </td>
                  }
                </tr>
              } @empty { <tr><td [attr.colspan]="d.groups.length + 1" class="py-8 text-center text-slate-500">No property.</td></tr> }
            </tbody>
          </table>
        </div>
      }
    </div>
    <div class="mt-4"><app-pager [info]="d?.page" (go)="go({ page: $event > 1 ? $event + '' : null })" /></div>`,
})
export class SubscriptionsPage {
  private http = inject(HttpClient);
  private router = inject(Router);
  private snack = inject(Snackbar);
  private session = inject(SessionStore);
  readonly organization = input<string>();
  readonly q = input<string>();
  readonly page = input<string>();
  readonly data = signal<SubData | null>(null);
  readonly busy = signal(false);

  constructor() {
    effect(() => { const params = this.params(); untracked(() => this.load(params)); });
  }

  private params(): Record<string, string> {
    const p: Record<string, string> = {};
    if (this.organization()) p['organization'] = this.organization()!;
    if (this.q()) p['q'] = this.q()!;
    if (this.page()) p['page'] = this.page()!;
    return p;
  }

  load(params = this.params()) { this.http.get<SubData>('/api/app/subscriptions/', { params }).subscribe(d => this.data.set(d)); }

  go(query: Record<string, string | null>) { this.router.navigate([], { queryParams: query, queryParamsHandling: 'merge' }); }

  toggle(p: SubProperty, g: SubGroup, on: boolean) {
    this.http.post<{ message: string }>('/api/app/subscriptions/property/', { property: p.id, group: g.id, on }).subscribe({
      next: r => { this.snack.success(r.message); this.load(); this.session.refreshScope(); },
      error: () => { this.snack.show('Not saved.', 'error'); this.load(); },
    });
  }

  async setAll(p: SubProperty, mode: 'all' | 'default' | 'none') {
    if (mode === 'none' && !await askConfirm({ title: 'Remove every report group', message: `Remove all report groups from ${p.name}?`, ok: 'Remove', tone: 'danger' })) return;
    this.busy.set(true);
    this.http.post<{ message: string }>('/api/app/subscriptions/property-all/', { property: p.id, mode }).subscribe({
      next: r => { this.busy.set(false); this.snack.success(r.message); this.load(); this.session.refreshScope(); },
      error: () => { this.busy.set(false); this.snack.show('Not saved.', 'error'); this.load(); },
    });
  }

  async toggleOrg(g: SubGroup, box: HTMLInputElement) {
    const org = this.data()!.organization!, on = box.checked;
    const ok = await askConfirm(on
      ? { title: 'Subscribe the organization', message: `Give "${g.name}" to every property of ${org.name}, and to properties added later? Properties you left out stay left out.`, ok: 'Subscribe' }
      : { title: 'End the subscription', message: `Remove "${g.name}" from all ${org.name} properties? Single properties can be ticked again afterwards.`, ok: 'Remove', tone: 'danger' });
    if (!ok) { box.checked = !on; return; }
    this.busy.set(true);
    this.http.post<{ message: string }>('/api/app/subscriptions/organization/', { organization: org.id, group: g.id, on }).subscribe({
      next: r => { this.busy.set(false); this.snack.success(r.message); this.load(); this.session.refreshScope(); },
      error: () => { this.busy.set(false); this.snack.show('Not saved.', 'error'); this.load(); },
    });
  }
}
