import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { Snackbar } from '../../shared/snackbar';
import { askConfirm } from '../../shared/confirm';
import { PageHeading } from '../../core/page-heading';
import { FinanceTabs } from './finance-tabs';
import { FinanceApi, InvoiceDetail, InvoiceLine, Msg, STATUS_BADGE, STATUS_LABEL, localToday, money } from './finance.api';

/** One invoice (site owner). A draft: bill-to details and lines are edited, then *Issue* gives it its number and
 *  e-mails it. Issued: send again, reminders, payments, credit notes, void, the customer's public link. */
@Component({
  selector: 'app-finance-invoice',
  imports: [FinanceTabs, RouterLink, DatePipe],
  template: `
    <app-finance-tabs tab="invoices" />
    @if (d(); as d) {
      <div class="card mt-4">
        <div class="toolbar">
          <div class="flex flex-wrap items-center gap-3">
            <a routerLink="/finance/invoices" class="btn btn-ghost btn-sm"><i class="fas fa-arrow-left text-xs"></i> Invoices</a>
            <h2 class="text-lg font-semibold">{{ d.number }}</h2>
            <span class="badge" [class]="badge(d.status)">{{ label(d.status) }}</span>
            <span class="text-sm text-slate-500">{{ d.organization }}@if (d.property) { · {{ d.property }} } · {{ d.kind_label }}
              @if (d.contract) { · <a [routerLink]="['/finance/contracts', d.contract.id]" class="link">{{ d.contract.number }}</a> }</span>
          </div>
          <div class="toolbar-actions">
            @if (d.editable) {
              <button type="button" class="btn btn-ghost btn-sm text-rose-600" (click)="voidIt()"><i class="fas fa-trash"></i> Delete draft</button>
              <button type="button" class="btn btn-secondary btn-sm" [disabled]="busy()" (click)="issue(false)">Issue without e-mail</button>
              <button type="button" class="btn btn-primary btn-sm" [disabled]="busy()" (click)="issue(true)"><i class="fas fa-paper-plane"></i> Issue and send</button>
            } @else {
              <a class="btn btn-secondary btn-sm" [href]="d.pdf_url" target="_blank" rel="noopener"><i class="fas fa-file-pdf"></i> PDF</a>
              <a class="btn btn-secondary btn-sm" [href]="d.public_url" target="_blank" rel="noopener"><i class="fas fa-external-link-alt"></i> Customer page</a>
              <button type="button" class="btn btn-secondary btn-sm" (click)="copy(d.public_url)"><i class="fas fa-link"></i> Copy link</button>
              @if (d.raw_status !== 'void') { <button type="button" class="btn btn-secondary btn-sm" (click)="send()"><i class="fas fa-paper-plane"></i> Send</button> }
              @if (d.raw_status === 'issued' || d.raw_status === 'partial') {
                <button type="button" class="btn btn-secondary btn-sm" (click)="act({ action: 'remind' })"><i class="fas fa-bell"></i> Remind</button>
              }
            }
          </div>
        </div>
        @if (d.raw_status === 'void') { <div class="dm-note mx-5 mb-4">Void{{ d.void_reason ? ': ' + d.void_reason : '' }}.</div> }
        <div class="grid gap-4 px-5 pb-5 md:grid-cols-4 text-sm">
          <div><p class="text-xs text-slate-500">Issued</p><p class="font-medium">{{ d.issue_date ? (d.issue_date | date: 'd MMM y') : 'Not yet' }}</p></div>
          <div><p class="text-xs text-slate-500">Due</p><p class="font-medium">{{ d.due_date ? (d.due_date | date: 'd MMM y') : 'On issue + terms' }}</p></div>
          <div><p class="text-xs text-slate-500">Customer</p><p class="font-medium">@if (d.first_viewed_at) { Opened {{ d.view_count }}× (first {{ d.first_viewed_at | date: 'd MMM, HH:mm' }}) } @else { Not opened yet }</p></div>
          <div><p class="text-xs text-slate-500">E-mailed / reminders</p><p class="font-medium">{{ d.sent_at ? (d.sent_at | date: 'd MMM, HH:mm') : 'Not sent' }} · {{ d.reminders_sent }}</p></div>
        </div>
      </div>

      <div class="mt-4 grid gap-4 xl:grid-cols-3">
        <div class="card xl:col-span-2">
          <div class="toolbar"><h3 class="text-sm font-semibold">Lines</h3>
            @if (d.editable) { <button type="button" class="btn btn-secondary btn-sm" (click)="newLine()"><i class="fas fa-plus"></i> Line</button> }</div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Description</th><th class="text-right">Qty</th><th class="text-right">Unit</th><th class="text-right">Disc.</th><th class="text-right">Tax</th><th class="text-right">Net</th>@if (d.editable) { <th></th> }</tr></thead>
            <tbody>
              @for (l of d.lines; track l.id) {
                <tr>
                  <td><span class="font-medium">{{ l.description }}</span>@if (l.detail) { <br><span class="text-xs text-slate-500">{{ l.detail }}</span> }</td>
                  <td class="text-right">{{ +l.quantity }}</td><td class="text-right whitespace-nowrap">{{ money(l.unit_price) }}</td>
                  <td class="text-right">{{ +l.discount_pct ? +l.discount_pct + '%' : '–' }}</td><td class="text-right">{{ +l.tax_rate ? +l.tax_rate + '%' : '–' }}</td>
                  <td class="text-right whitespace-nowrap">{{ money(l.net) }}</td>
                  @if (d.editable) { <td class="whitespace-nowrap text-right">
                    <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Edit" (click)="line.set({ ...l })"><i class="fas fa-pen"></i></button>
                    <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" title="Remove" (click)="removeLine(l)"><i class="fas fa-trash"></i></button></td> }
                </tr>
              } @empty { <tr><td colspan="7" class="text-center text-slate-500">No line yet.</td></tr> }
            </tbody>
          </table></div>
          @if (line(); as l) {
            <form class="grid gap-3 border-t border-slate-100 p-5 md:grid-cols-6 dark:border-slate-800" (submit)="saveLine($event)">
              <label class="fx-label md:col-span-3">Description<input class="field mt-1 w-full" required maxlength="255" [value]="l.description" (input)="setLine('description', $any($event.target).value)"></label>
              <label class="fx-label md:col-span-3">Detail (period, property)<input class="field mt-1 w-full" maxlength="255" [value]="l.detail" (input)="setLine('detail', $any($event.target).value)"></label>
              <label class="fx-label">Type<select class="field mt-1 w-full" (change)="setLine('kind', $any($event.target).value)">
                @for (k of d.kinds; track k.value) { <option [value]="k.value" [selected]="k.value === l.kind">{{ k.label }}</option> }</select></label>
              <label class="fx-label">Quantity<input class="field mt-1 w-full" type="number" step="0.01" [value]="l.quantity" (input)="setLine('quantity', $any($event.target).value)"></label>
              <label class="fx-label">Unit price<input class="field mt-1 w-full" type="number" step="0.01" [value]="l.unit_price" (input)="setLine('unit_price', $any($event.target).value)"></label>
              <label class="fx-label">Discount %<input class="field mt-1 w-full" type="number" step="0.01" [value]="l.discount_pct" (input)="setLine('discount_pct', $any($event.target).value)"></label>
              <label class="fx-label">Tax %<input class="field mt-1 w-full" type="number" step="0.01" [value]="l.tax_rate" (input)="setLine('tax_rate', $any($event.target).value)"></label>
              <div class="flex items-end gap-2"><button type="button" class="btn btn-secondary btn-sm" (click)="line.set(null)">Cancel</button>
                <button class="btn btn-primary btn-sm" type="submit">Save line</button></div>
            </form>
          }
          <div class="flex justify-end border-t border-slate-100 p-5 dark:border-slate-800">
            <table class="text-sm">
              <tr><td class="pr-6 text-slate-500">Subtotal</td><td class="text-right">{{ money(d.subtotal) }}</td></tr>
              @if (+d.discount_total) { <tr><td class="pr-6 text-slate-500">Discount</td><td class="text-right">-{{ money(d.discount_total) }}</td></tr> }
              <tr><td class="pr-6 text-slate-500">Tax</td><td class="text-right">{{ money(d.tax_total) }}</td></tr>
              <tr class="text-base font-semibold"><td class="pr-6">Total</td><td class="text-right">{{ money(d.total, d.currency) }}</td></tr>
              @if (+d.amount_paid) { <tr><td class="pr-6 text-slate-500">Paid</td><td class="text-right">-{{ money(d.amount_paid) }}</td></tr> }
              @if (+d.amount_credited) { <tr><td class="pr-6 text-slate-500">Credited</td><td class="text-right">-{{ money(d.amount_credited) }}</td></tr> }
              @if (!d.editable) { <tr class="font-semibold text-sky-700 dark:text-sky-300"><td class="pr-6">Balance</td><td class="text-right">{{ money(d.balance, d.currency) }}</td></tr> }
            </table>
          </div>
        </div>

        <div class="space-y-4">
          <div class="card p-5">
            <h3 class="mb-3 text-sm font-semibold">Bill to</h3>
            @if (d.editable) {
              <form class="space-y-3" (submit)="saveHeader($event)">
                <label class="fx-label">Property (optional)<select class="field mt-1 w-full" (change)="setVal('property', $any($event.target).value)">
                  <option value="">The organization</option>
                  @for (p of d.properties; track p.id) { <option [value]="p.id" [selected]="p.id === d.property_id">{{ p.name }}</option> }</select></label>
                @for (f of headerFields; track f[0]) {
                  <label class="fx-label">{{ f[1] }}
                    @if (f[2] === 'area') { <textarea class="field mt-1 w-full" rows="2" [value]="vals()[f[0]] ?? ''" (input)="setVal(f[0], $any($event.target).value)"></textarea> }
                    @else { <input class="field mt-1 w-full" [type]="f[2]" [value]="vals()[f[0]] ?? ''" (input)="setVal(f[0], $any($event.target).value)"> }
                    @for (e of errors()[f[0]] ?? []; track e) { <span class="help-error">{{ e }}</span> }
                  </label>
                }
                <button class="btn btn-primary btn-sm" type="submit" [disabled]="busy()">Save details</button>
              </form>
            } @else {
              <p class="font-medium">{{ d.values['bill_to_name'] }}</p>
              <p class="whitespace-pre-line text-sm text-slate-500">{{ d.values['bill_to_address'] }}</p>
              @if (d.values['bill_to_tax_number']) { <p class="text-sm text-slate-500">TRN {{ d.values['bill_to_tax_number'] }}</p> }
              <p class="text-sm text-slate-500">{{ d.values['bill_to_email'] }}@if (d.values['bill_to_cc']) { , {{ d.values['bill_to_cc'] }} }</p>
              @if (d.values['purchase_order']) { <p class="text-sm">PO {{ d.values['purchase_order'] }}</p> }
            }
          </div>

          @if (d.raw_status === 'issued' || d.raw_status === 'partial') {
            <form class="card space-y-3 p-5" (submit)="pay($event)">
              <h3 class="text-sm font-semibold">Record a payment</h3>
              <div class="grid grid-cols-2 gap-3">
                <label class="fx-label">Amount<input class="field mt-1 w-full" type="number" step="0.01" name="amount" [value]="d.balance" required></label>
                <label class="fx-label">Date<input class="field mt-1 w-full" type="date" name="paid_on" [value]="today"></label>
                <label class="fx-label">Method<select class="field mt-1 w-full" name="method">@for (m of d.methods; track m.value) { <option [value]="m.value">{{ m.label }}</option> }</select></label>
                <label class="fx-label">Reference<input class="field mt-1 w-full" name="reference" maxlength="120"></label>
              </div>
              <button class="btn btn-primary btn-sm" type="submit" [disabled]="busy()"><i class="fas fa-check"></i> Record payment</button>
            </form>
          }
          @if (d.payments.length) {
            <div class="card p-5"><h3 class="mb-2 text-sm font-semibold">Payments</h3>
              @for (p of d.payments; track p.id) {
                <div class="flex items-center justify-between gap-2 border-b border-slate-100 py-1.5 text-sm last:border-0 dark:border-slate-800">
                  <span>{{ p.paid_on | date: 'd MMM y' }} · {{ p.method }}@if (p.reference) { · {{ p.reference }} }</span>
                  <span class="whitespace-nowrap font-medium">{{ money(p.amount) }}
                    <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" title="Remove payment" (click)="removePayment(p.id)"><i class="fas fa-times"></i></button></span>
                </div>
              }
            </div>
          }
          @if (!d.editable && d.raw_status !== 'void') {
            <form class="card space-y-3 p-5" (submit)="creditIt($event)">
              <h3 class="text-sm font-semibold">Credit note</h3>
              <div class="grid grid-cols-2 gap-3">
                <label class="fx-label">Amount (tax incl.)<input class="field mt-1 w-full" type="number" step="0.01" name="amount" required></label>
                <label class="fx-label">Reason<input class="field mt-1 w-full" name="reason" required maxlength="255"></label>
              </div>
              <button class="btn btn-secondary btn-sm" type="submit" [disabled]="busy()">Issue credit note</button>
              @for (c of d.credit_notes; track c.id) {
                <p class="text-sm"><a [href]="c.pdf_url" target="_blank" class="link">{{ c.number }}</a> · {{ c.issued_on | date: 'd MMM y' }} · {{ money(c.amount) }} · {{ c.reason }}</p>
              }
            </form>
            @if (+d.amount_paid === 0) {
              <button type="button" class="btn btn-ghost btn-sm w-full text-rose-600" (click)="voidIt()"><i class="fas fa-ban"></i> Void this invoice</button>
            }
          }
          <div class="card p-5"><h3 class="mb-2 text-sm font-semibold">History</h3>
            @for (e of d.events; track $index) {
              <p class="border-b border-slate-100 py-1.5 text-xs last:border-0 dark:border-slate-800"><span class="text-slate-500">{{ e.at | date: 'd MMM y, HH:mm' }}</span> {{ e.message }}@if (e.user) { <span class="text-slate-400"> · {{ e.user }}</span> }</p>
            }
          </div>
        </div>
      </div>
    }`,
})
export class FinanceInvoicePage {
  private api = inject(FinanceApi);
  private router = inject(Router);
  private snack = inject(Snackbar);
  private heading = inject(PageHeading);
  readonly id = input.required<string>();
  readonly d = signal<InvoiceDetail | null>(null);
  readonly vals = signal<Record<string, any>>({});
  readonly line = signal<InvoiceLine | null>(null);
  readonly errors = signal<Record<string, string[]>>({});
  readonly busy = signal(false);
  readonly money = money;
  readonly today = localToday();
  readonly headerFields: [string, string, string][] = [
    ['bill_to_name', 'Name', 'text'], ['bill_to_address', 'Address', 'area'], ['bill_to_tax_number', 'TRN', 'text'],
    ['bill_to_email', 'E-mail', 'email'], ['bill_to_cc', 'Copy to (commas)', 'text'], ['purchase_order', 'PO number', 'text'],
    ['due_date', 'Due date (empty: from the terms)', 'date'], ['period_start', 'Service period from', 'date'],
    ['period_end', 'Service period to', 'date'], ['currency', 'Currency', 'text'], ['notes', 'Notes', 'area'], ['terms', 'Terms', 'area'],
  ];

  constructor() {
    effect(() => { const id = this.id(); untracked(() => this.load(+id)); });
  }

  load(id = +this.id()) {
    this.api.invoice(id).subscribe(d => {
      this.d.set(d); this.vals.set({ ...d.values, property: d.property_id ?? '' });
      this.heading.set(`Invoice ${d.number}`, `${d.organization} · ${STATUS_LABEL[d.status] ?? d.status}`);
    });
  }
  badge(s: string) { return STATUS_BADGE[s] ?? 'badge'; }
  label(s: string) { return STATUS_LABEL[s] ?? s; }
  setVal(k: string, v: unknown) { this.vals.update(x => ({ ...x, [k]: v })); }
  setLine(k: keyof InvoiceLine, v: string) { const l = this.line(); if (l) this.line.set({ ...l, [k]: v }); }

  private done(obs: import('rxjs').Observable<Msg>, after?: (m: Msg) => void) {
    this.busy.set(true);
    obs.subscribe({
      next: m => { this.busy.set(false); this.snack.success(m.message); this.errors.set({}); after ? after(m) : this.load(); },
      error: (e: HttpErrorResponse) => {
        this.busy.set(false);
        if (e.error?.errors) this.errors.set(e.error.errors);
        this.snack.error(e.error?.detail ?? (e.error?.errors ? 'Check the fields.' : 'Not saved.'));
      },
    });
  }

  saveHeader(e: Event) { e.preventDefault(); this.done(this.api.saveInvoice(+this.id(), this.vals())); }
  newLine() { this.line.set({ id: null, kind: 'other', description: '', detail: '', quantity: '1', unit_price: '0', discount_pct: '0', tax_rate: this.d()!.tax_rate }); }
  saveLine(e: Event) { e.preventDefault(); const l = this.line(); if (l) this.done(this.api.saveInvoiceLine(+this.id(), l), () => { this.line.set(null); this.load(); }); }
  async removeLine(l: InvoiceLine) {
    if (await askConfirm({ title: 'Remove line', message: `Remove "${l.description}"?`, ok: 'Remove', tone: 'danger' }))
      this.done(this.api.removeInvoiceLine(+this.id(), l.id!));
  }
  async issue(send: boolean) {
    const d = this.d()!;
    if (!await askConfirm({ title: 'Issue invoice', ok: send ? 'Issue and send' : 'Issue',
      message: `It gets its number and can no longer change${send ? `, and is e-mailed to ${d.values['bill_to_email'] || 'nobody (no e-mail given)'}` : ''}.` })) return;
    this.done(this.api.invoiceAction(+this.id(), { action: 'issue', send }));
  }
  async send() {
    const d = this.d()!;
    if (await askConfirm({ title: 'Send invoice', ok: 'Send', message: `E-mail ${d.number} with its PDF to ${d.values['bill_to_email'] || 'the billing contact'}?` }))
      this.done(this.api.invoiceAction(+this.id(), { action: 'send' }));
  }
  act(body: Record<string, any>) { this.done(this.api.invoiceAction(+this.id(), body)); }
  async voidIt() {
    const d = this.d()!;
    const draft = d.editable;
    if (!await askConfirm({ title: draft ? 'Delete draft' : 'Void invoice', tone: 'danger', ok: draft ? 'Delete' : 'Void',
      message: draft ? 'The draft is deleted. One-time fees on it can be billed again.' : 'The invoice stays on record as void and nothing is due on it. A subscription period it billed is billed again by the next run.' })) return;
    this.done(this.api.invoiceAction(+this.id(), { action: 'void', reason: draft ? 'Deleted draft' : 'Voided by the site team' }),
      m => m.deleted ? this.router.navigate(['/finance/invoices']) : this.load());
  }
  pay(e: Event) {
    e.preventDefault();
    this.done(this.api.addPayment(+this.id(), Object.fromEntries(new FormData(e.target as HTMLFormElement))));
  }
  async removePayment(pid: number) {
    if (await askConfirm({ title: 'Remove payment', message: 'Remove this payment? The invoice is open again.', ok: 'Remove', tone: 'danger' }))
      this.done(this.api.removePayment(pid));
  }
  creditIt(e: Event) {
    e.preventDefault();
    this.done(this.api.credit(+this.id(), Object.fromEntries(new FormData(e.target as HTMLFormElement))));
  }
  copy(url: string) { navigator.clipboard?.writeText(url).then(() => this.snack.success('Link copied: the customer opens it without signing in.')); }
}
