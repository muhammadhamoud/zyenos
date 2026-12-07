import { Component, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { DjangoField, DjangoForm, FormField, FormValues, formValues } from '../../shared/django-field';
import { MappingFormApi, StandardPreview } from './mappings.api';

/** Standard mappings (templates/settings/mappings/standard_form.html): give the working scope's properties the standard
 *  property's groups, categories and standard codes and map their codes like the others. Preview runs here (dry run);
 *  Apply queues a background job (StandardMappingView.start_apply). */
@Component({
  selector: 'app-mapping-standard',
  imports: [RouterLink, DjangoField],
  template: `
    <div class="mx-auto max-w-4xl space-y-4">
      <div class="card card-body text-sm text-slate-600 dark:text-slate-300">
        <p>For every property in your working scope (<strong>{{ scope().label }}</strong>, {{ scope().count }} propert{{ scope().count === 1 ? 'y' : 'ies' }}):</p>
        <ul class="ml-5 mt-2 list-disc space-y-1">
          <li>a mapping type with no standard codes yet gets the groups, categories and standard codes of the standard property;</li>
          <li>each unmapped source code is mapped to the standard code your other properties map the same code to (majority). These codes stay flagged <em>needs review</em> so you can confirm them;</li>
          <li>nothing is overwritten or deleted: a property's own hierarchy and existing mappings are kept.</li>
        </ul>
        <p class="mt-2 text-slate-500">Properties are also set up this way automatically when they are created, and new codes are mapped like the others on every <em>Sync codes from Database</em>.</p>
      </div>

      @if (message()) { <div class="dm-note"><i class="fas fa-info-circle"></i> {{ message() }}</div> }

      @if (form(); as f) {
        <form class="card" (submit)="$event.preventDefault(); run('preview')">
          <div class="card-body space-y-4">
            @for (e of f.errors; track e) { <p class="text-sm text-rose-600">{{ e }}</p> }
            @for (x of f.fields; track x.name) { <app-django-field [field]="x" [value]="values()[x.name]" (changed)="set(x, $event)" /> }
          </div>
          <div class="flex justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
            <a routerLink="/mappings" class="btn btn-secondary">Cancel</a>
            <button type="submit" class="btn btn-secondary" [disabled]="busy()"><i class="fas fa-eye text-xs"></i> Preview</button>
            <button type="button" class="btn btn-primary" [disabled]="busy()" (click)="run('apply')"><i class="fas fa-check text-xs"></i> Apply</button>
          </div>
        </form>
      }

      @if (busy() && !preview()) { <div class="card card-body text-sm text-slate-500"><i class="fas fa-spinner fa-spin"></i> Working out what would change…</div> }

      @if (preview(); as p) {
        <div class="card">
          <div class="card-header">
            <h2 class="section-title">Preview{{ p.template ? ' from ' + p.template : '' }}</h2>
            <span class="text-xs text-slate-500">Nothing saved yet. Click Apply to save{{ p.more ? ' (all ' + p.total + ' properties, in the background)' : '' }}.</span>
          </div>
          <div class="card-body space-y-4">
            @if (p.more) { <p class="text-sm text-slate-500">Showing the first {{ p.rows.length }} of {{ p.total }} properties; {{ p.more }} more are not previewed.</p> }
            @for (r of p.rows; track r.name) {
              <div>
                <p class="text-sm font-semibold">{{ r.name }} <span class="text-xs font-normal text-slate-400">{{ r.resort }}</span></p>
                @if (r.lines.length) {
                  <ul class="mt-1 space-y-0.5 text-sm text-slate-600 dark:text-slate-300">@for (l of r.lines; track $index) { <li>{{ l }}</li> }</ul>
                } @else { <p class="mt-1 text-sm text-slate-500">Already set up: nothing to add.</p> }
              </div>
            } @empty { <p class="text-sm text-slate-500">No other property in the working scope.</p> }
          </div>
        </div>
      }
    </div>`,
})
export class MappingStandardPage {
  private api = inject(MappingFormApi);
  readonly form = signal<DjangoForm | null>(null);
  readonly values = signal<FormValues>({});
  readonly scope = signal({ label: '', count: 0 });
  readonly preview = signal<StandardPreview | null>(null);
  readonly message = signal('');
  readonly busy = signal(false);

  constructor() {
    this.api.standard().subscribe(d => { this.scope.set(d.scope); this.form.set(d.form); this.values.set(formValues(d.form)); });
  }

  set(f: FormField, v: string | boolean | string[]) { this.values.update(x => ({ ...x, [f.name]: v })); this.preview.set(null); }

  run(action: 'preview' | 'apply') {
    this.busy.set(true);
    this.message.set('');
    if (action === 'preview') this.preview.set(null);
    this.api.runStandard(this.values(), action).subscribe({
      next: r => { this.busy.set(false); if (r.preview) this.preview.set(r.preview); if (r.message) this.message.set(r.message); },
      error: (e: HttpErrorResponse) => { this.busy.set(false); if (e.error?.form) this.form.set(e.error.form); else this.message.set(e.error?.detail ?? 'Not done.'); },
    });
  }
}
