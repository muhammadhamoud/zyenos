import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { PageHeading } from '../../core/page-heading';
import { GoLink } from '../../shared/go-link';
import { PropertiesApi } from './properties.api';
import { OrgDetail } from './properties.models';

/** One organization (templates/properties/organization_detail.html): details, clusters, properties, people. */
@Component({
  selector: 'app-organization',
  imports: [GoLink],
  template: `
    @if (notice) { <div class="dm-note mb-4"><i class="fas fa-info-circle"></i> {{ notice }}</div> }
    @if (missing()) { <div class="dm-note"><i class="fas fa-info-circle"></i> This organization isn't available to you.</div> }
    @if (data(); as d) {
      @let o = d.organization;
      <div class="profile-page">
        <div class="profile-main">
          <div class="card"><div class="card-body">
            <div class="flex items-start justify-between gap-3">
              <div>
                <h1 class="text-lg font-semibold">{{ o.name }} <code class="text-sm font-normal text-slate-500">{{ o.code }}</code>@if (!o.is_active) { <span class="badge badge-warning">Inactive</span> }</h1>
                @if (o['legal_name']) { <p class="text-sm text-slate-500">{{ o['legal_name'] }}</p> }
              </div>
              @if (d.can_edit) { <a class="btn btn-secondary btn-sm" [appGo]="d.links['edit']"><i class="fas fa-pen text-xs"></i> Edit</a> }
            </div>
            <dl class="org-facts">
              <div><dt>Owner</dt><dd>{{ o['owner_name'] || '—' }}</dd></div>
              <div><dt>Signatory</dt><dd>{{ o['signatory_name'] || '—' }}@if (o['signatory_title']) { · {{ o['signatory_title'] }} }
                @if (o['signatory_email']) { <br><a class="link" [href]="'mailto:' + o['signatory_email']">{{ o['signatory_email'] }}</a> }
                @if (o['signatory_phone']) { <br>{{ o['signatory_phone'] }} }</dd></div>
              <div><dt>Business type</dt><dd>{{ o['business_type'] || '—' }}</dd></div>
              <div><dt>Trade licence / registration</dt><dd>{{ o['registration_number'] || '—' }}</dd></div>
              <div><dt>TRN</dt><dd>{{ o['tax_number'] || '—' }}</dd></div>
              <div><dt>Contact</dt><dd>@if (o['contact_email']) { <a class="link" [href]="'mailto:' + o['contact_email']">{{ o['contact_email'] }}</a> } @else { — }@if (o['contact_phone']) { <br>{{ o['contact_phone'] }} }</dd></div>
              <div><dt>Location</dt><dd>{{ [o['headquarters_city'], o['headquarters_country']].filter(x => !!x).join(', ') || '—' }}</dd></div>
              <div class="span-2"><dt>Address</dt><dd class="whitespace-pre-line">{{ o['address'] || '—' }}</dd></div>
            </dl>
            @if (o['description']) { <p class="mt-3 text-sm text-slate-600 dark:text-slate-300">{{ o['description'] }}</p> }
          </div></div>
          <div class="card">
            <div class="card-header"><h2 class="section-title">Clusters</h2>@if (d.can_edit) { <a class="btn btn-secondary btn-sm" [appGo]="d.links['cluster_new']"><i class="fas fa-plus text-xs"></i> Add cluster</a> }</div>
            <div class="table-wrap"><table class="data-table">
              <thead><tr><th>ID</th><th>Cluster</th><th>Properties</th><th class="col-actions"></th></tr></thead>
              <tbody>
                @for (c of d.clusters; track c.id) {
                  <tr [class.opacity-50]="!c.is_active"><td><code class="text-xs">{{ c.code }}</code></td>
                    <td class="font-medium">{{ c.name }}@if (c.description) { <div class="text-xs font-normal text-slate-500">{{ c.description }}</div> }</td>
                    <td>{{ c.properties }}</td>
                    <td class="col-actions">@if (d.can_edit) { <a class="btn btn-ghost btn-sm btn-icon" title="Edit" [appGo]="c.edit"><i class="fas fa-pen text-xs"></i></a> }</td></tr>
                } @empty { <tr><td colspan="4" class="py-6 text-center text-slate-500">No cluster yet.</td></tr> }
              </tbody>
            </table></div>
          </div>
          <div class="card">
            <div class="card-header"><h2 class="section-title">Properties</h2><span class="text-xs text-slate-500">{{ d.properties.length }}</span></div>
            <div class="table-wrap"><table class="data-table">
              <thead><tr><th>Property</th><th>Resort</th><th>Cluster</th><th class="col-actions"></th></tr></thead>
              <tbody>
                @for (p of d.properties; track p.id) {
                  <tr [class.opacity-50]="!p.is_active"><td class="font-medium">{{ p.name }}</td><td><code class="text-xs">{{ p.resort }}</code></td><td>{{ p.cluster || '—' }}</td>
                    <td class="col-actions"><a class="btn btn-ghost btn-sm btn-icon" title="Open" [appGo]="p.open"><i class="fas fa-arrow-right text-xs"></i></a></td></tr>
                } @empty { <tr><td colspan="4" class="py-6 text-center text-slate-500">No property yet.</td></tr> }
              </tbody>
            </table></div>
          </div>
        </div>
        <aside class="card self-start"><div class="card-body">
          <h2 class="font-semibold">People</h2>
          <p class="mt-1 text-xs text-slate-500">Users given the whole organization. Owners and Admins manage it: details, clusters, properties and users.</p>
          <ul class="mt-3 space-y-2 text-sm">
            @for (u of d.people; track u.email) {
              <li class="flex items-center justify-between gap-2"><span class="min-w-0 truncate" [title]="u.email">@if (u.manages) { <i class="fas fa-shield-alt text-[11px] text-blue-600"></i> }{{ u.name }}</span><span class="text-xs text-slate-500">{{ u.role }}</span></li>
            } @empty { <li class="text-slate-500">Nobody has the whole organization yet.</li> }
          </ul>
          @if (d.can_add_users) { <a class="btn btn-secondary btn-sm mt-4" [appGo]="d.links['user_new']"><i class="fas fa-user-plus text-xs"></i> Add a user</a> }
        </div></aside>
      </div>
    }`,
})
export class OrganizationPage {
  private api = inject(PropertiesApi);
  private heading = inject(PageHeading);
  readonly id = input.required<string>();
  readonly data = signal<OrgDetail | null>(null);
  readonly missing = signal(false);
  readonly notice: string = history.state?.notice ?? '';   // from the organization or cluster form
  constructor() {
    effect(() => { const id = Number(this.id()); untracked(() => this.api.organization(id).subscribe({
      next: d => { this.data.set(d); this.heading.set(d.organization.name, 'Organization'); },
      error: (e: HttpErrorResponse) => this.missing.set(e.status === 404),
    })); });
  }
}
