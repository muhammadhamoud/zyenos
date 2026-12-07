import { CardGuideText } from '../../shared/card-guide';
import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Link } from '../../core/models';
import { DjangoForm, FormValues } from '../../shared/django-field';

export interface ImportResult { ok: boolean; check_only: boolean; file: string; updated: number; unchanged: number;
                                error_count: number; errors: string[]; lines: string[]; }
export interface ImportStatus { running: number[]; result: ImportResult | null; }
export interface MappingDomain { key: string; label: string; description: string; icon: string; bar: string; progress_bar: string; guide: CardGuideText; icon_bg: string; icon_text: string;
  source: string; last_synced: string | null; total: number; mapped: number; unmapped: number; review: number; pct: number | null;
  syncable: boolean; list: Link; hierarchy: Link; }
export interface MappingsOverview {
  scope: { label: string; count: number };
  totals: { mapped: number; unmapped: number; review: number; inactive: number };
  domains: MappingDomain[];
  exchange: { count: number; latest: string | null; currencies: number };
  guides: { exchange: CardGuideText; copy: CardGuideText };
  excel_domains: { key: string; label: string; default: boolean }[];
  excel_export: ExcelExportChoice;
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

export interface ListCell { type: 'text' | 'name' | 'rel' | 'percent'; value?: string; field?: string; id?: number | null; display?: string; hint?: string; }
export interface ListRow { id: number; property_id: number; cells: ListCell[]; active: boolean; review: boolean; edit: Link | null; view: Link | null; }
export interface MappingList {
  domain: { key: string; label: string; description: string; group_label: string; has_group: boolean; has_category: boolean; two_level: boolean;
            levels: { key: string; label: string; route: string | null }[]; create: Link & { label: string }; hierarchy: Link; calendar: Link | null; export: string };
  /** Rate codes: the lists their mappings come from (Segmentation, Origins, Booking sources), to remap first. */
  related: (Link & { label: string; icon: string })[];
  level: string;
  filters: { q: string; property: string; is_active: string; review_required: string; unmapped: string };
  review_filter: boolean;
  properties: { id: number; name: string }[];
  headers: string[];
  rows: ListRow[];
  options: Record<string, Record<string, { id: number; label: string }[]>>;
  can_manage: boolean;
  excel_export: ExcelExportChoice;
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

/* ---- step 11c: forms, code pages, hierarchy, calendar, standard mappings, copy (apps/api/app/mapping_forms.py) ---- */
export interface FormDomain { key: string; label: string; group_label: string; has_group: boolean; has_category: boolean; two_level: boolean; }
export interface MappingForm {
  domain: FormDomain; level: string; id: number | null; title: string; form: DjangoForm;
  from_database: boolean; can_delete: boolean; back: string | null; view: string | null;
}
export interface Saved { id?: number; message: string; next: string | null; }
export interface Named { code: string; name: string; }
export interface MappingRecord {
  domain: FormDomain; level: 'mapping' | 'detail'; id: number; code: string; name: string; description: string; property: string;
  active: boolean; sort_order: number | null; path: { label: string; value: Named | null }[]; can_manage: boolean;
  edit: string | null; back: string | null;
  // a source code
  source_system?: string; notes?: string; review?: boolean; effective_from?: string | null; effective_to?: string | null;
  from_database?: boolean; synced_at?: string | null; mapped?: string | null; rooms?: number | null;
  // a standard code
  codes?: { id: number; code: string; name: string; active: boolean; review: boolean; route: string | null }[];
  codes_total?: number; has_details?: boolean;
}
export interface TreeNode { id: number; code: string; name: string; count: number; detail_room_sum?: number; edit: Link | null; children?: TreeNode[]; }
export interface MappingTree {
  domain: FormDomain; levels: string[]; properties: { id: number; name: string; resort: string }[]; property: number | null;
  tree: TreeNode[]; can_manage: boolean; list: string | null;
}
export interface CalItem { domain: string; domain_label: string; pk: number; code: string; name: string; start: string; end: string; from: string; to: string;
  days: number; standard: string; category: string; color: string; estimated: boolean; disruption: boolean; link: Link; left?: number; width?: number; }
export interface MappingCalendar {
  props: { id: number; name: string; resort: string }[]; prop: { id: number; name: string; resort: string } | null; others: number;
  show_options: [string, string][]; year: number; years: number[]; view: 'year' | 'month'; month: number; show: string; month_date: string; today: string;
  count?: number; legend?: [string, string, string][]; estimated?: number;
  groups?: { label: string; categories: { label: string; color: string; rows: { label: string; items: CalItem[] }[] }[] }[];
  months?: { label: string; left: number; n: number; width: number }[];
  density?: { left: number; width: number; k: number; date: string; alpha: number; names: string }[]; top?: number; today_left?: number | null;
  busiest?: { date: string; items: CalItem[] }[];
  weeks?: { date: string; out: boolean; today: boolean; weekend: boolean; items: CalItem[] }[][]; weekdays?: string[]; prev?: string; next?: string;
  lists: Record<string, string | null>;
}
export interface StandardPreview { template: string | null; more: number; total: number; rows: { name: string; resort: string; lines: string[] }[]; }

@Injectable({ providedIn: 'root' })
export class MappingFormApi {
  private http = inject(HttpClient);
  private url(domain: string, level: string, id: number | null) { return `/api/app/mappings/${domain}/${level}/${id ? id + '/edit' : 'new'}/`; }
  form(domain: string, level: string, id: number | null, query: Record<string, string>) {
    return this.http.get<MappingForm>(this.url(domain, level, id), { params: query });
  }
  save(domain: string, level: string, id: number | null, values: FormValues, query: Record<string, string>) {
    return this.http.post<Saved>(this.url(domain, level, id), values, { params: query });
  }
  remove(domain: string, level: string, id: number, query: Record<string, string>) {
    return this.http.delete<Saved>(`/api/app/mappings/${domain}/${level}/${id}/`, { params: query });
  }
  record(domain: string, level: string, id: number, query: Record<string, string>) {
    return this.http.get<MappingRecord>(`/api/app/mappings/${domain}/${level}/${id}/`, { params: query });
  }
  tree(domain: string, property: string) {
    return this.http.get<MappingTree>(`/api/app/mappings/${domain}/tree/`, { params: property ? { property } : {} });
  }
  calendar(query: Record<string, string>) { return this.http.get<MappingCalendar>('/api/app/mappings/calendar/', { params: query }); }
  standard() { return this.http.get<{ scope: { label: string; count: number }; form: DjangoForm }>('/api/app/mappings/standard/'); }
  runStandard(values: FormValues, action: 'preview' | 'apply') {
    return this.http.post<{ preview?: StandardPreview; level?: string; message?: string }>('/api/app/mappings/standard/', { ...values, action });
  }
  copyForm() { return this.http.get<{ form: DjangoForm }>('/api/app/mappings/copy/'); }
  copy(values: FormValues) { return this.http.post<Saved>('/api/app/mappings/copy/', values); }
}

/** The query params kept from the list (its filters), as plain strings. */
export function listQuery(params: Record<string, string | undefined>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const k of ['q', 'property', 'is_active', 'review_required', 'unmapped']) if (params[k]) out[k] = params[k]!;
  return out;
}

/** The properties an Excel export may cover: one at a time; `all` (every one in one file) only for the site owner. */
export interface ExcelExportChoice { properties: { id: number; code: string; name: string }[]; all: boolean; }
