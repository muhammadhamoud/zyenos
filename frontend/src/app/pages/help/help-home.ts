import { Component, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { TimeAgoPipe } from '../../shared/time-ago';
import { HelpCard } from './article-card';
import { HelpApi } from './help.api';
import { HelpHome } from './help.models';
import { HelpTabs } from './help-tabs';

/** Help center home (templates/helpcenter/home.html). */
@Component({
  selector: 'app-help-home',
  imports: [RouterLink, HelpTabs, HelpCard, TimeAgoPipe],
  templateUrl: './help-home.html',
})
export class HelpHomePage {
  private api = inject(HelpApi);
  private router = inject(Router);
  readonly session = inject(SessionStore);
  readonly data = signal<HelpHome | null>(null);
  readonly name = this.session.user()?.short_name ?? '';

  constructor() { this.api.home().subscribe(d => this.data.set(d)); }

  search(q: string) { this.router.navigate(['/help/articles'], { queryParams: { q: q.trim() || null } }); }

  toggleChat() { this.api.toggleChat().subscribe(r => this.data.update(d => d && { ...d, on_waitlist: r.on_waitlist })); }
}
