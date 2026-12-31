// Shapes of GET /api/home and the words Home uses for them.
export type HomeLibrary = {
  name: string
  media_type: 'movie' | 'tv'
  server_id: string
  library_id: string
  titles: number
  posters?: string[]
}
/** A title added to a library lately. */
export type NewTitle = {
  rating_key: string; library_id: string; server_id: string; library: string; media_type: 'movie' | 'tv'
  title: string; year: number | null; poster: string; backdrop: string | null
}
export type RecentSend = {
  id: number
  rating_key: string | null
  library_id: string | null
  title: string | null
  year: number | null
  media_type: 'movie' | 'tv'
  kind: string
  reason: string
  servers: string[]
  time: string
  thumb: { url: string; wide: boolean } | null
  backdrop?: string | null
}
/** One title card on the shelf; `more`: how many others that send had. */
export type RecentCard = {
  id: string; title: string | null; code: string; url: string; more: number
  rating_key: string | null; library_id: string | null; media_type: 'tv'; time: string
}
export type HomeEvent = {
  title: string | null
  names?: (string | null)[]
  kind: string
  reason: string
  titles: number
  cards: number
  servers: string[]
  time: string
  thumbs?: string[]
  wide?: boolean
  rating_key?: string | null
  library_id?: string | null
  media_type?: 'movie' | 'tv'
}
export type HomeData = {
  recent: RecentSend[]
  cards?: RecentCard[]
  added?: NewTitle[]
  stats: {
    libraries: HomeLibrary[]
    with_overlays: number | null
    failed_waiting: number | null
    database_bytes: number
    cache_bytes: number | null
    storage_bytes?: number | null
  }
  needs_you: {
    should_have_overlays: (Omit<HomeLibrary, 'titles'> & { count: number; drawing?: number })[]
    failed_sends: number
    changed_on_server: number
    missing_season_posters: number
  }
  events: { lines: HomeEvent[]; more: number; totals?: { posters: number; cards: number; failed: number } } | null
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`

const REASONS: Record<string, string> = {
  manual: 'You', batch: 'Batch Edit', webhook: 'Webhook', auto: 'Automatic', auto_generate: 'Automatic',
  scheduled: 'Scheduled', poster_import: 'Poster import', overlay_refresh: 'Overlay check',
  mediux_first: 'MediUX', mediux_follow: 'MediUX follow',
}
export const reasonLabel = (r: string) => REASONS[r] || 'You'

export function eventText(e: HomeEvent, names: string[]): string {
  const to = names.join(', ')
  switch (e.kind) {
    case 'title_cards_sent': return `${plural(e.cards || 1, 'title card')} sent to ${to}`
    case 'sent': return `Sent to ${to}`
    case 'resent': return `Sent again to ${to}`
    case 'overlay_refresh': return `Overlays refreshed on ${to}`
    case 'overlay_removed': return `Overlays removed on ${to}`
    case 'overlay_only_sent': return e.reason === 'mediux_first' || e.reason === 'mediux_follow' ? `MediUX poster with overlays sent to ${to}` : `Overlays applied on ${to}`
    case 'saved_local': return 'Saved to disk'
    default: return `Send failed on ${to}`
  }
}

export function formatBytes(n: number): string {
  if (n >= 1024 ** 3) return `${(n / 1024 ** 3).toFixed(1)} GB`
  if (n >= 1024 ** 2) return `${Math.round(n / 1024 ** 2)} MB`
  return `${Math.max(n ? 1 : 0, Math.round(n / 1024))} KB`
}

// "Today 4:09 PM", "Yesterday 4:09 PM", "Dec 13, 10:11 PM", as History shows.
export function shortTime(iso: string, timeZone: string): string {
  const d = new Date(iso)
  if (isNaN(d.getTime())) return iso
  try {
    const day = (x: Date) => x.toLocaleDateString('en-CA', { timeZone })
    const time = d.toLocaleTimeString('en-US', { timeZone, hour: 'numeric', minute: '2-digit' })
    const now = Date.now()
    if (day(d) === day(new Date(now))) return `Today ${time}`
    if (day(d) === day(new Date(now - 86400000))) return `Yesterday ${time}`
    if (day(d) === day(new Date(now + 86400000))) return `Tomorrow ${time}`
    return `${d.toLocaleDateString('en-US', { timeZone, month: 'short', day: 'numeric' })}, ${time}`
  } catch {
    return d.toLocaleString()
  }
}

/** "Today", "Yesterday" or "Dec 13": the day a line is listed under. */
export function dayOf(iso: string, timeZone: string): string {
  const t = shortTime(iso, timeZone)
  return t.includes(',') ? t.split(',')[0]! : t.split(' ')[0]!
}
export const clock = (iso: string, timeZone: string) => shortTime(iso, timeZone).split(' ').slice(-2).join(' ')

// When the last visit was, kept in the browser. A reload within half an hour is
// the same visit, so the list doesn't empty itself.
const VISIT_KEY = 'simposter-home-visit'
export function takeVisit(now = Date.now()): { since: string; first: boolean } {
  let prev: { since?: number; seen?: number } = {}
  try { prev = JSON.parse(localStorage.getItem(VISIT_KEY) || '{}') || {} } catch { /* start over */ }
  const since = prev.seen && now - prev.seen < 30 * 60 * 1000 ? prev.since : prev.seen
  try { localStorage.setItem(VISIT_KEY, JSON.stringify({ since, seen: now })) } catch { /* private mode */ }
  return { since: new Date(since || now - 7 * 86400000).toISOString(), first: !since }
}
