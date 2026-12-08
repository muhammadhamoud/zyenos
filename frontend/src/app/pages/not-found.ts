import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

/** Any path no Django page and no route of the app claims (config/urls.py sends it here, the app's last route). */
@Component({
  selector: 'app-not-found',
  imports: [RouterLink],
  template: `
    <div class="db-panel mx-auto mt-10 max-w-lg text-center">
      <p class="text-lg font-semibold">This page wasn't found.</p>
      <p class="db-muted mt-2">The address may be old or mistyped.</p>
      <div class="mt-4 flex justify-center gap-2">
        <a routerLink="/dashboard" class="btn btn-primary btn-sm">Go to the Dashboard</a>
      </div>
    </div>`,
})
export class NotFoundPage {}
