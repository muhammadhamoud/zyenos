import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { AccessBadges } from '../../shared/access-badges';
import { UserDetail, UsersApi } from './users.api';
import { askConfirm } from '../../shared/confirm';

/** One user (templates/users/detail.html): account facts, access, edit, activate / deactivate, welcome e-mail. */
@Component({
  selector: 'app-user-detail',
  imports: [DatePipe, RouterLink, AccessBadges],
  template: `
    @let u = user();
    @if (notice()) { <div class="dm-note mb-4"><i class="fas fa-check-circle text-emerald-500"></i> {{ notice() }}</div> }
    @if (u) {
      <div class="grid gap-4 lg:grid-cols-3">
        <div class="card lg:col-span-1">
          <div class="card-header">
            <h2 class="section-title">Account</h2>
            @if (u.is_active) { <span class="badge badge-success">Active</span> } @else { <span class="badge badge-danger">Inactive</span> }
          </div>
          <dl class="card-body grid grid-cols-3 gap-x-3 gap-y-2 text-sm">
            <dt class="text-slate-500">Role</dt><dd class="col-span-2 font-medium">{{ u.role || (u.is_superuser ? 'Site team' : '—') }}</dd>
            <dt class="text-slate-500">Username</dt><dd class="col-span-2">{{ u.username }}</dd>
            <dt class="text-slate-500">Phone</dt><dd class="col-span-2">{{ u.phone_number || '—' }}</dd>
            <dt class="text-slate-500">Title</dt><dd class="col-span-2">{{ u.job_title || '—' }}</dd>
            <dt class="text-slate-500">Joined</dt><dd class="col-span-2">{{ u.date_joined | date: 'dd MMM y' }}</dd>
            <dt class="text-slate-500">Last sign-in</dt><dd class="col-span-2">{{ u.last_login ? (u.last_login | date: 'dd MMM y HH:mm') : 'Never' }}</dd>
          </dl>
          <div class="flex flex-wrap gap-2 border-t border-slate-200 p-3 dark:border-slate-800">
            <a [routerLink]="['/users', u.id, 'edit']" class="btn btn-primary btn-sm"><i class="fas fa-pen text-xs"></i>Edit</a>
            <button type="button" class="btn btn-secondary btn-sm" [disabled]="busy()" (click)="toggle()">{{ u.is_active ? 'Deactivate' : 'Activate' }}</button>
            @if (u.can_send_welcome) {
              <button type="button" class="btn btn-ghost btn-sm" [disabled]="busy() || !u.is_active" (click)="welcome()"><i class="fas fa-paper-plane text-xs"></i> Welcome e-mail</button>
            }
          </div>
        </div>
        <div class="card lg:col-span-2">
          <div class="card-header"><h2 class="section-title">Access</h2><span class="text-xs text-slate-500">{{ u.property_count }} propert{{ u.property_count === 1 ? 'y' : 'ies' }}</span></div>
          <div class="card-body"><app-access-badges [items]="u.access" [superuser]="u.is_superuser" /></div>
        </div>
      </div>
      <a routerLink="/users" class="btn btn-ghost btn-sm mt-4"><i class="fas fa-arrow-left text-xs"></i> All users</a>
    }`,
})
export class UserDetailPage {
  private api = inject(UsersApi);
  private heading = inject(PageHeading);
  readonly id = input<string>();
  readonly user = signal<UserDetail | null>(null);
  readonly notice = signal('');
  readonly busy = signal(false);

  constructor() {
    this.notice.set(history.state?.notice ?? '');   // after a save: "User created." etc.
    effect(() => { const id = Number(this.id()); untracked(() => this.load(id)); });
  }

  private load(id: number) {
    this.api.get(id).subscribe(u => { this.user.set(u); this.heading.set(u.name, u.email); });
  }

  toggle() {
    const u = this.user()!;
    this.busy.set(true);
    this.api.toggleActive(u.id).subscribe({
      next: r => { this.busy.set(false); this.notice.set(r.notice); this.user.set({ ...u, is_active: r.is_active }); },
      error: () => this.busy.set(false),
    });
  }

  async welcome() {
    const u = this.user()!;
    if (!await askConfirm({ title: 'Send the welcome e-mail again', ok: 'Send', message: `${u.email} receives the welcome e-mail again: sign-in link, username, role, their properties and a one-time link to choose a password.` })) return;
    this.busy.set(true);
    this.api.sendWelcome(u.id).subscribe({
      next: r => { this.busy.set(false); this.notice.set(r.message); },
      error: () => { this.busy.set(false); this.notice.set('The welcome e-mail could not be sent.'); },
    });
  }
}
