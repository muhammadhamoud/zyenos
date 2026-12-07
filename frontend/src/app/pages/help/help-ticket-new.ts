import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { HelpApi } from './help.api';
import { HelpTicketNew } from './help.models';
import { HelpTabs } from './help-tabs';
import { FilePick } from '../../shared/file-pick';

/** New support ticket (templates/helpcenter/ticket_form.html). The server's TicketForm validates it; its errors
 *  show under the fields. */
@Component({
  selector: 'app-help-ticket-new',
  imports: [FilePick, RouterLink, HelpTabs],
  templateUrl: './help-ticket-new.html',
})
export class HelpTicketNewPage {
  private api = inject(HelpApi);
  private router = inject(Router);
  private session = inject(SessionStore);
  readonly subject = input<string>();
  readonly page = input<string>();
  readonly category = input<string>();
  readonly data = signal<HelpTicketNew | null>(null);
  readonly errors = signal<Record<string, string[]>>({});
  readonly sending = signal(false);

  constructor() {
    effect(() => {
      const q = { subject: this.subject(), page: this.page(), category: this.category() };
      untracked(() => this.api.newTicket(q).subscribe(d => this.data.set(d)));
    });
  }

  send(form: HTMLFormElement, event: Event) {
    event.preventDefault();
    this.sending.set(true);
    this.errors.set({});
    this.api.createTicket(new FormData(form)).subscribe({
      next: r => { this.session.setCounts(r.counts); this.router.navigate(['/help/tickets', r.id]); },
      error: (e: HttpErrorResponse) => {
        this.sending.set(false);
        this.errors.set(e.error?.errors ?? { __all__: ['The ticket could not be sent. Try again in a minute.'] });
      },
    });
  }
}
