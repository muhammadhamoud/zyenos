import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Link } from '../../core/models';
import { DjangoForm, FormValues } from '../../shared/django-field';

/** Properties admin (apps/api/app/property_admin.py): attributes, and the attribute, organization and cluster forms. */
export type EntityKind = 'attribute' | 'organization' | 'cluster';
export interface EntityForm { kind: EntityKind; id: number | null; title: string; subtitle: string; form: DjangoForm; cancel: string | null; can_delete: boolean; }
export interface Saved { id?: number; message: string; next: string | null; }
export interface AttributeRow { id: number; label: string; description: string; key: string; type: string; choices: string[]; opera: string;
  filter: boolean; values: number; organization: string; active: boolean; edit: Link | null; }
export interface AttributeList { filters: DjangoForm; meta: string; total: number; can_manage: boolean; create: Link | null; profiles: Link; rows: AttributeRow[]; }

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
}

/** Go to a page the API names: an Angular route, or a Django URL not ported yet. */
export function openTarget(router: { navigateByUrl(url: string, extras?: object): unknown }, target: string | null, notice = '') {
  if (!target) return;
  const djangoOnly = /^\/(settings|properties|accounts|admin)\//.test(target);
  if (target.startsWith('/') && !djangoOnly) router.navigateByUrl(target, { state: notice ? { notice } : {} });
  else location.href = target;
}
