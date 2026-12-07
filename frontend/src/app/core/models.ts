/* The JSON the Django API returns (apps/api/app/views.py). */

/** A menu target: an Angular route for ported pages, else the Django page's URL. */
export interface Link { route: string | null; href: string | null; }

export interface SidebarItem extends Link { label: string; icon: string; icon_classes: string; }
export interface SidebarSection { title: string; card: boolean; items: SidebarItem[]; }

export interface ReportMenuGroup extends Link {
  title: string; slug: string; icon: string; color: string; url: string;
  items: ({ title: string; slug: string; icon: string; url: string } & Link)[];
}

export interface Scope {
  kind: 'property' | 'portfolio' | 'cluster' | 'all' | null;
  label: string; count: number; value: string | null;
  property: { id: number; name: string; resort: string } | null;
}

export interface Bootstrap {
  user: { id: number; email: string; username: string; name: string; short_name: string; initials: string; role: string;
          avatar_url: string | null; theme: 'light' | 'dark' | 'system'; is_site_owner: boolean; };
  site: { name: string; slogan: string; logo_url: string | null; logo_dark_url: string | null; logo_mark_url: string; };
  can: { manage_users: boolean; manage_mappings: boolean; view_mappings: boolean; view_reports: boolean;
         view_dataops: boolean; create_properties: boolean; view_usage: boolean;
         view_billing?: boolean; manage_finance?: boolean; };
  sidebar: SidebarSection[];
  scope: Scope;
  report_menu: ReportMenuGroup[];
  counts: { notifications_unread: number; announcements: number; dataops_open: number; help_open: number; };
  links: Record<string, string>;
  debug: boolean;
}

export interface ScopeOption { value: string; name: string; resort?: string; organization?: string; }
export interface ScopeOptions {
  total: number; more: number; can_all: boolean; current: string | null;
  properties: ScopeOption[]; clusters: ScopeOption[]; portfolios: ScopeOption[];
}

export interface KpiRow {
  label: string; bar: string; note: string | null; loaded: boolean; value: string;
  change: number | null; change_label: string; progress: number;
}
export interface KpiOption { key: string; label: string; unit: string; value: string; rows: KpiRow[]; tone: 'up' | 'down' | null; }
export interface KpiCard { key: string; title: string; icon: 'revenue' | 'volume' | string; options: KpiOption[]; }

export interface DashboardData {
  scope_label: string; scope_count: number;
  period: string; period_label: string; periods: { key: string; title: string }[];
  is_custom_range: boolean; start_date: string; end_date: string;
  data_as_of: string | null; data_as_of_latest: string | null;
  is_site_owner: boolean;
  perf: { ready: boolean; error: boolean; has_data: boolean };
  cards: KpiCard[];
  no_resort_count: number;
  apps: { key: string; label: string; text: string; icon: string; tone: string; kind: string; route: string | null; href: string }[];
  mapping: { total: number; unmapped: number; review: number; pct: number | null; domains: number;
             todo: (Link & { label: string; unmapped: number })[] } | null;
  show_mappings: boolean;
  dataops: { attention_properties: number; open_requests: number; freshness_more: number; freshness_behind: number;
             freshness: { resort: string; data_as_of: string | null; behind: number | null; tone: string }[] } | null;
  links: Record<string, Link>;   // a ported page has a route (opens inside the app), else the Django href
}

export interface ReportGroupCard { slug: string; name: string; description: string; category: string; icon: string; color: string; reports: number | null; }
export interface ReportCard { slug: string; name: string; description: string; thumbnail_url: string | null; group: { slug: string; name: string; color: string }; }
export interface ReportGroupsData { q: string; groups: ReportGroupCard[]; ribbon: { slug: string; name: string; icon: string }[]; reports: ReportCard[]; }
export interface ReportGroupData { group: ReportGroupCard; reports: ReportCard[]; }
export interface ReportEmbedData {
  report: ReportCard; error: string; classic_url: string;
  embed: { type: string; token_type: string; access_token: string; embed_url: string; report_id: string; expires_at: string | null } | null;
}

export interface PageInfo { page: number; pages: number; count: number; start: number; end: number; }
export type Counts = Bootstrap['counts'];
export interface NotificationItem {
  id: number; title: string; message: string; level: string; is_read: boolean; created_at: string; mine: boolean;
  recipient: string | null; open: (Link & { open_url: string }) | null; edit_url: string | null;
}
export interface NotificationsData { can_manage: boolean; page: PageInfo; create_url: string | null; items: NotificationItem[]; }
export interface AnnouncementItem {
  id: number; title: string; body: string; level: string; level_label: string; starts_at: string | null; ends_at: string | null;
  is_published: boolean; dismissed: boolean; can_dismiss: boolean; edit_url: string | null;
  audience: { label: string; names: string[]; roles: string[] } | null;
}
export interface AnnouncementsData { can_manage: boolean; page: PageInfo; create_url: string | null; items: AnnouncementItem[]; }
