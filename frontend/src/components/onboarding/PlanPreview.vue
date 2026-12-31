<script setup lang="ts">
// One title, as it is now and with the chosen plan. Nothing is sent.
import { ref, watch } from 'vue'
import { posterUrl, renderPreview, type PlanState, type Preview, type SetupTitle } from './planModel'
import type { SetupState } from './setupState'

const props = defineProps<{ s: SetupState; st: PlanState; title: SetupTitle }>()
const emit = defineEmits<{ (e: 'ready', p: Preview | null): void; (e: 'failed'): void }>()
const preview = ref<Preview | null>(null)
const busy = ref(false)
const error = ref('')
const noNow = ref(false)

let run = 0
let drawnFor = ''
const load = async () => {
  const mine = ++run
  busy.value = true
  error.value = ''
  // The last picture stays, dimmed, while the next is drawn: no flicker.
  if (drawnFor !== props.title.key) { preview.value = null; noNow.value = false }
  drawnFor = props.title.key
  emit('ready', null)
  try {
    const p = await renderPreview(props.s, props.st, props.title)
    if (mine !== run) return
    preview.value = p
    emit('ready', p)
  } catch (e) {
    if (mine !== run) return
    preview.value = null
    error.value = e instanceof Error ? e.message : 'Preview failed'
    emit('failed')
  }
  busy.value = false
}
// One text, not a list: a list counts as new each time the scan refreshes the titles, and drew it again.
watch(() => [props.title.key, props.st.plan, props.st.presetId, props.st.overlayIds.join()].join('|'), load, { immediate: true })
</script>

<template>
  <figure class="pp">
    <div class="pp-pair">
      <div class="pp-box">
        <img v-if="!noNow" :src="posterUrl(title)" :alt="`${title.title}, poster now`" @error="noNow = true" />
        <span v-else class="pp-empty">No poster</span>
        <span class="pp-tag">Now</span>
      </div>
      <div class="pp-box">
        <img v-if="preview?.image" :class="{ old: busy }" :src="preview.image" :alt="`${title.title} with this plan`" />
        <span v-else class="pp-empty" role="status">{{ busy ? 'Drawing…' : 'No preview' }}</span>
        <span class="pp-tag">{{ busy && preview?.image ? 'Drawing…' : 'With this plan' }}</span>
      </div>
    </div>
    <figcaption>
      <strong>{{ title.title }}</strong><span v-if="title.year"> ({{ title.year }})</span>
      <span v-if="preview" class="pp-note">{{ preview.note }}</span>
      <span v-if="error" class="pp-note pp-bad" role="alert">{{ error }}</span>
    </figcaption>
  </figure>
</template>

<style scoped>
.pp { margin: 0; display: flex; flex-direction: column; gap: var(--space-2); min-width: 0; }
.pp-pair { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-2); }
.pp-box { position: relative; aspect-ratio: 2 / 3; border-radius: var(--radius-md); border: 1px solid var(--border); background: var(--surface-soft); display: flex; align-items: center; justify-content: center; overflow: hidden; }
.pp-box img { width: 100%; height: 100%; object-fit: cover; }
.pp-box img.old { opacity: 0.45; }
.pp-empty { font-size: var(--fs-small); color: var(--text-secondary); padding: var(--space-2); text-align: center; }
.pp-tag { position: absolute; left: 6px; bottom: 6px; font-size: var(--fs-caption); background: rgba(0, 0, 0, 0.7); color: #fff; border-radius: 4px; padding: 1px 6px; }
figcaption { font-size: var(--fs-small); color: var(--text-primary); }
.pp-note { display: block; color: var(--text-secondary); margin-top: 2px; }
.pp-bad { color: var(--danger); }
</style>
