import { Component, Injectable, computed, inject, signal } from '@angular/core';
import { NavigationStart, Router } from '@angular/router';
import { SwUpdate } from '@angular/service-worker';
import { filter } from 'rxjs';

/** Chrome / Edge / Android's install offer (not in TypeScript's DOM types yet). */
interface InstallPromptEvent extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}
declare global { interface Window { __installPrompt?: InstallPromptEvent; } }

const DISMISSED = 'installPromptDismissed';

/** Installing the app on a phone, tablet or computer (PWA: public/manifest.webmanifest, ngsw-config.json).
 *
 *  - Chrome, Edge, Samsung Internet (Android, Windows, macOS, Linux): the browser's offer is caught in index.html
 *    (`window.__installPrompt`) and `install()` opens the browser's own install dialog.
 *  - iPhone / iPad: Safari has no install API, so the banner explains Share > Add to Home Screen.
 *  - Already installed (opened from the home screen or as an app window): nothing is offered.
 *
 *  The banner shows on the first visit only: Install or Not now hides it for good on that device (localStorage).
 *  The account menu keeps an *Install app* item for later. */
@Injectable({ providedIn: 'root' })
export class InstallService {
  private event = signal<InstallPromptEvent | null>(window.__installPrompt ?? null);
  readonly installed = signal(InstallService.standalone());
  readonly ios = InstallService.isIos();
  /** The site's name (Django admin > Site information), as the manifest gives it: the name the app installs under. */
  readonly name = signal('the app');
  private dismissed = signal(!!localStorage.getItem(DISMISSED));
  /** The banner is open (first visit, or reopened from the account menu). */
  private reopened = signal(false);
  /** Whether this device can install the app now (for the account menu item). */
  readonly available = computed(() => !this.installed() && (!!this.event() || this.ios));
  readonly bannerOpen = computed(() => this.available() && (!this.dismissed() || this.reopened()));

  constructor() {
    fetch('manifest.webmanifest').then(r => r.json()).then(m => m?.name && this.name.set(m.name)).catch(() => undefined);
    window.addEventListener('installpromptready', () => this.event.set(window.__installPrompt ?? null));
    window.addEventListener('appinstalled', () => { this.installed.set(true); this.event.set(null); this.remember(); });
    matchMedia('(display-mode: standalone)').addEventListener('change', e => this.installed.set(e.matches || this.installed()));
  }

  /** Opens the browser's install dialog (Chrome / Edge / Android); on iPhone / iPad, the banner with the steps. */
  async install() {
    const e = this.event();
    if (!e) { this.reopened.set(true); return; }
    await e.prompt();
    const { outcome } = await e.userChoice;
    this.event.set(null);           // an offer can be used once; the browser sends a new one if it may ask again
    window.__installPrompt = undefined;
    this.remember();
    if (outcome === 'accepted') this.installed.set(true);
  }

  /** Not now: the banner stays closed on this device. */
  dismiss() { this.remember(); }

  private remember() {
    localStorage.setItem(DISMISSED, new Date().toISOString());
    this.dismissed.set(true);
    this.reopened.set(false);
  }

  private static standalone(): boolean {
    return matchMedia('(display-mode: standalone)').matches || matchMedia('(display-mode: window-controls-overlay)').matches
      || (navigator as Navigator & { standalone?: boolean }).standalone === true;
  }

  private static isIos(): boolean {
    const ua = navigator.userAgent;
    return /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);   // iPadOS says Mac
  }
}

/** A new build is live: the service worker has fetched it, and the next page change loads it (a full page load
 *  instead of an in-app navigation), so nobody loses what they are typing. */
@Injectable({ providedIn: 'root' })
export class AppUpdates {
  private ready = false;

  constructor() {
    const sw = inject(SwUpdate);
    if (!sw.isEnabled) return;
    sw.versionUpdates.pipe(filter(e => e.type === 'VERSION_READY')).subscribe(() => this.ready = true);
    sw.unrecoverable.subscribe(() => location.reload());
    inject(Router).events.pipe(filter(e => e instanceof NavigationStart)).subscribe(e => {
      if (this.ready) location.assign('/app' + (e as NavigationStart).url);
    });
    // an app left open for days still notices new builds
    setInterval(() => sw.checkForUpdate().catch(() => undefined), 60 * 60 * 1000);
  }
}

/** The first-visit banner: bottom of the screen on phones, bottom-left on larger screens (the snackbars are
 *  bottom-right). In the app root, so it shows on the sign-in page too. */
@Component({
  selector: 'app-install-banner',
  template: `
    @if (install.bannerOpen()) {
      <div role="dialog" aria-labelledby="install-title"
           class="fixed inset-x-3 bottom-3 z-[90] rounded-2xl border border-slate-200 bg-white p-4 shadow-panel sm:inset-x-auto sm:left-5 sm:bottom-5 sm:w-96 dark:border-slate-700 dark:bg-slate-900"
           style="padding-bottom: max(1rem, env(safe-area-inset-bottom))">
        <div class="flex items-start gap-3">
          <img src="icons/icon-192.png" alt="" class="h-12 w-12 shrink-0 rounded-xl">
          <div class="min-w-0 flex-1">
            <p id="install-title" class="text-sm font-semibold text-slate-900 dark:text-white">Install {{ install.name() }}</p>
            @if (install.ios) {
              <p class="mt-1 text-sm text-slate-600 dark:text-slate-300">
                Add the app to your home screen: tap
                <svg class="mx-0.5 inline h-4 w-4 -translate-y-0.5 text-brand-600 dark:text-sky-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-label="Share" role="img"><path d="M12 3v12M8 7l4-4 4 4M7 11H5v10h14V11h-2"/></svg>
                <strong>Share</strong>, then <strong>Add to Home Screen</strong>.
              </p>
            } @else {
              <p class="mt-1 text-sm text-slate-600 dark:text-slate-300">Open it from your home screen or desktop, in its own window, like any other app.</p>
            }
          </div>
          <button type="button" (click)="install.dismiss()" aria-label="Close"
                  class="-mr-1 -mt-1 rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800 dark:hover:text-slate-200"><i class="fas fa-times"></i></button>
        </div>
        <div class="mt-3 flex justify-end gap-2">
          @if (install.ios) {
            <button type="button" class="btn btn-primary btn-sm" (click)="install.dismiss()">Got it</button>
          } @else {
            <button type="button" class="btn btn-secondary btn-sm" (click)="install.dismiss()">Not now</button>
            <button type="button" class="btn btn-primary btn-sm" (click)="install.install()"><i class="fas fa-download mr-1.5"></i>Install</button>
          }
        </div>
      </div>
    }`,
})
export class InstallBanner {
  readonly install = inject(InstallService);
}
