import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { AccessBadges } from '../../shared/access-badges';
import { Pager } from '../../shared/pager';
import { UserList, UserRow, UsersApi } from './users.api';
import { askConfirm } from '../../shared/confirm';

/** Users (templates/users/list.html): search, role, property and status filters; send the welcome e-mail again
 *  (site owner), edit, view. Only the users you manage are listed (the server decides). */
@Component({
  selector: 'app-users',
  imports: [DatePipe, RouterLink, AccessBadges, Pager],
  template: `
    @let d = data();
    <div class="space-y-4">
      @if (notice()) { <div class="dm-note"><i class="fas fa-info-circle text-sky-500"></i> {{ notice() }}</div> }
      <div class="flex justify-end"><a routerLink="/users/new" class="btn btn-primary"><i class="fas fa-plus"></i> New user</a></div>
      <form class="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-soft dark:border-slate-800 dark:bg-slate-900"
            (submit)="$event.preventDefault(); go(1)">
        <div class="relative min-w-[14rem] flex-1">
          <i class="fas fa-search pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-xs text-slate-400"></i>
          <input type="search" placeholder="Name, e-mail or username" aria-label="Search users" [value]="f().q" (input)="set('q', $any($event.target).value)"
                 class="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm dark:border-slate-700 dark:bg-slate-900">
        </div>
        <select class="field w-40" aria-label="Role" (change)="set('role', $any($event.target).value); go(1)">
          <option value="">All roles</option>
          @for (r of d?.roles ?? []; track r) { <option [value]="r" [selected]="r === f().role">{{ r }}</option> }
        </select>
        <select class="field w-56" aria-label="Property" (change)="set('property', $any($event.target).value); go(1)">
          <option value="">All properties</option>
          @for (p of d?.properties ?? []; track p.id) { <option [value]="p.id" [selected]="'' + p.id === f().property">{{ p.name }}</option> }
        </select>
        <select class="field w-36" aria-label="Status" (change)="set('status', $any($event.target).value); go(1)">
          <option value="" [selected]="!f().status">All statuses</option>
          <option value="active" [selected]="f().status === 'active'">Active</option>
          <option value="inactive" [selected]="f().status === 'inactive'">Inactive</option>
        </select>
        <button type="submit" class="btn btn-secondary btn-sm"><i class="fas fa-search"></i> Search</button>
        @if (f().q || f().role || f().property || f().status) { <button type="button" class="btn btn-ghost btn-sm" (click)="clear()">Clear</button> }
        <span class="ml-auto text-xs text-slate-500">{{ d?.page?.count ?? 0 }} users</span>
      </form>

      <div class="card table-wrap">
        <table class="data-table">
          <thead><tr><th class="col-user">User</th><th>Role</th><th>Properties</th><th>Status</th><th>Last sign-in</th><th class="col-actions"></th></tr></thead>
          <tbody>
            @for (u of d?.items ?? []; track u.id) {
              <tr>
                <td>
                  <a [routerLink]="['/users', u.id]" class="font-medium text-slate-900 hover:underline dark:text-slate-100">{{ u.name }}</a>
                  <span class="cell-sub user-ids"><span title="Username"><i class="fas fa-user text-[10px]"></i> {{ u.username }}</span>
                    @if (u.name !== u.email) { <span title="E-mail"><i class="fas fa-envelope text-[10px]"></i> {{ u.email }}</span> }</span>
                </td>
                <td class="col-nowrap">{{ u.role }}</td>
                <td><app-access-badges [items]="u.access" [superuser]="u.is_superuser" /></td>
                <td>@if (u.is_active) { <span class="badge badge-success">Active</span> } @else { <span class="badge badge-danger">Inactive</span> }</td>
                <td class="col-nowrap text-slate-500">{{ u.last_login ? (u.last_login | date: 'dd MMM y HH:mm') : 'Never' }}</td>
                <td class="col-actions">
                  @if (d!.can_send_welcome) {
                    <button type="button" class="btn btn-ghost btn-sm btn-icon" [disabled]="!u.is_active"
                            [title]="u.is_active ? 'Send the welcome e-mail again' : 'Inactive: activate the user first'" (click)="welcome(u)"><i class="fas fa-paper-plane text-xs"></i></button>
                  }
                  <a [routerLink]="['/users', u.id, 'edit']" class="btn btn-ghost btn-sm btn-icon" title="Edit"><i class="fas fa-pen text-xs"></i></a>
                  <a [routerLink]="['/users', u.id]" class="btn btn-ghost btn-sm btn-icon" title="View"><i class="fas fa-chevron-right text-xs"></i></a>
                </td>
              </tr>
            } @empty {
              @if (d) { <tr><td colspan="6" class="py-8 text-center text-slate-500">No users match. Adjust the filters or create a new user.</td></tr> }
            }
          </tbody>
        </table>
      </div>
      <app-pager [info]="d?.page" (go)="go($event)" />
    </div>`,
})
export class UsersPage {
  private api = inject(UsersApi);
  private router = inject(Router);
  readonly q = input<string>();
  readonly role = input<string>();
  readonly property = input<string>();
  readonly status = input<string>();
  readonly page = input<string>();
  readonly data = signal<UserList | null>(null);
  readonly f = signal({ q: '', role: '', property: '', status: '' });
  readonly notice = signal('');

  constructor() {
    this.notice.set(history.state?.notice ?? '');   // after a save: "User created." etc.
    effect(() => {
      const query = { q: this.q() ?? '', role: this.role() ?? '', property: this.property() ?? '', status: this.status() ?? '' };
      const page = this.page() ?? '';
      untracked(() => { this.f.set(query); this.api.list({ ...query, page }).subscribe(d => this.data.set(d)); });
    });
  }

  set(key: 'q' | 'role' | 'property' | 'status', value: string) { this.f.update(v => ({ ...v, [key]: value })); }

  go(page: number) {
    const f = this.f();
    this.router.navigate([], { queryParams: { q: f.q.trim() || null, role: f.role || null, property: f.property || null,
                                              status: f.status || null, page: page > 1 ? page : null } });
  }

  clear() { this.f.set({ q: '', role: '', property: '', status: '' }); this.go(1); }

  async welcome(u: UserRow) {
    if (!await askConfirm({ title: 'Send the welcome e-mail again', ok: 'Send', message: `${u.email} receives the welcome e-mail again: sign-in link, username, role, their properties and a one-time link to choose a password. Their current password keeps working until they choose a new one.` })) return;
    this.api.sendWelcome(u.id).subscribe({ next: r => this.notice.set(r.message), error: () => this.notice.set('The welcome e-mail could not be sent.') });
  }
}
