export interface Choice { value: string; label: string; }
export interface CurrencyRef { code: string; name: string; symbol: string; }
export interface Usage { code: string; count: number; countries: string[]; }
export interface TableRow {
  id: number; name: string; basis: string; is_latest: boolean; is_sample: boolean; editable: boolean;
  owner: { kind: 'portfolio' | 'organization'; name: string }; target: { code: string; symbol: string };
  kind: string; kind_label: string; as_of: string; rate_count: number; updated_at: string; updated_by: string | null;
}
export interface ExchangeHome {
  scope_label: string; starter: { name: string } | null; tables: TableRow[]; usage: Usage[]; owners: Choice[]; default_owner: string;
  currencies: CurrencyRef[]; kinds: Choice[]; can_manage_currencies: boolean; today: string;
}
export interface ExchangeTable {
  table: { id: number; name: string; basis: string; as_of: string; kind: string; kind_label: string; is_constant: boolean; is_sample: boolean;
           target: CurrencyRef; owner: { kind: string; name: string } };
  editable: boolean; year: number; years: number[]; months: number[]; month_labels: string[];
  rows: { code: string; name: string; symbol: string; usage: { count: number; countries: string[] } | null; values: (string | null)[] }[];
  missing: string[]; add_choices: { code: string; name: string }[]; owners: Choice[]; currencies: CurrencyRef[]; today: string; template_url: string;
}
export interface CurrencyRow { code: string; name: string; symbol: string; decimals: number; is_active: boolean; tables: number; }
export interface SaveResult { added: number; changed: number; removed: number; currency_added?: string; }
