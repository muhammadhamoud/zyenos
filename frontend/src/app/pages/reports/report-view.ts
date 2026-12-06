import { Component, ElementRef, OnDestroy, effect, inject, input, signal, untracked, viewChild } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { ReportEmbedData } from '../../core/models';
import { SessionStore } from '../../core/session.store';
import { PageHeading } from '../../core/page-heading';

declare global { interface Window { powerbi?: any; ['powerbi-client']?: any; } }

let clientLoading: Promise<void> | null = null;
/** The Power BI client (static/vendor/powerbi, the same file the Django page uses), loaded on the first report. */
function loadPowerBiClient(): Promise<void> {
  if (window.powerbi) return Promise.resolve();
  clientLoading ??= new Promise((resolve, reject) => {
    const s = document.createElement('script');
    s.src = '/static/vendor/powerbi/powerbi.min.js';
    s.onload = () => resolve();
    s.onerror = () => { clientLoading = null; reject(new Error('Power BI client failed to load')); };
    document.head.appendChild(s);
  });
  return clientLoading;
}

/** One embedded Power BI report (templates/powerbi/report_embed.html, static/js/powerbi_embed.js). */
@Component({
  selector: 'app-report-view',
  imports: [RouterLink],
  template: `
    <div class="space-y-4">
      <nav class="text-sm text-slate-500">
        <a routerLink="/reports" class="hover:underline">Reports</a>
        @if (data(); as d) { <i class="fas fa-chevron-right mx-1 text-[10px]"></i> <a [routerLink]="['/reports/groups', d.report.group.slug]" class="hover:underline">{{ d.report.group.name }}</a> <i class="fas fa-chevron-right mx-1 text-[10px]"></i> {{ d.report.name }} }
      </nav>
      @if (message()) {
        <div class="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200">{{ message() }}</div>
      }
      <div class="rounded-xl border border-slate-200 bg-white p-4 shadow-soft dark:border-slate-800 dark:bg-slate-900">
        <div #container class="h-[70vh] w-full rounded-xl bg-slate-100 dark:bg-slate-950"></div>
      </div>
    </div>`,
})
export class ReportViewPage implements OnDestroy {
  private api = inject(ApiService);
  private session = inject(SessionStore);
  private heading = inject(PageHeading);
  readonly slug = input.required<string>();
  readonly data = signal<ReportEmbedData | null>(null);
  readonly message = signal('');
  private container = viewChild.required<ElementRef<HTMLElement>>('container');

  constructor() {
    effect(() => {
      const slug = this.slug();
      this.session.scopeVersion();
      untracked(() => this.load(slug));
    });
  }

  private load(slug: string) {
    this.reset();
    this.message.set('');
    this.api.reportEmbed(slug).subscribe({
      next: d => {
        this.data.set(d);
        this.heading.set(d.report.name, d.report.description);
        if (d.error) { this.message.set(d.error); return; }
        if (d.embed) this.embed(d.embed);
      },
      error: (e: HttpErrorResponse) => this.message.set(e.status === 404 ? "This report isn't available in your current scope." : "The report couldn't be loaded. Try again in a minute."),
    });
  }

  private async embed(cfg: NonNullable<ReportEmbedData['embed']>) {
    try {
      await loadPowerBiClient();
      const models = window['powerbi-client'].models;
      window.powerbi.embed(this.container().nativeElement, {
        type: cfg.type, tokenType: models.TokenType.Embed, accessToken: cfg.access_token, embedUrl: cfg.embed_url, id: cfg.report_id,
        settings: { panes: { filters: { visible: false }, pageNavigation: { visible: true } }, background: models.BackgroundType.Transparent },
      });
    } catch {
      this.message.set("The Power BI viewer couldn't be loaded.");
    }
  }

  private reset() { const el = this.container?.()?.nativeElement; if (el && window.powerbi) window.powerbi.reset(el); }
  ngOnDestroy() { this.reset(); }
}
