<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { PosterModeRule, RulePieces } from '@/stores/settings'
import { fetchRuleCounts, ruleMatchCounts } from '@/services/posterModes'
import { getApiBase } from '@/services/apiBase'

const props = defineProps<{
  groupId: string
  rules: PosterModeRule[]
  availableLabels: string[]
  // The group has a Plex library (Plex label rules can match).
  hasPlex: boolean
  // 'Radarr' / 'Sonarr': which app a tag rule reads for this group's media type.
  arrLabel: string
  // The linked Radarr/Sonarr instance, if any (tag rules can match).
  arrInstanceId?: string | null
  // Labels or tags can match here (a Plex library or a linked Radarr/Sonarr).
  canRule?: boolean
  // v1.9.89: poster presets ("template:preset" ids) for a Simposter design rule.
  presets?: { id: string; name: string }[]
  // v1.9.104: a rule's other pieces.
  isTv?: boolean
  thumbPresets?: { id: string; name?: string }[]
  cardPresets?: { id: string; name?: string }[]
  // v1.9.107: the library's design preset name, shown in the options that use it.
  designPresetName?: string
}>()
const designLabel = computed(() => props.designPresetName ? ` (${props.designPresetName})` : ' (none set)')

const emit = defineEmits<{
  (e: 'update:rules', rules: PosterModeRule[]): void
}>()

function rulePresetValue(rule: PosterModeRule): string {
  return rule.presetId ? `${rule.templateId || 'uniformlogo'}:${rule.presetId}` : ''
}
function setRulePreset(i: number, value: string) {
  const [t, p] = value.includes(':') ? value.split(':') : ['uniformlogo', value]
  update(i, value ? { templateId: t || 'uniformlogo', presetId: p || null } : { templateId: null, presetId: null })
}

// v1.9.104: a rule's other pieces (season posters, backdrop, thumb art,
// title cards). A piece left out is the same as the library.
const openPieces = ref<Set<number>>(new Set())
function togglePieces(i: number) {
  const next = new Set(openPieces.value)
  if (next.has(i)) next.delete(i)
  else next.add(i)
  openPieces.value = next
}
type PieceName = keyof RulePieces
function pieceCount(rule: PosterModeRule): number {
  const p = rule.pieces || {}
  return (['season', 'backdrop', 'thumb', 'titlecard'] as PieceName[])
    .filter(k => p[k] && (props.isTv || (k !== 'season' && k !== 'titlecard'))).length
}
function setPiece(i: number, key: PieceName, value: RulePieces[PieceName] | null) {
  const pieces: RulePieces = { ...(props.rules[i]?.pieces || {}) }
  if (value) (pieces as Record<string, unknown>)[key] = value
  else delete pieces[key]
  update(i, { pieces: Object.keys(pieces).length ? pieces : null })
}
function sel(e: Event): string {
  return (e.target as HTMLSelectElement).value
}
function seasonValue(rule: PosterModeRule): string {
  return rule.pieces?.season?.source || ''
}
function seasonPresetValue(rule: PosterModeRule): string {
  const s = rule.pieces?.season
  return s?.presetId ? `${s.templateId || 'uniformlogo'}:${s.presetId}` : ''
}
function onSeason(i: number, v: string) {
  setPiece(i, 'season', v ? { source: v as 'series' | 'design' | 'server' } : null)
}
function onSeasonPreset(i: number, v: string) {
  const [t, p] = v.includes(':') ? v.split(':') : ['uniformlogo', v]
  setPiece(i, 'season', { source: 'design', templateId: v ? t || 'uniformlogo' : null, presetId: v ? p : null })
}
// v1.9.105: a MediUX rule's "Until then". '' = the library's choice.
function waitingValue(rule: PosterModeRule): string {
  const w = rule.pieces?.poster
  if (!w) return ''
  if (w.waiting === 'server') return 'server'
  return w.presetId ? `${w.templateId || 'uniformlogo'}:${w.presetId}` : 'design'
}
function onWaiting(i: number, v: string) {
  if (!v) { setPiece(i, 'poster', null); return }
  if (v === 'server' || v === 'design') { setPiece(i, 'poster', { waiting: v }); return }
  const [t, p] = v.includes(':') ? v.split(':') : ['uniformlogo', v]
  setPiece(i, 'poster', { waiting: 'design', templateId: t || 'uniformlogo', presetId: p || null })
}
const isMediux = (rule: PosterModeRule) => rule.mode === 'mediux' || rule.mode === 'mediux_overlay'

function sendValue(rule: PosterModeRule, key: 'backdrop' | 'thumb' | 'titlecard'): string {
  const p = rule.pieces?.[key]
  return p ? (p.send ? 'send' : 'off') : ''
}
function onSend(i: number, key: 'backdrop' | 'thumb' | 'titlecard', v: string) {
  if (!v) { setPiece(i, key, null); return }
  const cur = (props.rules[i]?.pieces?.[key] || {}) as { presetId?: string | null }
  setPiece(i, key, key === 'backdrop' ? { send: v === 'send' } : { send: v === 'send', presetId: v === 'send' ? cur.presetId || null : null })
}
function onPiecePreset(i: number, key: 'thumb' | 'titlecard', v: string) {
  setPiece(i, key, { send: true, presetId: v || null })
}

const labelListId = computed(() => `pm-labels-${props.groupId}`)
const tagListId = computed(() => `pm-tags-${props.groupId}`)
const counts = computed(() => ruleMatchCounts.value[props.groupId] || [])
const knownTags = ref<string[]>([])

async function loadTags() {
  knownTags.value = []
  if (!props.arrInstanceId) return
  try {
    const res = await fetch(`${getApiBase()}/api/arr/${encodeURIComponent(props.arrInstanceId)}/tags`)
    if (res.ok) knownTags.value = (await res.json()).tags || []
  } catch {
    /* suggestions only */
  }
}
watch(() => props.arrInstanceId, loadTags, { immediate: true })

// Counts as of now (a scan may have matched titles since the last Save).
async function loadCounts() {
  const id = props.groupId
  if (!id) return
  const perRule = await fetchRuleCounts(id)
  if (perRule && props.groupId === id) ruleMatchCounts.value = { ...ruleMatchCounts.value, [id]: perRule }
}
watch(() => props.groupId, loadCounts, { immediate: true })

function update(i: number, patch: Partial<PosterModeRule>) {
  emit('update:rules', props.rules.map((r, idx) => (idx === i ? { ...r, ...patch } : r)))
}
function remove(i: number) {
  emit('update:rules', props.rules.filter((_, idx) => idx !== i))
}
function add() {
  const source: PosterModeRule['source'] = props.hasPlex || !props.arrInstanceId ? 'plex_label' : 'arr_tag'
  emit('update:rules', [...props.rules, { source, value: '', mode: 'overlay_only' }])
}
function sourceOf(rule: PosterModeRule): PosterModeRule['source'] {
  return rule.source || 'plex_label'
}
/** Why a rule can't match anything right now, or ''. */
function inactiveNote(rule: PosterModeRule): string {
  if (sourceOf(rule) === 'arr_tag' && !props.arrInstanceId) return `no ${props.arrLabel} linked`
  if (sourceOf(rule) === 'plex_label' && !props.hasPlex) return 'no Plex library in this group'
  return ''
}
</script>

<template>
  <div class="mode-rules">
    <template v-if="canRule !== false || rules.length">
    <span class="rules-title">Poster plan rules</span>
<details class="rules-help">
      <summary>How rules work</summary>
      A title with the Plex label, or with the tag in the linked {{ arrLabel }}, gets that poster plan instead.
      "Keep server poster" wins over the others and "Simposter design" loses to them; a plan set by hand in the editor or Batch Edit wins over every rule.
      "Simposter design" with a preset draws those titles with it, in webhooks and scans.
      The library design preset is the Preset in the Library default's Poster box (or its Design preset box when the poster isn't Simposter design).
      A MediUX rule's "Until then" says what those titles get while none of your ranked creators has the piece ("the library's choice" is the library's own Until then when its poster is MediUX; otherwise the library design preset only while "Also auto-send when a library scan finds a new title" is on, else the server's poster).
      "+ overlays" draws a preset's overlays on that poster: the one picked for the title, else the overlay preset from the poster setup guide, else this library's design preset, else the preset last used on it.
    </details>
    <div v-for="(rule, i) in rules" :key="i" class="rule-row">
      <select
        :value="sourceOf(rule)"
        class="rule-select"
        @change="update(i, { source: ($event.target as HTMLSelectElement).value as PosterModeRule['source'] })"
      >
        <option v-if="hasPlex || sourceOf(rule) === 'plex_label'" value="plex_label">Plex label</option>
        <option v-if="arrInstanceId || sourceOf(rule) === 'arr_tag'" value="arr_tag">{{ arrLabel }} tag</option>
      </select>
      <input
        :value="rule.value"
        type="text"
        class="rule-input"
        :placeholder="sourceOf(rule) === 'arr_tag' ? 'tag' : 'label text'"
        :list="sourceOf(rule) === 'arr_tag' ? tagListId : labelListId"
        @input="update(i, { value: ($event.target as HTMLInputElement).value })"
      />
      <select
        :value="rule.mode"
        class="rule-select"
        @change="update(i, { mode: ($event.target as HTMLSelectElement).value as PosterModeRule['mode'] })"
      >
        <option value="full">Simposter design</option>
        <option value="mediux">MediUX (auto pick)</option>
        <option value="mediux_overlay">MediUX (auto pick) + overlays</option>
        <option value="leave_alone">Keep server poster</option>
        <option value="overlay_only">Server poster + overlays</option>
      </select>
      <select
        v-if="rule.mode === 'full'"
        :value="rulePresetValue(rule)"
        class="rule-select"
        aria-label="Preset for this rule"
        @change="setRulePreset(i, ($event.target as HTMLSelectElement).value)"
      >
        <option value="">Library design preset{{ designLabel }}</option>
        <option v-for="p in presets || []" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
      <select
        v-if="isMediux(rule)"
        :value="waitingValue(rule)"
        class="rule-select"
        aria-label="Until a ranked creator has it"
        title="What these titles get while none of your ranked creators has the piece"
        @change="onWaiting(i, sel($event))"
      >
        <option value="">Until then: the library's choice</option>
        <option value="server">Until then: keep the server's</option>
        <option value="design">Until then: the library design preset{{ designLabel }}</option>
        <option v-for="p in presets || []" :key="p.id" :value="p.id">Until then: make it with {{ p.name }}</option>
      </select>
      <button type="button" class="rule-pieces-btn" :class="{ on: openPieces.has(i) }"
              :aria-expanded="openPieces.has(i)" title="Season posters, backdrop, thumb art and title cards for these titles"
              @click="togglePieces(i)">
        Other pieces<span v-if="pieceCount(rule)" class="rule-pieces-n">{{ pieceCount(rule) }}</span>
      </button>
      <span v-if="inactiveNote(rule)" class="rule-inactive">{{ inactiveNote(rule) }}</span>
      <span v-else-if="counts[i] != null" class="rule-count">{{ counts[i] }} title{{ counts[i] === 1 ? '' : 's' }} matched</span>
      <button type="button" class="rule-remove" title="Remove rule" @click="remove(i)">✕</button>
      <div v-if="openPieces.has(i)" class="rule-pieces">
        <template v-if="isTv">
          <span class="rp-label">Season posters</span>
          <div class="rp-fields">
            <select :value="seasonValue(rule)" class="rule-select" aria-label="Season posters for this rule" @change="onSeason(i, sel($event))">
              <option value="">Same as library</option>
              <option value="series">Same as the poster</option>
              <option value="design">Simposter design</option>
              <option value="server">Keep the server's</option>
            </select>
            <select v-if="seasonValue(rule) === 'design'" :value="seasonPresetValue(rule)" class="rule-select" aria-label="Season poster preset for this rule" @change="onSeasonPreset(i, sel($event))">
              <option value="">The library design preset{{ designLabel }}</option>
              <option v-for="p in presets || []" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
          </div>
        </template>
        <span class="rp-label">Backdrop</span>
        <div class="rp-fields">
          <select :value="sendValue(rule, 'backdrop')" class="rule-select" aria-label="Backdrop for this rule" @change="onSend(i, 'backdrop', sel($event))">
            <option value="">Same as library</option>
            <option value="send">Send it</option>
            <option value="off">Don't send</option>
          </select>
        </div>
        <span class="rp-label">Thumb art</span>
        <div class="rp-fields">
          <select :value="sendValue(rule, 'thumb')" class="rule-select" aria-label="Thumb art for this rule" @change="onSend(i, 'thumb', sel($event))">
            <option value="">Same as library</option>
            <option value="send">Send it</option>
            <option value="off">Don't send</option>
          </select>
          <select v-if="sendValue(rule, 'thumb') === 'send'" :value="rule.pieces?.thumb?.presetId || ''" class="rule-select" aria-label="Thumb art preset for this rule" @change="onPiecePreset(i, 'thumb', sel($event))">
            <option value="">The library's thumb art preset</option>
            <option v-for="p in thumbPresets || []" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
          </select>
        </div>
        <template v-if="isTv">
          <span class="rp-label">Title cards</span>
          <div class="rp-fields">
            <select :value="sendValue(rule, 'titlecard')" class="rule-select" aria-label="Title cards for this rule" @change="onSend(i, 'titlecard', sel($event))">
              <option value="">Same as library</option>
              <option value="send">Send them</option>
              <option value="off">Don't send</option>
            </select>
            <select v-if="sendValue(rule, 'titlecard') === 'send'" :value="rule.pieces?.titlecard?.presetId || ''" class="rule-select" aria-label="Title card preset for this rule" @change="onPiecePreset(i, 'titlecard', sel($event))">
              <option value="">The library's title card preset</option>
              <option v-for="p in cardPresets || []" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
            </select>
          </div>
        </template>
        <span class="rp-help">For new titles this rule matches, sent automatically like the Library default. "Send it" uses the library's source (a MediUX title's title cards still come from MediUX first; the preset is used while no creator has one).</span>
      </div>
    </div>
    <datalist :id="labelListId">
      <option v-for="l in availableLabels" :key="l" :value="l" />
    </datalist>
    <datalist :id="tagListId">
      <option v-for="t in knownTags" :key="t" :value="t" />
    </datalist>
    <button type="button" class="rule-add" @click="add">+ Add rule</button>
    </template>
  </div>
</template>

<style scoped>
.mode-rules {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.rules-title {
  font-weight: 500;
  font-size: var(--fs-small);
  color: var(--text-primary);
}

.rules-help {
  font-size: var(--fs-caption);
  color: var(--text-muted);
  line-height: 1.45;
}
.rules-help > summary { cursor: pointer; color: var(--text-secondary); font-size: var(--fs-small); width: fit-content; }
.rules-help[open] > summary { margin-bottom: 6px; }

.rule-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.02);
}

.rule-input,
.rule-select {
  padding: 6px 10px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: inherit;
  font-size: var(--fs-small);
}

.rule-input {
  flex: 1 1 140px;
  min-width: 0;
}

.rule-count {
  font-size: var(--fs-meta);
  color: var(--accent);
}

.rule-inactive {
  font-size: var(--fs-meta);
  color: #fbbf24;
}

.rule-pieces-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--fs-meta);
  cursor: pointer;
}

.rule-pieces-btn.on,
.rule-pieces-btn:hover {
  color: var(--text-primary);
  border-color: rgba(61, 214, 183, 0.5);
}

.rule-pieces-n {
  min-width: 16px;
  padding: 0 5px;
  border-radius: 8px;
  background: rgba(61, 214, 183, 0.18);
  color: var(--accent);
  font-size: var(--fs-caption);
  text-align: center;
}

.rule-pieces {
  flex-basis: 100%;
  display: grid;
  grid-template-columns: 110px minmax(0, 1fr);
  align-items: center;
  gap: 6px 10px;
  margin: 2px 0 6px;
  padding: 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.015);
}

.rp-label {
  font-size: var(--fs-caption);
  color: var(--text-secondary);
}

.rp-fields {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
}

.rp-fields .rule-select {
  max-width: 100%;
  min-width: 0;
}

.rp-help {
  grid-column: 1 / -1;
  font-size: var(--fs-caption);
  color: var(--text-muted);
  line-height: 1.35;
}

@media (max-width: 600px) {
  .rule-pieces { grid-template-columns: minmax(0, 1fr); gap: 3px; }
  .rule-pieces .rp-label:not(:first-child) { margin-top: 6px; }
}

.rule-remove {
  padding: 4px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
}

.rule-remove:hover {
  color: #ff6b6b;
  border-color: rgba(255, 107, 107, 0.5);
}

.rule-add {
  align-self: flex-start;
  padding: 6px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(61, 214, 183, 0.1);
  color: var(--accent);
  font-size: var(--fs-meta);
  cursor: pointer;
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .rule-count { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .rule-inactive { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .rule-remove:hover { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .rule-pieces-n { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .rule-pieces { border-color: rgba(0, 0, 0, 0.08); background: rgba(0, 0, 0, 0.02); }
:root[data-theme='light'] .rule-add { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .rule-row { border-color: rgba(0, 0, 0, 0.1); background: rgba(0, 0, 0, 0.015); }
</style>
