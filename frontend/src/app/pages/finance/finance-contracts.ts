import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { Pager } from '../../shared/pager';
import { Snackbar } from '../../shared/snackbar';
import { PageInfo } from '../../core/models';
import { askConfirm } from '../../shared/confirm';
import { FinanceTabs } from './finance-tabs';
import { Choice, ContractRow, FinanceApi, STATUS_BADGE } from './finance.api';

/** Contracts (site owner): one per organization agreement; a new one starts as a draft. */
@Component({
  selector: 'app-finance-contracts',
  imports: [FinanceTabs, RouterLink, DatePipe, Pager],
  template: `
    <app-finance-tabs tab="contracts" />
    <div class="card mt-4">
      <div class="toolbar">
        <div class="flex flex-wrap items-center gap-2">
          <select class="field w-48" (change)="go({ status: $any($event.target).value })" aria-label="Status">
            <option value="">Every status</option>
            @for (s of statuses(); track s.value) { <option [value]="s.value" [selected]="s.value === status()">{{ s.label }}</option> }
          </select>
          <input class="field w-56" type="search" placeholder="Number, organization" [value]="q() ?? ''" (keydown.enter)="go({ q: $any($event.target).value })">
        </div>
        <div class="toolbar-actions">
          <select class="field w-64" #org aria-label="Organization for a new contract">
            @for (o of orgs(); track o.id) { <option [value]="o.id">{{ o.name }} ({{ o.properties }})</option> }
          </select>
          <button type="button" class="btn btn-primary btn-sm" [disabled]="busy() || !orgs().length" (click)="create(+org.value)"><i class="fas fa-plus"></i> New contract</button>
        </div>
      </div>
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>Contract</th><th>Organization</th><th>Billing</th><th class="text-right">Subscriptions</th><th>Term</th><th>Next invoice</th><th>Status</th><th></th></tr></thead>
        <tbody>
          @for (c of rows(); track c.id) {
            <tr>
              <td><a [routerLink]="['/finance/contracts', c.id]" class="link font-medium">{{ c.number }}</a><br><span class="text-xs text-slate-500">{{ c.title }}</span></td>
              <td>{{ c.organization }}</td>
              <td class="text-sm">{{ c.billing_label }} · {{ c.currency }}</td>
              <td class="text-right">{{ c.lines }}</td>
              <td class="whitespace-nowrap text-sm">{{ c.starts_on ? (c.starts_on | date: 'd MMM y') : 'On signature' }}@if (c.ends_on) { – {{ c.ends_on | date: 'd MMM y' }} }
                @if (c.auto_renew) { <i class="fas fa-redo ml-1 text-xs text-slate-400" title="Renews by itself"></i> }</td>
              <td class="whitespace-nowrap">{{ c.next_invoice_on ? (c.next_invoice_on | date: 'd MMM y') : '–' }}</td>
              <td><span class="badge" [class]="badge(c.status)">{{ c.status_label }}</span></td>
              <td class="text-right">@if (c.status === 'draft' || c.status === 'cancelled') { <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" title="Delete {{ c.number }}" (click)="remove(c)"><i class="fas fa-trash"></i></button> }</td>
            </tr>
          } @empty { <tr><td colspan="8" class="text-center text-slate-500">No contract yet: choose an organization and press <b>New contract</b>.</td></tr> }
        </tbody>
      </table></div>
      <div class="px-5 py-3"><app-pager [info]="page()" (go)="go({ page: '' + $event })" /></div>
    </div>`,
})
export class FinanceContractsPage {
  private api = inject(FinanceApi);
  private router = inject(Router);
  private snack = inject(Snackbar);
  readonly status = input<string>();
  readonly q = input<string>();
  readonly pageNo = input<string>(undefined, { alias: 'page' });
  readonly rows = signal<ContractRow[]>([]);
  readonly page = signal<PageInfo | null>(null);
  readonly statuses = signal<Choice[]>([]);
  readonly orgs = signal<{ id: number; name: string; properties: number }[]>([]);
  readonly busy = signal(false);

  constructor() {
    effect(() => {
      const params: Record<string, string> = {};
      const v = { status: this.status(), q: this.q(), page: this.pageNo() };
      Object.entries(v).forEach(([k, x]) => { if (x) params[k] = x; });
      untracked(() => this.load(params));
    });
  }
  private params: Record<string, string> = {};
  load(params = this.params) {
    this.params = params;
    this.api.contracts(params).subscribe(d => {
      this.rows.set(d.contracts); this.page.set(d.page); this.statuses.set(d.statuses); this.orgs.set(d.organizations);
    });
  }
  async remove(c: ContractRow) {
    if (!await askConfirm({ title: 'Delete contract', message: `Delete ${c.number} (${c.status_label.toLowerCase()}) for good, with its subscriptions, fees and history?`, ok: 'Delete', tone: 'danger' })) return;
    this.api.deleteContract(c.id).subscribe({
      next: r => { this.snack.success(r.message); this.load(); },
      error: (e: HttpErrorResponse) => this.snack.error(e.error?.detail ?? 'Not deleted.'),
    });
  }
  badge(s: string) { return STATUS_BADGE[s] ?? 'badge'; }
  go(change: Record<string, string>) { this.router.navigate([], { queryParams: { page: null, ...change }, queryParamsHandling: 'merge' }); }
  create(organization: number) {
    this.busy.set(true);
    this.api.newContract(organization).subscribe({
      next: r => { this.busy.set(false); this.snack.success(r.message); this.router.navigate(['/finance/contracts', r.id]); },
      error: (e: HttpErrorResponse) => { this.busy.set(false); this.snack.error(e.error?.detail ?? 'Not created.'); },
    });
  }
}
