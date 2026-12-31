// The setup's poster plan: the four choices on step 3, written to the app's own
// plan settings, plus previewing and sending a few titles on step 4.
import type { ArtPlan, LibraryGroup, PosterModeRule } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { labelsToRemoveFor } from '@/services/labelsToRemove'
import { modeLabel } from '@/services/posterModes'
import type { SetupState } from './setupState'

export type PlanChoice = 'keep_current' | 'mediux_overlay' | 'design' | 'server_overlay' | 'mediux'

export const PLAN_OPTIONS: { value: PlanChoice; title: string; desc: string }[] = [
  { value: 'mediux_overlay', title: 'MediUX + overlays', desc: 'Community poster sets where they exist. Your Simposter design fills the gaps. Overlays on both.' },
  { value: 'design', title: 'Simposter design', desc: 'Every poster made from TMDb art with your chosen design, plus any overlays you pick.' },
  { value: 'server_overlay', title: "Server's poster + overlays", desc: "Your server's current posters stay. Only overlays are added." },
  { value: 'mediux', title: 'MediUX, no overlays', desc: 'Community poster sets, untouched. Your Simposter design fills the gaps.' },
]

/** MediUX and keep-my-posters plans also apply to titles already in the library. */
export const planTouchesExisting = (p: PlanChoice) => p === 'mediux' || p === 'mediux_overlay' || p === 'server_overlay'

const choiceOfMode = (mode?: string | null): PlanChoice | null =>
  mode == null || mode === 'full' ? 'design' : mode === 'overlay_only' ? 'server_overlay'
    : mode === 'mediux' || mode === 'mediux_overlay' ? mode : null

/** A re-run starts from what the libraries already use. */
export function currentPlan(groups: LibraryGroup[]): PlanChoice {
  const found = new Set(groups.filter(g => g.members.length).map(g => choiceOfMode(g.posterModeDefault)))
  const only = found.size === 1 ? [...found][0] : null
  return only || (found.size ? 'keep_current' : 'design')
}

export interface PlanState {
  plan: PlanChoice
  presetId: string
  overlayIds: string[]     // starter poster overlays ticked here
  cardOverlayIds: string[] // starter title card overlays ticked here
  creators: string[]       // MediUX creators, best first
  auraLabel: string        // '' = no label rule
  initialPlan: PlanChoice
  initialPresetId: string
}

const artPlanFor = (g: LibraryGroup, plan: Exclude<PlanChoice, 'keep_current'>, presetId: string, isRerun = true): ArtPlan => {
  const source = plan === 'design' ? 'design' : plan === 'server_overlay' ? 'server' : 'mediux'
  const overlays = plan === 'mediux_overlay' || plan === 'server_overlay'
  const preset = presetId || null
  const base: ArtPlan = g.artPlan ? JSON.parse(JSON.stringify(g.artPlan)) : {
    scan: true, fillFollowedGaps: false, oneCreator: false,
    poster: { auto: true, source: 'design' },
    season: { source: 'series' },
    thumb: { auto: false, source: 'design', presetId: null },
    backdrop: { auto: false, source: 'tmdb', waiting: 'tmdb' },
    titlecard: { auto: false, source: 'design', presetId: null, waiting: 'server' },
  }
  base.poster = {
    ...base.poster, source, overlays, ...(isRerun ? {} : { auto: true }),
    templateId: preset ? 'uniformlogo' : null, presetId: preset,
    overlayTemplateId: overlays && source !== 'design' ? 'uniformlogo' : null,
    overlayPresetId: overlays && source !== 'design' ? preset : null,
    waiting: source === 'mediux' ? 'design' : 'server',
    waitingTemplateId: 'uniformlogo', waitingPresetId: preset,
  }
  return base
}

// ── Title card overlays ──
// They come from a title card design. A library that sends or draws on its title
// cards already keeps the one it uses; any other gets this one, on the server's cards.
export const CARD_DESIGN = 'title-card-overlays'
const cardSource = (plan: ArtPlan) => {
  const t = plan.titlecard
  if (plan.poster.source === 'mediux' || t.source === 'mediux') return { from: 'mediux' as const, design: t.mediuxOverlayPresetId }
  if (t.auto && t.source === 'design' && t.presetId) return { from: 'design' as const, design: t.presetId }
  return { from: 'server' as const, design: t.overlays ? t.overlayPresetId : null }
}
const usedDesign = (id?: string | null) => (id && id !== 'none' ? id : CARD_DESIGN)

export const picksCardOverlays = (st: PlanState) => st.cardOverlayIds.length > 0 && st.plan !== 'mediux'

/** Point the TV libraries at a design with the ticked title card overlays (store
 *  only, not saved here). Returns the designs that need them. */
export function applyCardOverlays(s: SetupState, st: PlanState): string[] {
  if (!picksCardOverlays(st)) return []
  const designs = new Set<string>()
  s.settings.libraryGroups.value = s.settings.libraryGroups.value.map(g => {
    if (g.mediaType !== 'tv' || !g.members.length) return g
    const plan: ArtPlan = g.artPlan ? JSON.parse(JSON.stringify(g.artPlan)) : artPlanFor(g, 'design', st.presetId, s.isRerun)
    const { from, design } = cardSource(plan)
    const id = usedDesign(design)
    designs.add(id)
    if (from === 'design') return g
    plan.titlecard = from === 'mediux'
      ? { ...plan.titlecard, source: 'mediux', mediuxOverlayPresetId: id }
      : { ...plan.titlecard, auto: false, source: 'server', overlays: true, overlayPresetId: id }
    return { ...g, artPlan: plan }
  })
  return [...designs]
}

/** Put the ticked title card overlays in these designs, making the new one when needed. */
export async function saveCardOverlays(st: PlanState, designs: string[]): Promise<void> {
  if (!designs.length) return
  const have: { id: string }[] = (await (await fetch(`${getApiBase()}/api/presets?include_thumb=1`)).json())?.titlecard?.presets || []
  for (const id of designs) {
    if (id === CARD_DESIGN && !have.some(p => p.id === id)) {
      await post('presets/save', { template_id: 'titlecard', preset_id: id, name: 'Title card overlays', options: { overlay_config_ids: st.cardOverlayIds } })
    } else {
      await post('presets/add-overlays', { template_id: 'titlecard', preset_id: id, config_ids: st.cardOverlayIds })
    }
  }
}

/** Write the plan into the settings store (not saved here). True when changed. */
export function applyPlan(s: SetupState, st: PlanState): boolean {
  const { settings, isRerun } = s
  const before = JSON.stringify([settings.plex.value, settings.libraryGroups.value, settings.mediux.value])
  const preset = st.presetId
  const planChanged = st.plan !== 'keep_current' && (!isRerun || st.plan !== st.initialPlan)
  const presetChanged = isRerun && preset !== st.initialPresetId
  // Turn on auto-generate with the chosen design (first run always; a re-run
  // only when another design was picked). Plex keeps it on the library mapping.
  if (preset && (!isRerun || presetChanged)) {
    const on = (o: any) => ({ ...o, autoGenerateEnabled: true, autoGeneratePresetId: preset, autoGenerateTemplateId: 'uniformlogo' })
    settings.plex.value = {
      ...settings.plex.value,
      libraryMappings: (settings.plex.value.libraryMappings || []).map(on),
      tvShowLibraryMappings: (settings.plex.value.tvShowLibraryMappings || []).map(on),
    }
    settings.libraryGroups.value = settings.libraryGroups.value.map(g =>
      (g.members || []).some(m => m.serverId === 'plex-1') ? g : on(g))
  }
  // A new install on Simposter design needs nothing more: that's the default.
  // After a reload in the middle of setup the groups come back with the plan
  // they were first saved with (posters off), which would undo the lines above.
  const savedPlan = settings.libraryGroups.value.some(g => g.artPlan)
  if (planChanged && st.plan !== 'keep_current' && (isRerun || savedPlan || st.plan !== 'design')) {
    const plan = st.plan
    settings.libraryGroups.value = settings.libraryGroups.value.map(g => {
      if (!g.members.length) return g
      const artPlan = artPlanFor(g, plan, preset, isRerun)
      return { ...g, artPlan, posterModeDefault: plan === 'design' ? null : plan === 'server_overlay' ? 'overlay_only' : plan }
    })
  }
  if (st.plan === 'mediux' || st.plan === 'mediux_overlay') {
    const m = settings.mediux.value
    if (!m?.enabled || JSON.stringify(st.creators) !== JSON.stringify(m.creatorRanking || [])) {
      settings.mediux.value = { ...m, enabled: true, creatorRanking: [...st.creators] }
    }
  }
  if (st.auraLabel) {
    const value = st.auraLabel
    settings.libraryGroups.value = settings.libraryGroups.value.map(g => {
      if (!g.members.some(m => m.serverId === 'plex-1')) return g
      const rules: PosterModeRule[] = g.posterModeRules || []
      if (rules.some(r => r.source === 'plex_label' && r.value.toLowerCase() === value.toLowerCase())) return g
      return { ...g, posterModeRules: [...rules, { source: 'plex_label', value, mode: 'overlay_only' } as PosterModeRule] }
    })
  }
  return JSON.stringify([settings.plex.value, settings.libraryGroups.value, settings.mediux.value]) !== before
}

// ── Titles ──
export interface SetupTitle {
  key: string
  title: string
  year: number | string | null
  isTv: boolean
  serverId: string
  libraryId: string
  groupId: string
  groupMode: string | null
  tmdbId: number | null
  tvdbId: number | null
  labels: string[]
  ownMode: string | null     // a plan of its own (set by hand or a rule)
  addedAt: number
  others: { server_id: string; rating_key: string }[]
}

/** Every title of every library group, newest first. */
export async function loadTitles(s: SetupState): Promise<SetupTitle[]> {
  const out: SetupTitle[] = []
  for (const g of s.settings.libraryGroups.value) {
    const anchor = g.members.find(m => m.serverId === 'plex-1') || g.members[0]
    if (!anchor) continue
    const isTv = g.mediaType === 'tv'
    try {
      const q = new URLSearchParams({ library_id: anchor.libraryId, server_id: anchor.serverId })
      const res = await fetch(`${s.apiBase}/api/${isTv ? 'tv-shows' : 'movies'}?${q}`)
      if (!res.ok) continue
      for (const m of await res.json()) {
        const own = m.poster_mode_reason && m.poster_mode_reason !== 'library default'
        out.push({
          key: String(m.key), title: m.title, year: m.year ?? null, isTv,
          serverId: m.server_id || anchor.serverId, libraryId: String(m.library_id || anchor.libraryId),
          groupId: g.id, groupMode: g.posterModeDefault || null,
          tmdbId: m.tmdb_id ? Number(m.tmdb_id) : null, tvdbId: m.tvdb_id ? Number(m.tvdb_id) : null,
          labels: m.labels || [], ownMode: own ? m.poster_mode : null,
          addedAt: Number(m.addedAt) || 0, others: m.other_servers || [],
        })
      }
    } catch { /* this library shows no titles */ }
  }
  return out.sort((a, b) => b.addedAt - a.addedAt)
}

export const posterUrl = (t: SetupTitle) => `${getApiBase()}/api/${t.isTv ? 'tv-show' : 'movie'}/${encodeURIComponent(t.key)}/poster`

const planFor = (t: SetupTitle, st: PlanState): PlanChoice | null =>
  st.plan === 'keep_current' ? choiceOfMode(t.groupMode) : st.plan

export interface Preview {
  image: string
  note: string
  how: 'design' | 'mediux' | 'overlay' | 'none'
  setId?: string
}

const post = async (path: string, body: unknown) => {
  const res = await fetch(`${getApiBase()}/api/${path}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Simposter answered ${res.status}`)
  return data
}

/** The overlays of the chosen design plus the starters ticked here. */
export async function overlayIdsFor(st: PlanState): Promise<string[]> {
  let own: string[] = []
  try {
    const d = await (await fetch(`${getApiBase()}/api/presets`)).json()
    const o = (d?.uniformlogo?.presets || []).find((p: any) => p.id === st.presetId)?.options || {}
    own = [...(o.overlay_config_ids || []), ...(o.overlay_config_ids_below || [])]
  } catch { /* only the ticked ones */ }
  return [...new Set([...own, ...st.overlayIds])]
}

/** What the plan gives this title. Nothing is sent. */
export async function renderPreview(s: SetupState, st: PlanState, t: SetupTitle): Promise<Preview> {
  const none = (note: string): Preview => ({ image: '', note, how: 'none' })
  if (t.ownMode) return none(`This title has its own plan (${modeLabel(t.ownMode)}), so it's left as it is here.`)
  const plan = planFor(t, st)
  if (!plan) return none("This library's plan leaves the poster as it is.")
  const overlays = await overlayIdsFor(st)
  const design = async (note: string, withOverlays = true): Promise<Preview> => {
    const d = await post('preview', {
      template_id: 'uniformlogo', preset_id: st.presetId || 'simposter-main',
      background_url: `/api/${t.isTv ? 'tv-show' : 'movie'}/${t.key}/poster`, logo_url: null,
      movie_title: t.title, movie_year: Number(t.year) || null, rating_key: t.key, is_tv: t.isTv,
      options: withOverlays && st.overlayIds.length ? { overlay_config_ids: overlays } : {},
    })
    if (!d.image_base64) throw new Error('No preview came back')
    return { image: `data:image/jpeg;base64,${d.image_base64}`, note, how: 'design' }
  }
  if (plan === 'design') return design('Made with your design')
  if (plan === 'server_overlay') {
    if (!overlays.length) return none('No overlays are picked yet, so the poster stays as it is.')
    const d = await post('overlay-only/preview', {
      server_id: t.serverId, rating_key: t.key, is_tv: t.isTv, library_id: t.libraryId,
      template_id: 'uniformlogo', preset_id: st.presetId, overlay_config_ids: overlays,
    })
    if (d.status !== 'ok') return none(d.reason || "Couldn't draw overlays on this poster.")
    return { image: d.image_data, note: "Your server's poster with overlays", how: 'overlay' }
  }
  if (!t.tmdbId) return design('No TMDb match yet, so this uses your design', plan === 'mediux_overlay')
  const d = await post('mediux-first/preview', {
    server_id: t.serverId, rating_key: t.key, library_id: t.libraryId, media_type: t.isTv ? 'tv' : 'movie',
    tmdb_id: t.tmdbId, tvdb_id: t.tvdbId, mode: plan,
  })
  if (d.status === 'mediux') {
    const overlayNote = plan === 'mediux_overlay' && !d.overlays ? '. Overlays are added when it is sent' : ''
    return { image: d.image_data, note: `MediUX set by ${d.creator || 'unknown'}${overlayNote}`, how: 'mediux', setId: d.set_id }
  }
  if (d.status === 'template') return design('No MediUX set found: your design', plan === 'mediux_overlay')
  if (d.status === 'off') return none('MediUX is off until you finish, so there is no preview.')
  return none(d.reason || "MediUX couldn't be read just now. Try again.")
}

const failures = (result: any): string[] => {
  const out: string[] = []
  const walk = (r: any) => {
    if (!r) return
    if (r.status === 'error') out.push(r.error || r.reason || 'failed')
    else if (r.status === 'no_poster_available') out.push('No poster art yet')
    else if (r.status && String(r.status).startsWith('skipped')) out.push(r.reason || 'Skipped')
    for (const sv of r.servers || []) {
      if (sv.poster?.outcome === 'failed' || sv.poster?.outcome === 'not_sent') out.push(sv.poster.reason || 'not sent')
    }
    for (const sub of r.results || []) walk(sub)
  }
  walk(result)
  return [...new Set(out)]
}

/** After a send: the group's servers that don't have the title yet get the same
 *  poster once their library is read (backend/setup_later.py). Never throws. */
async function sendLater(t: SetupTitle, members: number, sentTo: string[], what: Record<string, unknown>): Promise<string[]> {
  if (members <= new Set(sentTo).size) return []
  try {
    const d = await post('first-run/send-later', {
      server_id: t.serverId, rating_key: t.key, library_id: t.libraryId, media_type: t.isTv ? 'tv' : 'movie',
      title: t.title, tmdb_id: t.tmdbId || null, tvdb_id: t.tvdbId || null, sent_to: sentTo, ...what,
    })
    return d.waiting || []
  } catch { return [] }
}

/** Send one title as previewed. Throws with a plain reason when it didn't go.
 *  Returns the servers that get it when their library is read. */
export async function sendTitle(s: SetupState, st: PlanState, t: SetupTitle, p: Preview): Promise<string[]> {
  const group = s.settings.libraryGroups.value.find(g => g.id === t.groupId)
  const members = group?.members || [{ serverId: t.serverId, libraryId: t.libraryId }]
  const copies = [{ server_id: t.serverId, rating_key: t.key }, ...t.others]
  if (p.how === 'mediux') {
    // "With overlays" but the design has none: the set goes up as it is.
    const overlays = planFor(t, st) === 'mediux_overlay' && (await overlayIdsFor(st)).length > 0
    const d = await post('mediux-follow/import', {
      server_id: t.serverId, library_id: t.libraryId, media_type: t.isTv ? 'tv' : 'movie',
      tmdb_id: t.tmdbId, tvdb_id: t.tvdbId, set_id: p.setId, pieces: ['poster'], with_overlays: overlays,
      ...(overlays && st.presetId ? { overlay_template_id: 'uniformlogo', overlay_preset_id: st.presetId } : {}),
    })
    if (d.errors?.length || !d.sent?.length) throw new Error(d.errors?.join('; ') || d.skipped?.[0]?.reason || 'Nothing was sent')
    return sendLater(t, members.length, copies.map(c => c.server_id), { how: 'mediux', set_id: p.setId, with_overlays: overlays, preset_id: st.presetId || null })
  }
  if (p.how === 'overlay') {
    const d = await post('overlay-only/send', {
      server_id: t.serverId, rating_key: t.key, is_tv: t.isTv, library_id: t.libraryId,
      template_id: 'uniformlogo', preset_id: st.presetId, targets: copies,
    })
    const bad = (d.results || []).filter((r: any) => r.status !== 'ok')
    if (bad.length) throw new Error(bad.map((r: any) => `${s.serverName(r.server_id)}: ${r.reason || r.status}`).join('; '))
    return sendLater(t, members.length, copies.map(c => c.server_id), { how: 'overlay', preset_id: st.presetId })
  }
  const onPlex = copies.some(c => c.server_id === 'plex-1')
  const plexLib = members.find(m => m.serverId === 'plex-1')?.libraryId
  const d = await post(t.isTv ? 'batch-tv-shows' : 'batch-movies', {
    rating_keys: [t.key], template_id: 'uniformlogo', preset_id: st.presetId || 'simposter-main', options: {},
    send_to_plex: onPlex, save_locally: false,
    labels: onPlex && plexLib ? labelsToRemoveFor(plexLib, t.isTv ? 'tv' : 'movie') : [],
    library_id: t.libraryId, send_logos_to_plex: !!s.settings.plex.value.sendLogosToPlex,
    targets: copies.map(c => c.server_id).filter(id => id !== 'plex-1'), source_server_id: t.serverId,
    include_leave_alone: true,  // picked here: a MediUX plan's gap is filled with the design
    ...(t.isTv ? { include_series: true, include_seasons: false } : {}),  // only what was previewed
  })
  if (d.still_running) throw new Error('Another batch is running. Try again when it has finished.')
  const bad = failures(d.results?.[0] || { status: 'error', error: 'Nothing came back' })
  if (bad.length) throw new Error(bad.join('; '))
  return sendLater(t, members.length, copies.map(c => c.server_id),
    { how: 'design', preset_id: st.presetId || 'simposter-main', logos: !!s.settings.plex.value.sendLogosToPlex })
}
