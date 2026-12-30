// Poster modes (backend/poster_mode.py): per library group and title, who makes
// the poster. full = Simposter; overlay_only = overlays on a clean copy;
// leave_alone = Simposter doesn't touch it. mediux / mediux_overlay = MediUX
// first: each piece from the best-ranked MediUX creator, else the template.
import { ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

export type PosterMode = 'full' | 'overlay_only' | 'leave_alone' | 'mediux' | 'mediux_overlay'

// Poster plan wording (v1.9.37; plain names v2.1.19): where the poster comes
// from, plus overlays. The stored mode names (full, overlay_only, ...) are unchanged.
export const MODE_LABELS: Record<PosterMode, string> = {
  full: 'Simposter design',
  overlay_only: "Server's poster + overlays",
  leave_alone: "Don't touch",
  mediux: 'MediUX, no overlays',
  mediux_overlay: 'MediUX + overlays',
}

/** What each mode does, for tooltips on the mode pickers. */
export const MODE_HELP: Record<PosterMode, string> = {
  full: "Simposter makes the poster with the library's design, and its overlays.",
  overlay_only: "Keeps the poster that's on the server (another app's, or one you uploaded) and draws overlays on it: the design picked for the title, else this library's MediUX overlay design, else its design. Drawn as soon as the plan applies.",
  leave_alone: "Keeps the server's poster. Automatic sends skip it; a poster you send from the editor still replaces it.",
  mediux: "Each piece from your highest-ranked MediUX creator who has it, moving up when a better one posts. A piece none of them has gets the library's choice for that case (usually your design).",
  mediux_overlay: 'Like MediUX, no overlays, with your overlay design drawn on top.',
}

export const MEDIUX_MODES: PosterMode[] = ['mediux', 'mediux_overlay']

/** The preset an Overlay only title's overlays come from when Simposter redraws
 *  them on its own (GET /api/overlay-only/preset). */
export interface OverlayOnlyPreset {
  template_id: string
  preset_id: string
  preset_name: string
  source: 'last_drawn' | 'rule' | 'last_sent' | 'library' | 'auto_generate'
}

export const OVERLAY_ONLY_SOURCE: Record<OverlayOnlyPreset['source'], string> = {
  last_drawn: 'the design last drawn on it',
  rule: "its tag rule's design",
  last_sent: 'the design it was last sent with',
  library: "this library's MediUX overlay design",
  auto_generate: "this library's design",
}

export async function getOverlayOnlyPreset(q: {
  server_id: string; rating_key: string; library_id: string; media_type: 'movie' | 'tv'; tmdb_id?: number | string | null
}): Promise<OverlayOnlyPreset | null> {
  const p = new URLSearchParams({ server_id: q.server_id, rating_key: q.rating_key, library_id: q.library_id, media_type: q.media_type })
  if (q.tmdb_id) p.set('tmdb_id', String(q.tmdb_id))
  const res = await fetch(`${getApiBase()}/api/overlay-only/preset?${p}`)
  if (!res.ok) return null
  return (await res.json()).preset ?? null
}

export function modeLabel(mode?: string | null): string {
  return MODE_LABELS[(mode || 'full') as PosterMode] || MODE_LABELS.full
}

/** Which small icon a card shows: none for Full. */
export function modeIcon(mode?: string | null): 'overlay' | 'lock' | 'mediux' | null {
  if (mode === 'overlay_only') return 'overlay'
  if (mode === 'leave_alone') return 'lock'
  if (mode === 'mediux' || mode === 'mediux_overlay') return 'mediux'
  return null
}

export function modeReasonText(reason?: string | null): string {
  if (!reason) return ''
  return reason === 'manual' ? 'set by hand' : reason
}

export function modeTooltip(mode?: string | null, reason?: string | null): string {
  const r = modeReasonText(reason)
  if (!r) return modeLabel(mode)
  const from = r === 'set by hand' ? 'Set by hand' : r === 'library default' ? 'Library default' : `Tag rule (${r})`
  return `${from}: ${modeLabel(mode)}`
}

/** Same id the backend's group_id_for() builds: the group's own id, else a pseudo id. */
export function groupIdFor(
  group: { id?: string } | null | undefined,
  serverId: string,
  libraryId: string,
  mediaType: 'movie' | 'tv',
): string {
  if (group?.id) return String(group.id)
  const server = serverId || 'plex-1'
  if (server === 'plex-1') return `group-${mediaType}-${libraryId}`
  return `lib:${server}:${libraryId}`
}

// v2.2.0: a MediUX import's "Poster overlays" box starts on the library's
// choice: ticked when the library default draws overlays.
export function libraryWantsOverlays(
  groups: { members?: { serverId: string; libraryId: string }[]; posterModeDefault?: string | null }[] | null | undefined,
  serverId: string,
  libraryId: string | number | null | undefined,
): boolean {
  if (libraryId == null || libraryId === '') return false
  const g = (groups || []).find(x => (x.members || []).some(m => m.serverId === (serverId || 'plex-1') && String(m.libraryId) === String(libraryId)))
  return g?.posterModeDefault === 'overlay_only' || g?.posterModeDefault === 'mediux_overlay'
}

export type ModeItem = { tmdb_id?: number | string | null; tvdb_id?: number | string | null }

/** mode null = clear the manual setting (follow the rules). Returns titles updated. */
export async function setPosterModes(
  groupId: string,
  mediaType: 'movie' | 'tv',
  items: ModeItem[],
  mode: PosterMode | null,
  waitForApply = false,
  sendNow = false,
  // The overlay design and If missing picked with the plan (usePlanDraft.picksOf), and resend.
  picks: Record<string, unknown> = {},
): Promise<number> {
  const res = await fetch(`${getApiBase()}/api/poster-modes/set`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      group_id: groupId,
      media_type: mediaType,
      items: items.map(i => ({ tmdb_id: i.tmdb_id ?? undefined, tvdb_id: i.tvdb_id ?? undefined })),
      mode,
      wait_for_apply: waitForApply,
      send_now: sendNow,
      ...picks,
    }),
  })
  if (!res.ok) throw new Error(await res.text())
  const data = await res.json()
  return Number(data.updated || 0)
}

export async function reevaluatePosterModes(
  groupId: string,
): Promise<{ matched: number; changed: number; per_rule: (number | null)[] } | null> {
  try {
    const res = await fetch(`${getApiBase()}/api/poster-modes/reevaluate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ group_id: groupId }),
    })
    if (!res.ok) return null
    return await res.json()
  } catch {
    return null
  }
}

/** Current match count of each saved rule of a group (read-only, no Radarr/Sonarr call). */
export async function fetchRuleCounts(groupId: string): Promise<(number | null)[] | null> {
  try {
    const res = await fetch(`${getApiBase()}/api/poster-modes/rule-counts?group_id=${encodeURIComponent(groupId)}`)
    if (!res.ok) return null
    return (await res.json()).per_rule ?? null
  } catch {
    return null
  }
}

// Match counts per group id, shown next to each rule in Settings: loaded when
// the rules are shown, and replaced by the re-evaluation after a Save.
// null = unknown (a tag rule while Radarr/Sonarr couldn't be read).
export const ruleMatchCounts = ref<Record<string, (number | null)[]>>({})

// 'lost' = Full titles whose rule stopped matching (poster_mode_warning set).
// 'following' = posters that follow a MediUX set (imported and followed, v1.9.42).
export const MODE_FILTER_OPTIONS: { value: '' | PosterMode | 'lost' | 'following'; label: string }[] = [
  { value: '', label: 'All poster plans' },
  { value: 'full', label: MODE_LABELS.full },
  { value: 'mediux', label: MODE_LABELS.mediux },
  { value: 'mediux_overlay', label: MODE_LABELS.mediux_overlay },
  { value: 'leave_alone', label: MODE_LABELS.leave_alone },
  { value: 'following', label: 'MediUX set you picked' },
  { value: 'overlay_only', label: MODE_LABELS.overlay_only },
  { value: 'lost', label: 'Lost its rule' },
]

/** Poster mode filter used by the Movies / TV Shows grids. */
export function matchesModeFilter(
  item: { poster_mode?: string | null; poster_mode_warning?: string | null; poster_following?: unknown },
  filter: string,
): boolean {
  if (!filter) return true
  if (filter === 'lost') return !!item.poster_mode_warning
  // A followed set's poster is the set's, whatever mode is stored under it.
  if (filter === 'following') return !!item.poster_following
  if (item.poster_following) return false
  return (item.poster_mode || 'full') === filter
}

/** Dismiss the "lost its rule" heads-up on these titles. Returns how many were cleared. */
export async function dismissModeWarning(
  groupId: string,
  mediaType: 'movie' | 'tv',
  items: ModeItem[],
): Promise<number> {
  const res = await fetch(`${getApiBase()}/api/poster-modes/dismiss-warning`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      group_id: groupId,
      media_type: mediaType,
      items: items.map(i => ({ tmdb_id: i.tmdb_id ?? undefined, tvdb_id: i.tvdb_id ?? undefined })),
    }),
  })
  if (!res.ok) throw new Error(await res.text())
  return Number((await res.json()).cleared || 0)
}
