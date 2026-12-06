import { Directive, computed, inject, input } from '@angular/core';
import { Router } from '@angular/router';

/** <a [appLink]="'/help/articles?category=budget'">: an in-app link from a full URL (path and query), as the API
 *  sends them. A real href, so open-in-new-tab and copy-link work; a plain click navigates inside the app. */
@Directive({
  selector: 'a[appLink]',
  host: { '[attr.href]': 'href()', '(click)': 'onClick($event)' },
})
export class AppLink {
  private router = inject(Router);
  readonly appLink = input.required<string>();
  readonly href = computed(() => '/app' + this.router.serializeUrl(this.router.parseUrl(this.appLink())));

  onClick(e: MouseEvent) {
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;   // let the browser open a new tab
    e.preventDefault();
    this.router.navigateByUrl(this.appLink());
  }
}
