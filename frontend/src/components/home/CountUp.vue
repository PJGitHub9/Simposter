<script setup lang="ts">
// A number that counts up once when it first shows, with UI animations on.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { motionOn } from '@/directives/flash'

const props = defineProps<{ value: number }>()
const shown = ref(props.value)
let frame = 0
function run(from: number, to: number) {
  cancelAnimationFrame(frame)
  if (!motionOn() || document.hidden) { shown.value = to; return }
  const start = performance.now()
  const step = (now: number) => {
    const t = Math.min(1, (now - start) / 800)
    shown.value = Math.round(from + (to - from) * (1 - (1 - t) ** 3))
    if (t < 1) frame = requestAnimationFrame(step)
  }
  shown.value = from
  frame = requestAnimationFrame(step)
}
onMounted(() => run(0, props.value))
watch(() => props.value, (to, from) => run(from, to))
onBeforeUnmount(() => cancelAnimationFrame(frame))
</script>

<template><span :aria-label="value.toLocaleString()">{{ shown.toLocaleString() }}</span></template>
