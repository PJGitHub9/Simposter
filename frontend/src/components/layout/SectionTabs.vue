<script setup lang="ts">
// The bar above a page: tabs for Designs and System; for a library page also the
// library switcher, the MediUX import link and the Library tools menu. Every page
// keeps its own route, so old links still open.
import type { RouteLocationRaw } from 'vue-router'
import MoreMenu from '@/components/common/MoreMenu.vue'

export interface SectionTab { key: string; label: string; to: RouteLocationRaw; active: boolean; hint?: string }
export interface SectionBar {
  title: string
  tabs: SectionTab[]
  subTabs?: SectionTab[]
  libraries?: SectionTab[]
  action?: { label: string; to: RouteLocationRaw; active: boolean }
  tools?: SectionTab[]
}
defineProps<SectionBar>()
</script>

<template>
  <div class="section-bar">
    <div v-if="libraries?.length || action || tools?.length" class="bar-top">
      <nav v-if="(libraries?.length || 0) > 1" class="libs" aria-label="Library">
        <router-link v-for="l in libraries" :key="l.key" :to="l.to" :class="['lib', { active: l.active }]" :aria-current="l.active ? 'true' : undefined">{{ l.label }}</router-link>
      </nav>
      <div class="bar-actions">
        <router-link v-if="action" :to="action.to" :class="['bar-btn', { active: action.active }]" :aria-current="action.active ? 'page' : undefined">{{ action.label }}</router-link>
        <MoreMenu v-if="tools?.length" label="Library tools">
          <router-link v-for="t in tools" :key="t.key" :to="t.to" class="more-item" :class="{ on: t.active }" role="menuitem">
            {{ t.label }}<small v-if="t.hint">{{ t.hint }}</small>
          </router-link>
        </MoreMenu>
      </div>
    </div>
    <nav class="tabs" :aria-label="title">
      <router-link v-for="t in tabs" :key="t.key" :to="t.to" :class="['tab', { active: t.active }]" :aria-current="t.active ? 'page' : undefined">{{ t.label }}</router-link>
    </nav>
    <nav v-if="subTabs?.length" class="libs" aria-label="Kind of art">
      <router-link v-for="t in subTabs" :key="t.key" :to="t.to" :class="['lib', { active: t.active }]" :aria-current="t.active ? 'page' : undefined">{{ t.label }}</router-link>
    </nav>
  </div>
</template>

<style scoped>
.section-bar { display: flex; flex-direction: column; gap: var(--space-3); padding: 0 0 var(--space-4); }
.bar-top { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); }
.bar-actions { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); margin-left: auto; }
.libs { display: flex; gap: var(--space-2); max-width: 100%; overflow-x: auto; }
.lib, .bar-btn { padding: 6px 12px; border: 1px solid var(--border); border-radius: 999px; font-size: var(--fs-small); color: var(--text-secondary); text-decoration: none; white-space: nowrap; }
.bar-btn { border-radius: var(--radius-sm); }
.lib:hover, .bar-btn:hover, .tab:hover { color: var(--text-primary); }
.lib.active, .bar-btn.active { color: var(--text-primary); font-weight: 600; border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, transparent); }
.tabs { display: flex; gap: var(--space-4); overflow-x: auto; border-bottom: 1px solid var(--border); }
.tab { padding: 8px 2px 10px; margin-bottom: -1px; border-bottom: 2px solid transparent; font-size: var(--fs-body); font-weight: 500; color: var(--text-secondary); text-decoration: none; white-space: nowrap; }
.tab.active { color: var(--text-primary); border-bottom-color: var(--accent); }
.lib:focus-visible, .tab:focus-visible, .bar-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.more-item { text-decoration: none; }
.more-item.on { font-weight: 600; }
@media (max-width: 640px) { .bar-actions { margin-left: 0; } }
</style>
