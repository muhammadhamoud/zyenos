import { Component, computed, input, signal } from '@angular/core';
import { KpiCard } from '../../core/models';

/** One Dashboard box (templates/analytics/partials/kpi_box.html): metric tabs switched in the browser, the value,
 *  then Budget / Forecast / Same Time LY / Actual LY with a bar each. Styles: .kpi-* in static/css/design.css. */
@Component({
  selector: 'app-kpi-card',
  template: `
    @let c = card();
    @let o = current();
    <div class="kpi-card">
      <div class="kpi-head">
        <div class="kpi-title">
          <span class="kpi-icon" [class.is-up]="c.options[0].tone === 'up'" [class.is-down]="c.options[0].tone === 'down'" aria-hidden="true">
            @switch (c.icon) {
              @case ('revenue') { <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M4 19h16" /><path d="M7 16V9" /><path d="M12 16V5" /><path d="M17 16v-3" /></svg> }
              @case ('volume') { <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h4l3-5 4 10 2-5h3" /></svg> }
              @default { <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M7 7h10v10H7z" /><path d="M10 10h4" /><path d="M10 14h4" /></svg> }
            }
          </span>
          <p>{{ c.title }}</p>
        </div>
        @if (c.options.length > 1) {
          <div class="db-seg db-seg-sm" role="tablist" [attr.aria-label]="c.title">
            @for (opt of c.options; track opt.key) {
              <button type="button" role="tab" (click)="tab.set(opt.key)" [attr.aria-selected]="o.key === opt.key" [class.is-active]="o.key === opt.key">{{ opt.label }}</button>
            }
          </div>
        } @else {
          <span class="kpi-pill">{{ c.options[0].label }}</span>
        }
      </div>
      <h3 class="kpi-value">{{ o.value }}</h3>
      <div class="kpi-rows">
        @for (r of o.rows; track r.label) {
          <div class="kpi-row" [attr.title]="r.note ? 'Compared only for the properties that have it (' + r.note + ')' : null">
            <div class="kpi-row-top">
              <div class="min-w-0">
                <p class="kpi-row-label">{{ r.label }}@if (r.note) { * }</p>
                <p class="kpi-row-value" [class.is-empty]="!r.loaded">{{ r.loaded ? r.value : 'Not loaded yet' }}</p>
              </div>
              @if (r.change !== null) {
                <span class="db-change" [class.is-up]="r.change >= 0" [class.is-down]="r.change < 0">{{ r.change >= 0 ? '▲' : '▼' }} {{ r.change_label }}</span>
              }
            </div>
            <div class="kpi-track"><span class="kpi-fill" [class]="'kpi-fill-' + r.bar" [style.width.%]="r.progress"></span></div>
          </div>
        }
      </div>
      @for (r of o.rows; track r.label) { @if (r.note) { <p class="kpi-note">* {{ r.label }} {{ r.note }}.</p> } }
    </div>`,
})
export class KpiCardComponent {
  readonly card = input.required<KpiCard>();
  readonly tab = signal<string | null>(null);
  readonly current = computed(() => {
    const c = this.card();
    return c.options.find(o => o.key === this.tab()) ?? c.options[0];
  });
}
