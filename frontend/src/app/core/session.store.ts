import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { ApiService } from './api.service';
import { Bootstrap, Counts, ReportMenuGroup, Scope } from './models';

/** Everything the shell needs, loaded once when the app starts (GET /api/app/bootstrap/) and kept in signals.
 *  Pages change only what they change (e.g. the scope), instead of the whole page reloading every time. */
@Injectable({ providedIn: 'root' })
export class SessionStore {
  private api = inject(ApiService);

  readonly data = signal<Bootstrap | null>(null);
  readonly scope = signal<Scope | null>(null);
  readonly reportMenu = signal<ReportMenuGroup[]>([]);
  /** Bumped on every scope change: pages that depend on the scope reload their data. */
  readonly scopeVersion = signal(0);
  /** Bumped after a property, portfolio, cluster or organization is saved or deleted (scope-refresh.interceptor):
   *  the scope picker fetches its choices again. */
  readonly scopeOptionsVersion = signal(0);

  readonly user = computed(() => this.data()?.user);
  readonly site = computed(() => this.data()?.site);
  readonly can = computed(() => this.data()?.can);
  readonly links = computed(() => this.data()?.links ?? {});

  async load(): Promise<void> {
    try {
      const data = await firstValueFrom(this.api.bootstrap());
      this.data.set(data);
      this.scope.set(data.scope);
      this.reportMenu.set(data.report_menu);
      document.title = data.site.name;
    } catch (err) {
      if (err instanceof HttpErrorResponse && (err.status === 401 || err.status === 403)) {
        this.toLogin();
        return new Promise(() => {});   // the browser is leaving: keep the splash until it does
      }
      throw err;
    }
  }

  async setScope(value: string): Promise<boolean> {
    try {
      const res = await firstValueFrom(this.api.setScope(value));
      this.scope.set(res.scope);
      this.reportMenu.set(res.report_menu);
      this.scopeVersion.update(v => v + 1);
      return true;
    } catch {
      return false;
    }
  }

  scopeOptionsChanged(): void { this.scopeOptionsVersion.update(v => v + 1); }

  /** The working scope as the server now has it (e.g. after its portfolio was deleted): scope, Reports menu and
   *  the pages' data follow, without reloading the app. */
  async refreshScope(): Promise<void> {
    const data = await firstValueFrom(this.api.bootstrap());
    this.scope.set(data.scope);
    this.reportMenu.set(data.report_menu);
    this.scopeVersion.update(v => v + 1);
  }

  /** The header's Refresh button: everything the shell shows (counts, sidebar, scope, Reports menu, the scope
   *  picker's choices) fetched again, as after a browser reload but without leaving the app. The shell then
   *  re-creates the page, so it loads its data again too. */
  async refreshAll(): Promise<void> {
    const data = await firstValueFrom(this.api.bootstrap());
    this.data.set(data);
    this.scope.set(data.scope);
    this.reportMenu.set(data.report_menu);
    this.scopeOptionsChanged();
  }

  /** What the shell shows (sidebar, counts, Reports menu, scope) fetched again, quietly: after a finance save
   *  (signing switches reports and Billing on) and when the user comes back to the tab. Calls made while one is
   *  running share it. Errors are left to the page's own calls. */
  private shellRefresh: Promise<void> | null = null;
  refreshShell(): Promise<void> {
    this.shellRefresh ??= firstValueFrom(this.api.bootstrap())
      .then(data => { this.data.set(data); this.scope.set(data.scope); this.reportMenu.set(data.report_menu); })
      .catch(() => {})
      .finally(() => { this.shellRefresh = null; });
    return this.shellRefresh;
  }

  /** New header counts from an API answer (after reading a notification, dismissing an announcement, …). */
  setCounts(counts: Counts): void {
    const d = this.data();
    if (d) this.data.set({ ...d, counts });
  }

  /** The user changed after a profile save: the header (name, photo) follows. */
  setUser(user: Bootstrap['user']): void {
    const d = this.data();
    if (d) this.data.set({ ...d, user });
  }

  /** Signed out (or the session ended): the sign-in page, then back here. */
  toLogin(): void {
    const next = location.pathname + location.search + location.hash;
    location.href = `/app/login?next=${encodeURIComponent(next)}`;
  }

  /** Sign out: end the session, then the signed-out page (a full load, so nothing of this session stays in memory). */
  logout(): void {
    this.api.logout().subscribe({
      next: r => location.assign(r.next),
      error: () => location.assign('/app/signed-out'),
    });
  }
}
