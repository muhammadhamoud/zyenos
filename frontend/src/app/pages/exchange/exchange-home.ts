import { Component, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { effect, untracked } from '@angular/core';
import { SessionStore } from '../../core/session.store';
import { DataOpsTabs } from '../dataops/dataops-tabs';
import { ExchangeApi } from './exchange.api';
import { ExchangeHome } from './exchange.models';
import { Snackbar } from '../../shared/snackbar';

/** Exchange rate tables of the working scope (templates/planning/exchange/home.html). */
@Component({
  selector: 'app-exchange-home',
  imports: [DatePipe, RouterLink, DataOpsTabs],
  templateUrl: './exchange-home.html',
})
export class ExchangeHomePage {
  private api = inject(ExchangeApi);
  private router = inject(Router);
  private session = inject(SessionStore);
  readonly data = signal<ExchangeHome | null>(null);
  private snack = inject(Snackbar);
  readonly busy = signal(false);

  constructor() {
    effect(() => { this.session.scopeVersion(); untracked(() => this.api.home().subscribe(d => this.data.set(d))); });
  }

  create(form: HTMLFormElement, event: Event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(form).entries()) as Record<string, string>;
    this.busy.set(true);
    this.api.create(body).subscribe({
      next: r => this.router.navigate(['/exchange', r.id], { state: { notice: `Table "${r.name}" created. Enter the rates or download the Excel template.` } }),
      error: (e: HttpErrorResponse) => { this.busy.set(false); this.snack.error(e.error?.detail ?? 'The table could not be created.'); },
    });
  }

  scrollToForm(e: Event) { e.preventDefault(); document.getElementById('new-table')?.scrollIntoView({ behavior: 'smooth' }); }
}
