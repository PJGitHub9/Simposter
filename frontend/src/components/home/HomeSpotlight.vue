<script setup lang="ts">
// The big picture at the top of Home: the newest posters, one at a time. It
// moves on by itself with UI animations on, and stops while you point at it.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { useMotion } from '@/composables/useMotion'

export type Slide = { key: string; label: string; title: string; year?: number | null; note: string; poster: string; backdrop?: string | null; to: RouteLocationRaw | null }
const props = defineProps<{ slides: Slide[] }>()

const SECONDS = 7
const { moving } = useMotion()
const at = ref(0)
const held = ref(false)
const bad = ref(new Set<string>())
const slide = computed(() => props.slides[at.value] || props.slides[0]!)
const wide = computed(() => (slide.value.backdrop && !bad.value.has(slide.value.backdrop) ? slide.value.backdrop : null))
const turning = computed(() => moving.value && !held.value && props.slides.length > 1)

let timer: ReturnType<typeof setTimeout> | null = null
function arm() {
  if (timer) clearTimeout(timer)
  timer = turning.value ? setTimeout(() => {
    if (document.hidden) arm()
    else at.value = (at.value + 1) % props.slides.length
  }, SECONDS * 1000) : null
}
watch([turning, at], arm, { immediate: true })
watch(() => props.slides.length, n => { if (at.value >= n) at.value = 0 })
// The next picture is there before its turn.
watch(at, i => {
  const next = props.slides[(i + 1) % props.slides.length]
  if (next?.backdrop) new Image().src = next.backdrop
}, { immediate: true })
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })
const onFocusOut = (e: FocusEvent) => { if (!(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) held.value = false }
</script>

<template>
  <section class="spot" aria-label="Newest posters" @pointerenter="held = true" @pointerleave="held = false" @focusin="held = true" @focusout="onFocusOut">
    <Transition name="spot-bg">
      <div :key="slide.key" class="bg" aria-hidden="true">
        <img :src="wide || slide.poster" alt="" :class="{ soft: !wide }" @error="wide && (bad = new Set(bad).add(wide))" />
      </div>
    </Transition>
    <div class="shade" aria-hidden="true"></div>

    <Transition name="spot-in" mode="out-in">
      <div :key="slide.key" class="now">
        <component :is="slide.to ? 'router-link' : 'div'" :to="slide.to || undefined" class="poster" tabindex="-1" aria-hidden="true"><img :src="slide.poster" alt="" /></component>
        <div class="words">
          <p class="label">{{ slide.label }}</p>
          <h2>{{ slide.title }} <span v-if="slide.year">{{ slide.year }}</span></h2>
          <p class="note">{{ slide.note }}</p>
          <router-link v-if="slide.to" :to="slide.to" class="open">Open title</router-link>
        </div>
      </div>
    </Transition>

    <div v-if="slides.length > 1" class="picks" role="group" aria-label="Choose a poster">
      <button v-for="(s, i) in slides" :key="s.key" type="button" :class="{ on: i === at, turning: i === at && turning }" :aria-label="s.title" :aria-current="i === at ? 'true' : undefined" :title="s.title" @click="at = i">
        <img :src="s.poster" alt="" loading="lazy" />
      </button>
    </div>
  </section>
</template>

<style scoped>
/* Always light text on a dark picture, in either theme. */
.spot { position: relative; isolation: isolate; display: flex; align-items: flex-end; justify-content: space-between; gap: var(--space-5); min-height: 330px; padding: var(--space-5); border: 1px solid var(--border); border-radius: var(--radius-lg, 14px); background: #0b0d14; color: #fff; overflow: hidden; }
.bg, .shade { position: absolute; inset: 0; z-index: -2; }
.bg img { width: 100%; height: 100%; object-fit: cover; object-position: 50% 25%; }
.bg img.soft { filter: blur(28px) brightness(0.7); transform: scale(1.2); }
.shade { z-index: -1; background: linear-gradient(90deg, rgba(6, 8, 14, 0.92) 0%, rgba(6, 8, 14, 0.7) 42%, rgba(6, 8, 14, 0.25) 75%), linear-gradient(0deg, rgba(6, 8, 14, 0.75), transparent 60%); }
.now { display: flex; align-items: flex-end; gap: var(--space-5); min-width: 0; }
.poster { flex: none; width: 180px; aspect-ratio: 2 / 3; border-radius: var(--radius-md); overflow: hidden; box-shadow: 0 16px 40px rgba(0, 0, 0, 0.55); }
.poster img { display: block; width: 100%; height: 100%; object-fit: cover; }
.words { min-width: 0; padding-bottom: var(--space-2); }
.label { margin: 0 0 var(--space-1); font-size: var(--fs-small); font-weight: 600; color: #5fe3c6; }
h2 { margin: 0; font-size: clamp(1.4rem, 2.4vw, 2.3rem); font-weight: 700; line-height: 1.15; letter-spacing: -0.02em; color: #fff; overflow-wrap: anywhere; }
h2 span { font-weight: 400; color: rgba(255, 255, 255, 0.72); }
.note { margin: var(--space-2) 0 var(--space-4); font-size: var(--fs-body); color: rgba(255, 255, 255, 0.85); }
.open { display: inline-flex; align-items: center; min-height: 38px; padding: 0 18px; border-radius: var(--radius-md); background: #fff; color: #10131c; font-weight: 600; text-decoration: none; }
.open:hover { background: #e4e8f0; }
.open:focus-visible, .picks button:focus-visible { outline: 2px solid #5fe3c6; outline-offset: 3px; }
.picks { flex: none; display: flex; gap: 10px; }
.picks button { position: relative; width: 62px; aspect-ratio: 2 / 3; padding: 0; border: 0; border-radius: 6px; background: rgba(255, 255, 255, 0.12); opacity: 0.65; overflow: hidden; cursor: pointer; }
.picks button:hover { opacity: 1; }
.picks button.on { opacity: 1; box-shadow: 0 0 0 2px #5fe3c6; }
.picks img { display: block; width: 100%; height: 100%; object-fit: cover; }

@media (max-width: 1000px) {
  .spot { flex-direction: column; align-items: stretch; justify-content: flex-end; gap: var(--space-4); }
  .picks { justify-content: center; gap: 0; }
  /* Dots: a 32px target around a small mark. */
  .picks button { width: 32px; height: 32px; aspect-ratio: auto; background: none; box-shadow: none !important; }
  .picks button::before { content: ''; position: absolute; inset: 12px; border-radius: 4px; background: #fff; }
  .picks button.on::before { inset: 12px 6px; background: #5fe3c6; }
  .picks img { display: none; }
}
@media (max-width: 640px) {
  .spot { min-height: 0; padding: var(--space-4) var(--space-4) var(--space-2); }
  .now { gap: var(--space-4); min-height: 200px; }
  .poster { width: 116px; }
  .note { font-size: var(--fs-small); margin-bottom: var(--space-3); }
}

@media (prefers-reduced-motion: no-preference) {
  :root[data-motion='on'] .bg img:not(.soft) { animation: spot-drift 14s ease-out both; }
  :root[data-motion='on'] .spot-bg-enter-active, :root[data-motion='on'] .spot-bg-leave-active { transition: opacity 0.9s ease; }
  :root[data-motion='on'] .spot-bg-enter-from, :root[data-motion='on'] .spot-bg-leave-to { opacity: 0; }
  :root[data-motion='on'] .spot-in-enter-active { transition: opacity 0.45s ease, transform 0.5s cubic-bezier(0.2, 0.8, 0.2, 1); }
  :root[data-motion='on'] .spot-in-leave-active { transition: opacity 0.2s ease, transform 0.2s ease; }
  :root[data-motion='on'] .spot-in-enter-from { opacity: 0; transform: translateX(36px); }
  :root[data-motion='on'] .spot-in-leave-to { opacity: 0; transform: translateX(-24px); }
  :root[data-motion='on'] .picks button { transition: opacity 0.2s ease, transform 0.2s ease; }
  :root[data-motion='on'] .picks button:hover { transform: translateY(-4px); }
  :root[data-motion='on'] .picks button.turning::after { content: ''; position: absolute; left: 0; bottom: 0; height: 3px; width: 100%; background: #5fe3c6; transform-origin: left; animation: spot-time 7s linear; }
}
@keyframes spot-drift { from { transform: scale(1.08) translateX(1.2%); } to { transform: scale(1); } }
@keyframes spot-time { from { transform: scaleX(0); } to { transform: scaleX(1); } }
@media (max-width: 1000px) { .picks button.turning::after { display: none; } }
</style>
