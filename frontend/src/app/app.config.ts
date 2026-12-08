import { ApplicationConfig, inject, isDevMode, provideAppInitializer, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideServiceWorker } from '@angular/service-worker';
import { provideHttpClient, withFetch, withInterceptors, withXsrfConfiguration } from '@angular/common/http';
import { provideRouter, withComponentInputBinding, withInMemoryScrolling } from '@angular/router';
import { routes } from './app.routes';
import { SessionStore } from './core/session.store';
import { ThemeService } from './core/theme.service';
import { authInterceptor } from './core/auth.interceptor';
import { progressInterceptor } from './core/progress';
import { scopeRefreshInterceptor } from './core/scope-refresh.interceptor';
import { shellRefreshInterceptor } from './core/shell-refresh.interceptor';

/** The sign-in and account pages (app.routes.ts, first group): no session, so no bootstrap. */
export const PUBLIC_PATHS = /^\/app\/(login|signed-out|password-reset(\/sent)?|reset\/complete|reset\/[^/]+\/[^/]+)\/?$/;

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideRouter(routes, withComponentInputBinding(), withInMemoryScrolling({ scrollPositionRestoration: 'top' })),
    provideHttpClient(
      withFetch(),
      // Django's CSRF protection: the csrftoken cookie goes back as the X-CSRFToken header on POST/PUT/PATCH/DELETE.
      withXsrfConfiguration({ cookieName: 'csrftoken', headerName: 'X-CSRFToken' }),
      withInterceptors([progressInterceptor, authInterceptor, scopeRefreshInterceptor, shellRefreshInterceptor]),
    ),
    // Installable app: the service worker (ngsw-config.json) caches the build so the app starts fast and opens
    // offline; pages still come from the network first, so Django's sign-in redirect keeps working.
    provideServiceWorker('ngsw-worker.js', { enabled: !isDevMode(), registrationStrategy: 'registerWhenStable:30000' }),
    // Load the user, menus and scope once, before the first page shows (not on the sign-in pages: no session yet).
    provideAppInitializer(async () => {
      if (PUBLIC_PATHS.test(location.pathname)) return;
      const session = inject(SessionStore);
      const theme = inject(ThemeService);   // inject() only works before the first await
      await session.load();
      theme.init(session.user()?.theme ?? 'system');
    }),
  ],
};
