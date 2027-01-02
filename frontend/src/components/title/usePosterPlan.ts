// The title page's poster plan: the same settings, checks and endpoints as the
// editor's "Poster plan" card (components/editor/PosterModeLine.vue). The plan is
// picked first and sent with one button that names the servers.
import { noTmdbKeyNote } from '@/composables/useHealth'
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import {
  dismissModeWarning, getOverlayOnlyPreset, groupIdFor, modeReasonText, OVERLAY_ONLY_SOURCE, setPosterModes,
  type OverlayOnlyPreset,
} from '@/services/posterModes'
import { stopFollowing } from '@/services/mediuxFollow'
import { getPosterPresets, type PosterPreset } from '@/services/titleWindow'
import { confirmDialog } from '@/composables/useConfirm'
import type { MovieInput } from '@/services/types'
import type { CopyFacts } from './titleFacts'
import { modeOf, picksOf, usePlanDraft } from '@/composables/usePlanDraft'
import type { PlanValue } from '@/components/common/PlanBox.vue'

export type Plan = {
  mediux_checked?: { n: number; text: string } | null
  poster: 'design' | 'mediux' | 'server'
  overlays: boolean | null
  mediux: { pick: 'ranked' | 'set'; creator?: string; set_id?: string } | null
  on_change: string
  origin: string
  reason?: string
  overlay_preset?: { preset_name?: string; preset_id?: string; template_id?: string } | null
  overlay_start?: { preset_name?: string; preset_id?: string; template_id?: string; source?: string } | null
  design_start?: { preset_name?: string } | null
  design_preset?: { preset_name?: string; preset_id?: string; template_id?: string } | null
  on_change_options?: string[]
  on_change_default?: string
  on_change_custom?: boolean
  on_change_from?: 'library' | 'history'
  paused?: { kind: 'mediux' | 'set' | 'kept'; pieces: string[]; creator?: string } | null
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
  list: 'Leave it (listed in History)', ignore: 'Leave it',
}
const LEAVE = ['list', 'notify', 'ignore']
export const keyOfPreset = (p: { template_id?: string; preset_id: string }) => `${p.template_id || 'uniformlogo'}:${p.preset_id}`

export function usePosterPlan(
  movie: () => MovieInput,
  hooks: { servers: () => string; say: (text: string, isError?: boolean) => void; changed: () => void
    facts: () => Promise<CopyFacts[]>; serverName: (id: string) => string },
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
    // A followed set keeps its own word: an import without overlays stores leave_alone underneath.
    if (p?.poster === 'mediux' && p.mediux?.pick === 'set') return 'set'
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
  // Picked first, sent once: nothing is saved until Change and send.
  const overlayStart = computed(() => {
    const o = plan.value?.overlay_preset || plan.value?.overlay_start
    const named = !!plan.value?.overlay_preset || ['chosen', 'rule', 'library'].includes(plan.value?.overlay_start?.source || '')
    return { id: o?.preset_id ? keyOfPreset({ template_id: o.template_id, preset_id: o.preset_id }) : (overlayPresets.value[0]?.id || ''), named }
  })
  const pick = usePlanDraft(() => planValue.value, () => overlayStart.value)
  const draft = pick.draft
  const draftText = computed(() => {
    const v = draft.value
    if (!v) return ''
    const stop = posterChoice.value === 'set' ? `Stops following ${following.value}'s set. ` : ''
    if (v.from === 'leave') return `${stop}The posters on ${where()} stay as they are.`
    if (v.from === 'design' && !plan.value?.design_start) return `${stop}No design is set for this library, so nothing is sent. Pick one in Settings, Library groups.`
    if (!pick.ready.value) return 'No design with overlays yet. Add overlays to one in Designs.'
    return `${stop}Not sent yet. Goes to ${where()}.`
  })
  const draftSends = computed(() => pick.sends.value && !(draft.value?.from === 'design' && !plan.value?.design_start))
  /** Carry out a plan that now is a Simposter design: the poster alone. */
  async function sendDesign(title: ReturnType<typeof ids>): Promise<string> {
    const d = await post('/api/poster-plan/apply', { ...title, poster_only: true })
    if (d.status === 'skipped' || d.status === 'failed') throw new Error(d.reason || 'the log has the details')
    const to = (d.sent || []).join(', ')
    return d.status === 'partial' ? `Sent to ${to}. Not sent to ${d.reason}` : to ? `Sent to ${to}.` : 'Sent.'
  }
  // A send that runs in the background: the page follows it and says how it
  // ended, instead of showing how things were when the button was pressed.
  const waiting = ref<string[]>([])
  const copyId = (f: CopyFacts) => `${f.server_id}:${f.rating_key}`
  const markOf = (f: CopyFacts) => `${f.sent?.at || ''}|${f.sent?.source || ''}|${f.failed?.at || ''}`
  // How many times MediUX was looked at for this title: one more means the send has ended.
  const looks = () => plan.value?.mediux_checked?.n ?? 0
  let looksBefore = 0
  const marks = async () => {
    const [list] = await Promise.all([hooks.facts(), loadPlan()])
    looksBefore = looks()
    return new Map(list.map(f => [copyId(f), markOf(f)]))
  }
  let followNo = 0
  let gone = false
  onBeforeUnmount(() => { gone = true })
  async function followSend(before: Map<string, string>) {
    const mine = ++followNo
    const key = movie().key
    const left = () => gone || mine !== followNo || movie().key !== key
    waiting.value = [...before.keys()]
    let done: CopyFacts[] = []
    let quiet = 0
    let ended = false
    const start = looksBefore
    for (const until = Date.now() + 60000; Date.now() < until;) {
      await new Promise(r => window.setTimeout(r, 2000))
      if (left()) return
      await loadPlan()
      ended = looks() > start
      const now = (await hooks.facts()).filter(f => before.has(copyId(f)) && markOf(f) !== before.get(copyId(f)))
      if (left()) return
      quiet = now.length === done.length ? quiet + 1 : 0
      done = now
      waiting.value = [...before.keys()].filter(k => !done.some(f => copyId(f) === k))
      // Every server answered, or the rest stayed quiet for a while after the first did.
      if (ended || done.length && (!waiting.value.length || quiet >= 5)) break
    }
    const names = (l: CopyFacts[]) => [...new Set(l.map(f => hooks.serverName(f.server_id)))].join(', ')
    const bad = done.filter(f => f.failed)
    const ok = done.filter(f => !f.failed)
    // A server that couldn't be reached has no record of its own; the run's first problem names it.
    const problem = ended ? plan.value?.mediux_checked?.text || '' : ''
    const missed = waiting.value.map(k => k.slice(0, k.indexOf(':'))).filter((s, i, l) => l.indexOf(s) === i && problem.includes(`poster on ${s}:`))
    hooks.say([ok.length ? `Sent to ${names(ok)}.` : '',
      ok.length && missed.length ? `Couldn't send to ${missed.map(hooks.serverName).join(', ')}.` : '',
      bad.length ? `Not sent to ${names(bad)}: ${bad[0]!.failed!.error || 'the last send failed'}` : '',
      done.length ? '' : ended && plan.value?.mediux_checked?.text ? `Nothing was sent. ${plan.value.mediux_checked.text}.` : 'Nothing was sent yet. Logs says why.',
    ].filter(Boolean).join(' '), !!bad.length)
    await reload()
    if (left()) return
    waiting.value = []
    hooks.changed()
  }
  async function applyDraft() {
    const v = draft.value
    const next = v && modeOf(v)
    if (!v || !next || !pick.ready.value || !loaded.value || saving.value) return
    const key = movie().key
    // This title's ids: another one can be opened while it is being sent.
    const [title, group, list, stop, to] = [ids(), groupId.value, items(), posterChoice.value === 'set' ? followTitle() : null, where()]
    const sends = draftSends.value
    let saved = false
    saving.value = true
    // Read before anything is queued, so a quick send isn't missed.
    const before = sends && next !== 'full' ? await marks() : null
    try {
      if (stop) await stopFollowing(stop, 'poster', null)
      await setPosterModes(group, title.media_type, list, next, false, false, { ...picksOf(v), resend: sends })
      saved = true
      const sent = sends && next === 'full' ? await sendDesign(title) : sends ? `Plan saved. Sending to ${to}.` : 'Plan saved.'
      if (movie().key === key) hooks.say(sent)
    } catch (e) {
      if (movie().key === key) hooks.say(saved ? `Plan saved, but nothing was sent: ${(e as Error).message}` : "Couldn't save the plan.", true)
    } finally {
      if (movie().key === key) {
        await reload()
        if (saved) pick.clear()
        hooks.changed()
        if (saved && before) void followSend(before)
      }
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
      hooks.say('Your poster stays, and its overlays keep updating. Nothing was sent.')
      hooks.changed()
      await loadGroup(seq)
      await reload()
    } catch (e) {
      hooks.say(`Couldn't keep it: ${(e as Error).message}`, true)
    } finally {
      saving.value = false
    }
  }
  async function backToDefault() {
    const key = movie().key
    const ok = await confirmDialog({
      title: 'Go back to the tag rules or the library default for this title?',
      message: `Its poster is sent again by that plan to ${where()}.`,
      confirmLabel: 'Go back and send',
    })
    if (!ok || movie().key !== key) return
    const title = ids()
    saving.value = true
    try {
      await setPosterModes(groupId.value, title.media_type, items(), null)
      await reload()
      if (movie().key !== key) return
      const own = plan.value?.poster === 'design' && !!plan.value.design_preset
      hooks.say(own ? await sendDesign(title) : 'Back on the library default.')
    } catch (e) {
      hooks.say(`Couldn't finish: ${(e as Error).message}`, true)
    } finally {
      await reload()
      hooks.changed()
      later(reload)
      saving.value = false
    }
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
    if (p.kind === 'kept') return 'You kept the poster you sent. Its overlays still update.'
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
      const before = action === 'fix-overlays' ? await marks() : null
      const d = await post(`/api/library-list/${action}`, { server_id: serverId.value, library_id: libraryId.value,
        media_type: mediaType.value, items: rowItems() })
      hooks.say(action === 'overlays-fine' ? 'No longer flagged.' : d.fixed ? 'Sending it again with overlays.' : (d.errors?.[0] || 'Nothing to fix.'))
      await loadRow()
      hooks.changed()
      // Say how the send ended, not just that it started.
      if (before && d.fixed) void followSend(before)
      else later(reload)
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
      const before = await marks()
      const d = await post('/api/poster-plan/apply', { ...ids(), poster_only: true })
      const to = (d.sent || []).join(', ')
      hooks.say(d.status === 'skipped' || d.status === 'failed' ? `Nothing sent${d.reason ? `. ${d.reason}` : ''}`
        : d.status === 'queued' ? `Sending to ${where()}.`
        : d.status === 'partial' ? `Sent to ${to}. Not sent to ${d.reason}` : to ? `Sent to ${to}.` : 'Sent.',
      d.status === 'failed' || d.status === 'partial')
      if (d.status !== 'skipped') hooks.changed()
      await reload()
      if (d.status === 'queued') void followSend(before)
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

  // Also when a title's ids come in after its page opened (TitleWindow.findIds).
  watch(() => `${movie().key}|${applicable.value}`, () => {
    seq++
    followNo++
    waiting.value = []
    pick.clear()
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
    applicable, loaded, plan, row, saving, waiting, mode, warning, groupId, posterChoice, overlaysOn, overlayPreset,
    following, planValue, overlayPresets, missingPresets, missingInherited, sourceText, isManual, onChange, pausedText,
    missingOverlays, canApply, ooText,
    shown: pick.value, draft, draftText, draftSends, draftReady: pick.ready, editPlan: pick.edit, clearDraft: pick.clear, applyDraft, backToDefault, pickOnChange, setOnChange, pauseAction, checkAction, keepMine, dismissWarning, apply, reload,
  })
}
export type PosterPlan = ReturnType<typeof usePosterPlan>
