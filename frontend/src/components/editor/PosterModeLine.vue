<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { dismissModeWarning, getOverlayOnlyPreset, groupIdFor, MODE_LABELS, modeReasonText, OVERLAY_ONLY_SOURCE, setPosterModes, type OverlayOnlyPreset, type PosterMode } from '@/services/posterModes'
import { useSettingsStore } from '@/stores/settings'
import { thumbSlot } from '@/services/thumbTargets'
import type { MovieInput } from '@/services/types'
import { stopFollowing } from '@/services/mediuxFollow'
import { getPosterPresets, overlayChoiceText, type PosterPreset } from '@/services/titleWindow'
import { confirmDialog } from '@/composables/useConfirm'
import { modeOf, picksOf, usePlanDraft } from '@/composables/usePlanDraft'
import type { PlanValue } from '@/components/common/PlanBox.vue'

const props = defineProps<{ movie: MovieInput; /** One line with Change, until it's opened. */ compact?: boolean }>()
const openBox = ref(false)

const emit = defineEmits<{ (e: 'mode', mode: string): void }>()

const apiBase = getApiBase()
const mode = ref<string>(props.movie.poster_mode || 'full')
const reason = ref<string>(props.movie.poster_mode_reason || '')
const warning = ref<string>(props.movie.poster_mode_warning || '')
const groupInfo = ref<{ id?: string } | null>(null)
// The group lookup decides which group the menu writes to; until it finishes
// the pseudo id (group-{type}-{library}) could be the wrong group.
const groupLoaded = ref(false)
let loadSeq = 0

const mediaType = computed<'movie' | 'tv'>(() => (props.movie.mediaType === 'tv-show' ? 'tv' : 'movie'))
const serverId = computed(() => props.movie.server_id || 'plex-1')
const settingsStore = useSettingsStore()
// v2.2.0-beta.12: no Thumb art line when no server here takes it.
const planPieces = computed(() => {
  const servers = settingsStore.mediaServers.value || []
  const thumb = servers.some(s => s.enabled && thumbSlot(s.id, servers) !== null)
  return (plan.value?.pieces_plan?.pieces || []).filter(p => p.piece !== 'thumb' || thumb)
})
const libraryId = computed(() => (props.movie.library_id != null ? String(props.movie.library_id) : ''))
// Collections and Poster API items have no poster mode.
const applicable = computed(() => !props.movie.apiMode && props.movie.mediaType !== 'collection' && !!libraryId.value)
const groupId = computed(() => groupIdFor(groupInfo.value, serverId.value, libraryId.value, mediaType.value))
const modeItems = computed(() => [{ tmdb_id: props.movie.tmdb_id, tvdb_id: props.movie.tvdb_id }])
const hasIds = computed(() => !!(props.movie.tmdb_id || props.movie.tvdb_id))
// Where the mode came from: set by hand, the rule that matched, or the default
// (no stored mode and no rule match is Full).
// v2.1.19: set by hand beats a tag rule, which beats the library default.
const sourceText = computed(() => {
  const r = modeReasonText(reason.value)
  if (r === 'set by hand') return 'Set by hand'
  if (r === 'library default') return 'Library default'
  if (r) return `Tag rule: ${r}`
  return mode.value === 'full' ? 'Library default' : 'Set by a rule'
})
const isManual = computed(() => reason.value === 'manual')

async function loadGroup() {
  const seq = ++loadSeq
  groupInfo.value = null
  groupLoaded.value = false
  if (!applicable.value) return
  try {
    const res = await fetch(
      `${apiBase}/api/media-server/library-group?server_id=${encodeURIComponent(serverId.value)}&library_id=${encodeURIComponent(libraryId.value)}&media_type=${mediaType.value}`,
    )
    if (res.ok) groupInfo.value = (await res.json()).group || null
  } catch {
    groupInfo.value = null
  }
  if (seq !== loadSeq) return
  groupLoaded.value = true
  // The item's own mode/reason (search and History items carry none), now that
  // the group is known.
  await reloadMode(seq)
}

async function reloadMode(seq: number = loadSeq) {
  if (!applicable.value || !hasIds.value) return
  try {
    const res = await fetch(`${apiBase}/api/poster-modes?group_id=${encodeURIComponent(groupId.value)}&media_type=${mediaType.value}`)
    if (!res.ok || seq !== loadSeq) return
    const data = await res.json()
    const idType = mediaType.value === 'movie' ? 'tmdb' : (props.movie.tvdb_id ? 'tvdb' : 'tmdb')
    const id = String(idType === 'tvdb' ? props.movie.tvdb_id : props.movie.tmdb_id)
    const found = (data.items || []).find((i: { id_type: string; item_id: string }) => i.id_type === idType && String(i.item_id) === id)
    mode.value = found?.mode || 'full'
    reason.value = found?.reason || ''
    warning.value = found?.warning || ''
  } catch {
    /* keep what the list said */
  }
}

async function dismissWarning() {
  try {
    await dismissModeWarning(groupId.value, mediaType.value, modeItems.value)
    warning.value = ''
  } catch {
    /* leave it showing */
  }
}

// ── The poster plan (v1.9.37): where the poster comes from, its overlays, and
// what a change on the server does (GET /api/poster-plan). Choices map back to
// the stored modes (backend/poster_plan.to_mode).
type Plan = {
  poster: 'design' | 'mediux' | 'server'
  overlays: boolean | null
  mediux: { pick: 'ranked' | 'set'; creator?: string; set_id?: string } | null
  on_change: string
  origin: string
  overlay_preset?: { preset_name?: string; preset_id?: string; template_id?: string } | null
  design_preset?: { preset_name?: string; preset_id?: string; template_id?: string } | null
  overlay_start?: { preset_name?: string; preset_id?: string; template_id?: string; source?: string } | null
  design_start?: { preset_name?: string } | null
  on_change_options?: string[]
  on_change_default?: string
  on_change_custom?: boolean
  on_change_from?: 'library' | 'history'
  paused?: { kind: 'mediux' | 'set' | 'kept'; pieces: string[]; creator?: string } | null
  // pr-116 edits: the poster follows no set, but other pieces do.
  set_pieces?: { creators: string[]; pieces: string[] } | null
  // A fallback in use, or a wait for something better (v1.9.43).
  now?: { kind: string; text: string } | null
  // v1.9.121: each piece, what it gets and which rule (or the library) decided it.
  pieces_plan?: {
    rules: string[]
    pieces: { piece: string; label: string; text: string; from: string; note?: string | null }[]
  } | null
}
const plan = ref<Plan | null>(null)
const ON_CHANGE_TEXT: Record<string, string> = {
  put_back: 'put our poster back',
  redraw: 'draw the overlays on the new poster',
  notify: 'tell me (and list it in History)',
  list: 'list it in History',
  ignore: 'nothing',
}
async function loadPlan() {
  if (!applicable.value || !hasIds.value) { plan.value = null; return }
  const p = new URLSearchParams({ server_id: serverId.value, rating_key: String(props.movie.key), library_id: libraryId.value,
    media_type: mediaType.value })
  if (props.movie.tmdb_id) p.set('tmdb_id', String(props.movie.tmdb_id))
  if (props.movie.tvdb_id) p.set('tvdb_id', String(props.movie.tvdb_id))
  try {
    const res = await fetch(`${apiBase}/api/poster-plan?${p}`)
    plan.value = res.ok ? await res.json() : null
  } catch { plan.value = null }
}
// The picker's value: MediUX's followed set is its own entry (it is changed from the follow line).
const posterChoice = computed(() => {
  const p = plan.value
  // A followed set keeps its own word: an import without overlays stores leave_alone underneath.
  if (p?.poster === 'mediux' && p.mediux?.pick === 'set') return 'set'
  if (mode.value === 'leave_alone') return 'leave'
  if (!p) return mode.value === 'overlay_only' ? 'server' : mode.value.startsWith('mediux') ? 'mediux' : 'design'
  if (p.poster === 'server' && !p.overlays) return 'leave'
  return p.poster === 'mediux' && p.mediux?.pick === 'set' ? 'set' : p.poster
})
const overlaysOn = computed(() => (plan.value ? !!plan.value.overlays : mode.value === 'overlay_only' || mode.value === 'mediux_overlay'))
const followingCreator = computed(() => plan.value?.mediux?.pick === 'set' ? (plan.value.mediux.creator || 'a creator') : '')
const saving = ref(false)
const saveMsg = ref('')
async function setMode(next: PosterMode | null) {
  saving.value = true
  saveMsg.value = ''
  try {
    await setPosterModes(groupId.value, mediaType.value, modeItems.value, next, false, true)
    await reloadMode()
    await loadPlan()
    loadCheck()
    saveMsg.value = 'Saved'
  } catch {
    saveMsg.value = 'Could not save'
  } finally {
    saving.value = false
    setTimeout(() => { saveMsg.value = '' }, 2500)
  }
}
async function backToRules() {
  const key = props.movie.key
  const ok = await confirmDialog({
    title: 'Go back to the tag rules or the library default for this title?',
    message: 'Its poster is sent again by that plan.',
    confirmLabel: 'Go back',
  })
  if (!ok || props.movie.key !== key) return
  await setMode(null)
}

// "Why this poster" (v2.1.19): where the plan comes from, what it does, and
// when Simposter last sent the poster (shown in your own time).
const lastSendText = computed(() => {
  const l = (plan.value as { last_send?: { kind: string; preset_id?: string | null; at?: string | null } | null } | null)?.last_send
  if (!l || !l.at) return plan.value ? "Simposter hasn't sent this poster yet." : ''
  const d = new Date(String(l.at).replace(' ', 'T') + (String(l.at).endsWith('Z') ? '' : 'Z'))
  const when = isNaN(d.getTime()) ? String(l.at) : d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
  const what = l.kind === 'overlays' ? 'Overlays last drawn' : 'Poster last sent'
  return `${what} ${when}${l.preset_id ? ` (${l.preset_id})` : ''}.`
})
const whyText = computed(() => (plan.value as { why?: string } | null)?.why || '')

// "If it changes on the server", per title (v1.9.38). '' = the default.
async function setOnChange(value: string) {
  saving.value = true
  try {
    const res = await fetch(`${apiBase}/api/poster-plan/on-change`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ group_id: groupId.value, media_type: mediaType.value, items: modeItems.value, on_change: value || null }),
    })
    if (!res.ok) throw new Error()
    await loadPlan()
    saveMsg.value = 'Saved'
  } catch {
    saveMsg.value = 'Could not save'
  } finally {
    saving.value = false
    setTimeout(() => { saveMsg.value = '' }, 2500)
  }
}
const onChangeValue = computed(() => (plan.value?.on_change_custom ? plan.value.on_change : ''))
// Three choices (v1.9.45): put ours back, redraw the overlays, or leave it.
// "Leave it" is stored as list (in History) or notify (Tell me), and an old
// per-title "ignore" shows as Leave it too. Put back already tells you.
const LEAVE = ['list', 'notify', 'ignore']
const CHOICE_TEXT: Record<string, string> = {
  put_back: 'Put our poster back',
  redraw: 'Draw the overlays again',
  leave: 'Leave it',
}
const choiceOf = (v: string) => (LEAVE.includes(v) ? 'leave' : v)
const onChangeChoices = computed(() => {
  const opts = plan.value?.on_change_options || []
  const out = opts.filter(o => !LEAVE.includes(o))
  if (opts.some(o => LEAVE.includes(o))) out.push('leave')
  return out
})
const onChangeChoice = computed(() => (onChangeValue.value ? choiceOf(onChangeValue.value) : ''))
const defaultChoiceText = computed(() => {
  const d = plan.value?.on_change_default || ''
  if (d === 'notify') return 'Leave it and tell me'
  if (d === 'list') return 'Leave it (listed in History)'
  return CHOICE_TEXT[choiceOf(d)] || d
})
// The box shows whenever the title ends up on Leave it, its own choice or the
// library's; it reflects what happens now and ticking it saves notify for the title.
const leaveInEffect = computed(() => choiceOf(plan.value?.on_change || '') === 'leave'
  && (plan.value?.on_change_options || []).includes('notify'))
const tellMe = computed(() => plan.value?.on_change === 'notify')
function pickOnChange(choice: string) {
  if (choice === 'leave') {
    const opts = plan.value?.on_change_options || []
    setOnChange(opts.includes('list') ? 'list' : 'ignore')
  } else {
    setOnChange(choice)
  }
}

// Paused by a hand send (v1.9.38): Resume plan / Keep mine.
const pauseBusy = ref(false)
const pausedText = computed(() => {
  const p = plan.value?.paused
  if (!p) return ''
  if (p.kind === 'kept') return 'You kept the poster you sent. Its overlays still update.'
  if (p.kind === 'set') return `Paused: you sent a poster by hand, so ${p.creator || 'the creator'}'s MediUX set stopped updating it.`
  const what = p.pieces.map(x => (x === 'poster' ? 'the poster' : x)).join(', ')
  return `Paused: you sent ${what} by hand, so MediUX leaves ${p.pieces.length === 1 ? 'it' : 'them'} alone.`
})
async function pauseAction(kind: 'resume' | 'keep-mine') {
  pauseBusy.value = true
  try {
    const res = await fetch(`${apiBase}/api/poster-plan/${kind}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ server_id: serverId.value, rating_key: String(props.movie.key), library_id: libraryId.value,
        media_type: mediaType.value, tmdb_id: props.movie.tmdb_id || null, tvdb_id: props.movie.tvdb_id || null }),
    })
    const data = await res.json().catch(() => ({}))
    saveMsg.value = !res.ok ? 'Could not do that' : kind === 'resume'
      ? (data.status === 'queued' ? 'Resumed: sending the poster now' : (data.reason || 'Nothing to resume'))
      : 'Kept your poster'
    await reloadMode()
    await loadPlan()
  } catch {
    saveMsg.value = 'Could not do that'
  } finally {
    pauseBusy.value = false
    setTimeout(() => { saveMsg.value = '' }, 4000)
  }
}

// The overlay preset is picked right in the card (v1.9.44) when the plan draws
// overlays on someone else's poster (the server's, MediUX's, a followed set's).
const canPickOverlays = computed(() => !!plan.value && overlaysOn.value && posterChoice.value !== 'design')
const ovChoice = ref<PosterPreset | null>(null)
watch(plan, p => {
  const o = p?.overlay_preset
  ovChoice.value = o?.preset_id
    ? { template_id: o.template_id || 'uniformlogo', preset_id: o.preset_id, preset_name: o.preset_name || o.preset_id, has_overlays: true }
    : null
})
// The library's design preset: marked "(library default)" in the list.
const ovAuto = computed(() => {
  const o = plan.value?.design_preset
  return o?.preset_id ? { template_id: o.template_id || 'uniformlogo', preset_id: o.preset_id, preset_name: o.preset_name || o.preset_id } : null
})
// v2.1.21: the plan box's Overlays picker: None (MediUX only) or a preset with overlays.
const ovList = ref<PosterPreset[]>([])
getPosterPresets().then(l => { ovList.value = l.filter(p => p.has_overlays) }).catch(() => { ovList.value = [] })
const keyOfPreset = (p: { template_id?: string; preset_id: string }) => `${p.template_id || 'uniformlogo'}:${p.preset_id}`
const showOverlayPick = computed(() => shown.value.from === 'mediux' || shown.value.from === 'server'
  || ((shown.value.from as string) === 'set' && overlaysOn.value))
const overlayPickValue = computed(() => {
  if (!overlaysOn.value) return ''
  return ovChoice.value ? keyOfPreset(ovChoice.value) : 'plan'
})
const overlayExtra = computed(() => {
  const c = ovChoice.value
  return c && !ovList.value.some(p => keyOfPreset(p) === keyOfPreset(c)) ? c : null
})
// v2.1.22: the full preset name on hover (the card is narrow).
const overlayPickTitle = computed(() => !shown.value.overlay ? 'None'
  : [...ovList.value, ...(overlayExtra.value ? [overlayExtra.value] : [])].find(p => keyOfPreset(p) === shown.value.overlay)?.preset_name || 'No design with overlays yet')
// "If missing" (v2.2.0): the title's own choice, else the tag rule's or the library's.
const missingInherited = computed(() => {
  const d = (plan.value as { if_missing_inherited?: string | null } | null)?.if_missing_inherited
  return d ? `Simposter design: ${d}` : ''
})
const designList = ref<PosterPreset[]>([])
getPosterPresets().then(l => { designList.value = l }).catch(() => { designList.value = [] })
const missingValue = computed(() => (plan.value as { if_missing_title?: string | null } | null)?.if_missing_title || '')
// v2.3.0-beta.10: From, Overlays and If missing are picked first and sent once.
const stored = computed<PlanValue>(() => ({
  from: posterChoice.value as PlanValue['from'], overlay: overlayPickValue.value,
  missing: missingValue.value.replace(/^preset:/, ''), design: '',
}))
const pick = usePlanDraft(() => stored.value, () => {
  const o = plan.value?.overlay_preset || plan.value?.overlay_start
  const first = ovList.value[0]
  return { id: o?.preset_id ? keyOfPreset({ template_id: o.template_id, preset_id: o.preset_id }) : first ? keyOfPreset(first) : '',
    named: !!plan.value?.overlay_preset || ['chosen', 'rule', 'library'].includes(plan.value?.overlay_start?.source || '') }
})
const { draft, value: shown, ready: draftReady } = pick
const draftSends = computed(() => pick.sends.value && !(draft.value?.from === 'design' && !plan.value?.design_start))
function edit(patch: Partial<PlanValue>) { pick.edit({ ...shown.value, ...patch }) }
const picked = (ev: Event) => (ev.target as HTMLSelectElement).value
async function applyDraft() {
  const v = draft.value
  const next = v && modeOf(v)
  if (!v || !next || !draftReady.value || !groupLoaded.value || saving.value) return
  const m = props.movie
  const title = { server_id: serverId.value, library_id: libraryId.value, media_type: mediaType.value,
    tmdb_id: m.tmdb_id ? Number(m.tmdb_id) : null, tvdb_id: m.tvdb_id ? Number(m.tvdb_id) : null }
  const [group, list, sends, wasSet] = [groupId.value, modeItems.value, draftSends.value, posterChoice.value === 'set']
  let saved = false
  saving.value = true
  saveMsg.value = ''
  try {
    if (wasSet) await stopFollowing(title, 'poster', null)
    await setPosterModes(group, title.media_type, list, next, false, false, { ...picksOf(v), resend: sends })
    saved = true
    let said = sends ? 'Saved, sending now' : 'Saved'
    if (sends && next === 'full') {
      const res = await fetch(`${apiBase}/api/poster-plan/apply`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...title, rating_key: String(m.key), poster_only: true }),
      })
      const d = await res.json().catch(() => ({}))
      if (!res.ok || d.status === 'skipped' || d.status === 'failed') throw new Error(d.reason || d.detail || 'the log has the details')
      said = d.status === 'partial' ? `Not sent to ${d.reason}` : 'Saved and sent'
    }
    if (props.movie.key === m.key) saveMsg.value = said
  } catch (e) {
    if (props.movie.key === m.key) saveMsg.value = saved ? `Saved, but nothing was sent: ${(e as Error).message}` : 'Could not save'
  } finally {
    if (props.movie.key === m.key) {
      if (saved) pick.clear()
      await reloadMode()
      await loadPlan()
      loadCheck()
      setTimeout(() => { loadPlan() }, 6000)
      setTimeout(() => { saveMsg.value = '' }, 6000)
    }
    saving.value = false
  }
}

// "Should have overlays" (v2.2.0): the same check as the List view, for this title.
const check = ref<{ code: string; text: string } | null>(null)
async function loadCheck() {
  check.value = null
  if (!applicable.value || !hasIds.value) return
  try {
    const res = await fetch(`${apiBase}/api/library-list`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ server_id: serverId.value, library_id: libraryId.value, media_type: mediaType.value,
        items: [{ key: String(props.movie.key), tmdb_id: props.movie.tmdb_id ?? null, tvdb_id: props.movie.tvdb_id ?? null }] }),
    })
    if (!res.ok) return
    const row = (await res.json()).rows?.[String(props.movie.key)]
    check.value = row?.overlays?.missing ? (row.overlays.reason || { code: '', text: 'Should have overlays' }) : null
  } catch { check.value = null }
}
async function checkAction(action: 'fix-overlays' | 'overlays-fine') {
  if (action === 'fix-overlays') {
    const key = props.movie.key
    const ok = await confirmDialog({
      title: 'Send this poster again?',
      message: 'It gets the overlays its plan wants.',
      confirmLabel: 'Send',
    })
    if (!ok || props.movie.key !== key) return
  }
  saving.value = true
  try {
    const res = await fetch(`${apiBase}/api/library-list/${action}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ server_id: serverId.value, library_id: libraryId.value, media_type: mediaType.value,
        items: [{ key: String(props.movie.key), tmdb_id: props.movie.tmdb_id ?? null, tvdb_id: props.movie.tvdb_id ?? null }] }),
    })
    const d = await res.json().catch(() => ({}))
    saveMsg.value = !res.ok ? 'Could not do that' : action === 'fix-overlays'
      ? (d.fixed ? 'Sending it again with overlays' : (d.errors?.[0] || 'Nothing to fix'))
      : 'No longer flagged'
    await loadCheck()
    setTimeout(() => { loadPlan(); loadCheck() }, 5000)
  } catch {
    saveMsg.value = 'Could not do that'
  } finally {
    saving.value = false
    setTimeout(() => { saveMsg.value = '' }, 4000)
  }
}
// Overlay only: which preset Simposter redraws on its own (v1.9.13).
const ooPreset = ref<OverlayOnlyPreset | null>(null)
const ooLoaded = ref(false)
async function loadOverlayOnlyPreset() {
  ooLoaded.value = false
  ooPreset.value = null
  if (mode.value !== 'overlay_only' || !applicable.value) return
  try {
    ooPreset.value = await getOverlayOnlyPreset({
      server_id: serverId.value, rating_key: String(props.movie.key), library_id: libraryId.value,
      media_type: mediaType.value, tmdb_id: props.movie.tmdb_id,
    })
  } catch { ooPreset.value = null }
  ooLoaded.value = true
}
watch([mode, () => props.movie.key], loadOverlayOnlyPreset, { immediate: true })
const ooText = computed(() => {
  if (!ooLoaded.value) return ''
  const p = ooPreset.value
  if (!p) return "When another app changes the poster, no overlays are drawn yet: no design is known. Send it once from here, or pick a design in Settings → Library groups."
  return `When another app changes the poster, Simposter draws the ${p.preset_name} overlays on it (${OVERLAY_ONLY_SOURCE[p.source]}).`
})

// The editor hides its manual settings for an Overlay only title.
watch(mode, m => emit('mode', m), { immediate: true })

watch(() => props.movie.key, () => {
  pick.clear()
  mode.value = props.movie.poster_mode || 'full'
  reason.value = props.movie.poster_mode_reason || ''
  warning.value = props.movie.poster_mode_warning || ''
  loadGroup()
  loadPlan()
  loadCheck()
}, { immediate: true })
</script>

<template>
  <div v-if="applicable && hasIds" class="poster-mode-line poster-plan" :class="'pm-' + mode">
    <button v-if="compact && !openBox" type="button" class="pp-short" title="See or change this title's poster plan" @click="openBox = true">
      Plan: {{ plan?.origin === 'following' ? 'MediUX set' : MODE_LABELS[mode as PosterMode] || mode }}
      <span v-if="pausedText || check || warning" class="pm-warn">Needs a look</span>
      <u>Change</u>
    </button>
    <template v-if="!compact || openBox">
    <div class="pp-head">
      <span class="pp-title">Poster plan</span>
      <span class="pp-origin">{{ plan?.origin === 'following' ? 'following a MediUX set' : sourceText }}</span>
    </div>

    <div class="pp-box">
      <label class="pp-field">
        <span class="pp-label">From</span>
        <select class="pp-select" :value="shown.from" :disabled="!groupLoaded || saving" aria-label="Poster from"
          @change="edit({ from: picked($event) as PlanValue['from'] })">
          <option value="mediux" title="Your top MediUX creator who has it, upgraded when a better one posts it">MediUX</option>
          <option v-if="followingCreator" value="set">MediUX: {{ followingCreator }}'s set</option>
          <option value="design" title="Simposter makes the poster with one of your poster designs, overlays included">Simposter design</option>
          <option value="server" title="Keep the poster that's on the server (another app's, or one you uploaded) and draw overlays on it">Server's poster</option>
          <option value="leave" title="Keep the server's poster. Simposter doesn't change it on its own">Don't touch</option>
        </select>
      </label>
      <label v-if="showOverlayPick" class="pp-field">
        <span class="pp-label">Overlays</span>
        <select class="pp-select" :value="shown.overlay" :disabled="!groupLoaded || saving || (shown.from as string) === 'set'"
          aria-label="Overlays" :title="overlayPickTitle" @change="edit({ overlay: picked($event) })">
          <option v-if="shown.from === 'mediux'" value="">None</option>
          <option v-if="shown.overlay === 'plan' || (shown.from === 'server' && !shown.overlay)" :value="shown.overlay" disabled>No design with overlays yet</option>
          <option v-if="overlayExtra" :value="keyOfPreset(overlayExtra)">{{ overlayExtra.preset_name }}</option>
          <option v-for="p in ovList" :key="keyOfPreset(p)" :value="keyOfPreset(p)">{{ overlayChoiceText(p) }}{{ ovAuto && keyOfPreset(ovAuto) === keyOfPreset(p) ? ' (library default)' : '' }}</option>
        </select>
      </label>
      <p v-else-if="shown.from === 'design'" class="pp-line">Design: the one picked in the editor, overlays included</p>
      <label v-if="shown.from === 'mediux'" class="pp-field">
        <span class="pp-label">If missing</span>
        <select class="pp-select" :value="shown.missing" :disabled="!groupLoaded || saving" aria-label="If missing"
          title="What this title gets while none of your ranked MediUX creators has its poster" @change="edit({ missing: picked($event) })">
          <option value="">{{ missingInherited ? `${missingInherited} (rule or library)` : "Keep the server's (rule or library)" }}</option>
          <option value="server">Keep the server's</option>
          <option v-for="p in designList" :key="keyOfPreset(p)" :value="keyOfPreset(p)">Simposter design: {{ p.preset_name }}</option>
        </select>
      </label>
    </div>

    <div v-if="draft" class="pp-paused">
      <span>{{ posterChoice === 'set' ? `Stops following ${followingCreator}'s set. ` : '' }}{{ draftSends ? 'Not sent yet.' : draft.from === 'design' ? 'No design is set for this library, so nothing is sent.' : 'The posters stay as they are.' }}</span>
      <div class="pp-paused-actions">
        <button type="button" class="pp-btn" :disabled="saving || !draftReady || !groupLoaded" @click="applyDraft">{{ saving ? 'Sending…' : draftSends ? 'Change and send' : 'Change' }}</button>
        <button type="button" class="pp-btn subtle" :disabled="saving" @click="pick.clear()">Cancel</button>
      </div>
    </div>

    <template v-if="plan && (plan.on_change_options?.length || 0) > 1">
      <label class="pp-field">
        <span class="pp-label">If it changes on the server</span>
        <select class="pp-select" :value="onChangeChoice" :disabled="!groupLoaded || saving"
          @change="pickOnChange(($event.target as HTMLSelectElement).value)">
          <option value="">{{ plan.on_change_from === 'library' ? 'Library' : 'Default' }}: {{ defaultChoiceText }}</option>
          <option v-for="o in onChangeChoices" :key="o" :value="o">{{ CHOICE_TEXT[o] || o }}</option>
        </select>
      </label>
      <label v-if="leaveInEffect" class="pp-check">
        <input type="checkbox" :checked="tellMe" :disabled="!groupLoaded || saving"
          @change="setOnChange(($event.target as HTMLInputElement).checked ? 'notify' : 'list')" />
        <span>Tell me when it happens</span>
      </label>
    </template>
    <p v-else-if="plan" class="pp-line">If it changes on the server: <strong>{{ ON_CHANGE_TEXT[plan.on_change] || plan.on_change }}</strong></p>

    <div v-if="pausedText" class="pp-paused">
      <span>{{ pausedText }}</span>
      <div class="pp-paused-actions">
        <button type="button" class="pp-btn" :disabled="pauseBusy" title="Hand the poster back to the plan and send it now"
          @click="pauseAction('resume')">Resume plan</button>
        <button v-if="plan?.paused?.kind === 'set'" type="button" class="pp-btn subtle" :disabled="pauseBusy"
          title="Keep your poster and stop following the set" @click="pauseAction('keep-mine')">Keep mine</button>
      </div>
    </div>

    <div v-if="check" class="pp-paused pp-check-line">
      <span>Should have overlays: {{ check.text }}</span>
      <div class="pp-paused-actions">
        <button type="button" class="pp-btn" :disabled="saving" title="Send this poster again with the overlays its plan wants"
          @click="checkAction('fix-overlays')">Fix</button>
        <button type="button" class="pp-btn subtle" :disabled="saving" title="Stop flagging it until its plan changes"
          @click="checkAction('overlays-fine')">This is fine</button>
      </div>
    </div>

    <p v-if="whyText && !pausedText" class="pm-note pp-now"><b>Why this poster:</b> {{ whyText }} {{ lastSendText }}</p>
    <p v-else-if="plan?.now && !pausedText" class="pm-note pp-now">{{ plan.now.text }}</p>
    <button v-if="isManual" type="button" class="pp-btn subtle pp-back" :disabled="saving || !groupLoaded || !!draft"
      title="Clear the plan set by hand, so the tag rules or the library default decide again" @click="backToRules">Back to rules</button>

    <div v-if="plan?.pieces_plan?.pieces?.length" class="pp-pieces">
      <span class="pp-label">Plan</span>
      <p class="pp-rules">{{ plan.pieces_plan.rules.length
        ? `Rules this title has: ${plan.pieces_plan.rules.join(', ')}`
        : 'No rule matches this title, so the Library default applies.' }}</p>
      <ul class="pp-piece-list">
        <li v-for="pc in planPieces" :key="pc.piece" class="pp-piece" :class="{ lib: pc.from === 'Library' }">
          <span class="pp-piece-name">{{ pc.label }}</span>
          <span class="pp-piece-text">{{ pc.text }}</span>
          <span class="pp-piece-from">{{ pc.from === 'Library' ? 'Library default' : pc.from }}</span>
          <span v-if="pc.note" class="pp-piece-note">{{ pc.note }}</span>
        </li>
      </ul>
    </div>

    <div class="pp-actions">
      <span v-if="saveMsg" class="pp-msg">{{ saveMsg }}</span>
    </div>

    <p v-if="posterChoice !== 'set' && plan?.set_pieces" class="pm-note">Follows {{ plan.set_pieces.creators.length ? plan.set_pieces.creators.join(' and ') + "'s" : 'a' }} MediUX set for its {{ plan.set_pieces.pieces.join(', ') }}. This poster isn't in the set, so it gets the plan above.</p>
    <p v-if="posterChoice === 'set'" class="pm-note">Following {{ followingCreator }}'s MediUX set{{ overlaysOn ? ', with overlays' : '' }}: the set's updates are sent. Pick another source above to stop following it.</p>
    <template v-else-if="mode === 'overlay_only'">
      <p v-if="ooText && !canPickOverlays" class="pm-note">{{ ooText }}</p>
      <p class="pm-note">Sending from here uses the design picked above and replaces the other app's poster on this server.</p>
    </template>
    <p v-else-if="mode === 'leave_alone'" class="pm-note pm-warn">Simposter leaves this poster alone; sending will still replace it.</p>
    <p v-else-if="mode === 'mediux' || mode === 'mediux_overlay'" class="pm-note">
      Simposter sends MediUX's poster as soon as one of your creators has it.
    </p>
    <p v-else-if="warning" class="pm-note pm-warn">
      {{ warning }}
      <button type="button" class="pm-dismiss" :disabled="!groupLoaded" @click="dismissWarning">Dismiss</button>
    </p>
    </template>
  </div>
</template>

<style scoped>
.poster-plan {
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface-strong, rgba(255, 255, 255, 0.03));
}
.pp-short { padding: 0; border: 0; background: none; color: var(--text-secondary); font: inherit; font-size: var(--fs-meta); text-align: left; cursor: pointer; }
.pp-short u { color: var(--accent); }
.pp-head { display: flex; flex-direction: column; gap: 1px; }
.pp-title { color: var(--text); font-weight: 600; font-size: var(--fs-small); }
.pp-origin { font-size: var(--fs-meta); }
.pp-field { display: flex; flex-direction: column; gap: 3px; width: 100%; }
.pp-label { font-size: var(--fs-meta); }
.pp-select {
  width: 100%;
  padding: 5px 8px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: var(--text);
  font-size: var(--fs-small);
}
.pp-check { display: flex; align-items: flex-start; gap: 6px; cursor: pointer; }
.pp-check.dim { opacity: 0.75; cursor: default; }
.pp-check input { margin-top: 2px; }
.pp-line { margin: 0; }
.pp-pieces { display: flex; flex-direction: column; gap: 4px; width: 100%; }
.pp-rules { margin: 0; font-size: var(--fs-meta); color: var(--text-muted); }
.pp-piece-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
.pp-piece {
  display: grid; grid-template-columns: minmax(84px, auto) 1fr; gap: 0 8px;
  padding: 5px 8px; border-radius: 6px;
  border-left: 3px solid var(--accent);
  background: rgba(255, 255, 255, 0.03);
  font-size: var(--fs-meta);
}
.pp-piece.lib { border-left-color: var(--border); }
.pp-piece-name { color: var(--text-muted); }
.pp-piece-text { color: var(--text); }
.pp-piece-from, .pp-piece-note { grid-column: 2; color: var(--text-muted); font-size: var(--fs-caption, var(--fs-meta)); }
.pp-piece-note { font-style: italic; }
.pp-line strong { color: var(--text); font-weight: 500; }
.pp-actions { display: flex; gap: 8px; align-items: center; }
.pp-actions:empty { display: none; }
.pp-link { padding: 0; border: none; background: none; color: var(--accent); font-size: inherit; cursor: pointer; text-decoration: underline; }
.pp-msg { font-size: var(--fs-meta); }
.pp-paused {
  display: flex; flex-direction: column; gap: 6px; padding: 8px; border-radius: 8px;
  border: 1px solid color-mix(in srgb, #fbbf24 55%, transparent);
  background: color-mix(in srgb, #fbbf24 10%, transparent);
  color: var(--text);
}
.pp-paused-actions { display: flex; gap: 6px; flex-wrap: wrap; }
.pp-btn {
  padding: 4px 10px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--accent); color: #111; font-size: var(--fs-meta); cursor: pointer;
}
.pp-btn.subtle { background: transparent; color: var(--text); }
.pp-back { align-self: flex-start; margin-top: 4px; }
.pp-box { display: flex; flex-direction: column; gap: 6px; width: 100%; }
.pp-sub { padding-left: 8px; border-left: 2px solid var(--border); }
.pp-btn:disabled { opacity: 0.6; }
.poster-mode-line {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  margin: 16px 0 6px;
  font-size: var(--fs-meta);
  color: var(--muted);
  /* Lives in the narrow Current column: wrap instead of widening it. */
  max-width: 200px;
  text-align: left;
}

.pm-label strong {
  color: inherit;
}

.pm-overlay_only .pm-label strong {
  color: var(--accent);
}

.pm-leave_alone .pm-label strong {
  color: #fbbf24;
}

.pm-note {
  flex-basis: 100%;
  margin: 0;
}

.pm-warn {
  color: #fbbf24;
}

.pm-dismiss {
  margin-left: 6px;
  padding: 0;
  border: none;
  background: none;
  color: inherit;
  font-size: inherit;
  text-decoration: underline;
  cursor: pointer;
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .pp-link { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .pm-overlay_only .pm-label strong { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .pm-leave_alone .pm-label strong { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .pm-warn { color: color-mix(in srgb, #fbbf24 55%, black); }
</style>
