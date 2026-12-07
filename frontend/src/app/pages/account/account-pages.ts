import { Component, OnInit, inject, input, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { AccountApi, FormErrors, errorsOf } from './account.api';

/** One box of the account pages (registration/_auth_card.html): icon, title, text, then the form or the buttons. */
@Component({
  selector: 'app-auth-card',
  imports: [RouterLink],
  template: `
    <div class="mx-auto w-full max-w-md rounded-xl border border-slate-200 bg-white p-8 shadow-panel dark:border-slate-800 dark:bg-slate-900">
      <span class="mb-4 flex h-11 w-11 items-center justify-center rounded-xl"
            [class]="tone() === 'ok' ? 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-400'
                   : tone() === 'warn' ? 'bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-400'
                   : 'bg-brand-50 text-brand-700 dark:bg-amber-400/10 dark:text-brand-accent'">
        <i class="fas" [class]="icon()" aria-hidden="true"></i>
      </span>
      <h1 class="text-xl font-semibold text-slate-900 dark:text-white">{{ heading() }}</h1>
      @if (text()) { <p class="mt-2 text-sm leading-relaxed text-slate-500 dark:text-slate-400">{{ text() }}</p> }
      <ng-content />
      <div class="mt-6 flex items-center justify-between gap-3 text-sm">
        @if (primary(); as p) { <a [routerLink]="p.route" class="btn btn-primary">{{ p.label }}</a> }
        @if (back()) {
          <a routerLink="/login" [class]="primary() ? 'text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200'
                                                    : 'font-medium text-brand-700 hover:text-brand-800 dark:text-brand-accent dark:hover:text-amber-300'">
            <i class="fas fa-arrow-left mr-1 text-xs" aria-hidden="true"></i> Back to sign in</a>
        }
      </div>
    </div>`,
})
export class AuthCard {
  readonly icon = input.required<string>();
  readonly tone = input<'brand' | 'ok' | 'warn'>('brand');
  readonly heading = input.required<string>();
  readonly text = input('');
  readonly primary = input<{ route: string; label: string } | null>(null);
  readonly back = input(true);
}

/** A field's messages under it, and the form's own above the fields. */
@Component({
  selector: 'app-field-errors',
  template: `@for (m of list(); track $index) { <p class="mt-1 text-xs text-rose-600">{{ m }}</p> }`,
})
export class FieldErrors {
  readonly list = input<string[] | undefined>([]);
}

@Component({
  selector: 'app-form-error',
  template: `@if (list()?.length) { <div class="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950 dark:text-rose-200">{{ list()!.join(' ') }}</div> }`,
})
export class FormError {
  readonly list = input<string[] | undefined>([]);
}

/** Sign in (registration/login.html). After signing in the whole app loads at `next` (its menus, rights, scope). */
@Component({
  selector: 'app-login-page',
  imports: [RouterLink, FieldErrors, FormError],
  template: `
    @if (api.state(); as st) {
      <div class="mx-auto w-full max-w-md rounded-xl border border-slate-200 bg-white p-8 shadow-panel dark:border-slate-800 dark:bg-slate-900">
        <span class="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-700 dark:bg-amber-400/10 dark:text-brand-accent">
          <i class="fas fa-sign-in-alt" aria-hidden="true"></i>
        </span>
        <h1 class="text-xl font-semibold text-slate-900 dark:text-white">{{ st.site.sign_in_title }}</h1>
        @if (st.site.sign_in_text) { <p class="mt-2 text-sm leading-relaxed text-slate-500 dark:text-slate-400">{{ st.site.sign_in_text }}</p> }
        <form class="mt-6 space-y-4" (submit)="submit($event)">
          <app-form-error [list]="errors()['__all__']" />
          <div>
            <label for="id_username" class="mb-1 block text-sm font-medium">Email or username</label>
            <input id="id_username" name="username" class="field mt-1 block w-full" autocomplete="username" autocapitalize="none" required autofocus>
            <app-field-errors [list]="errors()['username']" />
          </div>
          <div>
            <label for="id_password" class="mb-1 block text-sm font-medium">Password</label>
            <input id="id_password" name="password" type="password" class="field mt-1 block w-full" autocomplete="current-password" required>
            <app-field-errors [list]="errors()['password']" />
          </div>
          <button class="btn btn-primary w-full" [disabled]="busy()">{{ busy() ? 'Signing in…' : 'Sign in' }}</button>
        </form>
        <div class="mt-6 flex items-center justify-between gap-3 text-sm">
          <a routerLink="/password-reset" class="font-medium text-brand-700 hover:text-brand-800 dark:text-brand-accent dark:hover:text-amber-300">Forgot password?</a>
          @if (st.site.support_email) {
            <a [href]="'mailto:' + st.site.support_email" class="text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200">Need help?</a>
          } @else {
            <span class="flex items-center gap-1 text-xs text-slate-400"><i class="fas fa-shield-alt" aria-hidden="true"></i> Secure session</span>
          }
        </div>
      </div>
    }`,
})
export class LoginPage {
  readonly api = inject(AccountApi);
  readonly next = input<string>();
  readonly errors = signal<FormErrors>({});
  readonly busy = signal(false);

  submit(e: Event) {
    e.preventDefault();
    const f = new FormData(e.target as HTMLFormElement);
    this.busy.set(true);
    this.errors.set({});
    this.api.login({ username: String(f.get('username') ?? ''), password: String(f.get('password') ?? ''), next: this.next() ?? '' })
      .subscribe({
        next: r => location.assign(r.next),   // a full load: the shell starts with the new session
        error: err => { this.errors.set(errorsOf(err)); this.busy.set(false); },
      });
  }
}

/** Forgot your password? (registration/password_reset_form.html). */
@Component({
  selector: 'app-password-reset-page',
  imports: [AuthCard, FieldErrors, FormError],
  template: `
    <app-auth-card icon="fa-key" heading="Forgot your password?"
                   text="Enter the e-mail address of your account and we will send you a link to choose a new password.">
      <form class="mt-6 space-y-4" (submit)="submit($event)">
        <app-form-error [list]="errors()['__all__']" />
        <div>
          <label for="id_email" class="mb-1 block text-sm font-medium">Email</label>
          <input id="id_email" name="email" type="email" class="field mt-1 block w-full" autocomplete="email" required autofocus>
          <app-field-errors [list]="errors()['email']" />
        </div>
        <button class="btn btn-primary w-full" [disabled]="busy()">Send the reset link</button>
      </form>
    </app-auth-card>`,
})
export class PasswordResetPage {
  private api = inject(AccountApi);
  private router = inject(Router);
  readonly errors = signal<FormErrors>({});
  readonly busy = signal(false);

  submit(e: Event) {
    e.preventDefault();
    const email = String(new FormData(e.target as HTMLFormElement).get('email') ?? '');
    this.busy.set(true);
    this.api.reset(email).subscribe({
      next: () => this.router.navigateByUrl('/password-reset/sent'),
      error: err => { this.errors.set(errorsOf(err)); this.busy.set(false); },
    });
  }
}

/** Check your e-mail (registration/password_reset_done.html). */
@Component({
  selector: 'app-reset-sent-page',
  imports: [AuthCard],
  template: `<app-auth-card icon="fa-envelope-open-text" heading="Check your e-mail"
    text="If an account uses that address, a link to choose a new password is on its way. It works once and expires in a few days. Nothing arrived? Check your spam folder, or ask your administrator." />`,
})
export class ResetSentPage {}

/** The e-mail's link: choose a new password, or "this link no longer works" (registration/password_reset_confirm.html). */
@Component({
  selector: 'app-password-set-page',
  imports: [AuthCard, FieldErrors, FormError],
  template: `
    @if (valid() === true) {
      <app-auth-card icon="fa-lock" heading="Choose a new password" text="Enter it twice. You will sign in with it from now on.">
        <form class="mt-6 space-y-4" (submit)="submit($event)">
          <app-form-error [list]="errors()['__all__']" />
          <div>
            <label for="id_new_password1" class="mb-1 block text-sm font-medium">New password</label>
            <input id="id_new_password1" name="new_password1" type="password" class="field mt-1 block w-full" autocomplete="new-password" required autofocus>
            @if (help().length) {
              <div class="mt-1 text-xs text-slate-500"><ul class="list-disc pl-4">@for (h of help(); track $index) { <li>{{ h }}</li> }</ul></div>
            }
            <app-field-errors [list]="errors()['new_password1']" />
          </div>
          <div>
            <label for="id_new_password2" class="mb-1 block text-sm font-medium">New password confirmation</label>
            <input id="id_new_password2" name="new_password2" type="password" class="field mt-1 block w-full" autocomplete="new-password" required>
            <app-field-errors [list]="errors()['new_password2']" />
          </div>
          <button class="btn btn-primary w-full" [disabled]="busy()">Save the password</button>
        </form>
      </app-auth-card>
    } @else if (valid() === false) {
      <app-auth-card icon="fa-unlink" tone="warn" heading="This link no longer works"
                     text="Password links work once and expire after a few days. Ask for a new one below."
                     [primary]="{ route: '/password-reset', label: 'Send a new link' }" />
    }`,
})
export class PasswordSetPage implements OnInit {
  private api = inject(AccountApi);
  private router = inject(Router);
  readonly uid = input.required<string>();
  readonly token = input.required<string>();
  readonly valid = signal<boolean | null>(null);
  readonly errors = signal<FormErrors>({});
  readonly busy = signal(false);
  readonly help = () => this.api.state()?.password_help ?? [];

  ngOnInit() {
    this.api.linkValid(this.uid(), this.token()).subscribe({
      next: r => this.valid.set(r.valid),
      error: () => this.valid.set(false),
    });
  }

  submit(e: Event) {
    e.preventDefault();
    const f = new FormData(e.target as HTMLFormElement);
    this.busy.set(true);
    this.errors.set({});
    this.api.setPassword(this.uid(), this.token(), {
      new_password1: String(f.get('new_password1') ?? ''), new_password2: String(f.get('new_password2') ?? ''),
    }).subscribe({
      next: () => this.router.navigateByUrl('/reset/complete', { replaceUrl: true }),   // the link leaves the history
      error: err => {
        if (err?.error?.valid === false) this.valid.set(false);
        this.errors.set(errorsOf(err));
        this.busy.set(false);
      },
    });
  }
}

/** Your password is saved (registration/password_reset_complete.html). */
@Component({
  selector: 'app-reset-complete-page',
  imports: [AuthCard],
  template: `<app-auth-card icon="fa-check-circle" tone="ok" heading="Your password is saved" text="Sign in with your new password."
                            [primary]="{ route: '/login', label: 'Sign in' }" [back]="false" />`,
})
export class ResetCompletePage {}

/** You have signed out (registration/logged_out.html). */
@Component({
  selector: 'app-signed-out-page',
  imports: [AuthCard],
  template: `<app-auth-card icon="fa-sign-out-alt" tone="ok" heading="You have signed out"
                            text="Your session has ended. Close the browser if you use a shared computer."
                            [primary]="{ route: '/login', label: 'Sign in again' }" [back]="false" />`,
})
export class SignedOutPage {}
