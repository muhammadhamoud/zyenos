import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { GoLink } from '../../shared/go-link';
import { DjangoField, FormField, FormValues, formValues } from '../../shared/django-field';
import { PropertyAdminApi, PropertyPage, openTarget } from './admin.api';

/** One property (templates/properties/profile_form.html): details, attribute values and report subscriptions, saved
 *  together; a pen opens a value. PMS values (lock) never change here. Owners and Admins edit and add an attribute;
 *  the site owner also changes the organization, code, resort, rooms, active flag and the reports. */
@Component({
  selector: 'app-property-page',
  imports: [GoLink, DjangoField],
  template: `
    @let d = data();
    @if (d) {
    <div class="profile-page">
      <div class="profile-main">
        @if (d.step === '3') {
          <ol class="property-steps">
            <li class="done"><i class="fas fa-check"></i> PMS resort</li>
            <li class="done"><i class="fas fa-check"></i> Details</li>
            <li class="current"><span>3</span> Attributes</li>
          </ol>
        }
        @if (notice()) { <div class="dm-note"><i class="fas fa-info-circle"></i> {{ notice() }}</div> }

        <form class="space-y-4" (submit)="save($event)">
          <div class="card p-5">
            <h1 class="text-lg font-semibold">{{ d.property.name }}</h1>
            <p class="mt-1 text-xs text-slate-500"><i class="fas fa-building"></i> {{ d.property.organization }}@if (d.property.cluster) { · <i class="fas fa-layer-group"></i> {{ d.property.cluster }} } · resort <code>{{ d.property.resort }}</code></p>
            <p class="mt-1 text-sm text-slate-500">
              @if (d.can_edit) { Click a value to change it. <i class="fas fa-lock text-[11px]"></i> values come from the PMS and are changed in the PMS{{ d.site_owner_locked ? ', or are set by the site owner (organization, code, resort, rooms, active)' : '' }}. }
              @else { You can view this property; only an Owner or Admin can change it. }
            </p>
            @if (!d.property.is_active) {
              <p class="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200">
                <i class="fas fa-power-off text-xs"></i> This property is deactivated: nobody else sees it. Set <em>Active</em> to Yes and save to reactivate it.</p>
            }
            @if (d.details.form.errors.length) { <p class="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{{ d.details.form.errors.join(' ') }}</p> }

            <h2 class="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-500">Details</h2>
            <div class="mapping-form cols-3 mt-2">
              @for (r of d.details.rows; track r.name) {
                <div>
                  <span class="mb-1 flex items-center justify-between gap-2 text-sm font-medium"><span>{{ r.label }}</span>
                    @if (d.can_edit && r.add === 'organization') { <a class="add-link" [appGo]="d.links.organization"><i class="fas fa-plus text-[10px]"></i> Add organization</a> }
                    @if (d.can_edit && r.add === 'cluster') { <a class="add-link" [appGo]="d.links.cluster"><i class="fas fa-plus text-[10px]"></i> Add cluster</a> }
                  </span>
                  @if (isOpen(r.name) && d.can_edit && !r.locked) {
                    <div class="space-y-2">
                      @for (f of fieldsOf(r.fields); track f.name) {
                        <app-django-field [field]="f.kind === 'checkbox' ? f : bare(f)" [value]="details()[f.name]" (changed)="setDetail(f, $event)" />
                      }
                    </div>
                  } @else {
                    <button type="button" class="pen-value group" [class.is-locked]="r.locked" [class.is-readonly]="!d.can_edit" [disabled]="!d.can_edit || r.locked" (click)="open(r.name)">
                      @if (show(r)) { <span class="truncate text-slate-900 dark:text-slate-100" [title]="show(r)">{{ show(r) }}</span> } @else { <span class="text-slate-400">—</span> }
                      @if (r.locked) { <i class="fas fa-lock text-[11px] text-slate-400" title="From the PMS or set by the site owner"></i> }
                      @else if (d.can_edit) { <i class="fas fa-pen text-[11px] text-slate-400 group-hover:text-blue-600"></i> }
                    </button>
                    @for (f of fieldsOf(r.fields); track f.name) { @for (e of f.errors; track e) { <p class="mt-1 text-xs text-rose-600">{{ e }}</p> } }
                  }
                </div>
              }
            </div>
          </div>

          <div class="card p-5">
            <h2 class="text-sm font-semibold uppercase tracking-wide text-slate-500">Attributes</h2>
            <p class="mt-1 text-xs text-slate-500">Columns defined for {{ d.property.organization }}. Leave one empty to use the PMS value (when it has one).</p>
            <div class="mapping-form cols-3 mt-3">
              @for (r of d.attributes.rows; track r.name) {
                @let f = attrField(r.name);
                @if (f) {
                  <div>
                    @if (isOpen(r.name) && d.can_edit) {
                      <app-django-field [field]="f" [value]="attrs()[f.name]" (changed)="setAttr(f, $event)" />
                    } @else {
                      <span class="mb-1 block text-sm font-medium">{{ f.label }}</span>
                      <button type="button" class="pen-value group" [class.is-readonly]="!d.can_edit" [disabled]="!d.can_edit" (click)="open(r.name)">
                        @if (attrShow(r.name, r.display)) { <span class="truncate text-slate-900 dark:text-slate-100">{{ attrShow(r.name, r.display) }}</span> }
                        @else if (r.opera) { <span class="truncate text-slate-400" [title]="'From the PMS (' + r.opera_column + ')'">{{ r.opera }} <span class="text-xs">· PMS</span></span> }
                        @else { <span class="text-slate-400">—</span> }
                        @if (d.can_edit) { <i class="fas fa-pen text-[11px] text-slate-400 group-hover:text-blue-600"></i> }
                      </button>
                      @for (e of f.errors; track e) { <p class="mt-1 text-xs text-rose-600">{{ e }}</p> }
                    }
                  </div>
                }
              } @empty { <p class="span-all text-sm text-slate-500">{{ d.property.organization }} has no attributes yet.{{ d.can_edit ? ' Add the first one below.' : '' }}</p> }
            </div>
          </div>

          <div class="card p-5">
            <h2 class="text-sm font-semibold uppercase tracking-wide text-slate-500">Reports</h2>
            <p class="mt-1 text-xs text-slate-500">Report groups this property subscribes to. Everyone with access to {{ d.property.name }} can open them (within each report's roles).{{ d.reports ? '' : ' Changed by the site team.' }}</p>
            @if (d.reports) {
              @for (f of d.reports.fields; track f.name) { <div class="mt-3"><app-django-field [field]="bare(f)" [value]="reports()[f.name]" (changed)="setReport(f, $event)" /></div> }
            } @else if (d.subscriptions.length) {
              <div class="mt-3 flex flex-wrap gap-2">
                @for (s of d.subscriptions; track s.name) {
                  <span class="badge" [class]="s.current ? 'badge-info' : 'badge-warning'" [title]="(s.starts_on ? 'From ' + s.starts_on + ' ' : '') + (s.ends_on ? 'until ' + s.ends_on : '')">
                    <i class="fas fa-chart-line text-[10px]"></i> {{ s.name }} · {{ s.reports }}{{ s.current ? '' : ' (not current)' }}</span>
                }
              </div>
            } @else { <p class="mt-3 text-sm text-slate-500">No reports yet.</p> }
          </div>

          @if (d.can_edit) {
            <div class="flex items-center justify-end gap-3">
              <a [appGo]="d.links.list" class="btn btn-secondary">Cancel</a>
              <button type="submit" class="btn btn-primary" [disabled]="busy()">Save</button>
            </div>
          }
        </form>

        @if (d.can_edit && d.attribute_form; as af) {
          <form class="rounded-xl border border-dashed border-slate-300 bg-white p-4 shadow-soft dark:border-slate-700 dark:bg-slate-900" (submit)="addAttribute($event)">
            <p class="text-sm font-semibold"><i class="fas fa-plus-circle mr-1 text-slate-400"></i> Add an attribute</p>
            <p class="mt-0.5 text-xs text-slate-500">A new column for every property of {{ d.property.organization }}. Manage all of them under <a class="link" [appGo]="d.links.attributes">Attributes</a>.</p>
            <div class="add-attribute-row">
              @for (f of af.fields; track f.name) {
                @if (f.name !== 'choices_text' || newAttr()['data_type'] === 'choice') {
                  <div [class]="f.name === 'data_type' ? 'type' : 'grow'"><app-django-field [field]="f" [value]="newAttr()[f.name]" (changed)="setNew(f, $event)" /></div>
                }
              }
              <button type="submit" class="btn btn-secondary whitespace-nowrap" [disabled]="busy()"><i class="fas fa-plus text-xs"></i> Add</button>
            </div>
          </form>
        }
      </div>

      <aside class="card p-4">
        <h2 class="font-semibold"><i class="fas fa-lock mr-1 text-xs text-slate-400"></i> PMS property_def</h2>
        <p class="mt-1 text-xs text-slate-500">Read-only, from the ROI loader (<code>config.property_def</code>). Changed in the PMS only.</p>
        @if (d.opera.length) {
          <dl class="mt-4 space-y-2 text-sm">@for (o of d.opera; track o[0]) { <div><dt class="text-xs text-slate-500">{{ o[0] }}</dt><dd class="break-words">{{ o[1] }}</dd></div> }</dl>
        } @else { <p class="mt-4 text-sm text-slate-500">No PMS data for resort <code>{{ d.property.resort }}</code>.</p> }
      </aside>
    </div>
    }`,
})
export class PropertyPagePage {
  private api = inject(PropertyAdminApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  readonly id = input<string>('');
  readonly step = input<string>(); readonly next = input<string>(); readonly edit = input<string>();
  readonly organization = input<string>(); readonly cluster = input<string>();

  readonly data = signal<PropertyPage | null>(null);
  readonly details = signal<FormValues>({});
  readonly attrs = signal<FormValues>({});
  readonly reports = signal<FormValues>({});
  readonly newAttr = signal<FormValues>({});
  readonly opened = signal(new Set<string>());
  readonly busy = signal(false);
  readonly notice = signal<string>(history.state?.notice ?? '');
  private query = computed(() => {
    const q: Record<string, string> = {};
    for (const [k, v] of Object.entries({ step: this.step(), next: this.next(), edit: this.edit(), organization: this.organization(), cluster: this.cluster() }))
      if (v) q[k] = v;
    return q;
  });

  constructor() {
    effect(() => {
      const id = Number(this.id()), query = this.query();
      untracked(() => this.load(id, query));
    });
  }

  private load(id: number, query: Record<string, string>) {
    this.api.page(id, query).subscribe(d => this.apply(d, true));
  }

  private apply(d: PropertyPage, fresh: boolean) {
    this.data.set(d);
    if (fresh) {
      this.details.set(formValues(d.details.form));
      this.attrs.set(formValues(d.attributes.form));
      this.reports.set(d.reports ? formValues(d.reports) : {});
      this.newAttr.set(d.attribute_form ? formValues(d.attribute_form) : {});
      const open = new Set<string>();
      if (d.open) open.add(d.open);
      // a picked organization / cluster (back from "Add …") or a field with an error starts open
      for (const r of d.details.rows) if (this.fieldsOf(r.fields).some(f => f.errors.length) || (r.name in this.query() && r.fields.length)) open.add(r.name);
      this.opened.set(open);
    } else {
      const open = new Set(this.opened());
      for (const r of d.details.rows) if (this.fieldsOf(r.fields).some(f => f.errors.length)) open.add(r.name);
      for (const f of d.attributes.form.fields) if (f.errors.length) open.add(f.name);
      this.opened.set(open);
    }
    this.heading.set(d.property.name, `${d.property.organization} · resort ${d.property.resort}`);
  }

  isOpen(name: string) { return this.opened().has(name); }
  open(name: string) { this.opened.update(s => new Set(s).add(name)); }
  fieldsOf(names: string[]) { return (this.data()?.details.form.fields ?? []).filter(f => names.includes(f.name)); }
  attrField(name: string) { return this.data()?.attributes.form.fields.find(f => f.name === name); }
  /** The field without its label (the pen row already shows it). */
  bare(f: FormField): FormField { return { ...f, label: '' }; }

  private label(f: FormField | undefined, v: unknown): string {
    if (!f) return '';
    if (f.kind === 'checkbox') return v ? 'Yes' : 'No';
    if (f.choices) return f.choices.find(c => c.value === v)?.label ?? '';
    return v ? String(v) : '';
  }
  show(r: { fields: string[]; display: string }) {
    const f = this.fieldsOf(r.fields)[0];
    return f && this.isOpen(r.fields[0]) ? this.label(f, this.details()[f.name]) : r.display;
  }
  attrShow(name: string, display: string) { return this.isOpen(name) ? this.label(this.attrField(name), this.attrs()[name]) : display; }

  setDetail(f: FormField, v: string | boolean | string[]) { this.details.update(x => ({ ...x, [f.name]: v })); }
  setAttr(f: FormField, v: string | boolean | string[]) { this.attrs.update(x => ({ ...x, [f.name]: v })); }
  setReport(f: FormField, v: string | boolean | string[]) { this.reports.update(x => ({ ...x, [f.name]: v })); }
  setNew(f: FormField, v: string | boolean | string[]) { this.newAttr.update(x => ({ ...x, [f.name]: v })); }

  save(e: Event) {
    e.preventDefault();
    const d = this.data()!;
    this.busy.set(true);
    const body = { details: this.details(), attributes: this.attrs(), ...(d.reports ? { reports: this.reports() } : {}) };
    this.api.savePage(d.property.id, body, this.query()).subscribe({
      next: r => { this.busy.set(false); openTarget(this.router, r.next, r.message); },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.error?.details) this.apply(err.error, false);
        else this.notice.set(err.error?.detail ?? 'Not saved.');
      },
    });
  }

  addAttribute(e: Event) {
    e.preventDefault();
    const d = this.data()!;
    this.busy.set(true);
    this.api.addAttribute(d.property.id, this.newAttr()).subscribe({
      next: r => {
        this.busy.set(false);
        this.notice.set(r.message);
        this.router.navigate([], { queryParams: { edit: r.edit.replace('attr_', '') || null }, queryParamsHandling: 'merge' });
      },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.error?.attribute_form) this.data.update(x => x && { ...x, attribute_form: err.error.attribute_form });
        else this.notice.set(err.error?.detail ?? 'Not added.');
      },
    });
  }
}
