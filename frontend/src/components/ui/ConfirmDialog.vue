<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import UiButton from './UiButton.vue'
import { answerDialog, dialogQueue } from '../../composables/useConfirm'

const current = computed(() => dialogQueue.value[0] ?? null)
const panel = ref<HTMLElement | null>(null)
const text = ref('')
let cameFrom: HTMLElement | null = null

const facts = computed(() => {
  const impact = current.value?.options.impact
  if (!impact) return []
  const rows: { name: string; value: string }[] = []
  if (impact.titles !== undefined) rows.push({ name: 'Titles', value: impact.titles.toLocaleString() })
  if (impact.servers?.length) rows.push({ name: 'Servers', value: impact.servers.join(', ') })
  if (impact.undoable !== undefined) rows.push({ name: 'Undo', value: impact.undoable ? 'You can undo this' : "Can't be undone" })
  return rows
})

function submit() {
  if (current.value?.kind === 'prompt') {
    const value = text.value.trim()
    if (value) answerDialog(value)
  } else answerDialog('')
}

// Listens on window in the capture phase, so Escape closes this dialog and not
// the window it was opened from.
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.preventDefault()
    e.stopImmediatePropagation()
    answerDialog(null)
  } else if (e.key === 'Tab') {
    const items = [...(panel.value?.querySelectorAll<HTMLElement>('button:not(:disabled), input') ?? [])]
    const first = items[0], last = items[items.length - 1]
    if (!first || !last) return
    const active = document.activeElement as HTMLElement | null
    const outside = !active || !panel.value?.contains(active)
    if (e.shiftKey && (outside || active === first)) { e.preventDefault(); last.focus() }
    else if (!e.shiftKey && (outside || active === last)) { e.preventDefault(); first.focus() }
  }
}

watch(current, async (now, before) => {
  if (now && !before) {
    cameFrom = document.activeElement as HTMLElement | null
    window.addEventListener('keydown', onKey, true)
  }
  if (!now) {
    window.removeEventListener('keydown', onKey, true)
    await nextTick()
    if (cameFrom?.isConnected) cameFrom.focus()
    cameFrom = null
    return
  }
  text.value = now.options.value ?? ''
  await nextTick()
  const input = panel.value?.querySelector<HTMLInputElement>('input')
  if (input) { input.focus(); input.select() }
  else panel.value?.querySelector<HTMLElement>(now.options.danger ? '[data-cancel]' : '[data-confirm]')?.focus()
})

onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))
</script>

<template>
  <Teleport to="body">
    <div v-if="current" class="ui-dialog-backdrop" @mousedown.self="answerDialog(null)">
      <form ref="panel" class="ui-dialog" role="alertdialog" aria-modal="true" aria-labelledby="ui-dialog-title"
            :aria-describedby="current.options.message ? 'ui-dialog-message' : undefined" @submit.prevent="submit">
        <h2 id="ui-dialog-title">{{ current.options.title }}</h2>
        <p v-if="current.options.message" id="ui-dialog-message">{{ current.options.message }}</p>
        <label v-if="current.kind === 'prompt'" class="ui-dialog-field">
          <span>{{ current.options.label || 'Name' }}</span>
          <input v-model="text" type="text" :placeholder="current.options.placeholder" autocomplete="off" />
        </label>
        <dl v-if="facts.length">
          <div v-for="f in facts" :key="f.name"><dt>{{ f.name }}</dt><dd>{{ f.value }}</dd></div>
        </dl>
        <footer>
          <UiButton data-cancel @click="answerDialog(null)">{{ current.options.cancelLabel || 'Cancel' }}</UiButton>
          <UiButton data-confirm type="submit" :variant="current.options.danger ? 'danger' : 'primary'"
                    :disabled="current.kind === 'prompt' && !text.trim()">{{ current.options.confirmLabel || 'OK' }}</UiButton>
        </footer>
      </form>
    </div>
  </Teleport>
</template>

<style scoped>
.ui-dialog-backdrop { position: fixed; inset: 0; z-index: var(--z-dialog); display: flex; align-items: center; justify-content: center; padding: var(--space-4); background: rgba(0, 0, 0, 0.6); }
.ui-dialog { box-sizing: border-box; width: 100%; max-width: 460px; max-height: calc(100vh - 32px); overflow-y: auto; padding: var(--space-6); background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); box-shadow: 0 24px 64px rgba(0, 0, 0, 0.5); }
h2 { margin: 0; font-size: var(--fs-title); font-weight: 600; color: var(--text-primary); }
p { margin: var(--space-2) 0 0; font-size: var(--fs-body); line-height: 1.55; white-space: pre-line; overflow-wrap: anywhere; color: var(--text-secondary); }
.ui-dialog-field { display: block; margin-top: var(--space-4); font-size: var(--fs-small); color: var(--text-secondary); }
.ui-dialog-field input { box-sizing: border-box; width: 100%; min-height: 40px; margin-top: var(--space-1); padding: 0 var(--space-3); background: var(--surface-soft); border: 1px solid var(--border); border-radius: var(--radius-md); font-size: var(--fs-body); color: var(--text-primary); }
dl { margin: var(--space-4) 0 0; padding: var(--space-1) var(--space-3); background: var(--surface-soft); border-radius: var(--radius-md); font-size: var(--fs-small); }
dl div { display: flex; justify-content: space-between; gap: var(--space-4); padding: var(--space-2) 0; }
dl div + div { border-top: 1px solid var(--border); }
dt { color: var(--text-secondary); }
dd { margin: 0; text-align: right; color: var(--text-primary); }
footer { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: var(--space-2); margin-top: var(--space-6); }
</style>
