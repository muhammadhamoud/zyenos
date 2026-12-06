import { Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NgTemplateOutlet } from '@angular/common';
import { ActivatedRoute, NavigationEnd, NavigationStart, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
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
  imports: [NgTemplateOutlet, RouterOutlet, RouterLink, RouterLinkActive, Logo, ScopePicker, ReportsMenu, UserMenu],
  templateUrl: './shell.html',
})
export class Shell {
  readonly session = inject(SessionStore);
  readonly theme = inject(ThemeService);
  readonly progress = inject(ProgressService);
  readonly page = inject(PageHeading);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  readonly sidebarExpanded = signal(this.savedSidebar());
  readonly mobileOpen = signal(false);

  /** The page heading: the page's own (PageHeading), else the route's data (app.routes.ts). */
  readonly heading = computed(() => this.page.title() ?? this.routeHeading().heading);
  private readonly routeHeading = toSignal(this.router.events.pipe(
    filter(e => e instanceof NavigationEnd),
    startWith(null),
    map(() => {
      let r = this.route.snapshot;
      while (r.firstChild) r = r.firstChild;
      return { heading: (r.data['heading'] as string) ?? '', subtitle: (r.data['subtitle'] as string) ?? '' };
    }),
  ), { initialValue: { heading: '', subtitle: '' } });

  readonly subtitle = computed(() => {
    if (this.page.subtitle()) return this.page.subtitle()!;
    if (this.routeHeading().subtitle) return this.routeHeading().subtitle;
    const s = this.session.scope();
    if (!s?.label) return 'Monitor your platform, users, and live business metrics.';
    return s.kind === 'property' ? s.label : `${s.label} · ${s.count} propert${s.count === 1 ? 'y' : 'ies'}`;
  });

  constructor() {
    this.router.events.pipe(filter(e => e instanceof NavigationEnd)).subscribe(() => this.mobileOpen.set(false));
    this.router.events.pipe(filter(e => e instanceof NavigationStart)).subscribe(() => this.page.clear());
  }

  toggleSidebar() {
    const v = !this.sidebarExpanded();
    this.sidebarExpanded.set(v);
    localStorage.setItem('sidebarExpanded', JSON.stringify(v));
    const root = document.documentElement;
    root.classList.remove('sidebar-expanded', 'sidebar-collapsed');
    root.classList.add(v ? 'sidebar-expanded' : 'sidebar-collapsed');
  }

  toggleTheme() { this.theme.set(this.theme.isDark() ? 'light' : 'dark'); }

  private savedSidebar(): boolean {
    const s = localStorage.getItem('sidebarExpanded');
    return s === null ? true : JSON.parse(s);
  }
}
