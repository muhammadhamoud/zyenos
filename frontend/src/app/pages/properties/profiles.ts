import { GoLink } from '../../shared/go-link';
import { Component, effect, inject, signal, untracked } from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { SessionStore } from '../../core/session.store';
import { Pager } from '../../shared/pager';
import { ProfileCellComponent } from './profile-cell';
import { PropertiesApi } from './properties.api';
import { ProfileCell, Profiles } from './properties.models';
import { askConfirm } from '../../shared/confirm';

/** Property profiles (templates/properties/profile_list.html): every property of the scope with its attributes;
 *  filters by attribute, inline editing for Owners and Admins. */
@Component({
  selector: 'app-profiles',
  imports: [RouterLink, Pager, ProfileCellComponent, GoLink],
  templateUrl: './profiles.html',
})
export class ProfilesPage {
  private api = inject(PropertiesApi);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  readonly session = inject(SessionStore);
  /** Every query parameter (q, page, status, f_<key>) goes to the API as it is. */
  private readonly query = toSignal(this.route.queryParams, { initialValue: {} as Record<string, string> });
  readonly data = signal<Profiles | null>(null);
  readonly notice: string = history.state?.notice ?? '';   // e.g. "<property> saved." from the property page
  readonly term = signal('');
  readonly showFilters = signal(false);
  readonly loading = signal(false);

  constructor() {
    effect(() => {
      const query = this.query() as Record<string, string>;
      this.session.scopeVersion();
      untracked(() => this.load(query));
    });
  }

  private load(query: Record<string, string>) {
    this.term.set(query['q'] ?? '');
    this.loading.set(true);
    this.api.profiles(query).subscribe({
      next: d => { this.data.set(d); this.loading.set(false); if (d.filters.some(f => f.selected)) this.showFilters.set(true); },
      error: () => this.loading.set(false),
    });
  }

  private go(params: Record<string, string | null>) { this.router.navigate([], { queryParams: params, queryParamsHandling: 'merge' }); }

  search() { this.go({ q: this.term().trim() || null, page: null }); }
  applyFilters(form: HTMLFormElement) {
    const fd = new FormData(form);
    const params: Record<string, string | null> = { page: null };
    for (const f of this.data()?.filters ?? []) params['f_' + f.key] = String(fd.get('f_' + f.key) || '') || null;
    this.go(params);
  }
  clear() { this.router.navigate([], { queryParams: this.data()?.show_inactive ? { status: 'inactive' } : {} }); }
  page(n: number) { this.go({ page: n > 1 ? String(n) : null }); }
  inactive(on: boolean) { this.router.navigate([], { queryParams: on ? { status: 'inactive' } : {} }); }

  updateCell(rowId: number, index: number, cell: ProfileCell) {
    this.data.update(d => d && { ...d, rows: d.rows.map(r => r.id === rowId ? { ...r, cells: r.cells.map((c, i) => i === index ? cell : c) } : r) });
  }

  async reactivate(id: number, name: string) {
    if (!await askConfirm({ title: 'Reactivate property', message: `Reactivate ${name}? It shows again for everyone with access to it.`, ok: 'Reactivate' })) return;
    this.api.reactivate(id).subscribe(() => this.load(this.query() as Record<string, string>));
  }

  filtered(): boolean { const d = this.data(); return !!d && (d.filters.some(f => f.selected) || !!this.term()); }
  optionLabel(type: string, o: string) { return type === 'boolean' ? (o === 'true' ? 'Yes' : 'No') : o; }
}
