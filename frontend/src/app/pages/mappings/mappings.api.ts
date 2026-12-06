import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Link } from '../../core/models';

export interface ImportResult { ok: boolean; check_only: boolean; file: string; updated: number; unchanged: number;
                                error_count: number; errors: string[]; lines: string[]; }
export interface ImportStatus { running: number[]; result: ImportResult | null; }
export interface MappingDomain { key: string; label: string; description: string; icon: string; bar: string; icon_bg: string; icon_text: string;
  source: string; last_synced: string | null; total: number; mapped: number; unmapped: number; review: number; pct: number | null;
  syncable: boolean; list: Link; hierarchy: Link; }
export interface MappingsOverview {
  scope: { label: string; count: number };
  totals: { mapped: number; unmapped: number; review: number; inactive: number };
  domains: MappingDomain[];
  exchange: { count: number; latest: string | null; currencies: number };
  excel_domains: { key: string; label: string; default: boolean }[];
  can_manage: boolean;
  multiple_properties: boolean;
  links: { standard: Link; bulk_copy: Link; export: string };
  import: ImportStatus;
}
export interface AuditCell { total: number; unmapped: number; pct: number; route: string | null; href: string | null; }
export interface MappingsAudit {
  scope: { label: string; count: number };
  domains: { key: string; label: string }[];
  rows: { id: number; name: string; resort: string; cells: (AuditCell | null)[]; total: number; unmapped: number; pct: number | null }[];
  total_codes: number;
  total_unmapped: number;
}

@Injectable({ providedIn: 'root' })
export class MappingsApi {
  private http = inject(HttpClient);
  overview() { return this.http.get<MappingsOverview>('/api/app/mappings/'); }
  audit() { return this.http.get<MappingsAudit>('/api/app/mappings/audit/'); }
  sync(domain = '') { return this.http.post<{ level: string; message: string }>('/api/app/mappings/sync/', { domain }); }
  importFile(form: FormData) { return this.http.post<{ level: string; message: string } & ImportStatus>('/api/app/mappings/import/', form); }
  importStatus() { return this.http.get<ImportStatus>('/api/app/mappings/import/status/'); }
  /** The Excel download (the Django export view, built during the request). */
  exportFile(url: string, form: FormData) {
    return this.http.post(url, form, { responseType: 'blob', observe: 'response', headers: { Accept: 'application/json, */*' } });
  }
}
