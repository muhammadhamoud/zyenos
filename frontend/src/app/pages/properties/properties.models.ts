import { Link } from '../../core/models';
import { PageInfo } from '../../core/models';

export interface AttributeRef { id: number; key: string; label: string; data_type: string; choices: string[]; }
export interface ProfileCell { attribute: AttributeRef | null; value: string | null; display: string; }
export interface ProfileRow {
  id: number; name: string; code: string; resort: string; is_active: boolean; organization: string; cluster: string | null; edit_url: string; cells: ProfileCell[];
}
export interface Profiles {
  scope_label: string; scope_count: number; columns: { key: string; label: string }[];
  filters: { key: string; label: string; data_type: string; options: string[]; selected: string }[];
  rows: ProfileRow[]; matched: number; show_inactive: boolean; inactive_count: number; can_manage: boolean; page: PageInfo;
  links: Record<string, Link>;
}
export interface PortfolioItem { id: number; name: string; description: string; is_shared: boolean; owner: string | null; can_edit: boolean; properties: { id: number; name: string }[]; }
export interface Portfolios { q: string; mine: boolean; page: PageInfo; items: PortfolioItem[]; }
export interface PortfolioFormData {
  portfolio: { id: number; name: string; description: string; is_shared: boolean; properties: number[] } | null;
  properties: { id: number; name: string; resort: string; organization: string; organization_id: number; cluster_id: number | null }[];
  clusters: { id: number; name: string; organization: string }[];
}
export interface OrgItem { id: number; name: string; code: string; is_active: boolean; properties: number; clusters: number; can_edit: boolean; edit: Link; }
export interface OrgDetail {
  organization: Record<string, string | number | boolean> & { id: number; name: string; code: string; is_active: boolean };
  clusters: { id: number; code: string; name: string; description: string; is_active: boolean; properties: number; edit: Link }[];
  properties: { id: number; name: string; resort: string; is_active: boolean; cluster: string | null; open: Link }[];
  people: { name: string; email: string; role: string; manages: boolean }[];
  can_edit: boolean; can_add_users: boolean; links: Record<string, Link>;
}
