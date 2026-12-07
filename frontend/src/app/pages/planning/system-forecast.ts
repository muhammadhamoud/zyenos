import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { SessionStore } from '../../core/session.store';
import { GoLink } from '../../shared/go-link';
import { askConfirm } from '../../shared/confirm';
import { Flash, flashClass } from './plan-home';
import { FcCell, PlanningApi, SystemPage, follow, outcomeOf } from './planning.api';

/** One property's system forecast (templates/planning/forecast/system.html): by month (13 months) or by day (one month),
 *  by segment or by market code; apply it to a draft forecast version; the backtest, what the model looks at, the runs. */
@Component({
  selector: 'app-system-forecast',
  imports: [RouterLink, GoLink, DatePipe, DecimalPipe],
  template: `
    @let d = data();
    @if (d) {
    <div class="db">
      <div class="db-head">
        <div class="db-head-text">
          <p class="db-scope"><i class="fas fa-robot"></i> System forecast · @if (d.property) { {{ d.property.resort }} · {{ d.property.name }} } @else { No property }</p>
          <p class="db-sub">@if (d.run; as run) { As of {{ run.as_of | date: 'd MMM y' }} (last business date loaded), {{ run.horizon_days }} days ahead · calculated {{ run.created_at | date: 'd MMM HH:mm' }} · {{ run.currency }} } @else { Machine learning and pickup on the reservations on the books. }</p>
        </div>
        <div class="db-periods">
          @if (d.properties.length > 1) {
            <nav class="db-seg" aria-label="Property">
              @for (p of d.properties; track p.id) { <a [routerLink]="[]" [queryParams]="q({ property: p.id, month: null })" [class.is-active]="d.property?.id === p.id">{{ p.resort }}</a> }
            </nav>
          }
          @if (d.can_run && d.property) {
            <button type="button" class="btn btn-primary btn-sm" [disabled]="d.running || busy()" (click)="run()"><i class="fas fa-play"></i> {{ d.run ? 'Run again' : 'Run system forecast' }}</button>
          }
        </div>
      </div>

      @if (flash(); as f) { <div [class]="flashClass(f.level)"><span>{{ f.text }}</span> <button type="button" class="pl-link" (click)="flash.set(null)">Dismiss</button></div> }

      @if (d.suspect.length) {
        <div class="db-panel" style="border-left:3px solid #f59e0b;padding:.75rem 1rem">
          <p class="db-small" style="margin:0;color:#b45309"><i class="fas fa-exclamation-triangle"></i>
            {{ d.suspect.join(', ') }} {{ d.suspect.length === 1 ? 'is' : 'are' }} far below {{ d.property?.resort }}'s usual level. The forecast learns from them, and <em>last year</em> repeats them, unless they are marked:
            add the dates under <a class="pl-link" [appGo]="d.links.special_days">Special days › Disruptions</a> (closure or market disruption), then run again.</p>
        </div>
      }

      @if (!d.run || !d.table) {
        <div class="db-panel"><p class="db-empty">@if (d.property) { No system forecast for {{ d.property.resort }} yet.@if (d.can_run) { Use <strong>Run system forecast</strong>: about 2 minutes, in the background.} } @else { Choose a property with a PMS resort code in the switcher. }</p></div>
      } @else {
        @let run = d.run; @let t = d.table;
        <section>
          <div class="db-section-head" style="flex-wrap:wrap;gap:.5rem">
            <h2>@if (d.view === 'day') { {{ d.month | date: 'MMMM y' }} by day } @else { By month }</h2>
            <nav class="db-seg db-seg-sm" aria-label="View">
              <a [routerLink]="[]" [queryParams]="q({ view: 'month' })" [class.is-active]="d.view === 'month'">Months</a>
              <a [routerLink]="[]" [queryParams]="q({ view: 'day' })" [class.is-active]="d.view === 'day'">Days</a>
            </nav>
            <nav class="db-seg db-seg-sm" aria-label="Rows">
              <a [routerLink]="[]" [queryParams]="q({ by: 'segment' })" [class.is-active]="d.by === 'segment'">Segments</a>
              <a [routerLink]="[]" [queryParams]="q({ by: 'market' })" [class.is-active]="d.by === 'market'">Market codes</a>
            </nav>
            <nav class="db-seg db-seg-sm" aria-label="Measure">
              @for (m of d.metric_choices; track m[0]) { <a [routerLink]="[]" [queryParams]="q({ metric: m[0] })" [class.is-active]="d.metric === m[0]">{{ m[1] }}</a> }
            </nav>
            @if (d.view === 'day') {
              <nav class="db-seg db-seg-sm" aria-label="Month">
                @for (m of d.months; track m) { <a [routerLink]="[]" [queryParams]="q({ month: m.slice(0, 7) })" [class.is-active]="m === d.month">{{ m | date: 'MMM yy' }}</a> }
              </nav>
            }
          </div>
          <div class="db-panel pl-table-wrap">
            <table class="pl-table fc-table">
              <thead><tr>
                <th>{{ d.by === 'segment' ? 'Segment' : 'Market code' }}</th>
                @for (c of t.columns; track $index) {
                  <th [class.fc-past]="c.past" [class.fc-weekend]="c.weekend" [attr.title]="c.partial ? 'Actual up to ' + (run.as_of | date: 'd MMM') + ', forecast after' : null">@if (d.view === 'day') { {{ c.dow }}<br>{{ c.label }} } @else { {{ c.label }}{{ c.partial ? '*' : '' }} }</th>
                }
                @if (d.view === 'month') { <th>Total</th> }
              </tr></thead>
              <tbody>
                @for (r of t.rows; track r.key) {
                  <tr><td>{{ r.label }}@if (d.by === 'segment' && r.key !== r.label && r.key[0] !== '_') { <span class="db-muted db-small"> {{ r.key }}</span> }</td>
                    @for (c of r.cells; track $index) { <td>{{ cell(c, d.metric) }}</td> }
                    @if (d.view === 'month') { <td><strong>{{ cell(r, d.metric) }}</strong></td> }
                  </tr>
                }
              </tbody>
              <tfoot>
                <tr><td>Forecast room nights</td>@for (x of t.totals; track $index) { <td>{{ x.nights | number: '1.0-0' }}</td> }@if (d.view === 'month') { <td>{{ d.sums?.nights | number: '1.0-0' }}</td> }</tr>
                <tr class="fc-sub"><td>Range 10%–90%</td>@for (x of t.totals; track $index) { <td>{{ x.low | number: '1.0-0' }}–{{ x.high | number: '1.0-0' }}</td> }@if (d.view === 'month') { <td></td> }</tr>
                <tr class="fc-sub"><td>On the books</td>@for (x of t.totals; track $index) { <td>{{ x.otb | number: '1.0-0' }}</td> }@if (d.view === 'month') { <td>{{ d.sums?.otb | number: '1.0-0' }}</td> }</tr>
                <tr class="fc-sub"><td>of which actual</td>@for (x of t.totals; track $index) { <td>{{ x.actual ? (x.actual | number: '1.0-0') : '–' }}</td> }@if (d.view === 'month') { <td>{{ d.sums?.actual | number: '1.0-0' }}</td> }</tr>
                <tr class="fc-sub"><td title="What the machine-learning model says">ML</td>@for (x of t.totals; track $index) { <td>{{ x.ml ? (x.ml | number: '1.0-0') : '–' }}</td> }@if (d.view === 'month') { <td></td> }</tr>
                <tr class="fc-sub"><td title="On the books + the average pickup at that lead time over the last 91 days">Pickup</td>@for (x of t.totals; track $index) { <td>{{ x.pickup ? (x.pickup | number: '1.0-0') : '–' }}</td> }@if (d.view === 'month') { <td></td> }</tr>
                <tr class="fc-sub"><td title="Actual the same weekday 364 days before">Last year</td>@for (x of t.totals; track $index) { <td>{{ x.ly ? (x.ly | number: '1.0-0') : '–' }}</td> }@if (d.view === 'month') { <td></td> }</tr>
                <tr><td>Occupancy</td>@for (x of t.totals; track $index) { <td>{{ x.occupancy !== null ? (x.occupancy | number: '1.1-1') + '%' : '–' }}</td> }@if (d.view === 'month') { <td>@if (d.sums?.occupancy !== null) { {{ d.sums?.occupancy | number: '1.1-1' }}% }</td> }</tr>
                <tr><td>ADR</td>@for (x of t.totals; track $index) { <td>{{ x.adr ? (x.adr | number: '1.0-0') : '–' }}</td> }@if (d.view === 'month') { <td>@if (d.sums?.adr) { {{ d.sums?.adr | number: '1.0-0' }} }</td> }</tr>
                <tr><td>Room revenue</td>@for (x of t.totals; track $index) { <td>{{ x.revenue | number: '1.0-0' }}</td> }@if (d.view === 'month') { <td>{{ d.sums?.revenue | number: '1.0-0' }}</td> }</tr>
                <tr><td>RevPAR</td>@for (x of t.totals; track $index) { <td>{{ x.revpar ? (x.revpar | number: '1.0-0') : '–' }}</td> }@if (d.view === 'month') { <td>@if (d.sums?.revpar) { {{ d.sums?.revpar | number: '1.0-0' }} }</td> }</tr>
              </tfoot>
            </table>
            <p class="db-small db-muted">@if (d.view === 'month') { * The current month: actual up to {{ run.as_of | date: 'd MMM' }}, forecast after. The last month ends {{ t.end | date: 'd MMM y' }}, {{ run.horizon_days }} days after the as-of date. } @else { Grey days are actual, the others forecast. }
              Revenue is room revenue in {{ run.currency }}. @if (d.by === 'segment') { Segments come from Settings › Mappings › Segmentation; <em>Not mapped</em> holds market codes without a segment. } @else { Market codes with less than 0.5% of the room nights are together in <em>Other</em>. }</p>
          </div>
        </section>

        <div class="pl-steps">
          <article class="db-panel pl-step">
            <header class="db-panel-head">
              <span class="db-icon tone-ok"><i class="fas fa-file-import"></i></span>
              <div><h2>Apply to a forecast version</h2>
                <p>Copy this forecast into a draft forecast version: actuals up to {{ run.as_of | date: 'd MMM' }}, the system forecast after, by segment, by month or by day as the property is in the version. Then adjust it in the editor.</p></div>
            </header>
            @if (d.drafts.length && d.can_run) {
              <form class="pl-form pl-form-grid" (submit)="apply($event, ver.value, from.value)">
                <label class="pl-wide">Version <select #ver>@for (v of d.drafts; track v.id) { <option [value]="v.id">{{ v.name }}</option> }</select></label>
                <label>From month <select #from>@for (m of d.month_options; track m[0]) { <option [value]="m[0]" [selected]="m[0] === d.this_month">{{ m[1] }}</option> }</select></label>
                <label>&nbsp;<button type="submit" class="btn btn-primary btn-sm" [disabled]="busy()">Apply</button></label>
              </form>
            } @else if (d.can_run) { <p class="db-empty">No draft forecast version covers {{ d.property?.resort }}. Create one under <a class="pl-link" [routerLink]="d.links.home.route" fragment="step-versions">Forecast › versions</a> (empty, or as a copy of a budget).</p> }
            @else { <p class="db-empty">Only an Owner, Admin or Manager can change forecasts.</p> }
          </article>

          <article class="db-panel pl-step">
            <header class="db-panel-head">
              <span class="db-icon tone-info"><i class="fas fa-bullseye"></i></span>
              <div><h2>How accurate it has been</h2>
                <p>Backtest: the forecast made 28, 63, 119 and 182 days ago against what happened. WAPE = total error ÷ actual room nights per day (lower is better). Each horizon uses its best method.</p></div>
            </header>
            <table class="pl-table">
              <thead><tr><th>Days ahead</th>@for (m of d.method_heads; track m) { <th>{{ m }}</th> }<th title="Room revenue, ML">Revenue</th></tr></thead>
              <tbody>
                @for (row of d.metrics_rows; track row.bucket) {
                  <tr><td>{{ row.bucket }}</td>
                    @for (x of row.methods; track x.key) { <td [class.fc-best]="x.key === row.chosen" [attr.title]="x.key === row.chosen ? 'Used' : null">{{ x.text }}</td> }
                    <td>{{ row.revenue_text }}</td></tr>
                }
              </tbody>
            </table>
            <p class="db-small db-muted">Highlighted: the method used. ML = LightGBM; Pickup = on the books + average pickup; Pickup × = on the books × pickup ratio; LY = last year.</p>
          </article>

          <article class="db-panel pl-step">
            <header class="db-panel-head">
              <span class="db-icon tone-soft"><i class="fas fa-brain"></i></span>
              <div><h2>What the model looks at</h2>
                <p>Share of the ML model's learning per input. One model for every property ({{ run.training_rows | number }} history rows, {{ run.features }} inputs).</p></div>
            </header>
            <ul class="fc-bars">
              @for (f of d.importance; track f.label) { <li><span>{{ f.label }}</span><span class="fc-bar"><i [style.width.%]="f.width"></i></span><em>{{ f.text }}</em></li> }
            </ul>
            <p class="db-small db-muted">Calendars: <a class="pl-link" [appGo]="d.links.special_days">Special days</a> · <a class="pl-link" [appGo]="d.links.special_events">Special events</a> · <a class="pl-link" [appGo]="d.links.calendar_property">see them on a calendar</a>. Estimated dates are marked: check them.</p>
          </article>

          <article class="db-panel pl-step">
            <header class="db-panel-head">
              <span class="db-icon tone-idle"><i class="fas fa-history"></i></span>
              <div><h2>Runs</h2><p>The latest {{ d.history.length }} runs of {{ d.property?.resort }}. Lines are kept for the last 10.</p></div>
            </header>
            <ul class="db-list">
              @for (h of d.history; track $index) { <li><span>As of {{ h.as_of | date: 'd MMM y' }} <em>· {{ h.created_at | date: 'd MMM HH:mm' }}@if (h.by) { · {{ h.by }}}@if (h.seconds) { · {{ h.seconds | number: '1.0-0' }} s}</em></span>@if (h.is_latest) { <span class="dm-chip tone-ok">Current</span> }</li> }
            </ul>
          </article>
        </div>
      }
    </div>
    }`,
})
export class SystemForecastPage {
  private api = inject(PlanningApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  private session = inject(SessionStore);
  readonly property = input<string>(); readonly view = input<string>(); readonly by = input<string>();
  readonly metric = input<string>(); readonly month = input<string>();
  readonly data = signal<SystemPage | null>(null);
  readonly flash = signal<Flash | null>(history.state?.notice ? { level: history.state.level ?? 'success', text: history.state.notice } : null);
  readonly busy = signal(false);
  readonly flashClass = flashClass;
  private poll?: ReturnType<typeof setTimeout>;

  constructor() {
    effect(onCleanup => {
      this.session.scopeVersion();
      const query: Record<string, string> = {};
      for (const [k, v] of Object.entries({ property: this.property(), view: this.view(), by: this.by(), metric: this.metric(), month: this.month() }))
        if (v) query[k] = v;
      untracked(() => this.load(query));
      onCleanup(() => clearTimeout(this.poll));
    });
  }

  private load(query: Record<string, string>) {
    clearTimeout(this.poll);
    this.api.system(query).subscribe(d => {
      this.data.set(d);
      this.heading.set('System forecast', d.property ? `${d.property.resort} · ${d.property.name}` : 'Machine learning and pickup on the reservations on the books.');
      if (d.running) this.poll = setTimeout(() => this.load(query), 10000);
    });
  }

  private reload() {
    const query: Record<string, string> = {};
    for (const [k, v] of Object.entries({ property: this.property(), view: this.view(), by: this.by(), metric: this.metric(), month: this.month() }))
      if (v) query[k] = v;
    this.load(query);
  }

  /** The current choices with some changed (the links of the page). */
  q(change: Record<string, string | number | null>) {
    const d = this.data()!;
    return { property: d.property?.id ?? null, view: d.view, by: d.by, metric: d.metric, month: d.month?.slice(0, 7) ?? null, ...change };
  }

  cell(c: Pick<FcCell, 'nights' | 'revenue' | 'adr'>, metric: string) {
    const n = (x: number) => Math.round(x).toLocaleString();
    if (metric === 'nights') return n(c.nights);
    if (metric === 'revenue') return n(c.revenue);
    return c.adr ? n(c.adr) : '–';
  }

  run() {
    this.busy.set(true);
    this.api.run(this.data()!.property!.id).subscribe({
      next: o => { this.busy.set(false); this.flash.set({ level: o.level, text: o.message }); this.reload(); },
      error: err => { this.busy.set(false); const o = outcomeOf(err); this.flash.set({ level: o.level, text: o.message }); },
    });
  }

  async apply(e: Event, version: string, fromMonth: string) {
    e.preventDefault();
    const d = this.data()!;
    if (!(await askConfirm({ title: 'Apply the system forecast?', ok: 'Apply',
      message: `The segment figures of ${d.property?.resort} from that month to December are replaced by the system forecast (in ${d.run?.currency}; other currencies keep their ADR).` }))) return;
    this.busy.set(true);
    this.api.apply({ property: d.property!.id, version, from_month: fromMonth }).subscribe({
      next: o => { this.busy.set(false); follow(this.router, o, () => this.flash.set({ level: o.level, text: o.message })); },
      error: err => { this.busy.set(false); const o = outcomeOf(err); this.flash.set({ level: o.level, text: o.message }); },
    });
  }
}
