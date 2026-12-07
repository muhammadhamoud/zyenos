import { Component, inject, input } from '@angular/core';
import { toObservable } from '@angular/core/rxjs-interop';
import { CanActivateFn, Router, RouterLink } from '@angular/router';
import { filter, map, take } from 'rxjs';
import { SessionStore } from '../../core/session.store';

/** Finance tabs (site owner). */
@Component({
  selector: 'app-finance-tabs',
  imports: [RouterLink],
  template: `
    <nav class="dm-tabs" aria-label="Finance">
      <a routerLink="/finance" [class.is-on]="tab() === 'overview'"><i class="fas fa-chart-pie text-xs"></i> Overview</a>
      <a routerLink="/finance/invoices" [class.is-on]="tab() === 'invoices'"><i class="fas fa-file-invoice-dollar text-xs"></i> Invoices</a>
      <a routerLink="/finance/contracts" [class.is-on]="tab() === 'contracts'"><i class="fas fa-file-signature text-xs"></i> Contracts</a>
      <a routerLink="/finance/plans" [class.is-on]="tab() === 'plans'"><i class="fas fa-layer-group text-xs"></i> Plans</a>
      <a routerLink="/finance/fees" [class.is-on]="tab() === 'fees'"><i class="fas fa-tags text-xs"></i> Fees</a>
      <a routerLink="/finance/settings" [class.is-on]="tab() === 'settings'"><i class="fas fa-sliders-h text-xs"></i> Settings</a>
    </nav>`,
})
export class FinanceTabs {
  readonly tab = input.required<string>();
}

/** Route guards: Finance is the site owner's (others go to their Billing page, or the Dashboard); Billing is for
 *  customers' Owners / Admins. They wait for the shell's bootstrap data. The API refuses on its own as well. */
function guard(allowed: (can: NonNullable<ReturnType<SessionStore['can']>>) => boolean, fallback: (can: any) => string): CanActivateFn {
  return () => {
    const session = inject(SessionStore), router = inject(Router);
    return toObservable(session.data).pipe(
      filter(d => !!d), take(1),
      map(d => allowed(d!.can) ? true : router.createUrlTree([fallback(d!.can)])),
    );
  };
}
export const financeGuard = guard(can => !!can.manage_finance, can => can.view_billing ? '/billing' : '/dashboard');
export const billingGuard = guard(can => !!can.view_billing, can => can.manage_finance ? '/finance' : '/dashboard');
