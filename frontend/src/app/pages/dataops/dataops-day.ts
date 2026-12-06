import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { SessionStore } from '../../core/session.store';
import { DataOpsApi } from './dataops.api';
import { DataOpsDay } from './dataops.models';
import { DataOpsTabs } from './dataops-tabs';

/** One property's day (templates/dataops/day.html): its file, each part's load status, send the file, ask for a reload,
 *  and for the site team close the request. */
@Component({
  selector: 'app-dataops-day',
  imports: [DatePipe, DecimalPipe, RouterLink, DataOpsTabs],
  templateUrl: './dataops-day.html',
})
export class DataOpsDayPage {
  private api = inject(DataOpsApi);
  private heading = inject(PageHeading);
  private session = inject(SessionStore);
  readonly pk = input.required<string>();
  readonly date = input.required<string>();
  readonly data = signal<DataOpsDay | null>(null);
  readonly missing = signal(false);
  readonly busy = signal(false);
  readonly notice = signal('');
  readonly error = signal('');
  readonly fileName = signal('');

  constructor() {
    effect(() => { const pk = Number(this.pk()), date = this.date(); untracked(() => this.load(pk, date)); });
  }

  private load(pk: number, date: string) {
    this.api.day(pk, date).subscribe({
      next: d => {
        this.data.set(d); this.missing.set(false);
        this.heading.set('Data Management', `${d.property.name} · ${new Date(d.cell.date).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })}`);
      },
      error: (e: HttpErrorResponse) => this.missing.set(e.status === 404),
    });
  }

  private ok(message: string) { this.busy.set(false); this.error.set(''); this.notice.set(message); this.load(Number(this.pk()), this.date()); }
  private fail(e: HttpErrorResponse) { this.busy.set(false); this.notice.set(''); this.error.set(e.error?.detail ?? 'That did not work. Try again in a minute.'); }

  send(form: HTMLFormElement, event: Event) {
    event.preventDefault();
    this.busy.set(true);
    this.api.upload(Number(this.pk()), this.date(), new FormData(form)).subscribe({
      next: r => { form.reset(); this.fileName.set(''); this.ok(`${r.file_name} received. It loads with the next scheduled load; this page shows when.`); },
      error: e => this.fail(e),
    });
  }

  requestReload(message: string) {
    this.busy.set(true);
    this.api.requestReload(Number(this.pk()), this.date(), message.trim()).subscribe({
      next: r => { this.session.setCounts(r.counts); this.ok('Reload requested. The site team was notified; you will be told when it is done.'); },
      error: e => this.fail(e),
    });
  }

  resolve(request: number, action: 'done' | 'declined', note: string) {
    this.busy.set(true);
    this.api.resolve(Number(this.pk()), this.date(), request, action, note.trim()).subscribe({
      next: r => { this.session.setCounts(r.counts); this.ok(`Request marked ${action}.`); },
      error: e => this.fail(e),
    });
  }

  size(bytes: number): string {
    return bytes >= 1048576 ? (bytes / 1048576).toFixed(1) + ' MB' : bytes >= 1024 ? Math.round(bytes / 1024) + ' KB' : bytes + ' bytes';
  }
}
