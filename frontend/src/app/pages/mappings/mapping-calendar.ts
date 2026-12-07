import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { SessionStore } from '../../core/session.store';
import { GoLink } from '../../shared/go-link';
import { CalItem, MappingCalendar, MappingFormApi } from './mappings.api';

/** How the special days and special events of a property fall together (templates/settings/mappings/calendar.html):
 *  a year as a timeline, a month as a grid. Each bar opens its code. The server builds the layout (SpecialCalendarView). */
@Component({
  selector: 'app-mapping-calendar',
  imports: [RouterLink, GoLink, DatePipe],
  template: `
    @let d = data();
    @if (d) {
    <div class="db">
      <div class="db-head">
        <div class="db-head-text">
          <p class="db-scope"><i class="fas fa-calendar-alt"></i> Special days &amp; events · @if (d.prop) { {{ d.prop.resort }} · {{ d.prop.name }} } @else { No property }</p>
          <p class="db-sub">
            @if (d.prop) { {{ d.count }} occurrence{{ d.count === 1 ? '' : 's' }} in {{ d.view === 'year' ? d.year : (d.month_date | date: 'MMMM y') }}@if (d.estimated) { · {{ d.estimated }} with estimated dates (dashed)}. Click one to open it. }
            @else { Choose a property in the switcher. }
          </p>
        </div>
        <div class="db-periods">
          @if (d.props.length > 1) {
            <nav class="db-seg" aria-label="Property">
              @for (p of d.props; track p.id) { <a [routerLink]="[]" [queryParams]="q({ property: p.id })" [class.is-active]="d.prop?.id === p.id">{{ p.resort || p.name }}</a> }
            </nav>
          }
        </div>
      </div>

      @if (d.prop) {
        <div class="db-section-head" style="flex-wrap:wrap;gap:.5rem">
          <nav class="db-seg db-seg-sm" aria-label="View">
            <a [routerLink]="[]" [queryParams]="q({ view: 'year' })" [class.is-active]="d.view === 'year'">Year</a>
            <a [routerLink]="[]" [queryParams]="q({ view: 'month' })" [class.is-active]="d.view === 'month'">Month</a>
          </nav>
          <nav class="db-seg db-seg-sm" aria-label="Show">
            @for (o of d.show_options; track o[0]) { <a [routerLink]="[]" [queryParams]="q({ show: o[0] })" [class.is-active]="d.show === o[0]">{{ o[1] }}</a> }
          </nav>
          <nav class="db-seg db-seg-sm" aria-label="Period">
            @if (d.view === 'year') {
              <a [routerLink]="[]" [queryParams]="q({ year: d.years[0] })" title="Previous year"><i class="fas fa-chevron-left"></i> {{ d.years[0] }}</a>
              <a class="is-active">{{ d.year }}</a>
              <a [routerLink]="[]" [queryParams]="q({ year: d.years[1] })" title="Next year">{{ d.years[1] }} <i class="fas fa-chevron-right"></i></a>
            } @else {
              <a [routerLink]="[]" [queryParams]="q(ym(d.prev!))" title="Previous month"><i class="fas fa-chevron-left"></i></a>
              <a class="is-active">{{ d.month_date | date: 'MMMM y' }}</a>
              <a [routerLink]="[]" [queryParams]="q(ym(d.next!))" title="Next month"><i class="fas fa-chevron-right"></i></a>
            }
          </nav>
          <span class="db-small">
            @if (d.lists['special-days']) { <a class="pl-link" [routerLink]="d.lists['special-days']">Special days</a> } ·
            @if (d.lists['special-events']) { <a class="pl-link" [routerLink]="d.lists['special-events']">Special events</a> }
          </span>
        </div>

        @if (d.legend?.length) {
          <div class="cal-legend">
            @for (l of d.legend; track $index) { <span><i [style.background]="l[2]"></i>{{ l[1] }} <em>{{ l[0] }}</em></span> }
            @if (d.estimated) { <span><i class="cal-est-swatch"></i>Estimated date</span> }
          </div>
        }

        @if (d.view === 'year') {
          <div class="db-panel cal-year">
            <div class="cal-row cal-head">
              <div class="cal-label"></div>
              <div class="cal-track">
                @for (m of d.months; track m.n) { <a class="cal-month" [style.left.%]="m.left" [style.width.%]="m.width" [routerLink]="[]" [queryParams]="q({ view: 'month', month: m.n })" [title]="'Open ' + m.label + ' ' + d.year">{{ m.label }}</a> }
              </div>
            </div>
            <div class="cal-row cal-density-row">
              <div class="cal-label"><strong>All together</strong><span class="db-muted"> · up to {{ d.top }} a day</span></div>
              <div class="cal-track">
                @for (m of d.months; track m.n) { <span class="cal-grid" [style.left.%]="m.left"></span> }
                @for (x of d.density; track x.date) { <span class="cal-dens" [style.left.%]="x.left" [style.width.%]="x.width" [style.opacity]="x.alpha" [title]="(x.date | date: 'EEE d MMM') + ': ' + x.k + ' · ' + x.names"></span> }
                @if (d.today_left !== null && d.today_left !== undefined) { <span class="cal-today" [style.left.%]="d.today_left" title="Today"></span> }
              </div>
            </div>
            @for (g of d.groups; track g.label) {
              <div class="cal-domain">{{ g.label }}</div>
              @for (c of g.categories; track c.label) {
                <div class="cal-cat"><i [style.background]="c.color"></i>{{ c.label }}</div>
                @for (r of c.rows; track r.label) {
                  <div class="cal-row">
                    <div class="cal-label" [title]="r.label">{{ r.label }}</div>
                    <div class="cal-track">
                      @for (m of d.months; track m.n) { <span class="cal-grid" [style.left.%]="m.left"></span> }
                      @if (d.today_left !== null && d.today_left !== undefined) { <span class="cal-today" [style.left.%]="d.today_left"></span> }
                      @for (it of r.items; track it.domain + it.pk) {
                        <a [appGo]="it.link" class="cal-bar" [class.is-est]="it.estimated" [class.is-disruption]="it.disruption" [style.left.%]="it.left" [style.width.%]="it.width"
                           [style.--c]="it.color" [title]="tip(it)">@if ((it.width ?? 0) > 3) { <span>{{ it.name }}</span> }</a>
                      }
                    </div>
                  </div>
                }
              }
            } @empty {
              <p class="db-empty">No dated special days or events{{ d.show !== 'all' ? ' of this kind' : '' }} in {{ d.year }} for {{ d.prop.resort || d.prop.name }}. They are added with the first system forecast, or by hand under Special days / Special events (a code with <em>effective from</em> and <em>to</em>).</p>
            }
          </div>

          @if (d.busiest?.length) {
            <section>
              <div class="db-section-head"><h2>Where they overlap most</h2><p>Days with more than one special day or event at the same time</p></div>
              <div class="db-panel pl-table-wrap">
                <table class="pl-table">
                  <thead><tr><th>Day</th><th>How many</th><th>What</th></tr></thead>
                  <tbody>
                    @for (b of d.busiest; track b.date) {
                      <tr><td><a class="pl-link" [routerLink]="[]" [queryParams]="q(ym(b.date, 'month'))">{{ b.date | date: 'EEE d MMM y' }}</a></td>
                          <td>{{ b.items.length }}</td>
                          <td style="text-align:left;white-space:normal">@for (it of b.items; track it.domain + it.pk) { <a [appGo]="it.link" class="cal-chip" [class.is-est]="it.estimated" [style.--c]="it.color">{{ it.name }}</a> }</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            </section>
          }
        } @else {
          <div class="db-panel cal-month-grid">
            @for (w of d.weekdays; track w) { <div class="cal-wd">{{ w }}</div> }
            @for (week of d.weeks; track $index) {
              @for (day of week; track day.date) {
                <div class="cal-day" [class.is-out]="day.out" [class.is-today]="day.today" [class.is-weekend]="day.weekend">
                  <div class="cal-day-n">{{ +day.date.slice(8) }}@if (day.items.length > 1) { <span class="cal-count" [title]="day.items.length + ' at the same time'">{{ day.items.length }}</span> }</div>
                  @for (it of day.items; track it.domain + it.pk) {
                    <a [appGo]="it.link" class="cal-chip" [class.is-est]="it.estimated" [class.is-disruption]="it.disruption" [style.--c]="it.color" [title]="tip(it)">{{ it.name }}</a>
                  }
                </div>
              }
            }
          </div>
        }
      } @else if (d.others) {
        <div class="db-panel"><p class="db-empty">None of the {{ d.others }} properties in the scope has dated special days or events yet.</p></div>
      }
    </div>
    }`,
})
export class MappingCalendarPage {
  private api = inject(MappingFormApi);
  private heading = inject(PageHeading);
  private session = inject(SessionStore);
  readonly property = input<string>(); readonly year = input<string>(); readonly view = input<string>();
  readonly month = input<string>(); readonly show = input<string>();
  readonly data = signal<MappingCalendar | null>(null);

  constructor() {
    effect(() => {
      this.session.scopeVersion();
      const query: Record<string, string> = {};
      for (const [k, v] of Object.entries({ property: this.property(), year: this.year(), view: this.view(), month: this.month(), show: this.show() }))
        if (v) query[k] = v;
      untracked(() => this.api.calendar(query).subscribe(d => {
        this.data.set(d);
        this.heading.set('Special days & events calendar', 'How the special days and special events of a property fall together');
      }));
    });
  }

  /** The current choices with some changed (the links of the page). */
  q(change: Record<string, string | number>) {
    const d = this.data()!;
    return { property: d.prop?.id ?? null, year: d.year, view: d.view, month: d.month, show: d.show, ...change };
  }
  ym(iso: string, view?: string) { return { year: +iso.slice(0, 4), month: +iso.slice(5, 7), ...(view ? { view } : {}) }; }

  tip(it: CalItem) {
    const fmt = (s: string) => new Date(s + 'T00:00').toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
    return `${it.name} (${it.code})${it.estimated ? ' · estimated' : ''}\n${fmt(it.start)}${it.days > 1 ? ' – ' + fmt(it.end) + ' · ' + it.days + ' days' : ''}\n${it.domain_label} › ${it.category} › ${it.standard}`;
  }
}
