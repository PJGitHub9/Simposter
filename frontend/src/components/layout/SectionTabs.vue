<script setup lang="ts">
// The bar above a page: tabs for Designs, Overlays and System; for a library page
// the library switcher, that library's pages and the rarer ones under More (which
// takes the name of the open one).
// Every page keeps its own route, so old links still open.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { motionOn } from '@/directives/flash'
import MoreMenu from '@/components/common/MoreMenu.vue'

export interface SectionTab { key: string; label: string; to: RouteLocationRaw; active: boolean }
export interface SectionBar {
  title: string
  tabs: SectionTab[]
  moreTabs?: SectionTab[]
  subTabs?: SectionTab[]
  libraries?: SectionTab[]
}
const props = defineProps<SectionBar>()
const openMore = computed(() => props.moreTabs?.find(t => t.active))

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
// The line under the open tab slides over from the tab you left.
let was: { left: number; width: number } | null = null
function glide() {
  const on = root.value?.querySelector<HTMLElement>('.tabs .tab.active')
  const from = was
  was = on ? { left: on.offsetLeft, width: on.offsetWidth } : null
  if (!on || !from || !was || from.left === was.left || !motionOn()) return
  on.animate([{ transform: `translateX(${from.left - was.left}px) scaleX(${from.width / was.width})` }, { transform: 'none' }],
    { duration: 260, easing: 'cubic-bezier(0.2, 0.8, 0.2, 1)', pseudoElement: '::after' })
}
let sizes: ResizeObserver | null = null
onMounted(() => {
  void showActive().then(() => { fade(); glide() })
  sizes = new ResizeObserver(fade)
  if (root.value) sizes.observe(root.value)
})
onBeforeUnmount(() => sizes?.disconnect())
watch(() => [props.tabs, props.subTabs, props.libraries].map(l => l?.find(t => t.active)?.key).join(), () => showActive().then(() => { fade(); glide() }))
</script>

<template>
  <div ref="root" class="section-bar" @scroll.capture.passive="fade">
    <nav v-if="(libraries?.length || 0) > 1" class="libs" aria-label="Library">
      <router-link v-for="l in libraries" :key="l.key" :to="l.to" :class="['lib', { active: l.active }]" :aria-current="l.active ? 'true' : undefined">{{ l.label }}</router-link>
    </nav>
    <div class="tab-row">
    <nav class="tabs" :aria-label="title">
      <router-link v-for="t in tabs" :key="t.key" :to="t.to" :class="['tab', { active: t.active }]" :aria-current="t.active ? 'page' : undefined">{{ t.label }}</router-link>
    </nav>
    <MoreMenu v-if="moreTabs?.length" class="more-tabs" :class="{ on: openMore }" :label="openMore?.label || 'More'" :active="!!openMore">
      <router-link v-for="t in moreTabs" :key="t.key" :to="t.to" class="more-item" role="menuitem" :aria-current="t.active ? 'page' : undefined">{{ t.label }}</router-link>
    </MoreMenu>
    </div>
    <nav v-if="subTabs?.length" class="libs" :aria-label="`${tabs.find(t => t.active)?.label || openMore?.label || title} pages`">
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
.tab-row { display: flex; align-items: stretch; gap: var(--space-4); box-shadow: inset 0 -1px 0 var(--border); }
.tabs { position: relative; display: flex; gap: var(--space-4); min-width: 0; overflow-x: auto; scrollbar-width: none; }
.more-tabs { flex: none; }
.more-tabs :deep(.more-btn) { height: 100%; padding: 8px 2px 10px; border: 0; border-bottom: 2px solid transparent; border-radius: 0; background: none; font-size: var(--fs-body); font-weight: 500; }
.more-tabs :deep(.more-btn.active) { font-weight: 500; border-bottom-color: var(--accent); }
.more-tabs :deep(.more-item) { text-decoration: none; }
@media (pointer: coarse) { .lib { padding: 10px 14px; } .tab, .more-tabs :deep(.more-btn) { min-height: 44px; } .more-tabs :deep(.more-item) { min-height: 44px; justify-content: center; } }
.tab { position: relative; padding: 8px 2px 12px; font-size: var(--fs-body); font-weight: 500; color: var(--text-secondary); text-decoration: none; white-space: nowrap; }
.tab.active { color: var(--text-primary); }
.tab.active::after { content: ''; position: absolute; left: 0; right: 0; bottom: 0; height: 2px; border-radius: 2px; background: var(--accent); transform-origin: left; }
.lib:focus-visible, .tab:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
/* The last tab fades out while there are more to the right. */
nav.more-right { -webkit-mask-image: linear-gradient(90deg, #000 calc(100% - 44px), transparent); mask-image: linear-gradient(90deg, #000 calc(100% - 44px), transparent); }
@media (prefers-reduced-motion: no-preference) {
  :root[data-motion='on'] .tab, :root[data-motion='on'] .lib { transition: color 0.18s ease, border-color 0.25s ease, background-color 0.25s ease; }
}
</style>
