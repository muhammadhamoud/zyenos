import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { Pager } from '../../shared/pager';
import { HelpCard } from './article-card';
import { HelpApi } from './help.api';
import { HelpArticles } from './help.models';
import { HelpTabs } from './help-tabs';

/** Article list with search, topic and kind (templates/helpcenter/articles.html). Filters live in the URL. */
@Component({
  selector: 'app-help-articles',
  imports: [RouterLink, HelpTabs, HelpCard, Pager],
  template: `
    @let d = data();
    <app-help-tabs tab="articles" [canManage]="!!d?.can_manage" />
    <div class="card mt-4">
      <form class="toolbar help-filter" (submit)="$event.preventDefault(); apply({ q: term(), page: null })">
        <div class="toolbar-search"><i class="fas fa-search"></i><input class="field w-full" type="search" placeholder="Search guides, tutorials and FAQs…" [value]="term()" (input)="term.set($any($event.target).value)"></div>
        <select class="field help-filter-select" aria-label="Topic" [value]="category() ?? ''" (change)="apply({ category: $any($event.target).value || null, page: null })">
          <option value="">All topics</option>
          @for (c of d?.categories ?? []; track c.slug) { <option [value]="c.slug" [selected]="c.slug === category()">{{ c.name }}</option> }
        </select>
        <button class="btn btn-secondary btn-sm" type="submit">Search</button>
        @if (d?.can_manage) { <a [href]="d!.new_url" class="btn btn-primary btn-sm ml-auto"><i class="fas fa-plus"></i> New article</a> }
      </form>
      <div class="help-chips">
        <a href="" (click)="$event.preventDefault(); apply({ kind: null, page: null })" class="help-chip" [class.is-on]="!kind()">All</a>
        @for (k of d?.kinds ?? []; track k.key) {
          <a href="" (click)="$event.preventDefault(); apply({ kind: k.key, page: null })" class="help-chip" [class.is-on]="kind() === k.key"><i class="fas" [class]="k.icon"></i> {{ k.label }}</a>
        }
      </div>
    </div>
    @if (d) {
      @if (d.items.length) {
        <p class="help-muted mt-4">{{ d.page.count }} result{{ d.page.count === 1 ? '' : 's' }}@if (d.q) { for "{{ d.q }}"}@if (d.category) { in {{ d.category.name }}}.</p>
        <div class="help-cards mt-2">@for (a of d.items; track a.slug) { <app-help-card [article]="a" /> }</div>
        <div class="mt-4"><app-pager [info]="d.page" (go)="apply({ page: $event > 1 ? $event + '' : null })" /></div>
      } @else {
        <div class="help-empty card mt-4"><i class="fas fa-search"></i>
          <p>Nothing found@if (d.q) { for "{{ d.q }}"}. Try other words, or <a class="link" routerLink="/help/tickets/new" [queryParams]="{ subject: d.q || null }">ask the support team</a>.</p></div>
      }
    }`,
})
export class HelpArticlesPage {
  private api = inject(HelpApi);
  private router = inject(Router);
  readonly q = input<string>();
  readonly kind = input<string>();
  readonly category = input<string>();
  readonly page = input<string>();
  readonly term = signal('');
  readonly data = signal<HelpArticles | null>(null);

  constructor() {
    effect(() => {
      const query = { q: this.q(), kind: this.kind(), category: this.category(), page: this.page() };
      untracked(() => { this.term.set(query.q ?? ''); this.api.articles(query).subscribe(d => this.data.set(d)); });
    });
  }

  apply(change: Record<string, string | null>) {
    this.router.navigate([], { queryParams: change, queryParamsHandling: 'merge' });
  }
}
