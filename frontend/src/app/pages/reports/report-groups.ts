import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { ReportGroupsData } from '../../core/models';
import { SessionStore } from '../../core/session.store';
import { ReportTile } from './card';

/** Report groups of the working scope (templates/powerbi/group_list.html), with one search for groups and reports. */
@Component({
  selector: 'app-report-groups',
  imports: [RouterLink, ReportTile],
  template: `
    <div class="space-y-4">
      <div class="card">
        <form class="toolbar" (submit)="$event.preventDefault(); search(term())">
          <div class="toolbar-search">
            <i class="fas fa-search" aria-hidden="true"></i>
            <input type="search" placeholder="Search groups and reports" aria-label="Search groups and reports" [value]="term()"
                   (input)="term.set($any($event.target).value)"
                   class="block w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-200 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
          </div>
          @if (q()) { <button type="button" class="btn btn-ghost" title="Clear search" (click)="search('')"><i class="fas fa-times text-xs"></i><span class="hidden sm:inline">Clear</span></button> }
          @if (data(); as d) {
            <span class="toolbar-meta">{{ d.groups.length }} group{{ d.groups.length === 1 ? '' : 's' }}@if (d.q) { · {{ d.reports.length }} report{{ d.reports.length === 1 ? '' : 's' }} }</span>
          }
          <div class="toolbar-actions">
            @for (b of data()?.ribbon ?? []; track b.slug) {
              <a [routerLink]="['/reports/groups', b.slug]" class="btn btn-secondary"><i class="fas" [class]="b.icon"></i> {{ b.name }}</a>
            }
            @if (session.user()?.is_site_owner) {
              <a routerLink="/report-admin" class="btn btn-secondary" title="Create and edit report groups and reports"><i class="fas fa-folder-open"></i> Reports &amp; groups</a>
              <a routerLink="/subscriptions" class="btn btn-secondary" title="Which properties see which report groups"><i class="fas fa-key"></i> Subscriptions</a>
            }
          </div>
        </form>
        @if (data()?.q && data()!.reports.length) {
          <div class="report-hits">
            @for (r of data()!.reports; track r.slug) {
              <a [routerLink]="['/reports/reports', r.slug]" class="report-hit"><i class="fas fa-chart-line text-[11px] text-slate-400"></i> <span class="font-medium">{{ r.name }}</span> <span class="text-xs text-slate-500">· {{ r.group.name }}</span></a>
            }
          </div>
        }
      </div>
      <div class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3" [class.opacity-60]="loading()">
        @for (g of data()?.groups ?? []; track g.slug) {
          <app-report-tile [link]="'/reports/groups/' + g.slug" [name]="g.name" [description]="g.description" [category]="g.category" [icon]="g.icon" [color]="g.color" [count]="g.reports" />
        } @empty {
          @if (data()) {
            <div class="rounded-xl border border-dashed border-slate-300 bg-white px-4 py-8 text-center md:col-span-2 xl:col-span-3 dark:border-slate-700 dark:bg-slate-900">
              <p class="text-lg font-semibold">No report groups</p>
              <p class="mt-2 text-sm text-slate-500 dark:text-slate-400">Assign report groups to properties or seed demo Power BI metadata.</p>
            </div>
          }
        }
      </div>
    </div>`,
})
export class ReportGroupsPage {
  private api = inject(ApiService);
  private router = inject(Router);
  readonly session = inject(SessionStore);
  readonly q = input<string>();          // ?q= (router input binding)
  readonly term = signal('');
  readonly data = signal<ReportGroupsData | null>(null);
  readonly loading = signal(false);

  constructor() {
    effect(() => {
      const q = this.q() ?? '';
      this.session.scopeVersion();
      untracked(() => {
        this.term.set(q);
        this.loading.set(true);
        this.api.reportGroups(q).subscribe({ next: d => { this.data.set(d); this.loading.set(false); }, error: () => this.loading.set(false) });
      });
    });
  }

  search(q: string) { this.router.navigate([], { queryParams: { q: q.trim() || null } }); }
}
