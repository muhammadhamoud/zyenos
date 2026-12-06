import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Bootstrap, DashboardData, ReportEmbedData, ReportGroupData, ReportGroupsData, ReportMenuGroup, Scope, ScopeOptions } from './models';

/** The Django API of this app (/api/app/). Same domain: the session cookie signs requests in, and Angular's XSRF
 *  support sends the csrftoken cookie back as X-CSRFToken on every change (app.config.ts). */
@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  private base = '/api/app';

  bootstrap() { return this.http.get<Bootstrap>(`${this.base}/bootstrap/`); }

  scopeOptions(q = '') {
    return this.http.get<ScopeOptions>(`${this.base}/scope/options/`, { params: q ? { q } : {} });
  }

  setScope(value: string) {
    return this.http.post<{ scope: Scope; report_menu: ReportMenuGroup[] }>(`${this.base}/scope/`, { value });
  }

  dashboard(query: Record<string, string | null | undefined>) {
    let params = new HttpParams();
    for (const [k, v] of Object.entries(query)) if (v) params = params.set(k, v);
    return this.http.get<DashboardData>(`${this.base}/dashboard/`, { params });
  }

  reportGroups(q = '') { return this.http.get<ReportGroupsData>(`${this.base}/reports/`, { params: q ? { q } : {} }); }
  reportGroup(slug: string) { return this.http.get<ReportGroupData>(`${this.base}/reports/groups/${encodeURIComponent(slug)}/`); }
  reportEmbed(slug: string) { return this.http.get<ReportEmbedData>(`${this.base}/reports/reports/${encodeURIComponent(slug)}/embed/`); }

  /** Save the theme on the profile (the Django header toggle posts the same form). */
  saveTheme(url: string, theme: string) {
    const body = new FormData();
    body.append('theme', theme);
    return this.http.post(url, body, { responseType: 'text' });
  }
}
