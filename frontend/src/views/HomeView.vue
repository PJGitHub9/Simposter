<script setup lang="ts">
import { useHealth } from '@/composables/useHealth'
// Home: what needs you, what was sent lately, what changed since the last
// visit and what runs next. Everything comes from GET /api/home (local data).
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter, type RouteLocationRaw } from 'vue-router'
import { onboardingJustSaved } from '@/composables/useOnboardingLauncher'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { libraryInfo } from '@/services/libraryLabel'
import PageHeader from '@/components/ui/PageHeader.vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import UiButton from '@/components/ui/UiButton.vue'
import FinishSetup from '@/components/home/FinishSetup.vue'
import { readFinishSetup } from '@/components/onboarding/finishSetupFlag'
import {
  clock, dayOf, eventText, formatBytes, plural, reasonLabel, shortTime, takeVisit,
  type HomeData, type HomeEvent, type HomeLibrary,
} from '@/components/home/homeData'

type Task = { task: string; library?: { name: string } | null; next_run?: string | null; last_run?: string | null; result?: string | null }
type Need = { key: string; tone: 'warning' | 'danger' | 'info' | 'neutral'; title: string; text: string; action: string; to: RouteLocationRaw }

const apiBase = getApiBase()
const router = useRouter()
const settings = useSettingsStore()

const data = ref<HomeData | null>(null)
const failed = ref(false)
const tasks = ref<Task[]>([])
const visit = takeVisit()
let sizeTimer: ReturnType<typeof setTimeout> | null = null

const tz = computed(() => settings.timezone.value || 'UTC')
const serverNames = (ids: string[]) => ids.map(id => mediaServerLabel(id, settings.mediaServers.value))

async function load(again = false) {
  failed.value = false
  try {
    const res = await fetch(`${apiBase}/api/home?since=${encodeURIComponent(visit.since)}`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    data.value = await res.json()
    // The cache folder is measured in the background: ask once more for it.
    if (!again && data.value && data.value.stats.cache_bytes === null) sizeTimer = setTimeout(() => load(true), 5000)
  } catch (e) {
    console.error('[HOME] load failed', e)
    if (!data.value) failed.value = true
  }
}

async function loadTasks() {
  try {
    const res = await fetch(`${apiBase}/api/system/tasks`)
    if (!res.ok) return
    const d = await res.json()
    tasks.value = Array.isArray(d) ? d : (d?.tasks || [])
  } catch { /* the card stays hidden */ }
}

const nextUp = computed(() => tasks.value
  .filter(t => t.next_run && !isNaN(Date.parse(t.next_run)))
  .sort((a, b) => Date.parse(a.next_run!) - Date.parse(b.next_run!))
  .slice(0, 5))

const libraries = computed(() => data.value?.stats.libraries || [])
// The Finish setup list already says what is left.
const setupListOn = (() => { const f = readFinishSetup(); return !!f && !f.off })()
const cards = computed(() => data.value?.cards || [])
const nothingSent = computed(() => !!data.value && !data.value.recent.length && !cards.value.length)
const count = (type: 'movie' | 'tv') => libraries.value.filter(l => l.media_type === type).reduce((n, l) => n + l.titles, 0)

// Since the last visit: all of it, or one kind, under the day it happened.
type Kind = 'posters' | 'cards' | 'failed'
const only = ref<Kind | ''>('')
const kindOf = (e: HomeEvent): Kind => (e.kind === 'failed' ? 'failed' : e.kind === 'title_cards_sent' ? 'cards' : 'posters')
const events = computed(() => data.value?.events?.lines || [])
const totals = computed(() => {
  const t = data.value?.events?.totals
  if (!t) return []
  return ([['posters', plural(t.posters, 'poster')], ['cards', plural(t.cards, 'title card')], ['failed', `${t.failed.toLocaleString()} failed`]] as [Kind, string][])
    .filter(([k]) => t[k])
})
const days = computed(() => {
  const out: { day: string; lines: HomeEvent[] }[] = []
  for (const e of events.value) {
    if (only.value && kindOf(e) !== only.value) continue
    const day = dayOf(e.time, tz.value)
    const last = out[out.length - 1]
    if (last?.day === day) last.lines.push(e)
    else out.push({ day, lines: [e] })
  }
  return out
})

const libraryTo = (l: Pick<HomeLibrary, 'media_type' | 'library_id' | 'server_id'>, extra: Record<string, string> = {}) => ({
  path: l.media_type === 'tv' ? '/tv-shows' : '/movies',
  query: { library: l.library_id, server: l.server_id !== 'plex-1' ? l.server_id : undefined, ...extra },
})

// The same address History uses to open a title.
function titleTo(r: { rating_key?: string | null; library_id?: string | null; media_type?: string }): RouteLocationRaw | null {
  if (!r.rating_key || !r.library_id) return null
  const info = libraryInfo(r.library_id)
  const server = info?.serverId && info.serverId !== 'plex-1' ? info.serverId : undefined
  return {
    path: r.media_type === 'tv' ? '/tv-shows' : '/movies',
    query: { library: r.library_id, server, title: r.rating_key },
  }
}

const health = useHealth()
const needs = computed<Need[]>(() => {
  const n = data.value?.needs_you
  if (!n) return []
  const out: Need[] = []
  const key = health.items.value.find(i => i.id === 'tmdb-key')
  if (key) out.push({ key: key.id, tone: 'warning', title: key.title, text: key.text, action: 'Add a key', to: key.to! })
  for (const l of n.should_have_overlays) {
    out.push({
      key: `ov-${l.server_id}-${l.library_id}`, tone: 'warning',
      title: `${plural(l.count, 'title')} in ${l.name} should have overlays`,
      text: l.drawing
        ? `Simposter is drawing overlays now (${plural(l.drawing, 'title')} to go). Follow it in the activity list at the top.`
        : 'Their poster plan adds overlays, but none are drawn yet.',
      action: l.drawing ? 'See the list' : 'Review and fix', to: libraryTo(l, { view: 'list', overlays: 'missing' }),
    })
  }
  if (n.failed_sends) {
    out.push({
      key: 'retry', tone: 'warning',
      title: `${plural(n.failed_sends, 'title')} waiting for art`,
      text: 'No logo or textless poster exists yet, so another poster is used for now.',
      action: 'See the list', to: '/activity?tab=retry-queue',
    })
  }
  if (n.changed_on_server) {
    out.push({
      key: 'drift', tone: 'info',
      title: `${plural(n.changed_on_server, 'item')} changed on the server`,
      text: 'Someone or another app replaced what Simposter sent.',
      action: 'Review', to: '/activity?tab=drift',
    })
  }
  if (n.missing_season_posters) {
    out.push({
      key: 'seasons', tone: 'neutral',
      title: `${plural(n.missing_season_posters, 'show')} with season posters from your design`,
      text: 'Their MediUX sets have no poster for some seasons.',
      action: 'See shows', to: '/tv-shows',
    })
  }
  return out
})

const eventTitle = (e: HomeEvent) => e.title || (e.titles > 1 ? plural(e.titles, 'title') : 'Unknown title')
const eventNames = (e: HomeEvent) => (e.titles > 1 ? (e.names || []).filter(Boolean).join(', ') : '')
const taskName = (t: Task) => (t.library ? `${t.task}, ${t.library.name}` : t.task)

// Thumbnails whose file can't be loaded fall back to the title.
const broken = ref(new Set<string>())
const markBroken = (url: string) => { broken.value = new Set(broken.value).add(url) }

// Home is already open behind the first-run setup.
watch(onboardingJustSaved, () => { load(); loadTasks() })

onMounted(async () => {
  void health.refresh()
  if (!settings.loaded.value) await settings.load().catch(() => {})
  load()
  loadTasks()
})
onUnmounted(() => { if (sizeTimer) clearTimeout(sizeTimer) })
</script>

<template>
  <div class="home">
    <PageHeader title="Home" flush />

    <FinishSetup />

    <p v-if="!data && !failed" class="muted" role="status">Loading…</p>
    <EmptyState v-else-if="failed" title="Couldn't load Home" message="The log has the details.">
      <UiButton @click="load()">Try again</UiButton>
    </EmptyState>

    <template v-else-if="data">
      <SectionCard v-if="!libraries.length">
        <EmptyState title="No library is linked yet" message="Link a Movies or TV Shows library so Simposter knows what to make posters for.">
          <UiButton variant="primary" @click="router.push('/settings?tab=libraries')">Link a library</UiButton>
        </EmptyState>
      </SectionCard>

      <template v-else>
        <dl class="stats" aria-label="Overview">
          <router-link v-if="count('movie')" to="/movies" class="stat"><dt>Movies</dt><dd>{{ count('movie').toLocaleString() }}</dd></router-link>
          <router-link v-if="count('tv')" to="/tv-shows" class="stat"><dt>TV shows</dt><dd>{{ count('tv').toLocaleString() }}</dd></router-link>
          <div v-if="data.stats.with_overlays !== null" class="stat"><dt>With overlays</dt><dd>{{ data.stats.with_overlays.toLocaleString() }}</dd></div>
          <router-link v-if="data.stats.failed_waiting !== null" to="/activity?tab=retry-queue" class="stat"><dt>Waiting for art</dt><dd>{{ data.stats.failed_waiting.toLocaleString() }}</dd></router-link>
          <router-link to="/system/storage" class="stat"
            :title="`Database ${formatBytes(data.stats.database_bytes)}, cache ${data.stats.cache_bytes === null ? 'being measured' : formatBytes(data.stats.cache_bytes)}`">
            <dt>Storage</dt><dd>{{ data.stats.storage_bytes ? formatBytes(data.stats.storage_bytes) : '…' }}</dd>
          </router-link>
        </dl>

        <section v-if="needs.length" aria-labelledby="home-needs">
          <h2 id="home-needs">Needs you</h2>
          <ul class="needs">
            <li v-for="n in needs" :key="n.key" class="need" :class="`need-${n.tone}`">
              <div><h3>{{ n.title }}</h3><p>{{ n.text }}</p></div>
              <router-link class="need-action" :to="n.to">{{ n.action }}<span class="sr-only">: {{ n.title }}</span></router-link>
            </li>
          </ul>
        </section>

        <SectionCard v-if="nothingSent && !setupListOn" title="Nothing sent yet" description="Your libraries are linked. Three steps to the first poster.">
          <ol class="steps">
            <li>
              <div><h3>Pick a design</h3><p>Choose how your posters look, or start from a ready-made one.</p></div>
              <UiButton @click="router.push('/designs/designs')">Open Designs</UiButton>
            </li>
            <li>
              <div><h3>Send one title</h3><p>Open a title, check the preview and send it.</p></div>
              <UiButton variant="primary" @click="router.push(libraryTo(libraries[0]!))">Open {{ libraries[0]!.name }}</UiButton>
            </li>
            <li>
              <div><h3>Let new titles happen on their own</h3><p>Choose what each library does when something is added.</p></div>
              <UiButton @click="router.push('/settings?tab=libraries')">Library settings</UiButton>
            </li>
          </ol>
        </SectionCard>

        <section v-if="data.recent.length" aria-labelledby="home-recent">
          <div class="head">
            <h2 id="home-recent">Latest posters</h2>
            <router-link to="/activity?tab=history">All history</router-link>
          </div>
          <ul class="strip">
            <li v-for="r in data.recent" :key="r.id">
              <component
                :is="titleTo(r) ? 'router-link' : 'div'"
                :to="titleTo(r) || undefined"
                class="tile"
                :title="`${r.title || 'Unknown title'}: ${reasonLabel(r.reason)}, ${serverNames(r.servers).join(', ')}, ${shortTime(r.time, tz)}`"
              >
                <span class="art">
                  <img v-if="r.thumb && !broken.has(r.thumb.url)" :src="apiBase + r.thumb.url" alt="" loading="lazy" decoding="async" @error="markBroken(r.thumb.url)" />
                  <span v-else class="art-none">No preview</span>
                </span>
                <strong>{{ r.title || 'Unknown title' }}</strong>
                <span>{{ shortTime(r.time, tz) }}</span>
              </component>
            </li>
          </ul>
        </section>

        <section v-if="cards.length" aria-labelledby="home-cards">
          <div class="head"><h2 id="home-cards">Latest title cards</h2></div>
          <ul class="strip strip-wide">
            <li v-for="c in cards" :key="c.id">
              <component :is="titleTo(c) ? 'router-link' : 'div'" :to="titleTo(c) || undefined" class="tile">
                <span class="art art-wide">
                  <img v-if="!broken.has(c.url)" :src="apiBase + c.url" alt="" loading="lazy" decoding="async" @error="markBroken(c.url)" />
                  <span v-else class="art-none">No preview</span>
                  <span v-if="c.more > 0" class="art-more">+{{ c.more }} more</span>
                </span>
                <strong>{{ c.title || 'Unknown show' }}</strong>
                <span>{{ c.code }}{{ c.code ? ' · ' : '' }}{{ shortTime(c.time, tz) }}</span>
              </component>
            </li>
          </ul>
        </section>
      </template>

      <div v-if="(libraries.length && (!nothingSent || events.length)) || nextUp.length" class="columns">
        <SectionCard
          v-if="libraries.length && (!nothingSent || events.length)"
          class="col-main"
          :title="visit.first ? 'The last 7 days' : 'Since your last visit'"
        >
          <template v-if="totals.length" #actions>
            <div class="chips" role="group" aria-label="Show only">
              <button v-for="[k, text] in totals" :key="k" type="button" class="chip" :class="{ on: only === k, bad: k === 'failed' }" :aria-pressed="only === k" @click="only = only === k ? '' : k">{{ text }}</button>
            </div>
          </template>
          <p v-if="!events.length" class="muted">Nothing was sent since {{ shortTime(visit.since, tz) }}.</p>
          <p v-else-if="!days.length" class="muted">Further back. <router-link to="/activity?tab=history">Open Activity</router-link></p>
          <template v-for="d in days" v-else :key="d.day">
            <h3 class="day">{{ d.day }}</h3>
            <ul class="rows">
              <li v-for="(e, i) in d.lines" :key="i">
                <span class="minis" :class="{ wide: e.wide }" aria-hidden="true">
                  <template v-for="t in e.thumbs || []" :key="t"><img v-if="!broken.has(t)" :src="apiBase + t" alt="" loading="lazy" @error="markBroken(t)" /></template>
                  <span v-if="!(e.thumbs || []).length" class="mini-none" :class="{ bad: e.kind === 'failed' }">{{ e.kind === 'failed' ? '!' : '' }}</span>
                </span>
                <div class="row-main">
                  <router-link v-if="e.titles === 1 && titleTo(e)" :to="titleTo(e)!" class="row-title">{{ eventTitle(e) }}</router-link>
                  <span v-else class="row-title">{{ eventTitle(e) }}</span>
                  <span class="row-sub" :class="{ bad: e.kind === 'failed' }">{{ eventText(e, serverNames(e.servers)) }}</span>
                  <span v-if="eventNames(e)" class="row-sub">{{ eventNames(e) }}{{ e.titles > 3 ? ' and more' : '' }}</span>
                </div>
                <span class="row-time">{{ reasonLabel(e.reason) }}<br />{{ clock(e.time, tz) }}</span>
              </li>
            </ul>
          </template>
          <p class="foot">
            <span v-if="data.events?.more" class="muted">{{ plural(data.events.more, 'more line') }}.</span>
            <router-link to="/activity?tab=history">Open Activity</router-link>
          </p>
        </SectionCard>

        <div class="col-side">
          <SectionCard v-if="libraries.length" title="Libraries">
            <ul class="rows">
              <li v-for="l in libraries" :key="`${l.server_id}-${l.library_id}`">
                <router-link :to="libraryTo(l)" class="row-title">{{ l.name }}</router-link>
                <span class="row-count">{{ l.titles.toLocaleString() }}</span>
              </li>
            </ul>
          </SectionCard>
          <SectionCard v-if="nextUp.length" title="Next up">
            <ul class="rows">
              <li v-for="(t, i) in nextUp" :key="i">
                <div class="row-main"><span class="row-title">{{ taskName(t) }}</span><span class="row-sub">{{ shortTime(t.next_run!, tz) }}</span></div>
              </li>
            </ul>
            <p class="foot"><router-link to="/system/tasks">All tasks</router-link></p>
          </SectionCard>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.home { display: flex; flex-direction: column; gap: var(--space-5); min-width: 0; }
h2 { margin: 0 0 var(--space-3); font-size: var(--fs-lead); font-weight: 600; color: var(--text-primary); }
h3 { margin: 0; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
ul, ol, dl, dd { margin: 0; padding: 0; list-style: none; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: var(--radius-sm); }
:root[data-theme='light'] .home a:not(.tile, .need-action, .row-title, .stat) { color: color-mix(in srgb, var(--accent) 70%, black); }
.muted { margin: 0; color: var(--text-secondary); font-size: var(--fs-small); }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }

.needs { border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--surface); overflow: hidden; }
.need { --tone: var(--text-tertiary); display: flex; align-items: center; gap: var(--space-4); padding: var(--space-3) var(--space-4); border-left: 3px solid var(--tone); }
.need + .need { border-top: 1px solid var(--border); }
.need > div { flex: 1 1 auto; min-width: 0; }
.need-warning { --tone: var(--warning); }
.need-danger { --tone: var(--danger); }
.need-info { --tone: var(--info); }
.need p { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); }
.need-action { flex: none; display: inline-flex; align-items: center; min-height: 32px; padding: 0 12px; border: 1px solid color-mix(in srgb, var(--text-primary) 18%, transparent); border-radius: var(--radius-md); background: var(--surface-soft); font-size: var(--fs-small); font-weight: 500; }
.home a.need-action { color: var(--text-primary); }
.need-action:hover { text-decoration: none; border-color: var(--accent); }

.steps { counter-reset: step; display: flex; flex-direction: column; }
.steps li { counter-increment: step; display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); padding: var(--space-3) 0; border-top: 1px solid var(--border); }
.steps li:first-child { border-top: 0; padding-top: 0; }
.steps li::before { content: counter(step); display: grid; place-items: center; width: 26px; height: 26px; flex: none; border-radius: 50%; border: 1px solid var(--border); font-size: var(--fs-small); color: var(--text-secondary); }
.steps div { flex: 1 1 200px; min-width: 0; }
.steps p { margin: 2px 0 0; font-size: var(--fs-small); color: var(--text-secondary); }

.head { display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-3); font-size: var(--fs-small); }
.strip { display: flex; gap: var(--space-3); overflow-x: auto; padding: 3px 3px var(--space-3); margin: -3px; scroll-padding: 0 3px; scroll-snap-type: x proximity; }
.strip li { flex: 0 0 150px; scroll-snap-align: start; min-width: 0; }
.tile { display: flex; flex-direction: column; gap: 2px; font-size: var(--fs-meta); color: var(--text-secondary); }
.home a.tile { color: var(--text-secondary); }
.tile:hover { text-decoration: none; }
.tile strong { font-size: var(--fs-small); font-weight: 600; color: var(--text-primary); }
.tile strong, .tile > span:not(.art) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.art { display: flex; align-items: center; justify-content: center; aspect-ratio: 2 / 3; margin-bottom: var(--space-1); background: var(--surface-soft); border: 1px solid var(--border); border-radius: var(--radius-md); overflow: hidden; }
a.tile:hover .art { border-color: var(--accent); }
.art img { width: 100%; height: 100%; object-fit: cover; }
.strip-wide li { flex-basis: 270px; }
.art-wide { position: relative; aspect-ratio: 16 / 9; }
.art-more { position: absolute; right: 8px; bottom: 8px; padding: 2px 8px; border-radius: 999px; background: rgba(0, 0, 0, 0.72); color: #fff; font-size: var(--fs-caption); }
.art-none { font-size: var(--fs-meta); color: var(--text-tertiary); }

.columns { display: flex; flex-wrap: wrap; align-items: flex-start; gap: var(--space-4); }
.col-main { flex: 2 1 460px; min-width: 0; }
.col-side { flex: 1 1 240px; min-width: 0; display: flex; flex-direction: column; gap: var(--space-4); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { min-height: 28px; padding: 0 12px; border: 1px solid var(--border); border-radius: 999px; background: none; color: var(--text-secondary); font-size: var(--fs-small); cursor: pointer; }
.chip:hover { color: var(--text-primary); }
.chip.bad { color: var(--danger); }
.chip.on { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, transparent); color: var(--text-primary); }
.day { margin: var(--space-4) 0 var(--space-2); font-size: var(--fs-small); color: var(--text-tertiary); }
.day:first-of-type { margin-top: 0; }
.minis { flex: 0 0 64px; display: flex; align-items: center; justify-content: center; }
.minis img { width: 34px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; border: 1px solid var(--border); background: var(--surface-soft); }
.minis.wide img { width: 64px; aspect-ratio: 16 / 9; }
/* Many titles in one line: a small fan. */
.minis img + img { margin-left: -26px; }
.minis.wide img + img { margin-left: -56px; }
.mini-none { width: 34px; height: 34px; display: grid; place-items: center; border-radius: 50%; background: var(--surface-soft); color: var(--text-tertiary); }
.mini-none.bad { color: var(--danger); font-weight: 700; }
.row-count { margin-left: auto; color: var(--text-secondary); font-size: var(--fs-small); font-variant-numeric: tabular-nums; }
.rows li { display: flex; align-items: center; gap: var(--space-3); padding: var(--space-2) 0; border-top: 1px solid var(--border); }
.rows li:first-child { border-top: 0; padding-top: 0; }
.row-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.row-title { font-size: var(--fs-body); font-weight: 500; color: var(--text-primary); overflow-wrap: anywhere; }
.home a.row-title { color: var(--text-primary); }
.row-sub { font-size: var(--fs-small); color: var(--text-secondary); overflow-wrap: anywhere; }
.row-sub.bad { color: var(--danger); }
.row-time { text-align: right; line-height: 1.5; font-size: var(--fs-meta); color: var(--text-tertiary); white-space: nowrap; font-variant-numeric: tabular-nums; }
.foot { display: flex; gap: var(--space-2); margin: var(--space-3) 0 0; font-size: var(--fs-small); }

.stats { display: flex; flex-wrap: wrap; border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--surface); overflow: hidden; }
.stat { flex: 1 1 140px; padding: var(--space-3) var(--space-4); min-width: 0; box-shadow: -1px 0 0 var(--border), 0 -1px 0 var(--border); }
.home a.stat { color: inherit; }
a.stat:hover { text-decoration: none; background: color-mix(in srgb, var(--accent) 8%, transparent); }
dt { font-size: var(--fs-small); color: var(--text-secondary); }
.stat dd { margin-top: 2px; font-size: 1.5rem; font-weight: 600; color: var(--text-primary); font-variant-numeric: tabular-nums; }

@media (max-width: 640px) {
  .home { gap: var(--space-5); }
  .strip li { flex-basis: 116px; }
  .strip-wide li { flex-basis: 220px; }
  .stat { flex-basis: 30%; padding: var(--space-3); }
  .stat dd { font-size: 1.25rem; }
  .need { flex-wrap: wrap; gap: var(--space-2); }
  .need > div { flex-basis: 100%; }
  .need-action { min-height: 40px; }
  .row-time { font-size: var(--fs-caption); }
}
</style>
