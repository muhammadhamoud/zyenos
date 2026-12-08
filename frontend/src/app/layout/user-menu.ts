import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../core/session.store';
import { ClickOutside } from '../shared/click-outside';
import { InstallService } from '../shared/install';

interface MenuRow { label: string; icon: string; tone: string; link: string; show: boolean; }

/** The account menu (partials/nav_items/user.html), with the same row spacing as the Reports menu. */
@Component({
  selector: 'app-user-menu',
  imports: [ClickOutside, RouterLink],
  template: `
    @let u = session.user()!;
    <div class="group relative" (clickOutside)="open.set(false)" (escape)="open.set(false)">
      <button type="button" class="app-bar-user-button" aria-label="Account menu" (click)="open.update(v => !v)" [attr.aria-expanded]="open()">
        @if (u.short_name) { <span class="app-bar-user-name hidden sm:block" [title]="u.short_name">{{ u.short_name }}</span> }
        @if (u.avatar_url && !avatarFailed()) {
          <img [src]="u.avatar_url" alt="" (error)="avatarFailed.set(true)" class="h-9 w-9 shrink-0 rounded-full object-cover ring-1 ring-slate-200 dark:ring-slate-700">
        } @else {
          <span class="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-600 to-brand-secondary text-sm font-semibold text-white" aria-hidden="true">{{ u.initials }}</span>
        }
        <i class="app-bar-user-chevron fas fa-chevron-down text-xs transition duration-200" [class.rotate-180]="open()"></i>
      </button>
      @if (open()) {
        <div class="app-bar-menu absolute right-0 z-50 mt-3 w-64 rounded-xl border border-slate-200 bg-white p-2 shadow-panel dark:border-slate-700 dark:bg-slate-900">
          <a routerLink="/profile" (click)="open.set(false)">
            <div class="rounded-xl bg-slate-50 px-4 py-3 dark:bg-slate-800">
              @if (u.name) { <p class="mb-1 truncate text-sm font-semibold text-slate-900 dark:text-white" [title]="u.name">{{ u.name }}</p> }
              <p class="flex min-w-0 items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400"><i class="fas fa-shield-alt w-3.5 shrink-0 text-center"></i><span class="app-bar-user-role">{{ u.role }}</span></p>
              @if (u.username) { <p class="mt-1 flex min-w-0 items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400" [title]="u.username"><i class="fas fa-user w-3.5 shrink-0 text-center"></i><span class="truncate">{{ u.username }}</span></p> }
              <p class="mt-1 flex min-w-0 items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400" [title]="u.email"><i class="fas fa-envelope w-3.5 shrink-0 text-center"></i><span class="truncate">{{ u.email }}</span></p>
            </div>
          </a>
          <div class="app-bar-menu-list mt-2">
            @for (row of rows(); track row.label) {
              @if (row.show) {
                @if (inApp(row.link); as r) {
                  <a [routerLink]="r.path" [fragment]="r.fragment" (click)="open.set(false)" class="app-bar-menu-link flex items-center rounded-xl text-sm font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-900 dark:text-slate-200 dark:hover:bg-slate-800 dark:hover:text-white">
                  <span class="app-bar-menu-icon flex items-center justify-center rounded-xl" [class]="row.tone"><i class="fas" [class]="row.icon"></i></span>
                  <span>{{ row.label }}</span>
                </a>
                } @else {
                  <a [href]="row.link" class="app-bar-menu-link flex items-center rounded-xl text-sm font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-900 dark:text-slate-200 dark:hover:bg-slate-800 dark:hover:text-white">
                  <span class="app-bar-menu-icon flex items-center justify-center rounded-xl" [class]="row.tone"><i class="fas" [class]="row.icon"></i></span>
                  <span>{{ row.label }}</span>
                </a>
                }
              }
            }
            @if (install.available()) {
              <button type="button" (click)="open.set(false); install.install()" class="app-bar-menu-link flex w-full items-center rounded-xl text-left text-sm font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-900 dark:text-slate-200 dark:hover:bg-slate-800 dark:hover:text-white">
                <span class="app-bar-menu-icon flex items-center justify-center rounded-xl bg-sky-50 text-sky-600 dark:bg-sky-500/10 dark:text-sky-400"><i class="fas fa-download"></i></span>
                <span>Install app</span>
              </button>
            }
            <div class="my-2 border-t border-slate-200 dark:border-slate-700"></div>
            <button type="button" (click)="session.logout()" class="app-bar-menu-link flex w-full items-center rounded-xl text-left text-sm font-medium text-rose-600 transition hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-500/10">
              <span class="app-bar-menu-icon flex items-center justify-center rounded-xl bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-400"><i class="fas fa-sign-out-alt"></i></span>
              <span>Logout</span>
            </button>
          </div>
        </div>
      }
    </div>`,
})
export class UserMenu {
  readonly session = inject(SessionStore);
  readonly install = inject(InstallService);
  readonly open = signal(false);
  readonly avatarFailed = signal(false);
  readonly links = this.session.links;

  rows(): MenuRow[] {
    const l = this.links(), can = this.session.can();
    return [
      { label: 'My Profile', icon: 'fa-user-cog', tone: 'bg-sky-50 text-sky-600 dark:bg-sky-500/10 dark:text-sky-400', link: '/profile', show: true },
      { label: 'Property profiles', icon: 'fa-id-card', tone: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-400', link: '/properties', show: true },
      { label: 'Portfolios', icon: 'fa-layer-group', tone: 'bg-sky-50 text-sky-600 dark:bg-sky-500/10 dark:text-sky-400', link: '/portfolios', show: true },
      { label: 'Create Property', icon: 'fa-building', tone: 'bg-sky-50 text-sky-600 dark:bg-sky-500/10 dark:text-sky-400', link: l['property_create'], show: !!can?.create_properties },
      { label: 'User Management', icon: 'fa-users-cog', tone: 'bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-400', link: '/users', show: !!can?.manage_users },
      { label: 'Reports & groups', icon: 'fa-folder-open', tone: 'bg-violet-50 text-violet-600 dark:bg-violet-500/10 dark:text-violet-400', link: '/report-admin', show: !!this.session.user()?.is_site_owner },
      { label: 'Subscriptions', icon: 'fa-key', tone: 'bg-sky-50 text-sky-600 dark:bg-sky-500/10 dark:text-sky-400', link: '/subscriptions', show: !!this.session.user()?.is_site_owner },
      { label: 'Finance', icon: 'fa-file-invoice-dollar', tone: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-400', link: '/finance', show: !!can?.manage_finance },
      { label: 'Billing', icon: 'fa-file-invoice-dollar', tone: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-400', link: '/billing', show: !!can?.view_billing },
      { label: 'Usage', icon: 'fa-chart-bar', tone: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-400', link: '/usage', show: !!can?.view_usage },
      { label: 'Help and support', icon: 'fa-life-ring', tone: 'bg-violet-50 text-violet-600 dark:bg-violet-500/10 dark:text-violet-400', link: '/help', show: true },
    ];
  }

  /** '/profile#preferences' -> {path: '/profile', fragment: 'preferences'}: opened inside the app (no reload). A Django
   *  page (its path ends with a slash, e.g. /jobs/) or another site is a plain link. */
  inApp(link: string | undefined): { path: string; fragment: string | undefined } | null {
    if (!link?.startsWith('/') || link.startsWith('//')) return null;
    const [path, fragment] = link.split('#');
    if (path.split('?')[0].endsWith('/')) return null;
    return { path, fragment };
  }

}
