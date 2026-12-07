import { Component, effect, inject, input, signal, untracked } from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { PageHeading } from '../../core/page-heading';
import { SessionStore } from '../../core/session.store';
import { GoLink } from '../../shared/go-link';
import { MappingFormApi, MappingTree, TreeNode } from './mappings.api';

/** One property's hierarchy of a mapping type at a glance (templates/settings/mappings/domain_hierarchy_tree.html):
 *  groups, categories and standard codes as cards, the source codes as chips, each with how many codes sit under it.
 *  An Owner or Admin opens an item to edit it. */
@Component({
  selector: 'app-mapping-tree',
  imports: [RouterLink, GoLink, NgTemplateOutlet],
  template: `
    @let d = data();
    <div class="space-y-4">
      <div class="card flex flex-wrap items-center gap-3 p-4">
        @if (d && d.properties.length > 1) {
          <label class="text-sm font-medium" for="tree-property">Property</label>
          <select id="tree-property" class="field w-72" (change)="pick($any($event.target).value)">
            @for (p of d.properties; track p.id) { <option [value]="p.id" [selected]="p.id === d.property">{{ p.name }}{{ p.resort ? ' · ' + p.resort : '' }}</option> }
          </select>
        } @else if (d) { <span class="text-sm font-medium">{{ d.properties[0]?.name }}</span> }
        @if (d) {
          <span class="text-xs text-slate-500">{{ d.levels.join(' › ') }}</span>
          <span class="ml-auto flex gap-2">
            <a routerLink="/mappings" class="btn btn-ghost btn-sm"><i class="fas fa-arrow-left text-xs"></i> Mappings</a>
            @if (d.list) { <a [routerLink]="d.list" class="btn btn-secondary btn-sm"><i class="fas fa-list text-xs"></i> Codes</a> }
          </span>
        }
      </div>

      <section class="card p-4">
        @if (!d) { <div class="tree-empty">Loading hierarchy…</div> }
        @else if (!d.property) { <div class="tree-empty">Select a property to view the hierarchy.</div> }
        @else if (!d.tree.length) { <div class="tree-empty">No hierarchy found for this property.</div> }
        @else {
          <p class="mb-4 text-sm text-slate-500 dark:text-slate-400">{{ d.can_manage ? 'You can open items to manage them.' : 'Read-only view. You can browse the hierarchy but cannot manage it.' }}</p>
          <!-- Flipped twice (tree-scroll / tree-unflip) so the horizontal scroll bar sits above the tree. -->
          <div class="tree-scroll overflow-x-auto pb-2">
            <div class="tree-unflip flex min-w-max items-start gap-5">
              @for (g of d.tree; track g.id) { <ng-container [ngTemplateOutlet]="node" [ngTemplateOutletContext]="{ $implicit: g, depth: 0 }" /> }
            </div>
          </div>
        }
      </section>
    </div>

    <ng-template #node let-n let-depth="depth">
      @if (depth >= leaf()) {
        @if (n.edit) { <a [appGo]="n.edit" class="btn btn-secondary btn-sm"><span class="font-medium">{{ n.code }}</span>@if (n.count) { <span class="tree-badge">{{ n.count }}</span> }</a> }
        @else { <span class="tree-chip"><span class="font-medium">{{ n.code }}</span>@if (n.count) { <span class="tree-badge">{{ n.count }}</span> }</span> }
      } @else {
        <div class="flex flex-col items-center" [class.min-w-[18rem]]="depth === 0">
          @if (depth > 0) { <div class="mb-3 h-4 w-px bg-slate-300 dark:bg-slate-700"></div> }
          <div class="tree-card" [class]="'tree-d' + depth">
            <span class="tree-badge absolute right-3 top-3">{{ n.count || 0 }}</span>
            @if (n.edit) { <a [appGo]="n.edit" class="block pr-8 font-semibold hover:text-blue-600 dark:hover:text-blue-400">{{ n.name }}</a> }
            @else { <div class="block pr-8 font-semibold">{{ n.name }}</div> }
            <div class="mt-1 text-xs text-slate-600 dark:text-slate-300">{{ n.code || '—' }}</div>
            @if (depth + 1 >= leaf()) {
              @if (n.children?.length) {
                <div class="mt-3 flex flex-wrap justify-center gap-2">
                  @for (c of n.children; track c.id) { <ng-container [ngTemplateOutlet]="node" [ngTemplateOutletContext]="{ $implicit: c, depth: depth + 1 }" /> }
                </div>
              } @else if (hasLeaves()) { <div class="mt-2 text-[11px] text-slate-400">No codes</div> }
            }
          </div>
          @if (depth + 1 < leaf() && n.children?.length) {
            <div class="mt-4 flex justify-center gap-4" [class.flex-col]="depth > 0" [class.items-center]="depth > 0" [class.flex-wrap]="depth === 0">
              @for (c of n.children; track c.id) { <ng-container [ngTemplateOutlet]="node" [ngTemplateOutletContext]="{ $implicit: c, depth: depth + 1 }" /> }
            </div>
          }
        </div>
      }
    </ng-template>`,
  styles: [`.tree-scroll, .tree-unflip { transform: rotateX(180deg); }
            .tree-empty { border: 1px dashed rgb(203 213 225); border-radius: .75rem; padding: 2rem 1rem; font-size: .875rem; color: rgb(100 116 139); }
            .tree-card { position: relative; border-radius: .75rem; border: 1px solid rgb(226 232 240); background: white; padding: .75rem 1rem; text-align: center; font-size: .875rem; width: 14rem; }
            .tree-d0 { width: 18rem; background: rgb(248 250 252); border-color: rgb(203 213 225); font-size: 1rem; }
            .tree-d1 { width: 16rem; background: rgb(239 246 255); border-color: rgb(191 219 254); }
            :host-context(.dark) .tree-card { background: rgb(15 23 42); border-color: rgb(51 65 85); }
            :host-context(.dark) .tree-d0 { background: rgb(30 41 59 / .8); }
            :host-context(.dark) .tree-d1 { background: rgb(59 130 246 / .1); border-color: rgb(30 58 138 / .5); }
            .tree-badge { display: inline-flex; min-width: 2rem; justify-content: center; border-radius: 9999px; border: 1px solid rgb(226 232 240); background: rgb(241 245 249); padding: .1rem .5rem; font-size: 11px; font-weight: 600; color: rgb(51 65 85); }
            :host-context(.dark) .tree-badge { background: rgb(30 41 59); border-color: rgb(51 65 85); color: rgb(226 232 240); }
            .tree-chip { display: inline-flex; align-items: center; gap: .5rem; border-radius: 9999px; border: 1px solid rgb(226 232 240); background: rgb(248 250 252); padding: .25rem .6rem; font-size: 11px; }
            :host-context(.dark) .tree-chip { background: rgb(30 41 59); border-color: rgb(51 65 85); }`],
})
export class MappingTreePage {
  private api = inject(MappingFormApi);
  private router = inject(Router);
  private heading = inject(PageHeading);
  private session = inject(SessionStore);
  readonly domain = input<string>('');
  readonly property = input<string>();
  readonly data = signal<MappingTree | null>(null);
  /** The depth drawn as chips: the source codes, or the standard codes when the type has none. */
  readonly leaf = signal(3);
  readonly hasLeaves = signal(true);

  constructor() {
    effect(() => {
      this.session.scopeVersion();
      const domain = this.domain(), property = this.property() ?? '';
      untracked(() => this.api.tree(domain, property).subscribe(d => {
        const sourceLevel = d.levels.includes('Source code') || d.levels.includes('Rate code');
        this.leaf.set(sourceLevel ? d.levels.length - 1 : d.levels.length);
        this.hasLeaves.set(sourceLevel);
        this.data.set(d);
        this.heading.set(`${d.domain.label} hierarchy`, 'View the full hierarchy in one glance.');
      }));
    });
  }

  pick(id: string) { this.router.navigate([], { queryParams: { property: id } }); }
}
