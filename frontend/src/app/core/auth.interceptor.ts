import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, throwError } from 'rxjs';
import { SessionStore } from './session.store';

/** The session ended while the app was open (Django answers 401/403 to an API call without a session):
 *  send the user to the login page, then back to where they were. Only once the shell had loaded: during start-up
 *  SessionStore.load() handles it. */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const session = inject(SessionStore);
  return next(req).pipe(catchError((err: unknown) => {
    if (err instanceof HttpErrorResponse && err.status === 403 && session.data() && req.url.startsWith('/api/')
        && /credentials|not authenticated|authentication/i.test(JSON.stringify(err.error ?? ''))) {
      session.toLogin();
    }
    return throwError(() => err);
  }));
};
