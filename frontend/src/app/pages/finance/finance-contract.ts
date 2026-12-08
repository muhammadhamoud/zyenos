import { Component, ElementRef, computed, effect, inject, input, signal, untracked, viewChild } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { Observable } from 'rxjs';
import { Snackbar } from '../../shared/snackbar';
import { askConfirm } from '../../shared/confirm';
import { PageHeading } from '../../core/page-heading';
import { FinanceTabs } from './finance-tabs';
import { ContractDetail, FinanceApi, Msg, STATUS_BADGE, STATUS_LABEL, localToday, money } from './finance.api';

type Dialog = 'sign' | 'end' | 'suspend' | 'renew' | null;

/** One contract (site owner): its terms and billing contact, the properties on plans, extra fees, what the next
 *  invoice will be, and its life: send for signature, sign (or the customer signs on the public link), suspend,
 *  resume, renew, end. Signing switches on the plans' reports and starts invoicing (apps/finance/services.py). */
@Component({
  selector: 'app-finance-contract',
  imports: [FinanceTabs, RouterLink, DatePipe],
  template: `
    <app-finance-tabs tab="contracts" />
    @if (d(); as d) {
      <div class="card mt-4">
        <div class="toolbar">
          <div class="flex flex-wrap items-center gap-3">
            <a routerLink="/finance/contracts" class="btn btn-ghost btn-sm"><i class="fas fa-arrow-left text-xs"></i> Contracts</a>
            <h2 class="text-lg font-semibold">{{ d.number }}</h2>
            <span class="badge" [class]="badge(d.status)">{{ d.status_label }}</span>
            <span class="text-sm text-slate-500">{{ d.organization }}</span>
          </div>
          <div class="toolbar-actions">
            <a class="btn btn-secondary btn-sm" [href]="d.pdf_url" target="_blank" rel="noopener"><i class="fas fa-file-pdf"></i> PDF</a>
            <a class="btn btn-secondary btn-sm" [href]="'/api/app/finance/statement/' + d.organization_id + '/?view=1'" target="_blank" rel="noopener" title="Statement of account of {{ d.organization }}"><i class="fas fa-file-alt"></i> Statement</a>
            @if (d.status !== 'draft' && d.status !== 'cancelled') {
              <button type="button" class="btn btn-secondary btn-sm" (click)="copy(d.public_url)"><i class="fas fa-link"></i> Copy customer link</button>
            }
            @if (d.status === 'draft' || d.status === 'cancelled') {
              <button type="button" class="btn btn-ghost btn-sm text-rose-600" (click)="remove(d)"><i class="fas fa-trash"></i> Delete</button>
            }
            @if (d.editable) {
              <button type="button" class="btn btn-ghost btn-sm text-rose-600" (click)="act('cancel', 'Cancel contract', 'The draft is closed; nothing was billed.')">Cancel</button>
              <button type="button" class="btn btn-secondary btn-sm" (click)="act('send', 'Send for signature', 'E-mail the agreement with its online signing link to ' + (d.values['billing_email'] || 'the billing contact') + '?')"><i class="fas fa-paper-plane"></i> {{ d.status === 'sent' ? 'Send again' : 'Send for signature' }}</button>
              <button type="button" class="btn btn-primary btn-sm" (click)="open('sign')"><i class="fas fa-signature"></i> Record signature</button>
            }
            @if (d.status === 'active') {
              <button type="button" class="btn btn-secondary btn-sm" (click)="act('bill', 'Bill now', 'Invoice what is due today (periods reached and one-time fees not billed yet)?')"><i class="fas fa-file-invoice"></i> Bill now</button>
              <button type="button" class="btn btn-secondary btn-sm" (click)="open('suspend')"><i class="fas fa-pause"></i> Suspend</button>
            }
            @if (d.status === 'suspended') { <button type="button" class="btn btn-primary btn-sm" (click)="act('resume', 'Resume', 'Switch the reports and the properties this suspension switched off on again?')"><i class="fas fa-play"></i> Resume</button> }
            @if (d.live || d.status === 'ended') { <button type="button" class="btn btn-secondary btn-sm" (click)="open('renew')"><i class="fas fa-redo"></i> Renew</button> }
            @if (d.live) { <button type="button" class="btn btn-ghost btn-sm text-rose-600" (click)="open('end')"><i class="fas fa-stop"></i> End</button> }
          </div>
        </div>
        @if (d.end_reason) { <div class="dm-note mx-5 mb-4">{{ d.end_reason }}</div> }
        <div class="grid gap-4 px-5 pb-5 text-sm md:grid-cols-5">
          <div><p class="text-xs text-slate-500">Term</p><p class="font-medium">{{ d.starts_on ? (d.starts_on | date: 'd MMM y') : 'On signature' }} – {{ d.ends_on ? (d.ends_on | date: 'd MMM y') : d.values['term_months'] + ' months' }}</p>
            <p class="text-xs text-slate-500">{{ d.values['auto_renew'] ? 'Renews by itself' + (+d.values['renewal_uplift_pct'] ? ', +' + (+d.values['renewal_uplift_pct']) + '%' : '') : 'Ends at the term' }}</p></div>
          <div><p class="text-xs text-slate-500">Billing</p><p class="font-medium">{{ d.billing_label }}, {{ d.values['billing_timing'] === 'advance' ? 'in advance' : 'in arrears' }}</p></div>
          <div><p class="text-xs text-slate-500">Billed until</p><p class="font-medium">{{ d.billed_until ? (d.billed_until | date: 'd MMM y') : '–' }}</p></div>
          <div><p class="text-xs text-slate-500">Next invoice</p><p class="font-medium">{{ d.next_invoice_on ? (d.next_invoice_on | date: 'd MMM y') : '–' }}</p></div>
          <div><p class="text-xs text-slate-500">Signed</p><p class="font-medium">@if (d.signed.on) { {{ d.signed.name }}, {{ d.signed.on | date: 'd MMM y' }} ({{ d.signed.via === 'online' ? 'online' : 'recorded' }}) } @else { Not yet }</p>
            @if (d.signed.file) { <a [href]="d.signed.file" target="_blank" class="link text-xs">Signed copy</a> }</div>
        </div>
      </div>

      <dialog #dlg class="cf-dialog w-[min(32rem,calc(100vw-2rem))]" (close)="dialog.set(null)">
        @if (dialog(); as k) {
          <form class="space-y-4 p-5" (submit)="submitDialog($event, k)">
            <h2 class="text-base font-semibold">{{ dialogTitle[k] }}</h2>
            @if (k === 'sign') {
              <p class="text-sm text-slate-600 dark:text-slate-300">Record a signature received on paper or by e-mail. The reports switch on, one-time fees are invoiced and billing starts.</p>
              <label class="fx-label">Signed by *<input class="field mt-1 w-full" name="name" required [value]="d.organization_detail.signatory"></label>
              <label class="fx-label">Title<input class="field mt-1 w-full" name="title"></label>
              <label class="fx-label">E-mail<input class="field mt-1 w-full" type="email" name="email" [value]="d.organization_detail.signatory_email"></label>
              <label class="fx-label">Signed on<input class="field mt-1 w-full" type="date" name="signed_on" [value]="today"></label>
            } @else if (k === 'end') {
              <p class="text-sm text-slate-600 dark:text-slate-300">Today ends it now (reports off). A later date keeps it running and billed until then.</p>
              <label class="fx-label">Ends on<input class="field mt-1 w-full" type="date" name="ends_on" [value]="today"></label>
              <label class="fx-label">Reason<input class="field mt-1 w-full" name="reason"></label>
            } @else if (k === 'suspend') {
              <p class="text-sm text-slate-600 dark:text-slate-300">The reports and the contract's properties switch off (a property another active contract covers stays on); billing continues. Resume to switch them on again.</p>
              <label class="fx-label">Reason<input class="field mt-1 w-full" name="reason" value="Suspended by the site team"></label>
            } @else {
              <label class="fx-label">Months to add<input class="field mt-1 w-full" type="number" min="1" name="months" [value]="d.values['term_months']"></label>
              @if (+d.values['renewal_uplift_pct']) {
                <label class="help-inline-check"><input type="checkbox" name="uplift" value="1"> Raise the prices by {{ +d.values['renewal_uplift_pct'] }}% (subscriptions and recurring fees from the new term)</label>
              }
            }
            <div class="flex justify-between"><button type="button" class="btn btn-secondary btn-sm" (click)="dialog.set(null)">Cancel</button>
              <button class="btn btn-primary btn-sm" type="submit" [disabled]="busy()">{{ dialogTitle[k] }}</button></div>
          </form>
        }
      </dialog>

      <div class="mt-4 grid gap-4 xl:grid-cols-3">
        <div class="space-y-4 xl:col-span-2">
          <!-- subscriptions -->
          <div class="card">
            <div class="toolbar"><h3 class="text-sm font-semibold">Subscriptions <span class="font-normal text-slate-500">(prices a month, {{ d.currency }}; invoiced {{ d.billing_label.toLowerCase() }})</span></h3></div>
            <div class="table-wrap"><table class="data-table">
              <thead><tr><th>Property</th><th>Plan</th><th class="text-right">Rooms</th><th class="text-right">Price a month</th><th class="text-right">Amount a month</th><th class="text-right">Disc. %</th><th>From</th><th>Free until</th><th></th></tr></thead>
              <tbody>
                @for (l of d.lines; track l.id) {
                  <tr [class.opacity-50]="!l.is_active">
                    <td class="font-medium">{{ l.property_name }}@if (l.ends_on) { <br><span class="text-xs text-slate-500">ends {{ l.ends_on | date: 'd MMM y' }}</span> }</td>
                    <td>{{ l.plan_name }}</td>
                    <td class="text-right">@if (l.per_room) { <input class="field w-24 text-right" type="number" step="any" min="1" [value]="l.quantity" [disabled]="!l.is_active" title="Rooms charged" (change)="saveLine(l.id, { quantity: $any($event.target).value })"> } @else { <span class="text-slate-400">–</span> }</td>
                    <td class="text-right"><input class="field w-28 text-right" type="number" step="0.01" [value]="l.price" [disabled]="!l.is_active" [title]="l.per_room ? 'Per room' : 'Per property'" (change)="saveLine(l.id, { price: $any($event.target).value })">@if (l.per_room) { <br><span class="text-xs text-slate-500">per room</span> }</td>
                    <td class="text-right whitespace-nowrap">{{ money(l.amount, d.currency) }}</td>
                    <td class="text-right"><input class="field w-20 text-right" type="number" step="0.01" [value]="l.discount_pct" [disabled]="!l.is_active" (change)="saveLine(l.id, { discount_pct: $any($event.target).value })"></td>
                    <td class="whitespace-nowrap text-sm">{{ l.starts_on ? (l.starts_on | date: 'd MMM y') : 'Start' }}</td>
                    <td class="whitespace-nowrap text-sm">{{ l.free_until ? (l.free_until | date: 'd MMM y') : '–' }}</td>
                    <td class="text-right">@if (l.is_active) { <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" [title]="d.editable ? 'Remove' : 'End this subscription today'" (click)="removeLine(l.id, l.property_name)"><i class="fas" [class]="d.editable ? 'fa-trash' : 'fa-stop'"></i></button> }</td>
                  </tr>
                } @empty { <tr><td colspan="9" class="text-center text-slate-500">No property on a plan yet.</td></tr> }
              </tbody>
            </table></div>
            @if (d.totals.month !== '0.00') {
              <div class="flex flex-wrap justify-end gap-x-6 gap-y-1 border-t border-slate-100 px-5 py-3 text-sm dark:border-slate-800">
                <span>A month <b>{{ money(d.totals.month, d.currency) }}</b></span>
                @if (d.totals.months > 1) { <span>Each invoice ({{ d.totals.months }} months) <b>{{ money(d.totals.invoice, d.currency) }}</b></span> }
                @if (d.totals.term) { <span>Term ({{ d.totals.term_months }} months) <b>{{ money(d.totals.term, d.currency) }}</b></span> }
                <span class="text-xs text-slate-500 self-center">before tax and free trial days</span>
              </div>
            }
            @if (d.status !== 'ended' && d.status !== 'cancelled') {
              <form class="grid gap-3 border-t border-slate-100 p-5 md:grid-cols-6 dark:border-slate-800" (submit)="addLine($event)">
                <label class="fx-label md:col-span-2">Property<select class="field mt-1 w-full" name="property">
                  <option value="__all">Each property not on this plan yet</option>
                  <option value="">The whole organization (one price, properties added later included)</option>
                  @for (p of d.properties; track p.id) { <option [value]="p.id">{{ p.name }}{{ p.total_rooms ? ' · ' + p.total_rooms + ' rooms' : '' }}{{ p.is_active ? '' : ' (inactive)' }}</option> }
                </select></label>
                <label class="fx-label md:col-span-2">Plan<select class="field mt-1 w-full" name="plan" required>
                  @for (p of d.choices.plans; track p.id) { @if (p.is_active) { <option [value]="p.id">{{ p.name }} · {{ money(p.price, p.currency) }}{{ p.per_room ? ' per room' : '' }} a month</option> } }
                </select></label>
                <label class="fx-label">Price a month (empty: the plan's)<input class="field mt-1 w-full" type="number" step="0.01" name="price"></label>
                <label class="fx-label" title="Per-room plans only">Rooms (empty: the property's)<input class="field mt-1 w-full" type="number" step="any" min="1" name="rooms"></label>
                <label class="fx-label">Discount %<input class="field mt-1 w-full" type="number" step="0.01" name="discount_pct" value="0"></label>
                <label class="help-inline-check md:col-span-3"><input type="checkbox" name="with_fees" checked> Add the plan's setup and integration fees (one time)</label>
                <div class="md:col-span-2 md:text-right"><button class="btn btn-primary btn-sm" type="submit" [disabled]="busy() || !d.choices.plans.length"><i class="fas fa-plus"></i> Add subscription</button></div>
                @if (!d.choices.plans.length) { <p class="text-sm text-slate-500 md:col-span-6">Create a plan first on <a routerLink="/finance/plans" class="link">Plans</a>.</p> }
              </form>
            }
          </div>

          <!-- fees -->
          <div class="card">
            <div class="toolbar"><h3 class="text-sm font-semibold">Fees</h3></div>
            <div class="table-wrap"><table class="data-table">
              <thead><tr><th>Fee</th><th>Billed</th><th class="text-right">Qty</th><th class="text-right">Amount</th><th>Invoice</th><th></th></tr></thead>
              <tbody>
                @for (ch of d.charges; track ch.id) {
                  <tr><td><span class="font-medium">{{ ch.description }}</span><br><span class="text-xs text-slate-500">{{ ch.kind_label }}{{ ch.taxable ? '' : ' · no tax' }}</span></td>
                    <td class="text-sm">{{ ch.billing_label }}@if (ch.bill_on) { <br><span class="text-xs text-slate-500">on {{ ch.bill_on | date: 'd MMM y' }}</span> }@if (ch.ends_on) { <br><span class="text-xs text-slate-500">until {{ ch.ends_on | date: 'd MMM y' }}</span> }</td>
                    <td class="text-right">{{ +ch.quantity }}</td><td class="text-right whitespace-nowrap">{{ money(ch.amount) }}</td>
                    <td>@if (ch.invoice_id) { <a [routerLink]="['/finance/invoices', ch.invoice_id]" class="link">{{ ch.invoice }}</a> } @else { <span class="text-xs text-slate-400">{{ ch.billing === 'one_time' ? 'Not billed yet' : 'Each invoice' }}</span> }</td>
                    <td class="text-right">@if (!ch.invoice_id) { <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" title="Remove" (click)="removeCharge(ch.id, ch.description)"><i class="fas fa-trash"></i></button> }</td></tr>
                } @empty { <tr><td colspan="6" class="text-center text-slate-500">No fee.</td></tr> }
              </tbody>
            </table></div>
            @if (d.totals.month !== '0.00') {
              <div class="flex flex-wrap justify-end gap-x-6 gap-y-1 border-t border-slate-100 px-5 py-3 text-sm dark:border-slate-800">
                <span>A month <b>{{ money(d.totals.month, d.currency) }}</b></span>
                @if (d.totals.months > 1) { <span>Each invoice ({{ d.totals.months }} months) <b>{{ money(d.totals.invoice, d.currency) }}</b></span> }
                @if (d.totals.term) { <span>Term ({{ d.totals.term_months }} months) <b>{{ money(d.totals.term, d.currency) }}</b></span> }
                <span class="text-xs text-slate-500 self-center">before tax and free trial days</span>
              </div>
            }
            @if (d.status !== 'ended' && d.status !== 'cancelled') {
              <form class="grid gap-3 border-t border-slate-100 p-5 md:grid-cols-6 dark:border-slate-800" (submit)="addCharge($event)">
                <label class="fx-label md:col-span-2">From the price list<select class="field mt-1 w-full" name="fee" (change)="feeChosen($any($event.target).value)">
                  <option value="">Custom fee</option>
                  @for (f of d.choices.fees; track f.id) { <option [value]="f.id">{{ f.name }} · {{ money(f.amount, f.currency) }} ({{ f.billing_label }})</option> }
                </select></label>
                <label class="fx-label md:col-span-2">Description<input class="field mt-1 w-full" name="description" [value]="fee()?.name ?? ''"></label>
                <label class="fx-label">Amount<input class="field mt-1 w-full" type="number" step="0.01" name="amount" [value]="fee()?.amount ?? ''"></label>
                <label class="fx-label">Quantity<input class="field mt-1 w-full" type="number" step="0.01" name="quantity" value="1"></label>
                <label class="fx-label">Type<select class="field mt-1 w-full" name="kind">@for (k of d.choices.kinds; track k.value) { <option [value]="k.value" [selected]="k.value === (fee()?.kind ?? 'other')">{{ k.label }}</option> }</select></label>
                <label class="fx-label">Billed<select class="field mt-1 w-full" name="billing">@for (b of d.choices.billings; track b.value) { <option [value]="b.value" [selected]="b.value === (fee()?.billing ?? 'one_time')">{{ b.label }}</option> }</select></label>
                <label class="fx-label md:col-span-2">Property<select class="field mt-1 w-full" name="property">
                  <option value="">The contract (once)</option>
                  @if (fee()?.per_property) { <option value="__each" selected>Each property on the contract</option> }
                  @for (p of d.properties; track p.id) { <option [value]="p.id">{{ p.name }}</option> }</select></label>
                <label class="fx-label">Bill on (one time)<input class="field mt-1 w-full" type="date" name="bill_on"></label>
                <div class="flex items-end justify-end"><button class="btn btn-primary btn-sm" type="submit" [disabled]="busy()"><i class="fas fa-plus"></i> Add fee</button></div>
              </form>
            }
          </div>

          <!-- next invoice -->
          <div class="card p-5">
            <h3 class="mb-2 text-sm font-semibold">Next invoice{{ d.editable ? ' (once signed)' : '' }}</h3>
            @if (d.preview.period) {
              <p class="text-sm text-slate-600 dark:text-slate-300">{{ d.preview.on | date: 'd MMM y' }} · period {{ d.preview.period[0] | date: 'd MMM y' }} – {{ d.preview.period[1] | date: 'd MMM y' }}</p>
              <table class="mt-2 w-full text-sm">
                @for (l of d.preview.lines; track $index) { <tr class="border-b border-slate-100 dark:border-slate-800"><td class="py-1">{{ l.description }} <span class="text-xs text-slate-500">{{ l.detail }}</span></td><td class="text-right whitespace-nowrap">{{ money(l.amount) }}</td></tr> }
                <tr><td class="pt-2 text-slate-500">Before tax</td><td class="pt-2 text-right">{{ money(d.preview.net, d.currency) }}</td></tr>
                <tr class="font-semibold"><td>With tax</td><td class="text-right">{{ money(d.preview.total, d.currency) }}</td></tr>
              </table>
              @if (d.live) { <button type="button" class="btn btn-ghost btn-sm mt-2" (click)="act('notice', 'Send notice', 'E-mail the customer what this invoice will be?')"><i class="fas fa-envelope"></i> Send the customer this notice now</button> }
            } @else { <p class="text-sm text-slate-500">Nothing to bill{{ d.status === 'ended' ? ': the contract has ended' : '' }}.</p> }
          </div>

          <div class="card">
            <div class="toolbar"><h3 class="text-sm font-semibold">Invoices</h3></div>
            <div class="table-wrap"><table class="data-table">
              <thead><tr><th>Invoice</th><th>Type</th><th>Issued</th><th class="text-right">Total</th><th class="text-right">Balance</th><th>Status</th></tr></thead>
              <tbody>
                @for (i of d.invoices; track i.id) {
                  <tr><td><a [routerLink]="['/finance/invoices', i.id]" class="link">{{ i.number }}</a>@if (i.property) { <span class="text-xs text-slate-500"> · {{ i.property }}</span> }</td>
                    <td class="text-sm">{{ i.kind_label }}</td><td>{{ i.issue_date ? (i.issue_date | date: 'd MMM y') : '–' }}</td>
                    <td class="text-right whitespace-nowrap">{{ money(i.total) }}</td><td class="text-right whitespace-nowrap">{{ money(i.balance) }}</td>
                    <td><span class="badge" [class]="badge(i.status)">{{ statusLabel(i.status) }}</span></td></tr>
                } @empty { <tr><td colspan="6" class="text-center text-slate-500">No invoice yet.</td></tr> }
              </tbody>
            </table></div>
          </div>
        </div>

        <!-- terms -->
        <div class="space-y-4">
          <form class="card space-y-3 p-5" (submit)="saveTerms($event)">
            <h3 class="text-sm font-semibold">Terms and billing contact</h3>
            @if (d.live) { <p class="text-xs text-slate-500"><i class="fas fa-lock mr-1"></i>Signed: currency, billing period, timing, start, term, tax and invoice split are fixed (renew or end to change them).</p> }
            @for (f of termFields; track f[0]) {
              <label class="fx-label" [class.help-inline-check]="f[2] === 'check'">
                @if (f[2] === 'check') {
                  <input type="checkbox" [checked]="!!vals()[f[0]]" [disabled]="locked(f[0])" (change)="setVal(f[0], $any($event.target).checked)"> {{ f[1] }}
                } @else {
                  {{ f[1] }}
                  @if (f[2] === 'area') { <textarea class="field mt-1 w-full" rows="3" [value]="vals()[f[0]] ?? ''" (input)="setVal(f[0], $any($event.target).value)"></textarea> }
                  @else if (f[2] === 'period') { <select class="field mt-1 w-full" [disabled]="locked(f[0])" (change)="setVal(f[0], +$any($event.target).value); saveTerms($event)">
                    @for (p of d.choices.periods; track p.value) { <option [value]="p.value" [selected]="p.value === vals()[f[0]]">{{ p.label }}</option> }</select>
                    @if (!d.live) { <span class="mt-1 block text-xs font-normal text-slate-500">How often it is invoiced (saved at once). Prices stay per month: a yearly invoice charges 12 months.</span> } }
                  @else if (f[2] === 'timing') { <select class="field mt-1 w-full" [disabled]="locked(f[0])" (change)="setVal(f[0], $any($event.target).value)">
                    @for (p of d.choices.timings; track p.value) { <option [value]="p.value" [selected]="p.value === vals()[f[0]]">{{ p.label }}</option> }</select> }
                  @else { <input class="field mt-1 w-full" [type]="f[2]" [step]="f[2] === 'number' ? 'any' : null" [disabled]="locked(f[0])" [value]="vals()[f[0]] ?? ''" (input)="setVal(f[0], $any($event.target).value)"> }
                }
                @for (e of errors()[f[0]] ?? []; track e) { <span class="help-error">{{ e }}</span> }
              </label>
            }
            <button class="btn btn-primary btn-sm" type="submit" [disabled]="busy()"><i class="fas fa-check"></i> Save</button>
          </form>
          @if (d.live || d.status === 'sent') {
            <div class="card space-y-2 p-5">
              <h3 class="text-sm font-semibold">Signed copy</h3>
              <input type="file" accept=".pdf,.png,.jpg,.jpeg" class="text-sm" (change)="upload($any($event.target).files?.[0])">
              <button type="button" class="btn btn-ghost btn-sm" (click)="act('reset_link', 'New customer link', 'Make a new public link? The old one stops working.')"><i class="fas fa-key"></i> New customer link</button>
            </div>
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
export class FinanceContractPage {
  private api = inject(FinanceApi);
  private snack = inject(Snackbar);
  private router = inject(Router);
  private heading = inject(PageHeading);
  readonly id = input.required<string>();
  readonly d = signal<ContractDetail | null>(null);
  readonly vals = signal<Record<string, any>>({});
  readonly errors = signal<Record<string, string[]>>({});
  readonly busy = signal(false);
  readonly dialog = signal<Dialog>(null);
  readonly feeId = signal<string>('');
  readonly fee = computed(() => this.d()?.choices.fees.find(f => '' + f.id === this.feeId()) ?? null);
  readonly money = money;
  readonly today = localToday();
  readonly dialogTitle: Record<string, string> = { sign: 'Record signature', end: 'End contract', suspend: 'Suspend', renew: 'Renew' };
  readonly termFields: [string, string, string][] = [
    ['title', 'Title', 'text'], ['billing_months', 'Billing period', 'period'], ['billing_timing', 'Invoiced', 'timing'],
    ['currency', 'Currency', 'text'], ['starts_on', 'Starts on (empty: on signature)', 'date'], ['term_months', 'Term (months)', 'number'],
    ['ends_on', 'Ends on', 'date'], ['auto_renew', 'Renews by itself at the end of the term', 'check'],
    ['renewal_uplift_pct', 'Price uplift on renewal (%)', 'number'],
    ['payment_terms_days', 'Payment terms (days)', 'number'], ['tax_rate', 'Tax %', 'number'],
    ['invoice_per_property', 'One invoice per property', 'check'], ['billing_name', 'Bill to (name)', 'text'],
    ['billing_email', 'Billing e-mail', 'email'], ['billing_cc', 'Copy to (commas)', 'text'], ['billing_address', 'Billing address', 'area'],
    ['billing_tax_number', 'Customer TRN', 'text'], ['purchase_order', 'PO number', 'text'], ['terms', 'Terms and conditions', 'area'],
    ['notes', 'Internal notes (never shown)', 'area'],
  ];
  private dlg = viewChild<ElementRef<HTMLDialogElement>>('dlg');

  constructor() {
    effect(() => { const id = this.id(); untracked(() => this.load(+id)); });
    effect(() => {
      const el = this.dlg()?.nativeElement, open = !!this.dialog();
      if (!el) return;
      if (open && !el.open) el.showModal(); else if (!open && el.open) el.close();
    });
  }

  load(id = +this.id()) {
    this.api.contract(id).subscribe(d => {
      this.d.set(d); this.vals.set({ ...d.values });
      this.heading.set(`Contract ${d.number}`, `${d.organization} · ${STATUS_LABEL[d.status] ?? d.status}`);
    });
  }
  badge(s: string) { return STATUS_BADGE[s] ?? 'badge'; }
  statusLabel(s: string) { return STATUS_LABEL[s] ?? s; }
  locked(f: string) { return this.d()?.locked.includes(f) ?? false; }
  setVal(k: string, v: unknown) { this.vals.update(x => ({ ...x, [k]: v })); }
  open(k: Dialog) { this.dialog.set(k); }
  feeChosen(id: string) { this.feeId.set(id); }

  private run(obs: Observable<Msg>, after?: () => void) {
    this.busy.set(true);
    obs.subscribe({
      next: m => { this.busy.set(false); this.errors.set({}); this.snack.success(m.message); after?.(); this.load(); },
      error: (e: HttpErrorResponse) => {
        this.busy.set(false);
        if (e.error?.errors) this.errors.set(e.error.errors);
        this.snack.error(e.error?.detail ?? (e.error?.errors ? 'Check the fields.' : 'Not saved.'));
      },
    });
  }

  saveTerms(e: Event) {
    e.preventDefault();
    const v = { ...this.vals() };
    for (const k of ['starts_on', 'ends_on']) if (v[k] === '') v[k] = null;
    this.run(this.api.saveContract(+this.id(), v));
  }
  async remove(d: ContractDetail) {
    if (!await askConfirm({ title: 'Delete contract', message: `Delete ${d.number} for good, with its subscriptions, fees and history?`, ok: 'Delete', tone: 'danger' })) return;
    this.api.deleteContract(d.id).subscribe({
      next: r => { this.snack.success(r.message); this.router.navigate(['/finance/contracts']); },
      error: (e: HttpErrorResponse) => this.snack.error(e.error?.detail ?? 'Not deleted.'),
    });
  }
  async act(action: string, title: string, message: string) {
    if (await askConfirm({ title, message, ok: title, tone: action === 'cancel' ? 'danger' : undefined }))
      this.run(this.api.contractAction(+this.id(), { action }));
  }
  submitDialog(e: Event, k: Exclude<Dialog, null>) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target as HTMLFormElement));
    this.run(this.api.contractAction(+this.id(), { action: k, ...body }), () => this.dialog.set(null));
  }
  addLine(e: Event) {
    e.preventDefault();
    const form = e.target as HTMLFormElement;
    const f = Object.fromEntries(new FormData(form)) as Record<string, any>;
    const body: Record<string, any> = { plan: f['plan'], price: f['price'] || null, rooms: f['rooms'] || null, discount_pct: f['discount_pct'] || 0, with_fees: !!f['with_fees'] };
    if (f['property'] === '__all') body['all_properties'] = true; else body['property'] = f['property'] || null;
    this.run(this.api.saveLine(+this.id(), body), () => form.reset());
  }
  saveLine(lid: number, body: Record<string, any>) { this.run(this.api.saveLine(+this.id(), body, lid)); }
  async removeLine(lid: number, name: string) {
    const editable = this.d()!.editable;
    if (await askConfirm({ title: editable ? 'Remove subscription' : 'End subscription', tone: 'danger', ok: editable ? 'Remove' : 'End today',
      message: editable ? `Remove ${name} and its unbilled one-time fees?` : `${name} is billed up to today, then its reports switch off.` }))
      this.run(this.api.removeLine(+this.id(), lid));
  }
  addCharge(e: Event) {
    e.preventDefault();
    const form = e.target as HTMLFormElement;
    const f = Object.fromEntries(new FormData(form)) as Record<string, any>;
    const body: Record<string, any> = { ...f, taxable: this.fee()?.taxable ?? true, bill_on: f['bill_on'] || null };
    if (f['property'] === '__each') { body['property'] = null; body['each_property'] = true; }
    if (!f['fee']) delete body['fee'];
    this.run(this.api.saveCharge(+this.id(), body), () => { form.reset(); this.feeId.set(''); });
  }
  async removeCharge(cid: number, name: string) {
    if (await askConfirm({ title: 'Remove fee', message: `Remove "${name}"? A recurring fee already billed simply stops.`, ok: 'Remove', tone: 'danger' }))
      this.run(this.api.removeCharge(+this.id(), cid));
  }
  upload(file: File | undefined) { if (file) this.run(this.api.uploadSigned(+this.id(), file)); }
  copy(url: string) { navigator.clipboard?.writeText(url).then(() => this.snack.success('Customer link copied: it opens without signing in.')); }
}
