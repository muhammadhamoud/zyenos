import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { SiteLogo } from '../../shared/logo';

/** Sign-in and account pages (apps/api/app/auth.py). They open without a session, so they get the site's texts here,
 *  not from the shell's bootstrap. */
export interface AuthSite extends SiteLogo {
  slogan: string; sign_in_title: string; sign_in_text: string; support_email: string;
  security_notice: string; legal_notice: string; monitoring_notice: string; copyright_line: string;
  terms: { href: string; external: boolean }; privacy: { href: string; external: boolean };
}
export interface AuthState { authenticated: boolean; next: string; site: AuthSite; password_help: string[]; }
/** A refused form: the messages by field, `__all__` for the form as a whole. */
export type FormErrors = Record<string, string[]>;

@Injectable({ providedIn: 'root' })
export class AccountApi {
  private http = inject(HttpClient);
  private base = '/api/app/auth';
  /** Loaded once by the layout; it also sets the csrftoken cookie the forms send back. */
  readonly state = signal<AuthState | null>(null);

  async load(): Promise<AuthState> {
    const next = new URLSearchParams(location.search).get('next');
    const s = await firstValueFrom(this.http.get<AuthState>(`${this.base}/`, { params: next ? { next } : {} }));
    this.state.set(s);
    return s;
  }
  login(body: { username: string; password: string; next: string }) {
    return this.http.post<{ next: string }>(`${this.base}/login/`, body);
  }
  logout() { return this.http.post<{ next: string }>(`${this.base}/logout/`, {}); }
  reset(email: string) { return this.http.post<{ next: string }>(`${this.base}/password-reset/`, { email }); }
  linkValid(uid: string, token: string) {
    return this.http.get<{ valid: boolean }>(`${this.base}/reset/${encodeURIComponent(uid)}/${encodeURIComponent(token)}/`);
  }
  setPassword(uid: string, token: string, body: { new_password1: string; new_password2: string }) {
    return this.http.post<{ next: string }>(`${this.base}/reset/${encodeURIComponent(uid)}/${encodeURIComponent(token)}/`, body);
  }
}

/** The field messages of a 400, or one message for the whole form (throttled, CSRF, server down). */
export function errorsOf(err: unknown): FormErrors {
  const e = err as HttpErrorResponse;
  if (e?.error?.errors) return e.error.errors as FormErrors;
  if (e?.status === 429) return { __all__: ['Too many attempts. Please wait a minute and try again.'] };
  if (e?.status === 403) return { __all__: ['The page had expired. Please reload it and try again.'] };
  return { __all__: [e?.error?.detail ?? 'That did not work. Please try again.'] };
}
