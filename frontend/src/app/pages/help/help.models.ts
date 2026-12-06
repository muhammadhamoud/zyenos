import { Link, PageInfo } from '../../core/models';

export interface Choice<T = string> { value: T; label: string; }
export interface ArticleCard {
  slug: string; title: string; kind: string; kind_label: string; icon: string; color: string; duration: string;
  is_published: boolean; thumb: string | null; teaser: string; category: { slug: string; name: string } | null;
}
export interface TicketRow {
  id: number; number: string; subject: string; status: string; status_label: string; priority: string; priority_label: string;
  category_label: string; property: string | null; last_activity_at: string; replies: number | null; requester: string | null; assignee: string | null;
}
export interface Person { id: number; name: string; email: string; initials: string; avatar_url: string | null; }

export interface HelpHome {
  can_manage: boolean; manage_url: string; on_waitlist: boolean;
  kinds: { key: string; label: string; icon: string; color: string; count: number }[];
  categories: { slug: string; name: string; description: string; icon: string; color: string; count: number }[];
  featured: ArticleCard[]; tutorials: ArticleCard[]; latest: ArticleCard[]; my_tickets: TicketRow[];
}
export interface HelpArticles {
  q: string; kind: string; category: { slug: string; name: string } | null; can_manage: boolean; new_url: string;
  kinds: { key: string; label: string; icon: string }[]; categories: { slug: string; name: string }[];
  page: PageInfo; items: ArticleCard[];
}
export interface HelpArticle extends ArticleCard {
  summary: string; updated_at: string; views: number; body_html: string; toc: { id: string; title: string; level: number }[];
  video_url: string | null; slides_url: string | null; show_pdf_inline: boolean;
  file: { name: string; url: string; download_url: string; is_pdf: boolean } | null;
  my_feedback: boolean | null; votes: { yes: number; no: number } | null; edit_url: string | null; related: ArticleCard[];
}
export interface HelpTickets {
  state: string; q: string; mine: boolean; is_support: boolean; page: PageInfo;
  counts: { active: number; done: number; all: number }; items: TicketRow[];
}
export interface HelpTicketNew {
  initial: { subject: string; page_url: string; category: string; priority: string; property: number | null };
  categories: Choice[]; priorities: Choice[]; properties: Choice<number>[]; suggestions: ArticleCard[]; max_upload_mb: number;
}
export interface ThreadMessage {
  id: number; body: string; is_event: boolean; is_internal: boolean; created_at: string; author: Person | null;
  from_requester: boolean; file: { name: string; url: string } | null;
}
export interface HelpTicket {
  ticket: Omit<TicketRow, 'requester' | 'assignee'> & { requester: Person; assignee: Person | null; assignee_id: number | null;
            created_at: string; page_url: string | null; page_link: Link | null; };
  is_support: boolean; can_reply: boolean; thread: ThreadMessage[];
  statuses: Choice[]; priorities: Choice[]; team: Choice<number>[];
}
