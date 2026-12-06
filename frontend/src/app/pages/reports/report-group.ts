import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { ReportGroupData } from '../../core/models';
import { SessionStore } from '../../core/session.store';
import { PageHeading } from '../../core/page-heading';
import { ReportTile } from './card';

/** One report group and its reports (templates/powerbi/group_detail.html). */
@Component({
  selector: 'app-report-group',
  imports: [RouterLink, ReportTile],
  template: `
    <div class="space-y-4">
      <nav class="text-sm text-slate-500"><a routerLink="/reports" class="hover:underline">Reports</a> <i class="fas fa-chevron-right mx-1 text-[10px]"></i> {{ data()?.group?.name }}</nav>
      @if (missing()) {
        <div class="dm-note"><i class="fas fa-info-circle"></i> This report group isn't available in your current scope.</div>
      }
      <div class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        @for (r of data()?.reports ?? []; track r.slug) {
          <app-report-tile [link]="'/reports/reports/' + r.slug" [name]="r.name" [description]="r.description" [color]="r.group.color" />
        } @empty {
          @if (data()) {
            <div class="rounded-xl border border-dashed border-slate-300 bg-white px-4 py-8 text-center md:col-span-2 xl:col-span-3 dark:border-slate-700 dark:bg-slate-900">
              <p class="text-lg font-semibold">No reports in this group</p>
              <p class="mt-2 text-sm text-slate-500 dark:text-slate-400">Add reports to this group or check property subscriptions.</p>
            </div>
          }
        }
      </div>
    </div>`,
})
export class ReportGroupPage {
  private api = inject(ApiService);
  private session = inject(SessionStore);
  private heading = inject(PageHeading);
  readonly slug = input.required<string>();
  readonly data = signal<ReportGroupData | null>(null);
  readonly missing = signal(false);

  constructor() {
    effect(() => {
      const slug = this.slug();
      this.session.scopeVersion();
      untracked(() => this.api.reportGroup(slug).subscribe({
        next: d => { this.data.set(d); this.missing.set(false); this.heading.set(d.group.name, d.group.description); },
        error: (e: HttpErrorResponse) => { this.data.set(null); this.missing.set(e.status === 404); },
      }));
    });
  }
}
