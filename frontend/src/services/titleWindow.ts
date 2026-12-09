// Title window (Simposter v2 Phase 2): the data it needs besides the images.
import { getApiBase } from '@/services/apiBase'
import type { FollowPiece, FollowRow, FollowTitle } from '@/services/mediuxFollow'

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
}

/** Imports "with overlays" draw this library's auto-generate preset's overlays
 *  (Settings → Libraries). null: the library has none, so there's nothing to draw. */
export interface OverlayPreset {
  template_id: string
  preset_id: string
  preset_name: string
}

const TEMPLATE_NAMES: Record<string, string> = { uniformlogo: 'Uniform Logo' }

/** "the Plex-Requests preset (Uniform Logo template)" */
export function overlayPresetText(p: OverlayPreset): string {
  return `the ${p.preset_name} preset (${TEMPLATE_NAMES[p.template_id] || p.template_id} template)`
}

/** A poster preset an import "with overlays" can draw (Kometa Creator presets left out). */
export interface PosterPreset {
  template_id: string
  preset_id: string
  preset_name: string
  has_overlays: boolean
}

let posterPresetsCache: Promise<PosterPreset[]> | null = null
export function getPosterPresets(force = false): Promise<PosterPreset[]> {
  if (!posterPresetsCache || force) {
    posterPresetsCache = getJson<{ presets: PosterPreset[] }>(`${getApiBase()}/api/mediux-follow/overlay-presets`)
      .then(r => r.presets || [])
      .catch(() => { posterPresetsCache = null; return [] })
  }
  return posterPresetsCache
}

/** The picker's starting choice: the library's auto-generate preset when it's a
 *  poster preset with overlays, else the first poster preset with overlays. */
export function defaultPosterPreset(list: PosterPreset[], auto: OverlayPreset | null): PosterPreset | null {
  const usable = list.filter(p => p.has_overlays)
  const a = auto && usable.find(p => p.template_id === auto.template_id &&
    (p.preset_id === auto.preset_id || `${p.template_id}:${p.preset_id}` === auto.preset_id))
  return a || usable[0] || null
}

export const NO_POSTER_PRESET =
  'No poster preset has overlays yet. Add overlays to a preset in Template Manager.'

export const NO_OVERLAY_PRESET =
  "This library has no auto-generate preset, so there are no overlays to add. Pick one in Settings → Libraries."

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

export async function getMediuxSets(mediaType: 'movie' | 'tv', tmdbId: number): Promise<{ enabled: boolean; sets: MediuxSetSummary[] }> {
  return getJson(`${getApiBase()}/api/mediux-follow/sets?media_type=${mediaType}&tmdb_id=${tmdbId}`)
}

/** The tag a piece shows: who it follows, or why not. */
export function pieceTag(row: FollowRow | undefined): { text: string; kind: 'following' | 'own' | 'gone' | 'dropped' } {
  if (!row) return { text: 'Your own', kind: 'own' }
  if (row.status === 'following') return { text: `Following ${row.creator || 'a creator'}`, kind: 'following' }
  if (row.status === 'gone') return { text: 'Removed by the creator', kind: 'gone' }
  return { text: row.status_reason === 'Stopped by you' ? 'Stopped following' : 'Your own (changed by hand)', kind: 'dropped' }
}
