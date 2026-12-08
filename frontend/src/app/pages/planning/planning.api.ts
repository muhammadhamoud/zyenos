import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Router } from '@angular/router';
import { Link } from '../../core/models';
import type { ChartData } from './plan-chart';

/** Budget and Forecast (apps/api/app/planning.py). Budget, the user forecast and the actual update are the same pages
 *  with another kind. An actual update: the four extra lines, by month, months that have started (actuals.py). */
export type PlanKind = 'budget' | 'forecast' | 'actual';
export interface Plan { kind: PlanKind; label: string; noun: string; noun_plural: string; label_plural: string; is_forecast: boolean; is_actual: boolean; }
export interface Adjustments {
  months: string[]; open: boolean[]; properties: number;
  tables: { currency: string; rows: { code: string; name: string; cells: number[]; total: number }[]; total: number[]; year_total: number }[];
}
export interface Version {
  id: number; name: string; year: number; description: string; scope: string; scope_display: string; target_name: string; scope_label: string;
  status: 'draft' | 'approved' | 'locked'; status_display: string; is_active: boolean; is_editable: boolean; awaiting_approval: boolean;
  submitted_at: string | null; submitted_by: string; submit_note: string; review_note: string; reviewed_by: string;
  approved_at: string | null; approved_by: string; updated_at: string | null; based_on: { name: string; year: number } | null;
  n_props: number | null; n_lines: number | null; open: Link; editor: Link;
}
export interface SetupStep { key: string; n: number; icon: string; title: string; tip: string; summary: string; tone: string; state: string; }
export interface Choice { id: number; name: string; }
export interface SystemRow {
  id: number; resort: string; name: string; stale: boolean; suspect: string[]; open: Link;
  run: { as_of: string; currency: string; methods: [string, string, string][];
         d30: Window; d90: Window } | null;
}
interface Window { nights: number; otb: number; revenue: number; occupancy: number | null; otb_occupancy: number | null; }
export interface MappingLinks { segments: Link; special_days: Link; special_events: Link; calendar: Link; }
export interface PlanHome {
  plan: Plan; year: number; years: number[]; scope_label: string; scope_count: number; budget_count: number;
  steps: SetupStep[]; can_edit: boolean; can_approve: boolean; versions: Version[]; draft_ids: number[];
  new: { organizations: Choice[]; clusters: Choice[]; properties: Choice[]; default_property: number | null;
         copy_sources: { value: string; name: string }[]; budget_sources: { value: string; name: string }[] };
  segments: { resort: string; name: string; segments: number }[]; extra_labels: string[];
  chart: ChartData | null; chart_open: Record<string, Link>; no_budget: string[]; days_url: string; links: MappingLinks;
  system?: { rows: SystemRow[]; without: number; running: boolean; can_run: boolean; open: Link };
  adjustments?: Adjustments;
}
export interface VersionRow {
  id: number; resort: string; name: string; lines: number; granularity: string | null; phasing: string; currency: string; currencies: string[];
  nights: number | null; room: number | null; total: number | null; adr: number | null; editor: Link;
}
export interface UploadResult {
  ok: boolean; file: string; created: number; skipped: number; properties: string[]; errors: [number | null, string][];
  error_count: number; granularity: Record<string, string>;
}
export interface VersionPage {
  plan: Plan; version: Version;
  steps: { key: string; n: number; title: string; done: boolean; current: boolean; optional?: boolean; waiting?: boolean; note: string }[];
  guide: string; has_figures: boolean; by_day: number; rows: VersionRow[];
  uploads: { file_name: string; rows: number; properties: string; granularity: string; created_at: string; by: string }[];
  can_edit: boolean; can_approve: boolean; can_delete: boolean; is_older: boolean; can_publish: boolean; approvers: string[];
  upload_result: UploadResult | null; busy: { plan_upload?: boolean; plan_publish?: boolean };
  published: { available: boolean; table: string; outdated?: boolean; rows?: number; properties?: number; published_at?: string | null;
               total_revenue?: number; in_step?: boolean; in_force?: number };
  db_current: boolean; phasing_methods: [string, string][]; weekdays: string[]; home: Link;
}
export interface EditorFrame {
  plan: Plan; version: Version; properties: { id: number; resort: string; name: string }[];
  property: { id: number; resort: string; name: string } | null; can_edit: boolean; month_names: string[]; grid: string;
}
/** The grid as apps/planning/budget/services.grid answers it (budget:grid). Cells are [room nights, revenue]. */
export interface Grid {
  months: string[]; weekend: boolean[]; month: number | null; currency: string; currencies: string[]; base_currency: string;
  granularity: 'day' | 'month' | null; phasing: string; capacity: (number | null)[]; capacity_set: boolean[];
  rows: { key: string; code: string; name: string; group: string; kind: string; at_hand?: boolean; cells: [number, number][] }[];
  room: [number, number][]; extra: number[]; total_revenue: number[];
  /** Columns that can change (an actual update: the months that have started). */
  open: boolean[]; kind: PlanKind;
  present?: string[];
}
export interface FcCell { nights: number; revenue: number; adr: number | null; }
export interface FcTotal { nights: number; revenue: number; low: number; high: number; otb: number; actual: number; ml: number; pickup: number; ly: number;
  occupancy: number | null; adr: number | null; revpar: number | null; capacity: number; }
export interface SystemPage {
  property: { id: number; resort: string; name: string } | null; properties: { id: number; resort: string }[];
  run: { as_of: string; horizon_days: number; created_at: string; currency: string; training_rows: number | null; features: number | null } | null;
  view: 'month' | 'day'; by: 'segment' | 'market'; metric: 'nights' | 'revenue' | 'adr';
  table: { columns: { date: string; label: string | number; dow?: string; past?: boolean; weekend?: boolean; partial?: boolean }[];
           rows: { key: string; label: string; cells: FcCell[]; nights: number; revenue: number; adr: number | null }[];
           totals: FcTotal[]; end?: string } | null;
  sums: { nights: number; revenue: number; otb: number; actual: number; adr: number | null; occupancy: number | null; revpar: number | null } | null;
  month: string | null; months: string[]; drafts: Choice[];
  metrics_rows: { bucket: string; chosen: string; methods: { key: string; text: string }[]; revenue_text: string }[];
  method_heads: string[]; importance: { label: string; text: string; width: number }[];
  metric_choices: [string, string][]; month_options: [number, string][]; this_month: number; suspect: string[];
  running: boolean; can_run: boolean;
  history: { as_of: string; created_at: string; by: string; seconds: number | null; is_latest: boolean }[];
  links: MappingLinks & { home: Link; calendar_property: Link };
}
export interface Outcome { level: string; message: string; next: Link; }

@Injectable({ providedIn: 'root' })
export class PlanningApi {
  private http = inject(HttpClient);
  private base(kind: PlanKind) { return `/api/app/planning/${kind}`; }
  home(kind: PlanKind, query: Record<string, string>) { return this.http.get<PlanHome>(`${this.base(kind)}/`, { params: query }); }
  create(kind: PlanKind, body: Record<string, string>) { return this.http.post<Outcome>(`${this.base(kind)}/versions/new/`, body); }
  version(kind: PlanKind, id: number) { return this.http.get<VersionPage>(`${this.base(kind)}/versions/${id}/`); }
  action(kind: PlanKind, id: number, body: Record<string, string>) { return this.http.post<Outcome>(`${this.base(kind)}/versions/${id}/action/`, body); }
  upload(kind: PlanKind, id: number, form: FormData) { return this.http.post<Outcome>(`${this.base(kind)}/versions/${id}/upload/`, form); }
  editor(kind: PlanKind, id: number, query: Record<string, string>) {
    return this.http.get<EditorFrame>(`${this.base(kind)}/versions/${id}/editor/`, { params: query });
  }
  template(kind: PlanKind, query: Record<string, string>) {
    return this.http.get(`${this.base(kind)}/template/`, { params: query, responseType: 'blob', observe: 'response',
                                                            headers: { Accept: 'application/json, */*' } });
  }
  system(query: Record<string, string>) { return this.http.get<SystemPage>('/api/app/planning/forecast/system/', { params: query }); }
  run(property: number | null) { return this.http.post<Outcome>('/api/app/planning/forecast/system/run/', { property: property ?? '' }); }
  apply(body: Record<string, string | number>) { return this.http.post<Outcome>('/api/app/planning/forecast/system/apply/', body); }
  /** The Django grid endpoint (budget:grid / forecast:grid): GET the grid, POST a change, both answer the grid. */
  grid(url: string, query: Record<string, string>) { return this.http.get<Grid>(url, { params: query }); }
  change(url: string, query: Record<string, string>, body: object) { return this.http.post<Grid>(url, body, { params: query }); }
}

/** An action's message (the 400 body carries it too). */
export function outcomeOf(err: unknown): Outcome {
  const e = err as HttpErrorResponse;
  const body = e?.error;
  if (body && typeof body === 'object' && 'message' in body) return body as Outcome;
  return { level: 'error', message: body?.detail ?? body?.error ?? 'That did not work.', next: { route: null, href: null } };
}

/** Download the template: the workbook at once, or a message (built in the background, or refused). */
export function downloadTemplate(api: PlanningApi, kind: PlanKind, query: Record<string, string>, say: (o: Outcome) => void) {
  api.template(kind, query).subscribe({
    next: async res => {
      if ((res.headers.get('Content-Type') ?? '').includes('json')) { say(JSON.parse(await res.body!.text())); return; }
      const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? `${kind}_template.xlsx`;
      const a = document.createElement('a');
      a.href = URL.createObjectURL(res.body!);
      a.download = name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    },
    error: async (err: HttpErrorResponse) => {
      try { say(JSON.parse(await (err.error as Blob).text())); }
      catch { say({ level: 'error', message: 'The template could not be built.', next: { route: null, href: null } }); }
    },
  });
}

/** After an action: go where the server went, with its message, or stay and show it. */
export function follow(router: Router, o: Outcome, here: () => void) {
  const route = o.next?.route;
  if (route && router.url.split('#')[0].split('?')[0] !== route.split('#')[0].split('?')[0]) {
    router.navigateByUrl(route, { state: { notice: o.message, level: o.level } });
  } else if (o.next?.href && !o.next.route) {
    location.href = o.next.href;
  } else here();
}
