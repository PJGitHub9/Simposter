<script setup lang="ts">
import { noTmdbKeyNote } from '@/composables/useHealth'
// The preview before a bulk action: what will change, what stays, what is
// skipped and why, and which servers it goes to. The preview comes from
// POST /api/send-preview (read only). Send then uses the usual endpoints:
//   send          /api/poster-plan/apply, one call per title (or server copy)
//   fix-overlays  /api/library-list/fix-overlays
//   recheck       /api/overlay-refresh/run for the ticked posters
//   set-plan      /api/poster-modes/set
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import PlanBox, { type PlanValue } from '@/components/common/PlanBox.vue'
import { modeOf, picksOf } from '@/composables/usePlanDraft'
import { getPosterPresets, type PosterPreset } from '@/services/titleWindow'
import UiButton from '@/components/ui/UiButton.vue'
import { getApiBase } from '@/services/apiBase'
import { setPosterModes, type PosterMode } from '@/services/posterModes'
import { useNotification } from '@/composables/useNotification'
import { useSettingsStore } from '@/stores/settings'
import { MAX_SET, type PreviewRequest } from './useLibraryBrowser'

const props = defineProps<{ request: PreviewRequest; groupId: string | null }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'done'): void }>()

type Group = 'change' | 'check' | 'same' | 'skip'
type Entry = { key: string; title: string; group: Group; reason: string; sends: boolean }
type Call = Record<string, unknown>
type Preview = { items: Entry[]; servers: { id: string; name: string }[]; calls: Call[]; keys: string[]; group_id: string | null; sends: boolean; shared?: { name: string; titles: number }[] }

const apiBase = getApiBase()
const settings = useSettingsStore()
const { success, error: notifyError } = useNotification()
const dialog = ref<HTMLDialogElement | null>(null)
const data = ref<Preview | null>(null)
const error = ref('')
const sending = ref(false)
const progress = ref('')
let stop = false

const HEADINGS: Record<Group, string> = { change: 'Will change', check: 'Will be checked', same: 'Stays the same', skip: 'Skipped' }
const FIRST = 5

const action = computed(() => props.request.action)
// Set plan: From, Overlays and If missing are picked here, then sent once.
const FROM: Record<PosterMode, PlanValue['from']> = { full: 'design', mediux: 'mediux', mediux_overlay: 'mediux', overlay_only: 'server', leave_alone: 'leave' }
const AS_NOW = 'keep'
const start = props.request.mode
const plan = ref<PlanValue | null>(props.request.action === 'set-plan' && start
  ? { from: FROM[start], overlay: start === 'mediux_overlay' || start === 'overlay_only' ? 'inherit' : '', missing: AS_NOW, design: '' } : null)
const presets = ref<PosterPreset[]>([])
if (plan.value) getPosterPresets().then(l => { presets.value = l })
const boxPresets = computed(() => [...presets.value].map(p => ({ id: `${p.template_id || 'uniformlogo'}:${p.preset_id}`, name: p.preset_name, overlays: p.has_overlays })))
const mode = computed<PosterMode | null>(() => (plan.value ? modeOf(plan.value) : props.request.mode ?? null))
const picks = computed<Record<string, unknown>>(() => {
  if (!plan.value) return {}
  const { if_missing, ...rest } = picksOf(plan.value)
  return plan.value.missing === AS_NOW || if_missing === undefined ? rest : { ...rest, if_missing }
})
function editPlan(v: PlanValue) {
  const next = { ...v }
  if (next.from === 'mediux' && plan.value?.from !== 'mediux' && plan.value?.from !== 'server') next.overlay = 'inherit'
  plan.value = next
  void load()
}
const title = computed(() => ({
  send: 'Preview and send',
  'fix-overlays': 'Fix overlays',
  recheck: 'Re-check overlays',
  'set-plan': !plan.value ? 'Set plan: back to rules' : `Set the poster plan of ${props.request.items.length} title${props.request.items.length === 1 ? '' : 's'}`,
}[action.value]))
const intro = computed(() => ({
  send: 'Carries out each title\'s current poster plan now. For shows, only the main poster goes: season posters and title cards are not sent from here.',
  'fix-overlays': 'Gives the titles that are missing overlays the ones their plan wants.',
  recheck: 'Draws the overlays again and sends a poster only if it would now look different. An overlay check covers the posters Simposter has on record.',
  'set-plan': plan.value ? 'Pick where the posters come from and the overlays. Nothing is saved or sent until you press the button.' : 'The tag rules and the library default decide again.',
}[action.value]))

const sections = computed(() => (['change', 'check', 'same', 'skip'] as Group[]).map(g => {
  const items = (data.value?.items || []).filter(i => i.group === g)
  const byReason = new Map<string, Entry[]>()
  for (const i of items) byReason.set(i.reason, [...(byReason.get(i.reason) || []), i])
  return { group: g, count: items.length, reasons: [...byReason.entries()].map(([reason, list]) => ({ reason, list })) }
}).filter(s => s.count))

const open = ref<Set<string>>(new Set())
// The poster each title has now, so it's plain which ones these are.
const noPic = ref<Set<string>>(new Set())
const picture = (key: string) => `${apiBase}/api/${props.request.base.media_type === 'tv' ? 'tv-show' : 'movie'}/${encodeURIComponent(key)}/poster?thumb=1`
function showAll(id: string) { open.value = new Set([...open.value, id]) }

const actionable = computed(() => (data.value?.items || []).filter(i => i.group === 'change' || i.group === 'check'))
const canSend = computed(() => {
  if (!data.value) return false
  if (action.value === 'send') return data.value.calls.length > 0
  if (action.value === 'recheck') return data.value.keys.length > 0
  return actionable.value.length > 0
})
const confirmLabel = computed(() => {
  if (action.value === 'set-plan') return data.value?.sends ? 'Set plan and send' : 'Set plan'
  return action.value === 'recheck' ? 'Check and send' : 'Send'
})

async function post<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(`${apiBase}${url}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (!res.ok) {
    const d = await res.json().catch(() => null)
    throw new Error(typeof d?.detail === 'string' ? d.detail : `API error ${res.status}`)
  }
  return res.json()
}
const wire = (keys?: Set<string>) => props.request.items.filter(i => !keys || keys.has(i.key))
  .map(i => ({ key: i.key, tmdb_id: i.tmdb_id ?? null, tvdb_id: i.tvdb_id ?? null, title: i.title }))

const checked = ref('')
let loads = 0
async function load() {
  const mine = ++loads
  data.value = null
  error.value = ''
  checked.value = ''
  try {
    const all = wire()
    const out: Preview = { items: [], servers: [], calls: [], keys: [], group_id: null, sends: false }
    const STEP = Math.min(100, MAX_SET)
    for (let i = 0; i < all.length; i += STEP) {
      if (all.length > STEP) checked.value = `${i} of ${all.length}`
      const part = await post<Preview>('/api/send-preview', {
        ...props.request.base, action: action.value, mode: mode.value, ...picks.value, items: all.slice(i, i + STEP),
      })
      if (mine !== loads) return // picked something else meanwhile
      out.items.push(...part.items)
      out.calls.push(...part.calls)
      out.keys.push(...part.keys)
      for (const s of part.servers) if (!out.servers.some(x => x.id === s.id)) out.servers.push(s)
      out.group_id = part.group_id
      out.sends = out.sends || part.sends
      for (const s of part.shared || []) {
        const had = (out.shared ||= []).find(x => x.name === s.name)
        if (had) had.titles += s.titles
        else out.shared.push({ ...s })
      }
    }
    data.value = out
  } catch (e) {
    if (mine !== loads) return
    console.error('[LIBRARY] preview failed', e)
    error.value = "Couldn't work out the preview, so nothing was sent. The log has the details."
  }
}

async function send() {
  const d = data.value
  if (!d || !canSend.value) return
  sending.value = true
  stop = false
  try {
    if (action.value === 'send') {
      let n = 0
      let sent = 0
      const problems: string[] = []
      const queue = [...d.calls]
      progress.value = `Sending 1 of ${d.calls.length}`
      const worker = async () => {
        for (let call = queue.shift(); call && !stop; call = queue.shift()) {
          try {
            const res = await post<{ status: string; reason?: string }>('/api/poster-plan/apply', call)
            if (res.status === 'failed' || res.status === 'partial' || res.status === 'skipped') problems.push(res.reason || 'the log has the details')
            else sent++
          } catch (e) { problems.push(e instanceof Error ? e.message : 'the log has the details'); console.error('[LIBRARY] send failed', call, e) }
          n++
          progress.value = `Sent ${n} of ${d.calls.length}`
        }
      }
      // As many at once as Settings allows for renders, like Batch Edit.
      await Promise.all(Array.from({ length: Math.max(1, Math.min(4, settings.performance.value.concurrentRenders || 1)) }, worker))
      if (problems.length) notifyError(`${problems.length} of ${n} didn't arrive everywhere. ${problems[0]}${problems.length > 1 ? '. History has the rest.' : ''}`)
      else success(stop ? `Stopped after ${n} of ${d.calls.length}` : `Sent ${sent} title${sent === 1 ? '' : 's'}`)
    } else if (action.value === 'fix-overlays') {
      const todo = wire(new Set(actionable.value.map(i => i.key)))
      let n = 0
      const errors: string[] = []
      for (let i = 0; i < todo.length; i += MAX_SET) {
        const r = await post<{ fixed: number; errors: string[] }>('/api/library-list/fix-overlays', { ...props.request.base, items: todo.slice(i, i + MAX_SET) })
        n += r.fixed || 0
        errors.push(...(r.errors || []))
      }
      if (n) success(`Fixing overlays on ${n} title${n === 1 ? '' : 's'}`)
      if (errors.length) notifyError(errors[0]!)
    } else if (action.value === 'recheck') {
      await post('/api/overlay-refresh/run', { group_id: d.group_id, apply: true, keys: d.keys })
      success('Overlay check started. Its results are in the library tab called Overlay check.')
    } else {
      const items = wire()
      let n = 0
      for (let i = 0; i < items.length; i += MAX_SET) {
        n += await setPosterModes(props.groupId!, props.request.base.media_type,
          items.slice(i, i + MAX_SET).map(it => ({ tmdb_id: it.tmdb_id, tvdb_id: it.tvdb_id })), mode.value, false, false, picks.value)
      }
      success(n ? `Plan saved for ${n} title${n === 1 ? '' : 's'}` : 'Nothing to change')
    }
    emit('done')
    emit('close')
  } catch (e) {
    console.error('[LIBRARY] action failed', e)
    error.value = e instanceof Error && e.message ? e.message : "Couldn't do that. The log has the details."
    sending.value = false
  }
}

function cancel() {
  if (sending.value) { stop = true; return }
  emit('close')
}

onMounted(() => { dialog.value?.showModal(); load() })
onBeforeUnmount(() => { stop = true; dialog.value?.close() })
</script>

<template>
  <dialog ref="dialog" class="pv" aria-labelledby="pv-title" @cancel.prevent="cancel">
    <header class="pv-head">
      <h2 id="pv-title">{{ title }}</h2>
      <p>{{ intro }}</p>
    </header>
    <div class="pv-body">
      <PlanBox v-if="plan" rows :value="plan" :presets="boxPresets.filter(p => p.overlays)" :missing-presets="boxPresets"
        inherit-overlay-label="Each title's own (rule or library)" inherit-missing-label="Each title's rule or library choice" keep-missing-label="No change"
        design-read-only="The library's design" :disabled="sending" aria-prefix="Poster" @change="editPlan" />
      <p v-if="error" class="pv-error" role="alert">{{ error }}</p>
      <p v-if="!data && !error" class="pv-muted" role="status">Working out what would happen…{{ checked ? ` ${checked}` : '' }}</p>
      <template v-if="data">
        <p class="pv-counts">
          <span v-for="s in sections" :key="s.group" class="pv-count" :class="`is-${s.group}`"><b>{{ s.count }}</b> {{ HEADINGS[s.group].toLowerCase() }}</span>
        </p>
        <p class="pv-servers">
          <template v-if="data.sends && data.servers.length">Goes to: <b>{{ data.servers.map(s => s.name).join(', ') }}</b></template>
          <template v-else>Nothing is sent now.</template>
        </p>
        <p v-if="data.sends" class="pv-shared">This replaces the posters on the server. To be able to get them back, <router-link to="/system/backups">make a backup</router-link> first.</p>
        <p v-if="noTmdbKeyNote()" class="pv-shared">{{ noTmdbKeyNote() }}</p>
        <p v-if="data.shared?.length" class="pv-shared">Silo keeps one poster per title for all its libraries, so this also changes
          {{ data.shared.map(s => `${s.titles} ${s.titles === 1 ? 'title' : 'titles'} in ${s.name}`).join(', ') }}.</p>
        <section v-for="s in sections" :key="s.group">
          <h3>{{ HEADINGS[s.group] }} ({{ s.count }})</h3>
          <div v-for="r in s.reasons" :key="r.reason" class="pv-reason">
            <p>{{ r.reason }} <span class="pv-muted">({{ r.list.length }})</span></p>
            <ul>
              <li v-for="i in (open.has(s.group + r.reason) ? r.list : r.list.slice(0, FIRST))" :key="i.key">
                <span class="pv-pic"><img v-if="!noPic.has(i.key)" :src="picture(i.key)" alt="" loading="lazy" @error="noPic = new Set(noPic).add(i.key)" /></span>{{ i.title }}
              </li>
            </ul>
            <button v-if="r.list.length > FIRST && !open.has(s.group + r.reason)" type="button" class="pv-all" @click="showAll(s.group + r.reason)">See all {{ r.list.length }}</button>
          </div>
        </section>
      </template>
    </div>
    <footer class="pv-foot">
      <span v-if="sending" class="pv-muted" role="status">{{ progress || 'Working…' }}<template v-if="action === 'send'"> (keep this page open)</template></span>
      <UiButton :disabled="sending && action !== 'send'" @click="cancel">{{ sending && action === 'send' ? 'Stop' : 'Cancel' }}</UiButton>
      <UiButton variant="primary" :disabled="!canSend" :busy="sending" @click="send">{{ confirmLabel }}</UiButton>
    </footer>
  </dialog>
</template>

<style scoped>
.pv {
  width: min(560px, calc(100vw - 24px)); max-height: min(720px, calc(100dvh - 24px)); margin: auto; padding: 0;
  border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--surface); color: var(--text-primary);
}
.pv[open] { display: flex; flex-direction: column; }
.pv::backdrop { background: rgba(0, 0, 0, 0.6); }
.pv-head { padding: var(--space-4) var(--space-5) 0; }
h2 { margin: 0; font-size: var(--fs-title); }
.pv-head p { margin: var(--space-1) 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.pv-body { flex: 1; min-height: 0; overflow-y: auto; padding: var(--space-3) var(--space-5); display: flex; flex-direction: column; gap: var(--space-3); }
.pv-body p { margin: 0; font-size: var(--fs-small); }
.pv-muted { color: var(--text-secondary); font-size: var(--fs-small); }
.pv-shared { padding: var(--space-2) var(--space-3); border-radius: var(--radius-md); background: color-mix(in srgb, var(--warning) 14%, transparent); }
.pv-error { color: var(--danger); }
.pv-counts { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.pv-count { padding: 3px 10px; border-radius: 999px; background: var(--surface-soft); }
.pv-count.is-change { background: color-mix(in srgb, var(--success) 18%, transparent); }
.pv-count.is-check { background: color-mix(in srgb, var(--info) 18%, transparent); }
.pv-count.is-skip { background: color-mix(in srgb, var(--warning) 16%, transparent); }
h3 { margin: 0 0 var(--space-1); font-size: var(--fs-body); }
.pv-reason { padding: var(--space-2) 0; border-top: 1px solid var(--border); }
.pv-reason ul { display: flex; flex-direction: column; gap: 6px; margin: var(--space-2) 0 0; padding: 0; list-style: none; font-size: var(--fs-small); color: var(--text-primary); }
.pv-reason li { display: flex; align-items: center; gap: var(--space-3); }
.pv-all { margin-top: var(--space-1); padding: 0; border: 0; background: none; color: var(--accent); font-size: var(--fs-small); cursor: pointer; }
.pv-all:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.pv-foot { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: var(--space-2); padding: var(--space-3) var(--space-5); border-top: 1px solid var(--border); }
.pv-foot .pv-muted { margin-right: auto; }
.pv-pic { flex: none; width: 32px; aspect-ratio: 2 / 3; border-radius: 4px; background: var(--surface-soft); overflow: hidden; }
.pv-pic img { display: block; width: 100%; height: 100%; object-fit: cover; }
</style>
