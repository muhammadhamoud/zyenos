import { Component, ElementRef, effect, inject, input, signal, untracked, viewChild } from '@angular/core';
import { Router } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { PageHeading } from '../../core/page-heading';
import { GoLink } from '../../shared/go-link';
import { askConfirm } from '../../shared/confirm';
import { EditorFrame, Grid, PlanKind, PlanningApi } from './planning.api';
import { Snackbar } from '../../shared/snackbar';

type Fmt = 'nights' | 'revenue' | 'adr' | 'pct';
interface Line {
  id: string; t: 'cell' | 'group' | 'total'; key?: string; metric?: string; fmt?: Fmt; code?: string; label: string; sub?: string;
  vals: (number | null)[]; dflt?: boolean[]; total?: number | null; editable?: boolean; title?: string; cls: string;
  /** Columns of this line that cannot change (an actual update: months that have not started). */
  closed?: boolean[];
}
interface Edit { i: number; c: number; text: string; all: boolean; }
interface Sel { r0: number; c0: number; r1: number; c1: number; }

const LABEL: Record<string, string> = { nights: 'Room nights', revenue: 'Room revenue', adr: 'ADR' };
const sum = (a: (number | null | undefined)[]) => a.reduce<number>((x, y) => x + (y || 0), 0);

/** The editor of a version (templates/planning/budget/editor.html, its Alpine budgetGrid ported as it is): one property's
 *  figures as a spreadsheet, by month or by the days of a month. Click and type, drag or Shift+click to select, paste
 *  from Excel, Delete to clear, adjust by a %, more currencies. Every change posts to the Django grid endpoint
 *  (budget:grid / forecast:grid), which answers the new grid. */
@Component({
  selector: 'app-plan-editor',
  imports: [GoLink],
  host: { '(window:mouseup)': 'drag = false' },
  template: `
    @let f = frame();
    @if (f) {
    <div class="db" [attr.data-rev]="rev()">
      <div class="db-head">
        <div class="db-head-text">
          <p class="db-scope"><i class="fas fa-table"></i> {{ f.version.name }} <span class="db-muted">· {{ f.version.year }} · {{ f.property?.name || 'no property' }}</span>
            <span [class]="'dm-chip ' + tone(f.version.status)">{{ f.version.status_display }}</span></p>
          <div class="db-sub guide-line">
            <span>{{ brief() }}</span>@if (!f.can_edit) { · read only}
            <span class="guide-tip" tabindex="0" aria-label="How this editor works">
              <i class="fas fa-question-circle"></i>
              <span class="guide-pop" role="tooltip">
                <strong>How it works</strong>
                <span class="guide-pop-lead">{{ subtitle() }}</span>
                @if (f.can_edit && f.plan.is_actual) {
                  <ul>
                    <li>Click a cell and type; drag or <kbd>Shift</kbd>+click to select a block.</li>
                    <li>Paste a block from Excel; <kbd>Delete</kbd> clears the selection.</li>
                    <li>Amounts only, + or −: what to add to or take from the month's actual total revenue.</li>
                    <li>Greyed months have not started yet: they open when they start.</li>
                  </ul>
                } @else if (f.can_edit) {
                  <ul>
                    <li>Click a cell and type; drag or <kbd>Shift</kbd>+click to select a block.</li>
                    <li>Paste a block from Excel; <kbd>Delete</kbd> clears the selection.</li>
                    <li>Room nights changed: the ADR is kept.</li>
                    <li>Revenue changed: the room nights are kept.</li>
                    <li>ADR changed: revenue = room nights × ADR.</li>
                  </ul>
                } @else { <span>Read only: this version is {{ f.version.status_display.toLowerCase() }}.</span> }
              </span>
            </span>
          </div>
        </div>
        <div class="db-periods">
          @if (f.properties.length > 1) {
            <select class="pl-inline" aria-label="Property" (change)="pickProperty($any($event.target).value)">
              @for (p of f.properties; track p.id) { <option [value]="p.id" [selected]="p.id === f.property?.id">{{ p.resort }} · {{ p.name }}</option> }
            </select>
          }
          @if (g) {
            <span class="pl-currency">
              <select aria-label="Currency" class="pl-month-pick" title="Currency of the revenue shown" (change)="currency = $any($event.target).value; changeCurrency()">
                @for (c of g.currencies; track c) { <option [value]="c" [selected]="c === currency">{{ c }}{{ c === g.base_currency ? ' (own)' : '' }}</option> }
              </select>
              @if (f.can_edit) {
                <button type="button" class="btn btn-ghost btn-sm" (click)="addCur.open = !addCur.open" [title]="'Hold this property\\'s ' + f.plan.noun + ' in another currency too'"><i class="fas fa-plus"></i> Currency</button>
                @if (g.currencies.length > 1 && currency !== g.base_currency) { <button type="button" class="btn btn-ghost btn-sm" (click)="removeCurrency()" title="Remove this currency's figures"><i class="fas fa-trash"></i></button> }
              }
            </span>
          }
          @if (!f.plan.is_actual) {
          <select aria-label="Months or days" class="pl-month-pick" (change)="month = +$any($event.target).value; changeMonth()">
            <option value="0" [selected]="month === 0">Months of {{ f.version.year }}</option>
            @for (m of f.month_names; track $index) { <option [value]="$index + 1" [selected]="month === $index + 1">Days of {{ m }}</option> }
          </select>
          <nav class="db-seg" aria-label="Measure">
            @for (x of views; track x[0]) { <button type="button" (click)="setView(x[0])" [class.is-active]="view === x[0]">{{ x[1] }}</button> }
          </nav>
          }
          <a [appGo]="f.version.open" class="btn btn-secondary btn-sm">Back to version</a>
        </div>
      </div>


      @if (f.can_edit && addCur.open) {
        <form class="pl-form pl-adjust" (submit)="$event.preventDefault(); addCurrency()">
          <strong>Add a currency</strong>
          <label>Code <input type="text" maxlength="3" placeholder="USD" required class="pl-code-input" [value]="addCur.code" (input)="addCur.code = $any($event.target).value.toUpperCase(); $any($event.target).value = addCur.code"></label>
          <label>from <select (change)="addCur.source = $any($event.target).value">@for (c of presentCurrencies(); track c) { <option [value]="c" [selected]="c === addCur.source">{{ c }}</option> }</select></label>
          <label>at <input type="number" step="any" min="0" placeholder="0.2723" required [value]="addCur.rate" (input)="addCur.rate = $any($event.target).value"> <span>{{ (addCur.code || '…') + ' per ' + (addCur.source || '…') }}</span></label>
          <button type="submit" class="btn btn-primary btn-sm" [disabled]="saving">Add</button>
          <button type="button" class="btn btn-ghost btn-sm" (click)="addCur.open = false">Cancel</button>
          <span class="db-muted db-small">Revenue is converted at the rate (then change any cell); room nights and rooms available are the same in every currency.</span>
        </form>
      }

      @if (f.can_edit) {
        <form class="pl-form pl-adjust" (submit)="$event.preventDefault(); adjust()">
          <strong>Adjust</strong>
          @if (f.plan.is_actual) { <span>the amounts</span> }
          @else {
          <select aria-label="Measure" (change)="adj.metric = $any($event.target).value">
            @for (m of adjMetrics; track m[0]) { <option [value]="m[0]" [selected]="adj.metric === m[0]">{{ m[1] }}</option> }
          </select>
          }
          <label>by <input type="number" step="0.1" placeholder="+5 or -10" required [value]="adj.percent" (input)="adj.percent = $any($event.target).value"> %</label>
          <label>for <select (change)="adj.row = $any($event.target).value"><option value="">every line</option>
            @for (r of g?.rows ?? []; track r.key) { <option [value]="r.key" [selected]="adj.row === r.key">{{ r.code }} · {{ r.name }}</option> }</select></label>
          <label>in <select (change)="adj.month = $any($event.target).value"><option value="">every month</option>
            @for (m of f.month_names; track $index) { <option [value]="'' + ($index + 1)" [selected]="adj.month === '' + ($index + 1)">{{ m }}</option> }</select></label>
          <button type="submit" class="btn btn-secondary btn-sm" [disabled]="saving">Apply</button>
          <span class="db-muted db-small">A negative % takes some out.</span>
        </form>
      }

      <div #wrap class="db-panel pl-grid-wrap" tabindex="0" (keydown)="key($event)" (paste)="paste($event)" (copy)="copy($event)"
           [attr.aria-label]="f.plan.label + ' table: arrow keys to move, type to change a value'">
        @if (!g) { <p class="db-empty">Loading…</p> }
        @else {
          <table class="pl-table pl-grid pl-sheet" [class.is-saving]="saving" [class.is-all]="view === 'all'">
            <thead><tr>
              <th class="pl-sticky">Line</th>
              @for (m of g.months; track $index) { <th [class.is-wkend]="g.weekend[$index]">{{ m }}</th> }
              <th>{{ g.month ? 'Month' : 'Year' }}</th>
            </tr></thead>
            <tbody>
              @for (ln of L; track ln.id; let i = $index) {
                <tr [class]="ln.cls">
                  <td class="pl-sticky" [title]="ln.title || ''">
                    @if (ln.code) { <span class="pl-code">{{ ln.code }}</span> } <span>{{ ln.label }}</span>
                    @if (ln.sub) { <em class="pl-measure">{{ ln.sub }}</em> }
                  </td>
                  @if (ln.t === 'group') { <td class="pl-group-fill" [attr.colspan]="g.months.length + 1"></td> }
                  @else {
                    @for (v of ln.vals; track c; let c = $index) {
                      <td [class]="cellCls(i, c, ln)" [attr.data-cell]="i + '-' + c"
                          [attr.title]="ln.closed && ln.closed[c] ? 'This month has not started: no actuals to adjust yet' : ln.dflt && ln.dflt[c] ? (g.month ? 'Actual rooms' : 'Actual rooms × days') + ': type to set the ' + f.plan.noun + '’s own' : null"
                          (mousedown)="down(i, c, $event)" (mouseover)="over(i, c)" (dblclick)="startEdit(i, c, null)">
                        @if (isEd(i, c)) {
                          <input type="text" inputmode="decimal" class="pl-cell-input" [value]="ed!.text" (input)="ed!.text = $any($event.target).value"
                                 (keydown)="$event.stopPropagation(); editKey($event)" (blur)="commit(0, 0)" (mousedown)="$event.stopPropagation()">
                        } @else { <span>{{ fmt(v, ln.fmt) }}</span> }
                      </td>
                    }
                    <td class="pl-total">{{ fmt(ln.total, ln.fmt) }}</td>
                  }
                </tr>
              }
            </tbody>
          </table>
        }
      </div>
      @if (g) {
        <div class="pl-statusbar">
          @if (saving) { <span><i class="fas fa-circle-notch fa-spin"></i> Saving…</span> }
          @else if (saved) { <span>{{ saved }}</span> }
          @if (stats(); as s) { @if (s.count > 1) {
            <span class="pl-stats">Sum <strong>{{ fmt(s.sum, 'revenue') }}</strong> · Average <strong>{{ fmt(s.avg, 'adr') }}</strong> · Count <strong>{{ s.count }}</strong></span>
          } }
        </div>
      }
    </div>
    }`,
})
export class PlanEditorPage {
  private api = inject(PlanningApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  private host = inject(ElementRef<HTMLElement>);
  private wrap = viewChild<ElementRef<HTMLElement>>('wrap');
  readonly kind = input<PlanKind>('budget');
  readonly id = input<string>('');
  readonly property = input<string>();
  readonly frame = signal<EditorFrame | null>(null);
  /** Bumped after every change from the server, so the view redraws (the state below is plain fields, as in Alpine). */
  readonly rev = signal(0);
  readonly views: [string, string][] = [['nights', 'Room nights'], ['revenue', 'Room revenue'], ['adr', 'ADR'], ['all', 'All']];
  readonly adjMetrics: [string, string][] = [['nights', 'room nights'], ['revenue', 'room revenue'], ['adr', 'ADR'], ['capacity', 'rooms available']];

  month = 0; currency = ''; addCur = { open: false, code: '', rate: '', source: '' };
  private snack = inject(Snackbar);
  g: Grid | null = null; L: Line[] = []; view = 'nights'; saving = false; saved = ''; drag = false;
  sel: Sel | null = null; cur: { i: number; c: number } | null = null; ed: Edit | null = null;
  private chain: Promise<unknown> = Promise.resolve();
  adj = { metric: 'nights', percent: '', row: '', month: '' };

  constructor() {
    effect(() => {
      const kind = this.kind(), id = +this.id(), property = this.property();
      untracked(() => this.api.editor(kind, id, property ? { property } : {}).subscribe(f => {
        this.frame.set(f);
        this.heading.set(f.version.name, `${f.plan.label} ${f.version.year} · editor`);
        this.g = null; this.L = []; this.sel = this.cur = this.ed = null; this.currency = '';
        this.addCur = { open: false, code: '', rate: '', source: '' };
        if (f.plan.is_actual) { this.view = 'revenue'; this.month = 0; this.adj.metric = 'revenue'; }
        if (f.property) this.load();
      }));
    });
  }

  private touch() { this.rev.update(n => n + 1); }
  tone(s: string) { return s === 'draft' ? 'tone-idle' : s === 'approved' ? 'tone-info' : 'tone-soft'; }
  pickProperty(id: string) { this.router.navigate([], { queryParams: { property: id } }); }
  private query(): Record<string, string> {
    const q: Record<string, string> = { property: String(this.frame()!.property!.id) };
    if (this.month) q['month'] = String(this.month);
    if (this.currency) q['currency'] = this.currency;
    return q;
  }
  presentCurrencies() { const g = this.g; return g ? g.currencies.filter(x => (g.present ?? []).includes(x)) : []; }
  changeCurrency() { this.ed = null; this.load(); }

  addCurrency() {
    const code = (this.addCur.code || '').trim().toUpperCase();
    const body = { op: 'add_currency', code, rate: this.addCur.rate, source: this.addCur.source || this.currency };
    this.chain = this.chain.then(() => this.post(body)).then(ok => {
      if (ok) { this.currency = code; this.addCur = { open: false, code: '', rate: '', source: '' }; this.saved = `Added ${code}: revenue converted, nights as they are.`; this.touch(); }
    });
  }

  async removeCurrency() {
    const code = this.currency;
    if (!(await askConfirm({ title: `Remove ${code}?`, message: `All ${code} figures of this property are removed from this version. The other currencies stay as they are.`,
                             ok: 'Remove', tone: 'danger' }))) return;
    this.chain = this.chain.then(() => this.post({ op: 'remove_currency', code })).then(ok => { if (ok) { this.saved = `${code} removed.`; this.touch(); } });
  }

  nc() { return this.g ? this.g.months.length : 12; }
  private at(c: number) { return this.month ? { month: this.month, day: c + 1 } : { month: c + 1 }; }
  changeMonth() { this.ed = null; this.sel = this.cur = null; this.adj.month = this.month ? String(this.month) : ''; this.g = null; this.load(); }

  brief() {
    const g = this.g;
    if (!g) return '';
    if (g.kind === 'actual') {
      const open = g.open.filter(Boolean).length;
      return `Amounts in ${g.currency}` + (g.currencies.length > 1 ? ` (also ${g.currencies.filter(c => c !== g.currency).join(', ')})` : '')
        + ` · by month · ${open === 12 ? 'every month open' : open + ' of 12 months open'}`;
    }
    const by = g.granularity === 'day' ? `by day (${g.phasing})` : g.granularity === 'month' ? 'by month' : 'no figures yet';
    return `Revenue in ${g.currency}` + (g.currencies.length > 1 ? ` (also ${g.currencies.filter(c => c !== g.currency).join(', ')})` : '') + ` · ${by}`;
  }

  subtitle() {
    const g = this.g, plan = this.frame()!.plan;
    if (!g) return '';
    if (g.kind === 'actual') return `Adjustments to the actuals in ${g.currency}, by month: service charges, adjustment, rebate and hedge, `
      + 'added to (or, when negative, taken from) the actual total revenue. Only months that have started can change.';
    let t = (g.currencies.length > 1 ? `Revenue in ${g.currency}; room nights and rooms available are the same in ${g.currencies.join(', ')}. ` : `Revenue in ${g.currency}. `)
      + (g.granularity === 'day' ? `${plan.label} by day (${g.phasing}): a month is the sum of its days; a change to a month is spread over its days in proportion.`
        : g.granularity === 'month' ? `${plan.label} by month.` : 'No figures yet: what you type is saved by month' + (this.month ? ' (by day in this view).' : '.'));
    if (this.month && g.granularity === 'month') t += ` The days show an even spread; changing a day turns this property into a ${plan.noun} by day (spread evenly first).`;
    return t;
  }

  private load() {
    this.api.grid(this.frame()!.grid, this.query()).subscribe({
      next: data => this.take(data),
      error: (e: HttpErrorResponse) => { this.snack.error(e.error?.error || `Could not load the ${this.frame()!.plan.noun}.`); this.touch(); },
    });
  }

  private take(data: Grid) {
    data.present = data.currencies.slice();
    this.g = data; this.currency = data.currency;
    if (!this.addCur.source) this.addCur.source = data.currency;
    this.build();
    this.touch();
  }

  setView(v: string) { this.view = v; if (v !== 'all') this.adj.metric = v; this.ed = null; this.build(); this.sel = this.cur = null; }

  // ---------------------------------------------------------------- lines shown
  private build() {
    const g = this.g!, v = this.view, L: Line[] = [], ed = this.frame()!.can_edit;
    const val = (c: [number, number], m: string) => m === 'nights' ? c[0] : m === 'revenue' ? c[1] : (c[0] ? c[1] / c[0] : null);
    const tot = (cells: [number, number][], m: string) => {
      const n = sum(cells.map(c => c[0])), r = sum(cells.map(c => c[1]));
      return m === 'nights' ? n : m === 'revenue' ? r : (n ? r / n : null);
    };
    if (g.kind === 'actual') { this.L = this.actualLines(g, ed); return; }
    const capKnown = g.capacity.every(x => x !== null);
    L.push({ id: 'cap', t: 'cell', key: 'x:capacity', metric: 'capacity', fmt: 'nights', code: 'CAPACITY', label: 'Rooms available',
             sub: 'room nights', vals: g.capacity.slice(), dflt: g.capacity_set.map(x => !x), total: capKnown ? sum(g.capacity) : null,
             editable: ed, cls: 'is-cap' });
    const metrics = v === 'all' ? ['nights', 'adr', 'revenue'] : [v];
    let grp: string | null = null;
    for (const row of g.rows) {
      if (row.kind === 'extra' && v !== 'revenue' && v !== 'all') continue;
      if (row.group !== grp) { grp = row.group; L.push({ id: 'g:' + grp, t: 'group', label: grp, vals: [], cls: 'pl-group' }); }
      if (row.kind === 'extra') {
        L.push({ id: row.key, t: 'cell', key: row.key, metric: 'revenue', fmt: 'revenue', code: row.code, label: row.name,
                 sub: v === 'all' ? 'Amount' : '', vals: row.cells.map(c => c[1]), total: sum(row.cells.map(c => c[1])), editable: ed, cls: 'is-extra' });
        continue;
      }
      metrics.forEach((m, k) => L.push({
        id: row.key + ':' + m, t: 'cell', key: row.key, metric: m, fmt: m as Fmt, code: k ? '' : row.code, label: k ? '' : row.name,
        sub: v === 'all' ? LABEL[m] : '', vals: row.cells.map(c => val(c, m)), total: tot(row.cells, m), editable: ed,
        title: row.at_hand === false ? 'No longer mapped to a market code' : '',
        cls: [k ? 'is-sub' : '', v === 'all' && k === metrics.length - 1 ? 'is-last' : ''].join(' '),
      }));
    }
    const room = g.room, cap = g.capacity, capT = capKnown ? sum(cap) : 0;
    const nT = sum(room.map(c => c[0])), rT = sum(room.map(c => c[1]));
    const T: Record<string, { label: string; fmt: Fmt; vals: (number | null)[]; total: number | null; cls?: string }> = {
      nights: { label: 'Room nights', fmt: 'nights', vals: room.map(c => c[0]), total: nT },
      occ: { label: 'Occupancy', fmt: 'pct', vals: room.map((c, m) => cap[m] ? 100 * c[0] / cap[m]! : null), total: capT ? 100 * nT / capT : null },
      adr: { label: 'ADR', fmt: 'adr', vals: room.map(c => c[0] ? c[1] / c[0] : null), total: nT ? rT / nT : null },
      revenue: { label: 'Room revenue', fmt: 'revenue', vals: room.map(c => c[1]), total: rT },
      revpar: { label: 'RevPAR', fmt: 'adr', vals: room.map((c, m) => cap[m] ? c[1] / cap[m]! : null), total: capT ? rT / capT : null },
      extra: { label: 'Extra lines', fmt: 'revenue', vals: g.extra, total: sum(g.extra) },
      total: { label: 'Total revenue', fmt: 'revenue', vals: g.total_revenue, total: sum(g.total_revenue), cls: 'pl-grand' },
    };
    const show = ({ nights: ['nights', 'occ'], revenue: ['revenue', 'extra', 'total'], adr: ['adr', 'revpar'],
                    all: ['nights', 'occ', 'adr', 'revenue', 'revpar', 'extra', 'total'] } as Record<string, string[]>)[v];
    L.push({ id: 'g:totals', t: 'group', label: 'Totals', vals: [], cls: 'pl-group' });
    show.forEach(k => L.push({ id: 't:' + k, t: 'total', ...T[k], cls: 'is-total ' + (T[k].cls || '') }));
    this.L = L;
  }

  /** An actual update: the four extra lines (amounts), closed months read-only, and the month's total adjustment. */
  private actualLines(g: Grid, ed: boolean): Line[] {
    const closed = g.open.map(o => !o);
    const L: Line[] = [{ id: 'g:extra', t: 'group', label: 'Adjustments', vals: [], cls: 'pl-group' }];
    for (const row of g.rows) {
      const vals = row.cells.map(c => c[1]);
      L.push({ id: row.key, t: 'cell', key: row.key, metric: 'revenue', fmt: 'revenue', code: row.code, label: row.name,
               vals, total: sum(vals), editable: ed, closed, cls: 'is-extra' });
    }
    L.push({ id: 'g:totals', t: 'group', label: 'Totals', vals: [], cls: 'pl-group' });
    L.push({ id: 't:extra', t: 'total', label: 'Total adjustment', fmt: 'revenue', vals: g.extra, total: sum(g.extra), cls: 'is-total pl-grand' });
    return L;
  }

  // ---------------------------------------------------------------- display
  fmt(v: number | null | undefined, f?: Fmt) {
    if (v === null || v === undefined || Number.isNaN(v)) return '–';
    if (f === 'pct') return Number(v).toFixed(1) + '%';
    const d = f === 'adr' ? 2 : 0;
    return Number(v).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  private raw(v: number | null | undefined, f?: Fmt) {
    if (v === null || v === undefined) return '';
    return f === 'adr' ? Number(v).toFixed(2) : String(Math.round(Number(v) * 100) / 100);
  }
  private isCell(i: number) { return !!this.L[i] && this.L[i].t === 'cell'; }
  private rect(): Sel | null {
    if (!this.sel) return null;
    const s = this.sel;
    return { r0: Math.min(s.r0, s.r1), r1: Math.max(s.r0, s.r1), c0: Math.min(s.c0, s.c1), c1: Math.max(s.c0, s.c1) };
  }
  private isSel(i: number, c: number) { const r = this.rect(); return !!r && i >= r.r0 && i <= r.r1 && c >= r.c0 && c <= r.c1 && this.isCell(i); }
  isEd(i: number, c: number) { return !!this.ed && this.ed.i === i && this.ed.c === c; }
  cellCls(i: number, c: number, ln: Line) {
    return [this.isSel(i, c) && 'is-sel', this.cur && this.cur.i === i && this.cur.c === c && 'is-cur',
            (ln.t !== 'cell' || !ln.editable || (ln.closed && ln.closed[c])) && 'is-ro', ln.dflt && ln.dflt[c] && 'is-dflt', ln.t === 'cell' && 'pl-cell',
            this.g && this.g.weekend[c] && 'is-wkend'].filter(Boolean).join(' ');
  }
  private selected(): [number, number][] {
    const r = this.rect(), out: [number, number][] = [];
    if (!r) return out;
    for (let i = r.r0; i <= r.r1; i++) if (this.isCell(i)) for (let c = r.c0; c <= r.c1; c++) out.push([i, c]);
    return out;
  }
  stats() {
    const vals = this.selected().map(([i, c]) => this.L[i].vals[c]).filter(v => v !== null && v !== undefined) as number[];
    const s = sum(vals);
    return { count: vals.length, sum: s, avg: vals.length ? s / vals.length : null };
  }

  // ---------------------------------------------------------------- selection
  private focusGrid() { this.wrap()?.nativeElement.focus({ preventScroll: true }); }
  private focusInput() {
    setTimeout(() => {
      const el = this.host.nativeElement.querySelector('.pl-cell-input') as HTMLInputElement | null;
      if (!el || !this.ed) return;
      el.focus();
      if (this.ed.all) el.select(); else el.setSelectionRange(el.value.length, el.value.length);
    });
  }
  private select(i: number, c: number, extend = false) {
    if (!this.isCell(i)) return;
    if (extend && this.sel) { this.sel.r1 = i; this.sel.c1 = c; }
    else this.sel = { r0: i, c0: c, r1: i, c1: c };
    this.cur = { i, c };
    setTimeout(() => this.host.nativeElement.querySelector(`[data-cell="${i}-${c}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' }));
  }
  down(i: number, c: number, e: MouseEvent) {
    if (e.button !== 0) return;
    e.preventDefault();
    if (this.ed) this.commit(0, 0);
    this.select(i, c, e.shiftKey);
    this.drag = true;
    this.focusGrid();
  }
  over(i: number, c: number) { if (this.drag && this.sel && this.isCell(i)) { this.sel.r1 = i; this.sel.c1 = c; } }
  private step(i: number, d: number) {
    let j = i + d;
    while (j >= 0 && j < this.L.length && !this.isCell(j)) j += d;
    return j >= 0 && j < this.L.length ? j : i;
  }
  private move(di: number, dc: number, extend: boolean) {
    if (!this.cur) { const first = this.L.findIndex(l => l.t === 'cell'); if (first >= 0) this.select(first, 0); return; }
    const base = extend && this.sel ? { i: this.sel.r1, c: this.sel.c1 } : this.cur;
    const i = di ? this.step(base.i, di) : base.i;
    const c = Math.max(0, Math.min(this.nc() - 1, base.c + dc));
    if (extend) { this.sel!.r1 = i; this.sel!.c1 = c; } else this.select(i, c);
  }
  key(e: KeyboardEvent) {
    if (!this.g) return;
    const ctrl = e.ctrlKey || e.metaKey;
    if (this.ed) {
      // the cell's input is not focused yet (it appears on the next tick): keep fast typing
      if (document.activeElement?.classList.contains('pl-cell-input')) return;
      if (e.key.length === 1 && !ctrl && !e.altKey) { e.preventDefault(); this.ed.text += e.key; this.ed.all = false; }
      else if (e.key === 'Enter' || e.key === 'Tab') { e.preventDefault(); this.commit(e.key === 'Enter' ? (e.shiftKey ? -1 : 1) : 0, e.key === 'Tab' ? (e.shiftKey ? -1 : 1) : 0); }
      else if (e.key === 'Escape') { e.preventDefault(); this.ed = null; }
      return;
    }
    const arrows: Record<string, [number, number]> = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
    if (arrows[e.key]) { e.preventDefault(); this.move(arrows[e.key][0], arrows[e.key][1], e.shiftKey); return; }
    if (e.key === 'Tab') { e.preventDefault(); this.move(0, e.shiftKey ? -1 : 1, false); return; }
    if (ctrl && e.key.toLowerCase() === 'a') {
      e.preventDefault();
      const cells = this.L.map((l, i) => l.t === 'cell' ? i : -1).filter(i => i >= 0);
      if (cells.length) { this.sel = { r0: cells[0], c0: 0, r1: cells[cells.length - 1], c1: this.nc() - 1 }; this.cur = { i: cells[0], c: 0 }; }
      return;
    }
    if (!this.cur) return;
    if (e.key === 'Enter' || e.key === 'F2') { e.preventDefault(); this.startEdit(this.cur.i, this.cur.c, null); return; }
    if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); this.clear(); return; }
    if (e.key === 'Escape') { this.sel = { r0: this.cur.i, c0: this.cur.c, r1: this.cur.i, c1: this.cur.c }; return; }
    if (!ctrl && !e.altKey && e.key.length === 1 && /[0-9.,\-+]/.test(e.key)) { e.preventDefault(); this.startEdit(this.cur.i, this.cur.c, e.key); }
  }

  // ---------------------------------------------------------------- editing
  startEdit(i: number, c: number, first: string | null) {
    const ln = this.L[i];
    if (!ln || ln.t !== 'cell' || !ln.editable) { if (ln && ln.t === 'cell' && !this.frame()!.can_edit) this.saved = 'Read only: copy the version into a draft to change it.'; return; }
    if (ln.closed && ln.closed[c]) { this.saved = 'This month has not started: there are no actuals to adjust yet.'; this.touch(); return; }
    this.select(i, c);
    this.ed = { i, c, text: first !== null ? first : this.raw(ln.vals[c], ln.fmt), all: first === null };
    this.focusInput();
  }
  editKey(e: KeyboardEvent) {
    if (e.key === 'Enter') { e.preventDefault(); this.commit(e.shiftKey ? -1 : 1, 0); }
    else if (e.key === 'Tab') { e.preventDefault(); this.commit(0, e.shiftKey ? -1 : 1); }
    else if (e.key === 'Escape') { e.preventDefault(); this.ed = null; this.focusGrid(); }
  }
  private num(text: string) {
    let t = String(text).trim().replace(/[,\s%]/g, '');
    let neg = false;
    if (/^\(.*\)$/.test(t)) { neg = true; t = t.slice(1, -1); }
    if (t === '') return null;
    const n = Number(t);
    return Number.isFinite(n) ? (neg ? -n : n) : NaN;
  }
  commit(di: number, dc: number) {
    if (!this.ed) return;
    const { i, c, text } = this.ed;
    this.ed = null;
    const ln = this.L[i], n = this.num(text);
    if (Number.isNaN(n)) { this.snack.error(`"${text}" is not a number.`); }
    else if (n !== null && this.raw(n, ln.fmt) !== this.raw(ln.vals[c], ln.fmt)) {
      ln.vals[c] = n;                                   // shown at once; the server answer redraws
      this.send([{ row: ln.key, ...this.at(c), metric: ln.metric, value: String(n) }]);
    }
    if (di || dc) this.move(di, dc, false);
    this.focusGrid();
  }
  private clear() {
    const changes = this.selected().filter(([i, c]) => this.L[i].editable && this.L[i].vals !== undefined && !this.L[i].closed?.[c])
      .filter(([i, c]) => this.L[i].vals[c])
      .map(([i, c]) => { const ln = this.L[i];
        return { row: ln.key, ...this.at(c), metric: ln.metric === 'adr' ? 'revenue' : ln.metric, value: '0' }; });
    if (changes.length) this.send(changes);
  }

  // ---------------------------------------------------------------- clipboard
  copy(e: ClipboardEvent) {
    if (this.ed) return;
    const r = this.rect();
    if (!r) return;
    const lines: string[] = [];
    for (let i = r.r0; i <= r.r1; i++) {
      if (!this.isCell(i)) continue;
      const row: string[] = [];
      for (let c = r.c0; c <= r.c1; c++) row.push(this.raw(this.L[i].vals[c], this.L[i].fmt));
      lines.push(row.join('\t'));
    }
    e.clipboardData!.setData('text/plain', lines.join('\n'));
    e.preventDefault();
    this.saved = `Copied ${lines.length} × ${r.c1 - r.c0 + 1} cells.`;
  }
  paste(e: ClipboardEvent) {
    if (this.ed || !this.cur) return;
    e.preventDefault();
    const text = e.clipboardData!.getData('text');
    const rows = text.replace(/\r/g, '').split('\n');
    if (rows.length && rows[rows.length - 1] === '') rows.pop();
    const grid = rows.map(r => r.split('\t'));
    if (!grid.length) return;
    const changes: object[] = [], bad: string[] = [];
    const put = (i: number, c: number, t: string) => {
      const ln = this.L[i];
      if (!ln || ln.t !== 'cell' || !ln.editable || c > this.nc() - 1 || ln.closed?.[c]) return;
      const n = this.num(t);
      if (n === null) return;
      if (Number.isNaN(n)) { bad.push(t); return; }
      ln.vals[c] = n;
      changes.push({ row: ln.key, ...this.at(c), metric: ln.metric, value: String(n) });
    };
    const r = this.rect()!;
    if (grid.length === 1 && grid[0].length === 1 && this.selected().length > 1) {
      this.selected().forEach(([i, c]) => put(i, c, grid[0][0]));       // one value fills the selection
    } else {
      let i = r.r0;
      if (!this.isCell(i)) i = this.step(i, 1);
      let lastI = i;
      grid.forEach((cols, k) => {
        if (k) i = this.step(i, 1);
        if (k && i === lastI) return;                                  // ran out of lines
        lastI = i;
        cols.forEach((t, j) => put(i, r.c0 + j, t));
      });
      this.sel = { r0: r.r0, c0: r.c0, r1: lastI, c1: Math.min(this.nc() - 1, r.c0 + Math.max(...grid.map(x => x.length)) - 1) };
    }
    if (bad.length) this.snack.error(`${bad.length} pasted value(s) are not numbers and were skipped (e.g. "${bad[0]}").`);
    if (changes.length) this.send(changes);
  }

  // ---------------------------------------------------------------- server
  private send(changes: object[]) {
    this.chain = this.chain.then(() => this.post({ op: 'batch', changes })).then(ok => {
      if (ok) { this.saved = `Saved ${changes.length} cell${changes.length > 1 ? 's' : ''} · ${new Date().toLocaleTimeString()}`; this.touch(); }
    });
  }
  private post(body: object): Promise<boolean> {
    this.saving = true; this.touch();
    return new Promise(resolve => {
      this.api.change(this.frame()!.grid, this.query(), body).subscribe({
        next: data => { this.saving = false; this.take(data); resolve(true); },
        error: (e: HttpErrorResponse) => {
          this.saving = false;
          this.snack.error(e.status ? (e.error?.error || 'Not saved.') + ' Nothing in that change was saved.' : 'Not saved: the server could not be reached.');
          this.touch();
          if (e.status) this.load();
          resolve(false);
        },
      });
    });
  }
  adjust() {
    const body = { op: 'adjust', metric: this.adj.metric, percent: this.adj.percent, row: this.adj.row || null, month: this.adj.month || null };
    this.chain = this.chain.then(() => this.post(body)).then(ok => { if (ok) { this.adj.percent = ''; this.saved = 'Adjusted.'; this.touch(); } });
  }
}
