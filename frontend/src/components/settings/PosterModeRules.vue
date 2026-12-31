<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { PosterModeRule, RulePieces } from '@/stores/settings'
import { fetchRuleCounts, ruleMatchCounts } from '@/services/posterModes'
import { getApiBase } from '@/services/apiBase'
import PlanBox, { type PlanValue } from '@/components/common/PlanBox.vue'
import { piecesFor, PIECE_LABELS, ruleKey, ruleName, ruleSets, stackFor, type StackPiece } from '@/services/ruleStack'

const props = defineProps<{
  // Settings prints the order sentence above the rules itself.
  hideOrder?: boolean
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
  // The group's design and overlay design ids, and its "If missing" ('server',
  // 'design' for its own design, or another design's id).
  designId?: string
  overlayId?: string
  missingChoice?: string
  // No server in the group takes thumb art: not offered (a rule that has it shows it).
  noThumb?: boolean
  // What each piece gets from the group, shown after "Library default".
  libraryDefaults?: Partial<Record<StackPiece, string>>
}>()
// Without Plex there are no Plex labels, only tags.
const labelOrTag = computed(() => (props.hasPlex ? `A Plex label or a ${props.arrLabel} tag` : `A ${props.arrLabel} tag`))
const nameOf = (id?: string) => (id ? props.presets?.find(p => p.id === id)?.name || id.split(':').pop() || '' : '')
const groupDesign = computed(() => `Group default${props.designPresetName ? `: ${props.designPresetName}` : ' (no design set)'}`)
const groupOverlay = computed(() => `Group default${props.overlayId ? `: ${nameOf(props.overlayId)}` : ' (no design set)'}`)
const groupMissing = computed(() => !props.missingChoice ? 'Group default' : `Group default: ${props.missingChoice === 'server' ? "keep the server's"
  : props.missingChoice === 'design' ? props.designPresetName || 'its design' : nameOf(props.missingChoice)}`)
const groupHas = (piece: StackPiece) => (props.libraryDefaults?.[piece] ? `Group default: ${props.libraryDefaults[piece].replace(': ', ', ')}` : 'Group default')

const emit = defineEmits<{
  (e: 'update:rules', rules: PosterModeRule[]): void
}>()

function rulePresetValue(rule: PosterModeRule): string {
  return rule.presetId ? `${rule.templateId || 'uniformlogo'}:${rule.presetId}` : ''
}
// pr-116 edits: a MediUX + overlays rule's own poster overlay preset.
function ruleOverlayValue(rule: PosterModeRule): string {
  return rule.overlayPresetId ? `${rule.overlayTemplateId || 'uniformlogo'}:${rule.overlayPresetId}` : ''
}

// v1.9.104: a rule's other pieces (season posters, backdrop, thumb art,
// title cards). A piece left out is the same as the library.
const openPieces = ref<Set<number>>(new Set())
// v2.2.0 release 3: Other pieces and Try a title fold under Advanced. A rule
// that already sets another piece keeps showing it, so nothing set is hidden.
const showAdv = ref(false)
const showPieces = (rule: PosterModeRule, i: number) => showAdv.value || pieceCount(rule) > 0 || openPieces.value.has(i)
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
const isMediux = (rule: PosterModeRule) => rule.mode === 'mediux' || rule.mode === 'mediux_overlay'

// v2.1.21: the rule's poster plan in the same box as the library and the editor.
function rulePlan(rule: PosterModeRule): PlanValue {
  const overlay = ruleOverlayValue(rule) || 'inherit'
  const missing = waitingValue(rule)
  const design = rulePresetValue(rule)
  switch (rule.mode) {
    case 'full': return { from: 'design', overlay: '', missing, design }
    case 'mediux': return { from: 'mediux', overlay: '', missing, design }
    case 'mediux_overlay': return { from: 'mediux', overlay, missing, design }
    case 'overlay_only': return { from: 'server', overlay, missing, design }
    case 'leave_alone': return { from: 'leave', overlay: '', missing, design }
    default: return { from: '', overlay: '', missing, design }
  }
}
function splitId(v: string): [string, string | null] {
  const [t, p] = v.includes(':') ? v.split(':') : ['uniformlogo', v]
  return [t || 'uniformlogo', p || null]
}
function onRulePlan(i: number, nv: PlanValue) {
  const rule = props.rules[i]
  if (!rule) return
  const patch: Partial<PosterModeRule> = {}
  const withOverlays = nv.overlay !== ''
  patch.mode = nv.from === 'design' ? 'full'
    : nv.from === 'mediux' ? (withOverlays ? 'mediux_overlay' : 'mediux')
    : nv.from === 'server' ? 'overlay_only'
    : nv.from === 'leave' ? 'leave_alone'
    : 'library'
  if (nv.from === 'mediux' || nv.from === 'server') {
    if (withOverlays && nv.overlay !== 'inherit') {
      const [t, p] = splitId(nv.overlay)
      patch.overlayTemplateId = t
      patch.overlayPresetId = p
    } else {
      patch.overlayTemplateId = null
      patch.overlayPresetId = null
    }
  }
  if (nv.from === 'design') {
    if (nv.design) {
      const [t, p] = splitId(nv.design)
      patch.templateId = t
      patch.presetId = p
    } else {
      patch.templateId = null
      patch.presetId = null
    }
  }
  if (nv.from === 'mediux' && nv.missing !== waitingValue(rule)) {
    const pieces: RulePieces = { ...(rule.pieces || {}) }
    const v = nv.missing
    if (!v) delete pieces.poster
    else if (v === 'server' || v === 'design') pieces.poster = { waiting: v }
    else {
      const [t, p] = splitId(v)
      pieces.poster = { waiting: 'design', templateId: t, presetId: p }
    }
    patch.pieces = Object.keys(pieces).length ? pieces : null
  }
  update(i, patch)
}

function sendValue(rule: PosterModeRule, key: 'backdrop' | 'thumb' | 'titlecard'): string {
  const p = rule.pieces?.[key]
  // v1.9.128: keep the server's title cards, with a title card preset's overlays
  if (key === 'titlecard' && p && !p.send && rule.pieces?.titlecard?.overlayPresetId) return 'overlays'
  // v1.9.137: keep the server's thumb art, with a thumb art preset's overlays
  if (key === 'thumb' && p && !p.send && rule.pieces?.thumb?.overlayPresetId) return 'overlays'
  if (p?.send && p.source === 'mediux') return 'mediux'
  return p ? (p.send ? 'send' : 'off') : ''
}
function onSend(i: number, key: 'backdrop' | 'thumb' | 'titlecard', v: string) {
  if (!v) { setPiece(i, key, null); return }
  const cur = (props.rules[i]?.pieces?.[key] || {}) as { presetId?: string | null; overlayPresetId?: string | null;
    mediuxOverlayPresetId?: string | null }
  if (v === 'mediux') {
    // v1.9.128: From MediUX; the library's choice while no ranked creator has it
    setPiece(i, key, key === 'titlecard'
      ? { send: true, source: 'mediux', mediuxOverlayPresetId: cur.mediuxOverlayPresetId || null }
      : { send: true, source: 'mediux' })
    return
  }
  if (key === 'titlecard' && v === 'overlays') {
    setPiece(i, key, { send: false, overlayPresetId: cur.overlayPresetId || props.cardPresets?.[0]?.id || null })
    return
  }
  if (key === 'thumb' && v === 'overlays') {
    setPiece(i, key, { send: false, overlayPresetId: cur.overlayPresetId || props.thumbPresets?.[0]?.id || null })
    return
  }
  setPiece(i, key, key === 'backdrop' ? { send: v === 'send' } : { send: v === 'send', presetId: v === 'send' ? cur.presetId || null : null })
}
function onPiecePreset(i: number, key: 'thumb' | 'titlecard', v: string) {
  setPiece(i, key, { send: true, presetId: v || null })
}
function onMediuxCardOverlays(i: number, v: string) {
  setPiece(i, 'titlecard', { send: true, source: 'mediux', mediuxOverlayPresetId: v || null })
}
function onThumbOverlayPreset(i: number, v: string) {
  setPiece(i, 'thumb', v ? { send: false, overlayPresetId: v } : { send: false })
}
function onCardOverlayPreset(i: number, v: string) {
  setPiece(i, 'titlecard', v ? { send: false, overlayPresetId: v } : { send: false })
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
// v1.9.121: what each rule sets (lit) and leaves to the library (dimmed).
const pieceList = computed(() => piecesFor(!!props.isTv).filter(p => p !== 'thumb' || !props.noThumb || props.rules.some(r => r.pieces?.thumb)))
const showThumb = (rule: PosterModeRule) => !props.noThumb || !!rule.pieces?.thumb
function chips(rule: PosterModeRule): { piece: StackPiece; label: string; value: string | null }[] {
  return pieceList.value.filter(p => p !== 'thumb' || showThumb(rule)).map(piece => ({ piece, label: PIECE_LABELS[piece], value: ruleSets(rule, piece) }))
}
function onChip(i: number, piece: StackPiece) {
  if (piece !== 'poster' && !openPieces.value.has(i)) togglePieces(i)
}

// v1.9.121: "Try a title": tick the labels or tags a title has, see which rule
// decides each piece.
const tryHave = ref<Set<string>>(new Set())
const tryChoices = computed(() => {
  const seen = new Set<string>()
  const out: { key: string; text: string }[] = []
  for (const r of props.rules) {
    if (!r.value?.trim()) continue
    const k = ruleKey(r)
    if (seen.has(k)) continue
    seen.add(k)
    out.push({ key: k, text: (r.source === 'arr_tag' ? `${props.arrLabel} tag ` : 'Plex label ') + r.value.trim() })
  }
  return out
})
function toggleTry(k: string) {
  const next = new Set(tryHave.value)
  if (next.has(k)) next.delete(k)
  else next.add(k)
  tryHave.value = next
}
const tryRows = computed(() => stackFor(props.rules, tryHave.value, !!props.isTv).filter(r => pieceList.value.includes(r.piece)))
function deciderText(i: number | null): string {
  if (i == null) return tryHave.value.size ? 'No ticked rule sets it' : ''
  const r = props.rules[i]
  return r ? `Rule ${i + 1}: ${ruleName(r, !!props.isTv)}` : ''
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
    <span v-if="!hideOrder" class="rules-title">Poster plan rules</span>
<details class="rules-help rules-how-fold">
      <summary>How rules work together</summary>
      <ol class="how-steps">
        <li>A title uses <b>every</b> rule whose label or tag it has.</li>
        <li>Each piece ({{ pieceList.map(p => PIECE_LABELS[p].toLowerCase()).join(', ') }}) is decided on its own, only by the rules that set it.</li>
        <li><b>Group default</b> means the rule leaves that piece alone (shown dimmed below).</li>
        <li>If two rules set a piece differently, the hands-off choice wins: <b>Don't touch</b>, <b>Keep the server's</b> or <b>Don't send</b>. If they still tie, the higher rule wins (for the poster, a Plex label rule beats a tag rule first).</li>
        <li>Order: a followed MediUX set, then a choice on the title, then tag rules, then the group's artwork. Don't touch or Server's poster on a title always wins.</li>
        <li>A piece no rule sets follows the group's artwork (step 3). A plan you set by hand on a title beats every rule, and a MediUX set you follow sends its own pieces.</li>
      </ol>
      <p>
      {{ hasPlex ? `The label is a Plex label, or a tag in the linked ${arrLabel}.` : `The tag is one in the linked ${arrLabel}.` }}
      Each rule's poster box works like the group's: <b>From</b> picks where the poster comes from,
      <b>Overlays</b> sits beside MediUX or the server's poster, and <b>If missing</b> (MediUX only) is what the title
      gets while none of your creators has the poster, and for pieces a followed set doesn't have.
      For the poster, "Don't touch" beats "Server's poster" and MediUX, and those beat "Simposter design".
      Overlays come from the design picked for the title, else the rule's overlay design, else this group's
      overlay design, else its design, whether or not scans make posters. They're drawn as soon as a title gets the tag.
      </p>
    </details>
    <div v-for="(rule, i) in rules" :key="i" class="rule-row">
      <span class="rule-num" :title="`Rule ${i + 1}: wins a tie with the rules below it`">{{ i + 1 }}</span>
      <span class="rule-word">When a title has the</span>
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
      <button type="button" class="rule-remove" title="Remove rule" :aria-label="`Remove rule ${i + 1}`" @click="remove(i)">✕</button>
      <PlanBox
        class="rule-plan"
        :value="rulePlan(rule)"
        :presets="presets || []"
        :aria-prefix="`Rule ${i + 1} poster`"
        explain
        :inherit-from-label="groupHas('poster')"
        inherit-from-hint="This rule leaves the poster alone. Set its other pieces below."
        :inherit-overlay-label="groupOverlay"
        :inherit-missing-label="groupMissing"
        :inherit-design-label="designId ? groupDesign : undefined"
        :inherit-design-id="designId"
        :inherit-overlay-id="overlayId"
        :inherit-missing="missingChoice"
        @change="onRulePlan(i, $event)"
      />
      <select
        v-if="isMediux(rule) && isTv"
        :value="rule.cardOverlayPresetId || ''"
        class="rule-select"
        aria-label="Overlays on this rule's MediUX title cards"
        title="A title card design whose overlays go on the MediUX title cards of these shows"
        @change="update(i, { cardOverlayPresetId: sel($event) || null })"
      >
        <option value="">Title card overlays: group default</option>
        <option v-for="p in cardPresets || []" :key="p.id" :value="p.id">Title card overlays from {{ p.name || p.id }}</option>
      </select>
      <button v-if="showPieces(rule, i)" type="button" class="rule-pieces-btn" :class="{ on: openPieces.has(i) }"
              :aria-expanded="openPieces.has(i)" title="Season posters, backdrop, thumb art and title cards for these titles"
              @click="togglePieces(i)">
        Other pieces<span v-if="pieceCount(rule)" class="rule-pieces-n">{{ pieceCount(rule) }}</span>
      </button>
      <span v-if="inactiveNote(rule)" class="rule-inactive">{{ inactiveNote(rule) }}</span>
      <span v-else-if="counts[i] != null" class="rule-count" :class="{ none: !counts[i] }">{{ counts[i] ? `${counts[i]} title${counts[i] === 1 ? '' : 's'} matched` : 'No titles match yet' }}</span>
      <div v-if="showPieces(rule, i)" class="rule-sets" :aria-label="`What rule ${i + 1} sets`">
        <button v-for="c in chips(rule)" :key="c.piece" type="button" class="set-chip" :class="{ set: c.value }"
                :title="c.value ? `This rule sets ${c.label.toLowerCase()}: ${c.value}` : `Group default: this rule leaves ${c.label.toLowerCase()} alone`"
                @click="onChip(i, c.piece)">
          <span class="set-name">{{ c.label }}</span>
          <span class="set-val">{{ c.value || 'group default' }}</span>
        </button>
      </div>
      <div v-if="openPieces.has(i)" class="rule-pieces">
        <template v-if="isTv">
          <span class="rp-label">Season posters</span>
          <div class="rp-fields">
            <select :value="seasonValue(rule)" class="rule-select" aria-label="Season posters for this rule" @change="onSeason(i, sel($event))">
              <option value="">{{ groupHas('season') }}</option>
              <option value="series">Same as the poster</option>
              <option value="design">Simposter design</option>
              <option value="server">Keep the server's</option>
            </select>
            <select v-if="seasonValue(rule) === 'design'" :value="seasonPresetValue(rule)" class="rule-select" aria-label="Season poster design for this rule" @change="onSeasonPreset(i, sel($event))">
              <option value="">{{ groupDesign }}</option>
              <option v-for="p in (presets || []).filter(p => p.id !== designId || p.id === seasonPresetValue(rule))" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
          </div>
        </template>
        <span class="rp-label">Backdrop</span>
        <div class="rp-fields">
          <select :value="sendValue(rule, 'backdrop')" class="rule-select" aria-label="Backdrop for this rule" @change="onSend(i, 'backdrop', sel($event))">
            <option value="">{{ groupHas('backdrop') }}</option>
            <option value="send">Send it (from the group's source)</option>
            <option value="mediux">From MediUX</option>
            <option value="off">Don't send</option>
          </select>
        </div>
        <span v-if="showThumb(rule)" class="rp-label">Thumb art</span>
        <div v-if="showThumb(rule)" class="rp-fields">
          <select :value="sendValue(rule, 'thumb')" class="rule-select" aria-label="Thumb art for this rule" @change="onSend(i, 'thumb', sel($event))">
            <option value="">{{ groupHas('thumb') }}</option>
            <option value="send">Make it with a design</option>
            <option value="mediux">From MediUX</option>
            <option value="off">Don't send</option>
            <option value="overlays" :disabled="!(thumbPresets || []).length">Keep the server's, with overlays</option>
          </select>
          <select v-if="sendValue(rule, 'thumb') === 'overlays'" :value="rule.pieces?.thumb?.overlayPresetId || ''" class="rule-select" aria-label="Thumb art overlays for this rule" @change="onThumbOverlayPreset(i, sel($event))">
            <option v-for="p in thumbPresets || []" :key="p.id" :value="p.id">Overlays from {{ p.name || p.id }}</option>
          </select>
          <select v-if="sendValue(rule, 'thumb') === 'send'" :value="rule.pieces?.thumb?.presetId || ''" class="rule-select" aria-label="Thumb art design for this rule" @change="onPiecePreset(i, 'thumb', sel($event))">
            <option value="">Group default</option>
            <option v-for="p in thumbPresets || []" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
          </select>
        </div>
        <template v-if="isTv">
          <span class="rp-label">Title cards</span>
          <div class="rp-fields">
            <select :value="sendValue(rule, 'titlecard')" class="rule-select" aria-label="Title cards for this rule" @change="onSend(i, 'titlecard', sel($event))">
              <option value="">{{ groupHas('titlecard') }}</option>
              <option value="send">Make them with a design</option>
              <option value="mediux">From MediUX</option>
              <option value="off">Don't send</option>
              <option value="overlays" :disabled="!(cardPresets || []).length">Keep the server's, with overlays</option>
            </select>
            <select v-if="sendValue(rule, 'titlecard') === 'mediux'" :value="rule.pieces?.titlecard?.mediuxOverlayPresetId || ''" class="rule-select" aria-label="Overlays on this rule's MediUX title cards" @change="onMediuxCardOverlays(i, sel($event))">
              <option value="">Group default</option>
              <option value="none">No overlays</option>
              <option v-for="p in cardPresets || []" :key="p.id" :value="p.id">Overlays from {{ p.name || p.id }}</option>
            </select>
            <select v-if="sendValue(rule, 'titlecard') === 'overlays'" :value="rule.pieces?.titlecard?.overlayPresetId || ''" class="rule-select" aria-label="Title card overlays for this rule" @change="onCardOverlayPreset(i, sel($event))">
              <option v-for="p in cardPresets || []" :key="p.id" :value="p.id">Overlays from {{ p.name || p.id }}</option>
            </select>
            <select v-if="sendValue(rule, 'titlecard') === 'send'" :value="rule.pieces?.titlecard?.presetId || ''" class="rule-select" aria-label="Title card design for this rule" @change="onPiecePreset(i, 'titlecard', sel($event))">
              <option value="">Group default</option>
              <option v-for="p in cardPresets || []" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
            </select>
          </div>
        </template>
        <span class="rp-help">For new titles this rule matches, sent automatically like the group's artwork. "Send it" sends the backdrop from the group's source, TMDb or MediUX. "Make it with a design" and "Make them with a design" use the design picked next to them (a MediUX title's title cards still come from MediUX; the design is used while no creator has one). "From MediUX" takes the piece from your creators' sets and follows it; while no creator has it, the title gets what the group would send.<template v-if="showThumb(rule)"> MediUX thumb art, and overlays on the server's thumb art, go to Jellyfin and Emby only.</template></span>
      </div>
    </div>
    <div v-if="showAdv && tryChoices.length" class="rules-try">
      <span class="how-title">Try a title</span>
      <span class="try-help">Tick the labels or tags a title has to see which rule decides each piece.</span>
      <div class="try-chips">
        <button v-for="c in tryChoices" :key="c.key" type="button" class="try-chip" :class="{ on: tryHave.has(c.key) }"
                :aria-pressed="tryHave.has(c.key)" @click="toggleTry(c.key)">
          <span aria-hidden="true">{{ tryHave.has(c.key) ? '✓' : '+' }}</span> {{ c.text }}
        </button>
      </div>
      <table class="try-table">
        <thead><tr><th>Piece</th><th>Gets</th><th>Decided by</th></tr></thead>
        <tbody>
          <tr v-for="row in tryRows" :key="row.piece" v-flash:row="`${row.text}|${row.rule}`" :class="{ lib: row.rule == null }">
            <td>{{ row.label }}</td>
            <td>{{ row.rule == null && libraryDefaults?.[row.piece] ? `${row.text} (${libraryDefaults[row.piece]})` : row.text }}</td>
            <td>{{ deciderText(row.rule) }}<span v-if="row.tie" class="try-tie"> (rules disagreed; hands-off choice won)</span></td>
          </tr>
        </tbody>
      </table>
    </div>
    <datalist :id="labelListId">
      <option v-for="l in availableLabels" :key="l" :value="l" />
    </datalist>
    <datalist :id="tagListId">
      <option v-for="t in knownTags" :key="t" :value="t" />
    </datalist>
    <div class="rule-foot">
      <button type="button" class="rule-add" @click="add">+ Add rule</button>
      <button v-if="rules.length" type="button" class="rule-adv" :aria-expanded="showAdv" @click="showAdv = !showAdv">
        {{ showAdv ? 'Hide advanced' : 'Advanced: other pieces and Try a title' }}
      </button>
    </div>
    </template>
  </div>
</template>

<style scoped>
.rule-foot { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.rule-adv { background: none; border: none; padding: 4px 0; color: var(--text-secondary); font-size: var(--fs-small); cursor: pointer; text-decoration: underline; text-underline-offset: 3px; }
.rule-adv:hover { color: var(--text-primary); }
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
.rules-how-fold p { margin: 8px 0 0; }
.rules-help[open] > summary { margin-bottom: 6px; }

.rule-plan { flex: 1 1 100%; order: 0; }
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

.rule-count.none { color: var(--text-secondary); }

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

.rule-word { color: var(--text-secondary, inherit); font-size: var(--fs-small); white-space: nowrap; }
.rule-num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 22px;
  border-radius: 50%;
  background: rgba(61, 214, 183, 0.16);
  color: var(--accent);
  font-size: var(--fs-caption);
  font-weight: 600;
}

.rules-how,
.rules-try {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid rgba(61, 214, 183, 0.22);
  border-radius: 8px;
  background: rgba(61, 214, 183, 0.04);
}

.how-title {
  font-size: var(--fs-small);
  font-weight: 500;
  color: var(--text-primary);
}

.how-steps {
  margin: 0;
  padding-left: 20px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  font-size: var(--fs-caption);
  color: var(--text-secondary);
  line-height: 1.4;
}

.how-steps b { color: var(--text-primary); font-weight: 500; }

.rule-sets {
  flex-basis: 100%;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.set-chip {
  display: inline-flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 1px;
  padding: 4px 9px;
  border: 1px dashed rgba(255, 255, 255, 0.12);
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  font-size: var(--fs-caption);
  text-align: left;
  cursor: pointer;
  opacity: 0.6;
}

.set-chip.set {
  border: 1px solid rgba(61, 214, 183, 0.55);
  background: rgba(61, 214, 183, 0.12);
  color: var(--text-primary);
  opacity: 1;
}

.set-name { font-size: var(--fs-caption); color: var(--text-secondary); }
.set-chip.set .set-val { color: var(--accent); font-weight: 500; }
.set-val { font-style: italic; }
.set-chip.set .set-val { font-style: normal; }

.try-help { font-size: var(--fs-caption); color: var(--text-muted); }

.try-chips { display: flex; flex-wrap: wrap; gap: 6px; }

.try-chip {
  padding: 4px 10px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--fs-caption);
  cursor: pointer;
}

.try-chip.on {
  border-color: rgba(61, 214, 183, 0.6);
  background: rgba(61, 214, 183, 0.14);
  color: var(--text-primary);
}

.try-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--fs-caption);
}

.try-table th {
  text-align: left;
  font-weight: 500;
  color: var(--text-muted);
  padding: 3px 6px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.try-table td {
  padding: 4px 6px;
  color: var(--text-primary);
  border-bottom: 1px solid rgba(255, 255, 255, 0.04);
  vertical-align: top;
}

.try-table tr.lib td { color: var(--text-muted); }
.try-tie { color: var(--text-muted); }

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
:root[data-theme='light'] .rule-count:not(.none) { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .rule-inactive { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .rule-remove:hover { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .rule-pieces-n { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .rule-pieces { border-color: rgba(0, 0, 0, 0.08); background: rgba(0, 0, 0, 0.02); }
:root[data-theme='light'] .rule-add { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .rule-row { border-color: rgba(0, 0, 0, 0.1); background: rgba(0, 0, 0, 0.015); }
:root[data-theme='light'] .rule-num,
:root[data-theme='light'] .set-chip.set .set-val { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .set-chip { border-color: rgba(0, 0, 0, 0.18); }
:root[data-theme='light'] .try-table th { border-bottom-color: rgba(0, 0, 0, 0.1); }
:root[data-theme='light'] .try-table td { border-bottom-color: rgba(0, 0, 0, 0.05); }
</style>
