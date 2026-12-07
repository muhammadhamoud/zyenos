import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

/** AI Insights (Reports menu > AI Insights, apps/powerbi/embedded/context_processors.ai_insights_group): a preview
 *  until the insights are built (apps/insights). */
@Component({
  selector: 'app-insights',
  imports: [RouterLink],
  template: `
    <div class="card p-6 sm:p-8">
      <div class="flex flex-col gap-6 md:flex-row md:items-start">
        <span class="inline-flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-violet-50 text-2xl text-violet-600 dark:bg-violet-500/10 dark:text-violet-400" aria-hidden="true">
          <i class="fas fa-magic"></i>
        </span>
        <div class="min-w-0">
          <span class="badge badge-info">Coming soon</span>
          <h2 class="mt-2 text-lg font-semibold text-slate-900 dark:text-white">Your figures, explained in plain words</h2>
          <p class="help-muted mt-1">AI Insights will read the performance of the working scope and point out what changed and why:
            the days, segments and channels that moved revenue, occupancy and rate, against last year, budget and forecast.</p>
          <ul class="help-tips mt-4">
            <li><i class="fas fa-check text-violet-500"></i> A short summary of the period for the property, cluster or portfolio you are looking at.</li>
            <li><i class="fas fa-check text-violet-500"></i> Unusual movements in pickup, pace and cancellations, flagged as they happen.</li>
            <li><i class="fas fa-check text-violet-500"></i> Ask a question about your data and get the answer with the figures behind it.</li>
          </ul>
          <div class="mt-5 flex flex-wrap gap-2">
            <a routerLink="/dashboard" class="btn btn-primary"><i class="fas fa-tachometer-alt"></i> Open the Dashboard</a>
            <a routerLink="/reports" class="btn btn-secondary"><i class="fas fa-chart-line"></i> Browse reports</a>
          </div>
        </div>
      </div>
    </div>`,
})
export class InsightsPage {}
