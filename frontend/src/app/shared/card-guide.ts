import { Component, input } from '@angular/core';

export interface CardGuideText { what: string; how: string; todo: string; }

let next = 0;

/** The (?) quick guide in a card's top-right corner (styles: .card-guide in static/css/design.css; the Django page
 *  uses settings/mappings/partials/card_guide.html). Opens under the pointer, or when tapped / tabbed to. Put it
 *  in a card with `position: relative`, outside the card's link. */
@Component({
  selector: 'app-card-guide',
  template: `
    @if (guide(); as g) {
      <span class="card-guide">
        <button type="button" class="card-guide-btn" [attr.aria-label]="'Quick guide: ' + title()" [attr.aria-describedby]="id">
          <i class="fas fa-question-circle" aria-hidden="true"></i>
        </button>
        <span class="card-guide-pop" role="tooltip" [id]="id">
          <span class="card-guide-title block">Quick guide · {{ title() }}</span>
          <dl>
            <dt>What it does</dt><dd>{{ g.what }}</dd>
            <dt>How it is used</dt><dd>{{ g.how }}</dd>
            <dt>What you need to do</dt><dd>{{ g.todo }}</dd>
          </dl>
        </span>
      </span>
    }`,
})
export class CardGuide {
  readonly guide = input<CardGuideText | null | undefined>();
  readonly title = input('');
  readonly id = `card-guide-${++next}`;
}
