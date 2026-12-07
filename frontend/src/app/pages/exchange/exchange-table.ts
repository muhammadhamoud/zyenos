import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Router } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { ClickOutside } from '../../shared/click-outside';
import { DataOpsTabs } from '../dataops/dataops-tabs';
import { ExchangeApi } from './exchange.api';
import { ExchangeTable, SaveResult } from './exchange.models';
import { askConfirm } from '../../shared/confirm';
import { FilePick } from '../../shared/file-pick';

/** One exchange rate table (templates/planning/exchange/table.html): currencies × months of a year (one column for a
 *  constant table), Import/Export, new version or constant copy, details, remove a currency. */
@Component({
  selector: 'app-exchange-table',
  imports: [FilePick, DatePipe, ClickOutside, DataOpsTabs],
  templateUrl: './exchange-table.html',
})
export class ExchangeTablePage {
  private api = inject(ExchangeApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  readonly id = input.required<string>();
  readonly year = input<string>();
  readonly data = signal<ExchangeTable | null>(null);
  readonly missing = signal(false);
  readonly panel = signal<'' | 'excel' | 'copy' | 'settings'>('');
  readonly copyMode = signal<'version' | 'freeze'>('version');
  readonly busy = signal(false);
  readonly notice = signal((history.state?.notice as string) ?? '');
  readonly error = signal('');

  constructor() {
    effect(() => { const id = Number(this.id()), y = Number(this.year() || 0); untracked(() => this.load(id, y || undefined)); });
  }

  private load(id: number, year?: number) {
    this.api.table(id, year).subscribe({
      next: d => { this.data.set(d); this.missing.set(false); this.heading.set(d.table.name, `Exchange rates into ${d.table.target.code}`); },
      error: (e: HttpErrorResponse) => this.missing.set(e.status === 404),
    });
  }

  private reload(message = '') {
    this.busy.set(false); this.error.set(''); if (message) this.notice.set(message);
    const d = this.data(); if (d) this.load(d.table.id, d.year);
  }

  private fail(e: HttpErrorResponse) { this.busy.set(false); this.notice.set(''); this.error.set(e.error?.detail ?? 'That did not work. Try again in a minute.'); }

  setYear(y: number) { this.router.navigate([], { queryParams: { year: y } }); }

  togglePanel(p: 'excel' | 'copy' | 'settings') { this.panel.update(v => v === p ? '' : p); }

  /** Clicks inside a select menu don't close the panel (the menu is drawn outside it). */
  closePanel() { this.panel.set(''); }

  saveGrid(form: HTMLFormElement, event: Event) {
    event.preventDefault();
    const d = this.data()!;
    const fd = new FormData(form);
    const values: Record<string, Record<number, string>> = {};
    for (const r of d.rows) {
      values[r.code] = {};
      for (const m of d.months) values[r.code][m] = String(fd.get(`r-${r.code}-${m}`) ?? '');
    }
    this.busy.set(true);
    this.api.saveGrid(d.table.id, d.year, values, String(fd.get('add') ?? '')).subscribe({
      next: (r: SaveResult) => {
        const n = r.added + r.changed + r.removed;
        const parts = [r.currency_added ? `${r.currency_added} added to the table.` : '',
                       n ? `Saved ${n} rate${n === 1 ? '' : 's'} (${r.added} new, ${r.changed} changed, ${r.removed} removed).` : ''].filter(Boolean);
        this.reload(parts.join(' ') || 'No change to save.');
      },
      error: e => this.fail(e),
    });
  }

  saveDetails(form: HTMLFormElement, event: Event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(form).entries()) as Record<string, string>;
    this.busy.set(true);
    this.api.details(this.data()!.table.id, body).subscribe({
      next: r => { this.panel.set(''); this.reload([r.warning, 'Table details saved.'].filter(Boolean).join(' ')); },
      error: e => this.fail(e),
    });
  }

  async deleteTable() {
    const d = this.data()!;
    if (!await askConfirm({ title: 'Delete table', message: `Delete the table "${d.table.name}" and all its rates?`, ok: 'Delete', tone: 'danger' })) return;
    this.busy.set(true);
    this.api.delete(d.table.id).subscribe({ next: () => this.router.navigate(['/exchange']), error: e => this.fail(e) });
  }

  async removeCurrency(code: string) {
    if (!await askConfirm({ title: 'Remove currency', message: `Remove ${code} and all its rates from this table?`, ok: 'Remove', tone: 'danger' })) return;
    this.busy.set(true);
    this.api.remove(this.data()!.table.id, code).subscribe({ next: () => this.reload(`${code} and its rates removed from the table.`), error: e => this.fail(e) });
  }

  copy(form: HTMLFormElement, event: Event) {
    event.preventDefault();
    const body = { ...(Object.fromEntries(new FormData(form).entries()) as Record<string, string>), mode: this.copyMode() };
    this.busy.set(true);
    this.api.copy(this.data()!.table.id, body).subscribe({
      next: r => { this.panel.set(''); this.busy.set(false); this.router.navigate(['/exchange', r.id], { state: { notice: `Table "${r.name}" created.` } }); },
      error: e => this.fail(e),
    });
  }

  importFile(form: HTMLFormElement, event: Event) {
    event.preventDefault();
    this.busy.set(true);
    this.api.import(this.data()!.table.id, new FormData(form)).subscribe({
      next: r => { form.reset(); this.panel.set(''); this.reload(`Imported: ${r.added} new, ${r.changed} changed, ${r.removed} removed rates.`); },
      error: e => this.fail(e),
    });
  }

  templateUrl(form: HTMLFormElement): string {
    const d = this.data()!;
    const years = new FormData(form).getAll('years').map(String);
    return d.template_url + (years.length ? '?' + years.map(y => `years=${y}`).join('&') : '');
  }

  monthLabel(today: string): string { return new Date(today).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' }); }
}
