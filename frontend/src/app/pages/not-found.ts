import { Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../core/session.store';

@Component({
  selector: 'app-not-found',
  imports: [RouterLink],
  template: `
    <div class="db-panel mx-auto mt-10 max-w-lg text-center">
      <p class="text-lg font-semibold">This page isn't in the new app yet.</p>
      <p class="db-muted mt-2">Open it in the classic portal, or go back to the Dashboard.</p>
      <div class="mt-4 flex justify-center gap-2">
        <a routerLink="/dashboard" class="btn btn-primary btn-sm">Dashboard</a>
        <a [href]="classicUrl" class="btn btn-secondary btn-sm">Open in the classic portal</a>
      </div>
    </div>`,
})
export class NotFoundPage {
  private session = inject(SessionStore);
  /** /app/settings/mappings/ → /settings/mappings/ (the same path in the Django portal). */
  classicUrl = location.pathname.replace(/^\/app/, '') || this.session.links()['classic_dashboard'];
}
