import { PageInfo } from '../../core/models';

export interface DayCell { date: string; status: string; label: string; tone: string; icon: string; reason: string; open_request: boolean; }
export interface DayDetail extends DayCell {
  file_name: string | null; extract_ts: string | null; received_at: string | null; loaded_at: string | null; covered_by: string | null; stale: boolean;
  processes: { process: string; status: string; error: string; truncated: string[]; received: number; inserted: number; updated: number; deleted: number }[];
}
export interface ReloadReq {
  id: number; property: { id: number; name: string }; business_date: string; status: string; status_label: string; message: string;
  requested_by: string | null; created_at: string; resolved_by: string | null; resolved_at: string | null; resolution_note: string;
}
export interface DataOpsOverview {
  scope_label: string; days: number; windows: number[]; etl: boolean; is_site_team: boolean; can_send: boolean;
  dates: string[]; latest_date: string | null;
  totals: { properties: number; latest_loaded: number; latest_waiting: number; latest_missing: number; missing_days: number;
            failed_days: number; warning_days: number; covered_days: number; attention_properties: number };
  rows: { property: { id: number; name: string; resort: string }; last_loaded: string | null; days: DayCell[]; attention: DayCell[] }[];
  not_connected: string[]; open_requests: ReloadReq[];
  recent_uploads: { id: number; file_name: string; property_id: number; business_date: string; uploaded_by: string | null; created_at: string; cell: DayCell | null }[];
  statuses: { key: string; label: string; tone: string; icon: string }[];
  cover_days: number; due_hour: number; open_count: number;
}
export interface DataOpsDay {
  property: { id: number; name: string; resort: string }; cell: DayDetail; expected_name: string;
  uploads: { id: number; file_name: string; size_bytes: number; note: string; uploaded_by: string | null; created_at: string }[];
  requests: ReloadReq[]; can_send: boolean; is_site_team: boolean; prev_day: string; next_day: string | null;
}
export interface DataOpsRequests { status: string; statuses: { value: string; label: string }[]; open_count: number; page: PageInfo; items: ReloadReq[]; }
