import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';

export interface UsageReport {
  days: number;
  periods: { days: number; label: string }[];
  user: { id: number; name: string; email: string } | null;
  totals: { views: number; active_users: number; users: number; signins: number; failed: number };
  bucket: 'day' | 'week' | 'month';
  series: { date: string; views: number; users: number; signins: number; views_pct: number }[];
  areas: { area: string; n: number; u: number; share: number; pct: number }[];
  pages: { path: string; view_name: string; area: string; n: number; u: number; pct: number }[];
  reports: { name: string; slug: string; opens: number; failed: number; users: number; last: string }[];
  people: { id: number; name: string; email: string; role: string; views: number; signins: number; failed: number; last_seen: string | null }[];
  recent_signins: { at: string; name: string; user_id: number | null; success: boolean; ip: string; browser: string }[];
}

/** Usage report (apps/usage, GET /api/app/usage/): Owners and Admins see who uses the portal, which areas, pages and
 *  reports, and the sign-ins. ?days= picks the period, ?user= narrows it to one user. */
@Component({
  selector: 'app-usage',
  imports: [DatePipe, DecimalPipe, RouterLink],
  template: `
    @let d = data();
    @if (error()) {
      <div class="card p-6 text-slate-600 dark:text-slate-300"><i class="fas fa-lock mr-2"></i>{{ error() }}</div>
    } @else if (d) {
      <div class="card">
        <div class="toolbar">
          <div class="dm-window">
            @for (p of d.periods; track p.days) {
              <a href="" (click)="$event.preventDefault(); go(p.days, d.user?.id ?? null)" [class.is-on]="d.days === p.days">{{ p.label }}</a>
            }
          </div>
          @if (d.user) {
            <div class="toolbar-actions">
              <span class="text-sm text-slate-600 dark:text-slate-300"><i class="fas fa-user mr-1"></i>{{ d.user.name }}</span>
              <a href="" class="btn btn-secondary btn-sm" (click)="$event.preventDefault(); go(d.days, null)"><i class="fas fa-times"></i> All users</a>
            </div>
          }
        </div>
      </div>

      <div class="dm-tiles mt-4">
        <div class="dm-tile"><span>Page views</span><strong>{{ d.totals.views | number }}</strong><em>pages opened</em></div>
        <div class="dm-tile"><span>Active users</span><strong>{{ d.totals.active_users | number }}@if (!d.user) { <small class="text-sm font-normal text-slate-500"> / {{ d.totals.users | number }}</small> }</strong><em>opened at least one page</em></div>
        <div class="dm-tile"><span>Sign-ins</span><strong>{{ d.totals.signins | number }}</strong><em>successful</em></div>
        <div class="dm-tile" [class.is-bad]="d.totals.failed"><span>Failed sign-ins</span><strong>{{ d.totals.failed | number }}</strong><em>wrong name or password</em></div>
      </div>

      <div class="card mt-4 p-5">
        <div class="mb-3 flex items-center justify-between">
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Page views per {{ d.bucket }}</h2>
          <span class="text-xs text-slate-500">Hover a bar for its figures</span>
        </div>
        <div class="flex h-40 items-end gap-1">
          @for (r of d.series; track r.date) {
            <div class="group relative flex h-full flex-1 items-end" [title]="(r.date | date: d.bucket === 'month' ? 'MMM y' : 'EEE dd MMM') + ': ' + r.views + ' views, ' + r.users + ' users, ' + r.signins + ' sign-ins'">
              <div class="w-full rounded-t bg-brand-500/80 transition group-hover:bg-brand-600 dark:bg-brand-400/70" [style.height.%]="r.views ? (r.views_pct < 2 ? 2 : r.views_pct) : 0"></div>
            </div>
          }
        </div>
        <div class="mt-1 flex justify-between text-xs text-slate-500">
          <span>{{ d.series[0]?.date | date: 'dd MMM y' }}</span><span>{{ d.series[d.series.length - 1]?.date | date: 'dd MMM y' }}</span>
        </div>
      </div>

      <div class="mt-4 grid gap-4 lg:grid-cols-2">
        <div class="card p-5">
          <h2 class="mb-3 text-sm font-semibold text-slate-900 dark:text-white">Areas of the portal</h2>
          @for (a of d.areas; track a.area) {
            <div class="mb-2">
              <div class="flex justify-between text-sm"><span class="text-slate-700 dark:text-slate-200">{{ a.area }}</span>
                <span class="text-slate-500">{{ a.n | number }} views · {{ a.u }} user{{ a.u === 1 ? '' : 's' }} · {{ a.share }}%</span></div>
              <div class="mt-1 h-2 rounded-full bg-slate-100 dark:bg-slate-800"><div class="h-2 rounded-full bg-brand-500" [style.width.%]="a.pct"></div></div>
            </div>
          } @empty { <p class="text-sm text-slate-500">No page views in this period.</p> }
        </div>
        <div class="card p-5">
          <h2 class="mb-3 text-sm font-semibold text-slate-900 dark:text-white">Reports opened</h2>
          @for (r of d.reports; track r.slug) {
            <div class="flex items-center justify-between border-b border-slate-100 py-2 text-sm last:border-0 dark:border-slate-800">
              <a class="link truncate" [routerLink]="['/reports/reports', r.slug]">{{ r.name }}</a>
              <span class="shrink-0 pl-3 text-slate-500">{{ r.opens | number }} opens · {{ r.users }} user{{ r.users === 1 ? '' : 's' }}@if (r.failed) { · <span class="text-rose-600">{{ r.failed }} failed</span> }</span>
            </div>
          } @empty { <p class="text-sm text-slate-500">No report opened in this period.</p> }
        </div>
      </div>

      @if (!d.user) {
        <div class="card mt-4">
          <div class="toolbar"><h2 class="text-sm font-semibold text-slate-900 dark:text-white">Users</h2></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>User</th><th>Role</th><th class="text-right">Page views</th><th class="text-right">Sign-ins</th><th class="text-right">Failed</th><th>Last seen</th></tr></thead>
              <tbody>
                @for (p of d.people; track p.id) {
                  <tr>
                    <td><a href="" class="link font-medium" (click)="$event.preventDefault(); go(d.days, p.id)">{{ p.name }}</a><br><span class="text-xs text-slate-500">{{ p.email }}</span></td>
                    <td class="text-sm">{{ p.role }}</td>
                    <td class="text-right">{{ p.views | number }}</td>
                    <td class="text-right">{{ p.signins | number }}</td>
                    <td class="text-right">@if (p.failed) { <span class="badge badge-danger">{{ p.failed }}</span> } @else { 0 }</td>
                    <td class="text-sm">{{ p.last_seen ? (p.last_seen | date: 'dd MMM y HH:mm') : '—' }}</td>
                  </tr>
                } @empty { <tr><td colspan="6" class="py-8 text-center text-slate-500">No user.</td></tr> }
              </tbody>
            </table>
          </div>
        </div>
      }

      <div class="mt-4 grid gap-4 lg:grid-cols-2">
        <div class="card">
          <div class="toolbar"><h2 class="text-sm font-semibold text-slate-900 dark:text-white">Most opened pages</h2></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Page</th><th>Area</th><th class="text-right">Views</th><th class="text-right">Users</th></tr></thead>
              <tbody>
                @for (p of d.pages; track p.path) {
                  <tr><td class="max-w-xs truncate font-mono text-xs" [title]="p.path">{{ p.path }}</td><td class="text-sm">{{ p.area }}</td>
                    <td class="text-right">{{ p.n | number }}</td><td class="text-right">{{ p.u }}</td></tr>
                } @empty { <tr><td colspan="4" class="py-8 text-center text-slate-500">No page views in this period.</td></tr> }
              </tbody>
            </table>
          </div>
        </div>
        <div class="card">
          <div class="toolbar"><h2 class="text-sm font-semibold text-slate-900 dark:text-white">Latest sign-ins</h2></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>When</th><th>User</th><th>Result</th><th>From</th></tr></thead>
              <tbody>
                @for (s of d.recent_signins; track $index) {
                  <tr><td class="text-sm">{{ s.at | date: 'dd MMM HH:mm' }}</td><td class="text-sm">{{ s.name || '—' }}</td>
                    <td><span class="badge" [class]="s.success ? 'badge-success' : 'badge-danger'">{{ s.success ? 'Signed in' : 'Failed' }}</span></td>
                    <td class="text-xs text-slate-500">{{ s.browser }}@if (s.ip) {<br>{{ s.ip }}}</td></tr>
                } @empty { <tr><td colspan="4" class="py-8 text-center text-slate-500">No sign-in in this period.</td></tr> }
              </tbody>
            </table>
          </div>
        </div>
      </div>
    }`,
})
export class UsagePage {
  private http = inject(HttpClient);
  private router = inject(Router);
  readonly days = input<string>();
  readonly user = input<string>();
  readonly data = signal<UsageReport | null>(null);
  readonly error = signal('');

  constructor() {
    effect(() => {
      const params: Record<string, string> = { days: this.days() || '30' };
      if (this.user()) params['user'] = this.user()!;
      untracked(() => this.http.get<UsageReport>('/api/app/usage/', { params }).subscribe({
        next: d => { this.error.set(''); this.data.set(d); },
        error: e => this.error.set(e?.error?.detail || 'The usage report could not be loaded.'),
      }));
    });
  }

  go(days: number, user: number | null) {
    this.router.navigate([], { queryParams: { days: days === 30 ? null : days, user } });
  }
}
