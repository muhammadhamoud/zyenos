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

export interface ListCell { type: 'text' | 'name' | 'rel'; value?: string; field?: string; id?: number | null; display?: string; }
export interface ListRow { id: number; property_id: number; cells: ListCell[]; active: boolean; review: boolean; edit: Link | null; view: Link | null; }
export interface MappingList {
  domain: { key: string; label: string; description: string; group_label: string; has_group: boolean; has_category: boolean; two_level: boolean;
            levels: { key: string; label: string; route: string | null }[]; create: Link & { label: string }; hierarchy: Link; calendar: string | null };
  level: string;
  filters: { q: string; property: string; is_active: string; review_required: string; unmapped: string };
  review_filter: boolean;
  properties: { id: number; name: string }[];
  headers: string[];
  rows: ListRow[];
  options: Record<string, Record<string, { id: number; label: string }[]>>;
  can_manage: boolean;
  bulk: { enabled: boolean; multi_property: boolean; options: { id: number; name: string; category_name: string }[] };
  page: { page: number; pages: number; count: number; start: number; end: number };
  export: { href: string };
}

@Injectable({ providedIn: 'root' })
export class MappingListApi {
  private http = inject(HttpClient);
  list(domain: string, level: string, query: Record<string, string>) {
    const params: Record<string, string> = {};
    for (const [k, v] of Object.entries(query)) if (v) params[k] = v;
    return this.http.get<MappingList>(`/api/app/mappings/${domain}/${level}/`, { params });
  }
  saveCell(domain: string, level: string, id: number, field: string, value: string | number) {
    return this.http.post<{ id?: number | null; display: string; value?: string; review?: boolean }>(`/api/app/mappings/${domain}/${level}/${id}/${field}/`, { value });
  }
  bulk(domain: string, mappingId: number, detailIds: number[]) {
    return this.http.post<{ level: string; message: string }>(`/api/app/mappings/${domain}/bulk/`, { mapping_id: mappingId, detail_ids: detailIds });
  }
}
