<script setup lang="ts">
// Batch Edit's Title cards mode (pr-116 edits): many shows' title cards at
// once, made with a title card preset (its overlays included). Overlays on the
// server's own cards are each library's Overlay refresh (Check overlays here
// was removed in v1.9.137). MediUX title cards stay in Import from MediUX (its
// Title cards piece and Title card overlays).
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { newRequestId } from '@/services/batchEdit'

interface Title { key: string; title?: string; tmdb_id?: number | string | null; tvdb_id?: number | string | null }
type Preset = { id: string; name: string; overlays: boolean }
type Result = { sent?: number; total?: number; followed?: number; missing?: number; errors?: string[] }

const props = defineProps<{ titles: Title[]; serverId: string; libraryId: string }>()
const emit = defineEmits<{
  (e: 'mediux'): void
  // What the page's preview shows (v1.9.136): the picked preset's card, or nothing to make.
  (e: 'choice', v: { action: 'design'; presetId: string }): void
}>()

const apiBase = getApiBase()
const action = ref<'design'>('design')
const presets = ref<Preset[]>([])
const presetId = ref('')
const skipFollowed = ref(true)
const running = ref(false)
const error = ref('')
const summary = ref('')
const total = ref(0)
const left = ref(0)
const current = ref('')
// v2.2.0-beta.14: how far the running show is, so a big show moves the bar too.
const showPart = ref(0)
const results = ref<{ title: string; text: string; miss: boolean }[]>([])
let timer: number | undefined
let mine: { key: string; title: string }[] = []

const withId = computed(() => props.titles.filter(t => t.tmdb_id))
const chosen = computed(() => presets.value.find(p => p.id === presetId.value) || null)
const canRun = computed(() => !running.value && withId.value.length > 0 && !!props.libraryId && !!presetId.value)

const known = ref(false)   // the designs were read
onMounted(async () => {
  try {
    const r = await fetch(`${apiBase}/api/title-cards/batch-presets`)
    const d = await r.json()
    presets.value = d.presets || []
    if (!presetId.value && presets.value.length) presetId.value = presets.value[0]!.id
  } catch { presets.value = [] }
  known.value = true
})

watch([action, presetId], () => emit('choice', { action: action.value, presetId: presetId.value }), { immediate: true })

function plural(n: number, word: string) { return `${n} ${word}${n === 1 ? '' : 's'}` }

function resultText(r: Result): { text: string; miss: boolean } {
  const parts: string[] = []
  if (r.sent) parts.push(`${plural(r.sent, 'card')} sent`)
  if (r.followed) parts.push(`${plural(r.followed, 'card')} that follow a MediUX set left alone`)
  if (r.errors?.length) parts.push(r.errors.slice(0, 2).join('; '))
  if (!parts.length) parts.push(r.total ? 'Nothing sent' : 'No episodes to make cards for')
  return { text: parts.join(' · '), miss: !r.sent }
}

async function pollDesign() {
  try {
    const st = await (await fetch(`${apiBase}/api/title-cards/import`)).json()
    const waiting = new Set<string>((st.queued || []).map((q: { title_key: string }) => q.title_key))
    if (st.running && st.title_key) waiting.add(st.title_key)
    const busy = mine.filter(m => waiting.has(m.key))
    left.value = busy.length
    const ours = st.running && mine.some(m => m.key === st.title_key)
    const cardsTotal = ours ? Number(st.total) || 0 : 0
    const cardsDone = ours ? Math.min(Number(st.done) || 0, cardsTotal) : 0
    current.value = ours
      ? (st.label || '') + (cardsTotal > 1 ? ` · card ${cardsDone} of ${cardsTotal}` : '')
      : ''
    showPart.value = cardsTotal ? cardsDone / cardsTotal : 0
    const res = st.results || {}
    results.value = mine.filter(m => !waiting.has(m.key) && res[m.key])
      .map(m => ({ title: m.title, ...resultText(res[m.key]) }))
    if (!busy.length) {
      running.value = false
      window.clearInterval(timer)
      const sent = mine.reduce((n, m) => n + (res[m.key]?.sent || 0), 0)
      summary.value = `Done: ${plural(sent, 'title card')} sent for ${plural(mine.length, 'show')}.`
    }
  } catch { /* try again next tick */ }
}

async function run() {
  if (!canRun.value) return
  error.value = ''
  summary.value = ''
  results.value = []
  const shows = withId.value.map(t => ({ tmdb_id: Number(t.tmdb_id), tvdb_id: t.tvdb_id ? Number(t.tvdb_id) : null, title: t.title || '' }))
  const body = {
    server_id: props.serverId || 'plex-1',
    library_id: props.libraryId,
    action: action.value,
    shows,
    preset_id: presetId.value,
    skip_followed: skipFollowed.value,
    // v2.1.14: one id per press, so a request the browser sends again runs once.
    request_id: newRequestId(),
  }
  try {
    const res = await fetch(`${apiBase}/api/title-cards/batch`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
    const b = await res.json().catch(() => ({}))
    if (!res.ok) { error.value = typeof b.detail === 'string' ? b.detail : `HTTP ${res.status}`; return }
    running.value = true
    const seen = new Set<string>()
    mine = shows.map(s => ({ key: `tv:${s.tmdb_id}`, title: s.title })).filter(m => !seen.has(m.key) && !!seen.add(m.key))
    total.value = mine.length
    left.value = mine.length
    timer = window.setInterval(pollDesign, 1500)
  } catch (e) {
    error.value = `Couldn't start: ${(e as Error).message}`
  }
}

onBeforeUnmount(() => window.clearInterval(timer))
// The bar at the bottom of Batch Edit runs it.
const progress = computed(() => `Making title cards: ${total.value - left.value} of ${total.value} shows done…`)
const label = computed(() => `Make title cards for ${plural(withId.value.length, 'show')}`)
const design = computed(() => chosen.value?.name || '')
defineExpose({ run, canRun, running, progress, label, design })
</script>

<template>
  <section class="bt" aria-label="Title cards">
    <p class="bt-note">
      Makes the episode title cards of the selected shows in one go. Collections are never touched.
    </p>

    <fieldset class="bt-group" :disabled="running">
      <legend>What to do</legend>
      <label class="bt-radio">
        <input v-model="action" type="radio" value="design" />
        <span>
          Make them with a title card design
          <span class="bt-sub">Every episode on your servers gets a card made with the design, overlays included.</span>
        </span>
      </label>
      <div v-if="action === 'design'" class="bt-indent tcb-stack">
        <label class="bt-field">
          <span>Design</span>
          <select v-model="presetId" class="bt-select" aria-label="Title card design">
            <option v-if="!presets.length" value="">{{ known ? 'No title card designs yet' : 'Loading…' }}</option>
            <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name }}{{ p.overlays ? ' (with overlays)' : '' }}</option>
          </select>
        </label>
        <p v-if="known && !presets.length" class="bt-sub">Make one in <router-link to="/templates">Designs</router-link> (Title card).</p>
        <label class="bt-check">
          <input v-model="skipFollowed" type="checkbox" />
          Leave cards that follow a MediUX set alone
        </label>
        <p v-if="!skipFollowed" class="bt-warn">Cards that follow a MediUX set are replaced and stop following, so the creator's updates no longer come in for those episodes.</p>
        <p class="bt-sub">On a show that follows a MediUX title card set, a card made here for an episode the set doesn't have yet is a placeholder: the creator's card replaces it once they add one. To swap a whole show's cards for new placeholders, use Import from MediUX with a title card fill and Start over with these choices.</p>
      </div>

      <p class="bt-sub tcb-refresh-note">Overlays on the title cards your server already has are drawn by the library's Overlay check.</p>

      <div class="bt-radio tcb-static">
        <span class="tcb-dot" aria-hidden="true"></span>
        <span>
          From MediUX
          <span class="bt-sub">Import from MediUX sends creators' title cards and follows them. Tick Title cards there, and pick Title card overlays to draw a design's overlays on them.</span>
          <button type="button" class="btn-save bt-btn-sm tcb-link" @click="emit('mediux')">Switch to Import from MediUX</button>
        </span>
      </div>
    </fieldset>

    <p v-if="!titles.length" class="bt-note">Tick shows in the list (Select all for the whole library).</p>
    <p v-else-if="titles.length > withId.length" class="bt-note">
      {{ titles.length - withId.length }} selected show{{ titles.length - withId.length === 1 ? ' has' : 's have' }} no TMDb id and will be left out.
    </p>
    <div v-if="running" class="bt-bar"><span :style="{ width: total ? `${Math.round(100 * Math.min(total, total - left + showPart) / total)}%` : '0%' }" /></div>
    <p v-if="current" class="bt-sub">{{ current }}</p>
    <p v-if="error" class="bt-note bt-error">{{ error }}</p>
    <p v-if="summary" class="bt-note bt-done">{{ summary }}</p>
    <ul v-if="results.length" class="bt-results">
      <li v-for="r in results" :key="r.title" :class="{ 'bt-miss': r.miss }">
        <strong>{{ r.title }}</strong>
        <span>{{ r.text }}</span>
      </li>
    </ul>
  </section>
</template>
<style scoped>
.tcb-stack { display: flex; flex-direction: column; gap: 10px; }
.tcb-static { cursor: default; }
.tcb-dot { width: 16px; height: 16px; margin-top: 2px; flex: none; }
.tcb-link { margin-top: 6px; }
.tcb-refresh-note { margin: 2px 0 8px 26px; }
</style>
