import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { TimeAgoPipe } from '../../shared/time-ago';
import { DataOpsApi } from './dataops.api';
import { DataOpsOverview } from './dataops.models';
import { DataOpsTabs } from './dataops-tabs';

/** Data Management (templates/dataops/dashboard.html): every property of the scope, day by day. */
@Component({
  selector: 'app-dataops-overview',
  imports: [DatePipe, RouterLink, DataOpsTabs, TimeAgoPipe],
  templateUrl: './dataops-overview.html',
})
export class DataOpsOverviewPage {
  private api = inject(DataOpsApi);
  private router = inject(Router);
  private session = inject(SessionStore);
  readonly days = input<string>();
  readonly data = signal<DataOpsOverview | null>(null);
  readonly loading = signal(false);
  readonly attentionRows = computed(() => this.data()?.rows.filter(r => r.attention.length) ?? []);

  constructor() {
    effect(() => {
      const days = Number(this.days() || 14);
      this.session.scopeVersion();
      untracked(() => {
        this.loading.set(true);
        this.api.overview(days).subscribe({ next: d => { this.data.set(d); this.loading.set(false); }, error: () => this.loading.set(false) });
      });
    });
  }

  setDays(days: number) { this.router.navigate([], { queryParams: { days: days === 14 ? null : days } }); }
  dayLink(pk: number, date: string) { return ['/dataops/days', pk, date]; }
}
