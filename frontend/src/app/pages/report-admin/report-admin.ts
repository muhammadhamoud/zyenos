import { Component, ElementRef, effect, inject, signal, viewChild } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { askConfirm } from '../../shared/confirm';
import { Snackbar } from '../../shared/snackbar';

export interface AdminReport {
  id: number | null; group: number | null; name: string; slug: string; description: string; powerbi_report_id: string;
  workspace_id: string; dataset_id: string; embed_url: string; allowed_roles: string; sort_order: number; is_active: boolean;
}
export interface AdminGroup {
  id: number | null; name: string; slug: string; description: string; icon: string; color: string; sort_order: number;
  is_active: boolean; properties: number; organizations: number; reports: AdminReport[];
}
interface AdminData { groups: AdminGroup[]; colors: string[]; roles: string[]; }
type Draft = { kind: 'group'; value: AdminGroup } | { kind: 'report'; value: AdminReport };

const BASE = '/api/app/report-admin';

/** Reports & groups (site owner, account menu): the Power BI report catalog. Who sees a group is set on
 *  Subscriptions (/app/subscriptions). API: apps/api/app/report_admin.py. */
@Component({
  selector: 'app-report-admin',
  imports: [RouterLink],
  template: `
    @let d = data();
    <div class="card">
      <div class="toolbar">
        <p class="text-sm text-slate-600 dark:text-slate-300">Groups and their Power BI reports. Who sees a group is set on
          <a routerLink="/subscriptions" class="link">Subscriptions</a>.</p>
        <div class="toolbar-actions">
          <a routerLink="/report-admin/ids" class="btn btn-secondary btn-sm"><i class="fas fa-file-excel"></i> Power BI ids from Excel</a>
          <button type="button" class="btn btn-primary btn-sm" (click)="newGroup()"><i class="fas fa-plus"></i> New group</button>
        </div>
      </div>
    </div>

    <!-- the editor is a modal dialog (Esc or Cancel closes it; a click outside does not, so typing isn't lost) -->
    <dialog #dlg class="cf-dialog w-[min(56rem,calc(100vw-2rem))]" aria-labelledby="ra-title" (close)="draft.set(null)">
    @if (draft(); as dr) {
      <form class="space-y-4 p-5" (submit)="save($event)">
        <div class="flex items-start justify-between gap-3">
          <h2 id="ra-title" class="text-base font-semibold text-slate-900 dark:text-white">
            {{ dr.value.id ? 'Edit' : 'New' }} {{ dr.kind === 'group' ? 'report group' : 'report' }}</h2>
          <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Close" (click)="draft.set(null)"><i class="fas fa-times"></i></button>
        </div>
        @if (errors()['__all__']) { <div class="dm-note">{{ errors()['__all__'].join(' ') }}</div> }
        @if (dr.kind === 'group') {
          <div class="grid gap-4 md:grid-cols-3">
            <label class="fx-label md:col-span-2">Name<input class="field mt-1 w-full" maxlength="120" required [value]="dr.value.name" (input)="set('name', $any($event.target).value)">
              @for (e of errors()['name'] ?? []; track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label">Slug (address)<input class="field mt-1 w-full" maxlength="140" placeholder="from the name" [value]="dr.value.slug" (input)="set('slug', $any($event.target).value)">
              @for (e of errors()['slug'] ?? []; track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label">Icon (Font Awesome)
              <span class="mt-1 flex items-center gap-2"><span class="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 dark:bg-slate-800" [class]="'text-' + dr.value.color + '-600'"><i class="fas" [class]="dr.value.icon || 'fa-folder'"></i></span>
              <input class="field w-full" placeholder="fa-chart-line" [value]="dr.value.icon" (input)="set('icon', $any($event.target).value)"></span></label>
            <label class="fx-label">Colour
              <select class="field mt-1 w-full" (change)="set('color', $any($event.target).value)">
                @for (c of d?.colors ?? []; track c) { <option [value]="c" [selected]="c === dr.value.color">{{ c }}</option> }
              </select></label>
            <label class="fx-label">Order<input class="field mt-1 w-full" type="number" min="0" [value]="dr.value.sort_order" (input)="set('sort_order', +$any($event.target).value)"></label>
            <label class="fx-label md:col-span-3">Description<textarea class="field mt-1 w-full" rows="2" [value]="dr.value.description" (input)="set('description', $any($event.target).value)"></textarea></label>
          </div>
        } @else {
          <div class="grid gap-4 md:grid-cols-3">
            <label class="fx-label">Group
              <select class="field mt-1 w-full" (change)="set('group', +$any($event.target).value)">
                @for (g of d?.groups ?? []; track g.id) { <option [value]="g.id" [selected]="g.id === dr.value.group">{{ g.name }}</option> }
              </select>
              @for (e of errors()['report_group'] ?? []; track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label">Name<input class="field mt-1 w-full" maxlength="140" required [value]="dr.value.name" (input)="set('name', $any($event.target).value)">
              @for (e of errors()['name'] ?? []; track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label">Slug (address)<input class="field mt-1 w-full" maxlength="160" placeholder="from the name" [value]="dr.value.slug" (input)="set('slug', $any($event.target).value)">
              @for (e of errors()['slug'] ?? []; track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label">Power BI report id<input class="field mt-1 w-full font-mono text-xs" placeholder="00000000-0000-0000-0000-000000000000" [value]="dr.value.powerbi_report_id" (input)="set('powerbi_report_id', $any($event.target).value)">
              @for (e of errors()['powerbi_report_id'] ?? []; track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label">Workspace id<input class="field mt-1 w-full font-mono text-xs" [value]="dr.value.workspace_id" (input)="set('workspace_id', $any($event.target).value)">
              @for (e of errors()['workspace_id'] ?? []; track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label">Dataset id (optional)<input class="field mt-1 w-full font-mono text-xs" [value]="dr.value.dataset_id" (input)="set('dataset_id', $any($event.target).value)"></label>
            <label class="fx-label md:col-span-2">Embed URL (optional: built from the two ids)<input class="field mt-1 w-full text-xs" [value]="dr.value.embed_url" (input)="set('embed_url', $any($event.target).value)">
              @for (e of errors()['embed_url'] ?? []; track e) { <span class="help-error">{{ e }}</span> }</label>
            <label class="fx-label">Order<input class="field mt-1 w-full" type="number" min="0" [value]="dr.value.sort_order" (input)="set('sort_order', +$any($event.target).value)"></label>
            <div class="fx-label md:col-span-3">Roles that may open it <span class="font-normal text-slate-500">(none ticked: everyone whose property subscribes to the group)</span>
              <div class="mt-1 flex flex-wrap gap-3">
                @for (r of d?.roles ?? []; track r) {
                  <label class="help-inline-check"><input type="checkbox" [checked]="hasRole(r)" (change)="toggleRole(r, $any($event.target).checked)"> {{ r }}</label>
                }
              </div>
            </div>
            <label class="fx-label md:col-span-3">Description<textarea class="field mt-1 w-full" rows="2" [value]="dr.value.description" (input)="set('description', $any($event.target).value)"></textarea></label>
          </div>
        }
        <label class="help-inline-check"><input type="checkbox" [checked]="dr.value.is_active" (change)="set('is_active', $any($event.target).checked)"> Active (shown to users)</label>
        <div class="flex items-center justify-between">
          <button type="button" class="btn btn-secondary btn-sm" (click)="draft.set(null)">Cancel</button>
          <button class="btn btn-primary" type="submit" [disabled]="busy()"><i class="fas fa-check"></i> Save</button>
        </div>
      </form>
    }
    </dialog>

    @for (g of d?.groups ?? []; track g.id) {
      <div class="card mt-4" [class.opacity-60]="!g.is_active">
        <div class="toolbar">
          <div class="flex min-w-0 items-center gap-3">
            <span class="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 dark:bg-slate-800" [class]="'text-' + g.color + '-600 dark:text-' + g.color + '-400'"><i class="fas" [class]="g.icon"></i></span>
            <div class="min-w-0">
              <p class="truncate font-semibold text-slate-900 dark:text-white">{{ g.name }} @if (!g.is_active) { <span class="badge badge-warning">Inactive</span> }</p>
              <p class="text-xs text-slate-500">{{ g.reports.length }} report{{ g.reports.length === 1 ? '' : 's' }} · {{ g.properties }} propert{{ g.properties === 1 ? 'y' : 'ies' }} · {{ g.organizations }} organization{{ g.organizations === 1 ? '' : 's' }} subscribed</p>
            </div>
          </div>
          <div class="toolbar-actions">
            <button type="button" class="btn btn-secondary btn-sm" (click)="newReport(g)"><i class="fas fa-plus"></i> Report</button>
            <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Edit group" (click)="edit({ kind: 'group', value: g })"><i class="fas fa-pen"></i></button>
            <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" title="Delete group" (click)="remove('group', g)"><i class="fas fa-trash"></i></button>
          </div>
        </div>
        @if (g.reports.length) {
          <div class="table-wrap">
            <!-- fixed layout and widths: every group's table lines up with the others -->
            <table class="data-table table-fixed min-w-[56rem]">
              <colgroup><col><col class="w-80"><col class="w-44"><col class="w-20"><col class="w-24"></colgroup>
              <thead><tr><th>Report</th><th>Power BI ids</th><th>Roles</th><th class="text-right">Order</th><th></th></tr></thead>
              <tbody>
                @for (r of g.reports; track r.id) {
                  <tr [class.opacity-60]="!r.is_active">
                    <td class="break-words"><span class="font-medium">{{ r.name }}</span> @if (!r.is_active) { <span class="badge badge-warning">Inactive</span> }<br><span class="text-xs text-slate-500">{{ r.slug }}</span></td>
                    <td class="font-mono text-xs text-slate-500">@if (r.powerbi_report_id && r.workspace_id) { {{ r.powerbi_report_id }}<br>{{ r.workspace_id }} } @else { <span class="badge badge-info font-sans">Power BI to connect</span> }</td>
                    <td class="break-words text-sm">{{ r.allowed_roles || 'Everyone' }}</td>
                    <td class="text-right">{{ r.sort_order }}</td>
                    <td class="whitespace-nowrap text-right">
                      <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Edit report" (click)="edit({ kind: 'report', value: r })"><i class="fas fa-pen"></i></button>
                      <button type="button" class="btn btn-ghost btn-sm btn-icon text-rose-600" title="Delete report" (click)="remove('report', r)"><i class="fas fa-trash"></i></button>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        } @else { <p class="px-5 pb-4 text-sm text-slate-500">No report in this group yet.</p> }
      </div>
    } @empty {
      @if (d) { <div class="card mt-4 p-8 text-center text-slate-500">No report group yet. Start with <b>New group</b>.</div> }
    }`,
})
export class ReportAdminPage {
  private http = inject(HttpClient);
  private snack = inject(Snackbar);
  private session = inject(SessionStore);
  readonly data = signal<AdminData | null>(null);
  readonly draft = signal<Draft | null>(null);
  readonly errors = signal<Record<string, string[]>>({});
  readonly busy = signal(false);

  private dlg = viewChild.required<ElementRef<HTMLDialogElement>>('dlg');

  constructor() {
    this.load();
    effect(() => {   // the dialog follows the draft: open while there is one
      const d = this.dlg().nativeElement, open = !!this.draft();
      if (open && !d.open) d.showModal();
      else if (!open && d.open) d.close();
    });
  }

  load() { this.http.get<AdminData>(`${BASE}/`).subscribe(d => this.data.set(d)); }

  newGroup() {
    const n = this.data()?.groups.length ?? 0;
    this.edit({ kind: 'group', value: { id: null, name: '', slug: '', description: '', icon: 'fa-chart-column', color: 'sky',
      sort_order: (n + 1) * 10, is_active: true, properties: 0, organizations: 0, reports: [] } });
  }

  newReport(g: AdminGroup) {
    this.edit({ kind: 'report', value: { id: null, group: g.id, name: '', slug: '', description: '', powerbi_report_id: '',
      workspace_id: g.reports[0]?.workspace_id ?? '', dataset_id: '', embed_url: '', allowed_roles: '',
      sort_order: (g.reports.length + 1) * 10, is_active: true } });
  }

  edit(d: Draft) {
    this.errors.set({});
    this.draft.set({ kind: d.kind, value: { ...d.value } } as Draft);
  }

  set(key: string, value: unknown) {
    const d = this.draft();
    if (d) this.draft.set({ kind: d.kind, value: { ...d.value, [key]: value } } as Draft);
  }

  hasRole(r: string) {
    const d = this.draft();
    return d?.kind === 'report' && d.value.allowed_roles.split(',').map(x => x.trim()).includes(r);
  }

  toggleRole(r: string, on: boolean) {
    const d = this.draft();
    if (d?.kind !== 'report') return;
    const roles = new Set(d.value.allowed_roles.split(',').map(x => x.trim()).filter(Boolean));
    on ? roles.add(r) : roles.delete(r);
    this.set('allowed_roles', [...roles].join(', '));
  }

  save(e: Event) {
    e.preventDefault();
    const d = this.draft();
    if (!d) return;
    const v = d.value;
    const body = d.kind === 'group' ? v : { ...v, report_group: (v as AdminReport).group };
    const url = `${BASE}/${d.kind === 'group' ? 'groups' : 'reports'}/${v.id ? v.id + '/' : ''}`;
    this.busy.set(true);
    this.http.post<{ message: string }>(url, body).subscribe({
      next: r => { this.busy.set(false); this.draft.set(null); this.snack.success(r.message); this.load(); this.refreshMenu(); },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        this.errors.set(err.error?.errors ?? { __all__: [err.error?.detail ?? 'Not saved.'] });
      },
    });
  }

  async remove(kind: 'group' | 'report', item: AdminGroup | AdminReport) {
    const extra = kind === 'group' && (item as AdminGroup).reports.length
      ? ` Its ${(item as AdminGroup).reports.length} report(s) and every subscription to it are deleted too.` : '';
    if (!await askConfirm({ title: `Delete ${kind}`, message: `Delete "${item.name}"?${extra}`, ok: 'Delete', tone: 'danger' })) return;
    this.http.delete<{ message: string }>(`${BASE}/${kind === 'group' ? 'groups' : 'reports'}/${item.id}/`).subscribe(r => {
      this.snack.success(r.message); this.load(); this.refreshMenu();
    });
  }

  /** The header's Reports menu follows the catalog without a reload. */
  private refreshMenu() { this.session.refreshScope(); }
}
