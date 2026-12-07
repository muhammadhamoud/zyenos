import { Component, ElementRef, afterNextRender, effect, input, output, untracked, viewChild } from '@angular/core';
import {
  BarController, BarElement, CategoryScale, Chart, ChartConfiguration, Filler, LineController, LineElement, LinearScale,
  PointElement, Tooltip,
} from 'chart.js';

/** Only the parts of Chart.js the app's charts use, so the rest stays out of the bundle. A page that needs another
 *  chart type registers its controller next to these. */
Chart.register(BarController, BarElement, LineController, LineElement, PointElement, CategoryScale, LinearScale, Tooltip, Filler);

/** A Chart.js chart on a canvas: give it a config (a signal or a computed), it draws and redraws when the config
 *  changes, resizes with its box and is destroyed with the component. Imported only by lazy-loaded pages, so
 *  Chart.js loads with the first page that shows a chart, not with the app.
 *
 *  Data and options are swapped in place (no re-creation), so Chart.js animates from the old values to the new.
 *  Plugins are read once, at creation: give each one its settings through options.plugins.<id> instead. */
@Component({
  selector: 'app-chart',
  template: `<canvas #canvas [attr.aria-label]="label()" role="img"></canvas>`,
  host: { class: 'app-chart', '[style.height.px]': 'height()' },
  styles: `:host { display: block; position: relative; width: 100%; } canvas { display: block; }`,
})
export class AppChart {
  readonly config = input.required<ChartConfiguration>();
  readonly height = input(300);
  readonly label = input('');
  /** The index of the clicked category (month, day…), when the click hits one. */
  readonly pick = output<number>();
  /** The index under the mouse, its x in pixels and the chart's width; null when the mouse leaves the chart. */
  readonly hover = output<{ index: number; x: number; width: number } | null>();
  private canvas = viewChild.required<ElementRef<HTMLCanvasElement>>('canvas');
  private chart?: Chart;

  constructor() {
    afterNextRender(() => this.draw(untracked(this.config)));
    effect(() => {
      const cfg = this.config();
      if (this.chart) untracked(() => this.draw(cfg));
    });
    effect(onCleanup => onCleanup(() => this.chart?.destroy()));
  }

  private draw(cfg: ChartConfiguration) {
    const options = {
      ...cfg.options, responsive: true, maintainAspectRatio: false,
      onClick: (_e: unknown, _els: unknown, chart: Chart) => {
        const i = this.indexAt(chart, _e);
        if (i !== null) this.pick.emit(i);
      },
      onHover: (e: { x: number | null }, _els: unknown, chart: Chart) => {
        const i = this.indexAt(chart, e);
        this.hover.emit(i === null ? null : { index: i, x: chart.scales['x'].getPixelForValue(i), width: chart.width });
      },
    } as ChartConfiguration['options'];
    if (!this.chart) {
      this.chart = new Chart(this.canvas().nativeElement, { ...cfg, options });
      this.canvas().nativeElement.addEventListener('mouseleave', () => this.hover.emit(null));
      return;
    }
    if ((this.chart.config as ChartConfiguration).type !== cfg.type) {
      this.chart.destroy();
      this.chart = new Chart(this.canvas().nativeElement, { ...cfg, options });
      return;
    }
    this.chart.data = cfg.data;
    this.chart.options = options!;
    this.chart.update();
  }

  /** The category under a mouse event: the column it falls in, anywhere between the axes. */
  private indexAt(chart: Chart, e: unknown): number | null {
    const x = (e as { x: number | null }).x, area = chart.chartArea, n = chart.data.labels?.length ?? 0;
    if (x === null || x === undefined || !area || !n || x < area.left || x > area.right) return null;
    const i = chart.scales['x'].getValueForPixel(x);
    return i === undefined ? null : Math.min(n - 1, Math.max(0, Math.round(i)));
  }
}

/** A colour token of the current look (static/css/theme.css), e.g. cssVar('--accent-600'). */
export function cssVar(name: string, fallback = '#888'): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}
