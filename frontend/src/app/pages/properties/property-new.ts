import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { GoLink } from '../../shared/go-link';
import { DjangoField, FormField, FormValues, formValues } from '../../shared/django-field';
import { NewProperty, PropertyAdminApi, openTarget } from './admin.api';
import { Snackbar } from '../../shared/snackbar';
import { OrgSetup } from './org-setup';

/** A new property (templates/properties/property_form.html), site owner only. Two tabs: *One property* (step 1:
 *  choose a PMS resort not set up yet, or create one by hand) and *Several properties from Excel* (?add=excel: the
 *  property list import and the full setup workbook). Step 2: the details (PMS fields locked) and where its
 *  mappings come from. Saving opens the property page at step 3 (attributes). A third tab, *New organization*
 *  (?add=organization, org-setup.ts), is the first-time setup: the organization, its clusters, then its properties;
 *  a property opened from there (&from=org) comes back to it after saving. */
@Component({
  selector: 'app-property-new',
  imports: [RouterLink, GoLink, DjangoField, OrgSetup],
  template: `
    @let d = data();
    <div class="mx-auto max-w-5xl">
      @if (refused()) { <div class="dm-note"><i class="fas fa-lock"></i> {{ refused() }}</div> }
      @if (d) {
        @if (d.step === 1 && d.can_create_manually) {
          <nav class="dm-tabs mb-5" aria-label="How to add properties">
            <a [routerLink]="[]" [queryParams]="{ add: null, org: null, step: null }" queryParamsHandling="merge" [class.is-on]="!excel() && !orgSetup()"><i class="fas fa-hotel text-xs"></i> One property</a>
            <a [routerLink]="[]" [queryParams]="{ add: 'excel', org: null, step: null }" queryParamsHandling="merge" [class.is-on]="excel()"><i class="fas fa-file-excel text-xs"></i> Several properties from Excel</a>
            <a [routerLink]="[]" [queryParams]="{ add: 'organization', org: null, step: null }" [class.is-on]="orgSetup()" title="First time: create the organization, its clusters, then its properties"><i class="fas fa-building text-xs"></i> New organization</a>
          </nav>
        }

        @if (d.step === 1 && orgSetup()) {
          <app-org-setup [orgId]="org()" [step]="setupStep()" [resorts]="d.resorts ?? []" [importLink]="d.import ?? null" />
        } @else if (d.step === 1 && excel()) {
          <div class="grid gap-4 md:grid-cols-2">
            <div class="card flex flex-col">
              <div class="card-body flex-1">
                <div class="flex items-start gap-3">
                  <span class="dm-menu-icon"><i class="fas fa-file-import"></i></span>
                  <div class="min-w-0"><h2 class="font-semibold">Property list</h2>
                    <p class="mt-1 text-sm text-slate-500">One row per property. The quickest way to add or update one or many properties.</p></div>
                </div>
                <ul class="mt-4 space-y-1.5 text-sm">
                  <li><i class="fas fa-check mr-1.5 text-xs text-emerald-600"></i> A template per organization, with that organization's own attribute columns</li>
                  <li><i class="fas fa-check mr-1.5 text-xs text-emerald-600"></i> Comes pre-filled with its properties, so the same file updates them</li>
                  <li><i class="fas fa-check mr-1.5 text-xs text-emerald-600"></i> New properties get their PMS details, codes and standard mappings</li>
                  <li><i class="fas fa-check mr-1.5 text-xs text-emerald-600"></i> .xlsx, or a .csv with the same headers</li>
                </ul>
              </div>
              <div class="flex justify-end border-t border-slate-100 px-4 py-3 dark:border-slate-800">
                <a class="btn btn-primary btn-sm" [appGo]="d.import"><i class="fas fa-file-import text-xs"></i> Import properties</a>
              </div>
            </div>
            <div class="card flex flex-col">
              <div class="card-body flex-1">
                <div class="flex items-start gap-3">
                  <span class="dm-menu-icon"><i class="fas fa-table"></i></span>
                  <div class="min-w-0"><h2 class="font-semibold">Full setup workbook</h2>
                    <p class="mt-1 text-sm text-slate-500">One locked workbook with everything a property needs, for when the mappings come with it.</p></div>
                </div>
                <ul class="mt-4 space-y-1.5 text-sm">
                  <li><i class="fas fa-check mr-1.5 text-xs text-emerald-600"></i> Details and attributes of existing and new properties</li>
                  <li><i class="fas fa-check mr-1.5 text-xs text-emerald-600"></i> Groups, categories and standard codes for every mapping type</li>
                  <li><i class="fas fa-check mr-1.5 text-xs text-emerald-600"></i> Source codes mapped onto the standard codes</li>
                  <li><i class="fas fa-check mr-1.5 text-xs text-emerald-600"></i> A sheet per mapping type, with a guide on the first sheet</li>
                </ul>
              </div>
              <div class="flex justify-end border-t border-slate-100 px-4 py-3 dark:border-slate-800">
                <a class="btn btn-primary btn-sm" [appGo]="d.setup"><i class="fas fa-file-excel text-xs"></i> Load from Excel</a>
              </div>
            </div>
          </div>
          <p class="mt-3 text-xs text-slate-500">Both check the whole file first and save nothing when something is wrong. Site owner only.</p>
        } @else {
        <ol class="property-steps">
          <li [class]="d.step === 1 ? 'current' : 'done'">@if (d.step === 1) { <span>1</span> } @else { <i class="fas fa-check"></i> } {{ d.manual ? 'By hand' : 'PMS resort' }}</li>
          <li [class.current]="d.step === 2"><span>2</span> Details</li>
          <li><span>3</span> Attributes</li>
        </ol>

        @if (d.step === 1) {
          <div class="card"><div class="card-body">
            <h2 class="font-semibold">Choose the PMS resort</h2>
            <p class="mt-1 text-sm text-slate-500">Resorts the ROI loader has received (<code>config.property_def</code>) that are not set up in the portal yet. The property's details and codes come from the PMS.</p>
            @if (d.resorts?.length) {
              <div class="opera-resort-list mt-4">
                @for (r of d.resorts; track r.resort) {
                  <div class="opera-resort">
                    <div class="min-w-0">
                      <p class="truncate font-medium" [title]="r.name">{{ r.name || r.resort }}</p>
                      <p class="text-xs text-slate-500"><code>{{ r.resort }}</code>{{ r.chain_code ? ' · chain ' + r.chain_code : '' }}{{ r.city ? ' · ' + r.city : '' }}{{ r.country_code ? ' · ' + r.country_code : '' }}{{ r.currency_code ? ' · ' + r.currency_code : '' }}</p>
                    </div>
                    <a class="btn btn-primary btn-sm whitespace-nowrap" [routerLink]="[]" [queryParams]="{ resort: r.resort }">Set up <i class="fas fa-arrow-right text-xs"></i></a>
                  </div>
                }
              </div>
            } @else {
              <p class="mt-4 rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                <i class="fas fa-circle-check text-emerald-600"></i> Every resort in the PMS is already set up. A new resort appears here once the loader has loaded its first daily file.</p>
            }
          </div>
          @if (d.can_create_manually) {
            <div class="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
              <p class="min-w-0 text-sm text-slate-500"><span class="font-medium text-slate-700 dark:text-slate-200">Not in the PMS yet?</span> For example before opening: type every detail yourself, including the resort code its files will use.</p>
              <a class="btn btn-primary btn-sm whitespace-nowrap" [routerLink]="[]" [queryParams]="{ manual: 1 }"><i class="fas fa-pen text-xs"></i> Create by hand</a>
            </div>
          }
          </div>
        } @else {
          <form class="card" (submit)="save($event)">
            <div class="card-body">
              @if (d.manual) {
                <h2 class="font-semibold">New property, by hand</h2>
                <p class="mt-1 text-sm text-slate-500">Nothing comes from the PMS: enter the resort code, country, currency and time zone yourself. Pick or create the organization and cluster, then save to fill in attributes.</p>
              } @else {
                <h2 class="font-semibold">{{ d.opera?.name || d.opera?.resort }} <code class="text-sm font-normal">{{ d.opera?.resort }}</code></h2>
                <p class="mt-1 text-sm text-slate-500"><i class="fas fa-lock text-[11px]"></i> fields come from the PMS and are changed in the PMS. Pick or create the organization and cluster, then save to fill in attributes.</p>
              }
              @if (d.form?.errors?.length) { <p class="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{{ d.form!.errors.join(' ') }}</p> }
              <div class="mapping-form cols-3 mt-4">
                @for (f of detailFields(); track f.name) {
                  <div>
                    @if (f.name === 'organization' && d.can_add_organization) { <a class="add-link float-right" [appGo]="d.links!.organization"><i class="fas fa-plus text-[10px]"></i> Add organization</a> }
                    @if (f.name === 'cluster' && d.can_add_cluster) { <a class="add-link float-right" [appGo]="d.links!.cluster"><i class="fas fa-plus text-[10px]"></i> Add cluster</a> }
                    <app-django-field [field]="f" [value]="values()[f.name]" (changed)="set(f, $event)" />
                  </div>
                }
              </div>
            </div>
            @if (d.mapping_sources?.length && field('mapping_source')) {
              <div class="card-body border-t border-slate-100 dark:border-slate-800">
                <h2 class="font-semibold">Mappings</h2>
                <p class="mt-1 text-sm text-slate-500">Groups, categories and standard codes for segments, room types, packages and the other domains. Existing mappings are never overwritten; you can change everything later in Settings &gt; Mappings.</p>
                <div class="pl-map-sources mt-3">
                  @for (m of d.mapping_sources; track m.key) {
                    <label class="pl-map-source" [class.is-on]="values()['mapping_source'] === m.key">
                      <input type="radio" name="mapping_source" [value]="m.key" [checked]="values()['mapping_source'] === m.key" (change)="set(field('mapping_source')!, m.key)">
                      <span><span class="block text-sm font-medium">{{ m.label }}</span><span class="block text-xs text-slate-500">{{ m.hint }}</span>
                        @if (m.key === 'peers' && d.org_standards?.[values()['organization'] + '']; as st) {
                          <span class="mt-1.5 block text-xs"><span class="text-slate-500">Uses:</span> <b class="font-semibold">{{ st.label }}</b>
                            @if (st.edit) { · <a class="link" [appGo]="st.edit" (click)="$event.stopPropagation()">change</a> }</span>
                        }</span>
                    </label>
                  }
                </div>
                @for (e of field('mapping_source')?.errors; track e) { <p class="mt-1 text-xs text-rose-600">{{ e }}</p> }
                @if (values()['mapping_source'] === 'property' && field('mapping_from'); as f) {
                  <div class="mt-4 max-w-xl"><app-django-field [field]="f" [value]="values()[f.name]" (changed)="set(f, $event)" /></div>
                }
                @if (values()['mapping_source'] !== 'none' && field('mapping_domains'); as f) {
                  <div class="mt-4"><app-django-field [field]="f" [value]="values()[f.name]" (changed)="set(f, $event)" /></div>
                }
              </div>
            }
            <div class="flex justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
              @if (fromSetup()) {
                <a routerLink="/properties/new" [queryParams]="setupBack()" class="btn btn-secondary">Back</a>
              } @else { <a routerLink="/properties/new" class="btn btn-secondary">Back</a> }
              <button type="submit" class="btn btn-primary" [disabled]="busy()">Save and continue <i class="fas fa-arrow-right text-xs"></i></button>
            </div>
          </form>
        }
        }
      }
    </div>`,
})
export class PropertyNewPage {
  private api = inject(PropertyAdminApi);
  private router = inject(Router);
  readonly resort = input<string>(); readonly manual = input<string>();
  readonly organization = input<string>(); readonly cluster = input<string>();
  readonly add = input<string>();
  readonly excel = computed(() => this.add() === 'excel');
  /** *New organization*: the first-time setup (org-setup.ts), with &org= and &step= of its own. */
  readonly orgSetup = computed(() => this.add() === 'organization' && !this.resort() && !this.manual());
  readonly org = input<string>(); readonly step = input<string>();
  readonly setupStep = computed(() => this.step());
  /** &from=org: the property form was opened from that setup; saving and Back return to its Properties step. */
  readonly from = input<string>();
  readonly fromSetup = computed(() => this.from() === 'org' && !!this.organization());
  readonly setupBack = computed(() => ({ add: 'organization', org: this.organization(), step: 'properties' }));
  readonly data = signal<NewProperty | null>(null);
  readonly values = signal<FormValues>({});
  readonly busy = signal(false);
  private snack = inject(Snackbar);
  readonly refused = signal('');
  private query = computed(() => {
    const q: Record<string, string> = {};
    for (const [k, v] of Object.entries({ resort: this.resort(), manual: this.manual(), organization: this.organization(), cluster: this.cluster() })) if (v) q[k] = v;
    return q;
  });
  readonly detailFields = computed(() => { const d = this.data(); return (d?.form?.fields ?? []).filter(f => !(d?.mapping_fields ?? []).includes(f.name)); });

  constructor() {
    effect(() => {
      const query = this.query();
      untracked(() => this.api.newProperty(query).subscribe({
        next: d => { this.refused.set(''); this.data.set(d); this.values.set(d.form ? formValues(d.form) : {}); },
        error: (e: HttpErrorResponse) => this.refused.set(e.error?.message || e.error?.detail || 'Only the site owner adds properties.'),
      }));
    });
  }

  field(name: string) { return this.data()?.form?.fields.find(f => f.name === name); }
  set(f: FormField, v: string | boolean | string[]) { this.values.update(x => ({ ...x, [f.name]: v })); }

  save(e: Event) {
    e.preventDefault();
    this.busy.set(true);
    const q = this.query(), keep: Record<string, string> = {};
    for (const k of ['resort', 'manual']) if (q[k]) keep[k] = q[k];
    this.api.createProperty(this.values(), keep).subscribe({
      next: r => {
        this.busy.set(false);
        if (this.fromSetup()) {
          // back to the setup for the next property, in the organization the property was saved in
          const org = String(this.values()['organization'] || this.organization());
          this.snack.success(r.message);
          this.router.navigate(['/properties/new'], { queryParams: { ...this.setupBack(), org } });
        } else openTarget(this.router, r.next, r.message);
      },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.error?.form) { const v = this.values(); this.data.set(err.error); this.values.set(v); }
        else this.snack.error(err.error?.message || err.error?.detail || 'Not saved.');
      },
    });
  }
}
