import { Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../core/session.store';

@Component({
  selector: 'app-not-found',
  imports: [RouterLink],
  template: `
    <div class="db-panel mx-auto mt-10 max-w-lg text-center">
      <p class="text-lg font-semibold">This page wasn't found.</p>
      <p class="db-muted mt-2">The address may be old or mistyped. Go back to the Dashboard, or open the classic portal.</p>
      <div class="mt-4 flex justify-center gap-2">
        <a routerLink="/dashboard" class="btn btn-primary btn-sm">Dashboard</a>
        <a [href]="classicUrl" class="btn btn-secondary btn-sm">Open in the classic portal</a>
      </div>
    </div>`,
})
export class NotFoundPage {
  private session = inject(SessionStore);
  /** The Django portal's start page (a Django page that exists is served by Django before the app is reached). */
  classicUrl = this.session.links()['classic_dashboard'] || '/analytics/';
}
