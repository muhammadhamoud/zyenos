import { Directive, computed, inject, input } from '@angular/core';
import { Router } from '@angular/router';
import { Link } from '../core/models';

/** <a [appGo]="link">: a link as the API sends it ({route, href}). A ported page opens inside the app (a real href,
 *  so a new tab works too); a Django page not ported yet is a plain link. */
@Directive({
  selector: 'a[appGo]',
  host: { '[attr.href]': 'url()', '(click)': 'onClick($event)' },
})
export class GoLink {
  private router = inject(Router);
  readonly appGo = input.required<Link | null | undefined>();
  readonly url = computed(() => { const l = this.appGo(); return l?.route ? '/app' + l.route : l?.href ?? null; });

  onClick(e: MouseEvent) {
    const route = this.appGo()?.route;
    if (!route || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    this.router.navigateByUrl(route);
  }
}
