import { Component, ElementRef, effect, inject, signal, viewChild } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Snackbar } from '../../shared/snackbar';
import { askConfirm } from '../../shared/confirm';
import { FinanceTabs } from './finance-tabs';
import { CatalogGroup, Choice, FinanceApi, Plan, money } from './finance.api';

/** Plans (site owner): a price per property or per room a month (each invoice covers the billing period's months), suggested one-time fees, a trial, and what the plan
 *  opens: whole report groups and / or single reports. A signed contract switches those on for its properties. */
@Component({
  selector: 'app-finance-plans',
  imports: [FinanceTabs],
  template: `
    <app-finance-tabs tab="plans" />
    <div class="card mt-4"><div class="toolbar">
      <p class="text-sm text-slate-600 dark:text-slate-300">A plan is what a property subscribes to. Changing what a plan opens updates every active contract on it.</p>
      <div class="toolbar-actions"><button type="button" class="btn btn-primary btn-sm" (click)="edit(null)"><i class="fas fa-plus"></i> New plan</button></div>
    </div></div>

    <div class="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      @for (p of plans(); track p.id) {
        <div class="card flex flex-col p-5" [class.opacity-60]="!p.is_active">
          <div class="flex items-start justify-between gap-2">
            <div><p class="text-xs font-semibold tracking-wide text-slate-500">{{ p.code }}</p>
              <h3 class="text-lg font-semibold">{{ p.name }} @if (!p.is_active) { <span class="badge badge-warning">Inactive</span> }</h3></div>
            <div class="flex">
              <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Edit" (click)="edit(p)"><i class="fas fa-pen"></i></button>
              <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" title="Delete" (click)="remove(p)"><i class="fas fa-trash"></i></button>
            </div>
          </div>
          <p class="mt-2 text-2xl font-bold">{{ money(p.price, p.currency) }} <span class="text-sm font-normal text-slate-500">/ {{ p.unit ?? 'property' }} a month</span></p>
          <p class="text-xs text-slate-500">Invoiced {{ p.billing_label?.toLowerCase() }}@if (p.billing_months > 1) { : {{ money(+p.price * p.billing_months, p.currency) }} / {{ p.unit ?? 'property' }} an invoice }</p>
          @if (p.description) { <p class="mt-2 text-sm text-slate-600 dark:text-slate-300">{{ p.description }}</p> }
          <p class="mt-3 text-xs font-semibold uppercase text-slate-500">Opens</p>
          <p class="text-sm">{{ p.items?.length ? p.items!.join(', ') : 'Nothing yet: choose report groups or reports' }}</p>
          <div class="mt-auto pt-3 text-xs text-slate-500">Setup {{ money(p.setup_fee) }} · Integration {{ money(p.integration_fee) }}
            @if (p.trial_days) { · {{ p.trial_days }} days free } · {{ p.subscriptions }} active subscription{{ p.subscriptions === 1 ? '' : 's' }}</div>
        </div>
      } @empty { <div class="card p-8 text-center text-slate-500 md:col-span-3">No plan yet. Start with <b>New plan</b>.</div> }
    </div>

    <dialog #dlg class="cf-dialog w-[min(60rem,calc(100vw-2rem))]" (close)="draft.set(null)">
      @if (draft(); as p) {
        <form class="space-y-4 p-5" (submit)="save($event)">
          <div class="flex items-start justify-between"><h2 class="text-base font-semibold">{{ p.id ? 'Edit plan' : 'New plan' }}</h2>
            <button type="button" class="btn btn-ghost btn-sm btn-icon" (click)="draft.set(null)"><i class="fas fa-times"></i></button></div>
          <div class="grid gap-3 md:grid-cols-4">
            <label class="fx-label">Code<input class="field mt-1 w-full uppercase" required maxlength="30" [value]="p.code" (input)="set('code', $any($event.target).value)">@for (e of err('code'); track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label md:col-span-3">Name<input class="field mt-1 w-full" required maxlength="120" [value]="p.name" (input)="set('name', $any($event.target).value)">@for (e of err('name'); track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label">Priced<select class="field mt-1 w-full" (change)="set('pricing', $any($event.target).value)">
              @for (o of pricings(); track o.value) { <option [value]="o.value" [selected]="o.value === p.pricing">{{ o.label }}</option> }</select></label>
            <label class="fx-label">{{ p.pricing === 'room' ? 'Price per room' : 'Price per property' }} a month<input class="field mt-1 w-full" type="number" step="0.01" min="0" [value]="p.price" (input)="set('price', $any($event.target).value)">
</label>
            <label class="fx-label">Invoiced<select class="field mt-1 w-full" (change)="set('billing_months', +$any($event.target).value)">
              @for (o of periods(); track o.value) { <option [value]="o.value" [selected]="o.value === p.billing_months">{{ o.label }}</option> }</select>
              @if (p.billing_months > 1) { <span class="mt-1 block text-xs font-normal text-slate-500">Each invoice: {{ money(+p.price * p.billing_months, p.currency) }} per {{ p.pricing === 'room' ? 'room' : 'property' }} ({{ per(p.billing_months) }}).</span> }</label>
            <label class="fx-label">Currency<input class="field mt-1 w-full uppercase" maxlength="3" [value]="p.currency" (input)="set('currency', $any($event.target).value.toUpperCase())"></label>
            <label class="fx-label">Free trial (days)<input class="field mt-1 w-full" type="number" min="0" [value]="p.trial_days" (input)="set('trial_days', +$any($event.target).value)"></label>
            <label class="fx-label">Setup fee (per property)<input class="field mt-1 w-full" type="number" step="0.01" min="0" [value]="p.setup_fee" (input)="set('setup_fee', $any($event.target).value)"></label>
            <label class="fx-label">Integration fee (per property)<input class="field mt-1 w-full" type="number" step="0.01" min="0" [value]="p.integration_fee" (input)="set('integration_fee', $any($event.target).value)"></label>
            <label class="fx-label">Minimum term (months)<input class="field mt-1 w-full" type="number" min="0" [value]="p.min_term_months" (input)="set('min_term_months', +$any($event.target).value)"></label>
            <label class="fx-label">Order<input class="field mt-1 w-full" type="number" min="0" [value]="p.sort_order" (input)="set('sort_order', +$any($event.target).value)"></label>
            <label class="fx-label md:col-span-2">Description<textarea class="field mt-1 w-full" rows="2" [value]="p.description" (input)="set('description', $any($event.target).value)"></textarea></label>
            <label class="fx-label md:col-span-2">Features (one per line, on the contract)<textarea class="field mt-1 w-full" rows="2" [value]="p.features" (input)="set('features', $any($event.target).value)"></textarea></label>
          </div>
          <div>
            <p class="fx-label">What it opens <span class="font-normal text-slate-500">(tick a whole group, or single reports of other groups)</span></p>
            <div class="mt-2 grid max-h-80 gap-2 overflow-y-auto rounded-lg border border-slate-200 p-3 md:grid-cols-2 dark:border-slate-700">
              @for (g of groups(); track g.id) {
                <div class="rounded-md p-2" [class.bg-sky-50]="p.groups.includes(g.id)" [class.dark:bg-sky-500/10]="p.groups.includes(g.id)">
                  <label class="help-inline-check font-medium"><input type="checkbox" [checked]="p.groups.includes(g.id)" (change)="toggle('groups', g.id, $any($event.target).checked)">
                    <i class="fas text-xs" [class]="g.icon + ' text-' + g.color + '-600'"></i> {{ g.name }} <span class="text-xs font-normal text-slate-500">({{ g.reports.length }})</span></label>
                  @if (!p.groups.includes(g.id) && g.reports.length) {
                    <div class="ml-6 mt-1 flex flex-wrap gap-x-3 gap-y-1">
                      @for (r of g.reports; track r.id) {
                        <label class="help-inline-check text-xs"><input type="checkbox" [checked]="p.reports.includes(r.id)" (change)="toggle('reports', r.id, $any($event.target).checked)"> {{ r.name }}</label>
                      }
                    </div>
                  }
                </div>
              } @empty { <p class="text-sm text-slate-500">No report group yet (account menu, Reports & groups).</p> }
            </div>
          </div>
          <label class="help-inline-check"><input type="checkbox" [checked]="p.is_active" (change)="set('is_active', $any($event.target).checked)"> Active (offered on new contracts)</label>
          <div class="flex justify-between"><button type="button" class="btn btn-secondary btn-sm" (click)="draft.set(null)">Cancel</button>
            <button class="btn btn-primary" type="submit" [disabled]="busy()"><i class="fas fa-check"></i> Save</button></div>
        </form>
      }
    </dialog>`,
})
export class FinancePlansPage {
  private api = inject(FinanceApi);
  private snack = inject(Snackbar);
  readonly plans = signal<Plan[]>([]);
  readonly groups = signal<CatalogGroup[]>([]);
  readonly periods = signal<Choice[]>([]);
  readonly pricings = signal<Choice[]>([]);
  readonly currency = signal('USD');
  readonly draft = signal<Plan | null>(null);
  readonly errors = signal<Record<string, string[]>>({});
  readonly busy = signal(false);
  readonly money = money;
  private dlg = viewChild.required<ElementRef<HTMLDialogElement>>('dlg');

  constructor() {
    this.load();
    effect(() => {
      const el = this.dlg().nativeElement, open = !!this.draft();
      if (open && !el.open) el.showModal(); else if (!open && el.open) el.close();
    });
  }
  load() { this.api.plans().subscribe(d => { this.plans.set(d.plans); this.groups.set(d.groups); this.periods.set(d.periods); this.pricings.set(d.pricings); this.currency.set(d.currency); }); }
  per(m: number) { return ({ 1: 'month', 3: 'quarter', 6: '6 months', 12: 'year' } as Record<number, string>)[m] ?? `${m} months`; }
  err(k: string) { return this.errors()[k] ?? []; }
  set(k: keyof Plan, v: unknown) { const p = this.draft(); if (p) this.draft.set({ ...p, [k]: v }); }
  toggle(k: 'groups' | 'reports', id: number, on: boolean) {
    const p = this.draft(); if (!p) return;
    const s = new Set(p[k]); on ? s.add(id) : s.delete(id);
    this.draft.set({ ...p, [k]: [...s] });
  }
  edit(p: Plan | null) {
    this.errors.set({});
    this.draft.set(p ? { ...p, groups: [...p.groups], reports: [...p.reports] } : {
      id: null, code: '', name: '', description: '', features: '', billing_months: 1, pricing: 'property', price: '0', currency: this.currency(),
      setup_fee: '0', integration_fee: '0', trial_days: 0, min_term_months: 12, sort_order: (this.plans().length + 1) * 10,
      is_active: true, groups: [], reports: [] });
  }
  save(e: Event) {
    e.preventDefault();
    const p = this.draft(); if (!p) return;
    this.busy.set(true);
    this.api.savePlan(p).subscribe({
      next: r => { this.busy.set(false); this.draft.set(null); this.snack.success(r.message); this.load(); },
      error: (err: HttpErrorResponse) => { this.busy.set(false); this.errors.set(err.error?.errors ?? {}); this.snack.error(err.error?.detail ?? 'Check the fields.'); },
    });
  }
  async remove(p: Plan) {
    if (!await askConfirm({ title: 'Delete plan', message: `Delete "${p.name}"?`, ok: 'Delete', tone: 'danger' })) return;
    this.api.deletePlan(p.id!).subscribe({
      next: r => { this.snack.success(r.message); this.load(); },
      error: (err: HttpErrorResponse) => this.snack.error(err.error?.detail ?? 'Not deleted.'),
    });
  }
}
