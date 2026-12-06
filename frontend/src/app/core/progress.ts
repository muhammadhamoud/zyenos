import { HttpInterceptorFn } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { finalize } from 'rxjs';

/** How many API calls are running: the navbar shows its progress line while any is. */
@Injectable({ providedIn: 'root' })
export class ProgressService {
  readonly active = signal(0);
}

export const progressInterceptor: HttpInterceptorFn = (req, next) => {
  const progress = inject(ProgressService);
  progress.active.update(n => n + 1);
  return next(req).pipe(finalize(() => progress.active.update(n => Math.max(0, n - 1))));
};
