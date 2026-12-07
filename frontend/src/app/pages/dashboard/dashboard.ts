import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe, NgTemplateOutlet } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { DashboardData } from '../../core/models';
import { SessionStore } from '../../core/session.store';
import { KpiCardComponent } from './kpi-card';
import { GoLink } from '../../shared/go-link';

/** The Dashboard (templates/analytics/metrics.html): room revenue / RevPAR, business volume and room rate for the
 *  working scope, then Apps, Mappings & settings and Data management. Period and dates live in the URL
 *  (?period=YTD or ?start_date=&end_date=), so links and the Back button work; changing them reloads only the data. */
@Component({
  selector: 'app-dashboard',
  imports: [DatePipe, NgTemplateOutlet, RouterLink, KpiCardComponent, GoLink],
  templateUrl: './dashboard.html',
})
export class DashboardPage {
  private api = inject(ApiService);
  private router = inject(Router);
  readonly session = inject(SessionStore);

  // Query parameters, bound by the router (withComponentInputBinding).
  readonly period = input<string>();
  readonly start_date = input<string>();
  readonly end_date = input<string>();
  readonly property = input<string>();

  readonly data = signal<DashboardData | null>(null);
  readonly loading = signal(true);
  readonly failed = signal(false);
  readonly from = signal('');
  readonly to = signal('');

  readonly behindLabel = (behind: number | null) =>
    behind === null ? 'No data' : behind <= 0 ? 'Up to date' : `${behind} day${behind === 1 ? '' : 's'} behind`;
  readonly someLater = computed(() => {
    const d = this.data();
    return !!d?.data_as_of && !!d.data_as_of_latest && d.data_as_of !== d.data_as_of_latest;
  });

  constructor() {
    effect(() => {
      // Reload when the URL's period/dates/property change, or the scope is switched in the header.
      const query = { period: this.period(), start_date: this.start_date(), end_date: this.end_date(), property: this.property() };
      this.session.scopeVersion();
      untracked(() => this.load(query));
    });
  }

  private load(query: Record<string, string | undefined>) {
    this.loading.set(true);
    this.failed.set(false);
    this.api.dashboard(query).subscribe({
      next: d => { this.data.set(d); this.from.set(d.start_date); this.to.set(d.end_date); this.loading.set(false); },
      error: () => { this.failed.set(true); this.loading.set(false); },
    });
  }

  setPeriod(period: string) {
    this.router.navigate([], { queryParams: { period, start_date: null, end_date: null }, queryParamsHandling: 'merge' });
  }

  applyRange(event: Event) {
    event.preventDefault();
    if (!this.from() || !this.to()) return;
    this.router.navigate([], { queryParams: { start_date: this.from(), end_date: this.to(), period: null }, queryParamsHandling: 'merge' });
  }

  plural(n: number, one: string, many: string) { return n === 1 ? one : many; }
}
