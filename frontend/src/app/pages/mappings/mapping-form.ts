import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { DjangoField, FormField, FormValues, formValues } from '../../shared/django-field';
import { MappingForm, MappingFormApi, listQuery } from './mappings.api';

/** Create or edit a group, category, standard code or source code (templates/settings/mappings/domain_form.html).
 *  The server sends the Django form of that level; choosing the property reloads the choices of that property.
 *  Saving goes back where the Django page goes (the list with its filters, or the code's page). */
@Component({
  selector: 'app-mapping-form',
  imports: [RouterLink, DjangoField],
  template: `
    @let d = data();
    @if (d) {
      <form class="card mx-auto max-w-4xl p-5" (submit)="save($event)">
        @if (d.from_database) {
          <div class="dm-note mb-4"><i class="fas fa-database"></i> This code comes from the PMS: its code is locked, and only the site owner can change the other PMS fields.</div>
        }
        @if (d.form.errors.length) { <div class="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-900/40 dark:bg-rose-950/30 dark:text-rose-300">
          @for (e of d.form.errors; track e) { <p>{{ e }}</p> }</div> }
        @if (message()) { <div class="dm-note mb-4"><i class="fas fa-info-circle"></i> {{ message() }}</div> }

        <div class="grid gap-4 md:grid-cols-2">
          @for (f of main(); track f.name) {
            <div [class.md:col-span-2]="f.wide || (f.name === 'property' && hasOrigin())">
              <app-django-field [field]="f" [value]="values()[f.name]" (changed)="set(f, $event)" />
            </div>
          }
        </div>

        <div class="mt-4 grid gap-4 md:grid-cols-3">
          @for (f of statusInputs(); track f.name) {
            <div><app-django-field [field]="f" [value]="values()[f.name]" (changed)="set(f, $event)" /></div>
          }
        </div>

        <div class="mt-4 flex flex-col gap-4 border-t border-slate-200 pt-4 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800">
          <div class="flex flex-wrap items-center gap-6">
            @for (f of statusChecks(); track f.name) { <app-django-field [field]="f" [value]="values()[f.name]" (changed)="set(f, $event)" /> }
          </div>
          <div class="flex flex-wrap items-center justify-end gap-3">
            @if (d.can_delete) {
              @if (confirming()) {
                <span class="text-sm text-rose-600">Delete {{ d.domain.label.toLowerCase() }} {{ d.level === 'mapping' ? 'standard code' : d.level }}?</span>
                <button type="button" class="btn btn-danger" [disabled]="busy()" (click)="remove()">Yes, delete</button>
                <button type="button" class="btn btn-ghost" (click)="confirming.set(false)">No</button>
              } @else { <button type="button" class="btn btn-danger mr-3" (click)="confirming.set(true)">Delete</button> }
            }
            @if (d.back) { <a [routerLink]="path(d.back)" [queryParams]="params(d.back)" class="btn btn-secondary">Cancel</a> }
            <button type="submit" class="btn btn-primary" [disabled]="busy()"><i class="fas fa-check text-xs"></i> Save</button>
          </div>
        </div>
      </form>
    }`,
})
export class MappingFormPage {
  private api = inject(MappingFormApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  readonly domain = input<string>('');
  readonly level = input<string>('');
  readonly id = input<string>();
  readonly q = input<string>(); readonly property = input<string>(); readonly is_active = input<string>();
  readonly review_required = input<string>(); readonly unmapped = input<string>();

  readonly data = signal<MappingForm | null>(null);
  readonly values = signal<FormValues>({});
  readonly busy = signal(false);
  readonly confirming = signal(false);
  readonly message = signal('');
  private query: Record<string, string> = {};

  readonly fields = computed(() => this.data()?.form.fields ?? []);
  readonly main = computed(() => this.fields().filter(f => !f.status));
  readonly statusInputs = computed(() => this.fields().filter(f => f.status && f.kind !== 'checkbox'));
  readonly statusChecks = computed(() => this.fields().filter(f => f.status && f.kind === 'checkbox'));
  readonly hasOrigin = computed(() => this.fields().some(f => f.name === 'origin'));

  constructor() {
    effect(() => {
      const domain = this.domain(), level = this.level(), id = this.id() ? Number(this.id()) : null;
      const query = listQuery({ q: this.q(), property: this.property(), is_active: this.is_active(),
                                review_required: this.review_required(), unmapped: this.unmapped() });
      untracked(() => {
        this.query = query;
        this.api.form(domain, level, id, query).subscribe(d => this.show(d));
      });
    });
  }

  private show(d: MappingForm, keep?: FormValues) {
    const values = formValues(d.form);
    if (keep) {   // the property changed: keep what was typed, and a choice only if the new property offers it
      for (const f of d.form.fields) {
        const old = keep[f.name];
        if (old === undefined || f.name === 'property') continue;
        if (f.kind === 'select' && !(f.choices ?? []).some(c => c.value === old)) continue;
        values[f.name] = old;
      }
    }
    this.data.set(d);
    this.values.set(values);
    this.heading.set(d.title, `${d.domain.label} mappings`);
  }

  set(f: FormField, value: string | boolean | string[]) {
    this.values.update(v => ({ ...v, [f.name]: value }));
    const d = this.data();
    if (f.name === 'property' && d && !d.id) {
      const keep = this.values();
      this.api.form(d.domain.key, d.level, null, { ...this.query, property: String(value) }).subscribe(n => this.show(n, keep));
    }
  }

  path(url: string) { return url.split('?')[0]; }
  params(url: string) { return Object.fromEntries(new URLSearchParams(url.split('?')[1] ?? '')); }

  private go(next: string | null) {
    if (next?.startsWith('/') && !next.startsWith('/settings/')) this.router.navigateByUrl(next);
    else if (next) location.href = next;
  }

  save(e: Event) {
    e.preventDefault();
    const d = this.data()!;
    this.busy.set(true);
    this.api.save(d.domain.key, d.level, d.id, this.values(), this.query).subscribe({
      next: r => { this.busy.set(false); this.go(r.next); },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.error?.form) { const keep = this.values(); this.data.set(err.error); this.values.set(keep); }
        else this.message.set(err.error?.detail ?? 'Not saved.');
      },
    });
  }

  remove() {
    const d = this.data()!;
    this.busy.set(true);
    this.api.remove(d.domain.key, d.level, d.id!, this.query).subscribe({
      next: r => { this.busy.set(false); this.go(r.next); },
      error: (err: HttpErrorResponse) => { this.busy.set(false); this.confirming.set(false); this.message.set(err.error?.message ?? err.error?.detail ?? 'Not deleted.'); },
    });
  }
}
