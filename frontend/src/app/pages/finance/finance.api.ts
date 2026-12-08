import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { PageInfo } from '../../core/models';

/** Finance (site owner) and Billing (customers). API: apps/api/app/finance.py, apps/api/app/billing.py. */
export interface Choice { value: string | number; label: string; }
export interface Msg { message: string; id?: number; deleted?: boolean; job?: number; }
export type Money = Record<string, string>;

export interface InvoiceRow {
  id: number; number: string; organization: string; organization_id: number; property: string; kind: string;
  kind_label: string; status: string; issue_date: string | null; due_date: string | null; currency: string;
  total: string; balance: string; days_overdue: number; viewed: boolean; period: [string, string] | null;
}
export interface FinEvent { at: string; kind: string; message: string; user: string; }

export type FigureKey = 'mrr' | 'arr' | 'outstanding' | 'overdue' | 'collected_month';
export interface Overview {
  converted: ({ currency: string; table: string; month: string; missing: string[] } & Record<FigureKey, string>) | null;
  currency: string; mrr: Money; arr: Money; outstanding: Money; outstanding_count: number; overdue: Money;
  overdue_count: number; collected_month: Money; drafts: number; contracts: Record<string, number>;
  upcoming: { id: number; number: string; organization: string; on: string; total: string; currency: string; notice_sent: boolean }[];
  overdue_invoices: InvoiceRow[]; recent: InvoiceRow[]; last_run: FinEvent | null; setup_needed: boolean;
}
export interface RunResult {
  message: string; dry_run?: boolean; invoices?: string[]; notices?: string[]; renewal_notices?: string[]; reminders?: string[]; renewed?: string[];
  ended?: string[]; suspended?: string[]; errors?: string[]; job?: number;
}

export interface Fee {
  id: number | null; code: string; name: string; description: string; kind: string; kind_label?: string; billing: string;
  billing_label?: string; amount: string; currency: string; taxable: boolean; per_property: boolean; sort_order: number; is_active: boolean;
}
export interface Plan {
  id: number | null; code: string; name: string; description: string; features: string; billing_months: number;
  billing_label?: string; pricing: string; pricing_label?: string; unit?: string; price: string; monthly?: string; currency: string; setup_fee: string; integration_fee: string;
  trial_days: number; min_term_months: number; sort_order: number; is_active: boolean; groups: number[]; reports: number[];
  items?: string[]; subscriptions?: number;
}
/** The logo on invoices, contracts, statements and finance e-mails, and where it comes from. */
export interface DocLogo { url: string; own: boolean; source: string; }
/** Card payments: whether the server has Stripe keys, and the webhook address to give Stripe. */
export interface StripeInfo { configured: boolean; test_mode: boolean; webhook: boolean; webhook_url: string; }
export interface CatalogGroup { id: number; name: string; icon: string; color: string; reports: { id: number; name: string }[]; }

export interface ContractRow {
  id: number; number: string; title: string; organization: string; organization_id: number; status: string; status_label: string;
  currency: string; billing_label: string; starts_on: string | null; ends_on: string | null; next_invoice_on: string | null;
  lines: number | null; signed_on: string | null; auto_renew: boolean;
}
export interface ContractLine {
  id: number; property: number | null; property_name: string; plan: number; plan_name: string; price: string;
  per_room: boolean; quantity: string; amount: string; discount_pct: string; starts_on: string | null; ends_on: string | null; free_until: string | null; is_active: boolean;
}
export interface ContractCharge {
  id: number; description: string; kind: string; kind_label: string; billing: string; billing_label: string;
  property: number | null; property_name: string; quantity: string; amount: string; taxable: boolean; bill_on: string | null;
  starts_on: string | null; ends_on: string | null; invoice: string; invoice_id: number | null;
}
export interface ContractDetail extends Omit<ContractRow, 'lines'> {
  values: Record<string, any>; editable: boolean; live: boolean; locked: string[];
  signed: { name: string; title: string; email: string; via: string; ip: string | null; on: string | null; file: string };
  end_reason: string; billed_until: string | null; sent_at: string | null; public_url: string; pdf_url: string;
  totals: { month: string; invoice: string; term: string | null; months: number; term_months: number };
  organization_detail: { id: number; name: string; legal_name: string; signatory: string; signatory_email: string };
  properties: { id: number; name: string; code: string; is_active: boolean; total_rooms: number }[];
  lines: ContractLine[]; charges: ContractCharge[];
  preview: { period: [string, string] | null; on: string | null; net: string; total: string; lines: { description: string; detail: string; amount: string }[] };
  invoices: InvoiceRow[]; events: FinEvent[];
  choices: {
    plans: { id: number; name: string; price: string; currency: string; per_room: boolean; billing_label: string; setup_fee: string; integration_fee: string; trial_days: number; is_active: boolean }[];
    fees: Fee[]; periods: Choice[]; timings: Choice[]; kinds: Choice[]; billings: Choice[];
  };
}
export interface InvoiceLine {
  id: number | null; kind: string; description: string; detail: string; quantity: string; unit_price: string;
  discount_pct: string; tax_rate: string; net?: string; tax?: string; total?: string;
}
export interface InvoiceDetail extends InvoiceRow {
  values: Record<string, any>; raw_status: string; status_label: string; editable: boolean;
  contract: { id: number; number: string } | null; property_id: number | null;
  subtotal: string; discount_total: string; tax_total: string; amount_paid: string; amount_credited: string;
  sent_at: string | null; first_viewed_at: string | null; view_count: number; reminders_sent: number; void_reason: string;
  public_url: string; pdf_url: string; lines: InvoiceLine[];
  payments: { id: number; paid_on: string; amount: string; method: string; reference: string; notes: string }[];
  credit_notes: { id: number; number: string; issued_on: string; amount: string; reason: string; pdf_url: string }[];
  events: FinEvent[]; methods: Choice[]; kinds: Choice[]; tax_rate: string; properties: { id: number; name: string }[];
}

export interface BillingData {
  contracts: {
    id: number; number: string; title: string; organization: string; status: string; status_label: string; currency: string;
    billing_label: string; timing: string; payment_terms_days: number; starts_on: string | null; ends_on: string | null;
    auto_renew: boolean; billing_email: string; signed_on: string | null; public_url: string; pdf_url: string;
    subscriptions: { property: string; plan: string; price: string; per_room: boolean; quantity: string; amount: string; discount_pct: string; ends_on: string | null }[];
    next: { on: string; period: [string, string]; total: string } | null;
  }[];
  totals: { currency: string; open: string; overdue: string }[];
  invoices: {
    id: number; number: string; organization: string; property: string; kind: string; status: string;
    issue_date: string | null; due_date: string | null; period: [string, string] | null; currency: string; total: string;
    balance: string; public_url: string; pdf_url: string;
  }[];
  page: PageInfo; status: string; contact: { email: string; phone: string; notice_days: number };
  organizations: { id: number; name: string }[];
}

const B = '/api/app/finance';

@Injectable({ providedIn: 'root' })
export class FinanceApi {
  private http = inject(HttpClient);
  overview() { return this.http.get<Overview>(`${B}/overview/`); }
  run(body: { dry_run?: boolean; day?: string }) { return this.http.post<RunResult>(`${B}/run/`, body); }
  settings() {
    return this.http.get<{ values: Record<string, any>; labels: Record<string, string>; help: Record<string, string>; choices: Record<string, Choice[]>; logo: DocLogo; stripe: StripeInfo }>(`${B}/settings/`);
  }
  uploadLogo(file: File) {
    const f = new FormData(); f.append('file', file);
    return this.http.post<Msg & { logo: DocLogo }>(`${B}/settings/logo/`, f);
  }
  removeLogo() { return this.http.delete<Msg & { logo: DocLogo }>(`${B}/settings/logo/`); }
  saveSettings(v: Record<string, any>) { return this.http.post<Msg>(`${B}/settings/`, v); }
  fees() { return this.http.get<{ fees: Fee[]; kinds: Choice[]; billings: Choice[]; currency: string }>(`${B}/fees/`); }
  saveFee(f: Fee) { return this.http.post<Msg>(`${B}/fees/${f.id ? f.id + '/' : ''}`, f); }
  deleteFee(id: number) { return this.http.delete<Msg>(`${B}/fees/${id}/`); }
  plans() { return this.http.get<{ plans: Plan[]; groups: CatalogGroup[]; periods: Choice[]; pricings: Choice[]; currency: string }>(`${B}/plans/`); }
  savePlan(p: Plan) { return this.http.post<Msg>(`${B}/plans/${p.id ? p.id + '/' : ''}`, p); }
  deletePlan(id: number) { return this.http.delete<Msg>(`${B}/plans/${id}/`); }
  contracts(params: Record<string, string>) {
    return this.http.get<{ contracts: ContractRow[]; page: PageInfo; statuses: Choice[]; organizations: { id: number; name: string; code: string; properties: number }[] }>(`${B}/contracts/`, { params });
  }
  newContract(organization: number) { return this.http.post<Msg>(`${B}/contracts/`, { organization }); }
  contract(id: number) { return this.http.get<ContractDetail>(`${B}/contracts/${id}/`); }
  saveContract(id: number, v: Record<string, any>) { return this.http.post<Msg>(`${B}/contracts/${id}/`, v); }
  saveLine(id: number, body: Record<string, any>, lid?: number) { return this.http.post<Msg>(`${B}/contracts/${id}/lines/${lid ? lid + '/' : ''}`, body); }
  removeLine(id: number, lid: number, ends_on?: string) { return this.http.delete<Msg>(`${B}/contracts/${id}/lines/${lid}/`, { body: { ends_on } }); }
  saveCharge(id: number, body: Record<string, any>, cid?: number) { return this.http.post<Msg>(`${B}/contracts/${id}/charges/${cid ? cid + '/' : ''}`, body); }
  removeCharge(id: number, cid: number) { return this.http.delete<Msg>(`${B}/contracts/${id}/charges/${cid}/`); }
  deleteContract(id: number) { return this.http.delete<Msg>(`${B}/contracts/${id}/`); }
  contractAction(id: number, body: Record<string, any>) { return this.http.post<Msg>(`${B}/contracts/${id}/action/`, body); }
  uploadSigned(id: number, file: File) {
    const f = new FormData(); f.append('file', file);
    return this.http.post<Msg>(`${B}/contracts/${id}/signed-file/`, f);
  }
  invoices(params: Record<string, string>) {
    return this.http.get<{ invoices: InvoiceRow[]; page: PageInfo; statuses: Choice[]; organizations: { id: number; name: string }[] }>(`${B}/invoices/`, { params });
  }
  newInvoice(body: { organization: number; property?: number | null; contract?: number | null }) { return this.http.post<Msg>(`${B}/invoices/`, body); }
  invoice(id: number) { return this.http.get<InvoiceDetail>(`${B}/invoices/${id}/`); }
  saveInvoice(id: number, v: Record<string, any>) { return this.http.post<Msg>(`${B}/invoices/${id}/`, v); }
  saveInvoiceLine(id: number, l: InvoiceLine) { return this.http.post<Msg>(`${B}/invoices/${id}/lines/${l.id ? l.id + '/' : ''}`, l); }
  removeInvoiceLine(id: number, lid: number) { return this.http.delete<Msg>(`${B}/invoices/${id}/lines/${lid}/`); }
  invoiceAction(id: number, body: Record<string, any>) { return this.http.post<Msg>(`${B}/invoices/${id}/action/`, body); }
  addPayment(id: number, body: Record<string, any>) { return this.http.post<Msg>(`${B}/invoices/${id}/payments/`, body); }
  removePayment(pid: number) { return this.http.delete<Msg>(`${B}/payments/${pid}/`); }
  credit(id: number, body: Record<string, any>) { return this.http.post<Msg>(`${B}/invoices/${id}/credit/`, body); }
  /** Download links (plain GETs, the browser saves the file). */
  statementUrl(org: number, from = '', to = '') { return `${B}/statement/${org}/?` + new URLSearchParams({ from, to, view: '1' }); }
  exportUrl(from: string, to: string, organization = '') { return `${B}/export/?` + new URLSearchParams({ from, to, organization }); }
  customerStatementUrl(org: number, from = '', to = '') { return '/api/app/billing/statement/?' + new URLSearchParams({ organization: '' + org, from, to, view: '1' }); }
  billing(params: Record<string, string>) { return this.http.get<BillingData>('/api/app/billing/', { params }); }
}

/** "AED 1,234.50" */
export function money(amount: string | number | null | undefined, currency = ''): string {
  const n = Number(amount ?? 0);
  const s = n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return currency ? `${currency} ${s}` : s;
}

/** Amounts per currency on one line: "AED 1,200.00 · USD 300.00" (or "–"). */
export function moneyMap(m: Money | null | undefined): string {
  const e = Object.entries(m ?? {}).filter(([, v]) => Number(v) !== 0);
  return e.length ? e.map(([c, v]) => money(v, c)).join(' · ') : '–';
}

export const STATUS_BADGE: Record<string, string> = {
  draft: 'badge', issued: 'badge-info', partial: 'badge-warning', paid: 'badge-success', void: 'badge-danger', overdue: 'badge-danger',
  sent: 'badge-info', active: 'badge-success', suspended: 'badge-warning', ended: 'badge', cancelled: 'badge-danger',
};
export const STATUS_LABEL: Record<string, string> = {
  draft: 'Draft', issued: 'Issued', partial: 'Partly paid', paid: 'Paid', void: 'Void', overdue: 'Overdue',
  sent: 'Sent for signature', active: 'Active', suspended: 'Suspended', ended: 'Ended', cancelled: 'Cancelled',
};

/** Today as YYYY-MM-DD in the browser's own time zone (toISOString would give the UTC date). */
export function localToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
