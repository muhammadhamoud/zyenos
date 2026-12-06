import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Bootstrap } from '../../core/models';

export interface ProfileData {
  user: Bootstrap['user'];
  details: { first_name: string; last_name: string; display_name: string; job_title: string; phone_number: string };
  preferences: { timezone: string; theme_preference: 'light' | 'dark' | 'system'; locale: string; bio: string;
                 receive_email_notifications: boolean; receive_product_announcements: boolean };
  has_avatar: boolean;
  account: { is_active: boolean; is_superuser: boolean; date_joined: string; last_login: string | null;
             access: { kind: 'organization' | 'cluster' | 'property'; name: string }[] };
  choices: { job_titles: { group: string; options: string[] }[]; timezones: string[];
             locales: { value: string; label: string }[]; themes: { value: string; label: string }[] };
}

@Injectable({ providedIn: 'root' })
export class ProfileApi {
  private http = inject(HttpClient);
  get() { return this.http.get<ProfileData>('/api/app/profile/'); }
  save(form: FormData) { return this.http.post<ProfileData>('/api/app/profile/', form); }
  changePassword(body: { old_password: string; new_password1: string; new_password2: string }) {
    return this.http.post<{ changed: boolean }>('/api/app/profile/password/', body);
  }
}
