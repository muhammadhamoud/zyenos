import { Component, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Snackbar } from '../../shared/snackbar';
import { FinanceTabs } from './finance-tabs';
import { Choice, FinanceApi } from './finance.api';

type Field = [key: string, kind: 'text' | 'area' | 'number' | 'email' | 'url' | 'check' | 'select'];

/** Billing settings (site owner): who we are on invoices, bank details, tax, numbering, payment terms, the daily
 *  run's notices / reminders / suspension, and the default texts. */
@Component({
  selector: 'app-finance-settings',
  imports: [FinanceTabs],
  template: `
    <app-finance-tabs tab="settings" />
    @if (labels(); as L) {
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
  readonly sections: { title: string; text: string; fields: Field[] }[] = [
    { title: 'Your company', text: 'Printed at the top of every invoice and contract. An issued invoice keeps the details it was issued with.',
      fields: [['company_name', 'text'], ['legal_name', 'text'], ['tax_number', 'text'], ['registration_number', 'text'], ['email', 'email'],
               ['phone', 'text'], ['website', 'text'], ['country', 'text'], ['address', 'area']] },
    { title: 'Getting paid', text: 'Bank details and an optional online payment page, shown on invoices with the invoice number as reference.',
      fields: [['bank_name', 'text'], ['bank_account_name', 'text'], ['bank_account_number', 'text'], ['iban', 'text'], ['swift', 'text'],
               ['bank_address', 'text'], ['payment_link', 'url']] },
    { title: 'Tax, currency and numbering', text: 'Defaults for new contracts and invoices. Numbers run per year: INV-2026-00001. The conversion table (Data Management → Exchange rates) shows the overview in one currency.',
      fields: [['currency', 'text'], ['tax_name', 'text'], ['tax_rate', 'number'], ['payment_terms_days', 'number'], ['invoice_prefix', 'text'],
               ['credit_note_prefix', 'text'], ['contract_prefix', 'text'], ['report_rate_table', 'select']] },
    { title: 'Daily billing run', text: 'What the run does by itself every day (manage.py run_billing, or Run billing now on the overview).',
      fields: [['notice_days', 'number'], ['renewal_notice_days', 'number'], ['reminder_days_before', 'number'], ['overdue_reminder_every', 'number'], ['max_overdue_reminders', 'number'],
               ['suspend_after_days', 'number'], ['auto_issue', 'check'], ['send_emails', 'check']] },
    { title: 'Texts', text: 'Copied onto each new invoice and contract (and editable there).',
      fields: [['invoice_notes', 'area'], ['invoice_terms', 'area'], ['contract_terms', 'area']] },
  ];

  constructor() { this.api.settings().subscribe(d => { this.vals.set(d.values); this.help.set(d.help); this.choices.set(d.choices ?? {}); this.labels.set(d.labels); }); }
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
