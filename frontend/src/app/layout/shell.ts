import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { toSignal } from '@angular/core/rxjs-interop';
import { NgTemplateOutlet } from '@angular/common';
import { ActivatedRoute, NavigationCancel, NavigationEnd, NavigationError, NavigationStart, Router, RouterLink, RouterOutlet } from '@angular/router';
import { filter, map, startWith } from 'rxjs';
import { PageHeading } from '../core/page-heading';
import { ProgressService } from '../core/progress';
import { SessionStore } from '../core/session.store';
import { ThemeService } from '../core/theme.service';
import { Logo } from '../shared/logo';
import { ReportsMenu } from './reports-menu';
import { ScopePicker } from './scope-picker';
import { UserMenu } from './user-menu';

/** The app's frame (templates/layouts/dashboard.html, partials/sidebar.html, partials/navbar.html): sidebar, header
 *  and the page. It stays on screen while pages change: only the page part is replaced. */
@Component({
  selector: 'app-shell',
  imports: [NgTemplateOutlet, RouterOutlet, RouterLink, Logo, ScopePicker, ReportsMenu, UserMenu],
  templateUrl: './shell.html',
})
export class Shell {
  readonly session = inject(SessionStore);
  readonly theme = inject(ThemeService);
  readonly progress = inject(ProgressService);
  readonly page = inject(PageHeading);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private http = inject(HttpClient);
  private lastPath = '';

  readonly sidebarExpanded = signal(this.savedSidebar());
  readonly mobileOpen = signal(false);

  /** The page heading: the page's own (PageHeading), else the route's data (app.routes.ts). A page with a URL
   *  argument (a user, a report, a ticket…) names itself once its data is in: until then null, shown as "Loading". */
  readonly heading = computed(() => this.navigating() ? null
    : this.page.title() ?? (this.routeHeading().dynamic ? null : this.routeHeading().heading));
  /** Between leaving a page and the next one being in place (its code may still be loading). */
  private readonly navigating = signal(false);
  private readonly routeHeading = toSignal(this.router.events.pipe(
    filter(e => e instanceof NavigationEnd),
    startWith(null),
    map(() => {
      let r = this.route.snapshot;
      while (r.firstChild) r = r.firstChild;
      return { heading: (r.data['heading'] as string) ?? '', subtitle: (r.data['subtitle'] as string) ?? '',
               dynamic: !!r.routeConfig?.path?.includes(':'), path: r.routeConfig?.path ?? '' };
    }),
  ), { initialValue: { heading: '', subtitle: '', dynamic: false, path: '' } });

  /** What the header shows: the page's heading, or, while a new page is still naming itself, the previous one
   *  (dimmed, `pending`), so the title never blinks to "Loading": the new one fades in when it is known. */
  private lastHeading: string | null = null;
  private lastSubtitle = '';
  readonly pending = computed(() => this.heading() === null);
  readonly shownHeading = computed(() => {
    const h = this.heading();
    if (h !== null) this.lastHeading = h;
    return h ?? this.lastHeading;
  });
  readonly shownSubtitle = computed(() => {
    if (this.heading() === null) return this.lastSubtitle;
    return this.lastSubtitle = this.subtitle();
  });

  /** The sidebar item to highlight: the one whose route is the longest match of the current address, so
   *  Reload requests (/dataops/requests) lights up alone, not Data overview (/dataops) as well. */
  private readonly url = toSignal(this.router.events.pipe(filter(e => e instanceof NavigationEnd), map(() => this.router.url), startWith(this.router.url)),
                                  { initialValue: this.router.url });
  readonly activeRoute = computed(() => {
    const path = this.url().split(/[?#]/)[0];
    let best = '';
    for (const section of this.session.data()?.sidebar ?? []) {
      for (const item of section.items) {
        const r = item.route?.split('?')[0];
        if (r && (path === r || path.startsWith(r + '/')) && r.length > best.length) best = r;
      }
    }
    return best;
  });
  isActive(route: string | null) { return !!route && route.split('?')[0] === this.activeRoute(); }

  readonly subtitle = computed(() => {
    if (this.page.subtitle()) return this.page.subtitle()!;
    if (this.routeHeading().dynamic && !this.page.title()) return '';
    if (this.routeHeading().subtitle) return this.routeHeading().subtitle;
    const s = this.session.scope();
    if (!s?.label) return 'Monitor your platform, users, and live business metrics.';
    return s.kind === 'property' ? s.label : `${s.label} · ${s.count} propert${s.count === 1 ? 'y' : 'ies'}`;
  });

  constructor() {
    this.router.events.pipe(filter(e => e instanceof NavigationEnd)).subscribe(() => this.mobileOpen.set(false));
    this.router.events.pipe(filter(e => e instanceof NavigationStart)).subscribe(() => { this.navigating.set(true); this.page.clear(); });
    this.router.events.pipe(filter(e => e instanceof NavigationEnd || e instanceof NavigationCancel || e instanceof NavigationError))
      .subscribe(() => this.navigating.set(false));
    // Usage report (apps/usage): each page opened, once per path (a filter or tab in the query string isn't a new page).
    this.router.events.pipe(filter((e): e is NavigationEnd => e instanceof NavigationEnd)).subscribe(e => {
      const path = e.urlAfterRedirects.split(/[?#]/)[0];
      if (path === this.lastPath) return;
      this.lastPath = path;
      this.http.post('/api/app/usage/view/', { path }).subscribe({ error: () => {} });
    });
    this.router.events.pipe(filter(e => e instanceof NavigationEnd)).subscribe(() => this.typed = false);
    this.watchReturn();
  }

  /** Back to the tab after a while (a customer may have signed online, the daily billing run may have issued
   *  invoices): the shell's data is fetched again, and the page re-created so it loads its data too, unless
   *  something was typed on it (a half-filled form is never thrown away). */
  private static readonly AWAY_MS = 60_000;
  private hiddenAt = 0;
  private typed = false;
  private watchReturn() {
    const onInput = () => this.typed = true;
    const onVisibility = () => {
      if (document.visibilityState === 'hidden') { this.hiddenAt = Date.now(); return; }
      if (!this.hiddenAt || Date.now() - this.hiddenAt < Shell.AWAY_MS) return;
      this.hiddenAt = 0;
      this.session.refreshShell().then(() => { if (!this.typed) this.pageKey.update(k => k + 1); });
    };
    document.addEventListener('input', onInput, true);
    document.addEventListener('visibilitychange', onVisibility);
    inject(DestroyRef).onDestroy(() => {
      document.removeEventListener('input', onInput, true);
      document.removeEventListener('visibilitychange', onVisibility);
    });
  }

  toggleSidebar() {
    const v = !this.sidebarExpanded();
    this.sidebarExpanded.set(v);
    localStorage.setItem('sidebarExpanded', JSON.stringify(v));
    const root = document.documentElement;
    root.classList.remove('sidebar-expanded', 'sidebar-collapsed');
    root.classList.add(v ? 'sidebar-expanded' : 'sidebar-collapsed');
  }

  /** Refresh button: the shell's data (SessionStore.refreshAll), then the page is re-created (the outlet sits in a
   *  keyed block) so it loads its data again: new properties, counts and figures, with no browser reload. */
  readonly pageKey = signal(0);
  readonly refreshing = signal(false);
  async refresh() {
    if (this.refreshing()) return;
    this.refreshing.set(true);
    try {
      await this.session.refreshAll();
      this.typed = false;
      this.pageKey.update(k => k + 1);
    } catch {
      // Signed out meanwhile, or the server is down: the page's own calls will say so.
    } finally {
      this.refreshing.set(false);
    }
  }

  toggleTheme() { this.theme.set(this.theme.isDark() ? 'light' : 'dark'); }

  private savedSidebar(): boolean {
    const s = localStorage.getItem('sidebarExpanded');
    return s === null ? true : JSON.parse(s);
  }
}
