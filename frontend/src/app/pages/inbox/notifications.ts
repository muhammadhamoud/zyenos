import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { NotificationItem, NotificationsData } from '../../core/models';
import { SessionStore } from '../../core/session.store';
import { Pager } from '../../shared/pager';
import { TimeAgoPipe } from '../../shared/time-ago';

/** Notifications (templates/notifications/inbox_list.html). Mark read without reloading; creating and editing stay on
 *  the Django pages (site owner). */
@Component({
  selector: 'app-notifications',
  imports: [DatePipe, RouterLink, Pager, TimeAgoPipe],
  template: `
    @let d = data();
    <div class="space-y-4">
      <div class="toolbar">
        <span class="toolbar-meta">{{ d?.page?.count ?? 0 }} notification{{ d?.page?.count === 1 ? '' : 's' }}</span>
        <div class="toolbar-actions">
          <button type="button" class="btn btn-secondary" (click)="readAll()" [disabled]="busy()"><i class="fas fa-check-double text-xs"></i> Mark all as read</button>
          @if (d?.create_url) { <a [href]="d!.create_url" class="btn btn-primary"><i class="fas fa-plus text-xs"></i> New notification</a> }
        </div>
      </div>
      <div class="card divide-y divide-slate-100 dark:divide-slate-800">
        @for (n of d?.items ?? []; track n.id) {
          <div class="flex items-start gap-3 px-4 py-3" [class]="n.is_read ? '' : 'bg-brand-50/40 dark:bg-slate-800/40'">
            <span class="mt-1.5 h-2 w-2 shrink-0 rounded-full" [class]="n.is_read ? 'bg-transparent' : 'bg-brand-500'" [title]="n.is_read ? 'Read' : 'Unread'"></span>
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-baseline gap-x-2">
                <p class="text-sm" [class]="n.is_read ? 'font-medium text-slate-600 dark:text-slate-300' : 'font-semibold'">{{ n.title }}</p>
                <span class="text-xs text-slate-400" [title]="n.created_at | date: 'medium'">{{ n.created_at | timeAgo }}</span>
                @if (n.recipient) { <span class="text-xs text-slate-400">· to {{ n.recipient }}</span> }
              </div>
              <p class="mt-0.5 text-sm text-slate-500 dark:text-slate-400">{{ n.message }}</p>
              @if (n.open) {
                @if (n.open.route) {
                  <a [routerLink]="n.open.route" (click)="markRead(n)" class="link mt-1 inline-block text-xs">Open <i class="fas fa-arrow-right text-[10px]"></i></a>
                } @else {
                  <a [href]="n.open.open_url" class="link mt-1 inline-block text-xs">Open <i class="fas fa-arrow-right text-[10px]"></i></a>
                }
              }
            </div>
            <div class="flex shrink-0 gap-1">
              @if (!n.is_read && n.mine) { <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Mark as read" (click)="markRead(n)"><i class="fas fa-check text-xs"></i></button> }
              @if (n.edit_url) { <a [href]="n.edit_url" class="btn btn-ghost btn-sm btn-icon" title="Edit"><i class="fas fa-pen text-xs"></i></a> }
            </div>
          </div>
        } @empty {
          @if (d) {
            <div class="p-4"><div class="rounded-xl border border-dashed border-slate-300 bg-white px-4 py-8 text-center dark:border-slate-700 dark:bg-slate-900">
              <p class="text-lg font-semibold">No notifications</p><p class="mt-2 text-sm text-slate-500 dark:text-slate-400">You are all caught up.</p></div></div>
          }
        }
      </div>
      <app-pager [info]="d?.page" (go)="goTo($event)" />
    </div>`,
})
export class NotificationsPage {
  private api = inject(ApiService);
  private router = inject(Router);
  private session = inject(SessionStore);
  readonly page = input<string>();
  readonly data = signal<NotificationsData | null>(null);
  readonly busy = signal(false);

  constructor() {
    effect(() => { const p = Number(this.page() || 1); untracked(() => this.load(p)); });
  }

  private load(page: number) { this.api.notifications(page).subscribe(d => this.data.set(d)); }
  goTo(page: number) { this.router.navigate([], { queryParams: { page: page > 1 ? page : null } }); }

  markRead(n: NotificationItem) {
    if (n.is_read || !n.mine) return;
    this.api.readNotification(n.id).subscribe(r => {
      this.session.setCounts(r.counts);
      this.data.update(d => d && { ...d, items: d.items.map(x => x.id === n.id ? { ...x, is_read: true } : x) });
    });
  }

  readAll() {
    this.busy.set(true);
    this.api.readAllNotifications().subscribe({
      next: r => {
        this.session.setCounts(r.counts);
        this.data.update(d => d && { ...d, items: d.items.map(x => x.mine ? { ...x, is_read: true } : x) });
        this.busy.set(false);
      },
      error: () => this.busy.set(false),
    });
  }
}
