import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { DjangoField, FormField, FormValues, formValues } from '../../shared/django-field';
import { EntityForm, EntityKind, PropertyAdminApi, openTarget } from './admin.api';

/** Add or edit a property attribute, an organization or a cluster (templates/properties/attribute_form.html and
 *  entity_form.html with components/form_card.html). The server sends the Django form and saves with the Django view.
 *  `?next=` (from "Add organization" / "Add cluster" on the property form) goes back there with the new one chosen. */
@Component({
  selector: 'app-entity-form',
  imports: [RouterLink, DjangoField],
  template: `
    @let d = data();
    @if (refused()) { <div class="dm-note"><i class="fas fa-lock"></i> {{ refused() }}</div> }
    @if (d) {
      <form class="card mx-auto max-w-4xl" (submit)="save($event)">
        <div class="card-body grid gap-4 md:grid-cols-2">
          @if (d.form.errors.length) { <div class="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 md:col-span-2 dark:bg-rose-500/10 dark:text-rose-300">{{ d.form.errors.join(' ') }}</div> }
          @if (message()) { <div class="dm-note md:col-span-2"><i class="fas fa-info-circle"></i> {{ message() }}</div> }
          @for (f of d.form.fields; track f.name) {
            <div [class.md:col-span-2]="f.wide || f.kind === 'multi'"><app-django-field [field]="f" [value]="values()[f.name]" (changed)="set(f, $event)" /></div>
          }
        </div>
        <div class="flex items-center justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
          @if (d.can_delete) {
            @if (confirming()) {
              <span class="mr-auto text-sm text-rose-600">Delete it and every value set for it on the property profiles?
                <button type="button" class="btn btn-danger btn-sm ml-2" [disabled]="busy()" (click)="remove()">Delete</button>
                <button type="button" class="btn btn-ghost btn-sm" (click)="confirming.set(false)">No</button></span>
            } @else { <button type="button" class="btn btn-danger mr-auto" (click)="confirming.set(true)"><i class="fas fa-trash text-xs"></i> Delete</button> }
          }
          @if (d.cancel) { <a [routerLink]="path(d.cancel)" [queryParams]="params(d.cancel)" class="btn btn-secondary">Cancel</a> }
          <button type="submit" class="btn btn-primary" [disabled]="busy()">Save</button>
        </div>
      </form>
    }`,
})
export class EntityFormPage {
  private api = inject(PropertyAdminApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  readonly kind = input<EntityKind>('attribute');      // from the route's data
  readonly id = input<string>();
  readonly next = input<string>(); readonly organization = input<string>(); readonly cluster = input<string>();
  readonly data = signal<EntityForm | null>(null);
  readonly values = signal<FormValues>({});
  readonly busy = signal(false);
  readonly confirming = signal(false);
  readonly message = signal('');
  readonly refused = signal('');
  private query = computed(() => {
    const q: Record<string, string> = {};
    for (const [k, v] of Object.entries({ next: this.next(), organization: this.organization(), cluster: this.cluster() })) if (v) q[k] = v;
    return q;
  });

  constructor() {
    effect(() => {
      const kind = this.kind(), id = this.id() && this.id() !== 'new' ? Number(this.id()) : null, query = this.query();
      untracked(() => this.api.form(kind, id, query).subscribe({
        next: d => { this.data.set(d); this.values.set(formValues(d.form)); this.heading.set(d.title, d.subtitle); },
        error: (e: HttpErrorResponse) => this.refused.set(e.error?.detail ?? 'This form is not available to you.'),
      }));
    });
  }

  set(f: FormField, v: string | boolean | string[]) { this.values.update(x => ({ ...x, [f.name]: v })); }
  path(url: string) { return url.split('?')[0]; }
  params(url: string) { return Object.fromEntries(new URLSearchParams(url.split('?')[1] ?? '')); }

  save(e: Event) {
    e.preventDefault();
    const d = this.data()!;
    this.busy.set(true);
    this.api.save(d.kind, d.id, this.values(), this.query()).subscribe({
      next: r => { this.busy.set(false); openTarget(this.router, r.next, r.message); },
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
    this.api.remove(d.kind, d.id!).subscribe({
      next: r => { this.busy.set(false); openTarget(this.router, r.next, r.message); },
      error: (err: HttpErrorResponse) => { this.busy.set(false); this.message.set(err.error?.detail ?? 'Not deleted.'); },
    });
  }
}
