import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Link } from '../../core/models';
import { DjangoForm, FormValues } from '../../shared/django-field';

/** Properties admin (apps/api/app/property_admin.py): attributes, and the attribute, organization and cluster forms. */
export type EntityKind = 'attribute' | 'organization' | 'cluster';
export interface EntityForm { kind: EntityKind; id: number | null; title: string; subtitle: string; form: DjangoForm; cancel: Link; can_delete: boolean; }
export interface Saved { id?: number; message: string; next: Link | null; }
export interface AttributeRow { id: number; label: string; description: string; key: string; type: string; choices: string[]; opera: string;
  filter: boolean; values: number; organization: string; active: boolean; edit: Link | null; }
export interface AttributeList { filters: DjangoForm; meta: string; total: number; can_manage: boolean; create: Link | null; profiles: Link; rows: AttributeRow[]; }

/* ---- part 2: the property page, a new property, setup from Excel (apps/api/app/property_pages.py) ---- */
export interface PenRow { name: string; label: string; display: string; locked: boolean; fields: string[]; add: 'organization' | 'cluster' | null; }
export interface AttrRow { name: string; display: string; opera: string; opera_column: string; }
export interface PropertyPage {
  property: { id: number; name: string; organization: string; organization_id: number; cluster: string; resort: string; is_active: boolean };
  can_edit: boolean; step: string; site_owner_locked: boolean;
  details: { form: DjangoForm; rows: PenRow[] }; attributes: { form: DjangoForm; rows: AttrRow[] };
  reports: DjangoForm | null; subscriptions: { name: string; reports: number; current: boolean; starts_on: string | null; ends_on: string | null }[];
  attribute_form: DjangoForm | null; open: string; opera: [string, string][];
  links: { organization: Link; cluster: Link; attributes: Link; list: Link };
}
export interface Resort { resort: string; name: string; chain_code: string; city: string; country_code: string; currency_code: string; }
export interface MappingSource { key: string; label: string; hint: string; }
export interface NewProperty {
  step: 1 | 2; can_create_manually?: boolean; resorts?: Resort[]; setup?: Link; import?: Link;
  manual?: boolean; opera?: { resort: string; name: string }; form?: DjangoForm; mapping_fields?: string[]; mapping_sources?: MappingSource[];
  org_standards?: Record<string, { label: string; edit: Link | null }>;
  can_add_organization?: boolean; can_add_cluster?: boolean; links?: { organization: Link; cluster: Link };
}
export interface SetupReport { errors: string[]; error_count: number; lines: string[]; saved: boolean; created: number; updated: number; unchanged: number; }
export interface SetupPage { gen: DjangoForm; upload: DjangoForm; report: SetupReport | null; checked: boolean; failure: string; message: string;
  mapping_sources: MappingSource[]; back: Link; }
/* ---- import properties from Excel (apps/api/app/property_import.py) ---- */
export interface ImportOrganization { id: number; code: string; name: string; attributes: number; properties: number; }
export interface ImportPage { organizations: ImportOrganization[]; links: { back: Link; attributes: Link; setup: Link }; }
export interface ImportResult { report: SetupReport | null; checked: boolean; failure: string; }

@Injectable({ providedIn: 'root' })
export class PropertyAdminApi {
  private http = inject(HttpClient);
  private url(kind: EntityKind, id: number | null) { return `/api/app/entity/${kind}/${id ?? 'new'}/`; }
  form(kind: EntityKind, id: number | null, query: Record<string, string>) { return this.http.get<EntityForm>(this.url(kind, id), { params: query }); }
  save(kind: EntityKind, id: number | null, values: FormValues, query: Record<string, string>) {
    return this.http.post<Saved>(this.url(kind, id), values, { params: query });
  }
  remove(kind: EntityKind, id: number) { return this.http.delete<Saved>(this.url(kind, id)); }
  attributes(query: Record<string, string>) { return this.http.get<AttributeList>('/api/app/attributes/', { params: query }); }
  deleteAttributes(ids: number[]) { return this.http.post<{ level: string; message: string }>('/api/app/attributes/delete/', { ids }); }
  page(id: number, query: Record<string, string>) { return this.http.get<PropertyPage>(`/api/app/properties/${id}/page/`, { params: query }); }
  savePage(id: number, body: { details: FormValues; attributes: FormValues; reports?: FormValues }, query: Record<string, string>) {
    return this.http.post<Saved>(`/api/app/properties/${id}/page/`, body, { params: query });
  }
  addAttribute(id: number, values: FormValues) {
    return this.http.post<{ message: string; edit: string }>(`/api/app/properties/${id}/page/`, { add_attribute: values });
  }
  newProperty(query: Record<string, string>) { return this.http.get<NewProperty>('/api/app/properties/new/', { params: query }); }
  createProperty(values: FormValues, query: Record<string, string>) {
    return this.http.post<Saved>('/api/app/properties/new/', values, { params: query });
  }
  setup() { return this.http.get<SetupPage>('/api/app/properties/setup/'); }
  generate(values: FormValues) {
    return this.http.post('/api/app/properties/setup/', { ...values, action: 'generate' },
      { responseType: 'blob', observe: 'response', headers: { Accept: 'application/json, */*' } });
  }
  load(form: FormData) { return this.http.post<SetupPage>('/api/app/properties/setup/', form); }
  importPage() { return this.http.get<ImportPage>('/api/app/properties/import/'); }
  importTemplate(organization: number, existing: boolean) {
    return this.http.get('/api/app/properties/import/template/', { params: { organization, existing: existing ? 1 : 0 },
      responseType: 'blob', observe: 'response', headers: { Accept: 'application/json, */*' } });
  }
  importFile(form: FormData) { return this.http.post<ImportResult>('/api/app/properties/import/', form); }
}

/** Go to a page the API names ({route, href}): inside the app when ported, else the Django page. The message
 *  travels in the navigation state (the page shows history.state.notice). */
export function openTarget(router: { navigateByUrl(url: string, extras?: object): unknown }, target: Link | null, notice = '') {
  if (target?.route) router.navigateByUrl(target.route, { state: notice ? { notice } : {} });
  else if (target?.href) location.href = target.href;
}
