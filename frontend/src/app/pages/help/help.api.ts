import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Counts } from '../../core/models';
import { HelpArticle, HelpArticles, HelpHome, HelpTicket, HelpTicketNew, HelpTickets } from './help.models';

/** The help center API (apps/api/app/help.py). */
@Injectable({ providedIn: 'root' })
export class HelpApi {
  private http = inject(HttpClient);
  private base = '/api/app/help';

  private params(q: Record<string, string | number | null | undefined>) {
    let p = new HttpParams();
    for (const [k, v] of Object.entries(q)) if (v !== null && v !== undefined && v !== '') p = p.set(k, String(v));
    return p;
  }

  home() { return this.http.get<HelpHome>(`${this.base}/`); }
  articles(q: Record<string, string | undefined>) { return this.http.get<HelpArticles>(`${this.base}/articles/`, { params: this.params(q) }); }
  article(slug: string) { return this.http.get<HelpArticle>(`${this.base}/articles/${encodeURIComponent(slug)}/`); }
  feedback(slug: string, helpful: boolean) { return this.http.post<{ my_feedback: boolean }>(`${this.base}/articles/${encodeURIComponent(slug)}/feedback/`, { helpful }); }
  tickets(q: Record<string, string | undefined>) { return this.http.get<HelpTickets>(`${this.base}/tickets/`, { params: this.params(q) }); }
  newTicket(q: Record<string, string | undefined>) { return this.http.get<HelpTicketNew>(`${this.base}/tickets/new/`, { params: this.params(q) }); }
  createTicket(form: FormData) { return this.http.post<{ id: number; number: string; counts: Counts }>(`${this.base}/tickets/`, form); }
  ticket(id: number) { return this.http.get<HelpTicket>(`${this.base}/tickets/${id}/`); }
  reply(id: number, form: FormData) { return this.http.post<{ ok: boolean }>(`${this.base}/tickets/${id}/reply/`, form); }
  setStatus(id: number, status: string) { return this.http.post<{ status: string; counts: Counts }>(`${this.base}/tickets/${id}/status/`, { status }); }
  manage(id: number, assignee: number | null, priority: string) { return this.http.post<{ ok: boolean }>(`${this.base}/tickets/${id}/manage/`, { assignee, priority }); }
  toggleChat() { return this.http.post<{ on_waitlist: boolean }>(`${this.base}/chat/`, {}); }
}
