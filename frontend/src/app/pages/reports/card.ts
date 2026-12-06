import { Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';

/** A tile of the report pages (templates/powerbi/group_list.html, group_detail.html): coloured accent, icon, name,
 *  description, arrow. */
@Component({
  selector: 'app-report-tile',
  imports: [RouterLink],
  template: `
    <a [routerLink]="link()" class="group lift-card relative block h-full overflow-hidden p-4">
      <div class="card-accent" [class]="'bg-' + color() + '-500'"></div>
      <div class="flex items-start justify-between gap-4">
        <div class="flex items-start gap-3">
          @if (icon()) {
            <div class="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl text-2xl shadow-soft transition-all duration-300 group-hover:scale-110"
                 [class]="'bg-' + color() + '-100 text-' + color() + '-600 dark:bg-' + color() + '-500/10 dark:text-' + color() + '-400'">
              <i class="fas" [class]="icon()"></i>
            </div>
          }
          <div>
            @if (category()) { <p class="text-xs uppercase tracking-wide text-slate-500">{{ category() }}</p> }
            <h2 class="text-lg font-semibold text-slate-900 transition-colors duration-300 dark:text-slate-100">{{ name() }}</h2>
            @if (description()) { <p class="mt-2 text-sm leading-6 text-slate-600 dark:text-slate-400">{{ description() }}</p> }
            @if (count() !== null) { <p class="mt-4 text-sm text-blue-600">{{ count() }} report{{ count() === 1 ? '' : 's' }} →</p> }
          </div>
        </div>
        <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-slate-500 transition-all duration-300 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
             [class]="'group-hover:bg-' + color() + '-50 group-hover:text-' + color() + '-600 group-hover:border-' + color() + '-300'">
          <svg class="h-5 w-5 transition-transform duration-300 group-hover:translate-x-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7" /></svg>
        </div>
      </div>
    </a>`,
})
export class ReportTile {
  readonly link = input.required<string>();
  readonly name = input.required<string>();
  readonly description = input('');
  readonly category = input('');
  readonly icon = input('');
  readonly color = input('sky');
  readonly count = input<number | null>(null);
}
