import { Component, input } from '@angular/core';

export interface AccessItem { kind: 'organization' | 'cluster' | 'property'; name: string; }

/** A user's access as badges (templates/users/partials/access_badges.html): whole organizations, clusters, properties. */
@Component({
  selector: 'app-access-badges',
  template: `
    <div class="badge-group">
      @for (a of items(); track $index) {
        @switch (a.kind) {
          @case ('organization') { <span class="badge badge-brand" title="Organization: every property, also ones added later"><i class="fas fa-building text-[10px]"></i> {{ a.name }} · all</span> }
          @case ('cluster') { <span class="badge badge-info" title="Cluster: every property in it"><i class="fas fa-layer-group text-[10px]"></i> {{ a.name }}</span> }
          @default { <span class="badge">{{ a.name }}</span> }
        }
      } @empty {
        <span class="text-xs text-slate-400">{{ superuser() ? 'All properties' : 'No access' }}</span>
      }
    </div>`,
})
export class AccessBadges {
  readonly items = input<AccessItem[]>([]);
  readonly superuser = input(false);
}
