// Following MediUX sets (backend/mediux_follow.py): what a title follows,
// import a creator's set and follow it, stop following.
import { getApiBase } from '@/services/apiBase'

export type FollowPiece = 'poster' | 'logo' | 'backdrop' | 'square_art' | 'thumb'

export interface FollowRow {
  piece: FollowPiece
  season_index: number
  set_id: string
  creator: string
  image_id: string
  with_overlays: boolean
  status: 'following' | 'dropped' | 'gone'
  status_reason: string | null
  title: string
  updated_at: string
}

export interface FollowTitle {
  server_id: string
  library_id: string
  media_type: 'movie' | 'tv'
  tmdb_id?: number | null
  tvdb_id?: number | null
}

export interface ImportResult {
  status: 'ok' | 'partial' | 'error'
  sent: string[]
  skipped: { piece: string; reason: string }[]
  errors: string[]
  /** Pieces the set doesn't have yet, sent when the creator adds them. */
  waiting?: string[]
}

async function errorText(res: Response): Promise<string> {
  try {
    const body = await res.json()
    return typeof body.detail === 'string' ? body.detail : `HTTP ${res.status}`
  } catch {
    return `HTTP ${res.status}`
  }
}

export async function getFollows(t: FollowTitle): Promise<FollowRow[]> {
  const q = new URLSearchParams({ server_id: t.server_id, library_id: t.library_id, media_type: t.media_type })
  if (t.tmdb_id) q.set('tmdb_id', String(t.tmdb_id))
  if (t.tvdb_id) q.set('tvdb_id', String(t.tvdb_id))
  const res = await fetch(`${getApiBase()}/api/mediux-follow/item?${q}`)
  if (!res.ok) throw new Error(await errorText(res))
  return (await res.json()).pieces || []
}

export async function importAndFollow(t: FollowTitle, setId: string, pieces: (FollowPiece | 'title_card')[],
  withOverlays = false, overlayPreset?: { template_id: string; preset_id: string } | null,
  waitMissing = false): Promise<ImportResult> {
  const res = await fetch(`${getApiBase()}/api/mediux-follow/import`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ...t, set_id: setId, pieces, with_overlays: withOverlays, wait_missing: waitMissing,
      ...(withOverlays && overlayPreset ? { overlay_template_id: overlayPreset.template_id, overlay_preset_id: overlayPreset.preset_id } : {}),
    }),
  })
  if (!res.ok) throw new Error(await errorText(res))
  return res.json()
}

export async function stopFollowing(t: FollowTitle, piece: FollowPiece | 'title_card', seasonIndex: number | null): Promise<number> {
  const res = await fetch(`${getApiBase()}/api/mediux-follow/drop`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...t, piece, season_index: seasonIndex }),
  })
  if (!res.ok) throw new Error(await errorText(res))
  return (await res.json()).dropped || 0
}

/** Follow one stopped piece again (v1.9.120): sends that piece (one season
 *  poster, for a season) from the set it followed before. */
export async function refollow(t: FollowTitle, piece: FollowPiece, seasonIndex: number): Promise<void> {
  const res = await fetch(`${getApiBase()}/api/mediux-follow/refollow`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...t, piece, season_index: seasonIndex }),
  })
  if (!res.ok) throw new Error(await errorText(res))
}

/** "Sent poster, logo. Skipped square art (Square art is Plex only)." */
export function importSummary(r: ImportResult): string {
  const parts: string[] = []
  if (r.sent.length) parts.push(`Sent ${r.sent.join(', ').replace(/_/g, ' ')}.`)
  if (r.skipped.length) parts.push(`Skipped ${r.skipped.map(s => `${s.piece.replace(/_/g, ' ')} (${s.reason})`).join(', ')}.`)
  if (r.waiting?.length) parts.push(`Waiting for ${r.waiting.map(w => w === 'title_card' ? 'title cards' : w.replace(/_/g, ' ')).join(', ')}: sent when the creator adds ${r.waiting.length === 1 ? 'it' : 'them'}.`)
  if (r.errors.length) parts.push(`Problems: ${r.errors.join('; ')}`)
  return parts.join(' ') || 'Nothing was sent.'
}
