import { Component, computed, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { DjangoField, DjangoForm, FormField, FormValues, formValues } from '../../shared/django-field';
import { MappingFormApi } from './mappings.api';

const STRUCTURE = ['copy_groups', 'copy_categories', 'copy_mappings', 'copy_details'];

/** Copy settings between properties (templates/settings/mappings/bulk_copy_form.html): from one property to another,
 *  for the chosen mapping types and levels, skipping or updating rows that exist. One transaction
 *  (BulkMappingCopyView.run); the result shows on the overview. */
@Component({
  selector: 'app-mapping-copy',
  imports: [RouterLink, DjangoField],
  template: `
    @if (form(); as f) {
      <form class="card mx-auto max-w-5xl p-5" (submit)="save($event)">
        <p class="mb-6 text-sm text-slate-500 dark:text-slate-400">Copy mapping setup from one property to another across one or multiple settings models.</p>
        @if (f.errors.length || message()) {
          <div class="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-900/40 dark:bg-rose-950/30 dark:text-rose-300">
            @for (e of f.errors; track e) { <p>{{ e }}</p> } @if (message()) { <p>{{ message() }}</p> }
          </div>
        }
        <div class="grid gap-4 lg:grid-cols-2">
          <div class="rounded-xl border border-slate-200 bg-slate-50/50 p-4 dark:border-slate-700 dark:bg-slate-950/20">
            <h2 class="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Properties</h2>
            <div class="mt-4 space-y-5">
              @for (x of pick(['source_property', 'target_property', 'mode']); track x.name) { <app-django-field [field]="x" [value]="values()[x.name]" (changed)="set(x, $event)" /> }
            </div>
          </div>
          <div class="rounded-xl border border-slate-200 bg-slate-50/50 p-4 dark:border-slate-700 dark:bg-slate-950/20">
            <h2 class="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">What to copy</h2>
            <div class="mt-4 flex flex-wrap gap-5">
              @for (x of pick(structure); track x.name) { <div><app-django-field [field]="x" [value]="values()[x.name]" (changed)="set(x, $event)" /></div> }
            </div>
            <p class="mt-2 text-xs text-slate-500">Details (source codes) need Mappings too.</p>
          </div>
        </div>
        <div class="mt-4">
          @for (x of pick(['domain_keys']); track x.name) {
            <div class="mb-2 flex gap-2">
              <button type="button" class="btn btn-ghost btn-sm" (click)="set(x, allKeys())">Select all</button>
              <button type="button" class="btn btn-ghost btn-sm" (click)="set(x, [])">Clear</button>
            </div>
            <app-django-field [field]="x" [value]="values()[x.name]" (changed)="set(x, $event)" />
          }
        </div>
        <div class="mt-6 flex items-center justify-end gap-3 border-t border-slate-200 pt-4 dark:border-slate-800">
          <a routerLink="/mappings" class="btn btn-secondary">Cancel</a>
          <button type="submit" class="btn btn-primary" [disabled]="busy()"><i class="fas fa-copy text-xs"></i> Copy settings</button>
        </div>
      </form>
    }`,
})
export class MappingCopyPage {
  private api = inject(MappingFormApi);
  private router = inject(Router);
  readonly structure = STRUCTURE;
  readonly form = signal<DjangoForm | null>(null);
  readonly values = signal<FormValues>({});
  readonly busy = signal(false);
  readonly message = signal('');
  readonly allKeys = computed(() => (this.form()?.fields.find(f => f.name === 'domain_keys')?.choices ?? []).map(c => c.value));

  constructor() { this.api.copyForm().subscribe(d => { this.form.set(d.form); this.values.set(formValues(d.form)); }); }

  pick(names: string[]) { return (this.form()?.fields ?? []).filter(f => names.includes(f.name)); }
  set(f: FormField, v: string | boolean | string[]) { this.values.update(x => ({ ...x, [f.name]: v })); }

  save(e: Event) {
    e.preventDefault();
    this.busy.set(true);
    this.message.set('');
    this.api.copy(this.values()).subscribe({
      next: r => { this.busy.set(false); this.router.navigateByUrl(r.next ?? '/mappings', { state: { notice: r.message } }); },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.error?.form) { const keep = this.values(); this.form.set(err.error.form); this.values.set(keep); }
        else this.message.set(err.error?.detail ?? 'Not copied.');
      },
    });
  }
}
