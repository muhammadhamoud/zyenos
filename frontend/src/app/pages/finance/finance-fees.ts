import { Component, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Snackbar } from '../../shared/snackbar';
import { askConfirm } from '../../shared/confirm';
import { FinanceTabs } from './finance-tabs';
import { Choice, FinanceApi, Fee, money } from './finance.api';

/** Fees (site owner): the price list added to contracts: setup, integration, invoicing fee, training, support ... */
@Component({
  selector: 'app-finance-fees',
  imports: [FinanceTabs],
  template: `
    <app-finance-tabs tab="fees" />
    <div class="card mt-4">
      <div class="toolbar">
        <p class="text-sm text-slate-600 dark:text-slate-300">One-time fees are invoiced when a contract is signed (or on the date chosen); recurring fees on every invoice. Contracts keep their own copy, so changing a price here doesn't change signed contracts.</p>
        <div class="toolbar-actions"><button type="button" class="btn btn-primary btn-sm" (click)="edit(null)"><i class="fas fa-plus"></i> New fee</button></div>
      </div>
      @if (draft(); as f) {
        <form class="grid gap-3 border-t border-slate-100 p-5 md:grid-cols-6 dark:border-slate-800" (submit)="save($event)">
          <label class="fx-label">Code<input class="field mt-1 w-full uppercase" required maxlength="30" [value]="f.code" (input)="set('code', $any($event.target).value)">@for (e of err('code'); track e) { <span class="help-error">{{ e }}</span> }</label>
          <label class="fx-label md:col-span-2">Name<input class="field mt-1 w-full" required maxlength="140" [value]="f.name" (input)="set('name', $any($event.target).value)"></label>
          <label class="fx-label">Type<select class="field mt-1 w-full" (change)="set('kind', $any($event.target).value)">@for (k of kinds(); track k.value) { <option [value]="k.value" [selected]="k.value === f.kind">{{ k.label }}</option> }</select></label>
          <label class="fx-label">Billed<select class="field mt-1 w-full" (change)="set('billing', $any($event.target).value)">@for (b of billings(); track b.value) { <option [value]="b.value" [selected]="b.value === f.billing">{{ b.label }}</option> }</select></label>
          <label class="fx-label">Amount<input class="field mt-1 w-full" type="number" step="0.01" min="0" [value]="f.amount" (input)="set('amount', $any($event.target).value)"></label>
          <label class="fx-label md:col-span-3">Description<input class="field mt-1 w-full" maxlength="255" [value]="f.description" (input)="set('description', $any($event.target).value)"></label>
          <label class="fx-label">Currency<input class="field mt-1 w-full uppercase" maxlength="3" [value]="f.currency" (input)="set('currency', $any($event.target).value.toUpperCase())"></label>
          <div class="flex flex-col justify-end gap-1 md:col-span-2">
            <label class="help-inline-check"><input type="checkbox" [checked]="f.taxable" (change)="set('taxable', $any($event.target).checked)"> Taxable</label>
            <label class="help-inline-check"><input type="checkbox" [checked]="f.per_property" (change)="set('per_property', $any($event.target).checked)"> Per property</label>
            <label class="help-inline-check"><input type="checkbox" [checked]="f.is_active" (change)="set('is_active', $any($event.target).checked)"> Active</label>
          </div>
          <div class="flex items-end gap-2 md:col-span-6"><button type="button" class="btn btn-secondary btn-sm" (click)="draft.set(null)">Cancel</button>
            <button class="btn btn-primary btn-sm" type="submit" [disabled]="busy()">Save fee</button></div>
        </form>
      }
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>Code</th><th>Fee</th><th>Type</th><th>Billed</th><th class="text-right">Amount</th><th>Tax</th><th></th></tr></thead>
        <tbody>
          @for (f of fees(); track f.id) {
            <tr [class.opacity-60]="!f.is_active">
              <td class="font-mono text-xs">{{ f.code }}</td>
              <td><span class="font-medium">{{ f.name }}</span>@if (f.description) { <br><span class="text-xs text-slate-500">{{ f.description }}</span> }</td>
              <td>{{ f.kind_label }}</td><td>{{ f.billing_label }}{{ f.per_property ? ', per property' : '' }}</td>
              <td class="text-right whitespace-nowrap">{{ money(f.amount, f.currency) }}</td><td>{{ f.taxable ? 'Yes' : 'No' }}</td>
              <td class="whitespace-nowrap text-right">
                <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Edit" (click)="edit(f)"><i class="fas fa-pen"></i></button>
                <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" title="Delete" (click)="remove(f)"><i class="fas fa-trash"></i></button></td>
            </tr>
          } @empty { <tr><td colspan="7" class="text-center text-slate-500">No fee yet. <code>manage.py seed_finance --commit</code> adds a starter list.</td></tr> }
        </tbody>
      </table></div>
    </div>`,
})
export class FinanceFeesPage {
  private api = inject(FinanceApi);
  private snack = inject(Snackbar);
  readonly fees = signal<Fee[]>([]);
  readonly kinds = signal<Choice[]>([]);
  readonly billings = signal<Choice[]>([]);
  readonly currency = signal('AED');
  readonly draft = signal<Fee | null>(null);
  readonly errors = signal<Record<string, string[]>>({});
  readonly busy = signal(false);
  readonly money = money;

  constructor() { this.load(); }
  load() { this.api.fees().subscribe(d => { this.fees.set(d.fees); this.kinds.set(d.kinds); this.billings.set(d.billings); this.currency.set(d.currency); }); }
  err(k: string) { return this.errors()[k] ?? []; }
  set(k: keyof Fee, v: unknown) { const f = this.draft(); if (f) this.draft.set({ ...f, [k]: v }); }
  edit(f: Fee | null) {
    this.errors.set({});
    this.draft.set(f ? { ...f } : { id: null, code: '', name: '', description: '', kind: 'setup', billing: 'one_time', amount: '0',
      currency: this.currency(), taxable: true, per_property: true, sort_order: (this.fees().length + 1) * 10, is_active: true });
  }
  save(e: Event) {
    e.preventDefault();
    const f = this.draft(); if (!f) return;
    this.busy.set(true);
    this.api.saveFee(f).subscribe({
      next: r => { this.busy.set(false); this.draft.set(null); this.snack.success(r.message); this.load(); },
      error: (err: HttpErrorResponse) => { this.busy.set(false); this.errors.set(err.error?.errors ?? {}); this.snack.error('Check the fields.'); },
    });
  }
  async remove(f: Fee) {
    if (await askConfirm({ title: 'Delete fee', message: `Delete "${f.name}" from the price list? Contracts keep theirs.`, ok: 'Delete', tone: 'danger' }))
      this.api.deleteFee(f.id!).subscribe(r => { this.snack.success(r.message); this.load(); });
  }
}
