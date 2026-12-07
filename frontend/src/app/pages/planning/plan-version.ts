import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { Router } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { GoLink } from '../../shared/go-link';
import { ConfirmOptions, askConfirm } from '../../shared/confirm';
import { Flash, flashClass } from './plan-home';
import { Outcome, PlanKind, PlanningApi, VersionPage, downloadTemplate, follow, outcomeOf } from './planning.api';
import { FilePick } from '../../shared/file-pick';

/** One version (templates/planning/budget/version.html), in the order of the process: figures (editor or a file),
 *  daily phasing, approval & activation, database. Every button posts the Django action (VersionActionView). */
@Component({
  selector: 'app-plan-version',
  imports: [FilePick, GoLink, DatePipe, DecimalPipe],
  template: `
    @let d = data();
    @if (d) {
    @let v = d.version;
    <div class="db">
      <div class="db-head">
        <div class="db-head-text">
          <p class="db-scope"><i class="fas fa-layer-group"></i> {{ v.name }} <span class="db-muted">· {{ v.year }} · {{ v.scope_label }}</span>
            @if (v.is_active) { <span class="dm-chip tone-ok"><i class="fas fa-check-circle"></i> Active</span> }
            @if (v.awaiting_approval) { <span class="dm-chip tone-warn">Awaiting approval</span> }
            <span [class]="'dm-chip ' + tone()">{{ v.status_display }}</span></p>
          <p class="db-sub">
            @if (v.based_on) { Copy of {{ v.based_on.name }} ({{ v.based_on.year }}) · }
            @if (v.approved_at) { approved {{ v.approved_at | date: 'd MMM y' }}@if (v.approved_by) { by {{ v.approved_by }}} · }
            last change {{ v.updated_at | date: 'd MMM y HH:mm' }}@if (v.description) { · {{ v.description }}}
          </p>
        </div>
        <div class="db-periods">
          <a [appGo]="v.editor" class="btn btn-primary btn-sm"><i class="fas fa-table"></i> {{ d.can_edit ? 'Open editor' : 'View figures' }}</a>
          @if (d.can_delete) {
            <button type="button" class="btn btn-secondary btn-sm" title="Delete this version and its figures"
                    (click)="act('delete', {}, { title: 'Delete ' + v.name + '?', message: 'All its figures are deleted, in the portal and in the database table ' + d.published.table + '. This cannot be undone.', ok: 'Delete', tone: 'danger' })"><i class="fas fa-trash"></i> Delete</button>
          }
          @if (!d.can_delete && !d.can_approve && d.can_edit && !v.is_active) { <span class="db-small db-muted" title="Owners and Admins delete approved, locked and older versions">{{ d.is_older ? 'Older version' : v.status_display }}: only an Owner or Admin can delete it</span> }
        </div>
      </div>

      @if (flash(); as f) { <div [class]="flashClass(f.level)"><span>{{ f.text }}</span> <button type="button" class="pl-link" (click)="flash.set(null)">Dismiss</button></div> }

      <div class="db-panel vp-guide">
        <ol class="vp-steps">
          @for (st of d.steps; track $index) {
            <li class="vp-step" [class.is-done]="st.done" [class.is-current]="!st.done && st.current" [class.is-waiting]="st.waiting && !st.done">
              <a href="#" (click)="$event.preventDefault(); scrollTo(st.key)">
                <span class="vp-dot">@if (st.done) { <i class="fas fa-check"></i> } @else if (st.waiting) { <i class="fas fa-hourglass-half"></i> } @else { {{ st.n }} }</span>
                <span class="vp-step-text"><strong>{{ st.title }}@if (st.optional) { <em> optional</em> }</strong><span>{{ st.note }}</span></span>
              </a>
            </li>
          }
        </ol>
        <p class="vp-now"><i class="fas fa-lightbulb"></i> <strong>What to do now:</strong> {{ d.guide }}</p>
      </div>

      @if (result(); as r) {
        <div class="vp-flash" (mouseenter)="hover.set(true)" (mouseleave)="hover.set(false)">
          @if (r.ok) {
            <div class="dm-ok vp-flash-box"><i class="fas fa-check-circle"></i> <span>{{ r.file }}: {{ r.created | number }} rows loaded for {{ r.properties.join(', ') }} ({{ granularity(r.granularity) }})@if (r.skipped) {; {{ r.skipped | number }} empty rows skipped}.</span>
              <span class="vp-flash-tools"><span class="vp-flash-count">{{ hover() ? 'paused' : left() + 's' }}</span><button type="button" class="vp-flash-close" (click)="result.set(null)" aria-label="Close"><i class="fas fa-times"></i></button></span></div>
          } @else {
            <div class="dm-alert vp-flash-box">
              <div class="dm-alert-head"><i class="fas fa-exclamation-triangle"></i> <span>{{ r.file }} was not loaded. Fix these and load it again; nothing was saved.@if (r.error_count > r.errors.length) { (First {{ r.errors.length }} of {{ r.error_count | number }} problems.)}</span>
                <span class="vp-flash-tools"><span class="vp-flash-count">{{ hover() ? 'paused' : left() + 's' }}</span><button type="button" class="vp-flash-close" (click)="result.set(null)" aria-label="Close"><i class="fas fa-times"></i></button></span></div>
              <table class="pl-table pl-errors"><thead><tr><th>Row</th><th>Problem</th></tr></thead><tbody>
                @for (e of r.errors; track $index) { <tr><td>{{ e[0] || '–' }}</td><td>{{ e[1] }}</td></tr> }
              </tbody></table>
              @if (r.errors.length >= 200) { <p class="db-small">Showing the first 200 problems.</p> }
            </div>
          }
        </div>
      }

      <!-- 1 figures -->
      <section id="figures" class="vp-section">
        <div class="db-section-head"><h2><span class="vp-num">1</span> Figures</h2><p>@if (d.can_edit) { Two ways in, use either or both: type or paste in the editor, or load a filled template } @else { This version is {{ v.status_display.toLowerCase() }}: its figures can no longer be changed. To change them, an Owner or Admin sends it back to draft, or copy it into a new version }</p></div>
        @if (d.can_edit) {
          <div class="vp-two">
            <article class="db-panel vp-card">
              <header class="db-panel-head">
                <span class="db-icon tone-info"><i class="fas fa-keyboard"></i></span>
                <div><h3>a · Type or paste</h3><p>The spreadsheet-like editor, property by property</p></div>
              </header>
              <ul class="pl-items">
                <li>Rooms available on top, then each segment's room nights, ADR and revenue by month.</li>
                <li>Paste a block from Excel; <kbd>Delete</kbd> clears the selected cells.</li>
                <li>Saved as you type.</li>
              </ul>
              <div class="vp-card-foot"><span></span><a [appGo]="v.editor" class="btn btn-primary btn-sm"><i class="fas fa-table"></i> Open editor</a></div>
            </article>
            <article class="db-panel vp-card">
              <header class="db-panel-head">
                <span class="db-icon tone-soft"><i class="fas fa-file-excel"></i></span>
                <div><h3>b · Load a file</h3><p>Download the template for this version's properties, fill it, load it. Rows already in this version are refused.</p></div>
              </header>
              <div class="vp-row">
                <span class="ps-label">Template</span>
                <button type="button" class="btn btn-secondary btn-sm" (click)="template('month')"><i class="fas fa-download"></i> By month</button>
                <button type="button" class="btn btn-secondary btn-sm" (click)="template('day')"><i class="fas fa-download"></i> By day</button>
              </div>
              <form class="vp-card-foot" (submit)="upload($event, file)">
                <input #file type="file" name="file" accept=".xlsx,.xlsm,.csv" required>
                @if (d.busy.plan_upload) { <button type="button" class="btn btn-primary btn-sm" disabled><i class="fas fa-circle-notch fa-spin"></i> Loading…</button> }
                @else { <button type="submit" class="btn btn-primary btn-sm" [disabled]="busy()"><i class="fas fa-upload"></i> Load</button> }
              </form>
              @if (d.uploads.length) {
                <details class="vp-files"><summary>Files loaded ({{ d.uploads.length }})</summary>
                  <ul class="db-list">@for (u of d.uploads; track $index) {
                    <li><span class="db-row"><span>{{ u.file_name }}</span><em>{{ u.rows | number }} rows · {{ u.properties }} · {{ u.granularity }} · {{ u.created_at | date: 'd MMM HH:mm' }}@if (u.by) { · {{ u.by }}}</em></span></li>
                  }</ul>
                </details>
              }
            </article>
          </div>
        }
        <article class="db-panel">
          <header class="db-panel-head">
            <span class="db-icon tone-info"><i class="fas fa-hotel"></i></span>
            <div><h3>What this version holds</h3><p>For each of your properties in {{ v.scope_label }}</p></div>
          </header>
          <div class="pl-table-wrap vp-scroll"><table class="pl-table vp-table">
            <thead><tr><th>Property</th><th>By</th><th>Currency</th><th>Room nights</th><th>Room revenue</th><th>ADR</th><th>Total revenue</th><th></th></tr></thead>
            <tbody>
              @for (r of d.rows; track r.id) {
                <tr>
                  <td><a [appGo]="r.editor" class="pl-link"><strong>{{ r.resort }}</strong></a> <span class="db-muted">{{ r.name }}</span></td>
                  <td>@if (r.granularity) { {{ r.phasing }} } @else { <span class="dm-chip tone-idle">no figures</span> }</td>
                  <td>@if (r.currencies.length) { @for (c of r.currencies; track c) { <span class="dm-chip" [class.tone-info]="c === r.currency" [class.tone-soft]="c !== r.currency" [title]="c === r.currency ? 'Figures shown in ' + c : 'Also in ' + c">{{ c }}</span> } } @else { <span class="db-muted">{{ r.currency }}</span> }</td>
                  <td>{{ r.nights === null ? '–' : (r.nights | number: '1.0-0') }}</td>
                  <td>{{ r.room === null ? '–' : (r.room | number: '1.0-0') }}</td>
                  <td>{{ r.adr ? (r.adr | number: '1.2-2') : '–' }}</td>
                  <td>{{ r.total === null ? '–' : (r.total | number: '1.0-0') }}</td>
                  <td>@if (d.can_edit && r.lines) {
                    <button type="button" class="pl-link-danger" title="Remove this property's figures"
                            (click)="act('remove_property', { property: '' + r.id }, { title: 'Remove ' + r.resort + '?', message: 'All ' + r.lines + ' rows of ' + r.resort + ' (' + r.currencies.join(', ') + ') are removed from ' + v.name + '.', ok: 'Remove', tone: 'danger' })">Remove</button> }</td>
                </tr>
              }
            </tbody>
          </table></div>
        </article>
      </section>

      <!-- 2 daily phasing -->
      <section id="phasing" class="vp-section">
        <div class="db-section-head"><h2><span class="vp-num">2</span> Daily phasing <span class="dm-chip tone-idle">optional</span></h2><p>@if (d.by_day) { {{ d.by_day }} propert{{ d.by_day === 1 ? 'y is' : 'ies are' }} by day } @else { Still by month: the Dashboard spreads each month evenly }</p></div>
        <article class="db-panel">
          <p class="db-small db-muted vp-text">How each month is spread over its days, so the Dashboard can compare any period. Month totals stay exactly as they are; only the split over the days changes. Room nights follow the nights pattern, room revenue and extra lines the revenue pattern, rooms available stay even.</p>
          @if (d.can_edit && d.has_figures) {
            <form class="pl-form pl-phase" (submit)="phase($event, prop.value)">
              <label>Spread <select [value]="method()" (change)="method.set($any($event.target).value)">
                @for (m of d.phasing_methods; track m[0]) { <option [value]="m[0]" [selected]="m[0] === method()">{{ m[1] }}</option> }
                <option value="month">Back to months</option>
              </select></label>
              <label>for <select #prop><option value="">every property with figures</option>
                @for (r of d.rows; track r.id) { @if (r.lines) { <option [value]="r.id">{{ r.resort }} · {{ r.name }}</option> } }
              </select></label>
              @if (method() === 'weekday') {
                <span class="pl-weekdays">
                  @for (w of d.weekdays; track $index) { <label>{{ w }} <input type="number" min="0" step="1" [value]="weights[$index]" (input)="weights[$index] = $any($event.target).value"></label> }
                </span>
              }
              <button type="submit" class="btn btn-secondary btn-sm"><i class="fas fa-stream"></i> Apply</button>
              <p class="db-small db-muted pl-phase-help">
                @switch (method()) {
                  @case ('even') { Every day of the month the same. }
                  @case ('weekday_ly') { Each property's own weekday mix of {{ v.year - 1 }} (average room nights and revenue per weekday over the year). }
                  @case ('weekday') { Your weights per weekday, 100 = an average day (e.g. 130 on Friday and Saturday, 85 on Sunday). }
                  @case ('last_year') { {{ v.year - 1 }} day by day, on the same weekday (52 weeks earlier), so last year's events shape each month. Months without figures last year stay even. }
                  @case ('month') { One line per month again; the Dashboard spreads it evenly. }
                }
                Single days can then be changed in the editor's day view.
              </p>
            </form>
          } @else if (d.can_edit) { <p class="db-empty">Enter or load the figures first (step 1).</p> }
          @else { <p class="db-empty">Phasing is set while the version is a draft.</p> }
        </article>
      </section>

      <!-- 3 approval & activation -->
      <section id="approval" class="vp-section">
        <div class="db-section-head"><h2><span class="vp-num">3</span> Approval &amp; activation</h2><p>Last: when the figures are ready, send them for approval; an Owner or Admin approves, then makes the version active</p></div>
        @if (v.status === 'draft') {
          <div class="pl-approval" [class.is-waiting]="v.awaiting_approval" [class.is-back]="!v.awaiting_approval && v.review_note" [class.is-focus]="review()">
            <i class="fas" [class.fa-hourglass-half]="v.awaiting_approval" [class.fa-undo]="!v.awaiting_approval && v.review_note" [class.fa-paper-plane]="!v.awaiting_approval && !v.review_note"></i>
            <div class="pl-approval-body">
              @if (v.awaiting_approval) {
                <strong>Waiting for approval</strong>
                <span>Sent by {{ v.submitted_by || 'someone' }} on {{ v.submitted_at | date: 'd MMM y HH:mm' }}@if (v.submit_note) {: “{{ v.submit_note }}”}.
                  Approvers: {{ d.approvers.length ? d.approvers.join(', ') : 'none' }}.</span>
                @if (d.can_approve) {
                  <div class="pl-approval-actions">
                    <button type="button" class="btn btn-primary btn-sm" (click)="act('approve', {}, { title: 'Approve this ' + d.plan.noun + '?', ok: 'Approve', message: v.name + ' (' + v.year + ', ' + v.scope_label + ') becomes approved; its figures can then no longer be changed unless it goes back to draft.' })"><i class="fas fa-check"></i> Approve</button>
                    <a [appGo]="v.editor" class="btn btn-secondary btn-sm"><i class="fas fa-table"></i> Review figures</a>
                    <form class="pl-form pl-sendback" (submit)="$event.preventDefault(); act('send_back', { note: back.value })">
                      <input #back type="text" maxlength="500" required [placeholder]="'What should change? (sent to ' + (v.submitted_by || 'the submitter') + ')'" aria-label="Note for sending back">
                      <button type="submit" class="btn btn-secondary btn-sm"><i class="fas fa-undo"></i> Send back</button>
                    </form>
                  </div>
                } @else if (d.can_edit) {
                  <div class="pl-approval-actions">
                    <button type="button" class="btn btn-secondary btn-sm" (click)="act('withdraw', {}, { title: 'Withdraw the approval request?', message: 'The approvers\\' notifications are cleared; you can send it again later.', ok: 'Withdraw', tone: 'warning' })">Withdraw request</button>
                  </div>
                }
              } @else {
                @if (v.review_note) {
                  <strong>Sent back@if (v.reviewed_by) { by {{ v.reviewed_by }}}</strong>
                  <span>“{{ v.review_note }}” Change the figures, then send it again.</span>
                } @else {
                  <strong>{{ d.has_figures ? 'Ready to send?' : 'Not ready yet' }}</strong>
                  <span>@if (d.has_figures) { When the figures are complete, send this version for approval: {{ d.approvers.length ? d.approvers.slice(0, 5).join(', ') : 'nobody can approve it yet' }}@if (d.approvers.length > 5) { and {{ d.approvers.length - 5 }} more} get a notification. } @else { Enter or load the figures first (step 1). }</span>
                }
                @if (d.can_edit && d.has_figures) {
                  <form class="pl-form pl-sendback" (submit)="$event.preventDefault(); act('submit', { note: note.value }, { title: 'Send ' + v.name + ' for approval?', ok: 'Send', message: d.approvers.length + ' approver' + (d.approvers.length === 1 ? '' : 's') + ' will get a notification with a link to approve it.' })">
                    <input #note type="text" maxlength="500" placeholder="Note for the approvers (optional)" aria-label="Note for the approvers">
                    <button type="submit" class="btn btn-primary btn-sm"><i class="fas fa-paper-plane"></i> Send for approval</button>
                  </form>
                }
                @if (d.can_approve && d.has_figures) {
                  <span class="pl-inline vp-direct"><span class="db-small db-muted">As an Owner or Admin you can also</span> <button type="button" class="pl-link" (click)="act('approve', {}, { title: 'Approve directly?', ok: 'Approve', message: v.name + ' becomes approved without the request step; its figures can then no longer be changed unless it goes back to draft.' })">approve it directly</button></span>
                }
              }
            </div>
          </div>
        } @else {
          <div class="pl-approval is-approved">
            <i class="fas" [class.fa-check-circle]="v.is_active" [class.fa-stamp]="!v.is_active"></i>
            <div class="pl-approval-body">
              <strong>{{ v.status_display }}{{ v.is_active ? ' and active' : '' }}</strong>
              <span>@if (v.is_active) { The {{ d.plan.noun }} in force for {{ v.scope_label }} (where no more specific version is active): it feeds the Dashboard. } @else { Not active yet: make it active so it becomes the {{ v.year }} {{ d.plan.noun }} in force for {{ v.scope_label }}. }
                @if (v.status === 'approved') { Lock it to make it final.}</span>
              @if (d.can_approve) {
                <div class="pl-approval-actions">
                  @if (!v.is_active) { <button type="button" class="btn btn-sm btn-ok" (click)="act('activate')"><i class="fas fa-check-circle"></i> Make active</button> }
                  @if (v.status === 'approved') {
                    <button type="button" class="btn btn-sm btn-lock" (click)="act('lock', {}, { title: 'Lock this version?', ok: 'Lock', tone: 'warning', message: v.name + ' becomes final: no more changes to its figures. Only an Owner or Admin can unlock it.' })"><i class="fas fa-lock"></i> Lock</button>
                    @if (!v.is_active) { <button type="button" class="btn btn-sm btn-soft" (click)="act('reopen')"><i class="fas fa-undo"></i> Back to draft</button> }
                  }
                  @if (v.status === 'locked') { <button type="button" class="btn btn-sm btn-warn" (click)="act('unlock', {}, { title: 'Unlock this version?', ok: 'Unlock', tone: 'warning', message: v.name + ' goes back to approved; from there it can return to draft and be changed.' + (v.is_active ? ' It stays the active ' + d.plan.noun + '.' : '') })"><i class="fas fa-lock-open"></i> Unlock</button> }
                  @if (v.is_active) { <button type="button" class="btn btn-sm btn-danger-soft" (click)="act('deactivate', {}, { title: 'Deactivate ' + v.name + '?', ok: 'Deactivate', tone: 'warning', message: 'Its properties fall back to a broader active version (cluster or organization), or have no ' + d.plan.noun + ' on the Dashboard.' })"><i class="fas fa-power-off"></i> Deactivate</button> }
                </div>
              } @else { <span class="db-small db-muted">Only an Owner or Admin can activate, lock or unlock it.</span> }
            </div>
          </div>
        }
      </section>

      <!-- 4 database -->
      @let p = d.published;
      <section id="database" class="vp-section">
        <div class="db-section-head"><h2><span class="vp-num">4</span> Database</h2><p>Where Power BI reads the {{ d.plan.noun }}: the table <code>{{ p.table }}</code></p></div>
        <div class="pl-db" [class.is-missing]="!p.available" [class.is-ok]="p.available && p.rows && p.in_step && v.status !== 'draft'" [class.is-idle]="p.available && !(p.rows && p.in_step && v.status !== 'draft')">
          <i class="fas fa-database"></i>
          <div>
            <strong>Database table <code>{{ p.table }}</code></strong>
            @if (!p.available) {
              @if (p.outdated) { <span>was created by an older version of the script and lacks newer columns (<code>in_force</code>, <code>scope</code>, <code>capacity</code>, <code>currency</code>): figures are only kept in the portal. Ask the site team to run <code>scripts/dashboard_views.sql</code> again (rows are kept), then load this version.</span> }
              @else { <span>does not exist yet, so figures are only kept in the portal. Ask the site team to run <code>scripts/dashboard_views.sql</code> as the database owner, then load this version.</span> }
            } @else if (p.rows) {
              <span>{{ p.rows | number }} rows (by day) for {{ p.properties }} propert{{ p.properties === 1 ? 'y' : 'ies' }}, total revenue {{ p.total_revenue | number: '1.0-0' }}, loaded {{ p.published_at | date: 'd MMM y HH:mm' }}@if (v.is_active) {; in force (<code>in_force</code>) for {{ p.in_force }} of its propert{{ p.properties === 1 ? 'y' : 'ies' }}} @else {; status {{ v.status_display.toLowerCase() }}, not in force}.
                @if (v.status === 'draft') { Kept up to date as you change the figures; Power BI only counts rows <code>in_force</code>, so a draft never shows as the {{ d.plan.noun }}. }</span>
            } @else { <span>no rows for this version yet.</span> }
          </div>
          @if (p.available) {
            @if (d.busy.plan_publish) { <button type="button" class="btn btn-sm btn-primary" disabled><i class="fas fa-circle-notch fa-spin"></i> Loading into database…</button> }
            @else if (d.db_current && v.status !== 'draft') { <button type="button" class="btn btn-sm btn-done" disabled [title]="'The table holds this version as it is: nothing changed since ' + (p.published_at | date: 'd MMM y HH:mm')"><i class="fas fa-check"></i> Already loaded into database</button> }
            @else { <button type="button" class="btn btn-sm" [class.btn-primary]="d.can_publish" [class.btn-secondary]="!d.can_publish" [disabled]="!d.can_publish"
                            [title]="d.can_publish ? 'Rewrite this version\\'s rows in the table' : (v.status === 'draft' ? 'Approve the ' + d.plan.noun + ' first' : 'Only an Owner, Admin or Manager can load it')" (click)="act('publish')"><i class="fas fa-sync-alt"></i> Load into database</button> }
          }
        </div>
        @if (v.status === 'draft' && p.available) { <p class="db-small db-muted vp-text"><i class="fas fa-lock"></i> <em>Load into database</em> is available once the {{ d.plan.noun }} is approved (step 3).</p> }
      </section>
    </div>
    }`,
})
export class PlanVersionPage {
  private api = inject(PlanningApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  readonly kind = input<PlanKind>('budget');
  readonly id = input<string>('');
  readonly review = input<string>();
  readonly data = signal<VersionPage | null>(null);
  readonly flash = signal<Flash | null>(history.state?.notice ? { level: history.state.level ?? 'success', text: history.state.notice } : null);
  readonly result = signal<VersionPage['upload_result']>(null);
  readonly hover = signal(false);
  readonly left = signal(30);
  readonly method = signal('weekday_ly');
  readonly busy = signal(false);
  readonly flashClass = flashClass;
  weights = ['100', '100', '100', '100', '100', '100', '100'];
  private poll?: ReturnType<typeof setTimeout>;
  private tick?: ReturnType<typeof setInterval>;
  private scrolled = false;

  constructor() {
    effect(onCleanup => {
      const kind = this.kind(), id = +this.id();
      untracked(() => this.load(kind, id));
      onCleanup(() => { clearTimeout(this.poll); clearInterval(this.tick); });
    });
  }

  private load(kind = this.kind(), id = +this.id()) {
    clearTimeout(this.poll);
    this.api.version(kind, id).subscribe(d => {
      this.data.set(d);
      this.heading.set(d.version.name, `${d.plan.label} ${d.version.year} · ${d.version.scope_label}`);
      if (d.upload_result) this.showResult(d.upload_result);
      if (d.busy.plan_upload || d.busy.plan_publish) this.poll = setTimeout(() => this.load(), 4000);
      if (!this.scrolled && location.hash) { this.scrolled = true; setTimeout(() => this.scrollTo(location.hash.slice(1))); }
    });
  }

  /** The file load's result: closes by itself after 30 seconds (paused while the mouse is over it). */
  private showResult(r: NonNullable<VersionPage['upload_result']>) {
    this.result.set(r);
    this.left.set(30);
    clearInterval(this.tick);
    this.tick = setInterval(() => {
      if (this.hover()) return;
      this.left.update(n => n - 1);
      if (this.left() <= 0) { this.result.set(null); clearInterval(this.tick); }
    }, 1000);
  }

  tone() { const s = this.data()!.version.status; return s === 'draft' ? 'tone-idle' : s === 'approved' ? 'tone-info' : 'tone-soft'; }
  granularity(g: Record<string, string>) { return Object.entries(g).map(([r, x]) => `${r} ${x.toLowerCase()}`).join(', '); }
  scrollTo(key: string) { document.getElementById(key)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  private say(o: Outcome) { this.flash.set({ level: o.level, text: o.message }); window.scrollTo({ top: 0, behavior: 'smooth' }); }

  async act(action: string, extra: Record<string, string> = {}, confirm?: ConfirmOptions) {
    if (confirm && !(await askConfirm(confirm))) return;
    this.busy.set(true);
    this.api.action(this.kind(), +this.id(), { action, ...extra }).subscribe({
      next: o => { this.busy.set(false); follow(this.router, o, () => { this.say(o); this.load(); }); },
      error: err => { this.busy.set(false); this.say(outcomeOf(err)); this.load(); },
    });
  }

  async phase(e: Event, property: string) {
    e.preventDefault();
    const extra: Record<string, string> = { method: this.method(), property };
    if (this.method() === 'weekday') this.weights.forEach((w, i) => extra['w' + i] = w);
    await this.act('phase', extra, { title: 'Spread the months over their days?', ok: 'Apply',
      message: 'Month totals stay the same; the days are spread again in every currency, and days changed by hand are replaced.' });
  }

  template(granularity: string) {
    downloadTemplate(this.api, this.kind(), { version: this.id(), granularity }, o => this.say(o));
  }

  upload(e: Event, file: HTMLInputElement) {
    e.preventDefault();
    if (!file.files?.length) return;
    const form = new FormData();
    form.append('file', file.files[0]);
    this.busy.set(true);
    this.api.upload(this.kind(), +this.id(), form).subscribe({
      next: o => { this.busy.set(false); file.form?.reset(); if (o.message) this.say(o); this.load(); },
      error: err => { this.busy.set(false); this.say(outcomeOf(err)); },
    });
  }
}
