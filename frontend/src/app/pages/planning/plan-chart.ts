import { Component, computed, inject, input, linkedSignal, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import type { Chart, ChartConfiguration, Plugin } from 'chart.js';
import { AppChart, cssVar } from '../../shared/chart';
import { GoLink } from '../../shared/go-link';
import { ThemeService } from '../../core/theme.service';
import { Link } from '../../core/models';

/** One bucket (a month or a day): [room nights, revenue, capacity]. Sums only, so any set of properties adds up. */
type T = [number, number, number];
type Kind = 'budget' | 'actual' | 'ly';
export interface ChartProperty {
  id: number; resort: string; name: string; version: string | null; currency: string;
  budget: T[] | null; actual: T[] | null; ly: T[] | null;
}
/** apps/planning/budget/trend.py: the year by month, and (trend_days) one month by day. */
export interface ChartData { year: number; months: string[]; as_of: string | null; last_actual: number; properties: ChartProperty[]; }
interface DayData { days: number; weekdays: number[]; properties: Record<string, Partial<Record<Kind, T[]>>>; }
type Metric = 'revenue' | 'occupancy' | 'adr' | 'revpar' | 'nights';

const METRICS: Record<Metric, { title: string; unit: 'money' | '%' | 'n'; dp: number }> = {
  revenue: { title: 'Room revenue', unit: 'money', dp: 0 },
  occupancy: { title: 'Occupancy', unit: '%', dp: 1 },
  adr: { title: 'ADR', unit: 'money', dp: 2 },
  revpar: { title: 'RevPAR', unit: 'money', dp: 2 },
  nights: { title: 'Room nights', unit: 'n', dp: 0 },
};
const MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const TEAL = '#0d9488';

// ------------------------------------------------------------------ numbers (the same rules as static/js/plan_chart.js)
const add = (a: T, b: T): T => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
function value(t: T | null, metric: Metric): number | null {
  if (!t) return null;
  switch (metric) {
    case 'revenue': return t[1] || t[0] ? t[1] : null;
    case 'nights': return t[0] || t[1] ? t[0] : null;
    case 'occupancy': return t[2] ? 100 * t[0] / t[2] : null;
    case 'adr': return t[0] ? t[1] / t[0] : null;
    case 'revpar': return t[2] ? t[1] / t[2] : null;
  }
}
/** Bucket by bucket sums of one kind over some properties; null when none of them has it. */
function sum(rows: (T[] | null | undefined)[], n: number): T[] | null {
  const out: T[] = Array.from({ length: n }, () => [0, 0, 0] as T);
  let any = false;
  for (const r of rows) {
    if (!r) continue;
    any = true;
    for (let i = 0; i < n; i++) out[i] = add(out[i], r[i]);
  }
  return any ? out : null;
}
function total(ms: T[] | null): T | null { return ms ? ms.reduce(add, [0, 0, 0] as T) : null; }
function fmt(v: number | null, metric: Metric, short = false): string {
  if (v === null || isNaN(v)) return '–';
  const m = METRICS[metric];
  if (m.unit === '%') return v.toFixed(1) + '%';
  if (short && Math.abs(v) >= 1e6) return (v / 1e6).toFixed(Math.abs(v) >= 1e7 ? 1 : 2) + 'M';
  if (short && Math.abs(v) >= 1e4) return Math.round(v / 1e3) + 'k';
  return v.toLocaleString(undefined, { minimumFractionDigits: m.dp, maximumFractionDigits: m.dp });
}
/** Variance of a against b: points for a percentage, per cent for the rest. */
function pct(a: number | null, b: number | null, metric: Metric): number | null {
  if (a === null || b === null || !b) return null;
  return METRICS[metric].unit === '%' ? a - b : 100 * (a - b) / Math.abs(b);
}
function fmtPct(v: number | null, metric: Metric): string {
  if (v === null || isNaN(v)) return '–';
  return (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1) + (METRICS[metric].unit === '%' ? ' pts' : '%');
}
function tone(v: number | null): string { return v === null || isNaN(v) ? '' : v >= 0 ? 'pc-up' : 'pc-down'; }

/** Shades the weekends (by day), the part after the last actual ("on the books") and the column under the mouse. */
const bands: Plugin<'line'> = {
  id: 'planBands',
  beforeDatasetsDraw(chart: Chart, _a: unknown, o: { from: number; weekend: boolean[]; future: string; weekendFill: string; hover: string; note: string }) {
    const { ctx, chartArea: area, scales: { x } } = chart;
    const n = chart.data.labels?.length ?? 0;
    if (!n || !area) return;
    const cw = (area.right - area.left) / n, left = (i: number) => area.left + cw * i;
    ctx.save();
    ctx.fillStyle = o.weekendFill;
    o.weekend.forEach((we, i) => { if (we) ctx.fillRect(left(i), area.top, cw, area.bottom - area.top); });
    if (o.from >= 0 && o.from < n) {
      ctx.fillStyle = o.future;
      ctx.fillRect(left(o.from), area.top, area.right - left(o.from), area.bottom - area.top);
      ctx.fillStyle = o.note;
      ctx.font = 'italic 11px Inter, sans-serif';
      ctx.fillText('on the books', left(o.from) + 6, area.top + 12);
    }
    const active = chart.getActiveElements()[0];
    if (active) {
      ctx.fillStyle = o.hover;
      ctx.globalAlpha = .07;
      ctx.fillRect(x.getPixelForValue(active.index) - cw / 2, area.top, cw, area.bottom - area.top);
    }
    ctx.restore();
  },
};

/** The Dashboard of the Budget and Forecast pages: measure cards, the chart (by month, or one month by day) of the
 *  plan against actual + on the books and last year, the numbers under it and the property table that filters it.
 *  The same figures and rules as the Django page's static/js/plan_chart.js, drawn with Chart.js (shared/chart.ts). */
@Component({
  selector: 'app-plan-chart',
  imports: [AppChart, GoLink],
  template: `
    @let M = meta();
    @let mt = metric();
    <div class="pc">
      <div class="pc-cards" role="tablist" aria-label="Measure">
        @for (c of cards(); track c.metric) {
          <button type="button" class="pc-card" role="tab" [class.is-active]="c.metric === mt" [attr.aria-selected]="c.metric === mt" (click)="metric.set(c.metric)">
            <span>{{ c.title }}</span>
            <strong>{{ c.main }}</strong>
            @if (c.hasPlan) {
              <em>Actual + OTB {{ c.actual }}@if (c.var !== null) { <b [class]="tone(c.var)"> {{ fmtPct(c.var, c.metric) }}</b> }@if (part()) { <span [title]="'Only the properties with a ' + noun() + ' are compared'"> ({{ part() }} with a {{ noun() }})</span> }</em>
            } @else {
              <em>Actual + OTB (no active {{ noun() }})</em>
            }
            <em>Last year {{ c.ly }}</em>
          </button>
        }
      </div>

      <div class="db-panel pc-panel">
        <div class="pc-head">
          <div><h3 class="pc-title">{{ M.title }} {{ view() === 'day' ? 'by day, ' + monthNames[month()] + ' ' + data().year : 'by month, ' + data().year }}</h3><p class="pc-sub">{{ subtitle() }}</p></div>
          <div class="pc-controls">
            <nav class="db-seg db-seg-sm pc-view" aria-label="Chart by">
              <button type="button" [class.is-active]="view() === 'month'" (click)="view.set('month')">By month</button>
              <button type="button" [class.is-active]="view() === 'day'" (click)="showDays(month())">By day</button>
            </nav>
            @if (view() === 'day') {
              <span class="pc-month-nav">
                <button type="button" class="btn btn-ghost btn-sm" aria-label="Previous month" [disabled]="month() === 0" (click)="showDays(month() - 1)"><i class="fas fa-chevron-left"></i></button>
                <strong class="pc-month-label">{{ data().months[month()] }} {{ data().year }}</strong>
                <button type="button" class="btn btn-ghost btn-sm" aria-label="Next month" [disabled]="month() === 11" (click)="showDays(month() + 1)"><i class="fas fa-chevron-right"></i></button>
              </span>
            }
          </div>
          <div class="pc-legend">
            <span><i class="pc-sw pc-sw-budget"></i>{{ label() }}</span>
            <span><i class="pc-sw pc-sw-actual"></i>Actual</span>
            <span><i class="pc-sw pc-sw-otb"></i>On the books</span>
            <span><i class="pc-sw pc-sw-ly"></i>Last year</span>
            <button type="button" class="pl-link pc-toggle-table" (click)="table.set(!table())"><i class="fas fa-table"></i> <span>{{ table() ? 'Hide numbers' : 'Show numbers' }}</span></button>
          </div>
        </div>
        @if (M.unit === 'money' && currencies().length > 1) {
          <p class="pc-warn">These properties report in different currencies ({{ currencies().join(', ') }}): money is added as it is. Pick properties of one currency in the table below for a true total.</p>
        }
        <div class="pc-chart" (mouseleave)="tip.set(null)">
          @if (series(); as s) {
            <app-chart [config]="config()" [height]="300" [label]="M.title + ' by ' + view()" (hover)="tip.set($event)" (pick)="pickColumn($event)" />
            @if (tip(); as t) {
              <div class="pc-tip" [style.left.px]="t.x + 244 > t.width ? t.x - 244 : t.x + 14" style="top:16px">
                <strong>{{ bucketName(t.index) }} · {{ M.title }}</strong>
                @if (view() === 'month') { <em class="pc-tip-hint">Click to see the days</em> }
                @if (s.vb) { <div><i class="pc-sw pc-sw-budget"></i>{{ label() }}<b>{{ fmt(s.vb[t.index], mt) }}</b></div> }
                @if (s.va) {
                  <div><i class="pc-sw" [class.pc-sw-actual]="t.index <= s.last" [class.pc-sw-otb]="t.index > s.last"></i>{{ t.index <= s.last ? (t.index === s.last && view() === 'month' ? 'Actual + on the books' : 'Actual') : 'On the books' }}<b>{{ fmt(s.va[t.index], mt) }}</b></div>
                }
                @if (s.vl) { <div><i class="pc-sw pc-sw-ly"></i>{{ view() === 'day' ? 'Last year, same weekday' : 'Last year' }}<b>{{ fmt(s.vl[t.index], mt) }}</b></div> }
                @if (s.vab && s.vb) { @let d1 = pct(s.vab[t.index], s.vb[t.index], mt); <div class="pc-tip-var">vs {{ noun() }}@if (part()) { ({{ part() }} with one)}<b [class]="tone(d1)">{{ fmtPct(d1, mt) }}</b></div> }
                @if (s.va && s.vl) { @let d2 = pct(s.va[t.index], s.vl[t.index], mt); <div class="pc-tip-var">vs last year<b [class]="tone(d2)">{{ fmtPct(d2, mt) }}</b></div> }
              </div>
            }
          } @else {
            <p class="pc-loading">{{ dayError() ? 'Could not load the days: try again.' : 'Loading the days…' }}</p>
          }
        </div>
        @if (table() && series(); as s) {
          <div class="pc-month-table pl-table-wrap">
            <table class="pl-table">
              <thead><tr><th>{{ M.title }}</th>@for (l of s.labels; track $index) { <th>{{ l }}</th> }<th>{{ view() === 'day' ? data().months[month()] : 'Year' }}</th></tr></thead>
              <tbody>
                @for (r of numberRows(); track r.name) {
                  <tr [class.fc-sub]="r.variance">
                    <td>{{ r.name }}</td>
                    @for (c of r.cells; track $index) { <td [class]="c.cls">{{ c.text }}</td> }
                    <td [class]="r.total.cls">@if (r.variance) { {{ r.total.text }} } @else { <strong>{{ r.total.text }}</strong> }</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      </div>

      <div class="db-panel pc-props pl-table-wrap">
        <div class="pc-props-head">
          <p><strong>Properties</strong><span class="db-muted ml-1.5">· click to filter the chart, click again to remove; several can be picked</span></p>
          @if (picked().length) { <button type="button" class="pl-link pc-clear" (click)="picked.set([])"><i class="fas fa-times"></i> Show all</button> }
        </div>
        <table class="pl-table pc-table">
          <thead><tr><th></th><th>Property</th><th>Version in force</th><th>Cur.</th><th>{{ label() }} · {{ M.title }}</th><th>Actual + OTB · {{ M.title }}</th><th>vs {{ noun() }}</th><th>Last year · {{ M.title }}</th><th>vs last year</th><th></th></tr></thead>
          <tbody>
            @for (r of propertyRows(); track r.p.id) {
              <tr tabindex="0" [title]="'Filter the chart to ' + r.p.resort" [class.is-picked]="r.picked" [class.is-dim]="picked().length > 0 && !r.picked"
                  [attr.aria-pressed]="r.picked" (click)="toggle(r.p.id)" (keydown.enter)="toggle(r.p.id)" (keydown.space)="$event.preventDefault(); toggle(r.p.id)">
                <td><span class="pc-check" aria-hidden="true"></span></td>
                <td><strong>{{ r.p.resort }}</strong><span class="db-muted ml-2">{{ r.p.name }}</span></td>
                <td class="db-small">@if (r.p.version) { {{ r.p.version }} } @else { <span class="db-muted">none active</span> }</td>
                <td>{{ r.p.currency }}</td>
                <td>{{ fmt(r.vb, mt) }}</td><td>{{ fmt(r.va, mt) }}</td><td [class]="tone(r.d1)">{{ fmtPct(r.d1, mt) }}</td>
                <td>{{ fmt(r.vl, mt) }}</td><td [class]="tone(r.d2)">{{ fmtPct(r.d2, mt) }}</td>
                <td>@if (open()['' + r.p.id]; as o) { <a [appGo]="o" class="pl-link" [title]="'Open this property\\'s ' + noun()" (click)="$event.stopPropagation()">Open <i class="fas fa-chevron-right"></i></a> }</td>
              </tr>
            }
          </tbody>
          <tfoot>
            @let f = foot();
            <tr class="pl-grand">
              <td></td><td>{{ picked().length ? 'Selected · ' : 'Total · ' }}{{ selected().length }} propert{{ selected().length === 1 ? 'y' : 'ies' }}</td><td></td><td>{{ currencies().join(', ') }}</td>
              @if (f) {
                <td>{{ fmt(f.vb, mt) }}</td><td>{{ fmt(f.va, mt) }}</td><td [class]="tone(f.d1)">{{ fmtPct(f.d1, mt) }}</td><td>{{ fmt(f.vl, mt) }}</td><td [class]="tone(f.d2)">{{ fmtPct(f.d2, mt) }}</td>
              } @else {
                <td>different currencies</td><td></td><td></td><td></td><td></td>
              }
              <td></td>
            </tr>
          </tfoot>
        </table>
        @if (noBudget().length) { <p class="db-small db-muted">No active {{ data().year }} {{ noun() }} ({{ noBudget().length }}): {{ noBudget().slice(0, 30).join(', ') }}@if (noBudget().length > 30) { and {{ noBudget().length - 30 }} more}.</p> }
      </div>
    </div>`,
})
export class PlanChart {
  private http = inject(HttpClient);
  private theme = inject(ThemeService);
  readonly data = input.required<ChartData>();
  readonly label = input('Budget');
  readonly noun = input('budget');
  readonly daysUrl = input.required<string>();
  readonly open = input<Record<string, Link>>({});
  readonly noBudget = input<string[]>([]);

  readonly monthNames = MONTH_NAMES;
  readonly fmt = fmt;
  readonly fmtPct = fmtPct;
  readonly pct = pct;
  readonly tone = tone;

  readonly metric = signal<Metric>('revenue');
  readonly picked = signal<number[]>([]);
  readonly table = signal(false);
  readonly view = signal<'month' | 'day'>('month');
  /** The month of the day view: the as-of month when it is in the year shown. */
  readonly month = linkedSignal(() => { const a = this.data().as_of, y = this.data().year;
    return a && +a.slice(0, 4) === y ? +a.slice(5, 7) - 1 : 0; });
  readonly tip = signal<{ index: number; x: number; width: number } | null>(null);
  private readonly days = signal<Record<number, DayData | 'loading' | 'error'>>({});
  readonly dayError = computed(() => this.days()[this.month()] === 'error');

  private readonly asOf = computed(() => { const a = this.data().as_of; return a ? new Date(a + 'T00:00:00') : null; });
  readonly meta = computed(() => METRICS[this.metric()]);
  readonly selected = computed(() => {
    const ps = this.data().properties, p = new Set(this.picked());
    return p.size ? ps.filter(x => p.has(x.id)) : ps;
  });
  private readonly budgeted = computed(() => this.selected().filter(p => p.budget));
  /** Some properties with actuals have no plan: then the plan is compared with those that have one only. */
  readonly part = computed(() => { const b = this.budgeted().length; return b > 0 && b < this.selected().length ? b : 0; });
  readonly currencies = computed(() => [...new Set(this.selected().map(p => p.currency))].sort());
  private readonly yearSums = computed(() => {
    const list = this.selected();
    return { b: sum(list.map(p => p.budget), 12), a: sum(list.map(p => p.actual), 12), l: sum(list.map(p => p.ly), 12),
             ab: sum(this.budgeted().map(p => p.actual), 12) };
  });

  readonly cards = computed(() => {
    const { b, a, l, ab } = this.yearSums(), part = this.part();
    return (Object.keys(METRICS) as Metric[]).map(metric => {
      const vb = value(total(b), metric), va = value(total(a), metric), vl = value(total(l), metric), vab = value(total(ab), metric);
      return { metric, title: METRICS[metric].title, main: fmt(vb !== null ? vb : va, metric), hasPlan: vb !== null,
               actual: fmt(part ? vab : va, metric), var: pct(vab, vb, metric), ly: fmt(vl, metric) };
    });
  });

  readonly propertyRows = computed(() => {
    const m = this.metric(), p = new Set(this.picked());
    return this.data().properties.map(x => {
      const vb = value(total(x.budget), m), va = value(total(x.actual), m), vl = value(total(x.ly), m);
      return { p: x, picked: p.has(x.id), vb, va, vl, d1: pct(va, vb, m), d2: pct(va, vl, m) };
    });
  });

  /** The table's total line; null when money of several currencies would be added. */
  readonly foot = computed(() => {
    const m = this.metric();
    if (METRICS[m].unit === 'money' && this.currencies().length > 1) return null;
    const { b, a, l, ab } = this.yearSums();
    const vb = value(total(b), m), va = value(total(a), m), vl = value(total(l), m), vab = value(total(ab), m);
    return { vb, va, vl, d1: pct(vab, vb, m), d2: pct(va, vl, m) };
  });

  readonly subtitle = computed(() => {
    const list = this.selected(), part = this.part(), as = this.asOf();
    return (this.picked().length ? list.map(p => p.resort).join(', ') : `All ${list.length} propert${list.length === 1 ? 'y' : 'ies'}`) +
      (this.meta().unit === 'money' ? ' · ' + this.currencies().join(', ') : '') +
      (part ? ` · ${this.label()} for ${part} of ${list.length}: compared with those only` : '') +
      (as ? ' · actual to ' + as.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) + ', on the books after' : '');
  });

  /** The chart's buckets for the current view and measure: the 12 months, or the days of one month (null while
   *  those are loading). */
  readonly series = computed(() => {
    const D = this.data(), m = this.metric(), list = this.selected(), budgeted = this.budgeted();
    let n: number, weekdays: number[] | null = null, pick: (p: ChartProperty, k: Kind) => T[] | null | undefined, labels: string[];
    if (this.view() === 'day') {
      const dd = this.days()[this.month()];
      if (!dd || typeof dd === 'string') return null;
      n = dd.days; weekdays = dd.weekdays;
      labels = Array.from({ length: n }, (_, i) => String(i + 1));
      pick = (p, k) => dd.properties[p.id]?.[k];
    } else {
      n = 12; labels = D.months;
      pick = (p, k) => p[k];
    }
    const b = sum(list.map(p => pick(p, 'budget')), n), a = sum(list.map(p => pick(p, 'actual')), n), l = sum(list.map(p => pick(p, 'ly')), n);
    const ab = sum(budgeted.map(p => pick(p, 'actual')), n);
    const vals = (x: T[] | null) => x ? x.map(t => value(t, m)) : null;
    return { n, labels, weekdays, b, a, l, ab, vb: vals(b), va: vals(a), vl: vals(l), vab: vals(ab), last: this.lastActual(n) };
  });

  readonly numberRows = computed(() => {
    const s = this.series(), m = this.metric(), noun = this.noun(), part = this.part(), isDay = this.view() === 'day';
    if (!s) return [];
    type Cell = { text: string; cls: string };
    const rows: { name: string; cells: Cell[]; total: Cell; variance: boolean }[] = [];
    const plain = (name: string, v: (number | null)[] | null, ms: T[] | null) => {
      if (v) rows.push({ name, variance: false, cells: v.map(x => ({ text: fmt(x, m), cls: '' })), total: { text: fmt(value(total(ms), m), m), cls: '' } });
    };
    const vary = (name: string, a: (number | null)[] | null, b: (number | null)[] | null, ma: T[] | null, mb: T[] | null) => {
      if (!a || !b) return;
      const dy = pct(value(total(ma), m), value(total(mb), m), m);
      rows.push({ name, variance: true, cells: a.map((x, i) => { const d = pct(x, b[i], m); return { text: fmtPct(d, m), cls: tone(d) }; }),
                  total: { text: fmtPct(dy, m), cls: tone(dy) } });
    };
    plain(this.label(), s.vb, s.b);
    plain('Actual + on the books', s.va, s.a);
    vary('vs ' + noun + (part ? ` (${part} with one)` : ''), s.vab, s.vb, s.ab, s.b);
    plain(isDay ? 'Last year (same weekday)' : 'Last year', s.vl, s.l);
    vary('vs last year', s.va, s.vl, s.a, s.l);
    return rows;
  });

  readonly config = computed<ChartConfiguration>(() => {
    const s = this.series()!, m = this.metric(), isDay = this.view() === 'day';
    const dark = this.theme.dark();
    const grid = cssVar(dark ? '--neutral-800' : '--neutral-100'), shade = dark ? 'rgba(255,255,255,.03)' : cssVar('--neutral-50'), axis = cssVar('--neutral-400'), last = s.last, n = s.n;
    const accent600 = cssVar('--accent-600');
    const bg = dark ? cssVar('--neutral-900', '#13212e') : '#fff';
    const r = isDay ? 2.2 : 3;
    const datasets: ChartConfiguration['data']['datasets'] = [];
    if (s.vb) datasets.push({ type: 'line', label: this.label(), data: s.vb, order: 2, borderColor: accent600, borderWidth: 2.5, pointRadius: r,
                              pointBackgroundColor: accent600, pointBorderColor: bg, pointBorderWidth: 1.5, tension: .25 });
    if (s.vl) datasets.push({ type: 'line', label: 'Last year', data: s.vl, order: 3, borderColor: axis, borderWidth: 2, pointRadius: r,
                              pointBackgroundColor: axis, pointBorderColor: bg, pointBorderWidth: 1.5, tension: .25, spanGaps: false });
    if (s.va) datasets.push({ type: 'line', label: 'Actual + on the books', data: s.va, order: 1, borderColor: TEAL, borderWidth: 2.5,
                              pointRadius: r, pointBorderWidth: 2, pointBorderColor: TEAL, tension: .25,
                              pointBackgroundColor: (c: { dataIndex: number }) => c.dataIndex <= last ? TEAL : bg,
                              segment: { borderDash: (c: { p1DataIndex: number }) => c.p1DataIndex > last ? [6, 5] : undefined } });
    return {
      type: 'line',
      data: { labels: s.labels, datasets },
      plugins: [bands as Plugin],
      options: {
        animation: { duration: 350 },
        interaction: { mode: 'index', intersect: false },
        scales: {
          x: { offset: true, grid: { display: false }, border: { display: false },
               ticks: { color: c => s.weekdays && s.weekdays[c.index] >= 5 ? '#0f766e' : axis, font: { size: 11 }, maxRotation: 0, autoSkip: true, autoSkipPadding: 6 } },
          y: { beginAtZero: true, grace: '5%', grid: { color: grid }, border: { display: false },
               ticks: { color: axis, font: { size: 11 }, maxTicksLimit: 6, callback: v => fmt(+v, m, true) } },
        },
        plugins: {
          legend: { display: false }, tooltip: { enabled: false },
          planBands: { from: this.asOf() && last < n - 1 ? last + 1 : -1, weekend: s.weekdays ? s.weekdays.map(w => w >= 5) : [],
                       future: shade, weekendFill: shade, note: axis,
                       hover: accent600 },
        } as never,
      },
    };
  });

  /** Index of the last bucket with actuals (after it: on the books). */
  private lastActual(n: number): number {
    if (this.view() === 'month') return this.data().last_actual;
    const as = this.asOf(), year = this.data().year, month = this.month();
    if (!as) return -1;
    const y = as.getFullYear(), m = as.getMonth();
    if (y > year || (y === year && m > month)) return n - 1;
    if (y < year || m < month) return -1;
    return as.getDate() - 1;
  }

  bucketName(i: number): string {
    const D = this.data();
    if (this.view() === 'month') return `${D.months[i]} ${D.year}`;
    const dd = this.days()[this.month()] as DayData;
    return `${WD[dd.weekdays[i]]} ${i + 1} ${D.months[this.month()]} ${D.year}`;
  }

  toggle(id: number) {
    const p = new Set(this.picked());
    if (p.has(id)) p.delete(id); else p.add(id);
    this.picked.set(p.size === this.data().properties.length ? [] : [...p]);
  }

  pickColumn(i: number) { if (this.view() === 'month') { this.tip.set(null); this.showDays(i); } }

  /** Switch to one month by day, fetching it once (budget:trend-days / forecast:trend-days). */
  showDays(month: number) {
    month = Math.min(11, Math.max(0, month));
    this.tip.set(null);
    this.month.set(month);
    this.view.set('day');
    const have = this.days()[month];
    if (have && have !== 'error') return;
    this.days.update(d => ({ ...d, [month]: 'loading' }));
    this.http.get<DayData>(this.daysUrl(), { params: { year: this.data().year, month: month + 1 }, headers: { Accept: 'application/json' } }).subscribe({
      next: d => this.days.update(x => ({ ...x, [month]: d })),
      error: () => this.days.update(x => ({ ...x, [month]: 'error' })),
    });
  }
}
