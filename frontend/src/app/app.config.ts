import { ApplicationConfig, inject, provideAppInitializer, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideHttpClient, withFetch, withInterceptors, withXsrfConfiguration } from '@angular/common/http';
import { provideRouter, withComponentInputBinding, withInMemoryScrolling } from '@angular/router';
import { routes } from './app.routes';
import { SessionStore } from './core/session.store';
import { ThemeService } from './core/theme.service';
import { authInterceptor } from './core/auth.interceptor';
import { progressInterceptor } from './core/progress';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideRouter(routes, withComponentInputBinding(), withInMemoryScrolling({ scrollPositionRestoration: 'top' })),
    provideHttpClient(
      withFetch(),
      // Django's CSRF protection: the csrftoken cookie goes back as the X-CSRFToken header on POST/PUT/PATCH/DELETE.
      withXsrfConfiguration({ cookieName: 'csrftoken', headerName: 'X-CSRFToken' }),
      withInterceptors([progressInterceptor, authInterceptor]),
    ),
    // Load the user, menus and scope once, before the first page shows.
    provideAppInitializer(async () => {
      const session = inject(SessionStore);
      const theme = inject(ThemeService);   // inject() only works before the first await
      await session.load();
      theme.init(session.user()?.theme ?? 'system');
    }),
  ],
};
