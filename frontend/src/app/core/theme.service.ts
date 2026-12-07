import { Injectable, inject, signal } from '@angular/core';
import { ApiService } from './api.service';
import { SessionStore } from './session.store';

export type ThemeMode = 'light' | 'dark' | 'system';

/** Light / dark look, as in the Django pages: the profile's choice wins, kept in localStorage for the first paint. */
@Injectable({ providedIn: 'root' })
export class ThemeService {
  private api = inject(ApiService);
  private session = inject(SessionStore);
  readonly mode = signal<ThemeMode>('system');
  /** True while the dark look is on (charts read it to pick their colours). */
  readonly dark = signal(document.documentElement.classList.contains('dark'));
  private media = matchMedia('(prefers-color-scheme: dark)');

  init(mode: ThemeMode): void {
    this.apply(mode);
    this.media.addEventListener('change', () => { if (this.mode() === 'system') this.apply('system'); });
  }

  set(mode: ThemeMode): void {
    this.apply(mode);
    const url = this.session.links()['theme'];
    if (url) this.api.saveTheme(url, mode).subscribe({ error: () => {} });
  }

  isDark(): boolean { return document.documentElement.classList.contains('dark'); }

  /** Show a mode without saving it (the profile page saves it with the rest of the form). */
  apply(mode: ThemeMode): void {
    this.mode.set(mode);
    localStorage.setItem('theme', mode);
    const dark = mode === 'dark' || (mode === 'system' && this.media.matches);
    document.documentElement.classList.toggle('dark', dark);
    this.dark.set(dark);
  }
}
