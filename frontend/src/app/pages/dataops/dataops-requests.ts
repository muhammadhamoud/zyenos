import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { Pager } from '../../shared/pager';
import { DataOpsApi } from './dataops.api';
import { DataOpsRequests } from './dataops.models';
import { DataOpsTabs } from './dataops-tabs';

/** Reload requests (templates/dataops/requests.html). */
@Component({
  selector: 'app-dataops-requests',
  imports: [DatePipe, RouterLink, Pager, DataOpsTabs],
  template: `
    @let d = data();
    <app-dataops-tabs tab="requests" />
    <div class="card mt-4">
      <div class="toolbar">
        <div class="dm-window">
          @for (s of d?.statuses ?? []; track s.value) { <a href="" (click)="$event.preventDefault(); go(s.value, 1)" [class.is-on]="d?.status === s.value">{{ s.label }}</a> }
          <a href="" (click)="$event.preventDefault(); go('all', 1)" [class.is-on]="d?.status === 'all'">All</a>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Property</th><th>Day</th><th>Status</th><th>Requested</th><th>Message</th><th>Outcome</th></tr></thead>
          <tbody>
            @for (r of d?.items ?? []; track r.id) {
              <tr>
                <td class="font-medium">{{ r.property.name }}</td>
                <td><a class="link" [routerLink]="['/dataops/days', r.property.id, r.business_date]">{{ r.business_date | date: 'EEE dd MMM y' }}</a></td>
                <td><span class="badge" [class]="r.status === 'open' ? 'badge-warning' : r.status === 'done' ? 'badge-success' : 'badge-info'">{{ r.status_label }}</span></td>
                <td class="text-xs">{{ r.requested_by || '—' }}<br>{{ r.created_at | date: 'dd MMM HH:mm' }}</td>
                <td class="text-sm">{{ r.message || '—' }}</td>
                <td class="text-xs">@if (r.resolved_at) { {{ r.resolved_by }}, {{ r.resolved_at | date: 'dd MMM HH:mm' }}@if (r.resolution_note) {<br>{{ r.resolution_note }}} } @else { — }</td>
              </tr>
            } @empty { @if (d) { <tr><td colspan="6" class="py-8 text-center text-slate-500">No request.</td></tr> } }
          </tbody>
        </table>
      </div>
    </div>
    <div class="mt-4"><app-pager [info]="d?.page" (go)="go(d?.status ?? 'open', $event)" /></div>`,
})
export class DataOpsRequestsPage {
  private api = inject(DataOpsApi);
  private router = inject(Router);
  readonly status = input<string>();
  readonly page = input<string>();
  readonly data = signal<DataOpsRequests | null>(null);

  constructor() {
    effect(() => {
      const status = this.status() || 'open', page = Number(this.page() || 1);
      untracked(() => this.api.requests(status, page).subscribe(d => this.data.set(d)));
    });
  }

  go(status: string, page: number) { this.router.navigate([], { queryParams: { status: status === 'open' ? null : status, page: page > 1 ? page : null } }); }
}
