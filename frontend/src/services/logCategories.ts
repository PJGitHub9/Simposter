// One category per log line (v2.2.0-beta.32). Mirrors backend/log_categories.py,
// so log files written before that version (tags like [SILO_CLIENT:silo-1] or
// [LIVE KOMETA]) get the same categories as new ones.
const ALIASES: Record<string, string> = {
  SILO_CLIENT: 'SILO',
  JELLYFIN_CLIENT: 'JELLYFIN',
  EMBY_CLIENT: 'EMBY',
  PLEX_CLIENT: 'PLEX',
  PLEXSEND: 'PLEX',
  PLEX_AUTH: 'PLEX',
  PLEX_STATUS: 'PLEX',
  PLEX_SCAN: 'PLEX',
  SONARR_WEBHOOK: 'SONARR',
  SONARR_WEBHOOK_TEST: 'SONARR',
  RADARR_WEBHOOK: 'RADARR',
  RADARR_WEBHOOK_TEST: 'RADARR',
  TAUTULLI_WEBHOOK: 'TAUTULLI',
  TAUTULLI_WEBHOOK_TEST: 'TAUTULLI',
  LIVE_KOMETA: 'KOMETA',
  KOMETA_IMPORT: 'KOMETA',
  BATCH_TV: 'BATCH',
  BATCH_TV_SHOWS: 'BATCH',
  BATCH_MOVIES: 'BATCH',
  BATCH_LEGACY: 'BATCH',
  BATCH_THUMB: 'BATCH',
  BATCH_BACKDROP: 'BATCH',
  MEDIA_SERVER_SCAN: 'SCAN',
  RENDER_CACHE: 'CACHE',
  OVERLAY_CACHE: 'CACHE',
  ART_CACHE: 'CACHE',
  TEST_TMDB: 'TMDB',
  TEST_TVDB: 'TVDB',
  TEST_FANART: 'FANART',
  DB_IMPORT: 'DB',
  DB_RESTORE: 'DB',
  DB_EXPORT: 'DB',
  SCHEDULER_API: 'SCHEDULER',
  TITLE_CARD_OVERLAYS: 'TITLE_CARDS',
  LIST: 'LISTS',
  FONT: 'FONTS',
}
const SERVER_TAGS = new Set(['MEDIA_SERVER_SEND', 'WEBHOOK_SYNC', 'MEDIA_SERVER', 'MEDIA_SERVER_WEBHOOK'])
const SERVICE_BY_PREFIX: [string, string][] = [['plex', 'PLEX'], ['jellyfin', 'JELLYFIN'], ['emby', 'EMBY'], ['silo', 'SILO']]
const LEVELS = new Set(['DEBUG', 'INFO', 'WARNING', 'WARN', 'ERROR', 'CRITICAL'])

export function canonicalCategory(tag: string, serverId?: string): string {
  const name = tag.trim().toUpperCase().replace(/\s+/g, '_')
  if (SERVER_TAGS.has(name) && serverId) {
    const sid = serverId.toLowerCase()
    const hit = SERVICE_BY_PREFIX.find(([prefix]) => sid.startsWith(prefix))
    if (hit) return hit[1]
  }
  return ALIASES[name] ?? name
}

// "[SILO_CLIENT:silo-1] Uploaded ..." -> { category: 'SILO', rest: '[silo-1] Uploaded ...' }
export function splitCategory(message: string): { category: string; rest: string } | null {
  const m = message.match(/^\[([A-Z][A-Z0-9_ ]{0,40})(?::([^\]\s]{1,64}))?\]\s?/)
  if (!m || !m[1] || LEVELS.has(m[1])) return null
  const category = canonicalCategory(m[1], m[2])
  const rest = message.substring(m[0].length)
  return { category, rest: m[2] ? `[${m[2]}] ${rest}` : rest }
}
