import { Component, ElementRef, effect, inject, input, signal, untracked } from '@angular/core';
import { DecimalPipe, DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { SessionStore } from '../../core/session.store';
import { GoLink } from '../../shared/go-link';
import { askConfirm } from '../../shared/confirm';
import { Outcome, PlanHome, PlanKind, PlanningApi, Version, downloadTemplate, follow, outcomeOf } from './planning.api';
import { FilePick } from '../../shared/file-pick';

export interface Flash { level: string; text: string; }
export function flashClass(level: string) { return level === 'error' ? 'dm-alert' : level === 'success' ? 'dm-ok' : 'dm-note'; }

/** The Budget / Forecast page (templates/planning/budget/home.html, + planning/forecast/system_section.html): scope and
 *  year, the five setup steps (versions, monthly targets, segments, daily phasing, import), the Dashboard chart and,
 *  for the forecast, the system forecast of the scope's properties. The chart is static/js/plan_chart.js, the same
 *  script as the Django page, run on the same markup. */
@Component({
  selector: 'app-plan-home',
  imports: [FilePick, RouterLink, GoLink, DecimalPipe, DatePipe],
  template: `
    @let d = data();
    @if (d) {
    <div class="db">
      <div class="db-head">
        <div class="db-head-text">
          <p class="db-scope"><i class="fas" [class.fa-chart-line]="d.plan.is_forecast" [class.fa-wallet]="!d.plan.is_forecast"></i> {{ d.plan.label }} · {{ d.scope_label || 'No property' }}@if (d.scope_count > 1) { <span class="db-muted"> · {{ d.scope_count }} properties</span> }</p>
          <p class="db-sub">@if (d.plan.is_forecast) { What each property now expects: the system forecast (machine learning on the books, pickup, events and special days) and the forecast your team owns, by segment, by month or by day. } @else { The yearly targets each property commits to: rooms, rate and revenue by month, then by day. }</p>
        </div>
        <div class="db-periods">
          <nav class="db-seg" aria-label="Year">
            @for (y of d.years; track y) { <a [routerLink]="[]" [queryParams]="{ year: y }" [class.is-active]="y === d.year">{{ y }}</a> }
          </nav>
        </div>
      </div>

      @if (flash(); as f) { <div [class]="flashClass(f.level)"><span>{{ f.text }}</span> <button type="button" class="pl-link" (click)="flash.set(null)">Dismiss</button></div> }

      <!-- setup -->
      <section id="setup">
        <div class="db-section-head"><h2>Setup</h2><p>Steps to prepare the {{ d.plan.noun }}, in order: click a step to open it</p></div>
        <div class="ps-steps" role="tablist">
          @for (s of d.steps; track s.key) {
            <button type="button" class="ps-step" role="tab" [class.is-open]="step() === s.key" [attr.aria-selected]="step() === s.key" (click)="open(s.key)" [id]="'tab-' + s.key">
              <span class="ps-icon ps-icon-num" [attr.data-tip]="s.tip" [attr.aria-label]="'Step ' + s.n + ': ' + s.tip">{{ s.n }}</span>
              <span class="ps-text">
                <span class="ps-title"><span class="pl-num ps-num-icon"><i class="fas" [class]="'fas ' + s.icon"></i></span>{{ s.title }}</span>
                <span class="ps-summary">{{ s.summary }}</span>
                <span class="dm-chip ps-state" [class]="'dm-chip ps-state tone-' + s.tone">{{ s.state }}</span>
              </span>
              <span class="ps-pick" aria-hidden="true"></span>
            </button>
          }
        </div>

        @switch (step()) {
        @case ('versions') {
        <div class="db-panel ps-panel" role="tabpanel">
          <div class="ps-panel-grid">
            <aside class="ps-how">
              <h3>How it works</h3>
              <ul class="pl-items">
                <li>A version covers <strong>an organization</strong>, <strong>a cluster</strong> or <strong>one property</strong>, for one year.</li>
                <li>It goes <em>draft</em> → <em>approved</em> → <em>locked</em>; only a draft can be changed.</li>
                <li>Make an approved version <strong>active</strong>. For each property the most specific active version (property, then cluster, then organization) is <em>in force</em> and feeds the Dashboard.</li>
                <li>Start empty, or as a copy of another version, with a ± % on revenue.</li>
              </ul>
            </aside>
            <div class="ps-body">
              <div class="ps-toolbar">
                <h3>Versions {{ d.year - 1 }}–{{ d.year + 1 }}</h3>
                @if (d.can_edit) { <button type="button" class="btn btn-primary btn-sm" (click)="newOpen.set(!newOpen())" [attr.aria-expanded]="newOpen()"><i class="fas" [class.fa-times]="newOpen()" [class.fa-plus]="!newOpen()"></i> {{ newOpen() ? 'Close' : 'New version' }}</button> }
              </div>
              @if (d.can_edit && newOpen()) {
                <form class="ps-form" (submit)="create($event)">
                  <div class="ps-form-row">
                    <span class="ps-label">{{ d.plan.label }} for</span>
                    <span class="choice-chips" role="group" [attr.aria-label]="d.plan.label + ' for'">
                      <label class="choice-chip"><input type="radio" name="scope" value="organization" [checked]="nv.scope === 'organization'" (change)="nv.scope = 'organization'"><span>Organization</span></label>
                      @if (d.new.clusters.length) { <label class="choice-chip"><input type="radio" name="scope" value="cluster" [checked]="nv.scope === 'cluster'" (change)="nv.scope = 'cluster'"><span>Cluster</span></label> }
                      <label class="choice-chip"><input type="radio" name="scope" value="property" [checked]="nv.scope === 'property'" (change)="nv.scope = 'property'"><span>Property</span></label>
                    </span>
                  </div>
                  <div class="ps-form-grid">
                    @if (nv.scope === 'organization') { <label>Organization <select name="organization" (change)="nv.organization = $any($event.target).value">@for (o of d.new.organizations; track o.id) { <option [value]="o.id" [selected]="'' + o.id === nv.organization">{{ o.name }}</option> }</select></label> }
                    @if (nv.scope === 'cluster') { <label>Cluster <select name="cluster" (change)="nv.cluster = $any($event.target).value">@for (c of d.new.clusters; track c.id) { <option [value]="c.id" [selected]="'' + c.id === nv.cluster">{{ c.name }}</option> }</select></label> }
                    @if (nv.scope === 'property') { <label>Property <select name="property" (change)="nv.property = $any($event.target).value">@for (p of d.new.properties; track p.id) { <option [value]="p.id" [selected]="'' + p.id === nv.property">{{ p.name }}</option> }</select></label> }
                    <label>Name <input type="text" name="name" maxlength="120" [placeholder]="d.year + ' ' + d.plan.label" required [value]="nv.name" (input)="nv.name = $any($event.target).value"></label>
                    <label>Year <select name="year" (change)="nv.year = $any($event.target).value">@for (y of d.years; track y) { <option [value]="y" [selected]="'' + y === nv.year">{{ y }}</option> }</select></label>
                    <label class="ps-span2">Start from <select name="copy_from" (change)="copy.set($any($event.target).value)">
                      <option value="">Empty: type it in the editor or load a file</option>
                      @if (d.new.budget_sources.length) {
                        <optgroup label="Forecasts">@for (v of d.new.copy_sources; track v.value) { <option [value]="v.value">{{ v.name }}</option> }</optgroup>
                        <optgroup label="Budgets">@for (v of d.new.budget_sources; track v.value) { <option [value]="v.value">{{ v.name }}</option> }</optgroup>
                      } @else { @for (v of d.new.copy_sources; track v.value) { <option [value]="v.value">{{ v.name }}</option> } }
                    </select></label>
                    @if (copy()) { <label>Revenue ± % <input type="number" name="percent" step="0.1" [value]="nv.percent" (input)="nv.percent = $any($event.target).value" title="e.g. 5 for +5%, -3 for -3%"></label> }
                    <label class="ps-span2">Notes <input type="text" name="description" maxlength="300" placeholder="Optional" [value]="nv.description" (input)="nv.description = $any($event.target).value"></label>
                  </div>
                  <div class="ps-form-actions">
                    <button type="button" class="btn btn-secondary btn-sm" (click)="newOpen.set(false)">Cancel</button>
                    <button type="submit" class="btn btn-primary btn-sm" [disabled]="busy()"><i class="fas fa-check"></i> Create version</button>
                  </div>
                </form>
              }
              @if (d.versions.length) {
                <div class="pl-table-wrap ps-table-wrap">
                  <table class="pl-table ps-table">
                    <thead><tr><th>Version</th><th>Year</th><th>For</th><th>Properties</th><th>Status</th><th></th><th class="ps-active-h" title="The active version of its year is in force for its properties">Active</th></tr></thead>
                    <tbody>
                      @for (v of d.versions; track v.id) {
                        <tr>
                          <td><a [appGo]="v.open" class="pl-link"><strong>{{ v.name }}</strong></a>@if (v.description) { <span class="db-muted db-small"> {{ v.description.length > 50 ? v.description.slice(0, 49) + '…' : v.description }}</span> }</td>
                          <td>{{ v.year }}</td>
                          <td>{{ v.target_name }} <span class="db-muted db-small">{{ v.scope_display }}</span></td>
                          <td>{{ v.n_props }}</td>
                          <td>
                            @if (v.awaiting_approval) { <span class="dm-chip tone-warn" [title]="'Sent for approval ' + (v.submitted_at | date: 'd MMM HH:mm')">Awaiting approval</span> }
                            <span [class]="'dm-chip ' + tone(v)">{{ v.status_display }}</span>
                          </td>
                          <td><div class="ps-actions">
                            <a [appGo]="v.editor" class="pl-link"><i class="fas fa-table"></i> {{ v.is_editable ? 'Edit figures' : 'View figures' }}</a>
                            <a [appGo]="v.open" class="pl-link">Open <i class="fas fa-chevron-right"></i></a>
                          </div></td>
                          <td class="ps-active">
                            @if (v.is_active) { <span class="ps-radio is-on" role="radio" aria-checked="true" [title]="'Active: the ' + v.year + ' ' + d.plan.noun + ' of ' + v.scope_label"></span> }
                            @else if (v.status === 'draft' && d.can_edit) { <button type="button" class="ps-del" [title]="'Delete the draft ' + v.name + ' (a draft cannot be active: approve it first)'" [attr.aria-label]="'Delete ' + v.name" (click)="remove(v)"><i class="fas fa-trash-alt"></i></button> }
                            @else if (v.status === 'draft') { <span class="ps-radio is-off" role="radio" aria-checked="false" aria-disabled="true" title="A draft cannot be active: approve it first"></span> }
                            @else if (d.can_approve) { <button type="button" class="ps-radio" role="radio" aria-checked="false" [title]="'Make ' + v.name + ' the active ' + v.year + ' ' + d.plan.noun" (click)="activate(v)"></button> }
                            @else { <span class="ps-radio" role="radio" aria-checked="false" aria-disabled="true" title="Only an Owner or Admin can make a version active"></span> }
                          </td>
                        </tr>
                      }
                    </tbody>
                  </table>
                </div>
              } @else { <p class="db-empty">No versions for {{ d.year - 1 }}–{{ d.year + 1 }} yet.@if (d.can_edit) { Use <strong>New version</strong> to start.}</p> }
            </div>
          </div>
        </div>
        }
        @case ('monthly') {
        <div class="db-panel ps-panel" role="tabpanel">
          <div class="ps-panel-grid">
            <aside class="ps-how">
              <h3>How it works</h3>
              <ul class="pl-items">
                <li>Open a version's table and type or paste: <strong>rooms available</strong> on top, then each segment's <strong>nights, ADR and revenue</strong> by month.</li>
                <li>View room nights, room revenue, ADR, or all three under each other.</li>
                <li>Select cells like a spreadsheet: type, paste from Excel, <kbd>Delete</kbd> to clear.</li>
                <li>Occupancy, the extra lines and total revenue are worked out underneath.</li>
              </ul>
            </aside>
            <div class="ps-body">
              <div class="ps-toolbar"><h3>Open a version's table</h3></div>
              @if (d.versions.length) {
                <div class="pl-table-wrap ps-table-wrap">
                  <table class="pl-table ps-table">
                    <thead><tr><th>Version</th><th>Year</th><th>For</th><th>Lines</th><th>Status</th><th></th></tr></thead>
                    <tbody>
                      @for (v of d.versions; track v.id) {
                        <tr><td><strong>{{ v.name }}</strong></td><td>{{ v.year }}</td><td>{{ v.target_name }}</td>
                          <td>@if (v.n_lines) { {{ v.n_lines | number }} } @else { <span class="dm-chip tone-idle">empty</span> }</td>
                          <td><span [class]="'dm-chip ' + tone(v)">{{ v.status_display }}</span></td>
                          <td><div class="ps-actions"><a [appGo]="v.editor" class="btn btn-secondary btn-sm"><i class="fas fa-table"></i> {{ v.is_editable ? 'Edit' : 'View' }}</a></div></td></tr>
                      }
                    </tbody>
                  </table>
                </div>
              } @else { <p class="db-empty">Create a version in step 1 first.</p> }
            </div>
          </div>
        </div>
        }
        @case ('segments') {
        <div class="db-panel ps-panel" role="tabpanel">
          <div class="ps-panel-grid">
            <aside class="ps-how">
              <h3>How it works</h3>
              <ul class="pl-items">
                <li>Each property uses <strong>its own segmentation</strong>: the segments its PMS market codes are mapped to (Settings › Mappings › Segmentation).</li>
                <li>A property without mapped segments cannot be budgeted by segment: map its market codes first.</li>
                <li>Every property also gets four extra lines, revenue only (+ or −): {{ d.extra_labels.join(', ') }}.</li>
              </ul>
            </aside>
            <div class="ps-body">
              <div class="ps-toolbar">
                <h3>Segments by property</h3>
                <a [appGo]="d.links.segments" class="btn btn-secondary btn-sm"><i class="fas fa-project-diagram"></i> Map market codes</a>
              </div>
              @if (d.segments.length) {
                <div class="pl-table-wrap ps-table-wrap">
                  <table class="pl-table ps-table">
                    <thead><tr><th>Property</th><th>Segments</th></tr></thead>
                    <tbody>
                      @for (r of d.segments; track r.resort) {
                        <tr><td><strong>{{ r.resort }}</strong> <span class="db-muted">{{ r.name }}</span></td>
                          <td><span class="dm-chip" [class.tone-ok]="r.segments" [class.tone-warn]="!r.segments">{{ r.segments ? r.segments + ' segments' : 'no mapped segments' }}</span></td></tr>
                      }
                    </tbody>
                  </table>
                </div>
              } @else { <p class="db-empty">Choose properties with a PMS resort code in the switcher.</p> }
            </div>
          </div>
        </div>
        }
        @case ('daily') {
        <div class="db-panel ps-panel" role="tabpanel">
          <div class="ps-panel-grid">
            <aside class="ps-how">
              <h3>How it works</h3>
              <ul class="pl-items">
                <li>Spreads each month over its days so the Dashboard can compare any period. <strong>Month totals never change.</strong></li>
                <li>Choose: even, last year's weekday mix, your own weekday weights, or last year day by day (same weekday).</li>
                <li>Per property or for every property of a version, on the version page.</li>
                <li>Change single days in the editor: pick <em>Days of …</em>. A {{ d.plan.noun }} loaded by day is used as it is.</li>
              </ul>
            </aside>
            <div class="ps-body">
              <div class="ps-toolbar"><h3>Drafts you can phase</h3></div>
              @if (drafts().length) {
                <div class="pl-table-wrap ps-table-wrap">
                  <table class="pl-table ps-table">
                    <thead><tr><th>Version</th><th>Year</th><th>For</th><th></th></tr></thead>
                    <tbody>
                      @for (v of drafts(); track v.id) {
                        <tr><td><strong>{{ v.name }}</strong></td><td>{{ v.year }}</td><td>{{ v.target_name }}</td>
                          <td><div class="ps-actions"><a [routerLink]="v.open.route" fragment="phasing" class="btn btn-secondary btn-sm"><i class="fas fa-stream"></i> Phase</a></div></td></tr>
                      }
                    </tbody>
                  </table>
                </div>
              } @else { <p class="db-empty">No draft version: phasing is set while a version is a draft.</p> }
            </div>
          </div>
        </div>
        }
        @case ('import') {
        <div class="db-panel ps-panel" role="tabpanel">
          <div class="ps-panel-grid">
            <aside class="ps-how">
              <h3>How it works</h3>
              <ul class="pl-items">
                <li>Download the template for the properties in your scope, by month or by day.</li>
                <li>Fill it in Excel and load it into a <strong>draft</strong>: it stays a draft until approved; deleting the version removes it.</li>
                <li>Every row is checked first: one problem refuses the whole file. A row already in the version, or twice in the file, is refused.</li>
              </ul>
            </aside>
            <div class="ps-body ps-two">
              <form class="ps-card" (submit)="template($event, tplYear.value, tplMonth.checked ? 'month' : 'day')">
                <h3><span class="pl-num">a</span> Download the template</h3>
                <div class="ps-fields">
                  <label class="ps-field"><span class="ps-label">Year</span>
                    <select #tplYear>@for (y of d.years; track y) { <option [value]="y" [selected]="y === d.year">{{ y }}</option> }</select></label>
                  <div class="ps-field"><span class="ps-label">{{ d.plan.label }} by</span>
                    <span class="choice-chips" role="group">
                      <label class="choice-chip"><input #tplMonth type="radio" name="granularity" value="month" checked><span>By month</span></label>
                      <label class="choice-chip"><input type="radio" name="granularity" value="day"><span>By day</span></label>
                    </span></div>
                </div>
                <div class="ps-card-foot">
                  <span class="db-small db-muted"><i class="fas fa-building"></i> {{ d.scope_count | number }} propert{{ d.scope_count === 1 ? 'y' : 'ies' }} of your scope</span>
                  <button type="submit" class="btn btn-primary btn-sm" [disabled]="!d.scope_count"><i class="fas fa-download"></i> Download template</button>
                </div>
              </form>
              @if (d.can_edit) {
                @if (drafts().length) {
                  <form class="ps-card" (submit)="upload($event, into.value, file)">
                    <h3><span class="pl-num">b</span> Load the filled file</h3>
                    <div class="ps-fields">
                      <label class="ps-field"><span class="ps-label">Into the draft</span>
                        <select #into>@for (v of drafts(); track v.id) { <option [value]="v.id">{{ v.name }} ({{ v.year }} · {{ v.target_name }})</option> }</select></label>
                      <p class="db-small db-muted ps-note">Excel (.xlsx, .xlsm) or .csv, in the template's layout.</p>
                    </div>
                    <div class="ps-card-foot">
                      <input #file type="file" name="file" accept=".xlsx,.xlsm,.csv" required>
                      <button type="submit" class="btn btn-primary btn-sm" [disabled]="busy()"><i class="fas fa-upload"></i> Load</button>
                    </div>
                  </form>
                } @else {
                  <div class="ps-card"><h3><span class="pl-num">b</span> Load the filled file</h3><p class="db-empty">Create a draft version in step 1 to load figures into.</p></div>
                }
              }
            </div>
          </div>
        </div>
        }
        }
      </section>

      <!-- dashboard -->
      <section id="plan-dashboard">
        <div class="db-section-head">
          <h2>Dashboard</h2>
          <p>{{ d.plan.label }} {{ d.year }} against actual and last year@if (d.budget_count) { · active {{ d.plan.noun }} of {{ d.budget_count }} of {{ d.scope_count }} propert{{ d.scope_count === 1 ? 'y' : 'ies' }}}</p>
        </div>
        @if (d.chart) {
          @for (k of [chartKey()]; track k) {
          <div class="pc" [attr.data-label]="d.plan.label" [attr.data-noun]="d.plan.noun" [attr.data-days-url]="d.days_url">
            <div class="pc-cards" role="tablist" aria-label="Measure">
              @for (m of cards; track m[0]) {
                <button type="button" class="pc-card" [attr.data-metric]="m[0]" role="tab"><span>{{ m[1] }}</span><strong data-v="budget">–</strong><em data-v="actual"></em><em data-v="ly"></em></button>
              }
            </div>
            <div class="db-panel pc-panel">
              <div class="pc-head">
                <div><h3 class="pc-title"></h3><p class="pc-sub"></p></div>
                <div class="pc-controls">
                  <nav class="db-seg db-seg-sm pc-view" aria-label="Chart by">
                    <button type="button" data-view="month" class="is-active">By month</button>
                    <button type="button" data-view="day">By day</button>
                  </nav>
                  <span class="pc-month-nav" hidden>
                    <button type="button" class="btn btn-ghost btn-sm" data-step="-1" aria-label="Previous month"><i class="fas fa-chevron-left"></i></button>
                    <strong class="pc-month-label"></strong>
                    <button type="button" class="btn btn-ghost btn-sm" data-step="1" aria-label="Next month"><i class="fas fa-chevron-right"></i></button>
                  </span>
                </div>
                <div class="pc-legend">
                  <span><i class="pc-sw pc-sw-budget"></i>{{ d.plan.label }}</span>
                  <span><i class="pc-sw pc-sw-actual"></i>Actual</span>
                  <span><i class="pc-sw pc-sw-otb"></i>On the books</span>
                  <span><i class="pc-sw pc-sw-ly"></i>Last year</span>
                  <button type="button" class="pl-link pc-toggle-table"><i class="fas fa-table"></i> <span>Show numbers</span></button>
                </div>
              </div>
              <p class="pc-warn" hidden></p>
              <div class="pc-chart" aria-label="Month by month chart"></div>
              <div class="pc-month-table pl-table-wrap" hidden></div>
            </div>
            <div class="db-panel pc-props pl-table-wrap">
              <div class="pc-props-head">
                <p><strong>Properties</strong> <span class="db-muted">· click to filter the chart, click again to remove; several can be picked</span></p>
                <button type="button" class="pl-link pc-clear" hidden><i class="fas fa-times"></i> Show all</button>
              </div>
              <table class="pl-table pc-table">
                <thead><tr><th></th><th>Property</th><th>Version in force</th><th>Cur.</th><th class="pc-mh">{{ d.plan.label }}</th><th class="pc-mh">Actual + OTB</th><th>vs {{ d.plan.noun }}</th><th class="pc-mh">Last year</th><th>vs last year</th><th></th></tr></thead>
                <tbody>
                  @for (r of chartRows(); track r.id) {
                    <tr [attr.data-id]="r.id" tabindex="0" [title]="'Filter the chart to ' + r.resort">
                      <td><span class="pc-check" aria-hidden="true"></span></td>
                      <td><strong>{{ r.resort }}</strong> <span class="db-muted">{{ r.name }}</span></td>
                      <td class="db-small">@if (r.version) { {{ r.version }} } @else { <span class="db-muted">none active</span> }</td>
                      <td>{{ r.currency }}</td>
                      <td data-c="budget">–</td><td data-c="actual">–</td><td data-c="vb">–</td><td data-c="ly">–</td><td data-c="vly">–</td>
                      <td>@if (d.chart_open['' + r.id]; as o) { <a [appGo]="o" class="pl-link" [title]="'Open this property\\'s ' + d.plan.noun" (click)="$event.stopPropagation()">Open <i class="fas fa-chevron-right"></i></a> }</td>
                    </tr>
                  }
                </tbody>
                <tfoot><tr class="pl-grand"><td></td><td class="pc-foot-label">Total</td><td></td><td class="pc-foot-cur"></td><td data-c="budget"></td><td data-c="actual"></td><td data-c="vb"></td><td data-c="ly"></td><td data-c="vly"></td><td></td></tr></tfoot>
              </table>
              @if (d.no_budget.length) { <p class="db-small db-muted">No active {{ d.year }} {{ d.plan.noun }} ({{ d.no_budget.length }}): {{ d.no_budget.slice(0, 30).join(', ') }}@if (d.no_budget.length > 30) { and {{ d.no_budget.length - 30 }} more}.</p> }
            </div>
          </div>
          }
        } @else {
          <div class="pl-chart"><i class="fas fa-chart-area"></i><span>Month by month: {{ d.plan.noun }} against actual and last year. Fills in once a {{ d.year }} version is approved and active, or once the property's reservations are loaded.</span></div>
        }
      </section>

      @if (d.system; as s) {
      <section id="system">
        <div class="db-section-head">
          <h2>System forecast</h2>
          <p>Machine learning (LightGBM) and pickup, from the reservations on the books, last year, the special days and the special events: 365 days ahead, by segment</p>
        </div>
        <div class="db-panel pl-table-wrap">
          @if (s.rows.length) {
            <table class="pl-table">
              <thead><tr><th>Property</th><th>As of</th><th>Next 30 days: on the books</th><th>Forecast</th><th>Next 90 days: on the books</th><th>Forecast</th><th>Room revenue, 90 days</th><th>Method</th><th></th></tr></thead>
              <tbody>
                @for (r of s.rows; track r.id) {
                  <tr>
                    <td><a [appGo]="r.open" class="pl-link">{{ r.resort }}</a> <span class="db-muted">{{ r.name }}</span></td>
                    @if (r.run; as run) {
                      <td>{{ run.as_of | date: 'd MMM y' }}@if (r.stale) { <span class="dm-chip tone-warn" title="Newer data was loaded after this forecast: run it again">newer data</span> }</td>
                      <td>{{ run.d30.otb_occupancy | number: '1.1-1' }}%</td>
                      <td><strong>{{ run.d30.occupancy | number: '1.1-1' }}%</strong> <span class="db-muted">{{ run.d30.nights | number: '1.0-0' }} RN</span></td>
                      <td>{{ run.d90.otb_occupancy | number: '1.1-1' }}%</td>
                      <td><strong>{{ run.d90.occupancy | number: '1.1-1' }}%</strong> <span class="db-muted">{{ run.d90.nights | number: '1.0-0' }} RN</span></td>
                      <td>{{ run.d90.revenue | number: '1.0-0' }} <span class="db-muted">{{ run.currency }}</span></td>
                      <td class="db-small">@for (m of run.methods; track m[0]; let last = $last) { <span [title]="'Days ' + m[0] + ': ' + m[2]">{{ m[1] }}</span>@if (!last) { · } }</td>
                      <td><a [appGo]="r.open" class="pl-link">Open <i class="fas fa-chevron-right"></i></a></td>
                    } @else {
                      <td colspan="7" class="db-muted">No system forecast yet{{ s.can_run ? ': use Run below' : '' }}.</td><td></td>
                    }
                  </tr>
                  @if (r.suspect.length) {
                    <tr><td colspan="9" class="db-small" style="text-align:left;white-space:normal;color:#b45309">
                      <i class="fas fa-exclamation-triangle"></i>
                      {{ r.resort }}: {{ r.suspect.join(', ') }} {{ r.suspect.length === 1 ? 'is' : 'are' }} far below the usual level. If that was a closure or a market disruption, add it under
                      <a class="pl-link" [appGo]="d.links.special_days">Special days › Disruptions</a> so the forecast does not learn from it, then run again.
                    </td></tr>
                  }
                }
              </tbody>
            </table>
            @if (s.without) { <p class="db-small db-muted">{{ s.without | number }} other propert{{ s.without === 1 ? 'y' : 'ies' }} in the scope {{ s.without === 1 ? 'has' : 'have' }} no reservations loaded yet.</p> }
          } @else {
            <p class="db-empty">@if (s.without) { None of the {{ s.without | number }} properties in the scope has reservations loaded yet. } @else { Choose properties with a PMS resort code in the switcher. }</p>
          }
          <div class="pl-form" style="justify-content:space-between">
            <span class="db-small db-muted">Runs after each daily load for the properties just loaded (<code>forecast_system --changed</code>). Calendars it uses:
              <a class="pl-link" [appGo]="d.links.special_days">Special days</a> ·
              <a class="pl-link" [appGo]="d.links.special_events">Special events</a> ·
              <a class="pl-link" [appGo]="d.links.calendar"><i class="fas fa-calendar-alt"></i> Calendar</a>.</span>
            @if (s.can_run) {
              <button type="button" class="btn btn-secondary btn-sm" [disabled]="s.running || busy()" [title]="s.running ? 'Running' : ''" (click)="runSystem()"><i class="fas fa-play"></i> Run system forecast@if (s.rows.length > 1) { ({{ s.rows.length }} properties)}</button>
            }
          </div>
        </div>
      </section>
      }
    </div>
    }`,
})
export class PlanHomePage {
  private api = inject(PlanningApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  private session = inject(SessionStore);
  private host = inject(ElementRef<HTMLElement>);
  readonly kind = input<PlanKind>('budget');
  readonly year = input<string>();
  readonly data = signal<PlanHome | null>(null);
  readonly step = signal((location.hash || '').replace('#step-', '') || 'versions');
  readonly newOpen = signal(false);
  readonly copy = signal('');
  readonly busy = signal(false);
  readonly flash = signal<Flash | null>(history.state?.notice ? { level: history.state.level ?? 'success', text: history.state.notice } : null);
  readonly drafts = signal<Version[]>([]);
  readonly chartRows = signal<{ id: number; resort: string; name: string; version: string | null; currency: string }[]>([]);
  readonly chartKey = signal(0);
  readonly flashClass = flashClass;
  readonly cards = [['revenue', 'Room revenue'], ['occupancy', 'Occupancy'], ['adr', 'ADR'], ['revpar', 'RevPAR'], ['nights', 'Room nights']];
  nv = { scope: 'organization', organization: '', cluster: '', property: '', name: '', year: '', percent: '0', description: '' };
  private poll?: ReturnType<typeof setTimeout>;

  constructor() {
    effect(onCleanup => {
      this.session.scopeVersion();
      const kind = this.kind(), year = this.year();
      untracked(() => this.load(kind, year));
      onCleanup(() => clearTimeout(this.poll));
    });
  }

  private load(kind = this.kind(), year = this.year()) {
    clearTimeout(this.poll);
    this.api.home(kind, year ? { year } : {}).subscribe(d => {
      this.data.set(d);
      this.drafts.set(d.versions.filter(v => d.draft_ids.includes(v.id)));
      this.chartRows.set(((d.chart as { properties?: [] } | null)?.properties ?? []));
      const n = d.new;
      this.nv = { scope: n.default_property ? 'property' : 'organization', organization: String(n.organizations[0]?.id ?? ''),
                  cluster: String(n.clusters[0]?.id ?? ''), property: String(n.default_property ?? n.properties[0]?.id ?? ''),
                  name: '', year: String(d.year), percent: '0', description: '' };
      this.heading.set(d.plan.label, d.plan.is_forecast ? 'The system forecast and the forecast your team owns.' : 'The yearly targets each property commits to.');
      this.chartKey.update(k => k + 1);
      if (d.chart) setTimeout(() => this.runChart(d.chart));
      if (d.system?.running) this.poll = setTimeout(() => this.load(), 8000);
    });
  }

  /** The chart: the same script as the Django page, on fresh markup (a new chartKey re-creates it) and fresh data. */
  private runChart(chart: unknown) {
    const root: HTMLElement = this.host.nativeElement;
    root.querySelectorAll('#plan-chart-data, script[data-plan-chart]').forEach(el => el.remove());
    const data = document.createElement('script');
    data.type = 'application/json';
    data.id = 'plan-chart-data';
    data.textContent = JSON.stringify(chart);
    root.appendChild(data);
    const s = document.createElement('script');
    s.src = '/static/js/plan_chart.js';
    s.dataset['planChart'] = '1';
    root.appendChild(s);
  }

  open(k: string) { this.step.set(k); history.replaceState(history.state, '', location.pathname + location.search + '#step-' + k); }
  tone(v: Version) { return v.status === 'draft' ? 'tone-idle' : v.status === 'approved' ? 'tone-info' : 'tone-soft'; }
  private say(o: Outcome) { this.flash.set({ level: o.level, text: o.message }); }

  create(e: Event) {
    e.preventDefault();
    this.busy.set(true);
    this.api.create(this.kind(), { ...this.nv, copy_from: this.copy() }).subscribe({
      next: o => { this.busy.set(false); follow(this.router, o, () => { this.say(o); this.load(); }); },
      error: err => { this.busy.set(false); this.say(outcomeOf(err)); },
    });
  }

  private act(v: Version, action: string) {
    this.api.action(this.kind(), v.id, { action }).subscribe({
      next: o => { this.say(o); this.load(); },
      error: err => { this.say(outcomeOf(err)); this.load(); },
    });
  }

  async remove(v: Version) {
    if (await askConfirm({ title: 'Delete this draft?', message: `The draft ${v.name} (${v.year}, ${v.scope_label}) and all its figures are deleted. This cannot be undone.`,
                           ok: 'Delete', tone: 'danger' })) this.act(v, 'delete');
  }

  async activate(v: Version) {
    const noun = this.data()!.plan.noun;
    if (await askConfirm({ title: 'Make this version active?', ok: 'Make active',
                           message: `${v.name} becomes the ${v.year} ${noun} in force for ${v.scope_label}; the version active for the same target now stops being active.` }))
      this.act(v, 'activate');
  }

  template(e: Event, year: string, granularity: string) {
    e.preventDefault();
    downloadTemplate(this.api, this.kind(), { year, granularity }, o => this.say(o));
  }

  upload(e: Event, id: string, file: HTMLInputElement) {
    e.preventDefault();
    if (!file.files?.length) return;
    const form = new FormData();
    form.append('file', file.files[0]);
    this.busy.set(true);
    this.api.upload(this.kind(), +id, form).subscribe({
      next: o => { this.busy.set(false); follow(this.router, o, () => this.say(o)); },
      error: err => { this.busy.set(false); this.say(outcomeOf(err)); },
    });
  }

  runSystem() {
    this.busy.set(true);
    this.api.run(null).subscribe({
      next: o => { this.busy.set(false); this.say(o); this.load(); },
      error: err => { this.busy.set(false); this.say(outcomeOf(err)); },
    });
  }
}
