import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { SessionStore } from '../../core/session.store';
import { HelpApi } from './help.api';
import { HelpTabs } from './help-tabs';

/** Live chat preview and waiting list (templates/helpcenter/chat.html). */
@Component({
  selector: 'app-help-chat',
  imports: [RouterLink, HelpTabs],
  template: `
    <app-help-tabs tab="chat" />
    <div class="help-chat mt-4">
      <div class="card help-chat-preview" aria-hidden="true">
        <div class="help-chat-top"><span class="help-chat-dot"></span><strong>Support</strong><em>usually replies in a few minutes</em></div>
        <div class="help-bubble is-support">Hi{{ name ? ' ' + name : '' }}, how can we help today?</div>
        <div class="help-bubble is-me">The budget column is empty for one hotel.</div>
        <div class="help-bubble is-support">Let me check the version for that property… found it, the budget was not approved yet.</div>
        <div class="help-chat-input"><span>Type a message…</span><i class="fas fa-paper-plane"></i></div>
      </div>
      <div class="card p-6 help-chat-text">
        <span class="badge badge-info">Coming soon</span>
        <h2>Chat with the support team, right here</h2>
        <p class="help-muted">Ask a quick question without leaving the page you are on: the support team sees which page and property you are looking at, and the conversation is kept with your tickets.</p>
        <ul class="help-tips mt-4">
          <li><i class="fas fa-check"></i> Answers during support hours, a ticket outside them.</li>
          <li><i class="fas fa-check"></i> Share a screenshot in the chat.</li>
          <li><i class="fas fa-check"></i> Turn a chat into a ticket when it needs more work.</li>
        </ul>
        <div class="mt-5 flex flex-wrap gap-2">
          <button class="btn" [class]="onList() ? 'btn-secondary' : 'btn-primary'" type="button" (click)="toggle()">
            @if (onList()) { <i class="fas fa-bell-slash"></i> Stop notifying me } @else { <i class="fas fa-bell"></i> Notify me when it opens }
          </button>
          <a routerLink="/help/tickets/new" class="btn btn-secondary"><i class="fas fa-ticket-alt"></i> Open a ticket now</a>
        </div>
        @if (onList()) { <p class="help-muted mt-3"><i class="fas fa-check-circle text-emerald-500"></i> You are on the list.</p> }
      </div>
    </div>`,
})
export class HelpChatPage {
  private api = inject(HelpApi);
  readonly name = inject(SessionStore).user()?.short_name ?? '';
  readonly onList = signal(false);

  constructor() { this.api.home().subscribe(d => this.onList.set(d.on_waitlist)); }
  toggle() { this.api.toggleChat().subscribe(r => this.onList.set(r.on_waitlist)); }
}
