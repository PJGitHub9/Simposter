<script setup lang="ts">
// Batch Edit's Title cards mode (pr-116 edits): many shows' title cards at
// once. Make them with a title card preset (its overlays included), or check
// the overlays on the server's own cards. MediUX title cards stay in Import
// from MediUX (its Title cards piece and Title card overlays).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

interface Title { key: string; title?: string; tmdb_id?: number | string | null; tvdb_id?: number | string | null }
type Preset = { id: string; name: string; overlays: boolean }
type Result = { sent?: number; total?: number; followed?: number; missing?: number; errors?: string[] }

const props = defineProps<{ titles: Title[]; serverId: string; libraryId: string }>()
const emit = defineEmits<{ (e: 'mediux'): void }>()

const apiBase = getApiBase()
const action = ref<'design' | 'overlays'>('design')
const presets = ref<Preset[]>([])
const presetId = ref('')
const skipFollowed = ref(true)
const running = ref(false)
const error = ref('')
const summary = ref('')
const total = ref(0)
const left = ref(0)
const current = ref('')
const results = ref<{ title: string; text: string; miss: boolean }[]>([])
let timer: number | undefined
let mine: { key: string; title: string }[] = []

const withId = computed(() => props.titles.filter(t => t.tmdb_id))
const chosen = computed(() => presets.value.find(p => p.id === presetId.value) || null)
const canRun = computed(() => !running.value && withId.value.length > 0 && !!props.libraryId
  && (action.value !== 'design' || !!presetId.value))

onMounted(async () => {
  try {
    const r = await fetch(`${apiBase}/api/title-cards/batch-presets`)
    const d = await r.json()
    presets.value = d.presets || []
    if (!presetId.value && presets.value.length) presetId.value = presets.value[0]!.id
  } catch { presets.value = [] }
})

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
    current.value = st.running && mine.some(m => m.key === st.title_key) ? (st.label || '') : ''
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

async function pollOverlays() {
  try {
    const st = await (await fetch(`${apiBase}/api/title-cards/batch`)).json()
    if (st.running) return
    running.value = false
    window.clearInterval(timer)
    if (st.error) { error.value = `The check stopped: ${st.error}`; return }
    const c = st.counts || {}
    summary.value = `Checked ${plural(c.checked || 0, 'title card')}: ${c.changed || 0} drawn, ${c.updated || 0} updated, `
      + `${c.unchanged || 0} already right${c.removed ? `, ${c.removed} taken off` : ''}${c.failed ? `, ${c.failed} failed` : ''}.`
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
    ...(action.value === 'design' ? { preset_id: presetId.value, skip_followed: skipFollowed.value } : {}),
  }
  try {
    const res = await fetch(`${apiBase}/api/title-cards/batch`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
    const b = await res.json().catch(() => ({}))
    if (!res.ok) { error.value = typeof b.detail === 'string' ? b.detail : `HTTP ${res.status}`; return }
    running.value = true
    if (action.value === 'design') {
      const seen = new Set<string>()
      mine = shows.map(s => ({ key: `tv:${s.tmdb_id}`, title: s.title })).filter(m => !seen.has(m.key) && !!seen.add(m.key))
      total.value = mine.length
      left.value = mine.length
      timer = window.setInterval(pollDesign, 1500)
    } else {
      total.value = b.total || shows.length
      timer = window.setInterval(pollOverlays, 1500)
    }
  } catch (e) {
    error.value = `Couldn't start: ${(e as Error).message}`
  }
}

onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <section class="tcb" aria-label="Title cards">
    <p class="tcb-note">
      Does the selected shows' episode title cards in one go. Collections are never touched.
    </p>

    <fieldset class="tcb-group" :disabled="running">
      <legend>What to do</legend>
      <label class="tcb-radio">
        <input v-model="action" type="radio" value="design" />
        <span>
          Make them with a title card preset
          <span class="tcb-sub">Every episode on your servers gets a card made with the preset, overlays included.</span>
        </span>
      </label>
      <div v-if="action === 'design'" class="tcb-indent tcb-stack">
        <label class="tcb-inline">
          Preset
          <select v-model="presetId" class="tcb-select" aria-label="Title card preset">
            <option v-if="!presets.length" value="">No title card presets yet</option>
            <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name }}{{ p.overlays ? ' (with overlays)' : '' }}</option>
          </select>
        </label>
        <p v-if="!presets.length" class="tcb-sub">Make one in <router-link to="/templates">Presets</router-link> (Title card).</p>
        <label class="tcb-check">
          <input v-model="skipFollowed" type="checkbox" />
          Leave cards that follow a MediUX set alone
        </label>
        <p v-if="!skipFollowed" class="tcb-sub tcb-warn">Cards that follow a MediUX set are replaced and stop following, so the creator's updates no longer come in for those episodes.</p>
        <p class="tcb-sub">On a show that follows a MediUX title card set, a card made here for an episode the set doesn't have yet is a placeholder: the creator's card replaces it once they add one. To swap a whole show's cards for new placeholders, use Import from MediUX with a title card fill and Start over with these choices.</p>
      </div>

      <label class="tcb-radio">
        <input v-model="action" type="radio" value="overlays" />
        <span>
          Check overlays on the server's own title cards
          <span class="tcb-sub">Draws or updates the overlays each show should have, from its label or tag rule or its library (Settings, Libraries, Artwork, Title cards). Cards that already look right are left as they are.</span>
        </span>
      </label>

      <div class="tcb-radio tcb-static">
        <span class="tcb-dot" aria-hidden="true"></span>
        <span>
          From MediUX
          <span class="tcb-sub">Import from MediUX sends creators' title cards and follows them. Tick Title cards there, and pick Title card overlays to draw a preset's overlays on them.</span>
          <button type="button" class="tcb-link" @click="emit('mediux')">Go to Import from MediUX</button>
        </span>
      </div>
    </fieldset>

    <p v-if="!titles.length" class="tcb-note">Select shows below (Select all for the whole library).</p>
    <p v-else-if="titles.length > withId.length" class="tcb-note">
      {{ titles.length - withId.length }} selected show{{ titles.length - withId.length === 1 ? ' has' : 's have' }} no TMDb id and will be left out.
    </p>
    <button type="button" class="tcb-run" :disabled="!canRun" @click="run">
      <template v-if="running && action === 'design'">Making title cards: {{ total - left }} of {{ total }} shows done…</template>
      <template v-else-if="running">Checking overlays for {{ plural(total, 'show') }}…</template>
      <template v-else-if="action === 'design'">Make title cards for {{ plural(withId.length, 'show') }}{{ chosen ? ` with ${chosen.name}` : '' }}</template>
      <template v-else>Check overlays for {{ plural(withId.length, 'show') }}</template>
    </button>
    <div v-if="running && action === 'design'" class="tcb-bar"><span :style="{ width: total ? `${Math.round(100 * (total - left) / total)}%` : '0%' }" /></div>
    <p v-if="current" class="tcb-sub">{{ current }}</p>
    <p v-if="error" class="tcb-note tcb-error">{{ error }}</p>
    <p v-if="summary" class="tcb-note">{{ summary }}</p>
    <ul v-if="results.length" class="tcb-results">
      <li v-for="r in results" :key="r.title" :class="{ 'tcb-miss': r.miss }">
        <strong>{{ r.title }}</strong>
        <span>{{ r.text }}</span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.tcb { display: flex; flex-direction: column; gap: 14px; }
.tcb-note { margin: 0; color: var(--text-secondary); font-size: var(--fs-body); line-height: 1.5; max-width: 75ch; }
.tcb-error { color: #ff6b6b; }
.tcb-group {
  margin: 0; padding: 12px 14px; border: 1px solid var(--border); border-radius: 8px;
  display: flex; flex-direction: column; gap: 10px; min-width: 0;
}
.tcb-group legend { padding: 0 6px; font-size: var(--fs-small); font-weight: 600; color: var(--text-primary); }
.tcb-radio { display: flex; align-items: flex-start; gap: 8px; font-size: var(--fs-body); cursor: pointer; }
.tcb-radio input, .tcb-check input { width: auto; margin: 3px 0 0; accent-color: var(--accent); }
.tcb-radio > span { display: flex; flex-direction: column; gap: 2px; align-items: flex-start; }
.tcb-static { cursor: default; }
.tcb-dot { width: 13px; height: 13px; margin-top: 4px; flex: none; }
.tcb-sub { color: var(--text-secondary); font-size: var(--fs-small); max-width: 75ch; }
.tcb-sub a { color: var(--accent); }
.tcb-warn { color: #f59e0b; }
.tcb-indent { margin-left: 24px; }
.tcb-stack { display: flex; flex-direction: column; gap: 8px; }
.tcb-inline { display: flex; align-items: center; gap: 10px; font-size: var(--fs-body); }
.tcb-check { font-size: var(--fs-body); display: flex; align-items: center; gap: 6px; cursor: pointer; }
.tcb-check input { margin: 0; }
.tcb-select {
  height: 34px; min-width: 240px; padding: 0 8px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--surface-soft); color: var(--text-primary); font: inherit;
}
.tcb-link {
  margin-top: 4px; height: 30px; padding: 0 12px; border-radius: 6px; border: 1px solid var(--border);
  background: transparent; color: var(--text-secondary); font: inherit; font-size: var(--fs-small); cursor: pointer;
}
.tcb-link:hover { color: var(--text-primary); }
.tcb-run {
  align-self: stretch; height: 42px; padding: 0 16px; border-radius: 8px; border: 1px solid var(--accent);
  background: var(--accent); color: var(--accent-contrast); font: inherit; font-weight: 600; cursor: pointer;
}
.tcb-run:hover:not(:disabled) { filter: brightness(1.08); }
.tcb-run:disabled { opacity: 0.5; cursor: not-allowed; }
.tcb-bar { height: 6px; border-radius: 3px; background: color-mix(in srgb, var(--text-primary) 10%, transparent); overflow: hidden; }
.tcb-bar span { display: block; height: 100%; background: var(--accent); transition: width 0.4s ease; }
.tcb-results { list-style: none; margin: 0; padding: 0; max-height: 260px; overflow: auto; font-size: var(--fs-small); }
.tcb-results li { display: flex; flex-direction: column; padding: 6px 0; border-top: 1px solid var(--border); }
.tcb-results .tcb-miss span { color: var(--text-secondary); }
</style>

<style scoped>
:root[data-theme='light'] .tcb-error { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .tcb-warn { color: color-mix(in srgb, #f59e0b 55%, black); }
:root[data-theme='light'] .tcb-sub a { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
