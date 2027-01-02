<script setup lang="ts">
// The title page's Poster tab: the poster now and after the plan, the "should
// have overlays" banner, the poster plan, why it looks like this and what each
// server got.
import SiloCorners from '@/components/ui/SiloCorners.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { computed, ref, watch } from 'vue'
import OverlayData from './OverlayData.vue'
import TitleSeasons, { type SeasonCards } from './TitleSeasons.vue'
import PlanBox from '@/components/common/PlanBox.vue'
import UiButton from '@/components/ui/UiButton.vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import type { PosterPlan } from './usePosterPlan'
import type { CopyFacts } from './titleFacts'
import type { MovieInput } from '@/services/types'
import type { FollowRow } from '@/services/mediuxFollow'

const props = defineProps<{ movie: MovieInput; p: PosterPlan; poster: string | null; posterLoading?: boolean; facts: CopyFacts[]; factsLoading?: boolean; seasonRows: FollowRow[]; seasonCards: SeasonCards[]; busy?: boolean; version: number }>()
const emit = defineEmits<{ (e: 'edit'): void; (e: 'image-error'): void; (e: 'stop-season' | 'again-season', r: FollowRow): void }>()

const apiBase = getApiBase()
const settings = useSettingsStore()
const server = (id: string) => mediaServerLabel(id, settings.mediaServers.value)

// ── Whose picture ───────────────────────────────────────────────────────
// One server for the whole tab: the poster, the seasons and the overlay values.
const isTv = computed(() => props.movie.mediaType === 'tv-show')
const pickedServer = ref('')
const servers = computed(() => [...new Set(props.facts.map(f => f.server_id))])
const own = computed(() => props.facts.find(f => f.rating_key === String(props.movie.key)) || props.facts[0] || null)
const copy = computed(() => props.facts.find(f => f.server_id === pickedServer.value && f.server_id !== own.value?.server_id) || own.value)
const season = ref<{ index: number; key: string } | null>(null)
const seasonName = computed(() => (!season.value ? '' : season.value.index === 0 ? 'Specials' : `Season ${season.value.index}`))
// The show's own poster on the server the list came from is loaded by the page.
const pageHasIt = computed(() => !season.value && (!copy.value || copy.value === own.value))
const other = ref<string | null>(null)
const otherLoading = ref(false)
const reloaded = ref<string | null>(null)
let seq = 0
async function pictureUrl(refresh: boolean): Promise<string | null> {
  const c = copy.value
  const rk = encodeURIComponent(season.value?.key || c?.rating_key || String(props.movie.key))
  // A season has no row of its own, so its server is named.
  const path = isTv.value && !season.value ? `tv-show/${rk}/poster?` : `movie/${rk}/poster?server_id=${encodeURIComponent(c?.server_id || props.movie.server_id || 'plex-1')}&`
  try {
    const res = await fetch(`${apiBase}/api/${path}meta=1${refresh ? '&force_refresh=1' : ''}`)
    const url = res.ok ? (await res.json()).url : null
    return url ? apiBase + url : null
  } catch { return null }
}
async function loadOther(refresh = false) {
  const mine = ++seq
  otherLoading.value = true
  if (!refresh) other.value = null
  const url = await pictureUrl(refresh)
  if (mine !== seq) return
  if (refresh && pageHasIt.value) reloaded.value = url || reloaded.value
  else other.value = url || (refresh ? other.value : null)
  otherLoading.value = false
}
// `version` changes when the page read the title again (after a send in the
// designer, a season's included, and after Refresh).
const factsStamp = computed(() => `${props.version}:${props.facts.map(f => f.sent?.at || '').join()}`)
watch(() => [copy.value?.server_id, copy.value?.rating_key, season.value?.key, props.poster, factsStamp.value].join('|'), () => {
  reloaded.value = null
  if (pageHasIt.value) { seq++; otherLoading.value = false; other.value = null } else void loadOther()
})
watch(() => props.movie.key, () => { pickedServer.value = ''; season.value = null })
function pickServer(id: string) { season.value = null; view.value = 'now'; pickedServer.value = id }
const artBox = ref<HTMLElement | null>(null)
function pickSeason(s: { index: number; key: string } | null) {
  season.value = s
  view.value = 'now'
  // On a phone the poster is above, out of sight.
  const top = artBox.value?.getBoundingClientRect().top ?? 0
  if (s && (top < 0 || top > window.innerHeight)) artBox.value?.scrollIntoView({ block: 'start', behavior: 'smooth' })
}
const picture = computed(() => (pageHasIt.value ? reloaded.value || props.poster : other.value))
const pictureLoading = computed(() => (pageHasIt.value ? props.posterLoading : otherLoading.value))
function pictureFailed() { if (pageHasIt.value) emit('image-error'); else other.value = null }
const pictureAlt = computed(() => `${seasonName.value || 'Current'} poster${copy.value ? ` on ${server(copy.value.server_id)}` : ''}`)

// ── Now / After ─────────────────────────────────────────────────────────
// After only where the existing preview can draw it without sending: overlays
// on the poster that is (or stays) on the server.
const canPreview = computed(() => {
  const p = props.p
  if (!p.applicable || !p.overlayPreset || p.draft) return false
  if (p.posterChoice === 'server') return p.overlaysOn
  return !!p.missingOverlays && (p.posterChoice === 'mediux' || p.posterChoice === 'set') && p.overlaysOn
})
const view = ref<'now' | 'after'>('now')
const after = ref<string | null>(null)
const afterNote = ref('')
const drawing = ref(false)
watch(() => [props.movie.key, props.p.overlayPreset?.preset_id, canPreview.value, props.poster], () => {
  view.value = 'now'
  after.value = null
  afterNote.value = ''
})
async function showAfter(): Promise<boolean> {
  const preset = props.p.overlayPreset
  if (!canPreview.value || !preset) return false
  // It's drawn on the poster of the server this page is for.
  season.value = null
  pickedServer.value = ''
  view.value = 'after'
  if (after.value) return true
  if (drawing.value) return false
  drawing.value = true
  afterNote.value = ''
  const key = props.movie.key
  try {
    const res = await fetch(`${apiBase}/api/overlay-only/preview`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        server_id: props.movie.server_id || 'plex-1', rating_key: String(props.movie.key),
        is_tv: props.movie.mediaType === 'tv-show', library_id: String(props.movie.library_id ?? ''),
        template_id: preset.template_id, preset_id: preset.preset_id,
      }),
    })
    const d = await res.json().catch(() => ({}))
    if (props.movie.key !== key) return false
    if (!res.ok || d.status !== 'ok') throw new Error(d.reason || d.detail || 'no preview')
    after.value = d.image_data
    afterNote.value = `Overlays from ${preset.preset_name} drawn on the poster. Nothing was sent.`
      + (d.overlaid_base ? ' The poster already has overlays, so they show twice here.' : '')
    return true
  } catch (e) {
    view.value = 'now'
    afterNote.value = `Couldn't draw the preview: ${(e as Error).message}`
    return false
  } finally {
    drawing.value = false
  }
}
defineExpose({ showAfter, canPreview })

// ── Why this poster ─────────────────────────────────────────────────────
const CHOICE: Record<string, string> = { mediux: 'MediUX', design: 'Simposter design', server: "Server's poster", leave: "Don't touch" }
const reasons = computed(() => {
  const p = props.p
  const plan = p.plan
  if (!p.applicable || !plan) return []
  const row = p.row
  const out: { title: string; text: string }[] = []
  if (plan.origin === 'following') {
    out.push({ title: `Follows ${p.following || 'a creator'}'s MediUX set`, text: 'The set keeps the poster current. The stored plan takes over if following stops.' })
  } else if (p.isManual) {
    out.push({ title: 'Set on this title', text: 'A choice made on a title beats tag rules and the library default.' })
  } else if (plan.reason && plan.reason !== 'library default') {
    out.push({ title: `Tag rule${row?.plan.rule ? ` ${row.plan.rule}` : ''}: ${plan.reason}`, text: 'A matching tag rule beats the library default.' })
  } else {
    out.push({ title: 'Library default', text: 'Nothing is set on this title and no tag rule gives it a poster plan.' })
  }
  const src = row?.poster
  const onIt = src ? `On it now: ${src.label}${src.creator ? `, ${src.creator}` : src.preset ? `, ${src.preset}` : ''}.` : ''
  out.push({ title: `From: ${p.posterChoice === 'set' ? `${p.following}'s MediUX set` : CHOICE[p.posterChoice] || p.posterChoice}`, text: plan.now?.text || onIt })
  if (p.posterChoice === 'design') {
    const d = plan.design_preset?.preset_name
    out.push({ title: 'Overlays: from the design', text: d ? `${d} brings its own overlays, if it has any.` : 'No design is picked for this library.' })
  } else {
    const name = p.overlaysOn ? (p.overlayPreset?.preset_name || 'no design found') : 'none'
    const drawn = row?.overlays.poster
    out.push({
      title: `Overlays: ${name}`,
      text: p.missingOverlays?.text || (drawn ? `Drawn on it now: ${drawn}.` : p.overlaysOn ? 'Not drawn on it yet.' : 'The plan draws none.'),
    })
  }
  if (p.posterChoice === 'mediux') {
    const own = p.planValue.missing
    const what = !own ? p.missingInherited : own === 'server' ? "Keep the server's"
      : `Simposter design: ${p.missingPresets.find(x => x.id === own)?.name || own}`
    const used = src?.source === 'fallback' || plan.now?.kind === 'mediux_fallback'
    out.push({
      title: `If missing: ${what}`,
      text: used ? 'Used now: none of your creators has this poster.'
        : src?.source === 'mediux' ? 'Not used: MediUX has this poster.'
          : 'Used while none of your creators has this poster.',
    })
  }
  return out
})
const hints = computed(() => {
  const p = props.p
  const from: Record<string, string> = {
    mediux: 'The top creator who has it. It moves up when a better one posts.',
    set: 'The set you imported. It updates when the creator changes it. Pick another source to stop following it.',
    design: 'Simposter makes the poster with a poster design.',
    server: 'The poster on the server stays; overlays are drawn on it, and again when another app changes it.',
  }
  const now = p.shown.from as string
  return {
    from: from[now] || '',
    overlays: now === 'server' && !p.draft ? p.ooText : now === 'set' ? "Comes with the set's import." : '',
    missing: now === 'mediux' ? 'Used when MediUX has no poster for this title.' : '',
  }
})
const designText = computed(() => {
  const d = (props.p.draft ? props.p.plan?.design_start : props.p.plan?.design_preset)?.preset_name
  return d ? `${d} (the designer can send another one once)` : 'None. Pick one in Settings, Library groups.'
})

// The design whose overlays the plan would draw, for a copy without any yet.
const planDesign = computed(() => {
  const d = props.p.posterChoice === 'design' ? props.p.plan?.design_preset : props.p.overlaysOn ? props.p.overlayPreset : null
  return d?.template_id && d.preset_id ? { template_id: d.template_id, preset_id: d.preset_id } : null
})

// ── On your servers ─────────────────────────────────────────────────────
function sentText(f: CopyFacts): string {
  const s = f.sent
  if (!s) return 'Nothing recorded'
  if (s.action === 'overlay_removed') return 'Overlays removed'
  const ov = f.overlays ? `, with overlays (${f.overlays})` : ''
  if (s.action === 'overlay_only_sent' && s.source === 'mediux_follow') return `MediUX${ov}`
  if (s.action === 'overlay_only_sent' || s.action === 'overlay_refresh') return f.overlays ? `Overlays: ${f.overlays}` : 'Overlays redrawn'
  // Which of the two it was is known once the send has ended.
  if (s.source === 'mediux_first' && props.p.waiting.length) return 'Sent'
  // MediUX had no poster, so its If missing design went out.
  if (s.source === 'mediux_first' && props.p.row?.poster.source === 'fallback') return `Simposter design${f.overlays || s.preset ? ` (${s.preset || f.overlays})` : ''}, MediUX has none yet`
  if (s.source === 'mediux_first' || s.source === 'mediux_follow') return f.overlays ? `MediUX${ov}` : 'MediUX, no overlays'
  if (s.source === 'manual' || s.source === 'batch') return `By hand${s.preset ? ` (${s.preset})` : ''}${ov}`
  return `Simposter design${s.preset ? ` (${s.preset})` : ''}${ov}`
}
function when(at?: string | null): string {
  if (!at) return ''
  const d = new Date(at.replace(' ', 'T') + (at.endsWith('Z') ? '' : 'Z'))
  return isNaN(d.getTime()) ? at : d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}
function state(f: CopyFacts): { text: string; tone: 'success' | 'warning' | 'danger' | 'neutral' | 'info'; tip: string } {
  if (props.p.waiting.includes(`${f.server_id}:${f.rating_key}`)) return { text: 'Sending', tone: 'info', tip: 'On its way. This changes when the server has it.' }
  if (f.failed) return { text: 'Failed', tone: 'danger', tip: f.failed.error || 'The last send failed.' }
  if (f.changed_at) return { text: 'Changed on the server', tone: 'warning', tip: `Noticed ${when(f.changed_at)}. See History, Changed on server.` }
  if (!f.sent) return { text: 'Not sent', tone: 'neutral', tip: 'No send from Simposter is recorded.' }
  if (f.tracked) return { text: 'Matches', tone: 'success', tip: 'No change seen since it was sent.' }
  return { text: 'Sent', tone: 'neutral', tip: 'Simposter keeps nothing to compare it with.' }
}
</script>

<template>
  <div class="tpo">
    <div v-if="p.missingOverlays" class="tpo-banner" role="status">
      <StatusBadge tone="warning">Should have overlays</StatusBadge>
      <span class="tpo-banner-text">{{ p.missingOverlays.text }}</span>
      <UiButton variant="primary" size="sm" :disabled="p.saving" @click="p.checkAction('fix-overlays')">Fix: add overlays</UiButton>
      <UiButton size="sm" :disabled="p.saving" title="Stop flagging it until its plan changes" @click="p.checkAction('overlays-fine')">This is fine</UiButton>
    </div>
    <div v-if="p.applicable && p.row?.conflict && !p.waiting.length && !p.draft" class="tpo-banner">
      <StatusBadge tone="warning">{{ p.row.conflict.label }}</StatusBadge>
      <span class="tpo-banner-text">{{ p.row.conflict.why }}</span>
      <UiButton size="sm" :disabled="p.saving" title="Keep the poster you sent. Its overlays still update. Sends nothing" @click="p.keepMine()">Keep mine</UiButton>
    </div>
    <div v-if="p.pausedText" class="tpo-banner" :class="{ calm: p.plan?.paused?.kind === 'kept' }">
      <span class="tpo-banner-text">{{ p.pausedText }}</span>
      <UiButton size="sm" :disabled="p.saving" @click="p.pauseAction('resume')">Resume plan</UiButton>
      <UiButton v-if="p.plan?.paused?.kind === 'set'" size="sm" variant="ghost" :disabled="p.saving"
        title="Keep your poster and stop following the set" @click="p.pauseAction('keep-mine')">Keep mine</UiButton>
    </div>
    <div v-if="p.applicable && p.warning" class="tpo-banner">
      <StatusBadge tone="warning">Lost its rule</StatusBadge>
      <span class="tpo-banner-text">{{ p.warning }}</span>
      <UiButton size="sm" variant="ghost" @click="p.dismissWarning()">Dismiss</UiButton>
    </div>

    <div class="tpo-cols">
      <div ref="artBox" class="tpo-art">
        <div v-if="servers.length > 1" class="tpo-seg" role="group" aria-label="Server whose poster is shown">
          <button v-for="s in servers" :key="s" type="button" :class="{ on: copy?.server_id === s }" :aria-pressed="copy?.server_id === s" @click="pickServer(s)">{{ server(s) }}</button>
        </div>
        <button type="button" class="tpo-poster silo-cut" aria-label="Edit poster in the designer" @click="emit('edit')">
          <img v-if="view === 'after' && after" :src="after" alt="Poster after the plan" />
          <img v-else-if="picture" :src="picture" :alt="pictureAlt" @error="pictureFailed" />
          <span v-else-if="pictureLoading" class="tpo-wait"><span class="sr-only">Loading the poster…</span></span>
          <span v-else class="tpo-none">No poster found</span>
          <span v-if="drawing" class="tpo-drawing">Drawing preview…</span>
        </button>
        <div v-if="canPreview" class="tpo-seg" role="group" aria-label="Poster shown">
          <button type="button" :class="{ on: view === 'now' }" :aria-pressed="view === 'now'" @click="view = 'now'">Now</button>
          <button type="button" :class="{ on: view === 'after' }" :aria-pressed="view === 'after'" :disabled="drawing" @click="showAfter()">After</button>
        </div>
        <div v-if="season" class="tpo-shown">
          <strong>{{ seasonName }}</strong>
          <UiButton size="sm" @click="season = null">Back to the show's poster</UiButton>
        </div>
        <div class="tpo-shown">
          <SiloCorners />
        </div>
        <p v-if="afterNote" class="tpo-note" role="status">{{ afterNote }}</p>
      </div>

      <div class="tpo-main">
        <div class="tpo-col">
        <SectionCard v-if="p.applicable" title="Poster plan">
          <template #actions>
            <StatusBadge>{{ p.sourceText }}</StatusBadge>
            <UiButton v-if="p.isManual" size="sm" variant="ghost" :disabled="p.saving || !p.loaded || !!p.draft" @click="p.backToDefault()">Back to library default</UiButton>
          </template>
          <LoadingBlock v-if="!p.plan" label="Loading the plan" :count="3" />
          <template v-else>
            <PlanBox rows :value="p.shown" :presets="p.overlayPresets" :missing-presets="p.missingPresets"
              :inherit-missing-label="`${p.missingInherited} (rule or library)`" :set-label="p.following ? `MediUX: ${p.following}'s set` : undefined"
              :design-read-only="designText" :hints="hints" :disabled="!p.loaded || p.saving" aria-prefix="Poster" @change="p.editPlan" />
            <div v-if="p.draft" class="tpo-draft" role="group" aria-label="Unsent plan change">
              <span role="status">{{ p.draftText }}</span>
              <UiButton :disabled="p.saving" @click="p.clearDraft()">Cancel</UiButton>
              <UiButton variant="primary" :busy="p.saving" :disabled="!p.draftReady || !p.loaded" @click="p.applyDraft()">{{ p.draftSends ? 'Change and send' : 'Change' }}</UiButton>
            </div>
            <div v-if="!p.draft" class="tpo-change">
              <span class="tpo-label">If it changes on the server</span>
              <template v-if="p.onChange.editable">
                <select class="tpo-select" :value="p.onChange.value" :disabled="!p.loaded || p.saving" aria-label="If it changes on the server"
                  @change="p.pickOnChange(($event.target as HTMLSelectElement).value)">
                  <option value="">{{ p.onChange.defaultText }}</option>
                  <option v-for="o in p.onChange.choices" :key="o.value" :value="o.value">{{ o.label }}</option>
                </select>
                <label v-if="p.onChange.canTell" class="tpo-check">
                  <input type="checkbox" :checked="p.onChange.tell" :disabled="!p.loaded || p.saving"
                    @change="p.setOnChange(($event.target as HTMLInputElement).checked ? 'notify' : 'list')" />
                  Tell me when it happens
                </label>
              </template>
              <span v-else class="tpo-note">{{ p.onChange.text }}</span>
            </div>
            <p v-if="p.plan.set_pieces && p.posterChoice !== 'set'" class="tpo-note">
              Follows {{ p.plan.set_pieces.creators.length ? p.plan.set_pieces.creators.join(' and ') + "'s" : 'a' }} MediUX set for its
              {{ p.plan.set_pieces.pieces.join(', ') }}. This poster isn't in the set, so it gets the plan above.
            </p>
            <details v-if="p.plan.pieces_plan?.pieces?.length" class="tpo-more">
              <summary>All pieces, and what decides them</summary>
              <p class="tpo-note">{{ p.isManual ? 'The poster plan is set by hand on this title; tag rules and the library default decide the rest.' : p.plan.pieces_plan.rules.length ? `Rules this title has: ${p.plan.pieces_plan.rules.join(', ')}` : 'No tag rule matches, so the library default applies.' }}</p>
              <ul>
                <li v-for="pc in p.plan.pieces_plan.pieces" :key="pc.piece">
                  <strong>{{ pc.label }}</strong>: {{ pc.text }}
                  <span class="tpo-note">({{ pc.from === 'Library' ? 'Library default' : pc.from }}<template v-if="pc.note">; {{ pc.note }}</template>)</span>
                </li>
              </ul>
              <p class="tpo-note tpo-order">Order: a followed MediUX set, then a choice on the title, then tag rules, then the library default. Don't touch or Server's poster on a title always wins.</p>
            </details>
          </template>
        </SectionCard>

        <OverlayData :movie="movie" :facts="facts" :server="copy?.server_id || ''" :design="planDesign" @update:server="pickServer" />
        </div>
        <div class="tpo-col">
        <SectionCard title="On your servers">
          <LoadingBlock v-if="!facts.length && factsLoading" label="Loading what each server has" :count="2" />
          <p v-else-if="!facts.length" class="tpo-note">No server has this title.</p>
          <table v-else class="tpo-table">
            <thead><tr><th>Server</th><th>What was sent</th><th>When</th><th>Now</th></tr></thead>
            <tbody>
              <tr v-for="f in facts" :key="f.server_id + f.rating_key">
                <th scope="row">{{ server(f.server_id) }}</th>
                <td data-label="Sent">{{ sentText(f) }}<span v-if="f.sent_via"> (sent from {{ f.sent_via }})</span></td>
                <td data-label="When" class="tpo-when">{{ when(f.sent?.at) || '-' }}</td>
                <td data-label="Now">
                  <StatusBadge :tone="state(f).tone" :title="state(f).tip">{{ state(f).text }}</StatusBadge>
                  <StatusBadge v-if="f.retry" tone="info" title="Waiting in History, Waiting for art">Waiting for art</StatusBadge>
                </td>
              </tr>
            </tbody>
          </table>
          <p v-for="f in facts.filter(x => x.shares_with?.length)" :key="'shared' + f.rating_key" class="tpo-shared">
            Silo keeps one poster, logo and backdrop per title. Sending here also changes it in {{ f.shares_with!.join(', ') }}.
          </p>
        </SectionCard>

        <slot />

        <TitleSeasons v-if="isTv" :copy="copy" :rows="seasonRows" :cards="seasonCards" :selected="season?.index ?? null" :busy="busy" :stamp="factsStamp"
          @select="pickSeason" @edit="emit('edit')" @stop="emit('stop-season', $event)" @again="emit('again-season', $event)" />

        <SectionCard v-if="reasons.length" title="Why this poster">
          <dl class="tpo-why">
            <div v-for="(r, i) in reasons" :key="i" :title="r.text"><dt>{{ r.title.includes(': ') ? r.title.split(': ')[0] : 'Decided by' }}</dt><dd>{{ r.title.includes(': ') ? r.title.slice(r.title.indexOf(': ') + 2) : r.title }}</dd></div>
          </dl>
          <details class="tpo-more"><summary>Explain</summary><ul><li v-for="(r, i) in reasons.filter(x => x.text)" :key="i">{{ r.text }}</li></ul></details>
        </SectionCard>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tpo-shared { margin: var(--space-3) 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.tpo { display: flex; flex-direction: column; gap: var(--space-4); }
.tpo-banner { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); padding: var(--space-3) var(--space-4); border-radius: var(--radius-lg); border: 1px solid color-mix(in srgb, var(--warning) 40%, var(--border)); background: color-mix(in srgb, var(--warning) 8%, var(--surface)); }
.tpo-banner.calm { background: var(--surface-soft); border-color: var(--border); }
.tpo-banner-text { flex: 1 1 260px; font-size: var(--fs-small); color: var(--text-primary); }
.tpo-cols { display: grid; grid-template-columns: minmax(200px, 300px) minmax(0, 1fr); gap: var(--space-5); align-items: start; }
.tpo-art { display: flex; flex-direction: column; gap: var(--space-2); position: sticky; top: var(--space-4); }
.tpo-poster { position: relative; display: flex; align-items: center; justify-content: center; aspect-ratio: 2 / 3; width: 100%; padding: 0; overflow: hidden; border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--surface-strong); color: var(--text-secondary); cursor: pointer; }
.tpo-poster img { width: 100%; height: 100%; object-fit: cover; display: block; }
.tpo-none { font-size: var(--fs-small); }
.tpo-wait { position: absolute; inset: 0; background: color-mix(in srgb, var(--text-secondary) 13%, transparent); }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.tpo-drawing { position: absolute; inset: auto 0 0 0; padding: var(--space-1); background: rgba(0, 0, 0, 0.7); color: #fff; font-size: var(--fs-small); }
.tpo-seg { display: flex; border: 1px solid var(--border); border-radius: var(--radius-md); overflow: hidden; }
.tpo-seg button { flex: 1; min-height: 34px; border: 0; background: transparent; color: var(--text-secondary); font: inherit; font-size: var(--fs-small); cursor: pointer; }
.tpo-seg button + button { border-left: 1px solid var(--border); }
.tpo-seg button.on { background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--text-primary); font-weight: 600; }
.tpo-shown { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2); font-size: var(--fs-small); }
.tpo-shown:empty { display: none; }
.tpo-main { display: flex; flex-direction: column; gap: var(--space-4); min-width: 0; }
.tpo-note { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); line-height: 1.5; }
.tpo-draft { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); margin-top: var(--space-3); padding: var(--space-3) var(--space-4); border-radius: var(--radius-md); border: 1px solid color-mix(in srgb, var(--accent) 45%, var(--border)); background: color-mix(in srgb, var(--accent) 10%, var(--surface)); font-size: var(--fs-small); }
.tpo-draft > span { flex: 1 1 200px; }
.tpo-change { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; padding: var(--space-3) 0; border-bottom: 1px solid var(--border); }
.tpo-label { width: 110px; font-size: var(--fs-small); color: var(--text-secondary); }
.tpo-select { max-width: 100%; min-height: 36px; padding: 5px 8px; border-radius: var(--radius-md); border: 1px solid var(--border); background: var(--surface); color: var(--text-primary); font-size: var(--fs-small); }
.tpo-check { display: inline-flex; align-items: center; gap: var(--space-2); font-size: var(--fs-small); }
.tpo-check input { width: auto; margin: 0; }
.tpo-more { margin: var(--space-3) 0; font-size: var(--fs-small); }
.tpo-more summary { cursor: pointer; color: var(--text-primary); }
.tpo-more ul { margin: var(--space-2) 0 0; padding-left: var(--space-5); }
.tpo-order { margin-top: var(--space-3); font-size: var(--fs-meta); }
.tpo-why { margin: 0; display: flex; flex-direction: column; }
.tpo-why > div { display: flex; gap: var(--space-3); padding: var(--space-2) 0; border-bottom: 1px solid var(--border); font-size: var(--fs-small); }
.tpo-why dt { flex: none; width: 110px; color: var(--text-secondary); }
.tpo-why dd { margin: 0; min-width: 0; color: var(--text-primary); }
.tpo-col { display: flex; flex-direction: column; gap: var(--space-4); min-width: 0; }
@media (min-width: 1500px) {
  .tpo-cols { grid-template-columns: minmax(280px, 22%) minmax(0, 1fr); }
  .tpo-main { display: grid; grid-template-columns: repeat(auto-fit, minmax(440px, 1fr)); align-items: start; }
}
.tpo-table { width: 100%; border-collapse: collapse; font-size: var(--fs-small); }
.tpo-table th, .tpo-table td { text-align: left; padding: var(--space-2) var(--space-3) var(--space-2) 0; border-bottom: 1px solid var(--border); vertical-align: top; }
.tpo-table thead th { font-size: var(--fs-meta); font-weight: 500; color: var(--text-secondary); }
.tpo-table tbody th { font-weight: 600; }
.tpo-when { color: var(--text-secondary); white-space: nowrap; font-variant-numeric: tabular-nums; }
@media (max-width: 800px) {
  .tpo-cols { grid-template-columns: minmax(0, 1fr); }
  .tpo-art { position: static; width: 100%; max-width: 260px; justify-self: center; }
}
@media (max-width: 560px) {
  .tpo-table thead { display: none; }
  .tpo-table, .tpo-table tbody, .tpo-table tr, .tpo-table th, .tpo-table td { display: block; }
  .tpo-table tr { border-bottom: 1px solid var(--border); padding: var(--space-2) 0; }
  .tpo-table th, .tpo-table td { border: 0; padding: 2px 0; }
  .tpo-table td::before { content: attr(data-label) ': '; color: var(--text-secondary); }
  .tpo-seg button, .tpo-select { min-height: 44px; }
}
</style>
