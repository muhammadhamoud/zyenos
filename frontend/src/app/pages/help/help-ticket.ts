import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { SessionStore } from '../../core/session.store';
import { AppLink } from '../../shared/app-link';
import { HelpApi } from './help.api';
import { HelpTicket } from './help.models';
import { HelpTabs } from './help-tabs';
import { FilePick } from '../../shared/file-pick';
import { Snackbar } from '../../shared/snackbar';

/** One ticket (templates/helpcenter/ticket.html): the conversation, a reply box, the details; for the support team
 *  also status, assignment, priority and internal notes. */
@Component({
  selector: 'app-help-ticket',
  imports: [FilePick, DatePipe, RouterLink, AppLink, HelpTabs],
  templateUrl: './help-ticket.html',
})
export class HelpTicketPage {
  private api = inject(HelpApi);
  private heading = inject(PageHeading);
  private session = inject(SessionStore);
  readonly id = input.required<string>();
  readonly data = signal<HelpTicket | null>(null);
  readonly missing = signal(false);
  readonly busy = signal(false);
  private snack = inject(Snackbar);

  constructor() {
    effect(() => { const id = Number(this.id()); untracked(() => this.load(id)); });
  }

  private load(id: number) {
    this.api.ticket(id).subscribe({
      next: d => { this.data.set(d); this.missing.set(false); this.heading.set(d.ticket.number, d.ticket.subject); },
      error: (e: HttpErrorResponse) => this.missing.set(e.status === 404),
    });
  }

  private done(message: string) {
    this.busy.set(false); this.snack.success(message);
    this.load(this.data()!.ticket.id);
  }

  private failed(e: HttpErrorResponse) {
    this.busy.set(false);
    const errs = e.error?.errors as Record<string, string[]> | undefined;
    this.snack.error(errs ? Object.values(errs).flat().join(' ') : e.error?.detail ?? 'That did not work. Try again in a minute.');
  }

  sendReply(form: HTMLFormElement, event: Event) {
    event.preventDefault();
    const data = new FormData(form);
    const internal = data.get('internal') === 'on';
    this.busy.set(true);
    this.api.reply(this.data()!.ticket.id, data).subscribe({
      next: () => { form.reset(); this.done(internal ? 'Internal note added.' : 'Reply sent.'); },
      error: e => this.failed(e),
    });
  }

  setStatus(status: string) {
    this.busy.set(true);
    this.api.setStatus(this.data()!.ticket.id, status).subscribe({
      next: r => { this.session.setCounts(r.counts); this.done('Status changed.'); },
      error: e => this.failed(e),
    });
  }

  saveManage(assignee: string, priority: string) {
    this.busy.set(true);
    this.api.manage(this.data()!.ticket.id, assignee ? Number(assignee) : null, priority).subscribe({
      next: () => this.done('Ticket updated.'), error: e => this.failed(e),
    });
  }
}
