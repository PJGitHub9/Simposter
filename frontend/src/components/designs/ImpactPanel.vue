<script setup lang="ts">
// "Before you save": what an overlay edit changes on the titles that already
// have it, worked out from the database (POST /api/design-impact). This window
// only asks; the page saves, and sends only on "Save and send now".
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import { dialogQueue } from '@/composables/useConfirm'

export interface DesignImpact {
  in_use: boolean
  total: number
  change: number
  same: number
  unknown: number
  titles: Array<{ title: string; kind: 'poster' | 'card' | 'thumb'; words: string[] }>
  servers: string[]
  groups: Array<{ id: string; name: string; scheduled: boolean; next_run: string | null }>
}

const props = defineProps<{ impact: DesignImpact; name: string; busy?: boolean }>()
const emit = defineEmits<{ later: []; now: []; close: [] }>()

const EXAMPLES = 5
const all = ref(false)
const shown = computed(() => (all.value ? props.impact.titles : props.impact.titles.slice(0, EXAMPLES)))
const KIND = { poster: '', card: 'title cards', thumb: 'thumb art' } as const
const list = (names: string[]) => names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
const toSend = computed(() => props.impact.change + props.impact.unknown)

const when = (iso: string) => new Date(iso).toLocaleString(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' })
const nextRuns = computed(() => props.impact.groups.filter(g => g.scheduled && g.next_run))
const unscheduled = computed(() => props.impact.groups.filter(g => !g.scheduled))
const laterLabel = computed(() => {
  if (!nextRuns.value.length) return unscheduled.value.length ? 'Save without sending' : 'Save, send at the next check'
  const first = [...nextRuns.value].sort((a, b) => Date.parse(a.next_run!) - Date.parse(b.next_run!))[0]!
  return `Save, send at the next check (${when(first.next_run!)})`
})

const dialog = ref<HTMLElement | null>(null)
let back: HTMLElement | null = null
const onKey = (e: KeyboardEvent) => {
  if (dialogQueue.value.length) return
  if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); emit('close'); return }
  if (e.key !== 'Tab' || !dialog.value) return
  const items = [...dialog.value.querySelectorAll<HTMLElement>('button:not(:disabled), a[href]')]
  const i = items.indexOf(document.activeElement as HTMLElement)
  if (e.shiftKey && i <= 0) { e.preventDefault(); items[items.length - 1]?.focus() }
  else if (!e.shiftKey && i === items.length - 1) { e.preventDefault(); items[0]?.focus() }
}
onMounted(() => {
  back = document.activeElement as HTMLElement | null
  window.addEventListener('keydown', onKey, true)
  nextTick(() => dialog.value?.focus())
})
onBeforeUnmount(() => { window.removeEventListener('keydown', onKey, true); back?.focus?.() })
</script>

<template>
  <Teleport to="body">
    <div class="ip-backdrop" @click.self="emit('close')">
      <div ref="dialog" class="ip" role="dialog" aria-modal="true" aria-labelledby="ip-title" tabindex="-1">
        <h2 id="ip-title">Before you save</h2>
        <p class="ip-muted">
          You changed "{{ name }}". {{ impact.total }} {{ impact.total === 1 ? 'title has' : 'titles have' }} it. Checked against what was saved at the last send, without calling your servers.
        </p>

        <dl class="ip-counts">
          <div><dd class="change">{{ impact.change }}</dd><dt>will change</dt></div>
          <div><dd>{{ impact.same }}</dd><dt>stay the same</dt></div>
          <div><dd>{{ impact.unknown }}</dd><dt>can't be told until checked</dt></div>
        </dl>

        <ul v-if="impact.titles.length" class="ip-titles">
          <li v-for="t in shown" :key="t.kind + t.title">
            <span>{{ t.title }}<em v-if="KIND[t.kind]"> ({{ KIND[t.kind] }})</em></span>
            <span class="ip-muted">{{ t.words.join(', ') }}</span>
          </li>
        </ul>
        <button v-if="impact.titles.length > EXAMPLES" type="button" class="ip-link" :aria-expanded="all" @click="all = !all">
          {{ all ? 'Show fewer' : impact.change > impact.titles.length ? `Show the first ${impact.titles.length}` : `See all ${impact.titles.length}` }}
        </button>

        <p v-if="toSend" class="ip-muted">
          Goes to {{ list(impact.servers) }}. Sending now re-sends only what comes out different.
        </p>
        <p v-else class="ip-muted">Nothing would be sent for these titles.</p>
        <p v-if="nextRuns.length" class="ip-muted">
          Next check: <template v-for="(g, i) in nextRuns" :key="g.id">{{ i ? '; ' : '' }}{{ g.name }} {{ when(g.next_run!) }}</template>.
        </p>
        <p v-if="unscheduled.length" class="ip-muted">
          {{ list(unscheduled.map(g => g.name)) }} {{ unscheduled.length === 1 ? 'has' : 'have' }} no scheduled check: there the change waits until you run Overlay Refresh.
        </p>
        <p class="ip-muted">Saving sends nothing by itself. Anything sent later for another reason, such as a new title or episode, uses the saved overlay.</p>

        <div class="ip-actions">
          <UiButton :variant="toSend ? 'secondary' : 'primary'" :busy="busy" @click="emit('later')">{{ toSend ? laterLabel : 'Save' }}</UiButton>
          <UiButton v-if="toSend" variant="primary" :disabled="busy" @click="emit('now')">Save and send now</UiButton>
          <UiButton variant="ghost" :disabled="busy" @click="emit('close')">Keep editing</UiButton>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.ip-backdrop { position: fixed; inset: 0; z-index: 1200; display: flex; align-items: center; justify-content: center; padding: var(--space-4); background: rgba(0, 0, 0, 0.6); }
.ip { width: min(520px, 100%); max-height: 90vh; overflow-y: auto; display: flex; flex-direction: column; gap: var(--space-3); padding: var(--space-5); background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); color: var(--text-primary); }
.ip:focus { outline: none; }
h2 { margin: 0; font-size: var(--fs-title); }
p { margin: 0; font-size: var(--fs-small); line-height: 1.45; }
.ip-muted { color: var(--text-secondary); }
.ip-counts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-2); margin: 0; }
.ip-counts div { padding: var(--space-2); border: 1px solid var(--border); border-radius: var(--radius-md); text-align: center; }
.ip-counts dd { margin: 0; font-size: var(--fs-heading); font-weight: 600; }
.ip-counts dd.change { color: var(--info); }
.ip-counts dt { font-size: var(--fs-caption); color: var(--text-secondary); }
.ip-titles { list-style: none; margin: 0; padding: 0; max-height: 240px; overflow-y: auto; flex-shrink: 0; }
.ip-titles li { display: flex; justify-content: space-between; gap: var(--space-3); padding: 6px 0; font-size: var(--fs-small); border-bottom: 1px solid var(--border); }
.ip-titles li span:last-child { text-align: right; }
.ip-titles em { color: var(--text-secondary); font-style: normal; }
.ip-link { align-self: flex-start; padding: 0; background: none; border: none; color: var(--accent); font-size: var(--fs-small); cursor: pointer; }
.ip-actions { display: flex; flex-direction: column; gap: var(--space-2); }
.ip-actions :deep(.ui-btn) { white-space: normal; }
</style>
