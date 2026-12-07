import { Directive, ElementRef, inject, output } from '@angular/core';

/** Floating parts that belong to whatever opened them although they sit elsewhere in the page: the select menus'
 *  lists (static/js/select_menu.js puts them at the end of <body>). A click or Esc there is not "outside". */
const FLOATING = '.select-menu-panel';

/** (clickOutside) fires on a click outside the element, and (escape) on the Esc key: closes menus and popovers.
 *  A select menu inside the element keeps it open while an item is chosen. */
@Directive({
  selector: '[clickOutside]',
  host: {
    '(document:click)': 'onClick($event)',
    '(document:keydown.escape)': 'onEscape($event)',
  },
})
export class ClickOutside {
  private el = inject(ElementRef<HTMLElement>);
  readonly clickOutside = output<void>();
  readonly escape = output<void>();

  onClick(event: MouseEvent) {
    // the path as it was when clicked: an item that removed itself (a chosen option) still counts where it was
    const path = event.composedPath();
    if (path.includes(this.el.nativeElement) || path.some(n => n instanceof Element && n.matches(FLOATING))) return;
    this.clickOutside.emit();
  }

  onEscape(event: Event) {
    if (event.target instanceof Element && event.target.closest(FLOATING)) return;   // Esc closes that menu only
    this.escape.emit();
  }
}
