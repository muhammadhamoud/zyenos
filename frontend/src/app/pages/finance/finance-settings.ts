import { Component, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Snackbar } from '../../shared/snackbar';
import { FinanceTabs } from './finance-tabs';
import { askConfirm } from '../../shared/confirm';
import { Choice, DocLogo, FinanceApi, StripeInfo } from './finance.api';

type Field = [key: string, kind: 'text' | 'area' | 'number' | 'email' | 'url' | 'check' | 'select'];

/** Billing settings (site owner): who we are on invoices, bank details, tax, numbering, payment terms, the daily
 *  run's notices / reminders / suspension, and the default texts. */
@Component({
  selector: 'app-finance-settings',
  imports: [FinanceTabs],
  template: `
    <app-finance-tabs tab="settings" />
    @if (labels(); as L) {
      @if (logo(); as lg) {
        <div class="card mt-4 p-5">
          <h3 class="text-sm font-semibold">Logo on documents</h3>
          <p class="mb-3 text-xs text-slate-500">Printed on every invoice, credit note, contract and statement (PDF and the customer's page) and shown in finance e-mails. PNG or JPG, on a white or transparent background, at most 2 MB.</p>
          <div class="flex flex-wrap items-center gap-5">
            <div class="flex h-20 w-48 items-center justify-center rounded-lg border border-slate-200 bg-white p-2 dark:border-slate-700">
              <img [src]="lg.url" alt="Document logo" class="max-h-16 max-w-full object-contain">
            </div>
            <div class="space-y-2">
              <p class="text-sm">Now: <b>{{ lg.source }}</b></p>
              <div class="flex flex-wrap gap-2">
                <label class="btn btn-secondary btn-sm cursor-pointer"><i class="fas fa-upload"></i> {{ lg.own ? 'Replace logo' : 'Upload logo' }}
                  <input type="file" accept=".png,.jpg,.jpeg,image/png,image/jpeg" class="hidden" (change)="upload($any($event.target))"></label>
                @if (lg.own) { <button type="button" class="btn btn-ghost btn-sm text-rose-600" (click)="removeLogo()" [disabled]="busy()"><i class="fas fa-trash"></i> Remove</button> }
              </div>
            </div>
          </div>
        </div>
      }
      <form class="mt-4 space-y-4" (submit)="save($event)">
        @for (s of sections; track s.title) {
          <div class="card p-5">
            <h3 class="text-sm font-semibold">{{ s.title }}</h3>
            <p class="mb-3 text-xs text-slate-500">{{ s.text }}</p>
            <div class="grid gap-3 md:grid-cols-3">
              @for (f of s.fields; track f[0]) {
                @if (f[1] === 'check') {
                  <label class="help-inline-check md:col-span-3"><input type="checkbox" [checked]="!!vals()[f[0]]" (change)="set(f[0], $any($event.target).checked)"> {{ L[f[0]] }}
                    @if (help()[f[0]]) { <span class="text-xs font-normal text-slate-500">– {{ help()[f[0]] }}</span> }</label>
                } @else {
                  <label class="fx-label" [class.md:col-span-3]="f[1] === 'area' || f[1] === 'select'">{{ L[f[0]] }}
                    @if (f[1] === 'select') {
                      <select class="field mt-1 w-full" (change)="set(f[0], $any($event.target).value || null)">
                        <option value="" [selected]="!vals()[f[0]]">None (amounts per currency)</option>
                        @for (o of choices()[f[0]] ?? []; track o.value) { <option [value]="o.value" [selected]="o.value === vals()[f[0]]">{{ o.label }}</option> }
                      </select>
                    } @else if (f[1] === 'area') { <textarea class="field mt-1 w-full" rows="3" [value]="vals()[f[0]] ?? ''" (input)="set(f[0], $any($event.target).value)"></textarea> }
                    @else { <input class="field mt-1 w-full" [type]="f[1]" [step]="f[1] === 'number' ? '0.01' : null" [value]="vals()[f[0]] ?? ''" (input)="set(f[0], $any($event.target).value)"> }
                    @if (help()[f[0]]) { <span class="text-xs font-normal text-slate-500">{{ help()[f[0]] }}</span> }
                    @for (e of errors()[f[0]] ?? []; track e) { <span class="help-error">{{ e }}</span> }
                  </label>
                }
              }
            </div>
            @if (s.title === 'Getting paid' && stripe(); as st) {
              <div class="mt-3 rounded-lg border p-3 text-sm" [class]="st.configured && st.webhook ? 'border-emerald-200 bg-emerald-50 dark:border-emerald-500/30 dark:bg-emerald-500/10' : 'border-amber-200 bg-amber-50 dark:border-amber-500/30 dark:bg-amber-500/10'">
                <p class="font-semibold"><i class="fab fa-stripe-s"></i> Stripe:
                  @if (!st.configured) { not connected } @else { connected{{ st.test_mode ? ' (test mode)' : '' }}{{ st.webhook ? '' : ', webhook secret missing' }} }</p>
                @if (!st.configured) {
                  <p class="mt-1 text-xs">Put <code>STRIPE_SECRET_KEY</code> and <code>STRIPE_WEBHOOK_SECRET</code> in the server's <code>.env</code> and restart. Until then invoices offer bank transfer only.</p>
                }
                <p class="mt-1 text-xs">Webhook endpoint for Stripe (Developers → Webhooks; events <code>checkout.session.completed</code>, <code>checkout.session.async_payment_succeeded</code>, <code>checkout.session.async_payment_failed</code>, <code>checkout.session.expired</code>): <code class="select-all">{{ st.webhook_url }}</code></p>
              </div>
            }
          </div>
        }
        <div class="flex justify-end"><button class="btn btn-primary" type="submit" [disabled]="busy()"><i class="fas fa-check"></i> Save settings</button></div>
      </form>
    }`,
})
export class FinanceSettingsPage {
  private api = inject(FinanceApi);
  private snack = inject(Snackbar);
  readonly vals = signal<Record<string, any>>({});
  readonly labels = signal<Record<string, string> | null>(null);
  readonly help = signal<Record<string, string>>({});
  readonly choices = signal<Record<string, Choice[]>>({});
  readonly errors = signal<Record<string, string[]>>({});
  readonly busy = signal(false);
  readonly logo = signal<DocLogo | null>(null);
  readonly stripe = signal<StripeInfo | null>(null);
  readonly sections: { title: string; text: string; fields: Field[] }[] = [
    { title: 'Your company', text: 'Printed at the top of every invoice and contract. An issued invoice keeps the details it was issued with.',
      fields: [['company_name', 'text'], ['legal_name', 'text'], ['tax_number', 'text'], ['registration_number', 'text'], ['email', 'email'],
               ['phone', 'text'], ['website', 'text'], ['country', 'text'], ['address', 'area']] },
    { title: 'Getting paid', text: 'Bank details and an optional online payment page, shown on invoices with the invoice number as reference.',
      fields: [['bank_name', 'text'], ['bank_account_name', 'text'], ['bank_account_number', 'text'], ['iban', 'text'], ['swift', 'text'],
               ['bank_address', 'text'], ['payment_link', 'url'], ['card_payments', 'check']] },
    { title: 'Tax, currency and numbering', text: 'Defaults for new contracts and invoices. Numbers run per year: INV-2026-00001. The conversion table (Data Management → Exchange rates) shows the overview in one currency.',
      fields: [['currency', 'text'], ['tax_name', 'text'], ['tax_rate', 'number'], ['payment_terms_days', 'number'], ['invoice_prefix', 'text'],
               ['credit_note_prefix', 'text'], ['contract_prefix', 'text'], ['report_rate_table', 'select']] },
    { title: 'Daily billing run', text: 'What the run does by itself every day (manage.py run_billing, or Run billing now on the overview).',
      fields: [['notice_days', 'number'], ['renewal_notice_days', 'number'], ['reminder_days_before', 'number'], ['overdue_reminder_every', 'number'], ['max_overdue_reminders', 'number'],
               ['suspend_after_days', 'number'], ['auto_issue', 'check'], ['send_emails', 'check']] },
    { title: 'Texts', text: 'Copied onto each new invoice and contract (and editable there).',
      fields: [['invoice_notes', 'area'], ['invoice_terms', 'area'], ['contract_terms', 'area']] },
  ];

  constructor() { this.api.settings().subscribe(d => { this.vals.set(d.values); this.help.set(d.help); this.choices.set(d.choices ?? {}); this.logo.set(d.logo); this.stripe.set(d.stripe); this.labels.set(d.labels); }); }
  upload(input: HTMLInputElement) {
    const file = input.files?.[0]; input.value = '';
    if (!file) return;
    this.busy.set(true);
    this.api.uploadLogo(file).subscribe({
      next: r => { this.busy.set(false); this.logo.set(r.logo); this.snack.success(r.message); },
      error: (err: HttpErrorResponse) => { this.busy.set(false); this.snack.error(err.error?.detail ?? 'The logo could not be saved.'); },
    });
  }
  async removeLogo() {
    if (!(await askConfirm({ title: 'Remove logo', tone: 'danger', ok: 'Remove',
      message: 'Documents go back to the site logo, or the built-in mark.' }))) return;
    this.api.removeLogo().subscribe(r => { this.logo.set(r.logo); this.snack.success(r.message); });
  }
  set(k: string, v: unknown) { this.vals.update(x => ({ ...x, [k]: v })); }
  save(e: Event) {
    e.preventDefault();
    this.busy.set(true);
    this.api.saveSettings(this.vals()).subscribe({
      next: r => { this.busy.set(false); this.errors.set({}); this.snack.success(r.message); },
      error: (err: HttpErrorResponse) => { this.busy.set(false); this.errors.set(err.error?.errors ?? {}); this.snack.error('Check the fields.'); },
    });
  }
}
