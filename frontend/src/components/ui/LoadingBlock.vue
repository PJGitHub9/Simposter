<script setup lang="ts">
// Grey shapes in the size of what is coming, instead of a line of text or an
// empty page. Fades in after a moment, so a quick answer never flickers. The
// shimmer runs only with UI animations on.
withDefaults(defineProps<{
  /** What is loading, read out by screen readers: "Loading movies". */
  label: string
  kind?: 'posters' | 'wide' | 'hero' | 'rows'
  count?: number
}>(), { kind: 'rows', count: undefined })
const COUNT = { posters: 18, wide: 12, hero: 1, rows: 4 }
</script>

<template>
  <div class="lb" :class="kind" role="status">
    <span class="lb-label">{{ label }}…</span>
    <div v-for="n in count ?? COUNT[kind]" :key="n" class="lb-item" aria-hidden="true">
      <span class="lb-pic"></span>
      <span class="lb-text"><i></i><i></i></span>
    </div>
  </div>
</template>

<style scoped>
.lb { --lb-shape: color-mix(in srgb, var(--text-secondary) 13%, transparent); width: 100%; animation: lb-in 0.2s ease 0.15s both; }
.lb-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.lb-pic, .lb-text i { display: block; border-radius: var(--radius-sm); background: var(--lb-shape); }
.lb-text { display: flex; flex-direction: column; gap: 6px; }
.lb-text i { height: 10px; width: 75%; }
.lb-text i + i { width: 40%; }
.lb.posters, .lb.wide { display: grid; grid-template-columns: repeat(auto-fill, minmax(var(--tile, 160px), 1fr)); gap: 16px; }
.lb.wide { grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); }
.lb.posters .lb-item, .lb.wide .lb-item { display: flex; flex-direction: column; gap: 10px; }
.lb.posters .lb-pic { aspect-ratio: 2 / 3; }
.lb.wide .lb-pic { aspect-ratio: 16 / 9; }
/* Home's big slide: one wide block. */
.lb.hero .lb-pic { height: clamp(180px, 26vw, 360px); }
.lb.hero .lb-text { display: none; }
.lb.rows { display: flex; flex-direction: column; gap: var(--space-2); }
.lb.rows .lb-item { display: flex; align-items: center; gap: var(--space-3); padding: var(--space-3); border: 1px solid var(--border); border-radius: var(--radius-md); }
.lb.rows .lb-pic { flex: none; width: 36px; height: 36px; }
.lb.rows .lb-text { flex: 1; max-width: 420px; }
:root[data-motion='on'] .lb-item { animation: lb-pulse 1.4s ease-in-out infinite alternate; }
:root[data-motion='on'] .lb-item:nth-child(3n) { animation-delay: 0.2s; }
:root[data-motion='on'] .lb-item:nth-child(3n + 1) { animation-delay: 0.4s; }
@keyframes lb-in { from { opacity: 0; } }
@keyframes lb-pulse { from { opacity: 1; } to { opacity: 0.45; } }
@media (prefers-reduced-motion: reduce) { :root[data-motion='on'] .lb-item { animation: none; } }
@media (max-width: 640px) {
  .lb.posters { grid-template-columns: repeat(auto-fill, minmax(100px, 1fr)); gap: 10px; }
  .lb.wide { grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
}
</style>
