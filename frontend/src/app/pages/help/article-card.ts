import { Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import { ArticleCard } from './help.models';

/** One article card (templates/helpcenter/_card.html). */
@Component({
  selector: 'app-help-card',
  imports: [RouterLink],
  host: { class: 'contents' },
  template: `
    @let a = article();
    <a [routerLink]="['/help/articles', a.slug]" class="help-card lift-card">
      @if (a.thumb) { <span class="help-card-thumb"><img [src]="a.thumb" alt="" loading="lazy"><i class="fas fa-play"></i></span> }
      <span class="help-card-body">
        <span class="help-card-kind help-ink" [class]="'help-c-' + a.color"><i class="fas" [class]="a.icon"></i> {{ a.kind_label }}@if (a.duration) { · {{ a.duration }}}@if (!a.is_published) { · <b class="text-amber-600">Draft</b>}</span>
        <strong class="help-card-title">{{ a.title }}</strong>
        <span class="help-card-teaser">{{ a.teaser }}</span>
        @if (a.category) { <span class="help-card-cat">{{ a.category.name }}</span> }
      </span>
    </a>`,
})
export class HelpCard {
  readonly article = input.required<ArticleCard>();
}
