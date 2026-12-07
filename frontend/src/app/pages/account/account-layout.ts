import { Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink, RouterOutlet } from '@angular/router';
import { Logo } from '../../shared/logo';
import { AccountApi } from './account.api';

/** The frame of the sign-in and account pages (templates/layouts/auth.html and partials/auth_footer.html): the site's
 *  logo, name and subtitle on top, the page's box in the middle, the notices and copyright below. */
@Component({
  selector: 'app-account-layout',
  imports: [Logo, RouterLink, RouterOutlet],
  template: `
    <div class="flex min-h-screen flex-col bg-gradient-to-br from-slate-100 via-white to-blue-50 dark:from-slate-950 dark:via-slate-900 dark:to-slate-950">
      @if (api.state(); as st) {
        <header class="px-4 pt-6 sm:px-6"><div class="mx-auto flex max-w-6xl items-center justify-between gap-4">
          <a routerLink="/login" class="flex min-w-0 items-center gap-3" [attr.aria-label]="st.site.name">
            @if (st.site.logo_url) {
              <span class="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-[1.1rem] border border-slate-200/80 bg-white text-slate-900 shadow-[0_10px_30px_-12px_rgba(15,23,42,0.35)] dark:border-slate-700/80 dark:bg-slate-900 dark:text-white">
                <app-logo [from]="st.site" size="h-10 w-10 rounded-lg" />
              </span>
            } @else {
              <!-- the built-in mark as the app icon shows it (white on the theme's navbar gradient) -->
              <span class="brand-tile h-12 w-12"><app-logo [from]="st.site" size="h-8 w-8" /></span>
            }
            <span class="min-w-0">
              <span class="block truncate text-lg font-semibold text-slate-900 dark:text-white">{{ st.site.name }}</span>
              @if (st.site.slogan) { <span class="block truncate text-xs font-medium tracking-[0.08em] text-slate-500 dark:text-slate-400">{{ st.site.slogan }}</span> }
            </span>
          </a>
          @if (st.site.support_email) {
            <a [href]="'mailto:' + st.site.support_email" class="hidden shrink-0 text-sm text-slate-500 hover:text-brand-700 sm:inline dark:text-slate-400 dark:hover:text-brand-accent">
              <i class="fas fa-life-ring mr-1 text-xs" aria-hidden="true"></i> Need help?
            </a>
          }
        </div></header>

        <main class="flex flex-1 items-center justify-center px-4 py-10 sm:px-6">
          <div class="w-full max-w-6xl"><router-outlet /></div>
        </main>

        <footer class="border-t border-slate-200/80 bg-white/60 backdrop-blur dark:border-slate-800 dark:bg-slate-950/60">
          <div class="px-4 sm:px-6"><div class="mx-auto max-w-6xl space-y-3 py-6 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
            @if (st.site.security_notice) {
              <p class="flex items-start gap-2 font-semibold text-slate-700 dark:text-slate-200">
                <i class="fas fa-lock mt-0.5 text-[11px] text-brand-700 dark:text-brand-accent" aria-hidden="true"></i>
                <span class="whitespace-pre-line">{{ st.site.security_notice }}</span>
              </p>
            }
            @if (st.site.legal_notice) {
              <p class="whitespace-pre-line"><strong class="font-semibold text-slate-700 dark:text-slate-200">Legal Notice:</strong> {{ st.site.legal_notice }}</p>
            }
            @if (st.site.monitoring_notice) { <p class="whitespace-pre-line">{{ st.site.monitoring_notice }}</p> }
            <div class="flex flex-col gap-2 border-t border-slate-200/80 pt-3 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800">
              <p>{{ st.site.copyright_line }}</p>
              <nav class="flex flex-wrap items-center gap-x-4 gap-y-1" aria-label="Legal">
                <a class="hover:text-brand-700 dark:hover:text-brand-accent" [href]="st.site.terms.href"
                   [attr.target]="st.site.terms.external ? '_blank' : null" [attr.rel]="st.site.terms.external ? 'noopener' : null">Terms of Use</a>
                <a class="hover:text-brand-700 dark:hover:text-brand-accent" [href]="st.site.privacy.href"
                   [attr.target]="st.site.privacy.external ? '_blank' : null" [attr.rel]="st.site.privacy.external ? 'noopener' : null">Privacy Policy</a>
                @if (st.site.support_email) {
                  <a class="hover:text-brand-700 dark:hover:text-brand-accent" [href]="'mailto:' + st.site.support_email">{{ st.site.support_email }}</a>
                }
              </nav>
            </div>
          </div></div>
        </footer>
      } @else if (failed()) {
        <main class="flex flex-1 items-center justify-center px-4">
          <div class="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950 dark:text-rose-200">
            The sign-in page could not load. Please reload the page.
          </div>
        </main>
      } @else {
        <div class="app-splash">Loading…</div>
      }
    </div>`,
})
export class AccountLayout implements OnInit {
  readonly api = inject(AccountApi);
  readonly failed = signal(false);

  async ngOnInit() {
    try {
      const st = await this.api.load();
      // Signed in already (e.g. the back button after signing in): straight on, except on the signed-out page.
      if (st.authenticated && location.pathname.replace(/\/$/, '') === '/app/login') location.replace(st.next);
    } catch {
      this.failed.set(true);
    }
  }
}
