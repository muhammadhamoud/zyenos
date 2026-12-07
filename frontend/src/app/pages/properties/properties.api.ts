import { Link } from '../../core/models';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { OrgDetail, OrgItem, PortfolioFormData, Portfolios, Profiles } from './properties.models';

@Injectable({ providedIn: 'root' })
export class PropertiesApi {
  private http = inject(HttpClient);
  profiles(query: Record<string, string>) {
    let p = new HttpParams(); for (const [k, v] of Object.entries(query)) if (v) p = p.set(k, v);
    return this.http.get<Profiles>('/api/app/properties/profiles/', { params: p });
  }
  saveCell(pk: number, attributeId: number, value: string) {
    return this.http.post<{ value: string | null; display: string }>(`/api/app/properties/profiles/${pk}/cell/${attributeId}/`, { value });
  }
  reactivate(pk: number) { return this.http.post(`/api/app/properties/${pk}/reactivate/`, {}); }
  portfolios(q: string, mine: boolean, page: number) {
    let p = new HttpParams().set('page', page); if (q) p = p.set('q', q); if (mine) p = p.set('mine', '1');
    return this.http.get<Portfolios>('/api/app/portfolios/', { params: p });
  }
  portfolioForm(pk?: number) { return this.http.get<PortfolioFormData>(pk ? `/api/app/portfolios/form/${pk}/` : '/api/app/portfolios/form/'); }
  savePortfolio(pk: number | null, body: { name: string; description: string; is_shared: boolean; properties: number[] }) {
    return this.http.post<{ id: number; name: string }>(pk ? `/api/app/portfolios/${pk}/` : '/api/app/portfolios/', body);
  }
  deletePortfolio(pk: number) { return this.http.post(`/api/app/portfolios/${pk}/delete/`, {}); }
  organizations() { return this.http.get<{ can_add: boolean; new: Link; items: OrgItem[] }>('/api/app/organizations/'); }
  organization(pk: number) { return this.http.get<OrgDetail>(`/api/app/organizations/${pk}/`); }
}
