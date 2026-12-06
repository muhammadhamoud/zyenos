import { Pipe, PipeTransform } from '@angular/core';

/** "3 hours ago", like Django's timesince filter. */
@Pipe({ name: 'timeAgo' })
export class TimeAgoPipe implements PipeTransform {
  transform(value: string | Date | null | undefined): string {
    if (!value) return '';
    const s = Math.max(0, (Date.now() - new Date(value).getTime()) / 1000);
    const steps: [number, string][] = [[31536000, 'year'], [2592000, 'month'], [604800, 'week'], [86400, 'day'], [3600, 'hour'], [60, 'minute']];
    for (const [size, unit] of steps) {
      const n = Math.floor(s / size);
      if (n >= 1) return `${n} ${unit}${n === 1 ? '' : 's'} ago`;
    }
    return 'just now';
  }
}
