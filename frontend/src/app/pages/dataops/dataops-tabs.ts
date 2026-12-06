import { Component, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';

/** Data Management tabs (templates/dataops/_tabs.html). */
@Component({
  selector: 'app-dataops-tabs',
  imports: [RouterLink],
  template: `
    <nav class="dm-tabs" aria-label="Data operations">
      <a routerLink="/dataops" [class.is-on]="tab() === 'dashboard'"><i class="fas fa-database text-xs"></i> Data Management
        @if (attention()) { <b class="dm-count dm-count-bad" [title]="attention() + ' properties with file problems'"><i class="fas fa-exclamation-triangle"></i> {{ attention() }}</b> }</a>
      <a routerLink="/dataops/requests" [class.is-on]="tab() === 'requests'"><i class="fas fa-sync-alt text-xs"></i> Reload requests
        @if (session.data()?.counts?.dataops_open) { <b class="dm-count">{{ session.data()!.counts.dataops_open }}</b> }</a>
      <a [href]="session.links()['exchange'] ?? '/planning/exchange-rates/'" [class.is-on]="tab() === 'exchange'"><i class="fas fa-coins text-xs"></i> Exchange rates</a>
    </nav>`,
})
export class DataOpsTabs {
  readonly session = inject(SessionStore);
  readonly tab = input.required<string>();
  readonly attention = input(0);
}
