import { Component, computed, effect, inject, input, model, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { Router, RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { UserFormData, UserValues, UsersApi } from './users.api';

interface Option { id: number; label: string; sub?: string; }

/** A searchable checkbox list (the Django MultiPicker): ids in, ids out. */
@Component({
  selector: 'app-id-picker',
  template: `
    <div class="flex flex-wrap items-center gap-2">
      <input type="search" class="field w-64" [placeholder]="placeholder()" (input)="term.set($any($event.target).value.toLowerCase())">
      <span class="text-xs text-slate-500">{{ selected().length }} selected</span>
      <button type="button" class="btn btn-ghost btn-sm" (click)="all(true)">Select shown</button>
      <button type="button" class="btn btn-ghost btn-sm" (click)="all(false)">Clear shown</button>
    </div>
    <div class="mt-2 max-h-64 overflow-y-auto rounded-xl border border-slate-200 p-2 dark:border-slate-700">
      @for (o of shown(); track o.id) {
        <label class="flex items-center gap-2 rounded-lg px-2 py-1 text-sm hover:bg-slate-50 dark:hover:bg-slate-800">
          <input type="checkbox" class="h-4 w-4" [checked]="chosen().has(o.id)" (change)="toggle(o.id, $any($event.target).checked)">
          <span class="flex-1 truncate">{{ o.label }}</span>@if (o.sub) { <span class="text-xs text-slate-400">{{ o.sub }}</span> }
        </label>
      } @empty { <p class="p-2 text-sm text-slate-500">{{ options().length ? 'Nothing matches.' : empty() }}</p> }
    </div>`,
})
export class IdPicker {
  readonly options = input<Option[]>([]);
  readonly placeholder = input('Search…');
  readonly empty = input('Nothing you can assign.');
  readonly selected = model<number[]>([]);
  readonly term = signal('');
  readonly chosen = computed(() => new Set(this.selected()));
  readonly shown = computed(() => this.options().filter(o => !this.term() || `${o.label} ${o.sub ?? ''}`.toLowerCase().includes(this.term())));

  toggle(id: number, on: boolean) {
    const s = new Set(this.chosen()); on ? s.add(id) : s.delete(id); this.selected.set([...s]);
  }
  all(on: boolean) {
    const s = new Set(this.chosen()); for (const o of this.shown()) on ? s.add(o.id) : s.delete(o.id); this.selected.set([...s]);
  }
}

const EMPTY: UserValues = { email: '', username: '', first_name: '', last_name: '', display_name: '', job_title: '', phone_number: '',
  role: '', is_active: true, is_site_team: false, organizations: [], clusters: [], properties: [], password1: '', password2: '', send_welcome_email: true };

/** New or edit a user (templates/users/form.html). The server's UserCreateForm / UserUpdateForm check everything: roles
 *  you may give, access only within your own, at least one grant for Owners and Admins, password rules. */
@Component({
  selector: 'app-user-form',
  imports: [RouterLink, IdPicker],
  template: `
    @let d = data();
    @if (d) {
      <form class="mx-auto max-w-4xl space-y-4" (submit)="save($event)" novalidate>
        @if (errors()['__all__']) { <div class="dm-note">{{ errors()['__all__'].join(' ') }}</div> }
        <div class="card">
          <div class="card-header"><h2 class="section-title">Account</h2></div>
          <div class="card-body grid gap-4 md:grid-cols-2">
            <label class="fx-label !mt-0">E-mail <span class="text-rose-500">*</span>
              <input class="field mt-1 block w-full" type="email" [value]="v().email" (input)="set('email', $any($event.target).value)" (change)="suggest()">
              @for (e of errors()['email'] ?? []; track e) { <span class="help-error block">{{ e }}</span> }</label>
            <label class="fx-label !mt-0">Username
              <input class="field mt-1 block w-full" [value]="v().username" [placeholder]="suggested()" (input)="set('username', $any($event.target).value); usernameTouched = !!$any($event.target).value">
              @if (isNew()) { <span class="mt-1 block text-xs font-normal text-slate-500">Leave empty to use the part of the e-mail before @ (a number is added if it is taken).</span> }
              @for (e of errors()['username'] ?? []; track e) { <span class="help-error block">{{ e }}</span> }</label>
            @for (f of textFields; track f.name) {
              <label class="fx-label !mt-0">{{ f.label }}
                <input class="field mt-1 block w-full" [type]="f.name === 'phone_number' ? 'tel' : 'text'" [value]="v()[f.name]" (input)="set(f.name, $any($event.target).value)">
                @for (e of errors()[f.name] ?? []; track e) { <span class="help-error block">{{ e }}</span> }</label>
            }
            <label class="fx-label !mt-0">Job title
              <select class="field mt-1 block w-full" (change)="set('job_title', $any($event.target).value)">
                <option value="">Select a job title</option>
                @for (g of d.job_titles; track g.group) {
                  @if (g.group) {
                    <optgroup [label]="g.group">@for (o of g.options; track o) { <option [value]="o" [selected]="o === v().job_title">{{ o }}</option> }</optgroup>
                  } @else {
                    @for (o of g.options; track o) { <option [value]="o" [selected]="o === v().job_title">{{ o }} (not in the list)</option> }
                  }
                }
              </select></label>
            <label class="fx-label !mt-0">Role @if (!v().is_site_team) { <span class="text-rose-500">*</span> }
              <select class="field mt-1 block w-full" (change)="set('role', $any($event.target).value)">
                <option value="">Select role</option>
                @for (r of d.roles; track r) { <option [value]="r" [selected]="r === v().role">{{ r }}</option> }
              </select>
              @for (e of errors()['role'] ?? []; track e) { <span class="help-error block">{{ e }}</span> }</label>
            @if (isNew()) {
              <label class="fx-label !mt-0">Password <span class="text-rose-500">*</span>
                <input class="field mt-1 block w-full" type="password" autocomplete="new-password" (input)="set('password1', $any($event.target).value)">
                <span class="mt-1 block text-xs font-normal text-slate-500">At least 10 characters; not too common, not only numbers, not similar to the name or e-mail.</span>
                @for (e of errors()['password1'] ?? []; track e) { <span class="help-error block">{{ e }}</span> }</label>
              <label class="fx-label !mt-0">Confirm password <span class="text-rose-500">*</span>
                <input class="field mt-1 block w-full" type="password" autocomplete="new-password" (input)="set('password2', $any($event.target).value)">
                @for (e of errors()['password2'] ?? []; track e) { <span class="help-error block">{{ e }}</span> }</label>
            }
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h2 class="section-title">Access</h2>
            <span class="hidden text-xs text-slate-500 sm:inline">Give a whole organization, clusters, single properties, or a mix. Only what you can access yourself is listed.</span>
          </div>
          <div class="card-body space-y-5">
            <div>
              <h3 class="text-sm font-semibold"><i class="fas fa-building mr-1 text-xs text-slate-400"></i> Organizations
                <span class="ml-1 text-xs font-normal text-slate-500">Every property of the organization, including properties added later.</span></h3>
              <div class="mt-2"><app-id-picker [options]="orgOptions()" placeholder="Search organizations…" empty="No organization you can assign." [selected]="v().organizations" (selectedChange)="set('organizations', $event)" /></div>
              @for (e of errors()['organizations'] ?? []; track e) { <p class="help-error">{{ e }}</p> }
            </div>
            <div>
              <h3 class="text-sm font-semibold"><i class="fas fa-layer-group mr-1 text-xs text-slate-400"></i> Clusters
                <span class="ml-1 text-xs font-normal text-slate-500">Every property in the cluster, including properties added to it later.</span></h3>
              <div class="mt-2"><app-id-picker [options]="clusterOptions()" placeholder="Search clusters…" empty="No cluster you can assign." [selected]="v().clusters" (selectedChange)="set('clusters', $event)" /></div>
              @for (e of errors()['clusters'] ?? []; track e) { <p class="help-error">{{ e }}</p> }
            </div>
            <div>
              <h3 class="text-sm font-semibold"><i class="fas fa-hotel mr-1 text-xs text-slate-400"></i> Properties
                <span class="ml-1 text-xs font-normal text-slate-500">Single properties.</span></h3>
              <div class="mt-2"><app-id-picker [options]="propertyOptions()" placeholder="Search properties…" empty="No property you can assign." [selected]="v().properties" (selectedChange)="set('properties', $event)" /></div>
              @for (e of errors()['properties'] ?? []; track e) { <p class="help-error">{{ e }}</p> }
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-body flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div class="space-y-2">
              <label class="flex items-center gap-2 text-sm"><input type="checkbox" [checked]="v().is_active" (change)="set('is_active', $any($event.target).checked)"> Active (can sign in)</label>
              @if (d.can_site_team) {
                <label class="flex items-center gap-2 text-sm" title="For your own staff: sees and manages every organization, property and user. Role and access are then not needed.">
                  <input type="checkbox" [checked]="v().is_site_team" (change)="set('is_site_team', $any($event.target).checked)"> <i class="fas fa-shield-halved text-xs text-slate-400"></i> Site team (superuser)</label>
              }
              @if (isNew()) {
                <div>
                  <label class="flex items-center gap-2 text-sm"><input type="checkbox" [checked]="v().send_welcome_email" (change)="set('send_welcome_email', $any($event.target).checked)"> Send a welcome e-mail</label>
                  <p class="ml-6 mt-1 text-xs text-slate-500">Sign-in link, role, properties and a one-time link to choose their own password. The password is never e-mailed.</p>
                </div>
              }
            </div>
            <div class="flex shrink-0 justify-end gap-2">
              <a [routerLink]="isNew() ? '/users' : ['/users', d.user!.id]" class="btn btn-secondary">Cancel</a>
              <button type="submit" class="btn btn-primary" [disabled]="busy()">Save</button>
            </div>
          </div>
        </div>
      </form>
    }`,
})
export class UserFormPage {
  private api = inject(UsersApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  readonly id = input<string>();
  readonly data = signal<UserFormData | null>(null);
  readonly v = signal<UserValues>({ ...EMPTY });
  readonly errors = signal<Record<string, string[]>>({});
  readonly busy = signal(false);
  readonly suggested = signal('');
  readonly isNew = computed(() => !this.data()?.user);
  usernameTouched = false;

  readonly textFields: { name: 'first_name' | 'last_name' | 'display_name' | 'phone_number'; label: string }[] = [
    { name: 'first_name', label: 'First name' }, { name: 'last_name', label: 'Last name' },
    { name: 'display_name', label: 'Display name' }, { name: 'phone_number', label: 'Phone number' },
  ];
  readonly orgOptions = computed(() => (this.data()?.organizations ?? []).map(o => ({ id: o.id, label: o.label })));
  readonly clusterOptions = computed(() => (this.data()?.clusters ?? []).map(c => ({ id: c.id, label: c.label })));
  readonly propertyOptions = computed(() => (this.data()?.properties ?? []).map(p => ({ id: p.id, label: p.name, sub: `${p.resort} · ${p.organization}` })));

  constructor() {
    effect(() => {
      const id = this.id() ? Number(this.id()) : undefined;
      untracked(() => this.api.form(id).subscribe(d => {
        this.data.set(d);
        this.v.set(d.user ? { ...EMPTY, ...d.user } : { ...EMPTY });
        this.usernameTouched = !!d.user;
        this.heading.set(d.user ? `Edit ${d.user.name}` : 'Create user', 'Role and properties decide what this user can see and do.');
      }));
    });
  }

  set<K extends keyof UserValues>(key: K, value: UserValues[K]) { this.v.update(x => ({ ...x, [key]: value })); }

  /** New user: suggest a free username from the e-mail until one is typed. */
  suggest() {
    const email = this.v().email;
    if (!this.isNew() || this.usernameTouched || !email.includes('@')) return;
    this.api.suggestUsername(email).subscribe(r => this.suggested.set(r.username));
  }

  save(e: Event) {
    e.preventDefault();
    this.busy.set(true);
    const id = this.data()?.user?.id ?? null;
    this.api.save(id, this.v()).subscribe({
      next: r => this.router.navigate(id ? ['/users', id] : ['/users'], { state: { notice: [r.notice, r.warning].filter(Boolean).join(' ') } }),
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        this.errors.set(err.error?.errors ?? { __all__: [err.error?.detail ?? 'Not saved.'] });
        window.scrollTo({ top: 0, behavior: 'smooth' });
      },
    });
  }
}
