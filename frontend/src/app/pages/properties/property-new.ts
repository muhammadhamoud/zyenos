import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { GoLink } from '../../shared/go-link';
import { DjangoField, FormField, FormValues, formValues } from '../../shared/django-field';
import { NewProperty, PropertyAdminApi, openTarget } from './admin.api';
import { Snackbar } from '../../shared/snackbar';

/** A new property (templates/properties/property_form.html), site owner only. Step 1: choose a PMS resort not set up
 *  yet (or create one by hand, or load the Excel template). Step 2: the details (PMS fields locked) and where its
 *  mappings come from. Saving opens the property page at step 3 (attributes). */
@Component({
  selector: 'app-property-new',
  imports: [RouterLink, GoLink, DjangoField],
  template: `
    @let d = data();
    <div class="mx-auto max-w-5xl">
      @if (refused()) { <div class="dm-note"><i class="fas fa-lock"></i> {{ refused() }}</div> }
      @if (d) {
        <ol class="property-steps">
          <li [class]="d.step === 1 ? 'current' : 'done'">@if (d.step === 1) { <span>1</span> } @else { <i class="fas fa-check"></i> } {{ d.manual ? 'By hand' : 'PMS resort' }}</li>
          <li [class.current]="d.step === 2"><span>2</span> Details</li>
          <li><span>3</span> Attributes</li>
        </ol>

        @if (d.step === 1) {
          <div class="card"><div class="card-body">
            <h2 class="font-semibold">Choose the PMS resort</h2>
            <p class="mt-1 text-sm text-slate-500">Resorts the ROI loader has received (<code>config.property_def</code>) that are not set up in the portal yet.</p>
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
          </div></div>
          @if (d.can_create_manually) {
            <div class="card mt-4"><div class="card-body flex flex-wrap items-center justify-between gap-3">
              <div class="min-w-0"><h2 class="font-semibold">Or create it by hand</h2>
                <p class="mt-1 text-sm text-slate-500">For a property the PMS does not send yet (e.g. before opening). You type every detail, including the resort code its files will use. Site owner only.</p></div>
              <a class="btn btn-secondary btn-sm whitespace-nowrap" [routerLink]="[]" [queryParams]="{ manual: 1 }"><i class="fas fa-pen text-xs"></i> Create by hand</a>
            </div></div>
            <div class="card mt-4"><div class="card-body flex flex-wrap items-center justify-between gap-3">
              <div class="min-w-0"><h2 class="font-semibold">Or load from the Excel setup template</h2>
                <p class="mt-1 text-sm text-slate-500">One locked workbook for one or many properties: details, attributes, standards and code mappings for every domain. Generate it, fill it in, load it back to create or update them at once. Site owner only.</p></div>
              <a class="btn btn-secondary btn-sm whitespace-nowrap" [appGo]="d.setup"><i class="fas fa-file-excel text-xs"></i> Load from Excel</a>
            </div></div>
            <div class="card mt-4"><div class="card-body flex flex-wrap items-center justify-between gap-3">
              <div class="min-w-0"><h2 class="font-semibold">Or import a property list from Excel</h2>
                <p class="mt-1 text-sm text-slate-500">One row per property, with the organization's own attribute columns: download the organization's template, fill in one or many properties, load it back to create or update them. Site owner only.</p></div>
              <a class="btn btn-secondary btn-sm whitespace-nowrap" [appGo]="d.import"><i class="fas fa-file-import text-xs"></i> Import properties</a>
            </div></div>
          }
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
                      <span><span class="block text-sm font-medium">{{ m.label }}</span><span class="block text-xs text-slate-500">{{ m.hint }}</span></span>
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
              <a routerLink="/properties/new" class="btn btn-secondary">Back</a>
              <button type="submit" class="btn btn-primary" [disabled]="busy()">Save and continue <i class="fas fa-arrow-right text-xs"></i></button>
            </div>
          </form>
        }
      }
    </div>`,
})
export class PropertyNewPage {
  private api = inject(PropertyAdminApi);
  private router = inject(Router);
  readonly resort = input<string>(); readonly manual = input<string>();
  readonly organization = input<string>(); readonly cluster = input<string>();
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
      next: r => { this.busy.set(false); openTarget(this.router, r.next, r.message); },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.error?.form) { const v = this.values(); this.data.set(err.error); this.values.set(v); }
        else this.snack.error(err.error?.message || err.error?.detail || 'Not saved.');
      },
    });
  }
}
