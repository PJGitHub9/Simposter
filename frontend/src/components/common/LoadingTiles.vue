<script setup lang="ts">
// Placeholder poster tiles while a library loads (v1.9.122). Shown only with
// Settings > Performance > UI animations on; otherwise the page's own
// "Loading…" line is all there is. The shimmer stops for reduced motion.
withDefaults(defineProps<{ count?: number }>(), { count: 12 })
</script>

<template>
  <div class="loading-tiles" aria-hidden="true">
    <div v-for="n in count" :key="n" class="tile">
      <div class="tile-thumb"></div>
      <div class="tile-line"></div>
      <div class="tile-line short"></div>
    </div>
  </div>
</template>

<style scoped>
.loading-tiles { display: none; }
:root[data-motion='on'] .loading-tiles {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 14px;
  margin-top: 12px;
}
.tile { display: flex; flex-direction: column; gap: 8px; }
.tile-thumb,
.tile-line {
  position: relative;
  overflow: hidden;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.05);
}
.tile-thumb { aspect-ratio: 2 / 3; }
.tile-line { height: 10px; width: 80%; }
.tile-line.short { width: 40%; }
.tile-thumb::after,
.tile-line::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.07), transparent);
  transform: translateX(-100%);
  animation: tile-shimmer 1.3s ease-in-out infinite;
}
.tile:nth-child(3n + 2) .tile-thumb::after, .tile:nth-child(3n + 2) .tile-line::after { animation-delay: 0.12s; }
.tile:nth-child(3n) .tile-thumb::after, .tile:nth-child(3n) .tile-line::after { animation-delay: 0.24s; }
:root[data-theme='light'] .tile-thumb,
:root[data-theme='light'] .tile-line { background: rgba(0, 0, 0, 0.06); }
:root[data-theme='light'] .tile-thumb::after,
:root[data-theme='light'] .tile-line::after { background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.6), transparent); }

@keyframes tile-shimmer { to { transform: translateX(100%); } }

@media (prefers-reduced-motion: reduce) {
  .tile-thumb::after, .tile-line::after { animation: none; display: none; }
}

@media (max-width: 900px) {
  :root[data-motion='on'] .loading-tiles { grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 12px; }
}
@media (max-width: 600px) {
  :root[data-motion='on'] .loading-tiles { grid-template-columns: repeat(auto-fill, minmax(100px, 1fr)); }
}
</style>
