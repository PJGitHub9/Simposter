// MediUX boxsets (Simposter v2 Phase 3).
import { getApiBase } from '@/services/apiBase'
import type { FollowPiece } from '@/services/mediuxFollow'

export interface ImageRef { image_id: string; url: string; thumb: string }

export interface BoxsetSummary {
  id: string
  title: string
  creator: string
  description: string
  poster: ImageRef | null
  counts: { movie: number; tv: number }
}

export interface BoxsetItem {
  media_type: 'movie' | 'tv'
  tmdb_id: number
  title: string
  year?: number | null
  set_id: string
  pieces: Partial<Record<FollowPiece, ImageRef>>
  seasons: number
  title_cards?: number
  in_library: boolean
  status: 'following' | 'other' | 'gone' | 'dropped' | 'not_applied' | 'missing'
  text: string
}

export interface AppliedBoxset {
  id: string
  title: string
  creator: string
  pieces: (FollowPiece | 'title_card')[]
  with_overlays: boolean
  applied_at: string
  overlay_template_id?: string | null
  overlay_preset_id?: string | null
  /** v1.9.41: titles of the boxset added to the library later get it too. */
  follow_new?: boolean
}

export interface BoxsetCollection {
  tmdb_id: number
  title: string
  thumb: string
  servers: string[]
  names: string[]
  linked?: boolean  // linked by hand to a collection on your servers (v1.9.59)
  boxset?: boolean  // the boxset's own poster, not a collection set's (v1.9.87)
}

export interface CollectionChoice { server_id: string; rating_key: string; title: string; servers: string[] }

export interface CollectionPosterResult { sent: string[]; missing: string[]; errors: string[] }

export interface BoxsetDetail {
  boxset: BoxsetSummary
  applied: AppliedBoxset | null
  collections?: BoxsetCollection[]
  items: BoxsetItem[]
  summary: { in_library: number; following: number; missing: number; total: number }
  other_kind_count: number
}

export interface CollectionFind {
  kind: 'collection'
  collection: { tmdb_id: number; title: string }
  sets: { set_id: string; title: string; creator: string; popularity: number; boxset: { id: string; title: string } | null }[]
}

export type FindResult = { kind: 'boxset'; boxset: BoxsetSummary } | CollectionFind

export interface LibraryRef { server_id: string; library_id: string; media_type: 'movie' | 'tv' }

async function send<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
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

const q = (lib: LibraryRef) => new URLSearchParams({ ...lib }).toString()

export const findBoxsets = (link: string) =>
  send<FindResult>(`${getApiBase()}/api/mediux-boxsets/find?link=${encodeURIComponent(link)}`)

export const appliedBoxsets = (lib: LibraryRef) =>
  send<{ boxsets: AppliedBoxset[] }>(`${getApiBase()}/api/mediux-boxsets?${q(lib)}`)

export const getBoxset = (id: string, lib: LibraryRef, refresh = false) =>
  send<BoxsetDetail>(`${getApiBase()}/api/mediux-boxsets/${encodeURIComponent(id)}?${q(lib)}${refresh ? '&refresh=1' : ''}`)

export const applyBoxset = (id: string, lib: LibraryRef, pieces: (FollowPiece | 'title_card')[], withOverlays: boolean,
  overlayPreset?: { template_id: string; preset_id: string } | null, collectionPosters = false, followBoxset = false) =>
  send<{ started: boolean; total: number }>(`${getApiBase()}/api/mediux-boxsets/${encodeURIComponent(id)}/apply`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ...lib, pieces, with_overlays: withOverlays,
      ...(withOverlays && overlayPreset ? { overlay_template_id: overlayPreset.template_id, overlay_preset_id: overlayPreset.preset_id } : {}),
      ...(collectionPosters ? { collection_posters: true } : {}),
      ...(followBoxset ? { follow_boxset: true } : {}),
    }),
  })

/** Follow boxset on or off for an applied boxset (v1.9.41). */
export const setBoxsetFollow = (id: string, lib: LibraryRef, enabled: boolean) =>
  send<{ follow_new: boolean }>(`${getApiBase()}/api/mediux-boxsets/${encodeURIComponent(id)}/follow`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...lib, enabled }),
  })

export const sendCollectionPosters = (id: string, lib: LibraryRef) =>
  send<CollectionPosterResult>(`${getApiBase()}/api/mediux-boxsets/${encodeURIComponent(id)}/collection-posters`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(lib),
  })

/** The library group's collections, for linking a boxset collection by hand (v1.9.59). */
export const getCollectionChoices = (lib: LibraryRef) =>
  send<{ collections: CollectionChoice[] }>(`${getApiBase()}/api/mediux-boxset-collections?${q(lib)}`)

/** Link a boxset's collection to one of yours; no target removes the link. */
export const linkCollection = (lib: LibraryRef, tmdbCollectionId: number, target: CollectionChoice | null) =>
  send<{ ok: boolean }>(`${getApiBase()}/api/mediux-boxset-collections/link`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...lib, tmdb_collection_id: tmdbCollectionId,
      target_server_id: target?.server_id ?? null, target_rating_key: target?.rating_key ?? null }),
  })

export const stopBoxset = (id: string, lib: LibraryRef) =>
  send<{ dropped: number }>(`${getApiBase()}/api/mediux-boxsets/${encodeURIComponent(id)}/stop`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(lib),
  })

export const batchStatus = () =>
  send<{ running: boolean; done: number; total: number; summary: { applied?: number; skipped?: number; error?: string; collections?: CollectionPosterResult } | null }>(
    `${getApiBase()}/api/mediux-follow/batch`)

export interface AvailableBoxset {
  id: string
  title: string
  creator: string
  poster: ImageRef | null
  counts: { movie: number; tv: number }
  in_library: number
  titles: string[]
  applied: boolean
}

export interface AvailableBoxsets {
  boxsets: AvailableBoxset[]
  scanned: number
  library_total: number
  last_scan: string | null
  auto_scan?: boolean
}

export const setAutoScan = (lib: LibraryRef, enabled: boolean) =>
  send<{ auto_scan: boolean }>(`${getApiBase()}/api/mediux-boxsets/auto-scan`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...lib, enabled }),
  })

export interface BoxsetScan {
  running: boolean
  done: number
  total: number
  skipped: number
  found: number
  media_type: string
  library_id: string
  server_id: string
  error: string
  finished_at: string | null
}

export const availableBoxsets = (lib: LibraryRef) =>
  send<AvailableBoxsets>(`${getApiBase()}/api/mediux-boxsets/available?${q(lib)}`)

export const scanStatus = () => send<BoxsetScan>(`${getApiBase()}/api/mediux-boxsets/scan`)

export const startScan = (lib: LibraryRef, force = false) =>
  send<{ started: boolean }>(`${getApiBase()}/api/mediux-boxsets/scan`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...lib, force }),
  })
