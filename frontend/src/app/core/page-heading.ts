import { Injectable, signal } from '@angular/core';

/** A page can replace the header's title and subtitle with its own (e.g. a report group's name), as the Django
 *  pages do with page_title / page_subtitle. Cleared on every navigation by the shell. */
@Injectable({ providedIn: 'root' })
export class PageHeading {
  readonly title = signal<string | null>(null);
  readonly subtitle = signal<string | null>(null);

  set(title: string, subtitle = '') {
    this.title.set(title);
    this.subtitle.set(subtitle || null);
    document.title = title;
  }

  clear() { this.title.set(null); this.subtitle.set(null); }
}
