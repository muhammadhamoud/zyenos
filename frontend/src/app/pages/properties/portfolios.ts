import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { Pager } from '../../shared/pager';
import { PropertiesApi } from './properties.api';
import { PortfolioItem, Portfolios } from './properties.models';
import { askConfirm } from '../../shared/confirm';

/** Portfolios (templates/properties/portfolio_list.html). */
@Component({
  selector: 'app-portfolios',
  imports: [RouterLink, Pager],
  template: `
    @let d = data();
    <div class="space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <p class="text-sm text-slate-500">Pick a portfolio from the property switcher at the top to work on all its properties together. A portfolio never gives access to a property you don't already have.</p>
        <a routerLink="/portfolios/new" class="btn btn-primary"><i class="fas fa-plus"></i> New portfolio</a>
      </div>
      <form class="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-soft dark:border-slate-800 dark:bg-slate-900" (submit)="$event.preventDefault(); go(term(), mineOnly(), 1)">
        <div class="relative min-w-[16rem] flex-1">
          <i class="fas fa-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-xs text-slate-400"></i>
          <input type="search" placeholder="Portfolio name, owner or a property in it" aria-label="Search portfolios" [value]="term()" (input)="term.set($any($event.target).value)"
                 class="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm dark:border-slate-700 dark:bg-slate-900">
        </div>
        <label class="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300"><input type="checkbox" [checked]="mineOnly()" (change)="go(term(), $any($event.target).checked, 1)"> Mine only</label>
        <button type="submit" class="btn btn-secondary btn-sm"><i class="fas fa-search"></i> Search</button>
        @if (d?.q || d?.mine) { <button type="button" class="btn btn-ghost btn-sm" (click)="go('', false, 1)">Clear</button> }
        <span class="ml-auto text-xs text-slate-500">{{ d?.page?.count ?? 0 }} portfolio{{ d?.page?.count === 1 ? '' : 's' }}@if (d?.q) { matching "{{ d!.q }}"}</span>
      </form>
      @if (d?.items?.length) {
        <div class="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          @for (p of d!.items; track p.id) {
            <div class="rounded-xl border border-slate-200 bg-white p-4 shadow-soft dark:border-slate-800 dark:bg-slate-900">
              <div class="flex items-start justify-between gap-3">
                <div><h2 class="text-lg font-semibold">{{ p.name }}</h2>@if (p.description) { <p class="mt-1 text-sm text-slate-500">{{ p.description }}</p> }</div>
                @if (p.is_shared) { <span class="rounded-full bg-emerald-50 px-2 py-1 text-xs text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">Shared</span> }
                @else { <span class="rounded-full bg-slate-100 px-2 py-1 text-xs dark:bg-slate-800">Private</span> }
              </div>
              <div class="mt-4 flex flex-wrap gap-2">
                @for (x of p.properties; track x.id) { <span class="rounded-full bg-blue-50 px-2 py-1 text-xs text-blue-700 dark:bg-blue-500/10 dark:text-blue-300">{{ x.name }}</span> }
                @empty { <span class="text-xs text-slate-500">No properties you can access.</span> }
              </div>
              <div class="mt-4 flex items-center justify-between border-t border-slate-200 pt-3 text-xs text-slate-500 dark:border-slate-800">
                <span>Owner: {{ p.owner }}</span>
                @if (p.can_edit) {
                  <span class="flex gap-3">
                    <a [routerLink]="['/portfolios', p.id]" class="btn btn-ghost btn-sm btn-icon" title="Edit"><i class="fas fa-pen text-xs"></i></a>
                    <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" title="Delete" (click)="remove(p)"><i class="fas fa-trash text-xs"></i></button>
                  </span>
                }
              </div>
            </div>
          }
        </div>
        <app-pager [info]="d!.page" (go)="go(d!.q, d!.mine, $event)" />
      } @else if (d) {
        <div class="rounded-xl border border-dashed border-slate-300 p-10 text-center text-sm text-slate-500 dark:border-slate-700">
          @if (d.q || d.mine) { No portfolio matches. <a href="" (click)="$event.preventDefault(); go('', false, 1)" class="text-brand-600 hover:underline">Show all</a> }
          @else { No portfolios yet. Create one to work on several properties at once. }
        </div>
      }
    </div>`,
})
export class PortfoliosPage {
  private api = inject(PropertiesApi);
  private router = inject(Router);
  private session = inject(SessionStore);
  readonly q = input<string>();
  readonly mine = input<string>();
  readonly page = input<string>();
  readonly data = signal<Portfolios | null>(null);
  readonly term = signal('');
  readonly mineOnly = signal(false);

  constructor() {
    effect(() => {
      const q = this.q() ?? '', mine = this.mine() === '1', page = Number(this.page() || 1);
      untracked(() => { this.term.set(q); this.mineOnly.set(mine); this.api.portfolios(q, mine, page).subscribe(d => this.data.set(d)); });
    });
  }

  go(q: string, mine: boolean, page: number) {
    this.router.navigate([], { queryParams: { q: q.trim() || null, mine: mine ? '1' : null, page: page > 1 ? page : null } });
  }

  async remove(p: PortfolioItem) {
    if (!await askConfirm({ title: 'Delete portfolio', message: `Delete the portfolio "${p.name}"? Its properties are not affected.`, ok: 'Delete', tone: 'danger' })) return;
    this.api.deletePortfolio(p.id).subscribe(() => {
      this.data.update(d => d && { ...d, items: d.items.filter(x => x.id !== p.id) });
      if (this.session.scope()?.value === `portfolio:${p.id}`) this.session.refreshScope();   // it was the working scope
    });
  }
}
