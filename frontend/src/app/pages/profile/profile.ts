import { Component, OnDestroy, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { SessionStore } from '../../core/session.store';
import { ThemeMode, ThemeService } from '../../core/theme.service';
import { ProfileApi, ProfileData } from './profile.api';

type Details = ProfileData['details'];
type Prefs = ProfileData['preferences'];

/** My profile (templates/users/profile.html): photo, details, preferences and password on one page. Role and access
 *  are read-only (set by an admin). The server checks everything with the Django page's forms. */
@Component({
  selector: 'app-profile',
  imports: [DatePipe],
  template: `
    @let d = data();
    @if (notice()) { <div class="dm-note mb-4"><i class="fas fa-check-circle text-emerald-500"></i> {{ notice() }}</div> }
    @if (d) {
      <div class="grid gap-4 lg:grid-cols-3">
        <!-- left: identity, access, password -->
        <div class="space-y-4">
          <div class="card">
            <div class="card-body flex flex-col items-center text-center">
              <div class="relative">
                @if (preview()) {
                  <img [src]="preview()" alt="" class="h-24 w-24 rounded-full object-cover ring-2 ring-white shadow dark:ring-slate-800">
                } @else if (d.user.avatar_url && !removed()) {
                  <img [src]="d.user.avatar_url" alt="" class="h-24 w-24 rounded-full object-cover ring-2 ring-white shadow dark:ring-slate-800">
                } @else {
                  <span class="inline-flex h-24 w-24 items-center justify-center rounded-full bg-gradient-to-br from-brand-600 to-brand-secondary text-2xl font-semibold text-white"
                        [class.opacity-40]="removed()">{{ d.user.initials }}</span>
                }
                <label for="avatar-upload" class="btn btn-secondary btn-sm btn-icon absolute -bottom-1 -right-1 rounded-full" title="Change photo">
                  <i class="fas fa-camera text-xs"></i>
                </label>
                <input #file type="file" id="avatar-upload" class="hidden" accept="image/jpeg,image/png,image/webp,image/gif" (change)="pick(file)">
              </div>
              <p class="mt-3 text-base font-semibold">{{ d.user.name || d.user.email }}</p>
              <p class="text-xs text-slate-500">{{ d.user.email }}</p>
              <div class="mt-2 flex flex-wrap justify-center gap-1">
                <span class="badge badge-info">{{ d.user.role }}</span>
                @if (d.details.job_title) { <span class="badge">{{ d.details.job_title }}</span> }
              </div>
              <div class="mt-3 flex items-center gap-2 text-xs">
                @if (preview()) { <span class="text-amber-600">New photo selected: save to apply.</span> }
                @if (removed()) { <span class="text-amber-600">Photo will be removed when you save.</span> }
                @if (d.has_avatar && !preview() && !removed()) { <button type="button" class="link link-danger" (click)="removed.set(true)">Remove photo</button> }
                @if (preview() || removed()) { <button type="button" class="link" (click)="resetPhoto(file)">Undo</button> }
              </div>
              @for (e of errors()['avatar_upload'] ?? []; track e) { <p class="help-error">{{ e }}</p> }
              <p class="mt-2 text-[11px] text-slate-400">JPG, PNG or WebP. Stored as a 256 px square.</p>
            </div>
          </div>

          <div class="card">
            <div class="card-header"><h2 class="section-title">Access</h2><span class="text-xs text-slate-500">Set by your admin</span></div>
            <dl class="card-body grid grid-cols-3 gap-x-3 gap-y-2 text-sm">
              <dt class="text-slate-500">Role</dt><dd class="col-span-2 font-medium">{{ d.user.role }}</dd>
              <dt class="text-slate-500">Status</dt>
              <dd class="col-span-2">
                @if (d.account.is_active) { <span class="badge badge-success">Active</span> } @else { <span class="badge badge-danger">Inactive</span> }
              </dd>
              <dt class="text-slate-500">Username</dt><dd class="col-span-2">{{ d.user.username }}</dd>
              <dt class="text-slate-500">Member since</dt><dd class="col-span-2">{{ d.account.date_joined | date: 'dd MMM y' }}</dd>
              <dt class="text-slate-500">Access</dt>
              <dd class="col-span-2">
                <div class="badge-group">
                  @for (a of d.account.access; track $index) {
                    @switch (a.kind) {
                      @case ('organization') { <span class="badge badge-brand" title="Organization: every property, also ones added later"><i class="fas fa-building text-[10px]"></i> {{ a.name }} · all</span> }
                      @case ('cluster') { <span class="badge badge-info" title="Cluster: every property in it"><i class="fas fa-layer-group text-[10px]"></i> {{ a.name }}</span> }
                      @default { <span class="badge">{{ a.name }}</span> }
                    }
                  } @empty {
                    <span class="text-xs text-slate-400">{{ d.account.is_superuser ? 'All properties' : 'No access' }}</span>
                  }
                </div>
              </dd>
            </dl>
          </div>

          <div class="card">
            <div class="card-header">
              <h2 class="section-title">Password</h2>
              <button type="button" class="btn btn-ghost btn-sm" (click)="togglePassword()">{{ passwordOpen() ? 'Cancel' : 'Change' }}</button>
            </div>
            @if (passwordOpen()) {
              <form class="card-body space-y-3" (submit)="changePassword($event, pw)" #pw>
                @for (f of passwordFields; track f.name) {
                  <label class="fx-label">{{ f.label }}
                    <input type="password" class="field mt-1 block w-full" [name]="f.name" [attr.autocomplete]="f.auto" required>
                    @for (e of pwErrors()[f.name] ?? []; track e) { <span class="help-error block">{{ e }}</span> }
                  </label>
                }
                @for (e of pwErrors()['__all__'] ?? []; track e) { <p class="help-error">{{ e }}</p> }
                <button type="submit" class="btn btn-primary btn-sm" [disabled]="busy()">Update password</button>
              </form>
            } @else {
              <p class="card-body pt-0 text-xs text-slate-500">Last signed in {{ d.account.last_login ? (d.account.last_login | date: 'dd MMM y HH:mm') : 'never' }}.</p>
            }
          </div>
        </div>

        <!-- right: editable details -->
        <form class="space-y-4 lg:col-span-2" (submit)="save($event)">
          @if (errors()['__all__']) { <div class="dm-note">{{ errors()['__all__'].join(' ') }}</div> }
          <div class="card">
            <div class="card-header"><h2 class="section-title">Details</h2></div>
            <div class="card-body grid gap-4 md:grid-cols-2">
              @for (f of detailFields; track f.name) {
                <label class="fx-label !mt-0">{{ f.label }}
                  @if (f.name === 'job_title') {
                    <select class="field mt-1 block w-full" [value]="details().job_title" (change)="setDetail('job_title', $any($event.target).value)">
                      <option value="">Select a job title</option>
                      @for (g of d.choices.job_titles; track g.group) {
                        @if (g.group) {
                          <optgroup [label]="g.group">
                            @for (o of g.options; track o) { <option [value]="o" [selected]="o === details().job_title">{{ o }}</option> }
                          </optgroup>
                        } @else {
                          @for (o of g.options; track o) { <option [value]="o" [selected]="o === details().job_title">{{ o }} (not in the list)</option> }
                        }
                      }
                    </select>
                  } @else {
                    <input class="field mt-1 block w-full" [type]="f.name === 'phone_number' ? 'tel' : 'text'" [value]="details()[f.name]"
                           (input)="setDetail(f.name, $any($event.target).value)">
                  }
                  @for (e of errors()[f.name] ?? []; track e) { <span class="help-error block">{{ e }}</span> }
                </label>
              }
              <label class="fx-label !mt-0">E-mail
                <input type="email" [value]="d.user.email" disabled class="block w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-800 mt-1">
              </label>
              <label class="fx-label !mt-0 md:col-span-2">About you
                <textarea class="field mt-1 block w-full" rows="3" [value]="prefs().bio" (input)="setPref('bio', $any($event.target).value)"></textarea>
                @for (e of errors()['bio'] ?? []; track e) { <span class="help-error block">{{ e }}</span> }
              </label>
            </div>
          </div>

          <div class="card" id="preferences">
            <div class="card-header"><h2 class="section-title">Preferences</h2></div>
            <div class="card-body grid gap-4 md:grid-cols-3">
              <label class="fx-label !mt-0">Timezone
                <select class="field mt-1 block w-full" (change)="setPref('timezone', $any($event.target).value)">
                  @for (z of d.choices.timezones; track z) { <option [value]="z" [selected]="z === prefs().timezone">{{ z.replaceAll('_', ' ') }}</option> }
                </select>
                @for (e of errors()['timezone'] ?? []; track e) { <span class="help-error block">{{ e }}</span> }
              </label>
              <label class="fx-label !mt-0">Theme
                <select class="field mt-1 block w-full" (change)="setPref('theme_preference', $any($event.target).value)">
                  @for (t of d.choices.themes; track t.value) { <option [value]="t.value" [selected]="t.value === prefs().theme_preference">{{ t.label }}</option> }
                </select>
              </label>
              <label class="fx-label !mt-0">Language
                <select class="field mt-1 block w-full" (change)="setPref('locale', $any($event.target).value)">
                  @for (l of d.choices.locales; track l.value) { <option [value]="l.value" [selected]="l.value === prefs().locale">{{ l.label }}</option> }
                </select>
              </label>
              <div class="space-y-2 md:col-span-3">
                <label class="flex items-center gap-2 text-sm"><input type="checkbox" [checked]="prefs().receive_email_notifications"
                       (change)="setPref('receive_email_notifications', $any($event.target).checked)"> Receive e-mail notifications</label>
                <label class="flex items-center gap-2 text-sm"><input type="checkbox" [checked]="prefs().receive_product_announcements"
                       (change)="setPref('receive_product_announcements', $any($event.target).checked)"> Receive product announcements</label>
              </div>
            </div>
          </div>

          <div class="flex justify-end gap-2">
            <button type="button" class="btn btn-secondary" (click)="discard(file)">Discard changes</button>
            <button type="submit" class="btn btn-primary" [disabled]="busy()">Save profile</button>
          </div>
        </form>
      </div>
    }`,
})
export class ProfilePage implements OnDestroy {
  private api = inject(ProfileApi);
  private session = inject(SessionStore);
  private theme = inject(ThemeService);

  readonly data = signal<ProfileData | null>(null);
  readonly details = signal<Details>({ first_name: '', last_name: '', display_name: '', job_title: '', phone_number: '' });
  readonly prefs = signal<Prefs>({ timezone: '', theme_preference: 'system', locale: 'en', bio: '',
                                   receive_email_notifications: true, receive_product_announcements: true });
  readonly preview = signal<string | null>(null);
  readonly removed = signal(false);
  readonly errors = signal<Record<string, string[]>>({});
  readonly pwErrors = signal<Record<string, string[]>>({});
  readonly passwordOpen = signal(false);
  readonly notice = signal('');
  readonly busy = signal(false);
  private upload: File | null = null;

  readonly detailFields: { name: keyof Details; label: string }[] = [
    { name: 'first_name', label: 'First name' }, { name: 'last_name', label: 'Last name' },
    { name: 'display_name', label: 'Display name' }, { name: 'job_title', label: 'Job title' },
    { name: 'phone_number', label: 'Phone number' },
  ];
  readonly passwordFields = [
    { name: 'old_password', label: 'Old password', auto: 'current-password' },
    { name: 'new_password1', label: 'New password', auto: 'new-password' },
    { name: 'new_password2', label: 'New password confirmation', auto: 'new-password' },
  ];

  constructor() { this.api.get().subscribe(d => this.fill(d)); }

  ngOnDestroy() { this.clearPreview(); }

  private fill(d: ProfileData) {
    this.data.set(d);
    this.details.set({ ...d.details });
    this.prefs.set({ ...d.preferences });
    if (location.hash === '#preferences') setTimeout(() => document.getElementById('preferences')?.scrollIntoView({ block: 'start' }));
  }

  setDetail(name: keyof Details, value: string) { this.details.update(v => ({ ...v, [name]: value })); }
  setPref<K extends keyof Prefs>(name: K, value: Prefs[K]) { this.prefs.update(v => ({ ...v, [name]: value })); }

  pick(input: HTMLInputElement) {
    const f = input.files?.[0];
    if (!f) return;
    this.clearPreview();
    this.upload = f;
    this.preview.set(URL.createObjectURL(f));
    this.removed.set(false);
  }

  resetPhoto(input: HTMLInputElement) {
    this.clearPreview();
    this.removed.set(false);
    input.value = '';
  }

  private clearPreview() {
    const p = this.preview();
    if (p) URL.revokeObjectURL(p);
    this.preview.set(null);
    this.upload = null;
  }

  discard(input: HTMLInputElement) {
    const d = this.data();
    if (!d) return;
    this.resetPhoto(input);
    this.errors.set({});
    this.fill(d);
  }

  save(e: Event) {
    e.preventDefault();
    const form = new FormData();
    for (const [k, v] of Object.entries({ ...this.details(), ...this.prefs() })) form.append(k, typeof v === 'boolean' ? String(v) : v);
    if (this.upload) form.append('avatar_upload', this.upload);
    if (this.removed()) form.append('remove_avatar', 'true');
    this.busy.set(true);
    this.api.save(form).subscribe({
      next: d => {
        this.busy.set(false);
        this.errors.set({});
        this.clearPreview();
        this.removed.set(false);
        const file = document.getElementById('avatar-upload') as HTMLInputElement | null;
        if (file) file.value = '';
        this.fill(d);
        this.session.setUser(d.user);
        this.theme.apply(d.preferences.theme_preference as ThemeMode);
        this.notice.set('Profile saved.');
      },
      error: (err: HttpErrorResponse) => {
        this.busy.set(false);
        this.notice.set('');
        this.errors.set(err.error?.errors ?? { __all__: ['Not saved.'] });
      },
    });
  }

  togglePassword() { this.passwordOpen.update(v => !v); this.pwErrors.set({}); }

  changePassword(e: Event, form: HTMLFormElement) {
    e.preventDefault();
    const v = (n: string) => (form.elements.namedItem(n) as HTMLInputElement).value;
    this.busy.set(true);
    this.api.changePassword({ old_password: v('old_password'), new_password1: v('new_password1'), new_password2: v('new_password2') }).subscribe({
      next: () => { this.busy.set(false); this.passwordOpen.set(false); this.pwErrors.set({}); this.notice.set('Password changed.'); },
      error: (err: HttpErrorResponse) => { this.busy.set(false); this.pwErrors.set(err.error?.errors ?? { __all__: ['Not changed.'] }); },
    });
  }
}
