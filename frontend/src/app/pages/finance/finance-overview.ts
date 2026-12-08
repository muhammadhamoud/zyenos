import { Component, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { Snackbar } from '../../shared/snackbar';
import { askConfirm } from '../../shared/confirm';
import { FinanceTabs } from './finance-tabs';
import { FigureKey, FinanceApi, InvoiceRow, Overview, RunResult, STATUS_BADGE, STATUS_LABEL, money, moneyMap } from './finance.api';

/** Finance overview (site owner): recurring revenue, what is open and overdue, the next billing dates, the billing
 *  run. API: apps/api/app/finance.py OverviewView, RunView. */
@Component({
  selector: 'app-finance-overview',
  imports: [FinanceTabs, RouterLink, DatePipe],
  template: `
    <app-finance-tabs tab="overview" />
    @let d = data();
    @if (d?.setup_needed) {
      <div class="dm-note mt-4"><i class="fas fa-info-circle mr-1"></i> Fill in your company and bank details on
        <a routerLink="/finance/settings" class="link">Settings</a> before the first invoice: they are printed on every invoice.</div>
    }
    <div class="card mt-4">
      <div class="toolbar">
        <p class="text-sm text-slate-600 dark:text-slate-300">
          Billing runs every day by itself (<code>manage.py run_billing</code>).
          @if (d?.last_run; as r) { Last run {{ r.at | date: 'd MMM y, HH:mm' }}: {{ r.message }} }
        </p>
        <div class="toolbar-actions">
          <button type="button" class="btn btn-secondary btn-sm" [disabled]="busy()" (click)="run(true)"><i class="fas fa-eye"></i> Preview run</button>
          <button type="button" class="btn btn-primary btn-sm" [disabled]="busy()" (click)="run(false)"><i class="fas fa-play"></i> Run billing now</button>
        </div>
      </div>
      @if (result(); as r) {
        <div class="border-t border-slate-100 px-5 py-3 text-sm dark:border-slate-800">
          <p class="font-medium">{{ r.message }}</p>
          @for (k of resultKeys; track k[0]) {
            @if ($any(r)[k[0]]?.length) { <p class="mt-1 text-xs text-slate-500"><b>{{ k[1] }}:</b> {{ $any(r)[k[0]].join(' · ') }}</p> }
          }
        </div>
      }
    </div>

    @if (d) {
      <div class="dm-tiles mt-4">
        <div class="dm-tile"><span>Monthly recurring</span><strong class="text-xl" [title]="moneyMap(d.mrr)">{{ big(d, 'mrr') }}</strong><em>ARR {{ big(d, 'arr') }}</em></div>
        <div class="dm-tile"><span>Outstanding</span><strong class="text-xl" [title]="moneyMap(d.outstanding)">{{ big(d, 'outstanding') }}</strong><em>{{ d.outstanding_count }} open invoice{{ d.outstanding_count === 1 ? '' : 's' }}</em></div>
        <div class="dm-tile" [class.is-bad]="d.overdue_count"><span>Overdue</span><strong class="text-xl" [title]="moneyMap(d.overdue)">{{ big(d, 'overdue') }}</strong><em>{{ d.overdue_count }} invoice{{ d.overdue_count === 1 ? '' : 's' }}</em></div>
        <div class="dm-tile"><span>Collected this month</span><strong class="text-xl" [title]="moneyMap(d.collected_month)">{{ big(d, 'collected_month') }}</strong>
          <em>@if (d.drafts) { <a routerLink="/finance/invoices" [queryParams]="{ status: 'draft' }" class="link">{{ d.drafts }} draft{{ d.drafts === 1 ? '' : 's' }} to review</a> } @else { payments recorded }</em></div>
      </div>

      @if (d.converted; as c) {
        <p class="mt-2 text-xs text-slate-500"><i class="fas fa-exchange-alt mr-1"></i>Totals in {{ c.currency }} with "{{ c.table }}" ({{ c.month }} rates); hover a figure for the amounts per currency.
          @if (c.missing.length) { <span class="text-amber-600"> No rate for {{ c.missing.join(', ') }}: left out.</span> }</p>
      } @else if (multi(d)) {
        <p class="mt-2 text-xs text-slate-500">Amounts in several currencies: choose an exchange-rate table on <a routerLink="/finance/settings" class="link">Settings</a> to see one total.</p>
      }

      <div class="mt-4 grid gap-4 xl:grid-cols-2">
        <div class="card">
          <div class="toolbar"><h2 class="text-sm font-semibold">Billing in the next 30 days</h2>
            <span class="text-xs text-slate-500">{{ d.contracts['active'] || 0 }} active · {{ d.contracts['sent'] || 0 }} to sign · {{ d.contracts['suspended'] || 0 }} suspended</span></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Date</th><th>Contract</th><th class="text-right">Estimate</th><th>Notice</th></tr></thead>
            <tbody>
              @for (u of d.upcoming; track u.id) {
                <tr><td class="whitespace-nowrap">{{ u.on | date: 'd MMM y' }}</td>
                  <td><a [routerLink]="['/finance/contracts', u.id]" class="link">{{ u.number }}</a> <span class="text-slate-500">{{ u.organization }}</span></td>
                  <td class="text-right whitespace-nowrap">{{ money(u.total, u.currency) }}</td>
                  <td>@if (u.notice_sent) { <span class="badge badge-success">Sent</span> } @else { <span class="text-xs text-slate-400">–</span> }</td></tr>
              } @empty { <tr><td colspan="4" class="text-center text-slate-500">Nothing to bill in the next 30 days.</td></tr> }
            </tbody></table></div>
        </div>
        <div class="card">
          <div class="toolbar"><h2 class="text-sm font-semibold">Overdue</h2>
            <a routerLink="/finance/invoices" [queryParams]="{ status: 'overdue' }" class="btn btn-ghost btn-sm">All overdue</a></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Invoice</th><th>Organization</th><th class="text-right">Balance</th><th class="text-right">Late</th></tr></thead>
            <tbody>
              @for (i of d.overdue_invoices; track i.id) {
                <tr><td><a [routerLink]="['/finance/invoices', i.id]" class="link">{{ i.number }}</a></td><td>{{ i.organization }}</td>
                  <td class="text-right whitespace-nowrap">{{ money(i.balance, i.currency) }}</td><td class="text-right text-rose-600">{{ i.days_overdue }} d</td></tr>
              } @empty { <tr><td colspan="4" class="text-center text-slate-500">Nothing overdue.</td></tr> }
            </tbody></table></div>
        </div>
      </div>

      <div class="card mt-4">
        <div class="toolbar"><h2 class="text-sm font-semibold">Latest invoices</h2>
          <a routerLink="/finance/invoices" class="btn btn-ghost btn-sm">All invoices</a></div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Invoice</th><th>Organization</th><th>Issued</th><th>Due</th><th class="text-right">Total</th><th>Status</th></tr></thead>
          <tbody>
            @for (i of d.recent; track i.id) {
              <tr><td><a [routerLink]="['/finance/invoices', i.id]" class="link">{{ i.number }}</a></td>
                <td>{{ i.organization }}@if (i.property) { <span class="text-slate-500"> · {{ i.property }}</span> }</td>
                <td>{{ i.issue_date ? (i.issue_date | date: 'd MMM y') : '–' }}</td><td>{{ i.due_date ? (i.due_date | date: 'd MMM y') : '–' }}</td>
                <td class="text-right whitespace-nowrap">{{ money(i.total, i.currency) }}</td>
                <td><span class="badge" [class]="badge(i)">{{ label(i) }}</span></td></tr>
            } @empty { <tr><td colspan="6" class="text-center text-slate-500">No invoice yet. Invoices come from signed contracts, or <a routerLink="/finance/invoices" class="link">create one by hand</a>.</td></tr> }
          </tbody></table></div>
      </div>
    }`,
})
export class FinanceOverviewPage {
  private api = inject(FinanceApi);
  private snack = inject(Snackbar);
  readonly data = signal<Overview | null>(null);
  readonly result = signal<RunResult | null>(null);
  readonly busy = signal(false);
  readonly money = money;
  readonly moneyMap = moneyMap;
  readonly resultKeys = [['invoices', 'Invoices'], ['notices', 'Notices'], ['renewal_notices', 'Renewal notices'], ['reminders', 'Reminders'], ['renewed', 'Renewed'],
    ['ended', 'Ended'], ['suspended', 'Suspended'], ['errors', 'Failed']];

  constructor() { this.load(); }
  load() { this.api.overview().subscribe(d => this.data.set(d)); }
  /** One total in the conversion currency when a rate table is chosen (Settings), else the amounts per currency. */
  big(d: Overview, key: FigureKey) { return d.converted ? money(d.converted[key], d.converted.currency) : moneyMap(d[key]); }
  multi(d: Overview) { return (['mrr', 'outstanding', 'collected_month'] as FigureKey[]).some(k => Object.keys(d[k]).length > 1); }
  badge(i: InvoiceRow) { return STATUS_BADGE[i.status] ?? 'badge'; }
  label(i: InvoiceRow) { return STATUS_LABEL[i.status] ?? i.status; }

  async run(dry: boolean) {
    if (!dry && !await askConfirm({ title: 'Run billing now', ok: 'Run',
      message: 'Invoices that are due are issued and e-mailed, notices and reminders are sent. Already done today? Nothing is repeated.' })) return;
    this.busy.set(true);
    this.api.run({ dry_run: dry }).subscribe({
      next: r => { this.busy.set(false); this.result.set(r); this.snack.success(r.message); if (!dry) this.load(); },
      error: (e: HttpErrorResponse) => { this.busy.set(false); this.snack.error(e.error?.detail ?? 'The run failed.'); },
    });
  }
}
