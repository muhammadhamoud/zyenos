import { Component, input, output } from '@angular/core';
import { PageInfo } from '../core/models';

/** Page links under a list (templates/components/pagination.html). Shown only when there is more than one page. */
@Component({
  selector: 'app-pager',
  template: `
    @let p = info();
    @if (p && p.pages > 1) {
      <div class="flex items-center justify-between gap-3 text-xs text-slate-500">
        <span>{{ p.start }}–{{ p.end }} of {{ p.count }}</span>
        <div class="flex items-center gap-1">
          @if (p.page > 1) {
            <button type="button" class="btn btn-ghost btn-sm btn-icon" title="First" (click)="go.emit(1)"><i class="fas fa-angle-double-left"></i></button>
            <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Previous" (click)="go.emit(p.page - 1)"><i class="fas fa-angle-left"></i></button>
          }
          <span class="px-2">Page {{ p.page }} of {{ p.pages }}</span>
          @if (p.page < p.pages) {
            <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Next" (click)="go.emit(p.page + 1)"><i class="fas fa-angle-right"></i></button>
            <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Last" (click)="go.emit(p.pages)"><i class="fas fa-angle-double-right"></i></button>
          }
        </div>
      </div>
    }`,
})
export class Pager {
  readonly info = input<PageInfo | null | undefined>(null);
  readonly go = output<number>();
}
