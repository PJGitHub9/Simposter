<script setup lang="ts">
// Tab strip shown above a library's Artwork pages (Logos, Backdrops, Square Art,
// Thumb Art) and Tools pages (Overlay Refresh, Media Mirror, Local Assets,
// Backup / Restore). The sidebar has one entry for each group; these tabs switch
// between the pages inside it. Each page keeps its own route, so old links work.
import type { RouteLocationRaw } from 'vue-router'

export interface SectionTab {
  key: string
  label: string
  to: RouteLocationRaw
  active: boolean
  /** Start a new group: a small gap before this tab. */
  groupStart?: boolean
}

defineProps<{ title: string; tabs: SectionTab[] }>()
</script>

<template>
  <nav class="section-tabs" :aria-label="title">
    <span class="section-title">{{ title }}</span>
    <div class="tab-row">
      <router-link
        v-for="t in tabs"
        :key="t.key"
        :to="t.to"
        :class="['section-tab', { active: t.active, 'group-start': t.groupStart }]"
        :aria-current="t.active ? 'page' : undefined"
      >
        {{ t.label }}
      </router-link>
    </div>
  </nav>
</template>

<style scoped>
.section-tabs {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  padding: 16px 24px 12px;
}
.section-title {
  font-weight: 600;
  font-size: var(--fs-body);
  color: var(--text-primary);
}
.tab-row {
  display: inline-flex;
  gap: 2px;
  padding: 3px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  max-width: 100%;
  overflow-x: auto;
}
.section-tab {
  padding: 6px 14px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  font-size: var(--fs-small);
  font-weight: 500;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.12s, color 0.12s;
}
.section-tab:hover {
  color: var(--text-primary);
}
.section-tab.active {
  background: var(--surface-soft);
  color: var(--text-primary);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.3);
}
@media (max-width: 600px) {
  .section-tabs { padding: 10px 12px 0; gap: 6px; }
  .section-title { display: none; }
  .tab-row { flex-wrap: nowrap; overflow-x: auto; width: 100%; }
}
.section-tab.group-start { margin-left: 10px; }
.section-tab.group-start::before { content: ''; position: absolute; left: -7px; top: 6px; bottom: 6px; width: 1px; background: var(--border); }
.section-tab { position: relative; }
</style>
