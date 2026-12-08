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
}

export interface MediuxSetSummary {
  set_id: string
  title: string
  creator: string
  popularity: number
  pieces: Partial<Record<FollowPiece, { thumb?: string; image_id?: string }>>
  seasons: number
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
