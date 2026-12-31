<script setup lang="ts">
// A row of pictures that slides: with the arrows, by scrolling, and by itself
// with UI animations on (never while you point at it, use it or can't see it).
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useMotion } from '@/composables/useMotion'

const props = withDefaults(defineProps<{ title: string; id: string; /** Seconds between slides. */ every?: number }>(), { every: 5 })
const { motion, moving } = useMotion()
const root = ref<HTMLElement | null>(null)
const strip = ref<HTMLElement | null>(null)
const atStart = ref(true)
const atEnd = ref(true)
let busy = false
let restUntil = 0
let timer: ReturnType<typeof setInterval> | null = null
let sizes: ResizeObserver | null = null

function measure() {
  const el = strip.value
  if (!el) return
  atStart.value = el.scrollLeft <= 4
  atEnd.value = el.scrollLeft + el.clientWidth >= el.scrollWidth - 4
}
function to(left: number) {
  strip.value?.scrollTo({ left, behavior: motion.value ? 'smooth' : 'auto' })
}
function step(direction: 1 | -1) {
  const el = strip.value
  if (!el) return
  restUntil = Date.now() + 15000
  to(el.scrollLeft + direction * Math.max(160, el.clientWidth * 0.8))
}
function tick() {
  const el = strip.value
  if (!el || !moving.value || busy || document.hidden || Date.now() < restUntil) return
  if (el.scrollWidth <= el.clientWidth + 4) return
  const box = el.getBoundingClientRect()
  if (box.bottom < 0 || box.top > window.innerHeight) return
  const items = el.children
  const one = items.length > 1 ? (items[1] as HTMLElement).offsetLeft - (items[0] as HTMLElement).offsetLeft : 200
  to(atEnd.value ? 0 : el.scrollLeft + one)
}
function rest() { restUntil = Date.now() + 15000 }
function onFocusOut(e: FocusEvent) { if (!root.value?.contains(e.relatedTarget as Node)) busy = false }

watch(moving, on => {
  if (timer) clearInterval(timer)
  timer = on ? setInterval(tick, props.every * 1000) : null
}, { immediate: true })
onMounted(() => {
  measure()
  sizes = new ResizeObserver(measure)
  if (strip.value) sizes.observe(strip.value)
})
onBeforeUnmount(() => { if (timer) clearInterval(timer); sizes?.disconnect() })
</script>

<template>
  <section ref="root" :aria-labelledby="id" @pointerenter="busy = true" @pointerleave="busy = false" @focusin="busy = true" @focusout="onFocusOut">
    <div class="head">
      <h2 :id="id">{{ title }}</h2>
      <div class="side">
        <slot name="link" />
        <span v-if="!atStart || !atEnd" class="arrows">
          <button type="button" :disabled="atStart" :aria-label="`${title}: back`" @click="step(-1)"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><polyline points="15 18 9 12 15 6" /></svg></button>
          <button type="button" :disabled="atEnd" :aria-label="`${title}: more`" @click="step(1)"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><polyline points="9 18 15 12 9 6" /></svg></button>
        </span>
      </div>
    </div>
    <ul ref="strip" class="strip" @scroll.passive="measure" @pointerdown="rest" @wheel.passive="rest"><slot /></ul>
  </section>
</template>

<style scoped>
.head { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); min-height: 32px; margin-bottom: var(--space-3); }
h2 { margin: 0; font-size: var(--fs-lead); font-weight: 600; color: var(--text-primary); }
.side { display: flex; align-items: center; gap: var(--space-3); font-size: var(--fs-small); }
.arrows { display: flex; gap: 6px; }
button { display: grid; place-items: center; width: 32px; height: 32px; padding: 0; border: 1px solid var(--border); border-radius: 50%; background: var(--surface); color: var(--text-primary); cursor: pointer; }
button:hover:not(:disabled) { border-color: var(--accent); }
button:disabled { opacity: 0.35; cursor: default; }
button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.strip { position: relative; display: flex; gap: var(--space-3); margin: -8px -4px 0; padding: 8px 4px var(--space-2); overflow-x: auto; list-style: none; scroll-padding: 0 4px; scrollbar-width: none; }
.strip::-webkit-scrollbar { display: none; }
@media (max-width: 640px) { .arrows { display: none; } }
</style>
