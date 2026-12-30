// Fields an overlay rule can test, for the Rules editor. The names must match
// what backend/overlay_engine.py and services/overlayEngine.ts read.
import type { OverlayCondition } from '@/services/overlayEngine'
import { listDisplayName } from '@/composables/useListSources'

export type FieldKind = 'choice' | 'text' | 'number' | 'path' | 'list' | 'date' | 'today'

export interface FieldOption { value: string; label: string }

export interface FieldDef {
  value: string
  label: string
  group: string
  kind: FieldKind
  hint?: string
  placeholder?: string
  options?: FieldOption[]
  /** Fields that don't apply to every server. */
  note?: string
  /** Checked per country (the condition's region, US by default). */
  regional?: boolean
}

const opts = (pairs: Array<[string, string]>): FieldOption[] => pairs.map(([value, label]) => ({ value, label }))

const MEDIA_SERVER_TYPES: Array<[string, string]> = [['plex', 'Any Plex server'], ['jellyfin', 'Any Jellyfin server'], ['emby', 'Any Emby server'], ['silo', 'Any Silo server']]

/** Fill the "Media server" choices: each configured server by name, then each server type. */
export const setMediaServerOptions = (servers: Array<{ id: string; label: string }>) => {
  // FIELDS is defined below; this only runs later, from components.
  const def = FIELDS.find(f => f.value === 'media_server')
  if (def) def.options = [...servers.map(s => ({ value: s.id, label: s.label })), ...opts(MEDIA_SERVER_TYPES)]
}

export const FIELD_GROUPS = ['Video', 'Audio', 'File', 'Ratings', 'Info', 'Awards season', 'Lists', 'Dates', 'Maintainerr', 'Seerr', 'Item'] as const

/** v2.1.1: awards season (backend/awards_season.py), one set of fields per award. */
export const AWARDS_SEASON = [['oscars', 'Oscars'], ['emmys', 'Emmys'], ['golden_globes', 'Golden Globes']] as const
const AWARDS_NOTE = 'From Wikidata (no key needed), for the title\'s next ceremony, else its latest.'
const awardsSeasonFields = (): FieldDef[] => AWARDS_SEASON.flatMap(([id, name]) => [
  { value: `${id}_up_for`, label: `${name}: nominations`, group: 'Awards season', kind: 'number' as const, placeholder: '1', note: AWARDS_NOTE },
  { value: `${id}_won`, label: `${name}: won`, group: 'Awards season', kind: 'number' as const, placeholder: '1', note: `${AWARDS_NOTE} Known once the ceremony has passed.` },
  { value: `${id}_lost`, label: `${name}: nominations not won`, group: 'Awards season', kind: 'number' as const, placeholder: '1', note: `${AWARDS_NOTE} Known once the ceremony has passed.` },
  { value: `${id}_days_to_ceremony`, label: `${name}: days to the ceremony`, group: 'Awards season', kind: 'number' as const, placeholder: '60', hint: '0 on the day. Unknown once the ceremony has passed.', note: AWARDS_NOTE },
  { value: `${id}_days_since_ceremony`, label: `${name}: days since the ceremony`, group: 'Awards season', kind: 'number' as const, placeholder: '365', hint: 'Unknown before the ceremony.', note: AWARDS_NOTE },
])

export const FIELDS: FieldDef[] = [
  {
    value: 'resolution', label: 'Resolution', group: 'Video', kind: 'choice',
    options: opts([['4k', '4K'], ['1080p', '1080p'], ['720p', '720p'], ['sd', 'SD']]),
  },
  // v2.1.1-beta.17: HDR format and Atmos (media server, else the file name).
  {
    value: 'hdr', label: 'HDR', group: 'Video', kind: 'choice',
    options: opts([['dolby_vision', 'Dolby Vision'], ['hdr10plus', 'HDR10+'], ['hdr10', 'HDR10'], ['hlg', 'HLG'], ['sdr', 'SDR (none)']]),
    hint: 'Movies and title cards.', note: 'From your media server, else the file name.',
  },
  {
    value: 'atmos', label: 'Dolby Atmos', group: 'Audio', kind: 'choice', options: opts([['yes', 'Yes'], ['no', 'No']]),
    hint: 'Movies and title cards.', note: 'From your media server, else the file name.',
  },
  {
    value: 'video_codec', label: 'Video codec', group: 'Video', kind: 'choice',
    options: opts([['hevc', 'HEVC (H.265)'], ['h264', 'H.264'], ['av1', 'AV1'], ['vc1', 'VC-1'], ['mpeg2video', 'MPEG-2']]),
  },
  {
    value: 'audio_codec', label: 'Audio codec', group: 'Audio', kind: 'choice',
    options: opts([['truehd', 'TrueHD'], ['eac3', 'Dolby Digital Plus'], ['ac3', 'Dolby Digital'], ['dca', 'DTS (Plex)'], ['dts', 'DTS'], ['aac', 'AAC'], ['flac', 'FLAC'], ['opus', 'Opus']]),
  },
  {
    value: 'audio_channels', label: 'Audio channels', group: 'Audio', kind: 'choice',
    options: opts([['2', 'Stereo (2)'], ['6', '5.1 (6)'], ['8', '7.1 (8)']]),
  },
  {
    value: 'audio_language', label: 'Audio language', group: 'Audio', kind: 'text', placeholder: 'en',
    hint: 'Language code of the main audio track.',
  },
  {
    value: 'filepath', label: 'File path / name', group: 'File', kind: 'path',
    placeholder: 'remux', hint: 'Checks every file of the movie (the show folder for TV). Needs a library scan first.',
  },
  {
    value: 'edition', label: 'Edition', group: 'File', kind: 'text', placeholder: 'extended',
    note: 'Plex only; on Jellyfin/Emby use File path instead.',
  },
  {
    value: 'audience_rating', label: 'Audience rating (0-10)', group: 'Ratings', kind: 'number', placeholder: '7.5',
    note: "Your media server's rating (read during scans); pick the source in Settings → Overlay data.",
  },
  {
    value: 'critic_rating', label: 'Critic rating (0-10)', group: 'Ratings', kind: 'number', placeholder: '7.5',
    note: "Your media server's rating (read during scans); pick the source in Settings → Overlay data.",
  },
  { value: 'mdb_rating', label: 'MDBList score (0-100)', group: 'Ratings', kind: 'number', placeholder: '75', note: 'Needs an MDBList API key.' },
  { value: 'mdb_imdb_rating', label: 'IMDb rating (0-10)', group: 'Ratings', kind: 'number', placeholder: '7.5', note: 'Needs an MDBList API key.' },
  { value: 'mdb_tomatoes_rating', label: 'Rotten Tomatoes (0-100)', group: 'Ratings', kind: 'number', placeholder: '80', note: 'Needs an MDBList API key.' },
  { value: 'mdb_tomatoesaudience_rating', label: 'RT audience (0-100)', group: 'Ratings', kind: 'number', placeholder: '80', note: 'Needs an MDBList API key.' },
  { value: 'mdb_metacritic_rating', label: 'Metacritic (0-100)', group: 'Ratings', kind: 'number', placeholder: '70', note: 'Needs an MDBList API key.' },
  { value: 'mdb_tmdb_rating', label: 'TMDb rating (0-100)', group: 'Ratings', kind: 'number', placeholder: '75', note: 'Needs an MDBList API key.' },
  { value: 'mdb_trakt_rating', label: 'Trakt rating (0-100)', group: 'Ratings', kind: 'number', placeholder: '75', note: 'Needs an MDBList API key.' },
  { value: 'mdb_letterboxd_rating', label: 'Letterboxd rating (0-5)', group: 'Ratings', kind: 'number', placeholder: '3.5', note: 'Needs an MDBList API key.' },
  // v2.1.0 (Ratings & info pills): each rating from its own source, see backend/item_facts.py.
  {
    value: 'imdb_rating', label: 'IMDb (0-10)', group: 'Ratings', kind: 'number', placeholder: '7.5',
    note: 'From Plex or Silo when they have it, else MDBList (needs the MDBList key).',
  },
  {
    value: 'tmdb_rating', label: 'TMDb (0-10)', group: 'Ratings', kind: 'number', placeholder: '7.5',
    note: 'From Plex or Silo when they have it, else TMDb. No extra key.',
  },
  {
    value: 'rt_critic', label: 'Rotten Tomatoes critics (0-100)', group: 'Ratings', kind: 'number', placeholder: '60',
    note: 'From Plex, Jellyfin, Emby or Silo when they have it, else MDBList (needs the MDBList key).',
  },
  {
    value: 'rt_critic_state', label: 'Fresh or rotten', group: 'Ratings', kind: 'choice',
    options: opts([['fresh', 'Fresh'], ['rotten', 'Rotten']]),
    note: "Plex's own fresh/rotten mark when it has one, else fresh at 60% or more.",
  },
  {
    value: 'rt_audience', label: 'Rotten Tomatoes audience (0-100)', group: 'Ratings', kind: 'number', placeholder: '60',
    note: 'From Plex or Silo when they have it, else MDBList (needs the MDBList key).',
  },
  {
    value: 'rt_audience_state', label: 'Audience upright or spilled', group: 'Ratings', kind: 'choice',
    options: opts([['upright', 'Upright'], ['spilled', 'Spilled']]),
    note: "Plex's own mark when it has one, else upright at 60% or more.",
  },
  {
    value: 'runtime', label: 'Runtime (minutes)', group: 'Info', kind: 'number', placeholder: '120',
    hint: 'A show uses its episode length; a title card uses the episode\'s.', note: 'From your media server, else TMDb.',
  },
  {
    value: 'aspect_ratio', label: 'Aspect ratio', group: 'Info', kind: 'number', placeholder: '2.39',
    hint: 'As a number: 1.78 is 16:9, 2.39 is scope. Movies and title cards only.', note: 'From your media server.',
  },
  {
    value: 'subtitle_language', label: 'Subtitle language', group: 'Info', kind: 'text', placeholder: 'en',
    hint: 'Any subtitle track in this language. Movies and title cards only.', note: 'From your media server.',
  },
  {
    value: 'subtitle_count', label: 'Number of subtitle languages', group: 'Info', kind: 'number', placeholder: '3',
    note: 'From your media server.',
  },
  {
    value: 'post_credits', label: 'Post-credits scene', group: 'Info', kind: 'choice',
    options: opts([['during', 'During the credits'], ['after', 'After the credits'], ['both', 'Both'], ['none', 'None']]),
    note: 'Movies only; from TMDb keywords.',
  },
  // v2.1.1-beta.15: an episode's own values (title cards).
  {
    value: 'episode_rating', label: 'Episode rating (0-10)', group: 'Ratings', kind: 'number', placeholder: '8',
    hint: "Title cards only: the episode's own score.", note: "Your media server's IMDb or TMDb score for the episode, else TMDb's.",
  },
  {
    value: 'days_since_air', label: 'Days since the episode aired', group: 'Dates', kind: 'number', placeholder: '7',
    hint: 'Title cards only. Below 0 before it airs.', note: 'From TMDb.',
  },
  {
    value: 'episode_flag', label: 'Premiere or finale', group: 'Info', kind: 'choice',
    options: opts([['Series premiere', 'Series premiere'], ['Season premiere', 'Season premiere'], ['Mid-season finale', 'Mid-season finale'],
      ['Season finale', 'Season finale'], ['Series finale', 'Series finale']]),
    hint: 'Title cards only.', note: 'From TMDb.',
  },
  { value: 'oscar_wins', label: 'Oscar wins', group: 'Info', kind: 'number', placeholder: '1', note: 'Needs an OMDb or MDBList API key.' },
  { value: 'oscar_nominations', label: 'Oscar nominations', group: 'Info', kind: 'number', placeholder: '1', note: 'Needs an OMDb or MDBList API key.' },
  { value: 'emmy_wins', label: 'Emmy wins', group: 'Info', kind: 'number', placeholder: '1', note: 'Needs an OMDb or MDBList API key.' },
  { value: 'award_wins', label: 'Award wins (all)', group: 'Info', kind: 'number', placeholder: '5', note: 'Needs an OMDb or MDBList API key.' },
  // v2.1.0-beta.12: the other award counts and the awards line as rule fields.
  { value: 'emmy_nominations', label: 'Emmy nominations', group: 'Info', kind: 'number', placeholder: '1', note: 'Needs an OMDb or MDBList API key.' },
  { value: 'golden_globe_wins', label: 'Golden Globe wins', group: 'Info', kind: 'number', placeholder: '1', note: 'Needs an OMDb or MDBList API key.' },
  { value: 'award_nominations', label: 'Award nominations (all)', group: 'Info', kind: 'number', placeholder: '5', note: 'Needs an OMDb or MDBList API key.' },
  {
    value: 'awards_text', label: 'Awards line (3 Oscars, Emmy nominee)', group: 'Info', kind: 'text', placeholder: 'Oscar',
    hint: '"is set" shows the layer only on titles with awards.', note: 'Needs an OMDb or MDBList API key.',
  },
  ...awardsSeasonFields(),
  {
    value: 'list', label: 'On a list', group: 'Lists', kind: 'list',
    placeholder: 'Paste a MDBList, WeTrakr, SIMKL or Floppy list link',
    note: 'Lists from MDBList, WeTrakr, SIMKL or Floppy (set them up in Settings → Overlay data).',
  },
  {
    value: 'watched_by', label: 'Watched by', group: 'Item', kind: 'text', placeholder: 'a person on your server',
    hint: 'Title cards only. "Watched by is not Sam" draws the layer until Sam has watched the episode (the spoiler blur). Pick a name from the list. Same person with another name on another server? List both, like Sam, SamB.',
    note: 'Plex, Jellyfin, Emby and Silo. A card is one image for everyone, so it follows one person.',
  },
  {
    value: 'label', label: 'Label', group: 'Item', kind: 'text', placeholder: '4K',
    note: 'Plex only; Jellyfin/Emby items have no labels.',
  },
  {
    value: 'media_type', label: 'Movie or show', group: 'Item', kind: 'choice',
    options: opts([['movie', 'Movie'], ['tv', 'TV show']]),
  },
  {
    value: 'poster_level', label: 'Poster', group: 'Item', kind: 'choice',
    options: opts([['series', 'Series poster'], ['season', 'Season poster'], ['movie', 'Movie poster'], ['episode', 'Title card']]),
    hint: "Which poster it's drawn on, e.g. \"is Season poster\" to keep a layer off the series poster, or \"is Title card\" for a layer only on episode title cards.",
  },
  { value: 'year', label: 'Year', group: 'Item', kind: 'number', placeholder: '2024' },
  {
    value: 'media_server', label: 'Media server', group: 'Item', kind: 'choice',
    options: opts([['plex', 'Any Plex server'], ['jellyfin', 'Any Jellyfin server'], ['emby', 'Any Emby server'], ['silo', 'Any Silo server']]),
    hint: 'The server the poster is being sent to. A poster going to several servers is drawn separately for each server where this changes the result.',
  },
  {
    value: 'today', label: "Today's date", group: 'Dates', kind: 'today',
    hint: 'For seasonal overlays: "is between Dec 1 and Dec 26" shows it every year in that window. Uses the server time zone; a scheduled Overlay check puts it on and takes it off.',
  },
  {
    value: 'added_date', label: 'Date added', group: 'Dates', kind: 'date',
    hint: 'The day it was added to the library. Needs a library scan.',
  },
  {
    value: 'days_since_added', label: 'Days since added', group: 'Dates', kind: 'number', placeholder: '7',
    hint: 'Days since it was added to the library. "is at most 7" = added in the last week. Needs a library scan.',
  },
  {
    value: 'release_date', label: 'Release date', group: 'Dates', kind: 'date',
    hint: 'Release date (movies) or first air date (shows), from TMDb.',
  },
  {
    value: 'days_since_release', label: 'Days since release', group: 'Dates', kind: 'number', placeholder: '30',
    hint: 'From TMDb. Below 0 = not released yet; "is at most 30" = released in the last month.',
  },
  {
    value: 'show_status', label: 'Show status', group: 'Item', kind: 'choice',
    options: opts([['continuing', 'Continuing'], ['ended', 'Ended'], ['canceled', 'Canceled'], ['upcoming', 'Upcoming']]),
    note: 'TV shows; from TMDb.',
  },
  {
    value: 'days_to_next_air', label: 'Days to the next episode', group: 'Dates', kind: 'number', placeholder: '7',
    hint: 'TV shows: 0 on the day it airs. No value when no episode is announced.', note: 'From TMDb.',
  },
  { value: 'tmdb_id', label: 'TMDb ID', group: 'Item', kind: 'text', placeholder: '603', hint: 'Use "is any of" for a list of IDs.' },
  { value: 'tvdb_id', label: 'TVDB ID', group: 'Item', kind: 'text', placeholder: '81189', hint: 'TV shows. Use "is any of" for a list of IDs.' },
  { value: 'title', label: 'Title', group: 'Item', kind: 'text', placeholder: 'Star Wars' },
  { value: 'studio', label: 'Studio', group: 'Item', kind: 'text', placeholder: 'a24' },
  { value: 'streaming_platform', label: 'Streaming platform', group: 'Item', kind: 'text', placeholder: 'netflix' },
  {
    value: 'content_rating', label: 'Content rating', group: 'Item', kind: 'text', placeholder: 'PG-13', regional: true,
    note: "From TMDb: the certification in the chosen country (e.g. PG-13 in US, 12A in GB). Plex's form gb/12A matches too.",
  },
  { value: 'network', label: 'Network', group: 'Item', kind: 'text', placeholder: 'HBO', note: 'TV shows; from TMDb.' },
  {
    value: 'streaming', label: 'Streaming service', group: 'Item', kind: 'text', placeholder: 'Netflix or 8', regional: true,
    note: "From TMDb: subscription services in the chosen country. Use the service's name or its TMDb provider id (Netflix is 8).",
  },
  {
    value: 'removal_date', label: 'Removal date', group: 'Maintainerr', kind: 'date',
    hint: 'The day Maintainerr will act on it.', note: 'Needs Maintainerr',
  },
  {
    value: 'days_until_removal', label: 'Days until removal', group: 'Maintainerr', kind: 'number', placeholder: '7',
    hint: 'Days until Maintainerr acts on it. "exists" = in any Maintainerr collection.', note: 'Needs Maintainerr',
  },
  {
    value: 'maintainerr_collection', label: 'Maintainerr collection', group: 'Maintainerr', kind: 'text', placeholder: 'Leaving Soon',
    hint: "A Maintainerr collection it's in.", note: 'Needs Maintainerr',
  },
  {
    value: 'requested_by', label: 'Requested by', group: 'Seerr', kind: 'text', placeholder: 'jan',
    hint: 'Someone who requested it in Seerr (their display name).', note: 'Needs Seerr',
  },
  {
    value: 'request_count', label: 'Number of requesters', group: 'Seerr', kind: 'number', placeholder: '2',
    hint: 'How many people requested it.', note: 'Needs Seerr',
  },
  {
    value: 'days_since_request', label: 'Days since requested', group: 'Seerr', kind: 'number', placeholder: '7',
    hint: 'Days since the first request, e.g. "is at most 7" for new requests.', note: 'Needs Seerr',
  },
  {
    value: 'approved_by', label: 'Approved by', group: 'Seerr', kind: 'text', placeholder: 'admin',
    hint: 'Who approved the request in Seerr.', note: 'Needs Seerr',
  },
  {
    value: 'seerr_status', label: 'Seerr status', group: 'Seerr', kind: 'choice',
    options: opts([['available', 'Available'], ['partially_available', 'Partially available'],
      ['processing', 'Processing'], ['pending', 'Pending'], ['deleted', 'Deleted']]),
    hint: 'The status Seerr shows for the title, e.g. "Partially available" when seasons are missing.', note: 'Needs Seerr',
  },
  {
    value: 'requested_4k', label: 'Requested in 4K', group: 'Seerr', kind: 'choice',
    options: opts([['yes', 'Yes'], ['no', 'No']]), hint: 'Someone requested the 4K version.', note: 'Needs Seerr',
  },
  {
    value: 'requested_season_count', label: 'Number of requested seasons', group: 'Seerr', kind: 'number', placeholder: '3',
    hint: 'Shows: how many seasons were requested, by anyone.', note: 'Needs Seerr',
  },
  {
    value: 'season_requested', label: 'This season requested', group: 'Seerr', kind: 'choice',
    options: opts([['yes', 'Yes'], ['no', 'No']]),
    hint: 'Season posters only: someone requested this season. Not set on series and movie posters.', note: 'Needs Seerr',
  },
]

const ALIASES: Record<string, string> = {
  file_path: 'filepath', filename: 'filepath', labels: 'label', lists: 'list', mdblist_list: 'list',
}

export const fieldDef = (field: string): FieldDef | undefined => {
  const f = (field || '').trim().toLowerCase()
  const def = FIELDS.find(d => d.value === (ALIASES[f] || f))
  if (def) return def
  // v2.1.0-beta.12: any {value} a text layer can use also works in a rule
  // (the engine reads the same context), e.g. "leaving is set" or
  // "runtime_text contains h". Before, these showed "Simposter doesn't know".
  const v = TEXT_VARIABLES.find(t => t.key === f)
  return v ? { value: v.key, label: v.label, group: v.group, kind: 'text', note: v.note } : undefined
}

export interface OpDef { value: string; label: string; noValue?: boolean; multi?: boolean; range?: boolean }

const OPS_BY_KIND: Record<FieldKind, OpDef[]> = {
  choice: [
    { value: 'eq', label: 'is' },
    { value: 'ne', label: 'is not' },
    { value: 'in', label: 'is any of', multi: true },
    { value: 'not_in', label: 'is none of', multi: true },
  ],
  text: [
    { value: 'eq', label: 'is' },
    { value: 'ne', label: 'is not' },
    { value: 'contains', label: 'contains' },
    { value: 'not_contains', label: "doesn't contain" },
    { value: 'in', label: 'is any of', multi: true },
    { value: 'regex', label: 'matches pattern' },
    { value: 'exists', label: 'is set', noValue: true },
    { value: 'not_exists', label: 'is empty', noValue: true },
  ],
  number: [
    { value: 'gte', label: 'is at least' },
    { value: 'gt', label: 'is above' },
    { value: 'lte', label: 'is at most' },
    { value: 'lt', label: 'is below' },
    { value: 'eq', label: 'is exactly' },
    { value: 'exists', label: 'is known', noValue: true },
    { value: 'not_exists', label: 'is unknown', noValue: true },
  ],
  path: [
    { value: 'contains', label: 'contains' },
    { value: 'not_contains', label: "doesn't contain" },
    { value: 'regex', label: 'matches pattern' },
    { value: 'not_regex', label: "doesn't match pattern" },
  ],
  date: [
    { value: 'between', label: 'is between', range: true },
    { value: 'not_between', label: 'is not between', range: true },
    { value: 'gt', label: 'is after' },
    { value: 'lt', label: 'is before' },
    { value: 'gte', label: 'is on or after' },
    { value: 'lte', label: 'is on or before' },
    { value: 'exists', label: 'is known', noValue: true },
    { value: 'not_exists', label: 'is unknown', noValue: true },
  ],
  today: [
    { value: 'between', label: 'is between', range: true },
    { value: 'not_between', label: 'is not between', range: true },
  ],
  list: [
    { value: 'eq', label: 'is on' },
    { value: 'in', label: 'is on any of', multi: true },
    { value: 'ne', label: 'is not on' },
  ],
}

/** Every operator the engine understands, for rules whose field we don't know. */
export const ALL_OPS: OpDef[] = [
  { value: 'eq', label: 'is' },
  { value: 'ne', label: 'is not' },
  { value: 'in', label: 'is any of', multi: true },
  { value: 'not_in', label: 'is none of', multi: true },
  { value: 'contains', label: 'contains' },
  { value: 'not_contains', label: "doesn't contain" },
  { value: 'regex', label: 'matches pattern' },
  { value: 'not_regex', label: "doesn't match pattern" },
  { value: 'gt', label: 'is above' },
  { value: 'gte', label: 'is at least' },
  { value: 'lt', label: 'is below' },
  { value: 'lte', label: 'is at most' },
  { value: 'exists', label: 'is set', noValue: true },
  { value: 'not_exists', label: 'is empty', noValue: true },
  { value: 'between', label: 'is between', range: true },
  { value: 'not_between', label: 'is not between', range: true },
]

export const opsFor = (field: string, currentOp?: string): OpDef[] => {
  const def = fieldDef(field)
  const list = def ? OPS_BY_KIND[def.kind] : ALL_OPS
  // Keep an imported rule's operator selectable even if this field doesn't normally offer it.
  if (currentOp && !list.some(o => o.value === currentOp)) {
    const extra = ALL_OPS.find(o => o.value === currentOp)
    if (extra) return [...list, extra]
  }
  return list
}

export const opDef = (op: string): OpDef | undefined => ALL_OPS.find(o => o.value === op)

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "12-25" -> "Dec 25", "2026-12-25" -> "Dec 25, 2026". */
export const formatDateValue = (v: unknown): string => {
  const s = String(v ?? '').trim()
  let m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/)
  if (m) return `${MONTHS[Number(m[2]) - 1] || m[2]} ${Number(m[3])}, ${m[1]}`
  m = s.match(/^(\d{1,2})-(\d{1,2})$/)
  if (m) return `${MONTHS[Number(m[1]) - 1] || m[1]} ${Number(m[2])}`
  return s
}

/** A between value as [start, end] (stored as a two-item list; "a..b" also read). */
export const rangeParts = (v: unknown): [string, string] => {
  const parts = Array.isArray(v) ? v.map(x => String(x)) : String(v ?? '').split(/\.\.|~/)
  return [String(parts[0] ?? '').trim(), String(parts[1] ?? '').trim()]
}

const valueLabel = (field: string, v: unknown): string => {
  const def = fieldDef(field)
  const hit = def?.options?.find(o => o.value === String(v))
  if (hit) return hit.label
  if (def?.kind === 'list') return listDisplayName(v)
  return String(v)
}

/** "Resolution is 4K", for summaries. */
export const describeCondition = (c: OverlayCondition): string => {
  const field = String(c.field || '')
  if (!field) return '(choose a field)'
  if (field.startsWith('_')) return 'never (unsupported import)'
  const def = fieldDef(field)
  const name = def ? def.label.replace(/ \(.*\)$/, '') : field
  const op = opDef(String(c.op || 'eq'))
  const opText = def ? (opsFor(field).find(o => o.value === c.op)?.label || op?.label || c.op) : (op?.label || c.op)
  if (op?.noValue) return `${name} ${opText}`
  if (op?.range) {
    const [a, b] = rangeParts(c.value)
    return `${name} ${opText} ${a && b ? `${formatDateValue(a)} and ${formatDateValue(b)}` : '…'}`
  }
  if (def?.kind === 'date' || def?.kind === 'today') return `${name} ${opText} ${formatDateValue(c.value) || '…'}`
  const values = Array.isArray(c.value) ? c.value : [c.value]
  const shown = values.filter(v => v !== undefined && v !== null && v !== '').map(v => valueLabel(field, v))
  const valText = shown.length > 3 ? `${shown.slice(0, 3).join(', ')} +${shown.length - 3}` : shown.join(', ')
  const where = def?.regional ? ` (${(String(c.region || '').toUpperCase() || 'US')})` : ''
  return `${name}${where} ${opText} ${valText || '…'}`
}

export interface TextVariable { key: string; label: string; group: string; example: string; note?: string }

/** {variables} a text layer can use. Must match what fill_text() can find in the
 *  overlay context (backend/overlay_engine.py, services/overlayEngine.ts). */
export const TEXT_VARIABLES: TextVariable[] = [
  { key: 'title', label: 'Title', group: 'Item', example: 'Dune' },
  { key: 'year', label: 'Year', group: 'Item', example: '2021' },
  { key: 'edition', label: 'Edition', group: 'Item', example: "Director's Cut", note: 'Plex only' },
  { key: 'studio', label: 'Studio', group: 'Item', example: 'Legendary' },
  { key: 'days_since_added', label: 'Days since added', group: 'Item', example: '3' },
  { key: 'show_status', label: 'Show status', group: 'Item', example: 'continuing', note: 'TV shows only' },
  { key: 'next_air', label: 'Next episode (Friday, Jan 12)', group: 'Item', example: 'Friday', note: 'TV shows; from TMDb' },
  { key: 'next_air_date', label: 'Next episode date', group: 'Item', example: '2027-01-08', note: 'TV shows; from TMDb' },
  { key: 'days_to_next_air', label: 'Days to the next episode', group: 'Item', example: '3', note: 'TV shows; from TMDb' },
  { key: 'added_date', label: 'Date added', group: 'Item', example: '2026-11-02' },
  { key: 'release_date', label: 'Release date', group: 'Item', example: '2021-10-22' },
  { key: 'days_since_release', label: 'Days since release', group: 'Item', example: '12' },
  { key: 'resolution', label: 'Resolution', group: 'Video', example: '4k' },
  { key: 'video_codec', label: 'Video codec', group: 'Video', example: 'hevc' },
  { key: 'audio_codec', label: 'Audio codec', group: 'Audio', example: 'truehd' },
  { key: 'audio_channels', label: 'Audio channels', group: 'Audio', example: '8' },
  { key: 'audio_language', label: 'Audio language', group: 'Audio', example: 'en' },
  { key: 'audio_language_text', label: 'Audio language (EN)', group: 'Audio', example: 'EN' },
  { key: 'hdr_text', label: 'HDR (Dolby Vision, HDR10+)', group: 'Video', example: 'Dolby Vision', note: 'Movies and title cards' },
  { key: 'audience_rating', label: 'Audience rating (0-10)', group: 'Ratings', example: '8.4', note: "Your media server's rating (read during scans); pick the source in Settings → Overlay data." },
  { key: 'critic_rating', label: 'Critic rating (0-10)', group: 'Ratings', example: '9.1', note: "Your media server's rating (read during scans); pick the source in Settings → Overlay data." },
  { key: 'mdb_rating', label: 'MDBList score (0-100)', group: 'Ratings', example: '82', note: 'Needs an MDBList API key' },
  { key: 'mdb_imdb_rating', label: 'IMDb rating', group: 'Ratings', example: '8.0', note: 'Needs an MDBList API key' },
  { key: 'mdb_tomatoes_rating', label: 'Rotten Tomatoes', group: 'Ratings', example: '83', note: 'Needs an MDBList API key' },
  { key: 'mdb_tomatoesaudience_rating', label: 'RT audience', group: 'Ratings', example: '90', note: 'Needs an MDBList API key' },
  { key: 'mdb_metacritic_rating', label: 'Metacritic', group: 'Ratings', example: '74', note: 'Needs an MDBList API key' },
  { key: 'mdb_tmdb_rating', label: 'TMDb rating', group: 'Ratings', example: '78', note: 'Needs an MDBList API key' },
  { key: 'mdb_trakt_rating', label: 'Trakt rating', group: 'Ratings', example: '81', note: 'Needs an MDBList API key' },
  { key: 'mdb_letterboxd_rating', label: 'Letterboxd rating', group: 'Ratings', example: '3.9', note: 'Needs an MDBList API key' },
  { key: 'mdb_metacriticuser_rating', label: 'Metacritic user score', group: 'Ratings', example: '7.6', note: 'Needs an MDBList API key' },
  { key: 'mdb_myanimelist_rating', label: 'MyAnimeList score', group: 'Ratings', example: '8.7', note: 'Needs an MDBList API key' },
  { key: 'mdb_average_rating', label: 'MDBList average', group: 'Ratings', example: '79', note: 'Needs an MDBList API key' },
  { key: 'imdb_rating', label: 'IMDb (0-10)', group: 'Ratings', example: '7.9', note: 'Plex or Silo, else MDBList' },
  { key: 'tmdb_rating', label: 'TMDb (0-10; {tmdb_rating%} for 79)', group: 'Ratings', example: '7.9', note: 'Plex or Silo, else TMDb' },
  { key: 'rt_critic', label: 'Rotten Tomatoes critics (%)', group: 'Ratings', example: '92', note: 'Your server, else MDBList' },
  { key: 'rt_audience', label: 'Rotten Tomatoes audience (%)', group: 'Ratings', example: '85', note: 'Plex or Silo, else MDBList' },
  { key: 'runtime_text', label: 'Runtime (2h 35m)', group: 'Info', example: '2h 35m' },
  { key: 'runtime', label: 'Runtime in minutes', group: 'Info', example: '155' },
  { key: 'aspect_ratio_text', label: 'Aspect ratio (2.39:1)', group: 'Info', example: '2.39:1', note: 'Movies and title cards' },
  { key: 'subtitles', label: 'Subtitle languages (EN · ES · FR)', group: 'Info', example: 'EN · ES · FR', note: 'Movies and title cards' },
  { key: 'post_credits_text', label: 'Post-credits scene (After credits)', group: 'Info', example: 'After credits', note: 'Movies only' },
  { key: 'awards_text', label: 'Awards (3 Oscars, Emmy nominee)', group: 'Info', example: '3 Oscars', note: 'Needs an OMDb or MDBList API key' },
  { key: 'oscar_wins', label: 'Oscar wins', group: 'Info', example: '3', note: 'Needs an OMDb or MDBList API key' },
  { key: 'episode_code', label: 'Episode code', group: 'Episode', example: 'S01E05', note: 'Title cards only' },
  { key: 'episode_title', label: 'Episode title', group: 'Episode', example: 'Pilot', note: 'Title cards only' },
  { key: 'episode', label: 'Episode number', group: 'Episode', example: '5', note: 'Title cards only' },
  { key: 'episode_rating', label: 'Episode rating (8.4)', group: 'Episode', example: '8.4', note: 'Title cards only; your server, else TMDb' },
  { key: 'episode_rating_source', label: 'Where the rating is from (IMDb)', group: 'Episode', example: 'IMDb', note: 'Title cards only' },
  { key: 'air_date', label: 'Air date', group: 'Episode', example: '2026-12-20', note: 'Title cards only; from TMDb' },
  { key: 'days_since_air', label: 'Days since it aired', group: 'Episode', example: '3', note: 'Title cards only; from TMDb' },
  { key: 'episode_flag', label: 'Premiere or finale (Season finale)', group: 'Episode', example: 'Season finale', note: 'Title cards only; from TMDb' },
  { key: 'season_number', label: 'Season number', group: 'Episode', example: '1', note: 'Season posters and title cards' },
  { key: 'countdown', label: 'Countdown (days)', group: 'Dates', example: '37', note: 'Set "Countdown to" on this layer' },
  { key: 'leaving', label: 'Leaving (today, tomorrow, Wednesday, Nov 12)', group: 'Maintainerr', example: 'tomorrow', note: 'Needs Maintainerr' },
  { key: 'leaving_date', label: 'Leaving date', group: 'Maintainerr', example: 'Nov 12', note: 'Needs Maintainerr' },
  { key: 'leaving_day', label: 'Leaving weekday', group: 'Maintainerr', example: 'Wednesday', note: 'Needs Maintainerr' },
  { key: 'leaving_days', label: 'Days until leaving', group: 'Maintainerr', example: '6', note: 'Needs Maintainerr' },
  { key: 'requested_by', label: 'Requested by (first requester)', group: 'Seerr', example: 'Mom', note: 'Needs Seerr' },
  { key: 'requested_by_all', label: 'Requested by (everyone)', group: 'Seerr', example: 'Mom, Aunt Mary', note: 'Needs Seerr' },
  { key: 'requested_date', label: 'Request date', group: 'Seerr', example: '2026-11-02', note: 'Needs Seerr' },
  { key: 'request_count', label: 'Number of requesters', group: 'Seerr', example: '2', note: 'Needs Seerr' },
  { key: 'days_since_request', label: 'Days since requested', group: 'Seerr', example: '3', note: 'Needs Seerr' },
  { key: 'approved_by', label: 'Approved by', group: 'Seerr', example: 'Admin', note: 'Needs Seerr' },
  { key: 'seerr_status', label: 'Seerr status', group: 'Seerr', example: 'Partially available', note: 'Needs Seerr' },
  { key: 'requested_seasons', label: 'Requested seasons', group: 'Seerr', example: 'S1–S3', note: 'Needs Seerr' },
  { key: 'requested_season_count', label: 'Number of requested seasons', group: 'Seerr', example: '3', note: 'Needs Seerr' },
  // v2.1.1: awards season, per award (backend/awards_season.py).
  ...AWARDS_SEASON.flatMap(([id, name]) => [
    { key: `${id}_up_for`, label: `${name}: nominations (13)`, group: 'Awards season', example: '13', note: 'From Wikidata' },
    { key: `${id}_won`, label: `${name}: won (3)`, group: 'Awards season', example: '3', note: 'From Wikidata, after the ceremony' },
    { key: `${id}_lost`, label: `${name}: not won (10)`, group: 'Awards season', example: '10', note: 'From Wikidata, after the ceremony' },
    { key: `${id}_days_to_ceremony`, label: `${name}: days to the ceremony (20)`, group: 'Awards season', example: '20', note: 'From Wikidata' },
    { key: `${id}_ceremony`, label: `${name}: ceremony (98th Academy Awards)`, group: 'Awards season', example: '98th Academy Awards', note: 'From Wikidata' },
    { key: `${id}_ceremony_date`, label: `${name}: ceremony date`, group: 'Awards season', example: '2027-03-14', note: 'From Wikidata' },
  ]),
]

export const TEXT_VARIABLE_GROUPS = ['Item', 'Episode', 'Video', 'Audio', 'Ratings', 'Info', 'Awards season', 'Dates', 'Maintainerr', 'Seerr'] as const

/** Keys filled by backend/item_facts.py (asked for on request in the preview). */
export const ITEM_FACT_KEYS = new Set(['imdb_rating', 'tmdb_rating', 'rt_critic', 'rt_audience', 'rt_critic_state',
  'rt_audience_state', 'runtime', 'runtime_text', 'aspect_ratio', 'aspect_ratio_text', 'subtitle_language', 'subtitles',
  'subtitle_count', 'post_credits', 'post_credits_text', 'oscar_wins', 'oscar_nominations', 'emmy_wins',
  'emmy_nominations', 'golden_globe_wins', 'award_wins', 'award_nominations', 'awards_text',
  'episode_rating', 'episode_rating_source', 'air_date', 'days_since_air', 'episode_flag', 'hdr', 'hdr_text', 'atmos'])

/** Example values for those keys in the preview's example mode. */
/** Awards season example values: after the ceremony, or (before) the days before it. */
export const awardsSeasonExamples = (phase: 'before' | 'after'): Record<string, unknown> => Object.fromEntries(
  AWARDS_SEASON.flatMap(([id, name]) => phase === 'before'
    ? [[`${id}_up_for`, 13], [`${id}_days_to_ceremony`, 20], [`${id}_ceremony_date`, '2027-03-14'], [`${id}_ceremony`, `Next ${name}`]]
    : [[`${id}_up_for`, 13], [`${id}_won`, 3], [`${id}_lost`, 10], [`${id}_days_since_ceremony`, 40], [`${id}_ceremony_date`, '2026-03-15'], [`${id}_ceremony`, `Last ${name}`]]))

export const ITEM_FACT_EXAMPLES: Record<string, unknown> = {
  imdb_rating: 7.9, tmdb_rating: 7.9, rt_critic: 92, rt_audience: 85, runtime: 155, aspect_ratio: 2.39,
  subtitle_language: ['en', 'es', 'fr'], post_credits: 'after', oscar_wins: 3, oscar_nominations: 10, emmy_wins: 0,
  award_wins: 160, award_nominations: 335, awards_text: '3 Oscars',
  hdr: 'dolby_vision', hdr_text: 'Dolby Vision', atmos: 'yes',
  episode_rating: 8.4, episode_rating_source: 'IMDb', air_date: '2026-12-20', days_since_air: 3, episode_flag: 'Season finale',
}

/** Fields and {text} values that only have data with an OMDb or MDBList API key (awards). */
export const needsOmdb = (item: { note?: string }): boolean => /OMDb/.test(item.note || '')

/** Fields and {text} values that only have data with an MDBList API key. */
export const needsMdblist = (item: { note?: string }): boolean => /needs an MDBList/i.test(item.note || '')

/** Fields and {text} values that only have data once Maintainerr is set up. */
export const needsMaintainerr = (item: { note?: string }): boolean => /Maintainerr/i.test(item.note || '')

/** Fields and {text} values that only have data once Seerr is set up. */
export const needsSeerr = (item: { note?: string }): boolean => /Seerr/.test(item.note || '')

/** Context keys that come from Seerr (rule fields and {text} values). */
export const SEERR_KEYS = new Set(['requested_by', 'requested_by_all', 'requested_date', 'request_count',
  'days_since_request', 'approved_by', 'seerr_status', 'requested_4k', 'requested_seasons', 'requested_season_count',
  'season_requested'])

/** Context keys that come from Maintainerr (rule fields and {text} values). */
export const MAINTAINERR_KEYS = new Set(['removal_date', 'days_until_removal', 'maintainerr_collection',
  'leaving', 'leaving_date', 'leaving_day', 'leaving_days'])
