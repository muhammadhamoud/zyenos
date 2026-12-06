import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { Pager } from '../../shared/pager';
import { TimeAgoPipe } from '../../shared/time-ago';
import { HelpApi } from './help.api';
import { HelpTickets } from './help.models';
import { HelpTabs } from './help-tabs';

/** Support tickets (templates/helpcenter/tickets.html): open / done / all, search, "assigned to me" for support. */
@Component({
  selector: 'app-help-tickets',
  imports: [RouterLink, HelpTabs, Pager, TimeAgoPipe],
  template: `
    @let d = data();
    <app-help-tabs tab="tickets" />
    <div class="card mt-4">
      <form class="toolbar help-filter" (submit)="$event.preventDefault(); apply({ q: term() || null, page: null })">
        <div class="db-seg">
          @for (s of states; track s.key) {
            <a href="" (click)="$event.preventDefault(); apply({ state: s.key, page: null })" [class.is-active]="(d?.state ?? 'active') === s.key">{{ s.label }} ({{ d?.counts?.[s.key] ?? 0 }})</a>
          }
        </div>
        <div class="toolbar-search"><i class="fas fa-search"></i><input class="field w-full" type="search" [placeholder]="'Subject, HC-number' + (d?.is_support ? ' or requester' : '')" [value]="term()" (input)="term.set($any($event.target).value)"></div>
        @if (d?.is_support) { <label class="help-inline-check"><input type="checkbox" [checked]="d!.mine" (change)="apply({ mine: $any($event.target).checked ? '1' : null, page: null })"> Assigned to me</label> }
        <a routerLink="/help/tickets/new" class="btn btn-primary btn-sm ml-auto"><i class="fas fa-plus"></i> New ticket</a>
      </form>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Ticket</th><th>Status</th><th>Priority</th>@if (d?.is_support) { <th>Requester</th><th>Assigned</th> }<th>Property</th><th class="text-right">Messages</th><th>Last activity</th></tr></thead>
          <tbody>
            @for (t of d?.items ?? []; track t.id) {
              <tr>
                <td class="help-ticket-cell"><a class="link font-medium" [routerLink]="['/help/tickets', t.id]">{{ t.subject }}</a><p class="help-cell-sub">{{ t.number }} · {{ t.category_label }}</p></td>
                <td><span class="help-status" [class]="'help-status-' + t.status">{{ t.status_label }}</span></td>
                <td><span class="help-prio" [class]="'help-prio-' + t.priority">{{ t.priority_label }}</span></td>
                @if (d!.is_support) {
                  <td class="text-sm">{{ t.requester }}</td>
                  <td class="text-sm">@if (t.assignee) { {{ t.assignee }} } @else { <span class="help-muted">—</span> }</td>
                }
                <td class="text-sm">{{ t.property || '—' }}</td>
                <td class="text-right tabular-nums">{{ t.replies }}</td>
                <td class="text-xs help-muted whitespace-nowrap">{{ t.last_activity_at | timeAgo }}</td>
              </tr>
            } @empty {
              @if (d) { <tr><td colspan="9" class="py-10 text-center help-muted"><i class="fas fa-inbox text-2xl"></i><br>No ticket here. <a class="link" routerLink="/help/tickets/new">Open one</a> when you need help.</td></tr> }
            }
          </tbody>
        </table>
      </div>
    </div>
    <div class="mt-4"><app-pager [info]="d?.page" (go)="apply({ page: $event > 1 ? $event + '' : null })" /></div>`,
})
export class HelpTicketsPage {
  private api = inject(HelpApi);
  private router = inject(Router);
  readonly state = input<string>();
  readonly q = input<string>();
  readonly mine = input<string>();
  readonly page = input<string>();
  readonly term = signal('');
  readonly data = signal<HelpTickets | null>(null);
  readonly states = [{ key: 'active', label: 'Open' }, { key: 'done', label: 'Done' }, { key: 'all', label: 'All' }] as const;

  constructor() {
    effect(() => {
      const query = { state: this.state(), q: this.q(), mine: this.mine(), page: this.page() };
      untracked(() => { this.term.set(query.q ?? ''); this.api.tickets(query).subscribe(d => this.data.set(d)); });
    });
  }

  apply(change: Record<string, string | null>) { this.router.navigate([], { queryParams: change, queryParamsHandling: 'merge' }); }
}
