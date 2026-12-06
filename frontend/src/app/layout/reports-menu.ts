import { Component, ElementRef, inject, signal, viewChild } from '@angular/core';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../core/session.store';
import { ClickOutside } from '../shared/click-outside';

/** The Reports menu (partials/header/hover_dropdown.html): report groups on the left, their reports on the right,
 *  centred under the button and kept 1rem inside the window. */
@Component({
  selector: 'app-reports-menu',
  imports: [ClickOutside, RouterLink],
  template: `
    @if (session.reportMenu().length) {
      <div class="relative hidden lg:block" (clickOutside)="close()" (escape)="close()">
        <button type="button" class="app-bar-pill" (click)="toggle()" [attr.aria-expanded]="open()">
          <i class="fas fa-chart-line"></i><span>Reports</span>
          <i class="fas fa-chevron-down text-xs text-slate-400 transition duration-200" [class.rotate-180]="open()"></i>
        </button>
        @if (open()) {
          <div #panel class="app-bar-popover reports-menu" [style.--shift.px]="shift()">
            <span class="reports-menu-caret" aria-hidden="true"></span>
            <div class="reports-menu-groups">
              <p class="reports-menu-head">Report groups</p>
              @for (g of session.reportMenu(); track g.slug; let i = $index) {
                <button type="button" class="reports-menu-group" [class.is-active]="active() === i" (click)="active.set(i)" (mouseenter)="active.set(i)">
                  <span class="reports-menu-icon" [class]="'text-' + g.color + '-600 dark:text-' + g.color + '-400'"><i class="fas" [class]="g.icon"></i></span>
                  <span class="reports-menu-label">{{ g.title }}</span>
                  <i class="fas fa-chevron-right reports-menu-chevron"></i>
                </button>
              }
            </div>
            <div class="reports-menu-items">
              @if (active() !== null) {
                @let g = session.reportMenu()[active()!];
                <div>
                  <p class="reports-menu-head">{{ g.title }}</p>
                  @for (r of g.items; track r.slug) {
                    @if (r.route) {
                      <a [routerLink]="r.route" (click)="close()" class="reports-menu-link"><i class="fas" [class]="r.icon + ' text-' + g.color + '-500 dark:text-' + g.color + '-400'"></i><span>{{ r.title }}</span></a>
                    } @else {
                      <a [href]="r.href || r.url" class="reports-menu-link"><i class="fas" [class]="r.icon + ' text-' + g.color + '-500 dark:text-' + g.color + '-400'"></i><span>{{ r.title }}</span></a>
                    }
                  } @empty {
                    <p class="reports-menu-empty">No reports in this group yet.</p>
                  }
                </div>
              } @else {
                <div class="reports-menu-hint"><i class="fas fa-hand-pointer"></i><span>Point at a group to see its reports</span></div>
              }
            </div>
          </div>
        }
      </div>
    }`,
  host: { '(window:resize)': 'open() && fit()' },
})
export class ReportsMenu {
  readonly session = inject(SessionStore);
  readonly open = signal(false);
  readonly active = signal<number | null>(null);
  readonly shift = signal(0);
  private panel = viewChild<ElementRef<HTMLElement>>('panel');

  toggle() { this.open.update(v => !v); if (this.open()) this.fit(); else this.active.set(null); }
  close() { this.open.set(false); this.active.set(null); }

  fit() {
    this.shift.set(0);
    setTimeout(() => {
      const p = this.panel()?.nativeElement; if (!p) return;
      const r = p.getBoundingClientRect(), m = 16;
      if (r.right > innerWidth - m) this.shift.set(innerWidth - m - r.right);
      else if (r.left < m) this.shift.set(m - r.left);
    });
  }
}
