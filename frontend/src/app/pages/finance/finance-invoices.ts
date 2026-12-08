import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { Pager } from '../../shared/pager';
import { Snackbar } from '../../shared/snackbar';
import { PageInfo } from '../../core/models';
import { FinanceTabs } from './finance-tabs';
import { Choice, FinanceApi, InvoiceRow, STATUS_BADGE, STATUS_LABEL, localToday, money } from './finance.api';

/** Invoices (site owner): filter by status and organization, search, and start a manual invoice. */
@Component({
  selector: 'app-finance-invoices',
  imports: [FinanceTabs, RouterLink, DatePipe, Pager],
  template: `
    <app-finance-tabs tab="invoices" />
    <div class="card mt-4">
      <div class="toolbar">
        <div class="flex flex-wrap items-center gap-2">
          <select class="field w-48" (change)="go({ status: $any($event.target).value })" aria-label="Status">
            <option value="">Every status</option>
            @for (s of statuses(); track s.value) { <option [value]="s.value" [selected]="s.value === status()">{{ s.label }}</option> }
          </select>
          <select class="field w-56" (change)="go({ organization: $any($event.target).value })" aria-label="Organization">
            <option value="">Every organization</option>
            @for (o of orgs(); track o.id) { <option [value]="o.id" [selected]="'' + o.id === organization()">{{ o.name }}</option> }
          </select>
          <input class="field w-56" type="search" placeholder="Number, organization, property" [value]="q() ?? ''"
                 (keydown.enter)="go({ q: $any($event.target).value })">
        </div>
        <div class="toolbar-actions">
          <select class="field w-56" #org aria-label="Organization for a new invoice">
            @for (o of orgs(); track o.id) { <option [value]="o.id">{{ o.name }}</option> }
          </select>
          <button type="button" class="btn btn-primary btn-sm" [disabled]="busy()" (click)="create(+org.value)"><i class="fas fa-plus"></i> Manual invoice</button>
        </div>
      </div>
      <div class="flex flex-wrap items-end gap-2 border-t border-slate-100 px-5 py-3 text-sm dark:border-slate-800">
        <span class="mr-1 self-center text-xs font-semibold uppercase text-slate-500">For the accountant</span>
        <label class="fx-label">From<input class="field mt-1 w-40" type="date" [value]="from()" (change)="from.set($any($event.target).value)"></label>
        <label class="fx-label">To<input class="field mt-1 w-40" type="date" [value]="to()" (change)="to.set($any($event.target).value)"></label>
        <a class="btn btn-secondary btn-sm" [href]="api.exportUrl(from(), to(), organization() ?? '')" title="Invoices, lines, payments, credit notes and a monthly summary{{ organization() ? ' (this organization)' : '' }}"><i class="fas fa-file-excel"></i> Excel export</a>
        @if (organization()) {
          <a class="btn btn-secondary btn-sm" [href]="api.statementUrl(+organization()!, from(), to())" target="_blank" rel="noopener"><i class="fas fa-file-alt"></i> Statement of account</a>
        } @else { <span class="self-center text-xs text-slate-500">Choose an organization above for its statement of account.</span> }
      </div>
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>Invoice</th><th>Organization</th><th>Type</th><th>Issued</th><th>Due</th><th class="text-right">Total</th><th class="text-right">Balance</th><th>Status</th></tr></thead>
        <tbody>
          @for (i of rows(); track i.id) {
            <tr>
              <td><a [routerLink]="['/finance/invoices', i.id]" class="link font-medium">{{ i.number }}</a>
                @if (i.viewed) { <i class="fas fa-eye ml-1 text-xs text-slate-400" title="Opened by the customer"></i> }</td>
              <td>{{ i.organization }}@if (i.property) { <span class="text-slate-500"> · {{ i.property }}</span> }</td>
              <td class="text-sm">{{ i.kind_label }}@if (i.period) { <br><span class="text-xs text-slate-500">{{ i.period[0] | date: 'd MMM' }} – {{ i.period[1] | date: 'd MMM y' }}</span> }</td>
              <td class="whitespace-nowrap">{{ i.issue_date ? (i.issue_date | date: 'd MMM y') : '–' }}</td>
              <td class="whitespace-nowrap">{{ i.due_date ? (i.due_date | date: 'd MMM y') : '–' }}</td>
              <td class="text-right whitespace-nowrap">{{ money(i.total, i.currency) }}</td>
              <td class="text-right whitespace-nowrap">{{ money(i.balance) }}</td>
              <td><span class="badge" [class]="badge(i.status)">{{ label(i.status) }}</span>
                @if (i.days_overdue) { <span class="text-xs text-rose-600"> {{ i.days_overdue }} d</span> }</td>
            </tr>
          } @empty { <tr><td colspan="8" class="text-center text-slate-500">No invoice matches.</td></tr> }
        </tbody>
      </table></div>
      <div class="px-5 py-3"><app-pager [info]="page()" (go)="go({ page: '' + $event })" /></div>
    </div>`,
})
export class FinanceInvoicesPage {
  readonly api = inject(FinanceApi);
  private router = inject(Router);
  private snack = inject(Snackbar);
  readonly status = input<string>();
  readonly organization = input<string>();
  readonly q = input<string>();
  readonly pageNo = input<string>(undefined, { alias: 'page' });
  readonly rows = signal<InvoiceRow[]>([]);
  readonly page = signal<PageInfo | null>(null);
  readonly statuses = signal<Choice[]>([]);
  readonly orgs = signal<{ id: number; name: string }[]>([]);
  readonly busy = signal(false);
  readonly money = money;
  readonly to = signal(localToday());
  readonly from = signal(localToday().slice(0, 8) + '01');

  constructor() {
    effect(() => {
      const params: Record<string, string> = {};
      const v = { status: this.status(), organization: this.organization(), q: this.q(), page: this.pageNo() };
      Object.entries(v).forEach(([k, x]) => { if (x) params[k] = x; });
      untracked(() => this.api.invoices(params).subscribe(d => {
        this.rows.set(d.invoices); this.page.set(d.page); this.statuses.set(d.statuses); this.orgs.set(d.organizations);
      }));
    });
  }

  badge(s: string) { return STATUS_BADGE[s] ?? 'badge'; }
  label(s: string) { return STATUS_LABEL[s] ?? s; }
  go(change: Record<string, string>) {
    this.router.navigate([], { queryParams: { page: null, ...change }, queryParamsHandling: 'merge' });
  }

  create(organization: number) {
    if (!organization) return;
    this.busy.set(true);
    this.api.newInvoice({ organization }).subscribe({
      next: r => { this.busy.set(false); this.snack.success(r.message); this.router.navigate(['/finance/invoices', r.id]); },
      error: (e: HttpErrorResponse) => { this.busy.set(false); this.snack.error(e.error?.detail ?? 'Not created.'); },
    });
  }
}
