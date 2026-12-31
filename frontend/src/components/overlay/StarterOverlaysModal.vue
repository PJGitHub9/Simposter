<script setup lang="ts">
// Ready-made overlays, listed from the simposter-assets repo (bundled copies as
// the fallback; backend/api/overlay_starters.py). Adding one downloads
// its images from the creator's repo into "Your images" (backend/api/overlay_starters.py).
// v2.1.1-beta.9: a grid of cards, each with a picture of what the overlay
// adds (the starter's "preview"), filtered by group; a card opens a larger view.
// v2.1.1-beta.12: one grid for all groups (no half-empty rows per group), with
// the group and "Added" in a line above the name instead of over the picture.
// v2.1.1-beta.13: tabs for what a starter is drawn on (posters, title cards,
// thumb art), with the groups as filters inside each tab.
// v2.1.2: a starter you added that has a newer version in simposter-assets
// says "Update available", and its Replace becomes a highlighted Update.
// v2.1.5: "Show on" one of your own movies or shows: every picture is the
// starter drawn on that title with its own values (backend/overlay_try.py),
// before you add it. Overlays people submitted are in a Community group.
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { titleYear } from '@/utils/titleYear'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'
import TitlePicker, { type PickedTitle } from './TitlePicker.vue'
import { confirmDialog } from '@/composables/useConfirm'

interface Starter {
  id: string
  name: string
  description: string
  credit: { author?: string; url?: string }
  layers: number
  installed: boolean
  /** v2.1.2: added, and simposter-assets has a newer version than the copy added. */
  update_available?: boolean
  needs_version: string | null
  source: string | null
  group?: string
  shape?: string
  preview_url?: string | null
  /** v2.1.5: the GitHub account that submitted it (Community group). */
  community_author?: string | null
}
interface Group { id: string; name: string }
type Shape = 'poster' | 'card' | 'thumb'

// inline: the same content as a section of the Starters page, not a window.
const props = defineProps<{ kind?: Shape; focus?: string; inline?: boolean }>()
const emit = defineEmits<{ close: []; added: [configId: string] }>()
const apiBase = getApiBase()
const starters = ref<Starter[]>([])
const groups = ref<Group[]>([])
const groupFilter = ref<string>('all')
const SHAPES: Array<{ id: Shape; name: string }> = [
  { id: 'poster', name: 'Posters' },
  { id: 'card', name: 'Title cards' },
  { id: 'thumb', name: 'Thumb art & backdrops' },
]
const shapeFilter = ref<Shape>(props.kind || 'poster')
const shapeOf = (s: Starter): Shape => (s.shape === 'card' || s.shape === 'thumb' ? s.shape : 'poster')
const shapeCount = (k: Shape) => starters.value.filter(s => shapeOf(s) === k).length
const onlyUpdates = ref(false)
const updates = computed(() => starters.value.filter(s => s.update_available))
const updateCount = (k: Shape) => updates.value.filter(s => shapeOf(s) === k).length
const inShape = computed(() => starters.value.filter(s => shapeOf(s) === shapeFilter.value && (!onlyUpdates.value || s.update_available)))
const pickShape = (k: Shape) => { shapeFilter.value = k; groupFilter.value = 'all' }
/** Show only the starters with an update, on the first tab that has one. */
const showUpdates = () => {
  onlyUpdates.value = true
  groupFilter.value = 'all'
  if (!updateCount(shapeFilter.value)) shapeFilter.value = SHAPES.find(t => updateCount(t.id))?.id || shapeFilter.value
}
const loading = ref(true)
const busy = ref<string | null>(null)
const message = ref<{ id: string; ok: boolean; text: string } | null>(null)
const open = ref<Starter | null>(null)
const brokenPreview = ref<Set<string>>(new Set())

const groupOf = (s: Starter) => s.group || 'other'
const groupName = (id: string) => groups.value.find(g => g.id === id)?.name || 'Other'
const usedGroups = computed(() => groups.value.filter(g => inShape.value.some(s => groupOf(s) === g.id)))
const shown = computed(() => usedGroups.value
  .filter(g => groupFilter.value === 'all' || groupFilter.value === g.id)
  .map(g => ({ ...g, items: inShape.value.filter(s => groupOf(s) === g.id) })))
const shownItems = computed(() => shown.value.flatMap(g => g.items))

// v2.1.5: one of your titles to show every starter on, remembered in this browser.
const TRY_KEY = 'simposter.starterTryTitle'
const tryTitle = ref<PickedTitle | null>((() => { try { return JSON.parse(localStorage.getItem(TRY_KEY) || 'null') } catch { return null } })())
const brokenTry = ref<Set<string>>(new Set())
const setTryTitle = (t: PickedTitle | null) => {
  tryTitle.value = t
  brokenTry.value = new Set()
  try { if (t) localStorage.setItem(TRY_KEY, JSON.stringify(t)); else localStorage.removeItem(TRY_KEY) } catch { /* private window */ }
}
/** Title cards are drawn on a show; a movie keeps their sample pictures. */
const canTry = (s: Starter) => !!tryTitle.value && !brokenTry.value.has(s.id) && !(shapeOf(s) === 'card' && tryTitle.value.kind !== 'show')
const trySrc = (s: Starter) => `${apiBase}/api/overlay-starters/${encodeURIComponent(s.id)}/try?rating_key=${encodeURIComponent(tryTitle.value!.rating_key)}`
/** The starter on your title, else its preview through Simposter's image proxy (cached on the server). */
const previewSrc = (s: Starter) => (canTry(s) ? trySrc(s)
  : s.preview_url && !brokenPreview.value.has(s.id) ? `${apiBase}/api/proxy-image?url=${encodeURIComponent(s.preview_url)}`
    : null)
const markBroken = (s: Starter) => {
  if (canTry(s)) brokenTry.value = new Set([...brokenTry.value, s.id])
  else brokenPreview.value = new Set([...brokenPreview.value, s.id])
}
const picAlt = (s: Starter) => (canTry(s) ? `${s.name} on ${tryTitle.value!.title}` : `${s.name} on a sample picture`)
const tryNote = computed(() => (tryTitle.value && tryTitle.value.kind !== 'show' && shapeFilter.value === 'card'
  ? 'Title cards are drawn on a show, so these use the sample pictures. Pick a show to see them on it.' : ''))
const authorOf = (s: Starter) => s.credit.author || s.community_author || ''
// Only http(s) links from a starter's credit are used: a shared file could carry
// a javascript: link (v2.2.0).
const safeLink = (url?: string) => (url && /^https?:\/\//i.test(url.trim()) ? url.trim() : '')
const initials = (name: string) => name.replace(/\s*-\s*.*$/, '').split(/\s+/).slice(0, 2).map(w => w[0] || '').join('').toUpperCase()

const load = async (refresh = false) => {
  loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/overlay-starters${refresh ? '?refresh=true' : ''}`)
    if (res.ok) {
      const data = await res.json()
      starters.value = data.starters || []
      groups.value = data.groups?.length ? data.groups : [{ id: 'other', name: 'Other' }]
      if (groupFilter.value !== 'all' && !inShape.value.some(s => groupOf(s) === groupFilter.value)) groupFilter.value = 'all'
      // Open on the tab you were on, unless it has none and posters do.
      if (!shapeCount(shapeFilter.value) && shapeCount('poster')) shapeFilter.value = 'poster'
      brokenPreview.value = new Set()
      if (onlyUpdates.value && !updates.value.length) onlyUpdates.value = false
      // Opened from an overlay's "Update available": show that starter.
      const f = props.focus && !open.value ? starters.value.find(x => x.id === props.focus) : null
      if (f) { shapeFilter.value = shapeOf(f); open.value = f }
    }
  } finally {
    loading.value = false
  }
}

const add = async (s: Starter) => {
  if (s.update_available && !(await confirmDialog({
    title: `Update "${s.name}" to its new version?`,
    message: 'Any changes you made to your copy (layers, rules, notes) are replaced. Designs that use it stay linked.',
    confirmLabel: 'Update',
    danger: true,
  }))) return
  if (s.installed && !s.update_available && !(await confirmDialog({
    title: `Replace "${s.name}" with the latest shipped version?`,
    message: 'Any changes you made to it (layers, rules, notes) are lost. Designs that use it stay linked.',
    confirmLabel: 'Replace',
    danger: true,
  }))) return
  busy.value = s.id
  message.value = null
  try {
    const res = await fetch(`${apiBase}/api/overlay-starters/${encodeURIComponent(s.id)}/install${s.installed ? '?replace=true' : ''}`, { method: 'POST' })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    const missing = (data.missing || []).length
    const updated = !!s.update_available
    message.value = {
      id: s.id, ok: missing === 0,
      text: missing ? `${updated ? 'Updated' : 'Added'}, but ${missing} image(s) couldn't be downloaded.`
        : updated ? 'Updated. Designs that use it get the new version on their next render.' : 'Added. Tick it in a design to use it.',
    }
    s.installed = true
    s.update_available = false
    emit('added', data.config_id)
  } catch (e) {
    message.value = { id: s.id, ok: false, text: e instanceof Error ? e.message : String(e) }
  } finally {
    busy.value = null
  }
}

const buttonLabel = (s: Starter) => (busy.value === s.id ? (s.update_available ? 'Updating...' : 'Adding...')
  : s.needs_version ? `Needs ${s.needs_version}` : s.update_available ? 'Update' : s.installed ? 'Replace' : 'Add')
const buttonClass = (s: Starter) => ({ quiet: s.installed && !s.update_available, update: !!s.update_available && !s.needs_version })

/** Keep my copy: stop offering this version's update. */
const keep = async (s: Starter) => {
  busy.value = s.id
  try {
    const res = await fetch(`${apiBase}/api/overlay-starters/${encodeURIComponent(s.id)}/keep`, { method: 'POST' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    s.update_available = false
    message.value = { id: s.id, ok: true, text: "Kept your copy. You'll see the next update when there is one." }
    if (onlyUpdates.value && !updates.value.length) onlyUpdates.value = false
  } catch (e) {
    message.value = { id: s.id, ok: false, text: e instanceof Error ? e.message : String(e) }
  } finally {
    busy.value = null
  }
}

const onKey = (e: KeyboardEvent) => {
  if (e.key !== 'Escape') return
  if (open.value) open.value = null
  else if (!props.inline) emit('close')
}
onMounted(() => { load(); window.addEventListener('keydown', onKey) })
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body" :disabled="inline">
    <div :class="inline ? 'so-inline' : 'so-backdrop'" @click.self="!inline && emit('close')">
      <div class="so-modal" :role="inline ? 'region' : 'dialog'" :aria-modal="inline ? undefined : 'true'" aria-labelledby="so-title">
        <header class="so-head">
          <div>
            <component :is="inline ? 'h2' : 'h3'" id="so-title">Ready-made overlays</component>
            <p class="so-intro">Ready-made overlays. Add one, then tick it in a design to use it.</p>
          </div>
          <span class="so-head-actions">
            <button type="button" class="so-link" :disabled="loading" title="Look for new or updated starter overlays" @click="load(true)">Check for new</button>
            <button v-if="!inline" type="button" class="so-close" aria-label="Close" @click="emit('close')">✕</button>
          </span>
        </header>

        <div v-if="!loading && updates.length" class="so-updates" role="status">
          <span class="so-updates-dot" aria-hidden="true"></span>
          <span>{{ updates.length === 1 ? `"${updates[0]!.name}" has` : `${updates.length} overlays you added have` }} a new version. Press <strong>Update</strong> to get it.</span>
          <button v-if="!onlyUpdates" type="button" class="so-link" @click="showUpdates">Show {{ updates.length === 1 ? 'it' : 'them' }}</button>
          <button v-else type="button" class="so-link" @click="onlyUpdates = false">Show all</button>
        </div>

        <div class="so-tabs" role="tablist" aria-label="What the overlay goes on">
          <button v-for="t in SHAPES" :key="t.id" type="button" role="tab" class="so-tab" :class="{ on: shapeFilter === t.id }"
            :aria-selected="shapeFilter === t.id" @click="pickShape(t.id)">
            {{ t.name }} <span class="so-tab-count">{{ loading ? '' : shapeCount(t.id) }}</span>
            <span v-if="updateCount(t.id)" class="so-tab-dot" :title="`${updateCount(t.id)} with an update`" aria-hidden="true"></span>
          </button>
        </div>

        <div class="so-try">
          <span class="so-try-label">Show on</span>
          <button type="button" class="so-chip" :class="{ on: !tryTitle }" :aria-pressed="!tryTitle" @click="setTryTitle(null)">Sample pictures</button>
          <span v-if="tryTitle" class="so-chip on so-try-title" :title="`${tryTitle.title}${tryTitle.year ? ` (${tryTitle.year})` : ''}`">
            {{ titleYear(tryTitle.title, tryTitle.year) }}
            <button type="button" class="so-try-x" aria-label="Back to the sample pictures" @click="setTryTitle(null)">✕</button>
          </span>
          <TitlePicker class="so-try-pick" :placeholder="tryTitle ? 'Another of your titles' : 'One of your movies or shows'" @pick="setTryTitle" />
          <span v-if="tryNote" class="so-try-note">{{ tryNote }}</span>
        </div>

        <div v-if="!loading && usedGroups.length > 1" class="so-chips" role="group" aria-label="Show a group">
          <button type="button" class="so-chip" :class="{ on: groupFilter === 'all' }" :aria-pressed="groupFilter === 'all'" @click="groupFilter = 'all'">All</button>
          <button v-for="g in usedGroups" :key="g.id" type="button" class="so-chip" :class="{ on: groupFilter === g.id }"
            :aria-pressed="groupFilter === g.id" @click="groupFilter = g.id">{{ g.name }}</button>
        </div>

        <div class="so-body">
          <LoadingBlock v-if="loading" label="Loading ready-made overlays" kind="posters" :count="8" />
          <div v-else-if="!starters.length" class="so-empty">No ready-made overlays available. Check for new looks again.</div>
          <div v-else-if="!inShape.length" class="so-empty">No starter {{ shapeFilter === 'card' ? 'title card' : 'thumb art' }} overlays yet. Check for new ones later, or build your own with New {{ shapeFilter === 'card' ? 'title card' : 'thumb art' }} overlay.</div>
          <template v-else>
            <div class="so-grid" :class="{ wide: shapeFilter !== 'poster' }">
              <article v-for="s in shownItems" :key="s.id" class="so-card" :class="{ added: s.installed, 'has-update': s.update_available }">
                <button type="button" class="so-thumb" :aria-label="`Larger view of ${s.name}`" @click="open = s">
                  <img v-if="previewSrc(s)" :src="previewSrc(s)!" :alt="picAlt(s)" loading="lazy" @error="markBroken(s)" />
                  <span v-else class="so-thumb-empty" aria-hidden="true">{{ initials(s.name) }}</span>
                </button>
                <div class="so-card-body">
                  <div class="so-kicker">
                    <span>{{ groupName(groupOf(s)) }}</span>
                    <span v-if="s.update_available" class="so-update-tag">Update available</span>
                    <span v-else-if="s.installed" class="so-added">
                      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>
                      Added
                    </span>
                  </div>
                  <div class="so-name">{{ s.name }}</div>
                  <div class="so-desc">{{ s.description }}</div>
                  <div v-if="message?.id === s.id" class="so-msg" :class="{ bad: !message.ok }" role="status">{{ message.text }}</div>
                </div>
                <div class="so-card-foot">
                  <span class="so-meta">
                    <template v-if="authorOf(s)">by
                      <a v-if="safeLink(s.credit.url)" :href="safeLink(s.credit.url)" target="_blank" rel="noopener noreferrer">{{ authorOf(s) }}</a>
                      <template v-else>{{ authorOf(s) }}</template>
                    </template>
                  </span>
                  <span class="so-foot-btns">
                    <button v-if="s.update_available && !s.needs_version" type="button" class="so-link quiet" :disabled="busy !== null"
                      title="Keep your copy as it is and stop offering this update" @click="keep(s)">Keep mine</button>
                    <button type="button" class="so-btn" :class="buttonClass(s)" :disabled="busy !== null || !!s.needs_version"
                      :title="s.needs_version ? `Update Simposter to ${s.needs_version} or newer to ${s.update_available ? 'get this update' : 'add this'}` : s.update_available ? 'Swap your copy for the new version' : undefined" @click="add(s)">
                      {{ buttonLabel(s) }}
                    </button>
                  </span>
                </div>
              </article>
            </div>
          </template>
        </div>

        <!-- Larger view of one starter -->
        <div v-if="open" class="so-detail-backdrop" @click.self="open = null">
          <div class="so-detail" role="dialog" aria-modal="true" :aria-label="open.name">
            <div class="so-detail-pic" :class="{ wide: shapeOf(open) !== 'poster' }">
              <img v-if="previewSrc(open)" :src="previewSrc(open)!" :alt="picAlt(open)" @error="markBroken(open)" />
              <span v-else class="so-thumb-empty big" aria-hidden="true">{{ initials(open.name) }}</span>
            </div>
            <div class="so-detail-info">
              <div class="so-detail-group">{{ groupName(groupOf(open)) }}</div>
              <h4>{{ open.name }}</h4>
              <p v-if="open.update_available" class="so-update-note">A new version is out. <strong>Update</strong> swaps your copy for it, and any changes you made to your copy are replaced.</p>
              <p>{{ open.description }}</p>
              <p class="so-meta">
                {{ open.layers }} layer{{ open.layers === 1 ? '' : 's' }}
                <template v-if="authorOf(open)"> · by
                  <a v-if="safeLink(open.credit.url)" :href="safeLink(open.credit.url)" target="_blank" rel="noopener noreferrer">{{ authorOf(open) }}</a>
                  <template v-else>{{ authorOf(open) }}</template>
                </template>
              </p>
              <p v-if="open.community_author" class="so-meta">Shared by a Simposter user and checked before it was added here.</p>
              <p v-if="canTry(open)" class="so-meta">Drawn on {{ tryTitle!.title }} with its own values. Layers whose rules it doesn't meet aren't shown.</p>
              <div class="so-detail-try">
                <TitlePicker :kind="shapeOf(open) === 'card' ? 'show' : ''" :placeholder="tryTitle ? 'See it on another title' : 'See it on one of your titles'" @pick="setTryTitle" />
                <button v-if="tryTitle" type="button" class="so-link quiet" @click="setTryTitle(null)">Sample picture</button>
              </div>
              <p v-if="!previewSrc(open)" class="so-meta">No picture for this one yet.</p>
              <div v-if="message?.id === open.id" class="so-msg" :class="{ bad: !message.ok }" role="status">{{ message.text }}</div>
              <div class="so-detail-actions">
                <button type="button" class="so-btn" :class="buttonClass(open)" :disabled="busy !== null || !!open.needs_version" @click="add(open)">{{ buttonLabel(open) }}</button>
                <button v-if="open.update_available && !open.needs_version" type="button" class="so-link quiet" :disabled="busy !== null" @click="keep(open)">Keep mine</button>
                <button type="button" class="so-link" @click="open = null">Back</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.so-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.6); display: flex; align-items: center; justify-content: center; z-index: 1100; padding: 1rem; }
.so-modal { position: relative; width: min(1180px, 100%); height: min(88vh, 960px); display: flex; flex-direction: column; background: var(--surface, #1a1f2e); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; overflow: hidden; }
.so-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; padding: 1.1rem 1.25rem 0.6rem; }
.so-head h2, .so-head h3 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary, #fff); }
.so-intro { margin: 0.25rem 0 0; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b2); }
.so-head-actions { display: inline-flex; align-items: center; gap: 0.75rem; flex-shrink: 0; }
.so-link { background: none; border: none; padding: 0.25rem 0; color: var(--accent, #3dd6b7); font-size: var(--fs-meta); cursor: pointer; }
.so-link:disabled { opacity: 0.5; cursor: default; }
.so-close { background: none; border: none; color: var(--text-secondary, #8b95a7); font-size: var(--fs-lead); cursor: pointer; min-width: 32px; min-height: 32px; border-radius: 6px; }
.so-close:hover { background: rgba(255, 255, 255, 0.06); }
.so-tabs { display: flex; gap: 0.25rem; padding: 0 1.25rem; border-bottom: 1px solid var(--border, #2a2f3e); overflow-x: auto; scrollbar-width: none; }
.so-tab { flex-shrink: 0; padding: 0.55rem 0.85rem; min-height: 38px; background: none; border: none; border-bottom: 2px solid transparent; margin-bottom: -1px; color: var(--text-secondary, #9aa4b2); font-size: var(--fs-small); font-weight: 600; cursor: pointer; }
.so-tab:hover { color: var(--text-primary, #fff); }
.so-tab.on { color: var(--text-primary, #fff); border-bottom-color: var(--accent, #3dd6b7); }
.so-tab-count { display: inline-block; min-width: 1.3em; margin-left: 0.3rem; padding: 0 0.35rem; border-radius: 999px; background: rgba(255, 255, 255, 0.08); font-size: var(--fs-caption); color: var(--text-secondary, #9aa4b2); }
.so-try { display: flex; align-items: center; flex-wrap: wrap; gap: 0.45rem; padding: 0.7rem 1.25rem 0; }
.so-try-label { font-size: var(--fs-caption); font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-secondary, #8b95a7); }
.so-try-title { display: inline-flex; align-items: center; gap: 0.35rem; max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; cursor: default; }
.so-try-x { background: none; border: none; padding: 0 0.1rem; color: inherit; cursor: pointer; font-size: var(--fs-caption); }
.so-try-pick { width: 240px; }
.so-try-note { flex-basis: 100%; font-size: var(--fs-caption); color: var(--text-secondary, #8b95a7); }
.so-detail-try { display: flex; align-items: center; gap: 0.6rem; margin-top: 0.3rem; }
.so-detail-try > :first-child { flex: 1; }
.so-chips { display: flex; flex-wrap: wrap; gap: 0.4rem; padding: 0.75rem 1.25rem; border-bottom: 1px solid var(--border, #2a2f3e); }
.so-chip { padding: 0.3rem 0.75rem; min-height: 30px; border-radius: 999px; border: 1px solid var(--border, #2a2f3e); background: transparent; color: var(--text-secondary, #9aa4b2); font-size: var(--fs-meta); cursor: pointer; }
.so-chip:hover { color: var(--text-primary, #fff); }
.so-chip.on { border-color: rgba(61, 214, 183, 0.55); background: rgba(61, 214, 183, 0.12); color: var(--accent, #3dd6b7); }
.so-body { flex: 1; overflow-y: auto; padding: 1rem 1.25rem 1.25rem; }
.so-empty { padding: 2rem 0; text-align: center; font-size: var(--fs-body); color: var(--text-secondary, #8b95a7); }
.so-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(168px, 1fr)); gap: 0.8rem; }
.so-grid.wide { grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); }
.so-grid.wide .so-thumb { aspect-ratio: 16 / 9; }
.so-card { display: flex; flex-direction: column; border: 1px solid var(--border, #2a2f3e); border-radius: 10px; background: rgba(255, 255, 255, 0.02); overflow: hidden; }
.so-card.added { border-color: rgba(61, 214, 183, 0.35); }
.so-thumb { position: relative; display: block; width: 100%; aspect-ratio: 2 / 3; padding: 0; border: none; background: #0f121a; cursor: zoom-in; overflow: hidden; }
.so-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; transition: transform 0.2s ease; }
.so-thumb:hover img { transform: scale(1.03); }
.so-thumb:focus-visible { outline: 2px solid var(--accent, #3dd6b7); outline-offset: -2px; }
.so-thumb-empty { display: flex; align-items: center; justify-content: center; width: 100%; height: 100%; font-size: 2rem; font-weight: 700; letter-spacing: 0.04em; color: rgba(255, 255, 255, 0.25); background: linear-gradient(160deg, #1d2331, #10131b); }
.so-thumb-empty.big { font-size: 3rem; }
.so-kicker { display: flex; align-items: center; justify-content: space-between; gap: 0.4rem; margin-bottom: 0.2rem; font-size: var(--fs-caption); font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-secondary, #8b95a7); }
.so-kicker > span:first-child { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.so-added { display: inline-flex; align-items: center; gap: 0.2rem; flex-shrink: 0; color: var(--accent, #3dd6b7); }
.so-card-body { padding: 0.6rem 0.7rem 0.4rem; flex: 1; min-width: 0; }
.so-name { font-weight: 600; color: var(--text-primary, #fff); font-size: var(--fs-body); line-height: 1.3; }
.so-desc { margin-top: 0.25rem; font-size: var(--fs-meta); color: var(--text-secondary, #9aa4b2); line-height: 1.4; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.so-card-foot { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; padding: 0 0.7rem 0.65rem; }
.so-meta { font-size: var(--fs-caption); color: var(--text-secondary, #8b95a7); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.so-meta a { color: var(--accent, #3dd6b7); }
.so-msg { margin-top: 0.35rem; font-size: var(--fs-meta); color: var(--accent, #3dd6b7); }
.so-msg.bad { color: #f87171; }
.so-btn { flex-shrink: 0; min-height: 32px; padding: 0.3rem 0.85rem; font-size: var(--fs-small); border-radius: 6px; border: 1px solid rgba(61, 214, 183, 0.55); background: rgba(61, 214, 183, 0.16); color: var(--accent, #3dd6b7); font-weight: 600; cursor: pointer; }
.so-btn.quiet { background: transparent; border-color: var(--border, #2a2f3e); color: var(--text-secondary, #9aa4b2); }
/* v2.1.2: updates stand out in amber. */
.so-btn.update { background: #f5b84a; border-color: #f5b84a; color: #1a1406; }
.so-btn.update:hover:not(:disabled) { background: #ffc864; }
.so-card.has-update { border-color: rgba(245, 184, 74, 0.7); box-shadow: 0 0 0 1px rgba(245, 184, 74, 0.25); }
.so-update-tag { flex-shrink: 0; padding: 0.05rem 0.4rem; border-radius: 4px; background: rgba(245, 184, 74, 0.16); color: #f5b84a; }
.so-foot-btns { display: inline-flex; align-items: center; gap: 0.6rem; flex-shrink: 0; }
.so-link.quiet { color: var(--text-secondary, #9aa4b2); }
.so-tab-dot { display: inline-block; width: 7px; height: 7px; margin-left: 0.3rem; border-radius: 50%; background: #f5b84a; vertical-align: middle; }
.so-updates { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; margin: 0 1.25rem 0.6rem; padding: 0.5rem 0.75rem; border-radius: 8px; border: 1px solid rgba(245, 184, 74, 0.35); background: rgba(245, 184, 74, 0.08); font-size: var(--fs-small); color: var(--text-primary, #e8ebf0); }
.so-updates-dot { width: 8px; height: 8px; border-radius: 50%; background: #f5b84a; flex-shrink: 0; }
:root[data-theme='light'] .so-update-tag { color: #8a5a00; }
.so-update-note { padding: 0.45rem 0.6rem; border-radius: 6px; background: rgba(245, 184, 74, 0.1); border: 1px solid rgba(245, 184, 74, 0.3); color: var(--text-primary, #e8ebf0); font-size: var(--fs-small); }
.so-btn:disabled { opacity: 0.55; cursor: default; }
.so-detail-backdrop { position: absolute; inset: 0; background: rgba(8, 10, 16, 0.82); display: flex; align-items: center; justify-content: center; padding: 1.25rem; }
.so-detail { display: flex; gap: 1.25rem; width: min(720px, 100%); max-height: 100%; background: var(--surface, #1a1f2e); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; padding: 1rem; overflow: auto; }
.so-detail-pic { flex: 0 0 min(300px, 45%); aspect-ratio: 2 / 3; border-radius: 8px; overflow: hidden; background: #0f121a; }
.so-detail-pic.wide { flex-basis: min(380px, 55%); aspect-ratio: 16 / 9; align-self: flex-start; }
.so-detail-pic img { width: 100%; height: 100%; object-fit: cover; display: block; }
.so-detail-info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.4rem; }
.so-detail-info h4 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary, #fff); }
.so-detail-info p { margin: 0; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b2); line-height: 1.5; }
.so-detail-info .so-meta { white-space: normal; }
.so-detail-group { font-size: var(--fs-caption); font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-secondary, #8b95a7); }
.so-detail-actions { margin-top: auto; padding-top: 0.75rem; display: flex; align-items: center; gap: 1rem; }
@media (max-width: 560px) {
  .so-modal { height: 92vh; }
  .so-chips { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; }
  .so-chip { flex-shrink: 0; }
  .so-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.6rem; }
  .so-card-foot .so-meta { display: none; }
  .so-card-foot { justify-content: flex-end; }
  .so-btn { width: 100%; }
  .so-detail { flex-direction: column; }
  .so-detail-pic { flex-basis: auto; width: 60%; margin: 0 auto; }
  .so-try-pick { width: 100%; flex-basis: 100%; }
}
.so-inline { min-width: 0; }
.so-inline .so-modal { width: 100%; height: auto; }
.so-inline .so-detail-backdrop { position: fixed; z-index: 1100; }
.so-inline .so-detail { max-height: 90vh; }
.so-inline .so-try { padding-bottom: 0.2rem; }
@media (max-width: 560px) { .so-inline .so-modal { height: auto; } }
</style>

<style scoped>
/* light theme */
:root[data-theme='light'] .so-link { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-chip.on { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-card { background: rgba(0, 0, 0, 0.015); }
:root[data-theme='light'] .so-meta a { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-added { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-msg { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-msg.bad { color: color-mix(in srgb, #f87171 55%, black); }
:root[data-theme='light'] .so-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-btn.quiet { color: var(--text-secondary); }
:root[data-theme='light'] .so-detail-backdrop { background: rgba(240, 242, 246, 0.85); }
</style>
