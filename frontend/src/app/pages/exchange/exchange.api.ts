import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { CurrencyRow, ExchangeHome, ExchangeTable, SaveResult } from './exchange.models';

@Injectable({ providedIn: 'root' })
export class ExchangeApi {
  private http = inject(HttpClient);
  private base = '/api/app/exchange';
  home() { return this.http.get<ExchangeHome>(`${this.base}/`); }
  create(body: Record<string, string>) { return this.http.post<{ id: number; name: string }>(`${this.base}/`, body); }
  table(id: number, year?: number) { return this.http.get<ExchangeTable>(`${this.base}/${id}/`, { params: year ? { year } : {} }); }
  saveGrid(id: number, year: number, values: Record<string, Record<number, string>>, add: string) {
    return this.http.post<SaveResult>(`${this.base}/${id}/grid/`, { year, values, add });
  }
  details(id: number, body: Record<string, string>) { return this.http.post<{ warning: string }>(`${this.base}/${id}/details/`, body); }
  remove(id: number, code: string) { return this.http.post(`${this.base}/${id}/remove/`, { code }); }
  delete(id: number) { return this.http.post<{ deleted: string }>(`${this.base}/${id}/delete/`, {}); }
  copy(id: number, body: Record<string, string>) { return this.http.post<{ id: number; name: string }>(`${this.base}/${id}/copy/`, body); }
  import(id: number, form: FormData) { return this.http.post<SaveResult>(`${this.base}/${id}/import/`, form); }
  currencies(q = '') { return this.http.get<{ q: string; can_manage: boolean; items: CurrencyRow[] }>(`${this.base}/currencies/`, { params: q ? { q } : {} }); }
  saveCurrency(body: Record<string, string | number | boolean>) { return this.http.post<{ code: string; created: boolean }>(`${this.base}/currencies/`, body); }
}
