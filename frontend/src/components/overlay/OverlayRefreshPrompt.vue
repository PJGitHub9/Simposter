<script setup lang="ts">
// Shown after an overlay is saved when posters sent with it are tracked by
// Overlay Refresh (backend/api/overlay_refresh.py /by-overlay, /run-overlay).
// Refreshing is a normal check-and-refresh: only posters whose overlay now
// comes out differently are re-rendered and re-sent.
import { computed, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

interface PromptGroup {
  group_id: string
  group_name: string
  keys: string[]
  items: Array<{ title: string; servers: string[]; kind?: 'poster' | 'card' | 'thumb' }>
  running: boolean
  card_shows?: number  // v1.9.128: shows whose title cards have this overlay
  card_presets?: string[]  // the title card presets those cards were drawn with
  card_skipped?: number  // v2.2.0-beta.31: show copies whose title cards this edit can't change
  thumb_titles?: number  // v1.9.137: titles whose thumb art has this overlay
  thumb_presets?: string[]  // the thumb art presets it was drawn with
}

const props = defineProps<{ configId: string; configName: string; groups: PromptGroup[] }>()
const emit = defineEmits<{ close: [] }>()

const apiBase = getApiBase()
const selected = ref<Set<string>>(new Set(props.groups.filter(g => !g.running).map(g => g.group_id)))
const busy = ref(false)
const result = ref<{ started: string[]; busy: string[] } | null>(null)
const error = ref('')

const total = computed(() => props.groups.reduce((n, g) => n + g.items.length, 0))
const cardShows = computed(() => props.groups.reduce((n, g) => n + (g.card_shows || 0), 0))
const thumbTitles = computed(() => props.groups.reduce((n, g) => n + (g.thumb_titles || 0), 0))
const posterCount = computed(() => total.value - cardShows.value - thumbTitles.value)
const kindCount = computed(() => [posterCount.value, cardShows.value, thumbTitles.value].filter(n => n > 0).length)
// "posters", "title cards", "posters and thumb art", ...
const what = computed(() => andList([
  ...(posterCount.value ? ['posters'] : []),
  ...(cardShows.value ? ['title cards'] : []),
  ...(thumbTitles.value ? ['thumb art'] : []),
]) || 'posters')

// "X", "X and Y", "X, Y and Z"
const andList = (names: string[]) =>
  names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
const quoted = (names: string[]) => names.map(n => `"${n}"`)

const posterLine = computed(() => {
  const n = posterCount.value
  if (!n) return ''
  return n === 1 ? '1 poster was sent with this overlay.' : `${n} posters were sent with this overlay.`
})
const cardLine = computed(() => {
  const n = cardShows.value
  if (!n) return ''
  const shows = props.groups.flatMap(g => g.items.filter(i => i.kind === 'card').map(i => i.title))
  const presets = [...new Set(props.groups.flatMap(g => g.card_presets || []))]
  // v2.2.0-beta.31: only shows whose title cards this edit can change are counted.
  const whose = n === 1 && shows.length === 1 ? `${shows[0]}'s title cards` : n === 1 ? "1 show's title cards" : `The title cards of ${n} shows`
  if (!presets.length) return `${whose} can change with this edit.`
  const via = presets.length === 1 ? `the title card preset ${quoted(presets)[0]}` : `the title card presets ${andList(quoted(presets))}`
  return `${whose} can change with this edit (through ${via}).`
})

// v2.2.0-beta.31: only the title cards the edit can change are listed.
const skippedLine = computed(() => {
  const n = props.groups.reduce((m, g) => m + (g.card_skipped || 0), 0)
  if (!n) return ''
  return n === 1
    ? "1 other show's title cards can't change with this edit, so they're left out."
    : `${n} other shows' title cards can't change with this edit, so they're left out.`
})

const thumbLine = computed(() => {
  const n = thumbTitles.value
  if (!n) return ''
  const presets = [...new Set(props.groups.flatMap(g => g.thumb_presets || []))]
  const who = n === 1 ? '1 title has' : `${n} titles have`
  if (!presets.length) return `${who} this overlay on the server's thumb art.`
  const via = presets.length === 1 ? `the thumb art preset ${quoted(presets)[0]}` : `the thumb art presets ${andList(quoted(presets))}`
  return `${who} this overlay on the server's thumb art, through ${via}.`
})

function toggle(id: string) {
  const next = new Set(selected.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selected.value = next
}

async function refreshNow() {
  busy.value = true
  error.value = ''
  try {
    const res = await fetch(`${apiBase}/api/overlay-refresh/run-overlay`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ config_id: props.configId, group_ids: [...selected.value] }),
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    result.value = await res.json()
  } catch (e) {
    error.value = `Couldn't start the refresh: ${e instanceof Error ? e.message : e}`
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div class="orp-backdrop" @click.self="emit('close')">
      <div class="orp-modal">
        <div class="orp-head">
          <h3>Refresh {{ what }} using "{{ configName }}"?</h3>
          <button class="orp-x" title="Close" @click="emit('close')">✕</button>
        </div>

        <div v-if="result" class="orp-body">
          <p v-if="result.started.length">
            Refresh started for {{ result.started.join(', ') }}. Follow it on that library's Overlay Refresh page.
          </p>
          <p v-if="result.busy.length" class="warn">
            Already running, skipped: {{ result.busy.join(', ') }}. Run it again from Overlay Refresh once it finishes.
          </p>
          <div class="orp-foot"><button class="btn primary" @click="emit('close')">Done</button></div>
        </div>

        <div v-else class="orp-body">
          <p class="hint">
            <template v-if="posterLine">{{ posterLine }} </template>
            <template v-if="cardLine">{{ cardLine }} </template>
            <template v-if="skippedLine">{{ skippedLine }} </template>
            <template v-if="thumbLine">{{ thumbLine }} </template>
            A refresh checks them again and only re-sends the ones that come out different.
          </p>
          <div v-for="g in groups" :key="g.group_id" class="orp-group">
            <label class="orp-group-head">
              <input type="checkbox" :checked="selected.has(g.group_id)" :disabled="g.running" @change="toggle(g.group_id)" />
              <strong>{{ g.group_name }}</strong>
              <span class="count">{{ g.items.length }}</span>
              <span v-if="g.running" class="warn">(a refresh is already running)</span>
            </label>
            <ul class="orp-items">
              <li v-for="item in g.items" :key="(item.kind || 'poster') + item.title">
                {{ item.title }}
                <span v-if="item.kind === 'card' && kindCount > 1" class="kind">title cards</span>
                <span v-if="item.kind === 'thumb' && kindCount > 1" class="kind">thumb art</span>
                <span class="servers">{{ item.servers.join(', ') }}</span>
              </li>
            </ul>
          </div>
          <p v-if="error" class="warn">{{ error }}</p>
          <div class="orp-foot">
            <button class="btn" @click="emit('close')">Not now</button>
            <button class="btn primary" :disabled="busy || selected.size === 0" @click="refreshNow">
              {{ busy ? 'Starting...' : `Refresh ${what}` }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.orp-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.6); display: flex; align-items: center; justify-content: center; z-index: 1100; padding: 16px; }
.orp-modal { width: min(620px, 100%); max-height: 85vh; display: flex; flex-direction: column; background: var(--surface, #141824); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5); }
.orp-head { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; padding: 0.9rem 1.1rem; border-bottom: 1px solid var(--border, #2a2f3e); }
.orp-head h3 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary, #fff); }
.orp-x { background: none; border: none; color: var(--text-secondary, #888); cursor: pointer; font-size: var(--fs-lead); }
.orp-x:hover { color: var(--text-primary, #fff); }
.orp-body { padding: 1rem 1.1rem; overflow-y: auto; display: flex; flex-direction: column; gap: 0.75rem; color: var(--text-primary, #fff); font-size: var(--fs-body); }
.orp-body p { margin: 0; line-height: 1.45; }
.hint { color: var(--text-secondary, #888); font-size: var(--fs-small); }
.warn { color: #ffa502; font-size: var(--fs-meta); }
.orp-group { border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 8px; padding: 0.6rem 0.75rem; }
.orp-group-head { display: flex; align-items: center; gap: 0.5rem; cursor: pointer; }
.count { padding: 0.05rem 0.45rem; border-radius: 999px; background: rgba(255, 255, 255, 0.08); font-size: var(--fs-caption); color: var(--text-secondary, #888); }
.orp-items { margin: 0.5rem 0 0; padding: 0 0 0 1.6rem; max-height: 200px; overflow-y: auto; font-size: var(--fs-small); }
.orp-items li { margin: 0.15rem 0; }
.kind { padding: 0.05rem 0.4rem; margin-left: 0.3rem; border-radius: 999px; background: rgba(255, 255, 255, 0.08); font-size: var(--fs-caption); color: var(--text-secondary, #888); }
.servers { color: var(--text-secondary, #888); font-size: var(--fs-caption); margin-left: 0.3rem; }
.orp-foot { display: flex; justify-content: flex-end; gap: 0.5rem; padding-top: 0.25rem; }
.btn { padding: 0.4rem 0.8rem; border-radius: 7px; border: 1px solid var(--border, #2a2f3e); background: rgba(255, 255, 255, 0.04); color: var(--text-primary, #fff); cursor: pointer; font-size: var(--fs-small); }
.btn:hover:not(:disabled) { border-color: var(--accent, #3dd6b7); }
.btn:disabled { opacity: 0.45; cursor: not-allowed; }
.btn.primary { background: var(--accent, #3dd6b7); border-color: var(--accent, #3dd6b7); color: #04130f; font-weight: 600; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .warn { color: color-mix(in srgb, #ffa502 55%, black); }
</style>
