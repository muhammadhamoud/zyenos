import { Component, effect, inject, signal, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { GoLink } from '../../shared/go-link';
import { MappingsApi, MappingsAudit } from './mappings.api';

const compactFmt = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });

/** Mapping audit (templates/settings/mappings/audit.html): share of each property's codes mapped, per mapping type.
 *  A cell opens that property's unmapped codes. */
@Component({
  selector: 'app-mappings-audit',
  imports: [RouterLink, GoLink],
  template: `
    @let d = data();
    <div class="space-y-4">
      <div class="card">
        <div class="toolbar">
          <span class="text-sm font-medium">{{ d?.scope?.label }}</span>
          <span class="badge">{{ d?.rows?.length ?? 0 }} propert{{ d?.rows?.length === 1 ? 'y' : 'ies' }}</span>
          <span class="toolbar-meta">{{ compact(d?.total_unmapped) }} of {{ compact(d?.total_codes) }} codes unmapped</span>
          <div class="toolbar-actions">
            <span class="toolbar-meta hidden md:inline">
              <span class="badge badge-success">100%</span> <span class="badge badge-warning">80–99%</span> <span class="badge badge-danger">below 80%</span>
              &nbsp;Click a cell for its unmapped codes.
            </span>
            <a routerLink="/mappings" class="btn btn-secondary"><i class="fas fa-arrow-left text-xs"></i><span class="hidden sm:inline">Mappings</span></a>
          </div>
        </div>
      </div>
      <div class="card table-wrap">
        <table class="data-table">
          <thead><tr><th>Property</th><th class="text-center">Overall</th>@for (m of d?.domains ?? []; track m.key) { <th class="text-center">{{ m.label }}</th> }</tr></thead>
          <tbody>
            @for (r of d?.rows ?? []; track r.id) {
              <tr>
                <td class="col-nowrap"><span class="font-medium">{{ r.name }}</span><span class="cell-sub">{{ r.resort || 'no resort code' }}</span></td>
                <td class="text-center">
                  @if (r.pct !== null) { <span class="badge" [class]="tone(r.pct)" [title]="r.unmapped + ' of ' + r.total + ' unmapped'">{{ r.pct }}%</span> }
                  @else { <span class="text-xs text-slate-400">—</span> }
                </td>
                @for (c of r.cells; track $index) {
                  <td class="text-center">
                    @if (c) { <a [appGo]="c" class="badge hover:underline" [class]="tone(c.pct)" [title]="c.unmapped + ' of ' + c.total + ' unmapped'">{{ c.pct }}%</a> }
                    @else { <span class="text-xs text-slate-400" title="No codes">—</span> }
                  </td>
                }
              </tr>
            } @empty {
              @if (d) { <tr><td [attr.colspan]="d.domains.length + 2" class="py-8 text-center text-slate-500">No property in the working scope.</td></tr> }
            }
          </tbody>
        </table>
      </div>
    </div>`,
})
export class MappingsAuditPage {
  private api = inject(MappingsApi);
  private session = inject(SessionStore);
  readonly data = signal<MappingsAudit | null>(null);

  constructor() {
    effect(() => { this.session.scopeVersion(); untracked(() => this.api.audit().subscribe(d => this.data.set(d))); });
  }

  compact(n: number | null | undefined) { return compactFmt.format(n ?? 0); }
  tone(pct: number) { return pct === 100 ? 'badge-success' : pct >= 80 ? 'badge-warning' : 'badge-danger'; }
}
