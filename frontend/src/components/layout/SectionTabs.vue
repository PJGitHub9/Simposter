<script setup lang="ts">
// The bar above a page: tabs for Designs, Overlays and System; for a library page
// the library switcher and every page of that library, nothing behind a menu.
// Every page keeps its own route, so old links still open.
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

export interface SectionTab { key: string; label: string; to: RouteLocationRaw; active: boolean }
export interface SectionBar {
  title: string
  tabs: SectionTab[]
  subTabs?: SectionTab[]
  libraries?: SectionTab[]
}
const props = defineProps<SectionBar>()

// On a phone the rows scroll sideways: bring the open entry into view.
const root = ref<HTMLElement | null>(null)
async function showActive() {
  await nextTick()
  root.value?.querySelectorAll<HTMLElement>('nav').forEach(nav => {
    const on = nav.querySelector<HTMLElement>('.active')
    if (on) nav.scrollLeft += on.getBoundingClientRect().left - nav.getBoundingClientRect().left - (nav.clientWidth - on.offsetWidth) / 2
  })
}
function fade() {
  root.value?.querySelectorAll<HTMLElement>('nav').forEach(nav =>
    nav.classList.toggle('more-right', nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 4))
}
let sizes: ResizeObserver | null = null
onMounted(() => {
  void showActive().then(fade)
  sizes = new ResizeObserver(fade)
  if (root.value) sizes.observe(root.value)
})
onBeforeUnmount(() => sizes?.disconnect())
watch(() => [props.tabs, props.subTabs, props.libraries].map(l => l?.find(t => t.active)?.key).join(), () => showActive().then(fade))
</script>

<template>
  <div ref="root" class="section-bar" @scroll.capture.passive="fade">
    <nav v-if="(libraries?.length || 0) > 1" class="libs" aria-label="Library">
      <router-link v-for="l in libraries" :key="l.key" :to="l.to" :class="['lib', { active: l.active }]" :aria-current="l.active ? 'true' : undefined">{{ l.label }}</router-link>
    </nav>
    <nav class="tabs" :aria-label="title">
      <router-link v-for="t in tabs" :key="t.key" :to="t.to" :class="['tab', { active: t.active }]" :aria-current="t.active ? 'page' : undefined">{{ t.label }}</router-link>
    </nav>
    <nav v-if="subTabs?.length" class="libs" :aria-label="`${tabs.find(t => t.active)?.label || title} pages`">
      <router-link v-for="t in subTabs" :key="t.key" :to="t.to" :class="['lib', { active: t.active }]" :aria-current="t.active ? 'page' : undefined">{{ t.label }}</router-link>
    </nav>
  </div>
</template>

<style scoped>
.section-bar { display: flex; flex-direction: column; gap: var(--space-3); padding: 0 0 var(--space-4); }
.libs { display: flex; gap: var(--space-2); max-width: 100%; overflow-x: auto; scrollbar-width: none; }
.lib { padding: 6px 12px; border: 1px solid var(--border); border-radius: 999px; font-size: var(--fs-small); color: var(--text-secondary); text-decoration: none; white-space: nowrap; }
.lib:hover, .tab:hover { color: var(--text-primary); }
.lib.active { color: var(--text-primary); font-weight: 600; border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, transparent); }
.tabs { display: flex; gap: var(--space-4); overflow-x: auto; scrollbar-width: none; box-shadow: inset 0 -1px 0 var(--border); }
.tab { padding: 8px 2px 10px; border-bottom: 2px solid transparent; font-size: var(--fs-body); font-weight: 500; color: var(--text-secondary); text-decoration: none; white-space: nowrap; }
.tab.active { color: var(--text-primary); border-bottom-color: var(--accent); }
.lib:focus-visible, .tab:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
/* The last tab fades out while there are more to the right. */
nav.more-right { -webkit-mask-image: linear-gradient(90deg, #000 calc(100% - 44px), transparent); mask-image: linear-gradient(90deg, #000 calc(100% - 44px), transparent); }
@media (prefers-reduced-motion: no-preference) {
  :root[data-motion='on'] .tab, :root[data-motion='on'] .lib { transition: color 0.18s ease, border-color 0.25s ease, background-color 0.25s ease; }
}
</style>
