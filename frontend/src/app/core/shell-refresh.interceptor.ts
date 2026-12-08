import { HttpInterceptorFn, HttpResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { tap } from 'rxjs';
import { SessionStore } from './session.store';

/** Saves that can change what the shell shows: finance (signing a contract switches its reports and the Billing
 *  menu on; ending or suspending one switches them off; invoices and payments change the header counts). */
const CHANGES_SHELL = /^\/api\/app\/finance\//;

/** After such a save, the sidebar, counts and Reports menu are fetched again (SessionStore.refreshShell). The page
 *  reloads its own data itself, so no browser reload is needed to see the result. */
export const shellRefreshInterceptor: HttpInterceptorFn = (req, next) => {
  if (req.method === 'GET' || !CHANGES_SHELL.test(req.url)) return next(req);
  const session = inject(SessionStore);
  return next(req).pipe(tap(e => { if (e instanceof HttpResponse && e.ok) session.refreshShell(); }));
};
