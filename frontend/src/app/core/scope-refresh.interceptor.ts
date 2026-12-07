import { HttpInterceptorFn, HttpResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { tap } from 'rxjs';
import { SessionStore } from './session.store';

/** Saves that change what the scope picker lists: a property (new, edited, set up or imported from Excel,
 *  reactivated), a portfolio (new, edited, deleted), a cluster or an organization. Not profile cells or attributes. */
const CHANGES_SCOPE = /^\/api\/app\/(portfolios\/|properties\/(new|setup|import|\d+\/(page|reactivate))\/|entity\/(cluster|organization)\/)/;

/** After such a save, only the scope picker's choices are fetched again (no page reload). */
export const scopeRefreshInterceptor: HttpInterceptorFn = (req, next) => {
  if (req.method === 'GET' || !CHANGES_SCOPE.test(req.url)) return next(req);
  const session = inject(SessionStore);
  return next(req).pipe(tap(e => { if (e instanceof HttpResponse && e.ok) session.scopeOptionsChanged(); }));
};
