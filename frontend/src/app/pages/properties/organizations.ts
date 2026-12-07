import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Link } from '../../core/models';
import { GoLink } from '../../shared/go-link';
import { PropertiesApi } from './properties.api';
import { OrgItem } from './properties.models';

/** Organizations (templates/properties/organization_list.html). */
@Component({
  selector: 'app-organizations',
  imports: [RouterLink, GoLink],
  template: `
    <div class="card">
      <div class="toolbar">
        <a routerLink="/properties" class="btn btn-ghost btn-sm"><i class="fas fa-arrow-left text-xs"></i> Property profiles</a>
        <span class="toolbar-meta">{{ items().length }} organization{{ items().length === 1 ? '' : 's' }}</span>
        @if (canAdd()) { <div class="toolbar-actions"><a [appGo]="newUrl()" class="btn btn-primary btn-sm"><i class="fas fa-plus text-xs"></i> New organization</a></div> }
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Organization</th><th>Code</th><th class="text-right">Properties</th><th class="text-right">Clusters</th><th class="col-actions"></th></tr></thead>
          <tbody>
            @for (o of items(); track o.id) {
              <tr [class.opacity-50]="!o.is_active">
                <td class="font-medium"><a class="link" [routerLink]="['/organizations', o.id]">{{ o.name }}</a>@if (!o.is_active) { <span class="badge badge-warning ml-1">Inactive</span> }</td>
                <td><code class="text-xs">{{ o.code }}</code></td>
                <td class="text-right">{{ o.properties }}</td><td class="text-right">{{ o.clusters }}</td>
                <td class="col-actions">@if (o.can_edit) { <a class="btn btn-ghost btn-sm btn-icon" title="Edit" [appGo]="o.edit"><i class="fas fa-pen text-xs"></i></a> }</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </div>`,
})
export class OrganizationsPage {
  private api = inject(PropertiesApi);
  readonly items = signal<OrgItem[]>([]);
  readonly canAdd = signal(false);
  readonly newUrl = signal<Link | null>(null);
  constructor() { this.api.organizations().subscribe(r => { this.items.set(r.items); this.canAdd.set(r.can_add); this.newUrl.set(r.new); }); }
}
