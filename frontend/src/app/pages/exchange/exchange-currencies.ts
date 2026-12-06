import { Component, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { DataOpsTabs } from '../dataops/dataops-tabs';
import { ExchangeApi } from './exchange.api';
import { CurrencyRow } from './exchange.models';

/** Currencies (templates/planning/exchange/currencies.html); the site owner adds and changes them. */
@Component({
  selector: 'app-exchange-currencies',
  imports: [RouterLink, DataOpsTabs],
  template: `
    <app-dataops-tabs tab="exchange" />
    @if (notice()) { <div class="dm-note mt-4"><i class="fas fa-check-circle text-emerald-500"></i> {{ notice() }}</div> }
    @if (error()) { <div class="dm-note mt-4"><i class="fas fa-exclamation-triangle text-amber-500"></i> {{ error() }}</div> }
    <div class="card mt-4">
      <form class="toolbar" (submit)="$event.preventDefault(); load(q.value)">
        <a routerLink="/exchange" class="btn btn-ghost btn-sm"><i class="fas fa-arrow-left text-xs"></i> Tables</a>
        <div class="toolbar-search"><i class="fas fa-search"></i><input #q class="field w-full" type="search" placeholder="Code, name or symbol"></div>
        <button class="btn btn-secondary btn-sm" type="submit">Search</button>
        <span class="toolbar-meta">{{ items().length }} currencies</span>
      </form>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Code</th><th>Name</th><th>Symbol</th><th class="text-right">Decimals</th><th class="text-right">Tables</th><th>Active</th></tr></thead>
          <tbody>
            @for (c of items(); track c.code) {
              <tr><td><span class="fx-code">{{ c.code }}</span></td><td>{{ c.name }}</td><td>{{ c.symbol }}</td><td class="text-right">{{ c.decimals }}</td><td class="text-right">{{ c.tables }}</td>
                <td>@if (c.is_active) { <span class="badge badge-success">Active</span> } @else { <span class="badge">Off</span> }</td></tr>
            }
          </tbody>
        </table>
      </div>
    </div>
    @if (canManage()) {
      <form #f class="card fx-form mt-4 p-4" (submit)="save(f, $event)">
        <h3 class="fx-h3"><i class="fas fa-plus-circle"></i> Add or change a currency</h3>
        <div class="fx-form-grid">
          <label>Code<input class="field mt-1 w-full" name="code" required maxlength="3" placeholder="USD"></label>
          <label>Name<input class="field mt-1 w-full" name="name" required maxlength="80" placeholder="US Dollar"></label>
          <label>Symbol<input class="field mt-1 w-full" name="symbol" maxlength="10" placeholder="$"></label>
          <label>Decimals<input class="field mt-1 w-full" name="decimals" type="number" min="0" max="4" value="2"></label>
          <label class="help-inline-check mt-6"><input type="checkbox" name="is_active" checked> Active</label>
        </div>
        <div class="mt-4 flex justify-end"><button class="btn btn-primary" type="submit"><i class="fas fa-check"></i> Save</button></div>
      </form>
    }`,
})
export class ExchangeCurrenciesPage {
  private api = inject(ExchangeApi);
  readonly items = signal<CurrencyRow[]>([]);
  readonly canManage = signal(false);
  readonly notice = signal('');
  readonly error = signal('');

  constructor() { this.load(''); }

  load(q: string) { this.api.currencies(q.trim()).subscribe(r => { this.items.set(r.items); this.canManage.set(r.can_manage); }); }

  save(form: HTMLFormElement, event: Event) {
    event.preventDefault();
    const fd = new FormData(form);
    const body = { code: String(fd.get('code') ?? ''), name: String(fd.get('name') ?? ''), symbol: String(fd.get('symbol') ?? ''),
                   decimals: Number(fd.get('decimals') ?? 2), is_active: fd.get('is_active') === 'on' };
    this.api.saveCurrency(body).subscribe({
      next: r => { this.error.set(''); this.notice.set(`${r.code} ${r.created ? 'added' : 'saved'}.`); form.reset(); this.load(r.code); },
      error: (e: HttpErrorResponse) => { this.notice.set(''); this.error.set(e.error?.detail ?? 'Not saved.'); },
    });
  }
}
