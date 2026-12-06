import { Directive, ElementRef, inject, output } from '@angular/core';

/** (clickOutside) fires on a click outside the element, and (escape) on the Esc key: closes menus and popovers. */
@Directive({
  selector: '[clickOutside]',
  host: {
    '(document:click)': 'onClick($event)',
    '(document:keydown.escape)': 'escape.emit()',
  },
})
export class ClickOutside {
  private el = inject(ElementRef<HTMLElement>);
  readonly clickOutside = output<void>();
  readonly escape = output<void>();

  onClick(event: MouseEvent) {
    if (!this.el.nativeElement.contains(event.target as Node)) this.clickOutside.emit();
  }
}
