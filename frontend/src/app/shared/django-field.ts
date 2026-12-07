import { Component, computed, input, output, signal } from '@angular/core';

/** One field of a Django form as the API sends it (apps/api/app/mapping_forms.py form_json). */
export interface FormField {
  name: string; label: string;
  kind: 'text' | 'textarea' | 'number' | 'date' | 'checkbox' | 'select' | 'multi' | 'radio';
  value: string | boolean | string[]; required: boolean; disabled: boolean; help: string; errors: string[];
  status: boolean; wide: boolean; choices?: { value: string; label: string }[]; empty?: string; max_length?: number;
}
export interface DjangoForm { fields: FormField[]; errors: string[]; }
export type FormValues = Record<string, string | boolean | string[]>;

/** The values of a form, as the page posts them back. */
export function formValues(form: DjangoForm): FormValues {
  return Object.fromEntries(form.fields.map(f => [f.name, f.value]));
}

/** Draws one Django form field with its label, help, lock and errors, like templates/settings/mappings/domain_form.html.
 *  A long choice list gets a search box above it. */
@Component({
  selector: 'app-django-field',
  template: `
    @let f = field();
    @switch (f.kind) {
      @case ('checkbox') {
        <label class="flex cursor-pointer items-center gap-2 whitespace-nowrap text-sm font-medium" [class.text-slate-500]="f.disabled">
          <input type="checkbox" [checked]="value() === true" [disabled]="f.disabled" (change)="changed.emit($any($event.target).checked)"> {{ f.label }}
        </label>
      }
      @default {
        <label class="mb-1 flex items-center gap-1.5 text-sm font-medium" [class.text-slate-500]="f.disabled" [attr.for]="'f-' + f.name">
          {{ f.label }}@if (f.required && !f.disabled) { <span class="text-rose-500">*</span> }
          @if (f.disabled) { <i class="fas fa-lock text-[10px] text-slate-400" [title]="f.help"></i> }
        </label>
        @switch (f.kind) {
          @case ('select') {
            @if ((f.choices?.length ?? 0) > 12 && !f.disabled) {
              <input type="search" class="field mb-1 w-full" [placeholder]="'Search ' + f.label.toLowerCase() + '…'" [attr.aria-label]="'Search ' + f.label"
                     (input)="search.set($any($event.target).value.toLowerCase())">
            }
            <select class="field block w-full" [id]="'f-' + f.name" [disabled]="f.disabled" (change)="changed.emit($any($event.target).value)">
              <option value="" [selected]="!value()">{{ f.empty || 'Choose…' }}</option>
              @for (c of shown(); track c.value) { <option [value]="c.value" [selected]="c.value === value()">{{ c.label }}</option> }
            </select>
            @if (search() && !shown().length) { <p class="mt-1 text-xs text-slate-500">Nothing matches “{{ search() }}”.</p> }
          }
          @case ('multi') {
            <div class="grid gap-1 rounded-xl border border-slate-200 p-2 sm:grid-cols-2 dark:border-slate-700">
              @for (c of f.choices; track c.value) {
                <label class="flex items-center gap-2 rounded-lg px-2 py-1 text-sm hover:bg-slate-50 dark:hover:bg-slate-800">
                  <input type="checkbox" [checked]="list().includes(c.value)" [disabled]="f.disabled" (change)="toggle(c.value, $any($event.target).checked)"> {{ c.label }}
                </label>
              }
            </div>
          }
          @case ('radio') {
            <div class="flex flex-wrap gap-4">
              @for (c of f.choices; track c.value) {
                <label class="flex items-center gap-2 text-sm"><input type="radio" [name]="'f-' + f.name" [checked]="c.value === value()" [disabled]="f.disabled"
                       (change)="changed.emit(c.value)"> {{ c.label }}</label>
              }
            </div>
          }
          @case ('textarea') {
            <textarea class="field block min-h-[110px] w-full" [id]="'f-' + f.name" [value]="value()" [disabled]="f.disabled" (input)="changed.emit($any($event.target).value)"></textarea>
          }
          @default {
            <input class="field block w-full" [id]="'f-' + f.name" [type]="f.kind" [value]="value()" [disabled]="f.disabled" [attr.maxlength]="f.max_length ?? null"
                   (input)="changed.emit($any($event.target).value)">
          }
        }
        @if (f.help) { <p class="mt-1 text-xs text-slate-500">{{ f.help }}</p> }
      }
    }
    @for (e of f.errors; track e) { <p class="help-error mt-1 text-xs">{{ e }}</p> }`,
})
export class DjangoField {
  readonly field = input.required<FormField>();
  readonly value = input<string | boolean | string[]>('');
  readonly changed = output<string | boolean | string[]>();
  readonly search = signal('');
  readonly list = computed(() => { const v = this.value(); return Array.isArray(v) ? v : []; });
  readonly shown = computed(() => {
    const q = this.search(), all = this.field().choices ?? [];
    return q ? all.filter(c => c.label.toLowerCase().includes(q) || c.value === this.value()) : all;
  });

  toggle(v: string, on: boolean) {
    const now = this.list().filter(x => x !== v);
    this.changed.emit(on ? [...now, v] : now);
  }
}
