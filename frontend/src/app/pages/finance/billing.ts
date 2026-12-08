import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { Pager } from '../../shared/pager';
import { BillingData, FinanceApi, STATUS_BADGE, STATUS_LABEL, localToday, money } from './finance.api';

/** Billing (customers' Owners and Admins, account menu): their contracts with the next invoice of each (the billing
 *  cycle to review), what is open, and every invoice with its page and PDF. API: apps/api/app/billing.py. */
@Component({
  selector: 'app-billing',
  imports: [DatePipe, Pager],
  template: `
    @if (error()) { <div class="card p-6 text-slate-600 dark:text-slate-300"><i class="fas fa-lock mr-2"></i>{{ error() }}</div> }
    @if (d(); as d) {
      @if (d.totals.length) {
        <div class="dm-tiles">
          @for (t of d.totals; track t.currency) {
            <div class="dm-tile"><span>Open</span><strong class="text-xl">{{ money(t.open, t.currency) }}</strong><em>to pay</em></div>
            <div class="dm-tile" [class.is-bad]="+t.overdue"><span>Overdue</span><strong class="text-xl">{{ money(t.overdue, t.currency) }}</strong><em>past the due date</em></div>
          }
        </div>
      }
      @for (c of d.contracts; track c.id) {
        <div class="card mt-4">
          <div class="toolbar">
            <div><p class="font-semibold">{{ c.title }} <span class="badge" [class]="badge(c.status)">{{ c.status_label }}</span></p>
              <p class="text-xs text-slate-500">{{ c.number }} · {{ c.organization }} · {{ c.billing_label }}, invoiced {{ c.timing.split(' (')[0].toLowerCase() }} · payment within {{ c.payment_terms_days }} days</p></div>
            <div class="toolbar-actions">
              <a class="btn btn-secondary btn-sm" [href]="c.pdf_url" target="_blank" rel="noopener"><i class="fas fa-file-pdf"></i> Contract PDF</a>
              <a class="btn btn-primary btn-sm" [href]="c.public_url" target="_blank" rel="noopener">{{ c.status === 'sent' ? 'Review and sign' : 'Open contract' }}</a>
            </div>
          </div>
          <div class="grid gap-4 px-5 pb-5 lg:grid-cols-3">
            <div class="lg:col-span-2">
              <table class="data-table">
                <thead><tr><th>Property</th><th>Plan</th><th class="text-right">Price per period</th></tr></thead>
                <tbody>@for (s of c.subscriptions; track $index) {
                  <tr><td>{{ s.property }}@if (s.ends_on) { <span class="text-xs text-slate-500"> · ends {{ s.ends_on | date: 'd MMM y' }}</span> }</td><td>{{ s.plan }}</td>
                    <td class="text-right whitespace-nowrap">{{ money(s.amount, c.currency) }}@if (s.per_room) { <br><span class="text-xs text-slate-500">{{ +s.quantity }} rooms × {{ money(s.price, c.currency) }}</span> }@if (+s.discount_pct) { <span class="text-xs text-emerald-600"> −{{ +s.discount_pct }}%</span> }</td></tr>
                }</tbody>
              </table>
            </div>
            <div class="rounded-xl border border-sky-200 bg-sky-50 p-4 text-sm dark:border-sky-500/30 dark:bg-sky-500/10">
              <p class="text-xs font-semibold uppercase text-sky-700 dark:text-sky-300">Your next invoice</p>
              @if (c.next) {
                <p class="mt-1 text-2xl font-bold">{{ money(c.next.total, c.currency) }}</p>
                <p class="text-slate-600 dark:text-slate-300">on {{ c.next.on | date: 'd MMM y' }}, for {{ c.next.period[0] | date: 'd MMM' }} – {{ c.next.period[1] | date: 'd MMM y' }} (tax included)</p>
                <p class="mt-2 text-xs text-slate-500">Sent to {{ c.billing_email || 'your billing contact' }}. Something to change (properties, plan, contact, PO number)? Tell us before that date@if (d.contact.email) { at <a class="link" [href]="'mailto:' + d.contact.email">{{ d.contact.email }}</a> }.</p>
              } @else { <p class="mt-1 text-slate-600 dark:text-slate-300">Nothing scheduled.</p> }
              <p class="mt-2 text-xs text-slate-500">Term {{ c.starts_on ? (c.starts_on | date: 'd MMM y') : 'from signature' }}@if (c.ends_on) { – {{ c.ends_on | date: 'd MMM y' }} }{{ c.auto_renew ? ', renews automatically' : '' }}.</p>
            </div>
          </div>
        </div>
      }

      @if (d.organizations.length) {
        <div class="card mt-4">
          <div class="flex flex-wrap items-end gap-2 px-5 py-3 text-sm">
            <div class="mr-2 self-center"><p class="font-semibold">Statement of account</p><p class="text-xs text-slate-500">Invoices, payments and credit notes with the running balance, as a PDF.</p></div>
            @if (d.organizations.length > 1) {
              <label class="fx-label">Organization<select class="field mt-1 w-56" (change)="stmtOrg.set($any($event.target).value)">@for (o of d.organizations; track o.id) { <option [value]="o.id">{{ o.name }}</option> }</select></label>
            }
            <label class="fx-label">From<input class="field mt-1 w-40" type="date" #sf></label>
            <label class="fx-label">To<input class="field mt-1 w-40" type="date" #st [value]="today"></label>
            <button type="button" class="btn btn-secondary btn-sm" (click)="statement(stmtOrg() || '' + d.organizations[0].id, sf.value, st.value)"><i class="fas fa-file-alt"></i> Open statement</button>
          </div>
        </div>
      }

      <div class="card mt-4">
        <div class="toolbar">
          <h2 class="text-sm font-semibold">Invoices</h2>
          <div class="toolbar-actions">
            @for (s of filters; track s[0]) { <button type="button" class="btn btn-sm" [class.btn-primary]="d.status === s[0]" [class.btn-secondary]="d.status !== s[0]" (click)="go({ status: s[0], page: null })">{{ s[1] }}</button> }
          </div>
        </div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Invoice</th><th>For</th><th>Issued</th><th>Due</th><th class="text-right">Total</th><th class="text-right">To pay</th><th>Status</th><th></th></tr></thead>
          <tbody>
            @for (i of d.invoices; track i.id) {
              <tr>
                <td class="font-medium">{{ i.number }}<br><span class="text-xs font-normal text-slate-500">{{ i.kind }}</span></td>
                <td class="text-sm">{{ i.property || i.organization }}@if (i.period) { <br><span class="text-xs text-slate-500">{{ i.period[0] | date: 'd MMM' }} – {{ i.period[1] | date: 'd MMM y' }}</span> }</td>
                <td class="whitespace-nowrap">{{ i.issue_date | date: 'd MMM y' }}</td><td class="whitespace-nowrap">{{ i.due_date | date: 'd MMM y' }}</td>
                <td class="text-right whitespace-nowrap">{{ money(i.total, i.currency) }}</td><td class="text-right whitespace-nowrap">{{ money(i.balance) }}</td>
                <td><span class="badge" [class]="badge(i.status)">{{ label(i.status) }}</span></td>
                <td class="whitespace-nowrap text-right">
                  <a class="btn btn-ghost btn-sm" [href]="i.public_url" target="_blank" rel="noopener">View</a>
                  <a class="btn btn-ghost btn-sm btn-icon" [href]="i.pdf_url" title="Download PDF"><i class="fas fa-download"></i></a></td>
              </tr>
            } @empty { <tr><td colspan="8" class="text-center text-slate-500">No invoice{{ d.status === 'all' ? ' yet' : ' here' }}.</td></tr> }
          </tbody>
        </table></div>
        <div class="px-5 py-3"><app-pager [info]="d.page" (go)="go({ page: '' + $event })" /></div>
      </div>
    }`,
})
export class BillingPage {
  private api = inject(FinanceApi);
  private router = inject(Router);
  readonly status = input<string>();
  readonly pageNo = input<string>(undefined, { alias: 'page' });
  readonly d = signal<BillingData | null>(null);
  readonly error = signal('');
  readonly money = money;
  readonly today = localToday();
  readonly stmtOrg = signal('');
  readonly filters = [['all', 'All'], ['open', 'To pay'], ['paid', 'Paid']];

  constructor() {
    effect(() => {
      const params: Record<string, string> = {};
      if (this.status()) params['status'] = this.status()!;
      if (this.pageNo()) params['page'] = this.pageNo()!;
      untracked(() => this.api.billing(params).subscribe({
        next: d => this.d.set(d),
        error: (e: HttpErrorResponse) => this.error.set(e.error?.detail ?? 'Billing could not be loaded.'),
      }));
    });
  }
  badge(s: string) { return STATUS_BADGE[s] ?? 'badge'; }
  label(s: string) { return s === 'issued' ? 'Due' : STATUS_LABEL[s] ?? s; }
  statement(org: string, from: string, to: string) { window.open(this.api.customerStatementUrl(+org, from, to), '_blank', 'noopener'); }
  go(change: Record<string, string | null>) { this.router.navigate([], { queryParams: change, queryParamsHandling: 'merge' }); }
}
