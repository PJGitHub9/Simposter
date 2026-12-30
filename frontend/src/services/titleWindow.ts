// Title window (Simposter v2 Phase 2): the data it needs besides the images.
import { getApiBase } from '@/services/apiBase'
import type { FollowPiece, FollowRow, FollowTitle } from '@/services/mediuxFollow'
import { templateLabel } from '@/services/templateNames'

export interface TitleCopy {
  server_id: string
  rating_key: string
  library_id: string
  type: string
  title?: string
  year?: number | string
}

export interface TitleInfo {
  pieces: FollowRow[]
  copies: TitleCopy[]
  can_take: Record<FollowPiece, string[]>
  reasons: Partial<Record<FollowPiece, string>>
  /** Applied boxsets this title follows a set from (Phase 3). */
  boxsets?: { id: string; title: string }[]
  /** The library's auto-generate template and preset: where "with overlays" gets them. */
  overlay_preset?: OverlayPreset | null
  /** Pieces waiting for a followed set to add them (v1.9.61). */
  waiting?: WaitingPiece[]
}

export interface WaitingPiece {
  piece: FollowPiece | 'title_card'
  set_id: string
  creator: string
  created_at?: string
}

/** Imports "with overlays" draw this library's design preset's overlays
 *  (Settings → Library groups). null: the library has none, so there's nothing to draw. */
export interface OverlayPreset {
  template_id: string
  preset_id: string
  preset_name: string
}

/** "the simposter-main preset (Poster template)" */
export function overlayPresetText(p: OverlayPreset): string {
  return `the ${p.preset_name} design (${templateLabel(p.template_id)} template)`
}

/** A poster preset an import "with overlays" can draw (Kometa Creator presets left out). */
export interface PosterPreset {
  template_id: string
  preset_id: string
  preset_name: string
  has_overlays: boolean
  /** The names of the overlays in it. */
  overlays?: string[]
}

/** "simposter-main: Quality corner, Ratings", so a design's name says what it draws. */
export function overlayChoiceText(p: { preset_name: string; overlays?: string[] }): string {
  const o = p.overlays || []
  if (!o.length) return p.preset_name
  return `${p.preset_name}: ${o.slice(0, 2).join(', ')}${o.length > 2 ? ` +${o.length - 2}` : ''}`
}

let posterPresetsCache: Promise<PosterPreset[]> | null = null
let posterPresetsAt = 0
export function getPosterPresets(force = false): Promise<PosterPreset[]> {
  // Kept for a moment only: overlays added in Designs show up without a page reload.
  if (!posterPresetsCache || force || Date.now() - posterPresetsAt > 20000) {
    posterPresetsAt = Date.now()
    posterPresetsCache = getJson<{ presets: PosterPreset[] }>(`${getApiBase()}/api/mediux-follow/overlay-presets`)
      .then(r => r.presets || [])
      .catch(() => { posterPresetsCache = null; return [] })
  }
  return posterPresetsCache
}

/** The picker's starting choice: the library's design preset when it's a
 *  poster preset with overlays, else the first poster preset with overlays. */
export function defaultPosterPreset(list: PosterPreset[], auto: OverlayPreset | null): PosterPreset | null {
  const usable = list.filter(p => p.has_overlays)
  const a = auto && usable.find(p => p.template_id === auto.template_id &&
    (p.preset_id === auto.preset_id || `${p.template_id}:${p.preset_id}` === auto.preset_id))
  return a || usable[0] || null
}

export const NO_POSTER_PRESET =
  'No poster design has overlays yet. Add overlays to a poster design in Designs.'

export const NO_OVERLAY_PRESET =
  "This library has no design, so there are no overlays to add. Pick one in Settings → Library groups."

/** The collection a movie belongs to (TMDb's, which MediUX shares), with its MediUX link. */
export interface TitleCollection { tmdb_id: number; title: string; url: string }
export async function getTitleCollection(tmdbId: number): Promise<TitleCollection | null> {
  return (await getJson<{ collection: TitleCollection | null }>(`${getApiBase()}/api/mediux-follow/collection?tmdb_id=${tmdbId}`)).collection
}

export async function getOverlayPreset(serverId: string, libraryId: string, mediaType: 'movie' | 'tv'): Promise<OverlayPreset | null> {
  const q = new URLSearchParams({ server_id: serverId, library_id: libraryId, media_type: mediaType })
  return (await getJson<{ preset: OverlayPreset | null }>(`${getApiBase()}/api/mediux-follow/overlay-preset?${q}`)).preset
}

export interface MediuxSetSummary {
  set_id: string
  title: string
  creator: string
  popularity: number
  pieces: Partial<Record<FollowPiece, { thumb?: string; image_id?: string }>>
  seasons: number
  season_posters?: { season: number; thumb: string }[]
  /** Episode title cards by season number ("1": 8). */
  title_cards?: Record<string, number>
  title_card_cover?: string | null
}

// --- Episode title cards (v1.9.24) ------------------------------------------

export interface SetTitleCards {
  set_id: string
  creator: string
  seasons: { season: number; episodes: { episode: number; thumb: string; image_id: string }[] }[]
}

export interface ServerEpisode {
  episode: number
  title: string
  keys: Record<string, string>
  // Servers where the followed card was changed outside Simposter.
  changed_on?: string[]
  /** Where the card came from (v1.9.120): followed from a set, made in
   *  Simposter (made_pending: the followed set replaces it once the creator
   *  adds this episode's card), a set card no longer followed, removed by
   *  the creator, changed outside Simposter, or the server's own image. */
  source?: 'set' | 'made' | 'made_pending' | 'unfollowed' | 'gone' | 'changed' | 'server'
}

export interface ServerTitleCards {
  servers: { server_id: string; label: string }[]
  not_supported: string[]
  errors: string[]
  seasons: { season: number; episodes: ServerEpisode[] }[]
  /** "season:episode" → the set its title card follows */
  follows: Record<string, { status: string; set_id: string; creator: string; reason?: string | null }>
  /** The creator whose followed cards will replace ones made in Simposter (v1.9.120). */
  upgrade_from?: string | null
  /** The title card preset whose overlays go on this show's MediUX title cards now (pr-116 edits). */
  card_overlay_preset_id?: string | null
  /** Title card presets that have overlays. */
  card_overlay_presets?: { id: string; name: string }[]
}

export interface TitleCardJob {
  running: boolean
  done: number
  total: number
  title_key: string | null
  result: TitleCardResult | null
  /** Imports waiting their turn, in order (v1.9.63). */
  queued?: { title_key: string; label: string }[]
  /** The last result per show ("tv:<tmdb>"). */
  results?: Record<string, TitleCardResult>
}

export interface TitleCardResult { sent: number; missing: number; total: number; errors: string[]; preset_id?: string }

export function getSetTitleCards(tmdbId: number, setId: string): Promise<SetTitleCards> {
  return getJson(`${getApiBase()}/api/mediux-follow/title-cards?tmdb_id=${tmdbId}&set_id=${encodeURIComponent(setId)}`)
}

export function getServerTitleCards(t: FollowTitle): Promise<ServerTitleCards> {
  const q = new URLSearchParams({ server_id: t.server_id, library_id: t.library_id })
  if (t.tmdb_id) q.set('tmdb_id', String(t.tmdb_id))
  if (t.tvdb_id) q.set('tvdb_id', String(t.tvdb_id))
  return getJson(`${getApiBase()}/api/title-cards/server?${q}`)
}

export function titleCardThumbUrl(serverId: string, itemId: string, v: number): string {
  return `${getApiBase()}/api/title-cards/thumb?server_id=${encodeURIComponent(serverId)}&item_id=${encodeURIComponent(itemId)}&v=${v}`
}

/** Starts the import, or queues it behind the one running: returns how many
 *  imports are ahead of it (0 = started now). */
/** cardOverlay: a title card preset whose overlays go on the cards, '' for
 * none, undefined for the show's own choice (its rule or library). */
export async function startTitleCardImport(t: FollowTitle, setId: string, episodes: [number, number][] | null,
  cardOverlay?: string): Promise<number> {
  const res = await fetch(`${getApiBase()}/api/title-cards/import`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ server_id: t.server_id, library_id: t.library_id, tmdb_id: t.tmdb_id, tvdb_id: t.tvdb_id,
      set_id: setId, episodes, ...(cardOverlay === undefined ? {} : { card_overlay_preset_id: cardOverlay }) }),
  })
  if (!res.ok) {
    let msg = `HTTP ${res.status}`
    try { msg = (await res.json()).detail || msg } catch { /* keep */ }
    throw new Error(msg)
  }
  const body = await res.json().catch(() => ({}))
  return Number(body?.queued) || 0
}

/** The refresh button on one episode's title card (pr-116 edits). */
export async function refreshTitleCard(t: FollowTitle, season: number, episode: number): Promise<{ action: string; text: string }> {
  const res = await fetch(`${getApiBase()}/api/title-cards/refresh`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ server_id: t.server_id, library_id: t.library_id, tmdb_id: t.tmdb_id, tvdb_id: t.tvdb_id,
      season, episode }),
  })
  if (!res.ok) {
    let msg = `HTTP ${res.status}`
    try { msg = (await res.json()).detail || msg } catch { /* keep */ }
    throw new Error(msg)
  }
  return res.json()
}

/** Title cards made with a title card preset (v1.9.86), in the same queue as imports. */
export async function startTitleCardDesign(t: FollowTitle, presetId: string, episodes: [number, number][] | null): Promise<number> {
  const res = await fetch(`${getApiBase()}/api/title-cards/design`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ server_id: t.server_id, library_id: t.library_id, tmdb_id: t.tmdb_id, tvdb_id: t.tvdb_id,
      preset_id: presetId, episodes }),
  })
  if (!res.ok) {
    let msg = `HTTP ${res.status}`
    try { msg = (await res.json()).detail || msg } catch { /* keep */ }
    throw new Error(msg)
  }
  const body = await res.json().catch(() => ({}))
  return Number(body?.queued) || 0
}

export function titleCardJob(): Promise<TitleCardJob> {
  return getJson(`${getApiBase()}/api/title-cards/import`)
}

/** A piece Batch Edit and boxsets can apply: the title pieces, plus episode title cards for shows (v1.9.24). */
export type ApplyPiece = FollowPiece | 'title_card'
export const APPLY_LABELS: Record<ApplyPiece, string> = {
  poster: 'Poster', logo: 'Logo', backdrop: 'Backdrop', square_art: 'Square art', thumb: 'Thumb art', title_card: 'Title cards',
}

export const PIECE_LABELS: Record<FollowPiece, string> = {
  poster: 'Poster',
  logo: 'Logo',
  backdrop: 'Backdrop',
  square_art: 'Square art',
  thumb: 'Thumb art',
}

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch { /* keep the status */ }
    throw new Error(detail)
  }
  return res.json()
}

export function getTitleInfo(t: FollowTitle): Promise<TitleInfo> {
  const q = new URLSearchParams({ server_id: t.server_id, library_id: t.library_id, media_type: t.media_type })
  if (t.tmdb_id) q.set('tmdb_id', String(t.tmdb_id))
  if (t.tvdb_id) q.set('tvdb_id', String(t.tvdb_id))
  return getJson(`${getApiBase()}/api/mediux-follow/title?${q}`)
}

/** unavailable: MediUX couldn't be read just now (v1.9.63); stale: the sets
 *  shown are the last ones read. retry asks MediUX again now. */
export async function getMediuxSets(mediaType: 'movie' | 'tv', tmdbId: number, retry = false): Promise<{
  enabled: boolean; sets: MediuxSetSummary[]; unavailable?: boolean; stale?: boolean }> {
  return getJson(`${getApiBase()}/api/mediux-follow/sets?media_type=${mediaType}&tmdb_id=${tmdbId}${retry ? '&retry=1' : ''}`)
}

/** The tag a piece shows: who it follows, or why not. */
export function pieceTag(row: FollowRow | undefined): { text: string; kind: 'following' | 'own' | 'gone' | 'dropped' } {
  if (!row) return { text: 'Your own', kind: 'own' }
  if (row.status === 'following') return { text: `Following ${row.creator || 'a creator'}`, kind: 'following' }
  if (row.status === 'gone') return { text: 'Removed by the creator', kind: 'gone' }
  return { text: row.status_reason === 'Stopped by you' ? 'Stopped following' : 'Your own (changed by hand)', kind: 'dropped' }
}
