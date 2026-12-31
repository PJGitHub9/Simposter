<script lang="ts">
// Two at a time over the whole page: the first drawing of a design takes a
// moment, and more at once would hold up the browser's other requests.
let running = 0
const waiting: Array<() => void> = []
const turn = async () => { if (running >= 2) await new Promise<void>(r => waiting.push(r)); running++ }
const done = () => { running--; waiting.shift()?.() }
</script>

<script setup lang="ts">
// What a design looks like, on one of your titles.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'

const props = defineProps<{ templateId: string; presetId: string; name: string; /** Changes when the design does. */ stamp: string }>()
defineEmits<{ (e: 'open'): void }>()
const WIDE = ['thumbart', 'backdrop', 'titlecard']
const el = ref<HTMLElement | null>(null)
const src = ref('')
const state = ref<'wait' | 'ok' | 'none'>('wait')
let seen = false
let gone = false
let run = 0
let watcher: IntersectionObserver | null = null

const drop = () => { if (src.value) URL.revokeObjectURL(src.value) }
async function load() {
  const mine = ++run
  await turn()
  try {
    if (gone || mine !== run) return
    const res = await fetch(`${getApiBase()}/api/design-picture/${encodeURIComponent(props.templateId)}/${encodeURIComponent(props.presetId)}`)
    const blob = res.ok ? await res.blob() : null
    if (gone || mine !== run) return
    drop()
    src.value = blob ? URL.createObjectURL(blob) : ''
    state.value = blob ? 'ok' : 'none'
  } catch {
    if (mine === run) state.value = 'none'
  } finally { done() }
}
onMounted(() => {
  watcher = new IntersectionObserver(e => {
    if (!e.some(x => x.isIntersecting)) return
    watcher?.disconnect()
    seen = true
    void load()
  }, { rootMargin: '200px' })
  if (el.value) watcher.observe(el.value)
})
watch(() => props.stamp, () => { if (seen) void load() })
onBeforeUnmount(() => { gone = true; watcher?.disconnect(); drop() })
</script>

<template>
  <button ref="el" type="button" class="dp" :class="[state, { wide: WIDE.includes(templateId) }]" :aria-label="`Preview ${name}`" title="Preview" @click.stop="$emit('open')">
    <img v-if="state === 'ok'" :src="src" alt="" />
    <span v-else-if="state === 'none'">No picture</span>
  </button>
</template>

<style scoped>
.dp { flex: none; width: 60px; aspect-ratio: 2 / 3; padding: 0; overflow: hidden; border: 1px solid var(--border); border-radius: var(--radius-sm); background: color-mix(in srgb, var(--text-secondary) 13%, transparent); color: var(--text-secondary); font-size: var(--fs-caption); line-height: 1.2; cursor: pointer; }
.dp.wide { width: 107px; aspect-ratio: 16 / 9; }
.dp:hover { border-color: var(--accent); }
.dp img { display: block; width: 100%; height: 100%; object-fit: cover; }
</style>
