import { RouterLink } from '@angular/router';
import { Component, ElementRef, computed, effect, inject, signal, untracked, viewChild } from '@angular/core';
import { Subject, debounceTime, distinctUntilChanged, switchMap, of } from 'rxjs';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ApiService } from '../core/api.service';
import { ScopeOptions } from '../core/models';
import { SessionStore } from '../core/session.store';
import { ClickOutside } from '../shared/click-outside';

/** The working-scope picker of the header (partials/nav_items/property.html): a property, cluster, portfolio or
 *  all properties. Switching changes only the data on the page, without reloading it. */
@Component({
  selector: 'app-scope-picker',
  imports: [ClickOutside, RouterLink],
  templateUrl: './scope-picker.html',
})
export class ScopePicker {
  private api = inject(ApiService);
  readonly session = inject(SessionStore);
  readonly open = signal(false);
  readonly q = signal('');
  readonly options = signal<ScopeOptions | null>(null);
  readonly busy = signal(false);
  private search = viewChild<ElementRef<HTMLInputElement>>('search');
  private query$ = new Subject<string>();

  readonly scope = this.session.scope;
  readonly icon = computed(() => ({ portfolio: 'fa-layer-group', cluster: 'fa-sitemap', all: 'fa-city' } as Record<string, string>)[this.scope()?.kind ?? ''] ?? 'fa-building');
  readonly single = computed(() => (this.options()?.total ?? 2) <= 1);

  constructor() {
    this.query$.pipe(
      debounceTime(250), distinctUntilChanged(),
      switchMap(q => this.api.scopeOptions(q)),
      takeUntilDestroyed(),
    ).subscribe(o => this.options.set(o));
    // The first choices, ready before a click; again (with the current search) after a property, portfolio, cluster
    // or organization was saved or deleted, so a new one is there at once.
    effect(() => {
      this.session.scopeOptionsVersion();
      untracked(() => this.api.scopeOptions(this.q().trim() || undefined).subscribe(o => this.options.set(o)));
    });
  }

  toggle() {
    this.open.update(v => !v);
    if (this.open()) setTimeout(() => this.search()?.nativeElement.focus());
  }

  onSearch(value: string) { this.q.set(value); this.query$.next(value.trim()); }

  async pick(value: string) {
    this.busy.set(true);
    const ok = await this.session.setScope(value);
    this.busy.set(false);
    if (ok) {
      this.open.set(false);
      this.onSearch('');
      this.api.scopeOptions().subscribe(o => this.options.set(o));
    }
  }
}
