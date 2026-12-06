import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { PropertiesApi } from './properties.api';
import { PortfolioFormData } from './properties.models';

/** New or edit a portfolio (templates/properties/portfolio_form.html): name, description, shared, and a property
 *  picker with search and a cluster filter. The server's PortfolioForm checks it (one organization, unique name). */
@Component({
  selector: 'app-portfolio-form',
  imports: [RouterLink],
  template: `
    @let d = data();
    @if (d) {
      <form class="card p-5 space-y-4" (submit)="save($event)">
        @if (errors()['__all__']) { <div class="dm-note">{{ errors()['__all__'].join(' ') }}</div> }
        <div class="grid gap-4 md:grid-cols-2">
          <label class="fx-label">Name<input class="field mt-1 w-full" maxlength="120" required [value]="name()" (input)="name.set($any($event.target).value)">
            @for (e of errors()['name'] ?? []; track e) { <span class="help-error">{{ e }}</span> }</label>
          <label class="fx-label">Description<input class="field mt-1 w-full" maxlength="255" [value]="description()" (input)="description.set($any($event.target).value)"></label>
        </div>
        <label class="help-inline-check"><input type="checkbox" [checked]="shared()" (change)="shared.set($any($event.target).checked)"> Share with everyone in the organization</label>
        <div>
          <div class="flex flex-wrap items-center gap-2">
            <p class="font-semibold">Properties <span class="text-xs font-normal text-slate-500">({{ selected().size }} selected)</span></p>
            <input type="search" class="field ml-auto w-64" placeholder="Find a property" (input)="search.set($any($event.target).value.toLowerCase())">
            <select class="field w-64" (change)="cluster.set(+$any($event.target).value || 0)">
              <option value="0">All clusters</option>
              @for (c of d.clusters; track c.id) { <option [value]="c.id">{{ c.name }} · {{ c.organization }}</option> }
            </select>
            <button type="button" class="btn btn-ghost btn-sm" (click)="selectShown(true)">Select shown</button>
            <button type="button" class="btn btn-ghost btn-sm" (click)="selectShown(false)">Clear shown</button>
          </div>
          @for (e of errors()['properties'] ?? []; track e) { <p class="help-error">{{ e }}</p> }
          <div class="mt-2 max-h-[50vh] overflow-y-auto rounded-xl border border-slate-200 p-2 dark:border-slate-700">
            @for (p of shown(); track p.id) {
              <label class="flex items-center gap-2 rounded-lg px-2 py-1 text-sm hover:bg-slate-50 dark:hover:bg-slate-800">
                <input type="checkbox" class="h-4 w-4" [checked]="selected().has(p.id)" (change)="toggle(p.id, $any($event.target).checked)">
                <span class="flex-1 truncate">{{ p.name }}</span><code class="text-xs text-slate-500">{{ p.resort }}</code><span class="text-xs text-slate-400">{{ p.organization }}</span>
              </label>
            } @empty { <p class="p-2 text-sm text-slate-500">No property matches.</p> }
          </div>
        </div>
        <div class="flex items-center justify-between">
          <a routerLink="/portfolios" class="btn btn-ghost btn-sm">Cancel</a>
          <button class="btn btn-primary" type="submit" [disabled]="busy()"><i class="fas fa-check"></i> Save portfolio</button>
        </div>
      </form>
    }`,
})
export class PortfolioFormPage {
  private api = inject(PropertiesApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  readonly id = input<string>();
  readonly data = signal<PortfolioFormData | null>(null);
  readonly name = signal('');
  readonly description = signal('');
  readonly shared = signal(false);
  readonly selected = signal(new Set<number>());
  readonly search = signal('');
  readonly cluster = signal(0);
  readonly errors = signal<Record<string, string[]>>({});
  readonly busy = signal(false);
  readonly shown = computed(() => (this.data()?.properties ?? []).filter(p =>
    (!this.cluster() || p.cluster_id === this.cluster()) && (!this.search() || `${p.name} ${p.resort}`.toLowerCase().includes(this.search()))));

  constructor() {
    effect(() => {
      const id = this.id() && this.id() !== 'new' ? Number(this.id()) : undefined;
      untracked(() => this.api.portfolioForm(id).subscribe(d => {
        this.data.set(d);
        const p = d.portfolio;
        this.name.set(p?.name ?? ''); this.description.set(p?.description ?? ''); this.shared.set(!!p?.is_shared);
        this.selected.set(new Set(p?.properties ?? []));
        this.heading.set(p ? p.name : 'New portfolio', 'Group properties so you can review and map settings for several properties at once.');
      }));
    });
  }

  toggle(id: number, on: boolean) { this.selected.update(s => { const n = new Set(s); on ? n.add(id) : n.delete(id); return n; }); }
  selectShown(on: boolean) { this.selected.update(s => { const n = new Set(s); for (const p of this.shown()) on ? n.add(p.id) : n.delete(p.id); return n; }); }

  save(e: Event) {
    e.preventDefault();
    this.busy.set(true);
    const id = this.data()?.portfolio?.id ?? null;
    this.api.savePortfolio(id, { name: this.name(), description: this.description(), is_shared: this.shared(), properties: [...this.selected()] }).subscribe({
      next: () => this.router.navigate(['/portfolios']),
      error: (err: HttpErrorResponse) => { this.busy.set(false); this.errors.set(err.error?.errors ?? { __all__: ['Not saved.'] }); },
    });
  }
}
