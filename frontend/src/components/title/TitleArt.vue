<script setup lang="ts">
// Backdrop, Logo, Thumb art and Square art on a title's page: what each server
// has at the top, everything it could have below. Pick one, then send it from
// the bar. Thumb and square art can also be made with a design; the full editor
// (logo size, position, save to disk) is one click away.
import { computed, onMounted, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { candidateThumb } from '@/services/mediuxImage'
import { pickLogo } from '@/services/logoPick'
import { useRenderService } from '@/services/render'
import { notifySendSummary } from '@/services/sendNotify'
import { useAssetServerSend, type AssetSendItem } from '@/composables/useAssetServerSend'
import { useBottomBar } from '@/composables/useBottomBar'
import UiButton from '@/components/ui/UiButton.vue'
import type { PresetOptions } from '@/services/types'

type Piece = 'backdrop' | 'logo' | 'thumb' | 'square_art'
type Copy = { server_id: string; rating_key: string; server: string; id: string; src: string; note: string }
type Img = { url: string; thumb?: string; source?: string; language?: string; has_text?: boolean; mediux_creator?: string }
type Design = { id: string; template: string; preset: string; name: string; group: string; options: PresetOptions }

const props = defineProps<{ piece: Piece; copies: Copy[]; item: AssetSendItem & { tmdb_id?: number | null }; label: string }>()
const emit = defineEmits<{ (e: 'sent'): void; (e: 'edit'): void }>()

const apiBase = getApiBase()
const render = useRenderService()
const { loading: rendering, error: renderError } = render
const made = computed(() => props.piece === 'thumb' || props.piece === 'square_art')
const word = computed(() => props.label.toLowerCase())

// ── What the servers have ────────────────────────────────────────────────
const broken = ref(new Set<string>())
const justSent = ref<Record<string, string>>({})
const srcOf = (c: Copy) => justSent.value[c.server_id] || c.src
const to = ref(new Set(props.copies.map(c => c.server_id)))
const known = new Set(to.value)
watch(() => props.copies.map(c => c.server_id).join(), () => {
  // A server that turns up later (the title's info has loaded) starts ticked.
  const next = new Set(to.value)
  for (const c of props.copies) if (!known.has(c.server_id)) { known.add(c.server_id); next.add(c.server_id) }
  to.value = next
})
function toggleServer(id: string) {
  const next = new Set(to.value)
  if (!next.delete(id)) next.add(id)
  to.value = next
}
const targets = computed(() => props.copies.filter(c => to.value.has(c.server_id)))

// ── What it could have ───────────────────────────────────────────────────
const loading = ref(false)
const loadError = ref('')
const images = ref<Record<string, Img[]>>({})
async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const tv = props.item.is_tv
    let id = props.item.tmdb_id
    if (!id) {
      const r = await fetch(`${apiBase}/api/${tv ? 'tv-show' : 'movie'}/${encodeURIComponent(props.item.key)}/tmdb`)
      if (r.ok) id = (await r.json()).tmdb_id
    }
    if (!id) { loadError.value = 'No TMDb match for this title, so there is nothing to pick from. You can upload your own.'; return }
    tmdbId.value = Number(id)
    const r = await fetch(`${apiBase}/api/tmdb/${tv ? 'tv/' : ''}${id}/images`)
    const body = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(body.detail || `HTTP ${r.status}`)
    images.value = body
  } catch (e) {
    loadError.value = `Couldn't load the options: ${(e as Error).message}`
  } finally {
    loading.value = false
  }
}
const tmdbId = ref(Number(props.item.tmdb_id) || 0)
const logos = computed(() => images.value.logos || [])
// Finished pictures, sent as they are.
const ready = computed<Img[]>(() => (props.piece === 'backdrop' ? images.value.backdrops : props.piece === 'logo' ? images.value.logos
  : props.piece === 'thumb' ? images.value.mediux_thumbs : images.value.mediux_square_art) || [])
// Pictures a design turns into thumb or square art.
const bases = computed<Img[]>(() => !made.value ? [] : (props.piece === 'thumb' ? images.value.backdrops : images.value.posters) || [])

const pool = computed(() => (made.value ? bases.value : ready.value))
const NAMES: Record<string, string> = { tmdb: 'TMDb', fanart: 'Fanart.tv', tvdb: 'TVDB', mediux: 'MediUX' }
const sourceKey = (i: Img) => (i.source || 'tmdb').toLowerCase()
const sourceName = (i: Img) => NAMES[sourceKey(i)] || i.source || 'TMDb'
const from = ref('')
const textless = ref(made.value)
const sources = computed(() => [...new Set(pool.value.map(sourceKey))])
const hasTextless = computed(() => pool.value.some(i => i.has_text === false) && pool.value.some(i => i.has_text !== false))
const shown = computed(() => pool.value.filter(i => (!from.value || sourceKey(i) === from.value)
  && (!textless.value || !hasTextless.value || i.has_text === false)))
const PAGE = 24
const limit = ref(PAGE)
watch([from, textless], () => { limit.value = PAGE })

const failed = ref(new Set<string>())
const thumbOf = (i: Img) => (failed.value.has(i.url) && i.source !== 'mediux' ? i.url : candidateThumb(i))
function onThumbError(i: Img) { if (!failed.value.has(i.url)) failed.value = new Set(failed.value).add(i.url) }

// ── The pick ─────────────────────────────────────────────────────────────
type Pick = { kind: 'ready' | 'base' | 'upload'; url: string; name: string; data?: string }
const picked = ref<Pick | null>(null)
const madeImage = ref<string | null>(null)
const isPicked = (i: Img) => picked.value?.url === i.url
function pick(i: Img, kind: 'ready' | 'base') {
  say('')
  if (isPicked(i)) { picked.value = null; return }
  picked.value = { kind, url: i.url, name: i.mediux_creator ? `${sourceName(i)}, by ${i.mediux_creator}` : sourceName(i) }
}
const preview = computed(() => {
  const p = picked.value
  if (!p) return null
  return p.kind === 'base' ? madeImage.value : p.data || thumbOf({ url: p.url, source: p.name.startsWith('MediUX') ? 'mediux' : '' })
})

const file = ref<HTMLInputElement | null>(null)
const over = ref(false)
function take(f?: File | null) {
  over.value = false
  if (!f) return
  if (!f.type.startsWith('image/')) { say('Pick an image file.', true); return }
  const reader = new FileReader()
  reader.onload = () => { say(''); picked.value = { kind: 'upload', url: `upload:${f.name}:${f.size}`, name: f.name, data: reader.result as string } }
  reader.readAsDataURL(f)
}

// ── Making one with a design ─────────────────────────────────────────────
const designs = ref<Design[]>([])
const design = ref('')
const chosenDesign = computed(() => designs.value.find(d => d.id === design.value))
const designGroups = computed(() => [...new Set(designs.value.map(d => d.group))].map(g => ({ g, list: designs.value.filter(d => d.group === g) })))
async function loadDesigns() {
  try {
    const all = await (await fetch(`${apiBase}/api/presets?include_thumb=1`)).json() as Record<string, { presets?: { id: string; name?: string; options?: PresetOptions }[] }>
    const thumbFirst = props.piece === 'thumb' ? ['thumbart'] : []
    const skip = new Set(['kometa', 'titlecard', 'backdrop', 'collection', 'thumbart'])
    const keys = [...thumbFirst, ...Object.keys(all).filter(k => !skip.has(k))]
    designs.value = keys.flatMap(k => (all[k]?.presets || []).map(p => ({ id: `${k}:${p.id}`, template: k, preset: p.id, name: p.name || p.id,
      group: k === 'thumbart' ? 'Thumb art designs' : 'Poster designs', options: p.options || {} })))
    design.value = (designs.value.find(d => d.template === 'thumbart') || designs.value.find(d => d.preset === 'stock-poster') || designs.value[0])?.id || ''
  } catch { /* the options still show, without a design to use */ }
}
// The same start as the editor and "Send thumb art": a poster design's logo is
// made for a tall poster, so it starts at 150% on the 16:9 canvas.
const options = computed<PresetOptions>(() => {
  const o: Record<string, unknown> = { ...(chosenDesign.value?.options || {}) }
  if (props.piece === 'thumb' && chosenDesign.value?.template !== 'thumbart') {
    for (const k of ['uniform_logo_max_w', 'uniform_logo_max_h']) if (o[k] != null) o[k] = Number(o[k]) * 1.5
  }
  return { ...o, canvas_mode: props.piece === 'thumb' ? 'thumb' : 'square' } as PresetOptions
})
let run = 0
watch([() => picked.value?.url, design], async () => {
  madeImage.value = null
  const p = picked.value, d = chosenDesign.value, mine = ++run
  if (!p || p.kind !== 'base' || !d) return
  try {
    let logo: string | null = logos.value[0]?.url || null
    if (logo && tmdbId.value) {
      const best = await pickLogo(tmdbId.value, !!props.item.is_tv, options.value as Record<string, unknown>)
      if (best === null) logo = null
      else if (best && logos.value.some(l => l.url === best)) logo = best
    }
    if (mine !== run) return
    const data = await render.preview({ key: props.item.key, title: props.item.title, year: props.item.year,
      mediaType: props.item.is_tv ? 'tv-show' : 'movie', library_id: props.item.library_id ?? undefined },
      p.url, logo, options.value, d.template, d.preset, false, true)
    if (mine === run && data?.image_base64) madeImage.value = `data:image/jpeg;base64,${data.image_base64}`
  } catch (e) { if (mine === run) say(`Couldn't make it: ${(e as Error).message}`, true) }
})

// ── Sending ──────────────────────────────────────────────────────────────
const bar = ref<HTMLElement | null>(null)
useBottomBar(bar)
const sending = ref(false)
const note = ref('')
const noteBad = ref(false)
function say(text: string, bad = false) { note.value = text; noteBad.value = bad }
const canSend = computed(() => !!picked.value && !!targets.value.length && !sending.value && (picked.value.kind !== 'base' || !!madeImage.value))
const names = (list: string[]) => list.length < 2 ? list.join('') : `${list.slice(0, -1).join(', ')} and ${list[list.length - 1]}`
const asset = useAssetServerSend(() => props.item, props.piece === 'logo' ? 'logo' : 'backdrop')

async function post(path: string, body: Record<string, unknown>) {
  const res = await fetch(`${apiBase}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
}
async function send() {
  const p = picked.value
  if (!canSend.value || !p) return
  sending.value = true
  say('')
  const data = p.kind === 'base' ? madeImage.value : p.data || null
  const url = data ? null : p.url
  const shownNow = preview.value || ''
  const list = targets.value
  try {
    let ok: string[] = []
    let bad: string[] = []
    if (!made.value) {
      const r = await asset.sendTo(list.map(c => c.server_id), { data, url })
      ok = r.sent.map(s => s.serverId)
      bad = r.failed.map(f => `${f.label}: ${f.message}`)
    } else {
      const results = await Promise.allSettled(list.map(c => props.piece === 'square_art'
        ? post('/api/plex/send-square-art', { rating_key: c.rating_key, ...(url ? { art_url: url } : { art_data: data }), is_tv: !!props.item.is_tv,
            is_collection: false, library_id: props.item.library_id != null ? String(props.item.library_id) : null })
        : post('/api/media-server/send-thumb-art', { rating_key: c.rating_key, server_id: c.server_id, ...(url ? { image_url: url } : { image_data: data }),
            is_tv: !!props.item.is_tv, notify: false })))
      results.forEach((r, i) => { if (r.status === 'fulfilled') ok.push(list[i]!.server_id); else bad.push(`${list[i]!.server}: ${(r.reason as Error).message}`) })
      if (ok.length && props.piece === 'thumb') {
        void notifySendSummary({ ratingKey: props.item.key, serverIds: ok, assets: ['thumb_art'], templateId: chosenDesign.value?.template,
          presetId: chosenDesign.value?.preset, libraryId: props.item.library_id, title: props.item.title, year: props.item.year, imageData: data, imageUrl: url })
      }
    }
    if (ok.length) {
      justSent.value = { ...justSent.value, ...Object.fromEntries(ok.map(id => [id, shownNow])) }
      picked.value = null
      emit('sent')
    }
    const sentTo = names(list.filter(c => ok.includes(c.server_id)).map(c => c.server))
    say([sentTo && `${props.label} sent to ${sentTo}.`, bad.length && `Not sent. ${bad.join('; ')}`].filter(Boolean).join(' '), bad.length > 0)
  } catch (e) {
    say(`Not sent: ${(e as Error).message}`, true)
  } finally {
    sending.value = false
  }
}

onMounted(() => { void load(); if (made.value) void loadDesigns() })
</script>

<template>
  <div class="ta" :class="`ta-${piece}`">
    <section aria-label="On your servers">
      <div class="ta-yours">
        <figure v-for="c in copies" :key="c.server_id">
          <div class="ta-pic">
            <img v-if="justSent[c.server_id] || !broken.has(c.id)" :src="srcOf(c)" :alt="`${label} on ${c.server}`" @error="broken = new Set(broken).add(c.id)" />
            <span v-else class="ta-none">No {{ word }} yet</span>
          </div>
          <figcaption>
            <label v-if="copies.length > 1" class="ta-server" title="Send the one you pick to this server">
              <input type="checkbox" :checked="to.has(c.server_id)" :disabled="sending" @change="toggleServer(c.server_id)" /> {{ c.server }}
            </label>
            <span v-else class="ta-server">{{ c.server }}</span>
            <span v-if="c.note" class="ta-dim">{{ c.note }}</span>
          </figcaption>
        </figure>
      </div>
    </section>

    <section v-if="made && ready.length" :aria-label="`Ready-made ${word}`">
      <h2 class="ta-h">Ready-made <small>{{ ready.length }} from MediUX</small></h2>
      <div class="ta-grid">
        <button v-for="i in ready" :key="i.url" type="button" class="ta-opt" :class="{ on: isPicked(i) }" :aria-pressed="isPicked(i)" @click="pick(i, 'ready')">
          <span class="ta-pic"><img :src="thumbOf(i)" alt="" loading="lazy" referrerpolicy="no-referrer" @error="onThumbError(i)" /></span>
          <span class="ta-src">{{ i.mediux_creator || 'MediUX' }}</span>
        </button>
      </div>
    </section>

    <section :aria-label="made ? `Make ${word}` : `Pick a ${word}`">
      <div class="ta-head">
        <h2 class="ta-h">{{ made ? 'Make one' : `Pick a ${word}` }} <small v-if="shown.length">{{ shown.length }}</small></h2>
        <label v-if="made && designs.length" class="ta-design">Design
          <select v-model="design">
            <optgroup v-for="g in designGroups" :key="g.g" :label="g.g"><option v-for="d in g.list" :key="d.id" :value="d.id">{{ d.name }}</option></optgroup>
          </select>
        </label>
        <div v-if="sources.length > 1 || hasTextless" class="ta-chips" role="group" aria-label="Show only">
          <template v-if="sources.length > 1">
            <button type="button" class="ta-chip" :class="{ on: !from }" :aria-pressed="!from" @click="from = ''">All</button>
            <button v-for="s in sources" :key="s" type="button" class="ta-chip" :class="{ on: from === s }" :aria-pressed="from === s" @click="from = s">{{ NAMES[s] || s }}</button>
          </template>
          <button v-if="hasTextless" type="button" class="ta-chip" :class="{ on: textless }" :aria-pressed="textless" @click="textless = !textless">No text</button>
        </div>
        <UiButton v-if="made" size="sm" class="ta-more" @click="emit('edit')">More options</UiButton>
      </div>
      <p v-if="loadError" class="ta-dim" role="status">{{ loadError }}</p>
      <div class="ta-grid" :aria-busy="loading">
        <button v-if="!made" type="button" class="ta-opt ta-upload" :class="{ on: picked?.kind === 'upload', over }" @click="file?.click()"
          @dragover.prevent="over = true" @dragleave="over = false" @drop.prevent="take($event.dataTransfer?.files?.[0])">
          <span class="ta-pic"><img v-if="picked?.kind === 'upload'" :src="picked.data" alt="" /><span v-else>Upload or drop a file</span></span>
          <span class="ta-src">Your own</span>
        </button>
        <template v-if="loading"><span v-for="n in 7" :key="n" class="ta-opt ta-wait"><span class="ta-pic" /></span></template>
        <button v-for="i in shown.slice(0, limit)" :key="i.url" type="button" class="ta-opt" :class="{ on: isPicked(i) }" :aria-pressed="isPicked(i)"
          @click="pick(i, made ? 'base' : 'ready')">
          <span class="ta-pic"><img :src="thumbOf(i)" alt="" loading="lazy" referrerpolicy="no-referrer" @error="onThumbError(i)" /></span>
          <span class="ta-src">{{ i.mediux_creator || sourceName(i) }}<template v-if="i.language && i.language !== 'xx'"> · {{ i.language.toUpperCase() }}</template></span>
        </button>
      </div>
      <UiButton v-if="shown.length > limit" class="ta-all" @click="limit += PAGE * 2">Show more ({{ shown.length - limit }})</UiButton>
      <p v-if="!loading && !loadError && !shown.length" class="ta-dim">Nothing found on TMDb, Fanart.tv, TVDB or MediUX.</p>
      <input ref="file" type="file" accept="image/*" hidden @change="take(($event.target as HTMLInputElement).files?.[0]); ($event.target as HTMLInputElement).value = ''" />
    </section>

    <div v-if="picked || note" ref="bar" class="ta-bar" :class="{ bad: noteBad && !picked }">
      <template v-if="picked">
        <span class="ta-pic ta-bar-pic" :class="{ busy: picked.kind === 'base' && rendering }"><img v-if="preview" :src="preview" alt="Your pick" /></span>
        <span class="ta-bar-text">
          <strong>{{ picked.kind === 'base' ? (madeImage ? chosenDesign?.name : 'Making it…') : `${label}: ${picked.name}` }}</strong>
          <span v-if="note || renderError" class="ta-bad" role="alert">{{ note || renderError }}</span>
          <span v-else-if="!targets.length" class="ta-bad">Tick a server above.</span>
        </span>
        <UiButton :disabled="sending" @click="picked = null">Cancel</UiButton>
        <UiButton variant="primary" :busy="sending" :disabled="!canSend" @click="send">Send to {{ names(targets.map(c => c.server)) || '…' }}</UiButton>
      </template>
      <template v-else><span class="ta-bar-text" role="status">{{ note }}</span><UiButton size="sm" @click="note = ''">OK</UiButton></template>
    </div>
  </div>
</template>

<style scoped>
.ta { --shape: 16 / 9; --big: 420px; --small: 220px; display: flex; flex-direction: column; gap: var(--space-5); }
.ta-square_art { --shape: 1; --big: 240px; --small: 150px; }
.ta-logo { --shape: 2.2; --big: 340px; --small: 190px; }
.ta-yours { display: flex; flex-wrap: wrap; gap: var(--space-4); }
.ta-yours figure { margin: 0; flex: 1 1 200px; max-width: var(--big); min-width: 0; }
.ta-yours figcaption { display: flex; flex-direction: column; gap: 2px; margin-top: var(--space-2); }
.ta-server { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-body); width: fit-content; }
.ta-pic { display: flex; align-items: center; justify-content: center; aspect-ratio: var(--shape); overflow: hidden; border: 1px solid var(--border); border-radius: var(--radius-md); background: color-mix(in srgb, var(--text-primary) 5%, transparent); }
.ta-pic img { width: 100%; height: 100%; object-fit: cover; display: block; }
/* A logo needs a dark ground whatever the theme: most are white. */
.ta-logo .ta-pic { background: #2b3140; }
.ta-logo .ta-pic img { object-fit: contain; padding: 10%; }
.ta-none, .ta-dim { font-size: var(--fs-small); color: var(--text-secondary); }
.ta-logo .ta-none, .ta-logo .ta-upload .ta-pic { color: #cbd3e1; }
.ta-head { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-4); margin-bottom: var(--space-3); }
.ta-h { margin: 0; font-size: var(--fs-title, 1rem); font-weight: 600; }
.ta-h small { font-size: var(--fs-small); font-weight: 400; color: var(--text-secondary); margin-left: 4px; }
section > .ta-h { margin-bottom: var(--space-3); }
.ta-design { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-small); color: var(--text-secondary); min-width: 0; }
.ta-design select { min-height: 34px; max-width: 260px; }
.ta-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.ta-chip { min-height: 30px; padding: 0 12px; border: 1px solid var(--border); border-radius: 999px; background: transparent; color: var(--text-secondary); font-size: var(--fs-small); cursor: pointer; }
.ta-chip:hover { color: var(--text-primary); }
.ta-chip.on { border-color: var(--accent); color: var(--accent); background: color-mix(in srgb, var(--accent) 10%, transparent); }
.ta-more { margin-left: auto; }
.ta-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(calc(50% - 6px), var(--small)), 1fr)); gap: var(--space-3); }
.ta-opt { display: flex; flex-direction: column; gap: 4px; padding: 0; background: none; border: 0; color: inherit; text-align: left; cursor: pointer; min-width: 0; font: inherit; }
.ta-opt .ta-pic { width: 100%; }
.ta-opt:hover .ta-pic, .ta-opt:focus-visible .ta-pic, .ta-opt.over .ta-pic { border-color: var(--accent); }
.ta-opt.on .ta-pic { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accent); }
.ta-src { font-size: var(--fs-caption); color: var(--text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ta-upload .ta-pic { border-style: dashed; font-size: var(--fs-small); color: var(--text-secondary); text-align: center; }
.ta-wait { pointer-events: none; }
.ta-all { margin-top: var(--space-3); }
.ta-bar { position: sticky; bottom: var(--space-3); z-index: 5; display: flex; align-items: center; gap: var(--space-3); padding: var(--space-3) var(--space-4); border: 1px solid var(--border); border-radius: var(--radius-lg, 12px); background: var(--surface); box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35); }
.ta-bar-pic { height: 92px; width: auto; flex: none; }
.ta-thumb .ta-bar-pic { height: 130px; }
.ta-square_art .ta-bar-pic { height: 130px; }
.ta-bar-pic.busy { opacity: 0.5; }
.ta-bar-text { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 2px; overflow-wrap: anywhere; font-size: var(--fs-body); }
.ta-bad { color: var(--danger); font-size: var(--fs-small); }
.ta-bar.bad .ta-bar-text { color: var(--danger); }
@media (max-width: 640px) {
  .ta-yours figure { flex: 0 1 calc(50% - var(--space-4)); min-width: 130px; }
  .ta-yours figure:only-child { flex-basis: 100%; }
  .ta-bar { flex-wrap: wrap; padding: var(--space-3); bottom: 0; }
  .ta-bar-pic, .ta-thumb .ta-bar-pic, .ta-square_art .ta-bar-pic { height: 64px; }
  .ta-bar-text { flex: 1 1 50%; }
  .ta-bar > :deep(button) { flex: 1 1 auto; min-height: 44px; }
  .ta-more { margin-left: 0; }
  .ta-chip { min-height: 40px; }
}
</style>
