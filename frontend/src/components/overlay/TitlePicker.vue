<script setup lang="ts">
// v2.1.5: pick a movie or show from your libraries, to see an overlay on it
// (Starter overlays' "Show on", Submit's picture). Searches the last library
// scan (backend/overlay_try.py, /api/overlay-try/titles).
import { onBeforeUnmount, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'

export interface PickedTitle { rating_key: string; title: string; year?: number | null; kind: 'movie' | 'show'; server_id?: string }

const props = defineProps<{ kind?: 'movie' | 'show' | ''; placeholder?: string }>()
const emit = defineEmits<{ pick: [title: PickedTitle] }>()
const apiBase = getApiBase()
const q = ref('')
const results = ref<PickedTitle[]>([])
const open = ref(false)
const loading = ref(false)
const active = ref(-1)
let timer: ReturnType<typeof setTimeout> | null = null
let seq = 0

const search = async (term: string) => {
  const mine = ++seq
  if (!term.trim()) { results.value = []; loading.value = false; return }
  loading.value = true
  try {
    const kind = props.kind ? `&kind=${props.kind}` : ''
    const res = await fetch(`${apiBase}/api/overlay-try/titles?q=${encodeURIComponent(term.trim())}${kind}`)
    const data = res.ok ? await res.json() : { titles: [] }
    if (mine === seq) { results.value = data.titles || []; active.value = results.value.length ? 0 : -1 }
  } catch {
    if (mine === seq) results.value = []
  } finally {
    if (mine === seq) loading.value = false
  }
}
watch(q, (term) => {
  open.value = true
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => search(term), 200)
})
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })

/** A title on two servers is listed twice: say which server each is on. */
const serverName = (id?: string) => (!id ? '' : id.startsWith('plex') ? 'Plex' : id.startsWith('jellyfin') ? 'Jellyfin'
  : id.startsWith('emby') ? 'Emby' : id.startsWith('silo') ? 'Silo' : id)
const twice = (t: PickedTitle) => results.value.filter(r => r.title === t.title && r.year === t.year && r.kind === t.kind).length > 1
const choose = (t: PickedTitle) => {
  emit('pick', t)
  q.value = ''
  results.value = []
  open.value = false
}
const onKey = (e: KeyboardEvent) => {
  if (e.key === 'ArrowDown') { e.preventDefault(); active.value = Math.min(results.value.length - 1, active.value + 1) }
  else if (e.key === 'ArrowUp') { e.preventDefault(); active.value = Math.max(0, active.value - 1) }
  else if (e.key === 'Enter' && results.value[active.value]) { e.preventDefault(); choose(results.value[active.value]!) }
  else if (e.key === 'Escape' && open.value) { e.stopPropagation(); open.value = false }
}
</script>

<template>
  <div class="tp" @focusout="(e: FocusEvent) => { if (!(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) open = false }">
    <input v-model="q" type="search" class="tp-input" :placeholder="placeholder || 'Search your movies and shows'"
      role="combobox" :aria-expanded="open && !!q" aria-autocomplete="list" @keydown="onKey" @focus="open = true" />
    <ul v-if="open && q.trim()" class="tp-list" role="listbox">
      <li v-if="loading && !results.length" class="tp-empty">Searching...</li>
      <li v-else-if="!results.length" class="tp-empty">No {{ kind === 'show' ? 'show' : kind === 'movie' ? 'movie' : 'title' }} with "{{ q.trim() }}" in your libraries</li>
      <li v-for="(t, i) in results" :key="t.rating_key" role="option" :aria-selected="i === active">
        <button type="button" class="tp-item" :class="{ on: i === active }" @mousedown.prevent @click="choose(t)">
          <span class="tp-title">{{ t.title }}</span>
          <span class="tp-meta">{{ t.year || '' }} {{ t.kind === 'show' ? 'Show' : 'Movie' }}<template v-if="twice(t)"> · {{ serverName(t.server_id) }}</template></span>
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.tp { position: relative; min-width: 0; }
.tp-input { width: 100%; padding: 0.4rem 0.6rem; min-height: 32px; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-small); font-family: inherit; color-scheme: dark; }
.tp-list { position: absolute; z-index: 5; top: calc(100% + 4px); left: 0; right: 0; margin: 0; padding: 0.25rem; list-style: none; max-height: 260px; overflow-y: auto; background: var(--surface, #1a1f2e); border: 1px solid var(--border, #2a2f3e); border-radius: 8px; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.4); }
.tp-empty { padding: 0.5rem 0.6rem; font-size: var(--fs-meta); color: var(--text-secondary, #9aa4b2); }
.tp-item { display: flex; width: 100%; justify-content: space-between; gap: 0.75rem; padding: 0.45rem 0.6rem; border: none; border-radius: 6px; background: none; color: var(--text-primary, #fff); font-size: var(--fs-small); text-align: left; cursor: pointer; }
.tp-item.on, .tp-item:hover { background: rgba(61, 214, 183, 0.12); }
.tp-title { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tp-meta { flex-shrink: 0; font-size: var(--fs-caption); color: var(--text-secondary, #9aa4b2); }
:root[data-theme='light'] .tp-input { color-scheme: light; background: rgba(0, 0, 0, 0.03); }
</style>
