<script setup lang="ts">
// Episode title cards in the TV title window (v1.9.24). One season at a time:
// each episode on your servers as a 16:9 card with what's there now. With a
// MediUX set that has title cards chosen (After import), each card shows the
// set's card with the current one in the corner and a tick; Import sends the
// ticked ones to every server that has the show (Plex, Jellyfin, Emby) and
// follows them, so a creator's later changes arrive on their own.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { stopFollowing, type FollowTitle } from '@/services/mediuxFollow'
import ThumbArtDesigner from '@/components/ThumbArtDesigner.vue'
import { getApiBase } from '@/services/apiBase'
import {
  getServerTitleCards, getSetTitleCards, refreshTitleCard, startTitleCardDesign, startTitleCardImport, titleCardJob, titleCardThumbUrl,
  type MediuxSetSummary, type ServerEpisode, type ServerTitleCards, type SetTitleCards,
} from '@/services/titleWindow'
import { confirmDialog } from '@/composables/useConfirm'

const props = defineProps<{
  title: FollowTitle
  showTitle: string
  sets: MediuxSetSummary[]
  chosen: MediuxSetSummary | null
  previewing: boolean
  /** The title window's "Title cards with overlays" choice (pr-116 edits): a
   * title card preset id, '' for none, undefined for the show's own choice. */
  cardOverlay?: string
  /** The Title cards tab is open: load each set's pictures. */
  active?: boolean
  badge?: (s: MediuxSetSummary) => string
}>()
const emit = defineEmits<{ (e: 'pick', setId: string): void; (e: 'now'): void; (e: 'update:cardOverlay', id: string): void }>()

const server = ref<ServerTitleCards | null>(null)
const loadError = ref('')
const loading = ref(true)
const season = ref<number | null>(null)
const setCards = ref<SetTitleCards | null>(null)
const setLoading = ref(false)
const ticked = ref<Set<string>>(new Set())
const running = ref(false)
// Waiting behind other shows' title card imports (v1.9.63): how many are ahead.
const ahead = ref(0)
const myKey = computed(() => `tv:${props.title.tmdb_id}`)
const done = ref(0)
const total = ref(0)
const message = ref('')
const messageIsError = ref(false)
let stamp = Date.now()
let timer: number | undefined

const k = (s: number, e: number) => `${s}:${e}`
const label = (s: number) => (s === 0 ? 'Specials' : `Season ${s}`)

const setsWithCards = computed(() => props.sets.filter(s => s.title_cards && Object.keys(s.title_cards).length))
const chosenHasCards = computed(() => !!props.chosen?.title_cards && Object.keys(props.chosen.title_cards).length > 0)
const showPreview = computed(() => props.previewing && chosenHasCards.value && !!setCards.value)

const seasons = computed(() => server.value?.seasons || [])
const current = computed(() => seasons.value.find(s => s.season === season.value) || null)

// The set's card for an episode, by "season:episode".
const setCardMap = computed(() => {
  const m = new Map<string, string>()
  for (const s of setCards.value?.seasons || []) for (const e of s.episodes) m.set(k(s.season, e.episode), e.thumb)
  return m
})
// Episodes on your servers that the set has a card for.
const importable = computed(() => {
  const out: string[] = []
  for (const s of seasons.value) for (const e of s.episodes) if (setCardMap.value.has(k(s.season, e.episode))) out.push(k(s.season, e.episode))
  return out
})
const tickedCount = computed(() => importable.value.filter(x => ticked.value.has(x)).length)
const followCount = computed(() => Object.values(server.value?.follows || {}).filter(f => f.status === 'following').length)
const followCreators = computed(() => [...new Set(Object.values(server.value?.follows || {})
  .filter(f => f.status === 'following').map(f => f.creator || 'a creator'))])

function nowThumb(ep: ServerEpisode): string | null {
  const own = ep.keys[props.title.server_id]
  const sid = own ? props.title.server_id : Object.keys(ep.keys)[0]
  if (!sid) return null
  return titleCardThumbUrl(sid, ep.keys[sid] as string, stamp)
}
const failed = ref<Set<string>>(new Set())
function onThumbError(key: string) {
  failed.value = new Set(failed.value).add(key)
}

// Where each card came from (v1.9.120), so a followed set card stands out
// from one made in Simposter and the server's own image.
function followTag(s: number, ep: ServerEpisode): { text: string; kind: string; tip: string } {
  const f = server.value?.follows[k(s, ep.episode)]
  const who = f?.creator || 'a creator'
  const src = ep.source || (f?.status === 'following' ? 'set' : f?.status === 'gone' ? 'gone' : '')
  if (src === 'set') return { text: `Following ${who}`, kind: 'following',
    tip: `From ${who}'s MediUX set${f?.set_id ? ` #${f.set_id}` : ''}. Updates when they change it.` }
  if (src === 'gone') return { text: 'Creator removed it', kind: 'gone', tip: `${who} removed this card from the set; the last one stays.` }
  if (src === 'made_pending') {
    const by = server.value?.upgrade_from || 'the creator'
    return { text: 'Made in Simposter · pending set upgrade', kind: 'made',
      tip: `${by}'s set has no card for this episode yet. When ${by} adds one, Simposter sends it and follows it.` }
  }
  if (src === 'made') return { text: 'Made in Simposter', kind: 'made', tip: 'Made with a title card design or the designer. Not followed.' }
  if (src === 'unfollowed') return { text: f?.creator ? `${f.creator}'s, not followed` : 'Not followed', kind: 'own',
    tip: 'A set card you stopped following. It stays as it is.' }
  if (src === 'server') return { text: "Server's own", kind: 'own', tip: 'The image your server has. Simposter never sent this one.' }
  return { text: '', kind: '', tip: '' }
}
function isFollowed(s: number, ep: ServerEpisode): boolean {
  return followTag(s, ep).kind === 'following'
}

function toggle(key: string) {
  if (!setCardMap.value.has(key)) return
  const next = new Set(ticked.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  ticked.value = next
}
function tickSeason(on: boolean) {
  const next = new Set(ticked.value)
  for (const e of current.value?.episodes || []) {
    const key = k(current.value!.season, e.episode)
    if (!setCardMap.value.has(key)) continue
    if (on) next.add(key)
    else next.delete(key)
  }
  ticked.value = next
}

function say(text: string, isError = false) {
  message.value = text
  messageIsError.value = isError
}

async function loadServer() {
  loadError.value = ''
  try {
    server.value = await getServerTitleCards(props.title)
    stamp = Date.now()
    failed.value = new Set()
    if (season.value === null || !server.value.seasons.some(s => s.season === season.value)) {
      const first = server.value.seasons.find(s => s.season > 0) || server.value.seasons[0]
      season.value = first ? first.season : null
    }
  } catch (e) {
    loadError.value = `Couldn't list the episodes: ${(e as Error).message}`
  } finally {
    loading.value = false
  }
}

// Every set's own cards, so each set shows what it looks like before you pick it.
const setCache = ref<Record<string, SetTitleCards>>({})
async function fetchSet(id: string): Promise<SetTitleCards> {
  const have = setCache.value[id]
  if (have) return have
  const got = await getSetTitleCards(props.title.tmdb_id!, id)
  setCache.value = { ...setCache.value, [id]: got }
  return got
}
let samplesFor = ''
watch(() => [props.active, setsWithCards.value.map(s => s.set_id).join()] as const, async ([active, ids]) => {
  if (!active || !ids || samplesFor === ids || !props.title.tmdb_id) return
  samplesFor = ids
  const queue = ids.split(',')
  await Promise.all([0, 1, 2].map(async () => {
    for (let id = queue.shift(); id; id = queue.shift()) await fetchSet(id).catch(() => null)
  }))
}, { immediate: true })
function samples(s: MediuxSetSummary): string[] {
  const all = setCache.value[s.set_id]?.seasons || []
  const here = all.find(x => x.season === season.value)?.episodes || []
  const rest = all.filter(x => x.season !== season.value).flatMap(x => x.episodes)
  const out = [...here, ...rest].slice(0, 4).map(e => e.thumb)
  return out.length ? out : s.title_card_cover ? [s.title_card_cover] : []
}
// Following here means its title cards, not its poster.
const cardBadge = (s: MediuxSetSummary) => {
  if (followSets.value.includes(String(s.set_id))) return 'Following'
  const b = props.badge?.(s) || ''
  return b === 'Following' ? '' : b
}
const cardCount = (s: MediuxSetSummary) => Object.values(s.title_cards || {}).reduce((a, b) => a + b, 0)
function inSeason(s: MediuxSetSummary): string {
  const n = s.title_cards?.[String(season.value)] || 0
  const of = current.value?.episodes.length || 0
  return `${n} of ${of} in ${label(season.value ?? 1).toLowerCase()}`
}

async function loadSetCards() {
  setCards.value = null
  if (!props.chosen || !chosenHasCards.value || !props.title.tmdb_id) return
  setLoading.value = true
  try {
    const id = props.chosen.set_id
    const got = await fetchSet(id)
    if (props.chosen?.set_id !== id) return
    setCards.value = got
    ticked.value = new Set(importable.value)
  } catch (e) {
    say(`Couldn't load the set's title cards: ${(e as Error).message}`, true)
  } finally {
    setLoading.value = false
  }
}

async function poll() {
  try {
    const st = await titleCardJob()
    const place = (st.queued || []).findIndex(q => q.title_key === myKey.value)
    const mineNow = st.running && st.title_key === myKey.value
    ahead.value = place >= 0 ? place + 1 : 0
    if (mineNow) {
      done.value = st.done
      total.value = st.total
    }
    if (!mineNow && place < 0) {
      window.clearInterval(timer)
      running.value = false
      ahead.value = 0
      const r = st.results?.[myKey.value] ?? (st.title_key === myKey.value ? st.result : null)
      if (r) {
        const parts = [`${r.preset_id ? 'Made and sent' : 'Sent'} ${r.sent} title card${r.sent === 1 ? '' : 's'}.`]
        if (r.missing) parts.push(`${r.missing} ${r.missing === 1 ? 'is for an episode' : 'are for episodes'} not on your servers.`)
        if (r.errors.length) parts.push(`Problems: ${r.errors.slice(0, 3).join('; ')}${r.errors.length > 3 ? '…' : ''}`)
        say(parts.join(' '), !r.sent && r.errors.length > 0)
      }
      await loadServer()
    }
  } catch { /* next tick */ }
}

async function doImport(): Promise<number | null> {
  if (!props.chosen || running.value || !tickedCount.value) return null
  say('')
  const all = tickedCount.value === importable.value.length
  const pairs = importable.value.filter(x => ticked.value.has(x)).map(x => x.split(':').map(Number) as [number, number])
  try {
    const queued = await startTitleCardImport(props.title, props.chosen.set_id, all ? null : pairs, props.cardOverlay)
    running.value = true
    ahead.value = queued
    done.value = 0
    total.value = pairs.length
    timer = window.setInterval(poll, 1500)
    return queued
  } catch (e) {
    say(`Couldn't start: ${(e as Error).message}`, true)
    return null
  }
}

// The button here asks first; the title page's "Import" asks for itself and calls doImport.
async function confirmImport() {
  if (!props.chosen || running.value || !tickedCount.value) return
  const set = props.chosen.set_id
  const n = tickedCount.value
  const ok = await confirmDialog({
    title: 'Send title cards?',
    message: `Send ${n} title card${n === 1 ? '' : 's'} from ${props.chosen.creator || 'this set'} to ${server.value?.servers.map(x => x.label).join(', ') || 'your servers'} and follow them.`,
    confirmLabel: 'Send',
  })
  if (ok && props.chosen?.set_id === set) await doImport()
}

async function stopAll() {
  if (running.value) return
  const title = props.title
  const ok = await confirmDialog({
    title: 'Stop following title cards for this show?',
    message: 'The cards stay as they are.',
    confirmLabel: 'Stop following',
  })
  if (!ok) return
  try {
    const n = await stopFollowing(title, 'title_card', null)
    say(`Stopped following ${n} title card${n === 1 ? '' : 's'}.`)
    await loadServer()
  } catch (e) {
    say(`Couldn't stop following: ${(e as Error).message}`, true)
  }
}

// ---- Make title cards with a title card preset (v1.9.86) ----
const cardPresets = ref<{ id: string; name?: string }[]>([])
const cardPreset = ref('')
const cardScope = ref<'season' | 'all'>('season')
const designerOpen = ref(false)
// Clicking an episode's card opens the designer on it, with Send (v1.9.88).
const designerEpisode = ref<[number, number] | null>(null)
function openEpisode(s: number, e: number) {
  designerEpisode.value = [s, e]
  designerOpen.value = true
}
function openDesigner() {
  designerEpisode.value = null
  designerOpen.value = true
}
const sendTarget = computed(() => props.title.tmdb_id
  ? { server_id: props.title.server_id, library_id: props.title.library_id, tmdb_id: props.title.tmdb_id, tvdb_id: props.title.tvdb_id ?? null }
  : null)
async function loadCardPresets(select?: string) {
  try {
    const res = await fetch(`${getApiBase()}/api/presets?include_thumb=1`)
    const d = res.ok ? await res.json() : {}
    cardPresets.value = d?.titlecard?.presets || []
    const want = select || cardPreset.value
    cardPreset.value = cardPresets.value.some(p => p.id === want) ? want : (cardPresets.value[0]?.id || '')
  } catch { cardPresets.value = [] }
}
const scopePairs = computed<[number, number][] | null>(() => {
  if (cardScope.value === 'all') return null
  return (current.value?.episodes || []).map(e => [current.value!.season, e.episode] as [number, number])
})
const scopeCount = computed(() => scopePairs.value
  ? scopePairs.value.length
  : seasons.value.reduce((n, s) => n + s.episodes.length, 0))
async function doDesign() {
  if (running.value || !cardPreset.value || !scopeCount.value) return
  const name = cardPresets.value.find(p => p.id === cardPreset.value)?.name || cardPreset.value
  const where = cardScope.value === 'all' ? 'every episode on your servers' : `${label(season.value ?? 1).toLowerCase()} (${scopeCount.value} episode${scopeCount.value === 1 ? '' : 's'})`
  const extra = followCount.value ? ' MediUX title cards followed for these episodes stop being followed.' : ''
  // As shown when asked: the season or preset can change while the dialog is open.
  const title = props.title
  const preset = cardPreset.value
  const pairs = scopePairs.value
  const count = scopeCount.value
  const ok = await confirmDialog({
    title: 'Make and send title cards?',
    message: `Make title cards with "${name}" for ${where} and send them to every server that has ${props.showTitle}.${extra}`,
    confirmLabel: 'Make and send',
    danger: true,
  })
  if (!ok || running.value) return
  say('')
  try {
    const queued = await startTitleCardDesign(title, preset, pairs)
    running.value = true
    ahead.value = queued
    done.value = 0
    total.value = count
    timer = window.setInterval(poll, 1500)
  } catch (e) {
    say(`Couldn't start: ${(e as Error).message}`, true)
  }
}
const designItem = computed(() => props.title.tmdb_id
  ? { key: String(props.title.tmdb_id), title: props.showTitle, mediaType: 'tv-show' as const, tmdb_id: props.title.tmdb_id }
  : null)
function onDesignerSaved(id: string) { loadCardPresets(id) }

// The refresh button on each card (pr-116 edits): the newest card where
// Simposter can bring one in (a followed set's card, or one made with a
// preset); the server's own image is read again, with its overlays checked.
const refreshing = ref<Set<string>>(new Set())
async function refreshCard(s: number, e: number) {
  const key = k(s, e)
  if (refreshing.value.has(key) || running.value) return
  refreshing.value = new Set(refreshing.value).add(key)
  say('')
  try {
    const r = await refreshTitleCard(props.title, s, e)
    say(`S${s}E${e}: ${r.text}`)
    await loadServer()
  } catch (err) {
    say(`Couldn't refresh S${s}E${e}: ${(err as Error).message}`, true)
  } finally {
    const next = new Set(refreshing.value)
    next.delete(key)
    refreshing.value = next
  }
}
function refreshTip(s: number, ep: ServerEpisode): string {
  const kind = followTag(s, ep).kind
  if (kind === 'following') return "Bring in the creator's newest card"
  if (kind === 'made') return 'Make this card again with its design'
  return "Read this card from your server again and check its overlays"
}

// The show's MediUX title card overlays, for the title window's import bar.
const cardOverlayDefault = computed(() => server.value?.card_overlay_preset_id ?? null)
const cardOverlayPresets = computed(() => server.value?.card_overlay_presets ?? [])

// The title window's Import + follow starts the same import (v1.9.62).
const followSets = computed(() => [...new Set(Object.values(server.value?.follows || {}).filter(f => f.status === 'following').map(f => String(f.set_id)))])
const followCounts = computed(() => {
  const out: Record<string, number> = {}
  for (const f of Object.values(server.value?.follows || {})) if (f.status === 'following') out[f.creator || 'Unknown creator'] = (out[f.creator || 'Unknown creator'] || 0) + 1
  return out
})
// Per season, who the cards follow: for the Poster tab's overview.
const overview = computed(() => seasons.value.map(s => {
  const following: Record<string, number> = {}
  let made = 0
  for (const e of s.episodes) {
    const f = server.value?.follows[k(s.season, e.episode)]
    if (isFollowed(s.season, e)) following[f?.creator || 'a creator'] = (following[f?.creator || 'a creator'] || 0) + 1
    else if (followTag(s.season, e).kind === 'made') made++
  }
  return { season: s.season, total: s.episodes.length, following, made }
}))
defineExpose({ overview, loadError, followSets, followCounts, doImport, tickedCount, running, setLoading, cardOverlayDefault, cardOverlayPresets, loaded: computed(() => !!server.value) })

watch(() => props.chosen?.set_id, loadSetCards)
onMounted(async () => {
  loadCardPresets()
  await loadServer()
  await loadSetCards()
  // An import started before the window was reopened.
  try {
    const st = await titleCardJob()
    const place = (st.queued || []).findIndex(q => q.title_key === myKey.value)
    if ((st.running && st.title_key === myKey.value) || place >= 0) {
      running.value = true
      ahead.value = place >= 0 ? place + 1 : 0
      done.value = st.done
      total.value = st.total
      timer = window.setInterval(poll, 1500)
    }
  } catch { /* ignore */ }
})
onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <section class="tc" aria-label="Title cards">
    <div class="tc-head">
      <h3 class="tc-h">Title cards <span v-if="followCount" class="tc-count">{{ followCount }} following</span></h3>
      <div v-if="seasons.length > 1" class="tc-chips" role="group" aria-label="Season">
        <button v-for="s in seasons" :key="s.season" type="button" class="tc-chip" :class="{ on: season === s.season }"
          :aria-pressed="season === s.season" @click="season = s.season">{{ s.season === 0 ? 'Specials' : `S${s.season}` }}</button>
      </div>
    </div>

    <p v-if="loading" class="tc-note">Listing episodes…</p>
    <p v-else-if="loadError" class="tc-note tc-warn">{{ loadError }}</p>
    <template v-else-if="server">
      <p v-if="!server.servers.length" class="tc-note">
        Title cards go to Plex, Jellyfin and Emby; {{ server.errors.length ? `couldn't list this show's episodes (${server.errors.join('; ')})` : 'none of them has this show' }}.
      </p>
      <template v-else>
        <div class="tc-sources" :class="{ 'tc-only-own': !setsWithCards.length }" aria-label="Where the title cards come from">
          <button v-for="s in setsWithCards" :key="s.set_id" type="button" class="tc-source" :class="{ on: showPreview && chosen?.set_id === s.set_id }"
            :aria-pressed="showPreview && chosen?.set_id === s.set_id" @click="emit('pick', s.set_id)">
            <span class="tc-mosaic" :class="{ one: samples(s).length < 4 }">
              <img v-for="(src, i) in samples(s).slice(0, samples(s).length < 4 ? 1 : 4)" :key="i" :src="src" alt="" loading="lazy" referrerpolicy="no-referrer" />
              <span v-if="cardBadge(s)" class="tc-source-badge">{{ cardBadge(s) }}</span>
            </span>
            <strong>{{ s.creator || 'Set ' + s.set_id }}</strong>
            <span class="tc-source-sub">{{ cardCount(s) }} card{{ cardCount(s) === 1 ? '' : 's' }}<template v-if="current"> · {{ inSeason(s) }}</template></span>
          </button>
          <div class="tc-source tc-own">
            <strong>Make your own</strong>
            <span class="tc-source-sub">{{ setsWithCards.length ? 'With one of your title card designs' : 'No MediUX title cards found. Use one of your designs.' }}</span>
            <template v-if="cardPresets.length">
              <select v-model="cardPreset" aria-label="Title card design" :disabled="running">
                <option v-for="p in cardPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
              </select>
              <select v-model="cardScope" aria-label="Which episodes" :disabled="running">
                <option value="season">{{ label(season ?? 1) }}</option>
                <option value="all">All seasons</option>
              </select>
            </template>
            <div class="tc-own-go">
              <button v-if="cardPresets.length" type="button" class="tc-btn" :disabled="running || !cardPreset || !scopeCount" @click="doDesign">
                Make {{ scopeCount }} card{{ scopeCount === 1 ? '' : 's' }}
              </button>
              <button type="button" class="tc-btn" :disabled="!designItem" @click="openDesigner">Edit design</button>
            </div>
          </div>
        </div>

        <div class="tc-bar">
          <h4 class="tc-h">{{ showPreview && chosen ? `${chosen.creator || 'This set'}'s cards` : 'On your server now' }}</h4>
          <template v-if="showPreview">
            <span class="tc-note">{{ tickedCount }} of {{ importable.length }} ticked</span>
            <button type="button" class="tc-link" @click="tickSeason(true)">Tick season</button>
            <button type="button" class="tc-link" @click="tickSeason(false)">Untick season</button>
          </template>
          <span v-else-if="chosen && chosenHasCards && setLoading" class="tc-note">Loading {{ chosen.creator }}'s title cards…</span>
          <div class="tc-bar-go">
            <label v-if="showPreview && cardOverlayPresets.length" class="tc-ov">
              Overlays on the title cards
              <select :value="cardOverlay || ''" :disabled="running" @change="emit('update:cardOverlay', ($event.target as HTMLSelectElement).value)">
                <option value="">None</option>
                <option v-for="p in cardOverlayPresets" :key="p.id" :value="p.id">{{ p.name }}</option>
              </select>
            </label>
            <button v-if="showPreview" type="button" class="tc-btn" @click="emit('now')">Cancel</button>
            <button v-if="followCount && !showPreview" type="button" class="tc-btn" :disabled="running" @click="stopAll"
              :title="`Following ${followCreators.join(', ')}`">Stop following title cards</button>
            <button v-if="running || showPreview" type="button" class="tc-btn tc-primary" :disabled="running || !tickedCount || setLoading"
              title="Imported cards follow the set and update when the creator changes them" @click="confirmImport">
              <template v-if="running && ahead">Queued, {{ ahead }} ahead</template>
              <template v-else-if="running">Sending {{ done }} of {{ total }}</template>
              <template v-else>Import {{ tickedCount }} title card{{ tickedCount === 1 ? '' : 's' }}</template>
            </button>
          </div>
        </div>
        <p v-if="message" class="tc-note" :class="{ 'tc-warn': messageIsError }" role="status">{{ message }}</p>
        <p v-if="server.not_supported.length" class="tc-note tc-sub">Silo doesn't take title cards; its copy is left alone.</p>

        <ul v-if="current" class="tc-grid">
          <li v-for="ep in current.episodes" :key="ep.episode" class="tc-item">
            <button v-if="showPreview" type="button" class="tc-card tc-card-btn"
              :class="setCardMap.has(k(current.season, ep.episode)) ? (ticked.has(k(current.season, ep.episode)) ? 'tc-on' : 'tc-off') : 'tc-none'"
              :disabled="!setCardMap.has(k(current.season, ep.episode)) || running"
              :aria-pressed="ticked.has(k(current.season, ep.episode))"
              @click="toggle(k(current.season, ep.episode))">
              <img v-if="setCardMap.has(k(current.season, ep.episode))" :src="setCardMap.get(k(current.season, ep.episode))" alt="" loading="lazy" referrerpolicy="no-referrer" />
              <img v-else-if="nowThumb(ep) && !failed.has(k(current.season, ep.episode))" :src="nowThumb(ep) as string" alt="" loading="lazy"
                @error="onThumbError(k(current.season, ep.episode))" />
              <span v-if="setCardMap.has(k(current.season, ep.episode))" class="tc-now">
                <img v-if="nowThumb(ep) && !failed.has(k(current.season, ep.episode))" :src="nowThumb(ep) as string" alt="" loading="lazy"
                  @error="onThumbError(k(current.season, ep.episode))" />
                <em>{{ nowThumb(ep) && !failed.has(k(current.season, ep.episode)) ? 'Now' : 'Now: none' }}</em>
              </span>
              <span v-if="setCardMap.has(k(current.season, ep.episode))" class="tc-tick" aria-hidden="true">{{ ticked.has(k(current.season, ep.episode)) ? '✓' : '' }}</span>
            </button>
            <button v-else type="button" class="tc-card tc-card-btn tc-edit" :disabled="!designItem || running"
              :title="`Edit and send the S${current.season}E${ep.episode} title card by hand`"
              @click="openEpisode(current.season, ep.episode)">
              <img v-if="nowThumb(ep) && !failed.has(k(current.season, ep.episode))" :src="nowThumb(ep) as string" alt="" loading="lazy"
                @error="onThumbError(k(current.season, ep.episode))" />
              <span v-else class="tc-empty">No image</span>
              <span v-if="isFollowed(current.season, ep)" class="tc-badge" :title="followTag(current.season, ep).tip">
                <svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 21v-5h5"/><path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5"/></svg>
                Set followed
              </span>
              <span class="tc-edit-tag" aria-hidden="true">Edit</span>
            </button>
            <button v-if="!showPreview" type="button" class="tc-refresh" :class="{ spin: refreshing.has(k(current.season, ep.episode)) }"
              :disabled="running || refreshing.has(k(current.season, ep.episode))"
              :title="refreshTip(current.season, ep)" :aria-label="`Refresh the S${current.season}E${ep.episode} title card`"
              @click.stop="refreshCard(current.season, ep.episode)">
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 21v-5h5"/><path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5"/></svg>
            </button>
            <div class="tc-meta">
              <span class="tc-ep" :title="ep.title">E{{ ep.episode }}<template v-if="ep.title"> · {{ ep.title }}</template></span>
              <span v-if="showPreview" class="tc-tag" :class="{ 'tc-tag-on': ticked.has(k(current.season, ep.episode)) }">
                {{ !setCardMap.has(k(current.season, ep.episode)) ? 'Not in this set, stays' : ticked.has(k(current.season, ep.episode)) ? 'Will import' : 'Not ticked' }}
              </span>
              <span v-else-if="followTag(current.season, ep).text" class="tc-tag" :class="'tc-tag-' + followTag(current.season, ep).kind"
                :title="followTag(current.season, ep).tip">
                {{ followTag(current.season, ep).text }}
              </span>
              <span v-if="!showPreview && ep.changed_on?.length" class="tc-tag tc-tag-gone"
                :title="'The card on ' + ep.changed_on.join(', ') + ' is not the one Simposter sent. Import again to put it back.'">
                Changed on {{ ep.changed_on.join(', ') }}
              </span>
            </div>
          </li>
        </ul>
        <p v-else class="tc-note">No episodes found on your servers.</p>

      </template>
    </template>
    <ThumbArtDesigner v-if="designerOpen" kind="titlecard" :preset-id="cardPreset || null" :item="designItem"
      :send-to="sendTarget" :start-episode="designerEpisode"
      @close="designerOpen = false" @saved="onDesignerSaved" @sent="loadServer" />
  </section>
</template>

<style scoped>
.tc-design { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 6px; padding-top: 10px; border-top: 1px solid rgba(255, 255, 255, 0.06); }
.tc-design-label { font-size: var(--fs-small); color: var(--text-secondary); margin-right: 4px; }
.tc-design select { padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-small); }
.tc { margin-top: 18px; display: flex; flex-direction: column; gap: 8px; }
.tc-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.tc-h { margin: 0; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); display: flex; align-items: baseline; gap: 8px; }
.tc-count { font-size: var(--fs-meta); font-weight: 400; color: var(--accent); }
.tc-note { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); line-height: 1.5; max-width: 75ch; }
.tc-sub { color: var(--text-tertiary, var(--text-secondary)); font-size: var(--fs-meta); }
.tc-warn { color: #ff6b6b; }
.tc-link { background: none; border: 0; padding: 0; color: var(--accent); font: inherit; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; }
.tc-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.tc-chip {
  height: 28px; padding: 0 10px; border-radius: 999px; font-size: var(--fs-meta);
  border: 1px solid var(--border); background: transparent; color: var(--text-secondary); cursor: pointer;
}
.tc-chip:hover { color: var(--text-primary); }
.tc-chip.on { border-color: var(--accent); color: var(--accent); background: color-mix(in srgb, var(--accent) 10%, transparent); }
.tc-grid { list-style: none; margin: 4px 0 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; }
.tc-item { display: flex; flex-direction: column; gap: 4px; min-width: 0; position: relative; }
.tc-refresh {
  position: absolute; top: 6px; right: 6px; width: 26px; height: 26px; border-radius: 50%; padding: 0;
  display: inline-flex; align-items: center; justify-content: center; cursor: pointer;
  border: 1px solid rgba(255, 255, 255, 0.25); background: rgba(10, 12, 18, 0.7); color: #fff;
  backdrop-filter: blur(6px); opacity: 0; transition: opacity 0.15s, background 0.15s;
}
.tc-item:hover .tc-refresh, .tc-refresh:focus-visible, .tc-refresh.spin { opacity: 1; }
.tc-refresh:hover:not(:disabled) { background: var(--accent); color: var(--accent-contrast); border-color: var(--accent); }
.tc-refresh:disabled { cursor: default; }
.tc-refresh.spin svg { animation: tc-spin 0.9s linear infinite; }
@keyframes tc-spin { to { transform: rotate(360deg); } }
@media (hover: none) { .tc-refresh { opacity: 0.85; } }
.tc-card {
  position: relative; aspect-ratio: 16 / 9; border-radius: 6px; overflow: hidden;
  background: color-mix(in srgb, var(--text-primary) 6%, transparent); border: 1px solid var(--border);
  display: flex; align-items: center; justify-content: center; padding: 0; width: 100%;
}
.tc-card > img { width: 100%; height: 100%; object-fit: cover; display: block; }
.tc-card-btn { cursor: pointer; font: inherit; color: inherit; }
.tc-card-btn:disabled { cursor: default; }
.tc-edit:not(:disabled):hover { border-color: var(--accent); }
.tc-edit-tag { position: absolute; right: 6px; bottom: 6px; padding: 1px 6px; border-radius: 4px; font-size: var(--fs-caption);
  background: rgba(0, 0, 0, 0.65); color: #fff; opacity: 0; transition: opacity 0.15s; }
.tc-edit:not(:disabled):hover .tc-edit-tag, .tc-edit:focus-visible .tc-edit-tag { opacity: 1; }
.tc-on { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
.tc-off > img, .tc-none > img { opacity: 0.4; }
.tc-empty { font-size: var(--fs-meta); color: var(--text-tertiary, var(--text-secondary)); }
.tc-now {
  position: absolute; right: 5px; bottom: 5px; width: 36%; aspect-ratio: 16 / 9; border-radius: 4px; overflow: hidden;
  background: rgba(10, 12, 18, 0.85); border: 1px solid rgba(255, 255, 255, 0.35);
}
.tc-now img { width: 100%; height: 100%; object-fit: cover; display: block; }
.tc-now em { position: absolute; left: 3px; bottom: 2px; font-size: 10px; font-style: normal; color: #fff; text-shadow: 0 1px 2px #000; }
.tc-tick {
  position: absolute; left: 6px; top: 6px; width: 20px; height: 20px; border-radius: 5px; font-size: 13px; line-height: 20px;
  background: rgba(10, 12, 18, 0.75); border: 1px solid rgba(255, 255, 255, 0.6); color: #fff; text-align: center;
}
.tc-on .tc-tick { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); }
.tc-meta { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.tc-ep { font-size: var(--fs-meta); color: var(--text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tc-tag { font-size: var(--fs-meta); color: var(--text-tertiary, var(--text-secondary)); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tc-tag-on, .tc-tag-following { color: var(--accent); }
.tc-tag-gone { color: #f0a020; }
.tc-tag-made { color: var(--text-secondary); }
.tc-badge {
  position: absolute; left: 6px; top: 6px; display: inline-flex; align-items: center; gap: 4px;
  padding: 2px 7px; border-radius: 999px; font-size: var(--fs-caption); font-weight: 600; line-height: 16px;
  background: var(--accent); color: var(--accent-contrast); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.5);
}
.tc-sources { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 260px), 1fr)); gap: var(--space-3); margin-bottom: var(--space-3); }
.tc-source { display: flex; flex-direction: column; gap: 4px; min-width: 0; padding: 8px; text-align: left; border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--surface); color: var(--text-primary); font: inherit; font-size: var(--fs-small); }
button.tc-source { cursor: pointer; }
button.tc-source:hover { border-color: color-mix(in srgb, var(--accent) 50%, var(--border)); }
button.tc-source:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.tc-source.on { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
.tc-source > strong { font-size: var(--fs-body); font-weight: 600; }
.tc-source-sub { color: var(--text-secondary); }
.tc-mosaic { position: relative; display: grid; grid-template-columns: 1fr 1fr; gap: 2px; aspect-ratio: 16 / 9; margin-bottom: 4px; overflow: hidden; border-radius: 6px; background: var(--surface-strong); }
.tc-mosaic.one { grid-template-columns: 1fr; }
.tc-mosaic img { width: 100%; height: 100%; min-height: 0; object-fit: cover; display: block; }
.tc-source-badge { position: absolute; left: 6px; top: 6px; padding: 2px 8px; border-radius: 6px; font-size: var(--fs-caption); font-weight: 600; background: rgba(10, 12, 18, 0.8); color: #f2f4f8; }
.tc-own { justify-content: center; gap: 8px; padding: var(--space-4); border-style: dashed; background: transparent; }
.tc-own select, .tc-ov select { min-height: 36px; padding: 0 28px 0 10px; border-radius: 8px; border: 1px solid var(--border); background-color: var(--surface); color: var(--text-primary); font: inherit; font-size: var(--fs-small); max-width: 100%; }
/* No sets: one short row instead of a tall tile. */
.tc-only-own { grid-template-columns: minmax(0, 1fr); }
.tc-only-own .tc-own { flex-flow: row wrap; align-items: center; justify-content: flex-start; gap: var(--space-2) var(--space-3); }
.tc-own-go { display: flex; flex-wrap: wrap; gap: 8px; }
.tc-bar { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); min-height: 36px; }
.tc-bar-go { margin-left: auto; display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); }
.tc-ov { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: var(--fs-small); }
@media (max-width: 640px) { .tc-sources { grid-template-columns: 1fr 1fr; } .tc-own { grid-column: 1 / -1; } .tc-bar-go { margin-left: 0; width: 100%; } .tc-btn, .tc-own select, .tc-ov select { min-height: 44px; } }
@media (min-width: 1700px) { .tc-grid { grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); } }
.tc-btn {
  display: inline-flex; align-items: center; justify-content: center; min-height: 34px; padding: 0 14px; border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 18%, transparent); background: transparent;
  color: var(--text-primary); font: inherit; font-size: var(--fs-small); cursor: pointer;
}
.tc-btn:hover:not(:disabled) { background: color-mix(in srgb, var(--text-primary) 7%, transparent); }
.tc-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.tc-primary { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.tc-primary:hover:not(:disabled) { background: color-mix(in srgb, var(--accent) 88%, white); }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .tc-count { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .tc-warn { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .tc-link { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .tc-now { background: var(--surface-soft); }
:root[data-theme='light'] .tc-now em { color: var(--text-primary); }
:root[data-theme='light'] .tc-tag-on,
:root[data-theme='light'] .tc-tag-following { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .tc-tag-gone { color: color-mix(in srgb, #f0a020 55%, black); }
</style>
