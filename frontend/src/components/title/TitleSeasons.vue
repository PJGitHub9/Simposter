<script setup lang="ts">
// A show's season posters as they are on one server, with the creator each
// poster and its season's title cards follow. A click shows it big.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { getApiBase } from '@/services/apiBase'
import { pieceTag } from '@/services/titleWindow'
import type { FollowRow } from '@/services/mediuxFollow'

export interface SeasonCards { season: number; total: number; following: Record<string, number>; made: number }

const props = defineProps<{
  copy: { server_id: string; rating_key: string } | null
  rows: FollowRow[]
  cards: SeasonCards[]
  selected: number | null
  busy?: boolean
  /** Changes after a send, so the pictures are read again. */
  stamp: string
}>()
const emit = defineEmits<{ (e: 'select', s: { index: number; key: string } | null): void; (e: 'stop' | 'again', r: FollowRow): void; (e: 'edit'): void }>()

interface Season { key: string; index: number; v?: number }
const list = ref<Season[]>([])
const listServer = ref('')   // whose seasons these are: ids differ per server
const loading = ref(false)
const error = ref(false)
const broken = ref<Set<string>>(new Set())
let seq = 0
async function load() {
  const c = props.copy
  const mine = ++seq
  broken.value = new Set()
  error.value = false
  if (!c) { list.value = []; return }
  loading.value = true
  try {
    const res = await fetch(`${getApiBase()}/api/tv-show/${encodeURIComponent(c.rating_key)}/seasons`)
    if (!res.ok) throw new Error()
    const got = ((await res.json()).seasons || []) as Season[]
    if (mine === seq) { list.value = [...got].sort((a, b) => a.index - b.index); listServer.value = c.server_id }
  } catch {
    if (mine === seq) { list.value = []; error.value = true }
  } finally {
    if (mine === seq) loading.value = false
  }
}
watch(() => `${props.copy?.server_id}:${props.copy?.rating_key}:${props.stamp}`, load, { immediate: true })
onBeforeUnmount(() => { seq++ })

const label = (i: number) => (i === 0 ? 'Specials' : `Season ${i}`)
const tiles = computed(() => {
  // A followed season the server doesn't list still shows, without a picture.
  const all = [...list.value, ...props.rows.filter(r => !loading.value && !list.value.some(s => s.index === r.season_index)).map((r): Season => ({ key: '', index: r.season_index }))]
  return all.sort((a, b) => a.index - b.index).map(s => {
    const row = props.rows.find(r => r.season_index === s.index)
    const c = props.cards.find(x => x.season === s.index)
    const who = Object.entries(c?.following || {}).sort((a, b) => b[1] - a[1])
    const n = who.reduce((a, b) => a + b[1], 0)
    return {
      ...s, row, tag: pieceTag(row),
      src: s.key && props.copy && props.copy.server_id === listServer.value ? `${getApiBase()}/api/movie/${encodeURIComponent(s.key)}/poster?thumb=1&server_id=${encodeURIComponent(props.copy.server_id)}&v=${s.v || encodeURIComponent(props.stamp)}` : '',
      cards: !c?.total ? null : {
        on: n > 0,
        text: n ? `${who.length > 1 ? `${who.length} creators` : who[0]![0]} ${n}/${c.total}` : c.made ? `Made here ${c.made}/${c.total}` : 'Not followed',
        tip: [...who.map(([w, k]) => `${k} of ${c.total} title cards follow ${w}`), c.made ? `${c.made} made in Simposter` : ''].filter(Boolean).join('\n') || 'No title card follows a creator.',
      },
    }
  })
})
const LIMIT = 12
const all = ref(false)
watch(() => props.copy?.rating_key, () => { all.value = false })
// A few pictures at a time: a browser keeps six connections to a site, and a
// server that makes its first pictures slowly would hold up every click.
const AT_ONCE = 3
const done = ref<Set<string>>(new Set())
function settle(src: string, ok: boolean) {
  if (!done.value.has(src)) done.value = new Set(done.value).add(src)
  if (!ok) broken.value = new Set(broken.value).add(src)
}
const asked = computed(() => {
  const out = new Set<string>()
  let open = 0
  for (const t of shown.value) {
    if (!t.src) continue
    if (done.value.has(t.src)) out.add(t.src)
    else if (open < AT_ONCE) { open++; out.add(t.src) }
  }
  return out
})
const shown = computed(() => (all.value ? tiles.value : tiles.value.slice(0, LIMIT)))
</script>

<template>
  <SectionCard title="Season posters">
    <template #actions><UiButton size="sm" @click="emit('edit')">Edit season posters</UiButton></template>
    <LoadingBlock v-if="loading && !list.length" label="Loading the seasons" :count="2" />
    <p v-else-if="!tiles.length" class="ts-note">{{ error ? "Couldn't read the seasons from this server." : 'No seasons on this server.' }} <UiButton v-if="error" size="sm" @click="load">Try again</UiButton></p>
    <ul v-else class="ts">
      <li v-for="t in shown" :key="t.index" :class="{ on: selected === t.index }">
        <button type="button" class="ts-pic silo-cut" :aria-pressed="selected === t.index" :disabled="!t.key"
          :aria-label="`Show the ${label(t.index)} poster big`" @click="emit('select', selected === t.index ? null : { index: t.index, key: t.key })">
          <img v-if="asked.has(t.src) && !broken.has(t.src)" :key="t.src" :src="t.src" alt="" @load="settle(t.src, true)" @error="settle(t.src, false)" />
          <span v-else-if="t.src && !broken.has(t.src)" aria-hidden="true"></span>
          <span v-else>{{ t.key ? 'No poster' : 'Not on this server' }}</span>
        </button>
        <strong>{{ label(t.index) }}</strong>
        <dl>
          <div :title="t.tag.kind === 'own' ? 'This poster follows no creator.' : t.tag.text"><dt>Poster</dt>
            <dd :class="{ follow: t.tag.kind === 'following', warn: t.tag.kind === 'gone' }">{{ t.tag.kind === 'following' ? t.row?.creator || 'a creator' : t.tag.kind === 'gone' ? 'Creator removed it' : t.tag.kind === 'dropped' ? 'Stopped' : 'Not followed' }}</dd></div>
          <div v-if="t.cards" :title="t.cards.tip"><dt>Cards</dt><dd :class="{ follow: t.cards.on }">{{ t.cards.text }}</dd></div>
        </dl>
        <UiButton v-if="t.row?.status === 'following'" size="sm" :disabled="busy" :aria-label="`Stop following the ${label(t.index)} poster`" @click="emit('stop', t.row)">Stop following</UiButton>
        <UiButton v-else-if="t.row?.status === 'dropped'" size="sm" :disabled="busy" :title="`Send ${t.row.creator || 'the creator'}'s poster again and follow it`" @click="emit('again', t.row)">Follow again</UiButton>
      </li>
    </ul>
    <UiButton v-if="tiles.length > LIMIT" size="sm" variant="ghost" @click="all = !all">{{ all ? 'Show fewer' : `Show all ${tiles.length}` }}</UiButton>
  </SectionCard>
</template>

<style scoped>
.ts { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(132px, 1fr)); gap: var(--space-4) var(--space-3); }
.ts li { display: flex; flex-direction: column; gap: 6px; min-width: 0; font-size: var(--fs-small); }
.ts-pic { display: flex; align-items: center; justify-content: center; width: 100%; aspect-ratio: 2 / 3; padding: 0; overflow: hidden; border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--surface-strong); color: var(--text-secondary); font: inherit; cursor: pointer; }
.ts-pic:disabled { cursor: default; }
.ts-pic img { width: 100%; height: 100%; object-fit: cover; display: block; }
.ts li.on .ts-pic { outline: 2px solid var(--accent); outline-offset: 2px; }
.ts strong { font-weight: 600; color: var(--text-primary); }
.ts dl { margin: 0; flex: 1; font-size: var(--fs-meta); }
.ts dl > div { display: grid; grid-template-columns: 42px minmax(0, 1fr); gap: 4px; }
.ts dt { color: var(--text-secondary); }
.ts dd { margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-secondary); }
.ts dd.follow { color: var(--accent); }
.ts dd.warn { color: var(--warning); }
.ts-note { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); }
:root[data-theme='light'] .ts dd.follow { color: color-mix(in srgb, var(--accent) 75%, black); }
@media (max-width: 560px) { .ts { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
