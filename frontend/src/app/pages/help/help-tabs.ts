import { Component, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';

/** Help center tabs (templates/helpcenter/_tabs.html). */
@Component({
  selector: 'app-help-tabs',
  imports: [RouterLink],
  template: `
    <nav class="dm-tabs" aria-label="Help center">
      <a routerLink="/help" [class.is-on]="tab() === 'home'"><i class="fas fa-life-ring text-xs"></i> Help center</a>
      <a routerLink="/help/articles" [class.is-on]="tab() === 'articles'"><i class="fas fa-book-open text-xs"></i> Guides &amp; tutorials</a>
      <a routerLink="/help/tickets" [class.is-on]="tab() === 'tickets'"><i class="fas fa-ticket-alt text-xs"></i> Support tickets
        @if (session.data()?.counts?.help_open) { <b class="dm-count">{{ session.data()!.counts.help_open }}</b> }</a>
      <a routerLink="/help/chat" [class.is-on]="tab() === 'chat'"><i class="fas fa-comments text-xs"></i> Live chat <span class="badge badge-info">Soon</span></a>
      @if (canManage()) { <a [href]="manageUrl()"><i class="fas fa-edit text-xs"></i> Manage content</a> }
    </nav>`,
})
export class HelpTabs {
  readonly session = inject(SessionStore);
  readonly tab = input.required<string>();
  readonly canManage = input(false);
  readonly manageUrl = input('/help/manage/');
}
