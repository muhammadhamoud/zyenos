import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { AnnouncementItem, AnnouncementsData } from '../../core/models';
import { SessionStore } from '../../core/session.store';
import { Pager } from '../../shared/pager';

/** Announcements (templates/announcements/list.html). Dismiss without reloading; creating and editing stay on the
 *  Django pages (site owner). */
@Component({
  selector: 'app-announcements',
  imports: [DatePipe, Pager],
  template: `
    @let d = data();
    <div class="space-y-4">
      <div class="toolbar">
        <span class="toolbar-meta">{{ d?.page?.count ?? 0 }} announcement{{ d?.page?.count === 1 ? '' : 's' }}</span>
        <div class="toolbar-actions">
          @if (d?.create_url) { <a [href]="d!.create_url" class="btn btn-primary"><i class="fas fa-plus text-xs"></i> New announcement</a> }
        </div>
      </div>
      <div class="space-y-3">
        @for (a of d?.items ?? []; track a.id) {
          <div class="card">
            <div class="card-body flex items-start gap-3">
              <span class="badge shrink-0" [class]="a.level === 'critical' ? 'badge-danger' : a.level === 'warning' ? 'badge-warning' : 'badge-info'">{{ a.level_label }}</span>
              <div class="min-w-0 flex-1">
                <h2 class="text-sm" [class]="a.dismissed ? 'font-medium text-slate-400 dark:text-slate-500' : 'font-semibold'">{{ a.title }}</h2>
                <p class="mt-1 whitespace-pre-line text-sm text-slate-600 dark:text-slate-300">{{ a.body }}</p>
                <p class="mt-2 text-xs text-slate-400">
                  @if (a.starts_at) { From {{ a.starts_at | date: 'dd MMM y HH:mm' }} }
                  @if (a.ends_at) { until {{ a.ends_at | date: 'dd MMM y HH:mm' }} }
                  @if (d!.can_manage && !a.is_published) { · <span class="badge badge-warning">Draft</span> }
                </p>
                @if (a.audience; as au) {
                  <p class="mt-1 text-xs text-slate-500"><i class="fas fa-users text-[10px]"></i>
                    {{ au.label }}@if (au.names.length) {: {{ au.names.join(', ') }}} · {{ au.roles.length ? au.roles.join(', ') : 'every role' }}</p>
                }
              </div>
              <div class="flex shrink-0 gap-1">
                @if (a.edit_url) { <a [href]="a.edit_url" class="btn btn-ghost btn-sm btn-icon" title="Edit"><i class="fas fa-pen text-xs"></i></a> }
                @if (a.can_dismiss) { <button type="button" class="btn btn-ghost btn-sm btn-icon" title="Dismiss" (click)="dismiss(a)"><i class="fas fa-times text-xs"></i></button> }
              </div>
            </div>
          </div>
        } @empty {
          @if (d) {
            <div class="rounded-xl border border-dashed border-slate-300 bg-white px-4 py-8 text-center dark:border-slate-700 dark:bg-slate-900">
              <p class="text-lg font-semibold">No announcements</p><p class="mt-2 text-sm text-slate-500 dark:text-slate-400">There is nothing to read right now.</p></div>
          }
        }
      </div>
      <app-pager [info]="d?.page" (go)="goTo($event)" />
    </div>`,
})
export class AnnouncementsPage {
  private api = inject(ApiService);
  private router = inject(Router);
  private session = inject(SessionStore);
  readonly page = input<string>();
  readonly data = signal<AnnouncementsData | null>(null);

  constructor() {
    effect(() => { const p = Number(this.page() || 1); untracked(() => this.api.announcements(p).subscribe(d => this.data.set(d))); });
  }

  goTo(page: number) { this.router.navigate([], { queryParams: { page: page > 1 ? page : null } }); }

  dismiss(a: AnnouncementItem) {
    this.api.dismissAnnouncement(a.id).subscribe(r => {
      this.session.setCounts(r.counts);
      this.data.update(d => d && { ...d, items: d.items.map(x => x.id === a.id ? { ...x, dismissed: true, can_dismiss: false } : x) });
    });
  }
}
