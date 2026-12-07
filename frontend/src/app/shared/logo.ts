import { Component, computed, inject, input } from '@angular/core';
import { SessionStore } from '../core/session.store';

export interface SiteLogo { name: string; logo_url: string | null; logo_dark_url: string | null; logo_mark_url: string; }

/** The site's logo: the one uploaded in Django admin > Site information (and its dark version), else the built-in
 *  mark painted in the current colour (partials/site_logo.html and logo_mark.html). */
@Component({
  selector: 'app-logo',
  // a flex box, not an inline element: an inline host puts the mark on a text line, whose room for descenders
  // pushed it about 3 px above the middle of its tile
  host: { class: 'inline-flex shrink-0 items-center justify-center' },
  template: `
    @if (site()?.logo_url) {
      <img [src]="site()!.logo_url" [alt]="site()!.name + ' logo'" [class]="size() + ' object-contain' + (site()!.logo_dark_url ? ' dark:hidden' : '')">
      @if (site()!.logo_dark_url) {
        <img [src]="site()!.logo_dark_url" [alt]="site()!.name + ' logo'" [class]="size() + ' hidden object-contain dark:block'">
      }
    } @else {
      <span [class]="size() + ' inline-block'" [style]="maskStyle()" role="img" [attr.aria-label]="site()?.name"></span>
    }`,
})
export class Logo {
  readonly size = input('h-12 w-12');
  /** The site's logo fields when there is no session yet (the sign-in pages); otherwise the shell's. */
  readonly from = input<SiteLogo | null>(null);
  private session = inject(SessionStore);
  readonly site = computed<SiteLogo | null | undefined>(() => this.from() ?? this.session.site());
  readonly maskStyle = computed(() => {
    const url = this.site()?.logo_mark_url;
    return url ? `background-color: var(--souq-logo-color, currentColor); -webkit-mask: url('${url}') center / contain no-repeat; mask: url('${url}') center / contain no-repeat;` : '';
  });
}
