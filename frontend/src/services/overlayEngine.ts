// Client-side mirror of backend/overlay_engine.py, used by the Overlay Manager
// preview. Keep the selection rules in step with the backend so the preview
// shows the same elements a real render would.

export interface OverlayCondition {
  field: string
  op: string
  value?: string | number | string[]
  /** Country for content_rating / streaming (two letters, US by default). */
  region?: string
}

// Fields whose value depends on a country (see backend/overlay_engine.py):
// the context holds one list per country as "<field>@<REGION>".
export const REGIONAL_FIELDS = ['content_rating', 'streaming']
export const conditionRegion = (cond: { region?: string }): string =>
  (String(cond.region || '').replace(/[^A-Za-z]/g, '').toUpperCase().slice(0, 2)) || 'US'
export const regionalKey = (field: string, region: string): string => `${field}@${(region || 'US').toUpperCase()}`

export interface OverlayRuleFields {
  name?: string
  group?: string
  weight?: number
  suppress?: string[]
  conditions?: OverlayCondition[]
  show_if_label?: string
  hide_if_label?: string
  placement?: string
  horizontal_align?: string
  vertical_align?: string
  horizontal_offset?: number | string
  vertical_offset?: number | string
  back_color?: string
  back_width?: number
  back_height?: number
  back_radius?: number
  back_padding?: number
  back_align?: string
  back_line_color?: string
  back_line_width?: number
  url?: string
  stroke_width?: number
  stroke_color?: string
  box_only?: boolean
  type?: string
  font_style?: string
  countdown_to?: string | null
  addon_position?: string
  addon_offset?: number
  addon_align?: string
  addon_scale?: number
  /** 'seerr_avatar': the image is the first Seerr requester's avatar.
   * 'network_logo' / 'streaming_logo' / 'streaming_network_logos': the title's
   * network and/or streaming service logo from simposter-assets. */
  image_source?: string
  streaming_region?: string
  logo_width?: number
  logo_height?: number
  logo_gap?: number
  logo_shadow?: boolean
  /** 'even': every logo gets the same area whatever its shape (v2.1.11). */
  logo_fit?: string
  /** Seerr avatar cut to a circle (default true). */
  avatar_round?: boolean
  blur_amount?: number
  queue?: string
  queue_positions?: Array<Record<string, unknown>>
  /** v2.1.2: a stack (see StackSettings) instead of fixed queue positions. */
  queue_stack?: StackSettings
}

/** v2.1.2: a stack's settings, the same on every layer in it. The first layer
 * sits at the corner (align + offsets in Kometa's 1000x1500 space); the others
 * follow in `direction` with `gap` (Kometa px) between them; `max` caps how many show. */
export interface StackSettings {
  horizontal_align?: string
  vertical_align?: string
  horizontal_offset?: number | string
  vertical_offset?: number | string
  direction?: 'down' | 'up' | 'right' | 'left'
  gap?: number
  max?: number
}

export type OverlayContext = Record<string, unknown> & {
  labels?: string[]
  file_paths?: string[]
  lists?: string[]
}

/** Condition fields that test list membership (value = a list key, see normalizeListUrl). */
export const LIST_FIELDS = ['list', 'lists', 'mdblist_list']

const LIST_URL_PREFIX = 'https://mdblist.com/lists/'
const WETRAKR_STATUSES = ['planning', 'watching', 'watched', 'hold', 'dropped']
const SIMKL_STATUSES = ['plantowatch', 'watching', 'completed', 'hold', 'dropped']

/** Canonical list key, the same rules as backend list_sources.normalize_list_key:
 *  MDBList and WeTrakr/SIMKL list links, wetrakr:/simkl: tracking lists and
 *  floppy:list:N. A pasted Floppy link needs the server address, so the editor
 *  resolves it through /api/list-sources/resolve and stores the key. */
export const normalizeListUrl = (url: unknown): string | null => {
  const raw = String(url ?? '').trim()
  if (!raw) return null
  const lower = raw.toLowerCase()
  if (lower.startsWith('wetrakr:')) {
    let st = lower.slice(8).trim()
    if (st === 'paused') st = 'hold'
    if (WETRAKR_STATUSES.includes(st)) return `wetrakr:${st}`
    return /^list:\d+$/.test(st) ? `https://wetrakr.com/lists/${st.slice(5)}` : null
  }
  if (lower.startsWith('simkl:')) {
    let st = lower.slice(6).trim().replace(/\s+/g, '')
    if (st === 'watchlist' || st === 'plan_to_watch') st = 'plantowatch'
    if (SIMKL_STATUSES.includes(st)) return `simkl:${st}`
    return /^list:\d+$/.test(st) ? `https://simkl.com/lists/${st.slice(5)}` : null
  }
  if (lower.startsWith('floppy:list:')) return /^\d+$/.test(raw.slice(12)) ? `floppy:list:${raw.slice(12)}` : null
  const wt = /^(?:https?:\/\/)?(?:www\.|api\.)?wetrakr\.com\/(?:[^?#]*\/)?lists?\/(\d+)/i.exec(raw)
  if (wt) return `https://wetrakr.com/lists/${wt[1]}`
  const sk = /^(?:https?:\/\/)?(?:www\.)?simkl\.com\/(?:[^?#]*\/)?lists?\/(\d+)/i.exec(raw)
  if (sk) return `https://simkl.com/lists/${sk[1]}`
  let u = raw.split('?')[0]!.replace(/\/+$/, '')
  if (u.startsWith('http://')) u = 'https://' + u.slice('http://'.length)
  if (u.startsWith('https://www.mdblist.com/')) u = 'https://mdblist.com/' + u.slice('https://www.mdblist.com/'.length)
  if (!u.startsWith('http')) u = LIST_URL_PREFIX + u.replace(/^\/+/, '')
  if (!u.startsWith(LIST_URL_PREFIX) || u.length <= LIST_URL_PREFIX.length) return null
  return u
}

/** Which service a list key belongs to. */
export const listProvider = (key: string): 'mdblist' | 'wetrakr' | 'simkl' | 'floppy' | null => {
  if (key.startsWith(LIST_URL_PREFIX)) return 'mdblist'
  if (key.startsWith('wetrakr:') || key.startsWith('https://wetrakr.com/')) return 'wetrakr'
  if (key.startsWith('simkl:') || key.startsWith('https://simkl.com/')) return 'simkl'
  if (key.startsWith('floppy:')) return 'floppy'
  return null
}

/** Every list key the elements' conditions refer to. */
export const referencedLists = (elements: OverlayRuleFields[]): string[] => {
  const out: string[] = []
  for (const el of elements) {
    for (const c of el.conditions || []) {
      if (!LIST_FIELDS.includes(String(c.field || '').toLowerCase())) continue
      for (const v of Array.isArray(c.value) ? c.value : [c.value]) {
        const n = normalizeListUrl(v)
        if (n && !out.includes(n)) out.push(n)
      }
    }
  }
  return out
}

export const KOMETA_W = 1000
export const KOMETA_H = 1500

export const CONDITION_FIELDS: Array<{ value: string; label: string }> = [
  { value: 'resolution', label: 'Resolution (4k / 1080p / 720p / sd)' },
  { value: 'video_codec', label: 'Video codec' },
  { value: 'audio_codec', label: 'Audio codec' },
  { value: 'audio_channels', label: 'Audio channels' },
  { value: 'audio_language', label: 'Audio language' },
  { value: 'edition', label: 'Edition' },
  { value: 'filepath', label: 'File path' },
  { value: 'label', label: 'Label' },
  { value: 'studio', label: 'Studio' },
  { value: 'streaming_platform', label: 'Streaming platform' },
  { value: 'audience_rating', label: 'Audience rating (0-10)' },
  { value: 'critic_rating', label: 'Critic rating (0-10)' },
  { value: 'mdb_rating', label: 'MDBList score (0-100)' },
  { value: 'mdb_imdb_rating', label: 'IMDb rating' },
  { value: 'mdb_tomatoes_rating', label: 'Rotten Tomatoes (0-100)' },
  { value: 'mdb_metacritic_rating', label: 'Metacritic (0-100)' },
  { value: 'mdb_tmdb_rating', label: 'TMDb rating' },
  { value: 'mdb_trakt_rating', label: 'Trakt rating' },
  { value: 'mdb_letterboxd_rating', label: 'Letterboxd rating' },
  { value: 'list', label: 'On MDBList list (URL)' },
]

export const CONDITION_OPS: Array<{ value: string; label: string; noValue?: boolean }> = [
  { value: 'eq', label: 'is' },
  { value: 'ne', label: 'is not' },
  { value: 'in', label: 'is one of' },
  { value: 'not_in', label: 'is none of' },
  { value: 'contains', label: 'contains' },
  { value: 'not_contains', label: 'does not contain' },
  { value: 'regex', label: 'matches regex' },
  { value: 'not_regex', label: 'does not match regex' },
  { value: 'gt', label: '>' },
  { value: 'gte', label: '>=' },
  { value: 'lt', label: '<' },
  { value: 'lte', label: '<=' },
  { value: 'exists', label: 'has a value', noValue: true },
  { value: 'not_exists', label: 'has no value', noValue: true },
]

const RESOLUTION_ALIASES: Record<string, string> = {
  '4k': '4k', '2160': '4k', '2160p': '4k', uhd: '4k',
  '1080': '1080p', '1080p': '1080p', '1080i': '1080p', fhd: '1080p',
  '720': '720p', '720p': '720p', hd: '720p',
  '576': 'sd', '576p': 'sd', '480': 'sd', '480p': 'sd', sd: 'sd',
}

export const normalizeResolution = (value: unknown): string | null => {
  if (value === null || value === undefined) return null
  const key = String(value).trim().toLowerCase()
  return RESOLUTION_ALIASES[key] ?? (key || null)
}

// --- Dates (a port of overlay_engine.py's date helpers; keep them identical) ---

const pad2 = (n: number) => String(n).padStart(2, '0')

/** Today as YYYY-MM-DD in this browser's time zone. */
export const localToday = (): string => {
  const d = new Date()
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

/** A YYYY-MM-DD date (anything after the first 10 characters is ignored), as UTC midnight. */
export const parseDate = (value: unknown): Date | null => {
  const m = String(value ?? '').trim().slice(0, 10).match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (!m) return null
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])]
  const date = new Date(Date.UTC(y, mo - 1, d))
  return date.getUTCMonth() === mo - 1 && date.getUTCDate() === d ? date : null
}

const LEAVING_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const LEAVING_DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

/** Maintainerr leaving values for a removal date (both as parseDate() UTC midnights).
 *  Keep identical to backend/maintainerr_data.py format_leaving(). */
export const formatLeaving = (removal: Date, today: Date): Record<string, string | number> => {
  const days = Math.max(0, Math.round((removal.getTime() - today.getTime()) / 86400000))
  const short = `${LEAVING_MONTHS[removal.getUTCMonth()]} ${removal.getUTCDate()}`
  const weekday = LEAVING_DAYS[removal.getUTCDay()] as string
  const leaving = days === 0 ? 'today' : days === 1 ? 'tomorrow' : days <= 6 ? weekday : short
  const iso = `${removal.getUTCFullYear()}-${pad2(removal.getUTCMonth() + 1)}-${pad2(removal.getUTCDate())}`
  return { removal_date: iso, days_until_removal: days, leaving, leaving_date: short, leaving_day: weekday, leaving_days: String(days) }
}

/** A yearly date, MM-DD (e.g. 12-25), as [month, day]. */
const monthDay = (value: unknown): [number, number] | null => {
  const m = String(value ?? '').match(/^\s*(\d{1,2})-(\d{1,2})\s*$/)
  if (!m) return null
  const month = Number(m[1]); const day = Number(m[2])
  return month >= 1 && month <= 12 && day >= 1 && day <= 31 ? [month, day] : null
}

const rangeBounds = (target: unknown): [string, string] | null => {
  const parts = (Array.isArray(target) ? target.map(t => String(t).trim()) : String(target ?? '').split(/\.\.|~/).map(p => p.trim()))
    .filter(Boolean)
  return parts.length === 2 ? [parts[0] as string, parts[1] as string] : null
}

const mdLess = (a: [number, number], b: [number, number]) => a[0] < b[0] || (a[0] === b[0] && a[1] < b[1])

/** Is the date `value` within `target` (ends included)? MM-DD ends = a yearly range
 *  that may wrap past New Year; YYYY-MM-DD ends = a fixed range. null if unreadable. */
export const dateInRange = (value: unknown, target: unknown): boolean | null => {
  const when = parseDate(value)
  const bounds = rangeBounds(target)
  if (!when || !bounds) return null
  const smd = monthDay(bounds[0]); const emd = monthDay(bounds[1])
  if (smd && emd) {
    const md: [number, number] = [when.getUTCMonth() + 1, when.getUTCDate()]
    if (!mdLess(emd, smd)) return !mdLess(md, smd) && !mdLess(emd, md)
    return !mdLess(md, smd) || !mdLess(emd, md)
  }
  let start = parseDate(bounds[0]); let end = parseDate(bounds[1])
  if (!start || !end) return null
  if (start > end) [start, end] = [end, start]
  return when >= start && when <= end
}

/** "1h 35m" from minutes (backend item_facts.runtime_text). */
export const runtimeText = (minutes: unknown): string | null => {
  const m = Math.round(Number(minutes))
  if (!Number.isFinite(m) || m <= 0) return null
  const h = Math.floor(m / 60), rest = m % 60
  if (!h) return `${rest}m`
  return rest ? `${h}h ${rest}m` : `${h}h`
}

const ASPECT_NAMES: Array<[number, string]> = [[1.33, '4:3'], [1.37, '1.37:1'], [1.43, '1.43:1'], [1.66, '1.66:1'],
  [1.78, '16:9'], [1.85, '1.85:1'], [1.9, '1.90:1'], [2.0, '2:1'], [2.2, '2.20:1'], [2.39, '2.39:1'], [2.76, '2.76:1']]

/** "2.39:1" from 2.35 (backend item_facts.aspect_text). */
export const aspectText = (ratio: unknown): string | null => {
  const r = Number(ratio)
  if (!Number.isFinite(r) || r <= 0) return null
  if (r >= 2.3 && r <= 2.45) return '2.39:1'
  let best = ASPECT_NAMES[0] as [number, string]
  for (const p of ASPECT_NAMES) if (Math.abs(p[0] - r) < Math.abs(best[0] - r)) best = p
  return Math.abs(best[0] - r) <= 0.03 ? best[1] : `${r.toFixed(2)}:1`
}

const POST_CREDITS_TEXT: Record<string, string> = { during: 'During credits', after: 'After credits', both: 'Mid and post credits' }

/** Values worked out from the item facts, like backend item_facts.fill(). */
const deriveItemFacts = (ctx: OverlayContext) => {
  const empty = (v: unknown) => v === null || v === undefined || v === ''
  const score = (v: unknown) => (empty(v) || !Number.isFinite(Number(v)) ? null : Number(v))
  const critic = score(ctx.rt_critic), audience = score(ctx.rt_audience)
  if (empty(ctx.rt_critic_state) && critic !== null) ctx.rt_critic_state = critic >= 60 ? 'fresh' : 'rotten'
  if (empty(ctx.rt_audience_state) && audience !== null) ctx.rt_audience_state = audience >= 60 ? 'upright' : 'spilled'
  if (empty(ctx.runtime_text) && !empty(ctx.runtime)) ctx.runtime_text = runtimeText(ctx.runtime)
  if (empty(ctx.aspect_ratio_text) && !empty(ctx.aspect_ratio)) ctx.aspect_ratio_text = aspectText(ctx.aspect_ratio)
  if (typeof ctx.subtitle_language === 'string') {
    ctx.subtitle_language = (ctx.subtitle_language as string).split(',').map(s => s.trim().toLowerCase()).filter(Boolean)
  }
  const subs = Array.isArray(ctx.subtitle_language) ? (ctx.subtitle_language as unknown[]).map(String) : []
  if (subs.length && empty(ctx.subtitles)) {
    ctx.subtitles = subs.slice(0, 3).map(s => s.toUpperCase()).join(' · ') + (subs.length > 3 ? ` +${subs.length - 3}` : '')
    ctx.subtitle_count = subs.length
  }
  if (empty(ctx.post_credits_text) && POST_CREDITS_TEXT[String(ctx.post_credits || '')]) {
    ctx.post_credits_text = POST_CREDITS_TEXT[String(ctx.post_credits)]
  }
}

export const buildContext = (meta: Record<string, unknown>): OverlayContext => {
  const ctx: OverlayContext = { ...meta }
  ctx.resolution = normalizeResolution(ctx.video_resolution)
  // v2.1.1-beta.15: the audio language as text ("EN"); same as build_context().
  if (ctx.audio_language && !ctx.audio_language_text) {
    const raw = String(ctx.audio_language).trim().toLowerCase().replace('_', '-').split('-')[0] || ''
    const three: Record<string, string> = { eng: 'en', spa: 'es', fre: 'fr', fra: 'fr', ger: 'de', deu: 'de', ita: 'it', jpn: 'ja', kor: 'ko', chi: 'zh', zho: 'zh', por: 'pt' }
    ctx.audio_language_text = (raw.length === 3 ? (three[raw] || raw) : raw).toUpperCase()
  }
  // "Poster" rule (same as backend build_context): series, season or movie poster.
  if (ctx.poster_level == null || ctx.poster_level === '') {
    const isShow = ['tv', 'show', 'tv-show', 'season'].includes(String(ctx.media_type || '').toLowerCase())
    ctx.poster_level = ctx.season_number != null && ctx.season_number !== '' ? 'season' : isShow ? 'series' : 'movie'
  }
  // Today's date for seasonal rules; the preview can set its own to test a season.
  if (!parseDate(ctx.today)) ctx.today = localToday()
  // Maintainerr: the leaving values follow the removal date and "today", so
  // "Pretend today is" and the example date work like a real render.
  const removal = parseDate(ctx.removal_date)
  if (removal) {
    const f = formatLeaving(removal, parseDate(ctx.today) as Date)
    for (const [k, v] of Object.entries(f)) if (k !== 'removal_date') ctx[k] = v
  }
  if (parseDate(ctx.release_date)) {
    ctx.days_since_release = Math.round(((parseDate(ctx.today) as Date).getTime() - (parseDate(ctx.release_date) as Date).getTime()) / 86400000)
  }
  if (ctx.year == null && ctx.movie_year != null && ctx.movie_year !== '') ctx.year = ctx.movie_year
  if (ctx.title == null && ctx.movie_title) ctx.title = ctx.movie_title
  deriveItemFacts(ctx)
  ctx.labels = ((meta.labels as unknown[]) || []).map(String)
  ctx.file_paths = ((meta.file_paths as unknown[]) || []).map(String)
  ctx.lists = ((meta.lists as unknown[]) || []).map(l => normalizeListUrl(l) || String(l))
  return ctx
}

const asNumber = (v: unknown): number | null => {
  if (v === null || v === undefined || v === '') return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

const fieldValues = (field: string, ctx: OverlayContext): unknown[] => {
  const f = (field || '').trim().toLowerCase()
  if (f === 'filepath' || f === 'file_path' || f === 'filename') return [...(ctx.file_paths || [])]
  if (f === 'label' || f === 'labels') return [...(ctx.labels || [])]
  if (LIST_FIELDS.includes(f)) return [...(ctx.lists || [])]
  const v = ctx[f]
  if (v === null || v === undefined || v === '') return []
  return Array.isArray(v) ? v : [v]
}

// Python's re and JS RegExp differ on a few things (named groups, inline flags
// like (?i)). Translate the common (?i) prefix; anything else invalid fails closed.
const toRegExp = (pattern: string): RegExp | null => {
  let flags = ''
  let p = pattern
  const m = p.match(/^\(\?([imsx]+)\)/)
  if (m && m[1]) {
    if (m[1].includes('i')) flags += 'i'
    if (m[1].includes('s')) flags += 's'
    if (m[1].includes('m')) flags += 'm'
    p = p.slice(m[0].length)
  }
  try { return new RegExp(p, flags) } catch { return null }
}

export const checkCondition = (cond: OverlayCondition, ctx: OverlayContext): boolean => {
  const op = String(cond.op || 'eq').trim().toLowerCase()
  const field = String(cond.field || '').trim().toLowerCase()
  let target: unknown = cond.value
  let values: unknown[]
  if (REGIONAL_FIELDS.includes(field)) {
    const raw = ctx[regionalKey(field, conditionRegion(cond))]
    values = Array.isArray(raw) ? raw : (raw === null || raw === undefined || raw === '' ? [] : [raw])
  } else {
    values = fieldValues(field, ctx)
  }
  // Unknown watched state never draws (backend check_condition, spoiler blur).
  if (field === 'watched_by' && (ctx.watched_by === undefined || ctx.watched_by === null)) return false
  if (field === 'watched_by' && ['eq', 'is', 'ne', 'not'].includes(op)) {
    // One person with a name per server: "EnglandPJ, PJ97" (v2.1.0-beta.11).
    const seen = new Set(values.map(v => String(v).trim().toLowerCase()))
    const names = (Array.isArray(target) ? target : [target]).flatMap(t => String(t ?? '').split(',')).map(n => n.trim().toLowerCase()).filter(Boolean)
    const hit = names.some(n => seen.has(n))
    return op === 'eq' || op === 'is' ? hit : !hit
  }
  if (field === 'resolution') {
    target = Array.isArray(target) ? target.map(normalizeResolution) : normalizeResolution(target)
  }
  if (LIST_FIELDS.includes(field)) {
    target = Array.isArray(target) ? target.map(t => normalizeListUrl(t) || t) : (normalizeListUrl(target) || target)
  }

  if (op === 'exists') return values.length > 0
  if (op === 'not_exists') return values.length === 0

  if (op === 'regex' || op === 'not_regex') {
    // A list of patterns matches when any of them does (Kometa filter lists).
    const res = (Array.isArray(target) ? target : [target]).map(t => toRegExp(String(t ?? '')))
    if (res.some(r => r === null)) return false
    const hit = values.some(v => res.some(r => (r as RegExp).test(String(v))))
    return op === 'regex' ? hit : !hit
  }

  if (op === 'between' || op === 'not_between') {
    const hits = values.map(v => dateInRange(v, target))
    if (!hits.some(h => h !== null)) return false
    const hit = hits.some(h => h === true)
    return op === 'between' ? hit : !hit
  }

  if (['gt', 'gte', 'lt', 'lte'].includes(op) && parseDate(target)) {
    // Dates: gt = after, lt = before.
    const when = values.map(parseDate).find((d): d is Date => d !== null)
    if (!when) return false
    const limit = (parseDate(target) as Date).getTime()
    const n = when.getTime()
    return op === 'gt' ? n > limit : op === 'gte' ? n >= limit : op === 'lt' ? n < limit : n <= limit
  }

  if (['gt', 'gte', 'lt', 'lte'].includes(op)) {
    const t = asNumber(target)
    const nums = values.map(asNumber).filter((n): n is number => n !== null)
    if (t === null || nums.length === 0) return false
    const n = nums[0] as number
    return op === 'gt' ? n > t : op === 'gte' ? n >= t : op === 'lt' ? n < t : n <= t
  }

  const lowered = values.map(v => String(v).trim().toLowerCase())
  if (op === 'in' || op === 'not_in') {
    const opts = Array.isArray(target) ? target : String(target ?? '').split(',')
    const wanted = new Set(opts.map(o => String(o).trim().toLowerCase()).filter(Boolean))
    const hit = lowered.some(v => wanted.has(v))
    return op === 'in' ? hit : !hit
  }
  const want = target === null || target === undefined ? '' : String(target).trim().toLowerCase()
  if (op === 'eq' || op === 'is') return lowered.includes(want)
  if (op === 'contains') return lowered.some(v => v.includes(want))
  if (op === 'ne' || op === 'not') return !lowered.includes(want)
  if (op === 'not_contains') return !lowered.some(v => v.includes(want))
  return false
}

const labelsPass = (el: OverlayRuleFields, ctx: OverlayContext): boolean => {
  const labels = (ctx.labels || []).map(l => l.toLowerCase())
  if (el.show_if_label && !labels.includes(el.show_if_label.toLowerCase())) return false
  if (el.hide_if_label && labels.includes(el.hide_if_label.toLowerCase())) return false
  return true
}

/** Indices of the elements that render for this item (same rules as the backend). */
export const selectElementIndices = (elements: OverlayRuleFields[], ctx: OverlayContext): Set<number> => {
  const passing: number[] = []
  elements.forEach((el, i) => {
    if (labelsPass(el, ctx) && (el.conditions || []).every(c => checkCondition(c, ctx))) passing.push(i)
  })
  const winners = new Map<string, { weight: number; idx: number }>()
  for (const i of passing) {
    const el = elements[i]
    if (!el || !el.group) continue
    const w = asNumber(el.weight) ?? 0
    const best = winners.get(el.group)
    if (!best || w > best.weight) winners.set(el.group, { weight: w, idx: i })
  }
  const kept = passing.filter(i => {
    const g = elements[i]?.group
    return !g || winners.get(g)?.idx === i
  })
  const suppressed = new Set<string>()
  for (const i of kept) for (const n of elements[i]?.suppress || []) suppressed.add(String(n))
  return new Set(kept.filter(i => !suppressed.has(String(elements[i]?.name || ''))))
}

/** Kometa blur(N): the strongest blur among the drawn layers (0 = none), in Kometa px. */
export const blurAmount = (elements: OverlayRuleFields[], visible: Set<number>): number => {
  let best = 0
  elements.forEach((el, i) => {
    if (el.type === 'blur' && visible.has(i)) best = Math.max(best, asNumber(el.blur_amount) ?? 0)
  })
  return best
}

/** A queue's drawn layers, highest weight first (then layer order). */
export const queueMembers = (elements: OverlayRuleFields[], visible: Set<number>): Map<string, number[]> => {
  const queues = new Map<string, Array<{ w: number; i: number }>>()
  elements.forEach((el, i) => {
    if (!visible.has(i) || !el.queue || !(el.queue_stack || Array.isArray(el.queue_positions))) return
    const list = queues.get(el.queue) || []
    list.push({ w: asNumber(el.weight) ?? 0, i })
    queues.set(el.queue, list)
  })
  const out = new Map<string, number[]>()
  for (const [name, members] of queues) out.set(name, members.sort((a, b) => b.w - a.w || a.i - b.i).map(m => m.i))
  return out
}

/** Kometa queues: drawn layers of each queue, highest weight first, take the
 * queue's positions in order. null = the queue ran out of positions. Same as
 * queue_placements() in backend/overlay_engine.py. Stacks (queue_stack) are
 * left out: their places need the layers' sizes (see stackLayout). */
export const queuePlacements = (
  elements: OverlayRuleFields[], visible: Set<number>
): Map<number, Record<string, unknown> | null> => {
  const out = new Map<number, Record<string, unknown> | null>()
  for (const members of queueMembers(elements, visible).values()) {
    if (elements[members[0]!]?.queue_stack) continue
    members.forEach((i, slot) => {
      const pos = elements[i]?.queue_positions?.[slot]
      out.set(i, pos && typeof pos === 'object' ? pos : null)
    })
  }
  return out
}

/** v2.1.2: where a stack's boxes go (top-left corners in canvas pixels). The
 * first sits at the stack's corner; each next one follows the one before in
 * the stack's direction with the gap between, lined up with the corner on the
 * other axis. A null size (not drawn) takes no room. Same as stack_layout()
 * in backend/overlay_engine.py. */
export const stackLayout = (
  stack: StackSettings, sizes: Array<{ w: number; h: number } | null>, W: number, H: number
): Array<{ x: number; y: number } | null> => {
  const dir = ['down', 'up', 'right', 'left'].includes(String(stack.direction)) ? stack.direction! : 'down'
  const vertical = dir === 'down' || dir === 'up'
  const gap = offsetPx(stack.gap || 0, vertical ? H : W, vertical ? KOMETA_H : KOMETA_W)
  let prev: { x: number; y: number; w: number; h: number } | null = null
  return sizes.map(size => {
    if (!size) return null
    let { x, y } = placeBox(stack as OverlayRuleFields, W, H, size.w, size.h)
    if (prev) {
      if (dir === 'down') y = prev.y + prev.h + gap
      else if (dir === 'up') y = prev.y - gap - size.h
      else if (dir === 'right') x = prev.x + prev.w + gap
      else x = prev.x - gap - size.w
    }
    prev = { x, y, w: size.w, h: size.h }
    return { x, y }
  })
}

// Kometa's number formats ({x%} = x * 10 whole, {x#} = no trailing ".0", {x/} = half);
// keep in step with _format_value() in backend/overlay_engine.py.
const formatValue = (v: unknown, fmt: string): string => {
  if (fmt) {
    const n = asNumber(v)
    if (n !== null) {
      if (fmt === '%') return String(Math.trunc(n * 10))
      if (fmt === '#') { const t = n.toFixed(1); return t.endsWith('.0') ? t.slice(0, -2) : t }
      if (fmt === '/') return (n / 2).toFixed(1)
    }
    return String(v)
  }
  return typeof v === 'number' && !Number.isInteger(v) ? v.toFixed(1) : String(v)
}

/** Whole days from `today` (UTC midnight, as parseDate gives) to the {countdown}
 * date: YYYY-MM-DD (fixed; null once passed) or MM-DD (yearly; counts to next
 * year's after the day). 0 on the day. A yearly 02-29 means 03-01 in other years.
 * Same rules as overlay_engine.countdown_days(). */
export const countdownDays = (target: unknown, today: Date): number | null => {
  const text = String(target ?? '').trim()
  const days = (when: Date) => Math.round((when.getTime() - today.getTime()) / 86400000)
  if (/^\d{4}-\d{1,2}-\d{1,2}$/.test(text)) {
    const [y, m, d] = text.split('-').map(Number) as [number, number, number]
    const when = parseDate(`${y}-${pad2(m)}-${pad2(d)}`)
    if (!when || when.getTime() < today.getTime()) return null
    return days(when)
  }
  const md = text.match(/^(\d{1,2})-(\d{1,2})$/)
  if (!md) return null
  const [mo, dd] = [Number(md[1]), Number(md[2])]
  if (mo < 1 || mo > 12 || dd < 1 || dd > 31) return null
  const inYear = (year: number): Date | null =>
    parseDate(`${year}-${pad2(mo)}-${pad2(dd)}`) ?? (mo === 2 && dd === 29 ? parseDate(`${year}-03-01`) : null)
  let when = inYear(today.getUTCFullYear())
  if (!when) return null
  if (when.getTime() < today.getTime()) when = inYear(today.getUTCFullYear() + 1)
  return when ? days(when) : null
}

/** Does this text use {countdown} (with or without a format character)? */
export const usesCountdown = (text: unknown): boolean => /\{countdown[%#/]?\}/.test(String(text ?? ''))

/** Why a layer using {countdown} would never be drawn (no date, a date that
 * can't be read, or a fixed date already past `today`), else null. */
export const countdownWarning = (text: unknown, countdownTo: unknown, today: string): string | null => {
  if (!usesCountdown(text)) return null
  const target = String(countdownTo ?? '').trim()
  if (!target) return 'Uses {countdown} but no "Countdown to" date is set, so it never appears.'
  const now = parseDate(today)
  if (now && countdownDays(target, now) === null) {
    return /^\d{4}-/.test(target)
      ? `The "Countdown to" date has passed, so {countdown} has no value and this layer isn't drawn.`
      : `The "Countdown to" date isn't a real date (e.g. Feb 30), so this layer is never drawn.`
  }
  return null
}

// {seerr_status} text (same as backend/seerr_data.py STATUS_LABELS).
const SEERR_STATUS_TEXT: Record<string, string> = {
  pending: 'Pending', processing: 'Processing', partially_available: 'Partially available',
  available: 'Available', deleted: 'Deleted',
}

export const fillText = (template: string, ctx: OverlayContext, el?: { countdown_to?: string | null } | null): string | null => {
  let missing = false
  const out = (template || '').replace(/\{([A-Za-z0-9_.]+)([%#/]?)\}/g, (_m, key: string, fmt: string) => {
    let v: unknown
    if (key === 'title' || key === 'movie_title') v = ctx.movie_title ?? ctx.title
    else if (key === 'year' || key === 'movie_year') v = ctx.movie_year ?? ctx.year
    else if (key === 'countdown') v = el ? countdownDays(el.countdown_to, parseDate(ctx.today) ?? (parseDate(localToday()) as Date)) : null
    else if (key === 'requested_by') v = Array.isArray(ctx[key]) ? (ctx[key] as unknown[])[0] : ctx[key]
    else if (key === 'seerr_status') v = ctx[key] ? (SEERR_STATUS_TEXT[String(ctx[key])] ?? ctx[key]) : ctx[key]
    else v = ctx[key]
    if (v === null || v === undefined || String(v).trim() === '') { missing = true; return '' }
    return formatValue(v, fmt)
  })
  return missing ? null : out
}

const offsetPx = (value: unknown, span: number, kometaSpan: number): number => {
  if (value === null || value === undefined || value === '') return 0
  const text = String(value).trim()
  if (text.endsWith('%')) return Math.round(span * (asNumber(text.slice(0, -1)) ?? 0) / 100)
  return Math.round((asNumber(text) ?? 0) * span / kometaSpan)
}

/** Top-left corner of a bw x bh box placed with Kometa's align + offset. */
export const placeBox = (el: OverlayRuleFields, W: number, H: number, bw: number, bh: number) => {
  const ha = (el.horizontal_align || 'left').toLowerCase()
  const va = (el.vertical_align || 'top').toLowerCase()
  const hx = offsetPx(el.horizontal_offset, W, KOMETA_W)
  const vy = offsetPx(el.vertical_offset, H, KOMETA_H)
  const x = ha === 'right' ? W - bw - hx : ha === 'center' ? Math.floor((W - bw) / 2) + hx : hx
  const y = va === 'bottom' ? H - bh - vy : va === 'center' ? Math.floor((H - bh) / 2) + vy : vy
  return { x, y }
}

/** Kometa offsets edited by dragging: convert a new box corner back to offsets. */
export const offsetsFromBox = (el: OverlayRuleFields, W: number, H: number, bw: number, bh: number, x: number, y: number) => {
  const ha = (el.horizontal_align || 'left').toLowerCase()
  const va = (el.vertical_align || 'top').toLowerCase()
  const toK = (px: number, span: number, k: number) => Math.round(px * k / span)
  const hx = ha === 'right' ? W - bw - x : ha === 'center' ? x - Math.floor((W - bw) / 2) : x
  const vy = va === 'bottom' ? H - bh - y : va === 'center' ? y - Math.floor((H - bh) / 2) : y
  return { horizontal_offset: toK(hx, W, KOMETA_W), vertical_offset: toK(vy, H, KOMETA_H) }
}

/** #RGB / #RRGGBB / #RRGGBBAA to a CSS color. */
export const cssColor = (value: string | undefined, fallback: string): string => {
  if (!value) return fallback
  const t = value.trim().replace(/^#/, '')
  const hex = (s: string) => parseInt(s, 16)
  if (/^[0-9a-f]{3}$/i.test(t)) return `#${t}`
  if (/^[0-9a-f]{6}$/i.test(t)) return `#${t}`
  if (/^[0-9a-f]{8}$/i.test(t)) {
    return `rgba(${hex(t.slice(0, 2))}, ${hex(t.slice(2, 4))}, ${hex(t.slice(4, 6))}, ${(hex(t.slice(6, 8)) / 255).toFixed(3)})`
  }
  return fallback
}
