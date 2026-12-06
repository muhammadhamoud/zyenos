import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { PageInfo } from '../../core/models';
import { AccessItem } from '../../shared/access-badges';

export interface UserRow { id: number; email: string; username: string; name: string; role: string; is_active: boolean;
                           is_superuser: boolean; last_login: string | null; access: AccessItem[]; }
export interface UserList { filters: { q: string; role: string; property: string; status: string }; roles: string[];
                            properties: { id: number; name: string }[]; can_send_welcome: boolean; page: PageInfo; items: UserRow[]; }
export interface UserDetail extends UserRow { phone_number: string; job_title: string; date_joined: string; property_count: number;
                                              can_send_welcome: boolean; }
export interface UserValues { email: string; username: string; first_name: string; last_name: string; display_name: string;
                              job_title: string; phone_number: string; role: string; is_active: boolean; is_site_team: boolean;
                              organizations: number[]; clusters: number[]; properties: number[];
                              password1?: string; password2?: string; send_welcome_email?: boolean; }
export interface UserFormData {
  user: (UserValues & { id: number; name: string }) | null;
  roles: string[];
  organizations: { id: number; label: string }[];
  clusters: { id: number; label: string; organization_id: number }[];
  properties: { id: number; name: string; resort: string; organization: string; organization_id: number; cluster_id: number | null }[];
  job_titles: { group: string; options: string[] }[];
  can_site_team: boolean;
  must_give_access: boolean;
}

@Injectable({ providedIn: 'root' })
export class UsersApi {
  private http = inject(HttpClient);
  list(query: Record<string, string>) {
    let p = new HttpParams(); for (const [k, v] of Object.entries(query)) if (v) p = p.set(k, v);
    return this.http.get<UserList>('/api/app/users/', { params: p });
  }
  get(pk: number) { return this.http.get<UserDetail>(`/api/app/users/${pk}/`); }
  form(pk?: number) { return this.http.get<UserFormData>(pk ? `/api/app/users/form/${pk}/` : '/api/app/users/form/'); }
  save(pk: number | null, body: UserValues) {
    return this.http.post<{ id: number; notice: string; warning: string }>(pk ? `/api/app/users/${pk}/` : '/api/app/users/', body);
  }
  toggleActive(pk: number) { return this.http.post<{ is_active: boolean; notice: string }>(`/api/app/users/${pk}/toggle-active/`, {}); }
  sendWelcome(pk: number) { return this.http.post<{ level: string; message: string }>(`/api/app/users/${pk}/send-welcome/`, {}); }
  suggestUsername(email: string) {
    return this.http.get<{ username: string }>('/api/app/users/suggest-username/', { params: { email } });
  }
}
