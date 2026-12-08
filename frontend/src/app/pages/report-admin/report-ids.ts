import { Component, inject, signal } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { FilePick } from '../../shared/file-pick';

interface IdsReport {
  errors: string[]; error_count: number; warnings: string[]; lines: string[]; kept: string[];
  updated: number; unchanged: number; saved: boolean;
}
interface IdsResult { report: IdsReport | null; checked: boolean; failure: string; }

const BASE = '/api/app/report-admin/ids';

/** Power BI ids from Excel (site owner): 1. download the sheet (one row per report of the catalog, by slug, with the
 *  ids stored now); 2. check or import the filled sheet, all or nothing. Empty cells keep what is stored; ids already
 *  stored are kept unless "Replace" is ticked. API: apps/api/app/report_admin.py, rules: ids_workbook.py. */
@Component({
  selector: 'app-report-ids',
  imports: [RouterLink, FilePick],
  template: `
    <div class="mx-auto max-w-5xl space-y-4">
      @if (refused()) { <div class="dm-note"><i class="fas fa-lock"></i> {{ refused() }}</div> }
      @if (result(); as res) {
        @if (res.failure) { <p class="rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950 dark:text-rose-200"><i class="fas fa-circle-exclamation"></i> {{ res.failure }}</p> }
        @if (res.report; as r) {
          <div class="card"><div class="card-body">
            @if (r.errors.length) {
              <h2 class="font-semibold text-rose-700 dark:text-rose-300"><i class="fas fa-circle-xmark"></i> {{ r.error_count }} problem{{ r.error_count === 1 ? '' : 's' }}: nothing was saved</h2>
              <p class="mt-1 text-sm text-slate-500">Correct them in the file and load it again.</p>
              <ul class="setup-errors mt-3">@for (e of r.errors; track $index) { <li>{{ e }}</li> }</ul>
              @if (r.error_count > 150) { <p class="mt-2 text-xs text-slate-500">… and {{ r.error_count - 150 }} more.</p> }
            } @else {
              @if (res.checked) { <h2 class="font-semibold text-emerald-700 dark:text-emerald-300"><i class="fas fa-circle-check"></i> The file is correct. Nothing saved yet: importing it would update {{ r.updated }} report{{ r.updated === 1 ? '' : 's' }}, leave {{ r.unchanged }} unchanged and keep {{ r.kept.length }} stored id{{ r.kept.length === 1 ? '' : 's' }}.</h2> }
              @else { <h2 class="font-semibold text-emerald-700 dark:text-emerald-300"><i class="fas fa-circle-check"></i> Imported: {{ r.updated }} updated, {{ r.unchanged }} unchanged, {{ r.kept.length }} stored id{{ r.kept.length === 1 ? '' : 's' }} kept.</h2> }
              @if (r.lines.length) { <ul class="setup-lines mt-3">@for (l of r.lines; track $index) { <li>{{ l }}</li> }</ul> }
            }
            @if (r.kept.length) {
              <h3 class="mt-4 text-sm font-semibold">Kept (already stored; tick “Replace ids already stored” to change them)</h3>
              <ul class="setup-lines mt-1">@for (l of r.kept; track $index) { <li>{{ l }}</li> }</ul>
            }
            @if (r.warnings.length) {
              <h3 class="mt-4 text-sm font-semibold text-amber-700 dark:text-amber-300"><i class="fas fa-triangle-exclamation"></i> To look at</h3>
              <ul class="setup-lines mt-1">@for (w of r.warnings; track $index) { <li>{{ w }}</li> }</ul>
            }
          </div></div>
        }
      }

      <div class="card">
        <div class="card-body">
          <h2 class="font-semibold"><span class="setup-step">1</span> Download the sheet</h2>
          <p class="mt-1 text-sm text-slate-500">One row per report of the catalog, with the ids stored now. Fill in the report id and workspace id of each report published in Power BI, and the dataset id for row-level security. They are in the report's address: app.powerbi.com/groups/<b>workspace id</b>/reports/<b>report id</b>. Leave the grey columns as they are: the slug says which report the row is.</p>
        </div>
        <div class="flex justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
          <a class="btn btn-primary" [href]="base + '/workbook/'" download><i class="fas fa-file-arrow-down text-xs"></i> Download sheet</a>
        </div>
      </div>

      <form class="card" #up (submit)="$event.preventDefault()">
        <div class="card-body">
          <h2 class="font-semibold"><span class="setup-step">2</span> Load the filled sheet</h2>
          <p class="mt-1 text-sm text-slate-500">Rows are matched on the slug. An empty cell keeps what is stored (nothing is cleared), the embed URL is built from the two ids, and any problem means nothing is saved. <em>Check</em> shows what importing would do. A .csv with the sheet's headers works too.</p>
          <div class="mt-4 max-w-xl">
            <input type="file" name="file" accept=".xlsx,.csv" class="field w-full" aria-label="Filled sheet (.xlsx or .csv)">
          </div>
          <label class="mt-3 flex items-start gap-2 text-sm"><input type="checkbox" [checked]="overwrite()" (change)="overwrite.set($any($event.target).checked)">
            <span><span class="font-medium">Replace ids already stored</span><span class="block text-xs text-slate-500">Off: a report that already has an id keeps it, and the sheet's other value is listed as kept. On: the sheet's ids replace them (e.g. after moving reports to another workspace).</span></span></label>
        </div>
        <div class="flex items-center justify-end gap-2 border-t border-slate-100 px-4 py-3 dark:border-slate-800">
          @if (confirmLoad()) {
            <span class="mr-auto text-sm">Save the ids in this file{{ overwrite() ? ', replacing ids already stored' : '' }}?</span>
            <button type="button" class="btn btn-primary" [disabled]="busy()" (click)="send(up, 'load')">Import</button>
            <button type="button" class="btn btn-ghost" (click)="confirmLoad.set(false)">No</button>
          } @else {
            <a routerLink="/report-admin" class="btn btn-secondary">Back</a>
            <button type="button" class="btn btn-secondary" [disabled]="busy()" (click)="send(up, 'check')"><i class="fas fa-magnifying-glass text-xs"></i> Check</button>
            <button type="button" class="btn btn-primary" [disabled]="busy()" (click)="confirmLoad.set(true)"><i class="fas fa-upload text-xs"></i> Import</button>
          }
        </div>
      </form>
    </div>`,
})
export class ReportIdsPage {
  private http = inject(HttpClient);
  private session = inject(SessionStore);
  readonly base = BASE;
  readonly result = signal<IdsResult | null>(null);
  readonly overwrite = signal(false);
  readonly busy = signal(false);
  readonly confirmLoad = signal(false);
  readonly refused = signal('');

  send(form: HTMLFormElement, action: 'check' | 'load') {
    const fd = new FormData();
    const file = (form.querySelector('input[type=file]') as HTMLInputElement).files?.[0];
    if (file) fd.append('file', file);
    if (this.overwrite()) fd.append('overwrite', 'on');
    fd.append('action', action);
    this.busy.set(true);
    this.confirmLoad.set(false);
    this.http.post<IdsResult>(`${BASE}/`, fd).subscribe({
      next: r => {
        this.busy.set(false);
        this.result.set(r);
        if (r.report?.saved) this.session.refreshScope();   // the Reports menu follows the newly connected reports
      },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        if (err.status === 400 && err.error && 'failure' in err.error) this.result.set({ report: null, checked: false, ...err.error });
        else this.refused.set(err.error?.detail ?? 'Not imported.');
      },
    });
  }
}
