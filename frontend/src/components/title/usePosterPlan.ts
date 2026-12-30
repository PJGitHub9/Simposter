// The title page's poster plan: the same settings, checks and endpoints as the
// editor's "Poster plan" card (components/editor/PosterModeLine.vue). Anything
// that sends asks first, naming the servers.
import { noTmdbKeyNote } from '@/composables/useHealth'
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import {
  dismissModeWarning, getOverlayOnlyPreset, groupIdFor, modeReasonText, OVERLAY_ONLY_SOURCE, setPosterModes,
  type OverlayOnlyPreset, type PosterMode,
} from '@/services/posterModes'
import { stopFollowing } from '@/services/mediuxFollow'
import { getPosterPresets, type PosterPreset } from '@/services/titleWindow'
import { confirmDialog } from '@/composables/useConfirm'
import type { MovieInput } from '@/services/types'
import type { PlanValue } from '@/components/common/PlanBox.vue'

export type Plan = {
  poster: 'design' | 'mediux' | 'server'
  overlays: boolean | null
  mediux: { pick: 'ranked' | 'set'; creator?: string; set_id?: string } | null
  on_change: string
  origin: string
  reason?: string
  overlay_preset?: { preset_name?: string; preset_id?: string; template_id?: string } | null
  design_preset?: { preset_name?: string; preset_id?: string; template_id?: string } | null
  on_change_options?: string[]
  on_change_default?: string
  on_change_custom?: boolean
  on_change_from?: 'library' | 'history'
  paused?: { kind: 'mediux' | 'set'; pieces: string[]; creator?: string } | null
  set_pieces?: { creators: string[]; pieces: string[] } | null
  now?: { kind: string; text: string } | null
  if_missing_inherited?: string | null
  if_missing_title?: string | null
  pieces_plan?: { rules: string[]; pieces: { piece: string; label: string; text: string; from: string; note?: string | null }[] } | null
}

/** The List view's row for this title (POST /api/library-list). */
export type ListRow = {
  poster: { source: string; label: string; creator: string; preset: string | null; overlays: string | null; sent_at: string | null }
  plan: { mode: string; label: string; reason: string; rule: number | null }
  conflict?: { kind: 'will' | 'can'; label: string; why: string } | null
  overlays: { missing: boolean; reason: { code: string; text: string } | null; poster: string | null }
}

const ON_CHANGE_TEXT: Record<string, string> = {
  put_back: 'Put our poster back', redraw: 'Draw the overlays again', notify: 'Leave it and tell me',
  list: 'Leave it (listed in Activity)', ignore: 'Leave it',
}
const LEAVE = ['list', 'notify', 'ignore']
export const keyOfPreset = (p: { template_id?: string; preset_id: string }) => `${p.template_id || 'uniformlogo'}:${p.preset_id}`

export function usePosterPlan(
  movie: () => MovieInput,
  hooks: { servers: () => string; say: (text: string, isError?: boolean) => void; changed: () => void },
) {
  const apiBase = getApiBase()
  const mediaType = computed<'movie' | 'tv'>(() => (movie().mediaType === 'tv-show' ? 'tv' : 'movie'))
  const serverId = computed(() => movie().server_id || 'plex-1')
  const libraryId = computed(() => (movie().library_id != null ? String(movie().library_id) : ''))
  // Collections and Poster API items have no poster plan.
  const applicable = computed(() => !movie().apiMode && movie().mediaType !== 'collection' && !!libraryId.value
    && !!(movie().tmdb_id || movie().tvdb_id))

  const mode = ref<string>(movie().poster_mode || 'full')
  const reason = ref<string>(movie().poster_mode_reason || '')
  const warning = ref<string>(movie().poster_mode_warning || '')
  const group = ref<{ id?: string } | null>(null)
  // Until the group lookup finishes the pseudo id could be the wrong group.
  const loaded = ref(false)
  const plan = ref<Plan | null>(null)
  const row = ref<ListRow | null>(null)
  const saving = ref(false)
  // Bumped when a confirm is cancelled, so the selects show the stored value again.
  const revision = ref(0)
  let seq = 0
  let timers: number[] = []
  const later = (fn: () => void, ms = 5000) => { timers.push(window.setTimeout(fn, ms)) }
  onBeforeUnmount(() => timers.forEach(t => window.clearTimeout(t)))

  const groupId = computed(() => groupIdFor(group.value, serverId.value, libraryId.value, mediaType.value))
  const items = () => [{ tmdb_id: movie().tmdb_id, tvdb_id: movie().tvdb_id }]
  const rowItems = () => [{ key: String(movie().key), tmdb_id: movie().tmdb_id ?? null, tvdb_id: movie().tvdb_id ?? null }]
  const ids = () => ({
    server_id: serverId.value, rating_key: String(movie().key), library_id: libraryId.value, media_type: mediaType.value,
    tmdb_id: movie().tmdb_id ? Number(movie().tmdb_id) : null, tvdb_id: movie().tvdb_id ? Number(movie().tvdb_id) : null,
  })
  const followTitle = () => ({
    server_id: serverId.value, library_id: libraryId.value, media_type: mediaType.value,
    tmdb_id: ids().tmdb_id, tvdb_id: ids().tvdb_id,
  })
  async function post(path: string, body: unknown): Promise<any> {
    const res = await fetch(`${apiBase}${path}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || res.statusText)
    return data
  }
  const where = () => hooks.servers() || 'your servers'

  async function loadGroup(s: number) {
    group.value = null
    try {
      const res = await fetch(`${apiBase}/api/media-server/library-group?server_id=${encodeURIComponent(serverId.value)}&library_id=${encodeURIComponent(libraryId.value)}&media_type=${mediaType.value}`)
      if (res.ok && s === seq) group.value = (await res.json()).group || null
    } catch { group.value = null }
    if (s !== seq) return
    loaded.value = true
    await reloadMode(s)
  }
  async function reloadMode(s = seq) {
    try {
      const res = await fetch(`${apiBase}/api/poster-modes?group_id=${encodeURIComponent(groupId.value)}&media_type=${mediaType.value}`)
      if (!res.ok || s !== seq) return
      const data = await res.json()
      const idType = mediaType.value === 'movie' ? 'tmdb' : (movie().tvdb_id ? 'tvdb' : 'tmdb')
      const id = String(idType === 'tvdb' ? movie().tvdb_id : movie().tmdb_id)
      const found = (data.items || []).find((i: { id_type: string; item_id: string }) => i.id_type === idType && String(i.item_id) === id)
      mode.value = found?.mode || 'full'
      reason.value = found?.reason || ''
      warning.value = found?.warning || ''
    } catch { /* keep what the list said */ }
  }
  async function loadPlan() {
    const s = seq
    const i = ids()
    const p = new URLSearchParams({ server_id: i.server_id, rating_key: i.rating_key, library_id: i.library_id, media_type: i.media_type })
    if (i.tmdb_id) p.set('tmdb_id', String(i.tmdb_id))
    if (i.tvdb_id) p.set('tvdb_id', String(i.tvdb_id))
    try {
      const res = await fetch(`${apiBase}/api/poster-plan?${p}`)
      const data = res.ok ? await res.json() : null
      if (s === seq) plan.value = data
    } catch { if (s === seq) plan.value = null }
  }
  async function loadRow() {
    const s = seq
    const key = String(movie().key)
    try {
      const data = await post('/api/library-list', { server_id: serverId.value, library_id: libraryId.value,
        media_type: mediaType.value, items: rowItems() })
      if (s === seq) row.value = data.rows?.[key] || null
    } catch { if (s === seq) row.value = null }
  }
  async function reload() {
    if (!applicable.value) return
    // The stored mode too: the editor's own plan card may have changed it.
    await Promise.all([loadPlan(), loadRow(), ...(loaded.value ? [reloadMode()] : [])])
  }

  // ── Values ────────────────────────────────────────────────────────────
  const following = computed(() => (plan.value?.mediux?.pick === 'set' ? (plan.value.mediux.creator || 'a creator') : ''))
  const posterChoice = computed(() => {
    const p = plan.value
    if (mode.value === 'leave_alone') return 'leave'
    if (!p) return mode.value === 'overlay_only' ? 'server' : mode.value.startsWith('mediux') ? 'mediux' : 'design'
    if (p.poster === 'server' && !p.overlays) return 'leave'
    return p.poster === 'mediux' && p.mediux?.pick === 'set' ? 'set' : p.poster
  })
  const overlaysOn = computed(() => (plan.value ? !!plan.value.overlays : mode.value === 'overlay_only' || mode.value === 'mediux_overlay'))
  const overlayPreset = computed<PosterPreset | null>(() => {
    const o = plan.value?.overlay_preset
    return o?.preset_id
      ? { template_id: o.template_id || 'uniformlogo', preset_id: o.preset_id, preset_name: o.preset_name || o.preset_id, has_overlays: true }
      : null
  })
  const presets = ref<PosterPreset[]>([])
  getPosterPresets().then(l => { presets.value = l })
  const missingPresets = computed(() => presets.value.map(p => ({ id: keyOfPreset(p), name: p.preset_name })))
  const overlayPresets = computed(() => {
    const list = presets.value.filter(p => p.has_overlays).map(p => ({ id: keyOfPreset(p), name: p.preset_name }))
    const c = overlayPreset.value
    if (c && !list.some(p => p.id === keyOfPreset(c))) list.unshift({ id: keyOfPreset(c), name: c.preset_name })
    if (overlaysOn.value && !c) list.unshift({ id: 'plan', name: 'No design with overlays yet' })
    return list
  })
  const planValue = computed<PlanValue>(() => {
    const m = (plan.value?.if_missing_title || '').replace(/^preset:/, '')
    return {
      from: posterChoice.value as PlanValue['from'],
      overlay: overlaysOn.value ? (overlayPreset.value ? keyOfPreset(overlayPreset.value) : 'plan') : '',
      missing: m,
      design: '',
    }
  })
  const missingInherited = computed(() => {
    const d = plan.value?.if_missing_inherited
    return d ? `Simposter design: ${d}` : "Keep the server's"
  })
  const sourceText = computed(() => {
    if (plan.value?.origin === 'following') return 'Following a MediUX set'
    const r = modeReasonText(reason.value)
    if (r === 'set by hand') return 'Set on this title'
    if (r === 'library default') return 'Library default'
    if (r) return `Tag rule: ${r}`
    return mode.value === 'full' ? 'Library default' : 'Set by a rule'
  })
  const isManual = computed(() => reason.value === 'manual')

  // ── Changes ───────────────────────────────────────────────────────────
  function modeFor(poster: string, overlays: boolean): PosterMode | null {
    if (poster === 'design') return 'full'
    if (poster === 'server') return overlays ? 'overlay_only' : 'leave_alone'
    if (poster === 'leave') return 'leave_alone'
    if (poster === 'mediux') return overlays ? 'mediux_overlay' : 'mediux'
    return null
  }
  async function setMode(next: PosterMode | null) {
    saving.value = true
    try {
      // The plan starts at once, and a Simposter design is sent now.
      await setPosterModes(groupId.value, mediaType.value, items(), next, false, true)
      await reloadMode()
      await reload()
      hooks.changed()
      hooks.say('Plan saved.')
      later(reload)
    } catch {
      hooks.say("Couldn't save the plan.", true)
    } finally {
      saving.value = false
    }
  }
  /** False when it was cancelled or nothing changed. */
  async function choose(poster: string, overlays: boolean): Promise<boolean> {
    const next = modeFor(poster, overlays)
    if (!next || !loaded.value || saving.value) return false
    const key = movie().key
    const wasSet = posterChoice.value === 'set'
    if (!wasSet && next === mode.value) return false
    const sends = next !== 'leave_alone'
    const ok = await confirmDialog({
      title: wasSet ? `Stop following ${following.value}'s MediUX set for this poster?` : 'Change the poster plan for this title?',
      message: sends ? `The new plan starts at once and can send a new poster to ${where()}.`
        : `The posters on ${where()} stay as they are. Simposter stops changing this one on its own.`,
      confirmLabel: sends ? 'Change and send' : 'Change',
    })
    if (!ok || movie().key !== key) { revision.value++; return false }
    if (wasSet) {
      saving.value = true
      try {
        await stopFollowing(followTitle(), 'poster', null)
      } catch {
        hooks.say("Couldn't stop following.", true)
        await reload()
        return false
      } finally {
        saving.value = false
      }
      if (next === mode.value) { await reload(); hooks.changed(); return true }
    }
    await setMode(next)
    return true
  }
  async function pickOverlays(id: string) {
    if (id === 'plan') return
    if (!id) { await choose(posterChoice.value, false); return }
    const p = overlayPresets.value.find(x => x.id === id)
    if (!p) return
    if (!overlaysOn.value) {
      if (!(await choose(posterChoice.value, true))) return
    } else {
      const ok = await confirmDialog({
        title: `Draw overlays from ${p.name}?`,
        message: `They are drawn on this title's poster now and sent to ${where()}.`,
        confirmLabel: 'Draw and send',
      })
      if (!ok) { revision.value++; return }
    }
    saving.value = true
    try {
      const [template_id = 'uniformlogo', ...rest] = id.split(':')
      await post('/api/poster-plan/overlays', { ...ids(), template_id, preset_id: rest.join(':') })
      hooks.say(`Drawing overlays from ${p.name} on ${where()}.`)
      hooks.changed()
      later(reload, 4000)
    } catch (e) {
      hooks.say(`Couldn't change the overlays: ${(e as Error).message}`, true)
      revision.value++
    } finally {
      saving.value = false
    }
  }
  // The poster sent by hand stays: the same as List's Keep mine.
  async function keepMine() {
    saving.value = true
    try {
      const m = movie()
      await post('/api/library-list/keep-mine', {
        server_id: ids().server_id, library_id: ids().library_id, media_type: ids().media_type,
        items: [{ key: String(m.key), tmdb_id: m.tmdb_id ? Number(m.tmdb_id) : null, tvdb_id: m.tvdb_id ? Number(m.tvdb_id) : null }],
      })
      hooks.say('Your poster stays. Nothing was sent.')
      hooks.changed()
      await loadGroup(seq)
      await reload()
    } catch (e) {
      hooks.say(`Couldn't keep it: ${(e as Error).message}`, true)
    } finally {
      saving.value = false
    }
  }
  async function pickMissing(value: string) {
    const v = !value ? null : value === 'server' ? 'server' : `preset:${value}`
    const ok = await confirmDialog({
      title: 'Change what happens when MediUX has no poster?',
      message: `If none of your ranked creators has it now, the new choice can send a poster to ${where()}.`,
      confirmLabel: 'Change',
    })
    if (!ok) { revision.value++; return }
    saving.value = true
    try {
      await post('/api/poster-plan/if-missing', { group_id: groupId.value, media_type: mediaType.value, items: items(), value: v })
      await reload()
      hooks.say('Saved.')
    } catch {
      hooks.say("Couldn't save.", true)
      revision.value++
    } finally {
      saving.value = false
    }
  }
  /** PlanBox's one change event: act on the box that changed. */
  async function onPlanChange(v: PlanValue) {
    const cur = planValue.value
    if (v.from !== cur.from) await choose(v.from, v.from === 'server' || overlaysOn.value)
    else if (v.overlay !== cur.overlay) await pickOverlays(v.overlay)
    else if (v.missing !== cur.missing) await pickMissing(v.missing)
  }
  async function backToDefault() {
    const key = movie().key
    const ok = await confirmDialog({
      title: 'Go back to the tag rules or the library default for this title?',
      message: `Its poster is sent again by that plan to ${where()}.`,
      confirmLabel: 'Go back and send',
    })
    if (!ok || movie().key !== key) return
    await setMode(null)
  }

  // "If it changes on the server", per title. '' = the default.
  async function setOnChange(value: string) {
    saving.value = true
    try {
      await post('/api/poster-plan/on-change', { group_id: groupId.value, media_type: mediaType.value, items: items(), on_change: value || null })
      await loadPlan()
      hooks.say('Saved.')
    } catch {
      hooks.say("Couldn't save.", true)
    } finally {
      saving.value = false
    }
  }
  const choiceOf = (v: string) => (LEAVE.includes(v) ? 'leave' : v)
  const choiceText = (v: string) => (v === 'leave' ? 'Leave it' : ON_CHANGE_TEXT[v] || v)
  const onChange = computed(() => {
    const p = plan.value
    const opts = p?.on_change_options || []
    const choices = opts.filter(o => !LEAVE.includes(o))
    if (opts.some(o => LEAVE.includes(o))) choices.push('leave')
    const d = p?.on_change_default || ''
    return {
      editable: opts.length > 1,
      text: choiceText(p?.on_change || ''),
      value: p?.on_change_custom ? choiceOf(p.on_change) : '',
      choices: choices.map(value => ({ value, label: choiceText(value) })),
      defaultText: `${p?.on_change_from === 'library' ? 'Library' : 'Default'}: ${LEAVE.includes(d) ? ON_CHANGE_TEXT[d] : choiceText(d)}`,
      canTell: choiceOf(p?.on_change || '') === 'leave' && opts.includes('notify'),
      tell: p?.on_change === 'notify',
    }
  })
  function pickOnChange(choice: string) {
    if (choice !== 'leave') return setOnChange(choice)
    return setOnChange((plan.value?.on_change_options || []).includes('list') ? 'list' : 'ignore')
  }

  // Paused by a hand send: Resume plan / Keep mine.
  const pausedText = computed(() => {
    const p = plan.value?.paused
    if (!p) return ''
    if (p.kind === 'set') return `Paused: you sent a poster by hand, so ${p.creator || 'the creator'}'s MediUX set stopped updating it.`
    const what = p.pieces.map(x => (x === 'poster' ? 'the poster' : x)).join(', ')
    return `Paused: you sent ${what} by hand, so MediUX leaves ${p.pieces.length === 1 ? 'it' : 'them'} alone.`
  })
  async function pauseAction(kind: 'resume' | 'keep-mine') {
    if (kind === 'resume') {
      const ok = await confirmDialog({
        title: 'Resume the plan?', message: `The plan takes the poster back and sends it to ${where()}.`, confirmLabel: 'Resume and send',
      })
      if (!ok) return
    }
    saving.value = true
    try {
      const data = await post(`/api/poster-plan/${kind}`, ids())
      hooks.say(kind === 'resume' ? (data.status === 'queued' ? 'Resumed: sending the poster now.' : (data.reason || 'Nothing to resume.')) : 'Kept your poster.')
      await reloadMode()
      await reload()
      hooks.changed()
    } catch {
      hooks.say("Couldn't do that.", true)
    } finally {
      saving.value = false
    }
  }

  // "Should have overlays": the List view's check, for this title.
  const missingOverlays = computed(() => (row.value?.overlays?.missing ? (row.value.overlays.reason || { code: '', text: 'Its plan draws overlays.' }) : null))
  async function checkAction(action: 'fix-overlays' | 'overlays-fine') {
    if (action === 'fix-overlays') {
      const key = movie().key
      const ok = await confirmDialog({
        title: 'Send this poster again with overlays?',
        message: `It gets the overlays its plan wants and is sent to ${where()}.`,
        confirmLabel: 'Send',
      })
      if (!ok || movie().key !== key) return
    }
    saving.value = true
    try {
      const d = await post(`/api/library-list/${action}`, { server_id: serverId.value, library_id: libraryId.value,
        media_type: mediaType.value, items: rowItems() })
      hooks.say(action === 'overlays-fine' ? 'No longer flagged.' : d.fixed ? 'Sending it again with overlays.' : (d.errors?.[0] || 'Nothing to fix.'))
      await loadRow()
      hooks.changed()
      later(reload)
    } catch {
      hooks.say("Couldn't do that.", true)
    } finally {
      saving.value = false
    }
  }
  async function dismissWarning() {
    try {
      await dismissModeWarning(groupId.value, mediaType.value, items())
      warning.value = ''
      hooks.changed()
    } catch { /* leave it showing */ }
  }

  // "Send poster now" (always the poster alone; POST /api/poster-plan/apply). Only plans that can send.
  const canApply = computed(() => !!plan.value && !plan.value.paused && posterChoice.value !== 'leave' && posterChoice.value !== 'set'
    && (posterChoice.value !== 'design' || !!plan.value.design_preset))
  async function apply() {
    const key = movie().key
    const what = posterChoice.value === 'design' ? 'Simposter makes the poster with its design and sends it'
      : posterChoice.value === 'server' ? "The overlays are drawn on the server's poster and sent"
      : "MediUX is checked now and the plan's poster is sent"
    const noKey = posterChoice.value === 'design' && noTmdbKeyNote()
    const ok = await confirmDialog({ title: `Send to ${where()}?`, message: `${what} to ${where()}.${noKey ? `\n\n${noKey}` : ''}`, confirmLabel: 'Send' })
    if (!ok || movie().key !== key) return
    saving.value = true
    try {
      const d = await post('/api/poster-plan/apply', { ...ids(), poster_only: true })
      const to = (d.sent || []).join(', ')
      hooks.say(d.status === 'skipped' || d.status === 'failed' ? `Nothing sent${d.reason ? `. ${d.reason}` : ''}`
        : d.status === 'queued' ? 'Queued to send.'
        : d.status === 'partial' ? `Sent to ${to}. Not sent to ${d.reason}` : to ? `Sent to ${to}.` : 'Sent.',
      d.status === 'failed' || d.status === 'partial')
      if (d.status !== 'skipped') hooks.changed()
      await reload()
      later(reload)
    } catch (e) {
      hooks.say(`Couldn't send: ${(e as Error).message}`, true)
    } finally {
      saving.value = false
    }
  }

  // Server's poster: which preset Simposter redraws on its own.
  const ooPreset = ref<OverlayOnlyPreset | null | undefined>(undefined)
  watch([mode, loaded], async () => {
    ooPreset.value = undefined
    if (mode.value !== 'overlay_only' || !applicable.value) return
    const s = seq
    const found = await getOverlayOnlyPreset({ ...ids(), media_type: mediaType.value }).catch(() => null)
    if (s === seq) ooPreset.value = found
  })
  const ooText = computed(() => {
    const p = ooPreset.value
    if (p === undefined) return ''
    if (!p) return 'When another app changes the poster, no overlays are drawn yet: no design is known. Send it once from the designer, or pick a design in Settings, Library groups.'
    return `When another app changes the poster, Simposter draws the ${p.preset_name} overlays on it (${OVERLAY_ONLY_SOURCE[p.source]}).`
  })

  watch(() => movie().key, () => {
    seq++
    mode.value = movie().poster_mode || 'full'
    reason.value = movie().poster_mode_reason || ''
    warning.value = movie().poster_mode_warning || ''
    plan.value = null
    row.value = null
    loaded.value = false
    if (!applicable.value) return
    void loadGroup(seq)
    void reload()
  }, { immediate: true })

  return reactive({
    applicable, loaded, plan, row, saving, revision, mode, warning, groupId, posterChoice, overlaysOn, overlayPreset,
    following, planValue, overlayPresets, missingPresets, missingInherited, sourceText, isManual, onChange, pausedText,
    missingOverlays, canApply, ooText,
    onPlanChange, backToDefault, pickOnChange, setOnChange, pauseAction, checkAction, keepMine, dismissWarning, apply, reload,
  })
}
export type PosterPlan = ReturnType<typeof usePosterPlan>
