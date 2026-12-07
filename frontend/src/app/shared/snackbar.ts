import { Component, Injectable, inject, signal } from '@angular/core';
import { NavigationEnd, Router } from '@angular/router';
import { filter } from 'rxjs';

export type SnackLevel = 'success' | 'info' | 'warning' | 'error';
export interface Snack { id: number; text: string; level: SnackLevel; ms: number; }

/** Alerts as snackbars in the bottom-right corner: outcomes of an action ("Profile saved.", "Sync started …",
 *  "That did not work.") never push the page around. They close by themselves (errors stay longer), pause while
 *  the pointer is on them, and close with ×.
 *
 *  `show(text, level)` takes the API's own levels too (Django message levels: debug/info/success/warning/error).
 *  A page that navigates with `{ state: { notice, level } }` gets that notice shown here once (SnackbarHost). */
@Injectable({ providedIn: 'root' })
export class Snackbar {
  readonly items = signal<Snack[]>([]);
  private next = 1;

  show(text: string | null | undefined, level: string = 'info') {
    text = (text ?? '').trim();
    if (!text) return;
    const lv: SnackLevel = level === 'error' || level === 'danger' ? 'error' : level === 'warning' ? 'warning'
      : level === 'success' ? 'success' : 'info';
    const ms = lv === 'error' ? 10000 : lv === 'warning' ? 8000 : 6000;
    this.items.update(list => [...list.filter(s => s.text !== text), { id: this.next++, text: text!, level: lv, ms }].slice(-4));
  }
  success(text: string | null | undefined) { this.show(text, 'success'); }
  info(text: string | null | undefined) { this.show(text, 'info'); }
  warning(text: string | null | undefined) { this.show(text, 'warning'); }
  error(text: string | null | undefined) { this.show(text, 'error'); }
  dismiss(id: number) { this.items.update(list => list.filter(s => s.id !== id)); }
}

/** The snackbar stack (in the app root, so the account pages have it too). */
@Component({
  selector: 'app-snackbars',
  template: `
    <div class="snackbars" aria-live="polite" aria-atomic="false">
      @for (s of bar.items(); track s.id) {
        <div class="snackbar" [class]="'snackbar is-' + s.level" [attr.role]="s.level === 'error' ? 'alert' : 'status'">
          <i class="fas snackbar-icon" [class.fa-check-circle]="s.level === 'success'" [class.fa-info-circle]="s.level === 'info'"
             [class.fa-exclamation-triangle]="s.level === 'warning'" [class.fa-times-circle]="s.level === 'error'" aria-hidden="true"></i>
          <p class="snackbar-text">{{ s.text }}</p>
          <button type="button" class="snackbar-x" (click)="bar.dismiss(s.id)" aria-label="Close"><i class="fas fa-times"></i></button>
          <span class="snackbar-bar" [style.animation-duration.ms]="s.ms" (animationend)="bar.dismiss(s.id)"></span>
        </div>
      }
    </div>`,
})
export class SnackbarHost {
  readonly bar = inject(Snackbar);

  constructor() {
    // a notice handed over by navigation (e.g. "Table created." after a form): show it once, then forget it so
    // Back / reload don't show it again
    inject(Router).events.pipe(filter(e => e instanceof NavigationEnd)).subscribe(() => {
      const st = history.state;
      if (st?.notice) {
        this.bar.show(st.notice, st.level ?? 'success');
        const { notice: _n, level: _l, ...rest } = st;
        history.replaceState(rest, '');
      }
    });
  }
}
