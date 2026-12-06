import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { HelpApi } from './help.api';
import { HelpArticle } from './help.models';
import { HelpTabs } from './help-tabs';

/** One article (templates/helpcenter/article.html): video, presentation or PDF, the Markdown body, file, feedback. */
@Component({
  selector: 'app-help-article',
  imports: [DatePipe, RouterLink, HelpTabs],
  templateUrl: './help-article.html',
})
export class HelpArticlePage {
  private api = inject(HelpApi);
  private heading = inject(PageHeading);
  private sanitizer = inject(DomSanitizer);
  readonly slug = input.required<string>();
  readonly a = signal<HelpArticle | null>(null);
  readonly missing = signal(false);
  readonly thanks = signal('');
  readonly video = signal<SafeResourceUrl | null>(null);
  readonly slides = signal<SafeResourceUrl | null>(null);
  readonly pdf = signal<SafeResourceUrl | null>(null);

  constructor() {
    effect(() => {
      const slug = this.slug();
      untracked(() => this.api.article(slug).subscribe({
        next: a => {
          // Embed URLs come from the server, already limited to YouTube (no-cookie) and known presentation hosts.
          this.video.set(a.video_url ? this.sanitizer.bypassSecurityTrustResourceUrl(a.video_url) : null);
          this.slides.set(a.slides_url ? this.sanitizer.bypassSecurityTrustResourceUrl(a.slides_url) : null);
          this.pdf.set(a.show_pdf_inline && a.file ? this.sanitizer.bypassSecurityTrustResourceUrl(a.file.url) : null);
          this.a.set(a); this.missing.set(false); this.thanks.set('');
          this.heading.set(a.title, a.summary);
        },
        error: (e: HttpErrorResponse) => this.missing.set(e.status === 404),
      }));
    });
  }

  fileIcon(name: string): string {
    const n = name.toLowerCase();
    return n.endsWith('.pdf') ? 'fa-file-pdf' : n.includes('.ppt') ? 'fa-file-powerpoint' : n.includes('.xls') ? 'fa-file-excel' : n.includes('.doc') ? 'fa-file-word' : 'fa-file';
  }

  vote(helpful: boolean) {
    const a = this.a(); if (!a) return;
    this.api.feedback(a.slug, helpful).subscribe(r => {
      let votes = a.votes;
      if (votes) {   // the counts content managers see: move this user's vote
        votes = { ...votes };
        if (a.my_feedback === true) votes.yes--; else if (a.my_feedback === false) votes.no--;
        if (r.my_feedback) votes.yes++; else votes.no++;
      }
      this.a.set({ ...a, my_feedback: r.my_feedback, votes });
      this.thanks.set('Thanks for the feedback.' + (helpful ? '' : ' Need more help? Open a ticket and we will answer.'));
    });
  }

  /** Same-page anchor links in the table of contents (the base href would send them to /app/#id). */
  scrollTo(e: Event, id: string) { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' }); }
}
