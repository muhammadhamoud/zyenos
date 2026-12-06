import { Component, ElementRef, inject, input, output, signal, viewChild } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { PropertiesApi } from './properties.api';
import { ProfileCell } from './properties.models';

/** One attribute value in the profiles table (templates/properties/partials/profile_cell.html): click to edit, saved
 *  on change; the server validates it (number, date, choice) and shows the error in the cell. */
@Component({
  selector: 'td[appProfileCell]',
  host: { '[class.profile-cell]': 'editable()', '[class.has-error]': '!!error()', '[attr.title]': 'error() || cell().display || null',
          '(keydown.escape)': 'editing.set(false)' },
  template: `
    @let c = cell();
    @if (editable()) {
      @if (!editing()) {
        <button type="button" class="profile-cell-value" (click)="startEdit()">@if (c.value) { {{ c.display }} } @else { <span class="text-slate-400">—</span> }</button>
      } @else {
        @switch (c.attribute!.data_type) {
          @case ('boolean') {
            <select #inp class="profile-cell-input" (change)="save($any($event.target).value)" (blur)="editing.set(false)">
              <option value="">—</option><option value="true" [selected]="c.value === 'true'">Yes</option><option value="false" [selected]="c.value === 'false'">No</option>
            </select>
          }
          @case ('choice') {
            <select #inp class="profile-cell-input" (change)="save($any($event.target).value)" (blur)="editing.set(false)">
              <option value="">—</option>
              @for (ch of c.attribute!.choices; track ch) { <option [value]="ch" [selected]="c.value === ch">{{ ch }}</option> }
            </select>
          }
          @default {
            <input #inp class="profile-cell-input" autocomplete="off" [type]="c.attribute!.data_type === 'date' ? 'date' : 'text'"
                   [attr.inputmode]="c.attribute!.data_type === 'number' ? 'decimal' : null" [value]="draft() ?? c.value ?? ''"
                   (change)="save($any($event.target).value)" (keydown.enter)="$any($event.target).blur()" (blur)="editing.set(false)">
          }
        }
      }
    } @else if (c.value) { {{ c.display }} } @else { <span class="text-slate-400">—</span> }`,
})
export class ProfileCellComponent {
  private api = inject(PropertiesApi);
  readonly cell = input.required<ProfileCell>();
  readonly propertyId = input.required<number>();
  readonly canManage = input(false);
  readonly changed = output<ProfileCell>();
  readonly editing = signal(false);
  readonly error = signal('');
  readonly draft = signal<string | null>(null);
  private inp = viewChild<ElementRef<HTMLInputElement | HTMLSelectElement>>('inp');

  editable() { return this.canManage() && !!this.cell().attribute; }

  startEdit() { this.editing.set(true); setTimeout(() => this.inp()?.nativeElement.focus()); }

  save(value: string) {
    const c = this.cell();
    this.api.saveCell(this.propertyId(), c.attribute!.id, value).subscribe({
      next: r => { this.error.set(''); this.draft.set(null); this.editing.set(false); this.changed.emit({ ...c, value: r.value, display: r.display }); },
      error: (e: HttpErrorResponse) => { this.error.set(e.error?.error ?? 'Not saved.'); this.draft.set(value); this.editing.set(true); },
    });
  }
}
