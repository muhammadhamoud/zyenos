import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { GoLink } from '../../shared/go-link';
import { DjangoField, FormField, FormValues, formValues } from '../../shared/django-field';
import { EntityForm, PropertyAdminApi, Resort } from './admin.api';
import { PropertiesApi } from './properties.api';
import { OrgDetail } from './properties.models';
import { Snackbar } from '../../shared/snackbar';
import { Link } from '../../core/models';

export type OrgSetupStep = 'organization' | 'clusters' | 'properties';

/** *New organization* on the New property page (?add=organization): a first-time setup in three steps, kept in the
 *  URL (&org=<id>&step=clusters|properties) so it can be left and resumed.
 *  1. the organization (the same form and checks as Add organization),
 *  2. its clusters, as many as needed (Add cluster with the organization fixed), or none,
 *  3. its properties: a PMS resort or by hand through the usual property form, with the organization and the chosen
 *     cluster filled in; saving comes back here (&from=org), so several can be added in a row. Or from Excel.
 *  The server side is the existing entity and property APIs: nothing new to allow or refuse. */
@Component({
  selector: 'app-org-setup',
  imports: [RouterLink, GoLink, DjangoField],
  template: `
    @let o = org();
    <ol class="property-steps">
      <li [class]="cls('organization')">@if (done('organization')) { <i class="fas fa-check"></i> } @else { <span>1</span> } Organization</li>
      <li [class]="cls('clusters')">@if (done('clusters')) { <i class="fas fa-check"></i> } @else { <span>2</span> } Clusters</li>
      <li [class]="cls('properties')"><span>3</span> Properties</li>
    </ol>

    @if (refused()) { <div class="dm-note"><i class="fas fa-lock"></i> {{ refused() }}</div> }

    @if (current() === 'organization') {
      @if (o) {
        <div class="card"><div class="card-body flex flex-wrap items-center justify-between gap-3">
          <div class="min-w-0">
            <h2 class="font-semibold">{{ o.organization.name }} <code class="text-sm font-normal text-slate-500">{{ o.organization.code }}</code></h2>
            <p class="mt-1 text-sm text-slate-500">The organization is created. Change its details on its page, or go on with its clusters.</p>
          </div>
          <div class="flex gap-2">
            @if (o.can_edit) { <a class="btn btn-secondary btn-sm" [appGo]="o.links['edit']"><i class="fas fa-pen text-xs"></i> Edit</a> }
            <a class="btn btn-primary btn-sm" [routerLink]="[]" [queryParams]="{ step: 'clusters' }" queryParamsHandling="merge">Next: clusters <i class="fas fa-arrow-right text-xs"></i></a>
          </div>
        </div></div>
      } @else if (orgForm(); as f) {
        <form class="card" (submit)="saveOrganization($event)">
          <div class="card-body">
            <h2 class="font-semibold">The organization</h2>
            <p class="mt-1 text-sm text-slate-500">The company the properties belong to: its ID, names, owner, signatory and contacts. Its clusters and properties come next.</p>
            @if (f.form.errors.length) { <p class="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{{ f.form.errors.join(' ') }}</p> }
            <div class="mt-4 grid gap-4 md:grid-cols-2">
              @for (x of f.form.fields; track x.name) {
                <div [class.md:col-span-2]="x.wide || x.kind === 'multi'"><app-django-field [field]="x" [value]="orgValues()[x.name]" (changed)="setOrg(x, $event)" /></div>
              }
            </div>
          </div>
          <div class="flex justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
            <button type="submit" class="btn btn-primary" [disabled]="busy()">Create and continue <i class="fas fa-arrow-right text-xs"></i></button>
          </div>
        </form>
      }
    }

    @if (current() === 'clusters' && o) {
      <div class="card">
        <div class="card-body">
          <h2 class="font-semibold">Clusters of {{ o.organization.name }}</h2>
          <p class="mt-1 text-sm text-slate-500">Groups of properties inside the organization, e.g. by brand, city or owner. Add as many as you need, or none: a property can also be without a cluster.</p>
          @if (o.clusters.length) {
            <div class="table-wrap mt-4"><table class="data-table">
              <thead><tr><th>ID</th><th>Cluster</th><th>Properties</th></tr></thead>
              <tbody>
                @for (c of o.clusters; track c.id) {
                  <tr><td><code class="text-xs">{{ c.code }}</code></td><td class="font-medium">{{ c.name }}@if (c.description) { <div class="text-xs font-normal text-slate-500">{{ c.description }}</div> }</td><td>{{ c.properties }}</td></tr>
                }
              </tbody>
            </table></div>
          }
        </div>
        @if (clusterForm(); as f) {
          <form class="card-body border-t border-slate-100 dark:border-slate-800" (submit)="saveCluster($event)">
            <h3 class="text-sm font-semibold">{{ o.clusters.length ? 'Add another cluster' : 'Add a cluster' }}</h3>
            @if (f.form.errors.length) { <p class="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{{ f.form.errors.join(' ') }}</p> }
            <div class="mt-3 grid gap-4 md:grid-cols-2">
              @for (x of clusterFields(); track x.name) {
                <div [class.md:col-span-2]="x.wide || x.kind === 'multi'"><app-django-field [field]="x" [value]="clusterValues()[x.name]" (changed)="setCluster(x, $event)" /></div>
              }
            </div>
            <div class="mt-4 flex justify-end">
              <button type="submit" class="btn btn-secondary btn-sm" [disabled]="busy()"><i class="fas fa-plus text-xs"></i> Add cluster</button>
            </div>
          </form>
        }
        <div class="flex justify-between gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
          <a class="btn btn-secondary" [routerLink]="[]" [queryParams]="{ step: 'organization' }" queryParamsHandling="merge">Back</a>
          <a class="btn btn-primary" [routerLink]="[]" [queryParams]="{ step: 'properties' }" queryParamsHandling="merge">
            {{ o.clusters.length ? 'Next: properties' : 'Skip, no clusters' }} <i class="fas fa-arrow-right text-xs"></i></a>
        </div>
      </div>
    }

    @if (current() === 'properties' && o) {
      <div class="card">
        <div class="card-body">
          <h2 class="font-semibold">Properties of {{ o.organization.name }}</h2>
          <p class="mt-1 text-sm text-slate-500">Each one opens the property form with {{ o.organization.name }}@if (clusterName()) { and the cluster {{ clusterName() }} } already chosen. After saving you come back here for the next one; attributes can be filled in later on each property's page.</p>
          @if (o.clusters.length) {
            <div class="mt-4 flex flex-wrap items-center gap-2 text-sm">
              <span class="text-slate-500">Cluster for the next property:</span>
              <nav class="db-seg db-seg-sm" aria-label="Cluster">
                <button type="button" [class.is-active]="!clusterId()" (click)="clusterId.set('')">None</button>
                @for (c of o.clusters; track c.id) { <button type="button" [class.is-active]="clusterId() === '' + c.id" (click)="clusterId.set('' + c.id)">{{ c.name }}</button> }
              </nav>
            </div>
          }
          @if (o.properties.length) {
            <div class="table-wrap mt-4"><table class="data-table">
              <thead><tr><th>Property</th><th>Resort</th><th>Cluster</th><th class="col-actions"></th></tr></thead>
              <tbody>
                @for (p of o.properties; track p.id) {
                  <tr><td class="font-medium">{{ p.name }}</td><td><code class="text-xs">{{ p.resort }}</code></td><td>{{ p.cluster || '—' }}</td>
                    <td class="col-actions"><a class="link text-sm" [appGo]="p.open">Attributes <i class="fas fa-chevron-right text-[10px]"></i></a></td></tr>
                }
              </tbody>
            </table></div>
          }
        </div>
        <div class="card-body border-t border-slate-100 dark:border-slate-800">
          <h3 class="text-sm font-semibold">From a PMS resort</h3>
          @if (resorts().length) {
            <div class="opera-resort-list mt-3">
              @for (r of resorts(); track r.resort) {
                <div class="opera-resort">
                  <div class="min-w-0">
                    <p class="truncate font-medium" [title]="r.name">{{ r.name || r.resort }}</p>
                    <p class="text-xs text-slate-500"><code>{{ r.resort }}</code>{{ r.chain_code ? ' · chain ' + r.chain_code : '' }}{{ r.city ? ' · ' + r.city : '' }}{{ r.country_code ? ' · ' + r.country_code : '' }}{{ r.currency_code ? ' · ' + r.currency_code : '' }}</p>
                  </div>
                  <a class="btn btn-primary btn-sm whitespace-nowrap" routerLink="/properties/new" [queryParams]="propertyQuery({ resort: r.resort })">Set up <i class="fas fa-arrow-right text-xs"></i></a>
                </div>
              }
            </div>
          } @else {
            <p class="mt-2 rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              <i class="fas fa-circle-check text-emerald-600"></i> Every resort in the PMS is already set up. Create the property by hand, or wait for the loader's first daily file of the new resort.</p>
          }
        </div>
        <div class="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
          <div class="flex flex-wrap gap-2">
            <a class="btn btn-secondary btn-sm" routerLink="/properties/new" [queryParams]="propertyQuery({ manual: '1' })"><i class="fas fa-pen text-xs"></i> Create by hand</a>
            @if (importLink(); as l) { <a class="btn btn-secondary btn-sm" [appGo]="l"><i class="fas fa-file-excel text-xs"></i> Several from Excel</a> }
          </div>
          <div class="flex gap-2">
            <a class="btn btn-secondary" [routerLink]="[]" [queryParams]="{ step: 'clusters' }" queryParamsHandling="merge">Back</a>
            <a class="btn btn-primary" [routerLink]="['/organizations', o.organization.id]">Finish <i class="fas fa-check text-xs"></i></a>
          </div>
        </div>
      </div>
    }`,
})
export class OrgSetup {
  private admin = inject(PropertyAdminApi);
  private props = inject(PropertiesApi);
  private router = inject(Router);
  private snack = inject(Snackbar);
  readonly orgId = input<string>();
  readonly step = input<string>();

  readonly org = signal<OrgDetail | null>(null);
  readonly orgForm = signal<EntityForm | null>(null);
  readonly orgValues = signal<FormValues>({});
  readonly clusterForm = signal<EntityForm | null>(null);
  readonly clusterValues = signal<FormValues>({});
  /** The PMS resorts not set up yet and the Excel import, from the New property page's own answer. */
  readonly resorts = input<Resort[]>([]);
  readonly importLink = input<Link | null>(null);
  readonly clusterId = signal('');
  readonly busy = signal(false);
  readonly refused = signal('');

  /** Without an organization only step 1 makes sense. */
  readonly current = computed<OrgSetupStep>(() => {
    const s = this.step();
    return !this.orgId() ? 'organization' : s === 'clusters' || s === 'properties' ? s : 'organization';
  });
  /** The organization is fixed by the setup: its field is not shown. */
  readonly clusterFields = computed(() => (this.clusterForm()?.form.fields ?? []).filter(f => f.name !== 'organization'));
  readonly clusterName = computed(() => this.org()?.clusters.find(c => '' + c.id === this.clusterId())?.name ?? '');
  private readonly order: OrgSetupStep[] = ['organization', 'clusters', 'properties'];

  constructor() {
    effect(() => {
      const id = this.orgId(), step = this.current();
      untracked(() => {
        this.refused.set('');
        if (id) this.loadOrg(+id); else this.org.set(null);
        if (!id && !this.orgForm()) this.admin.form('organization', null, {}).subscribe({
          next: f => { this.orgForm.set(f); this.orgValues.set(formValues(f.form)); },
          error: (e: HttpErrorResponse) => this.refused.set(e.error?.detail ?? 'Only the site team adds organizations.'),
        });
        if (id && step === 'clusters') this.newClusterForm(id);
      });
    });
  }

  cls(s: OrgSetupStep) { return s === this.current() ? 'current' : this.done(s) ? 'done' : ''; }
  done(s: OrgSetupStep) { return this.order.indexOf(s) < this.order.indexOf(this.current()); }
  setOrg(f: FormField, v: string | boolean | string[]) { this.orgValues.update(x => ({ ...x, [f.name]: v })); }
  setCluster(f: FormField, v: string | boolean | string[]) { this.clusterValues.update(x => ({ ...x, [f.name]: v })); }

  /** The property form's query: this organization, the chosen cluster, and the way back here. */
  propertyQuery(extra: Record<string, string>) {
    const q: Record<string, string> = { ...extra, organization: this.orgId()!, from: 'org' };
    if (this.clusterId()) q['cluster'] = this.clusterId();
    return q;
  }

  private loadOrg(id: number) {
    this.props.organization(id).subscribe({
      next: o => this.org.set(o),
      error: () => this.refused.set("This organization isn't available to you."),
    });
  }

  private newClusterForm(id: string) {
    this.admin.form('cluster', null, { organization: id }).subscribe({
      next: f => { this.clusterForm.set(f); this.clusterValues.set({ ...formValues(f.form), organization: id }); },
      error: (e: HttpErrorResponse) => this.refused.set(e.error?.detail ?? 'You may not add clusters to this organization.'),
    });
  }

  saveOrganization(e: Event) {
    e.preventDefault();
    this.busy.set(true);
    this.admin.save('organization', null, this.orgValues(), {}).subscribe({
      next: r => {
        this.busy.set(false);
        this.snack.show(r.message || 'Organization created.', 'success');
        this.router.navigate([], { queryParams: { org: r.id, step: 'clusters' }, queryParamsHandling: 'merge' });
      },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.error?.form) { const keep = this.orgValues(); this.orgForm.set(err.error); this.orgValues.set(keep); }
        else this.snack.error(err.error?.detail ?? 'Not saved.');
      },
    });
  }

  saveCluster(e: Event) {
    e.preventDefault();
    const id = this.orgId()!;
    this.busy.set(true);
    this.admin.save('cluster', null, { ...this.clusterValues(), organization: id }, { organization: id }).subscribe({
      next: r => {
        this.busy.set(false);
        this.snack.show(r.message || 'Cluster added.', 'success');
        this.loadOrg(+id);
        this.newClusterForm(id);
      },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.error?.form) { const keep = this.clusterValues(); this.clusterForm.set(err.error); this.clusterValues.set(keep); }
        else this.snack.error(err.error?.detail ?? 'Not saved.');
      },
    });
  }
}
