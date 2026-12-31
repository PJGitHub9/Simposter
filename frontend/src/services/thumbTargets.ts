// Where thumb art goes on a server (v1.9.98): Jellyfin and Emby have a Thumb
// image; Silo has none it lets apps set, but shows the backdrop as the thumb,
// so with "Send thumb art as the backdrop" on, Silo gets it as its backdrop.
import type { MediaServerEntry as MediaServer } from '@/stores/settings'

export type ThumbSlot = 'thumb' | 'backdrop' | null

export function thumbSlot(serverId: string, servers: MediaServer[] | undefined): ThumbSlot {
  if (!serverId || serverId === 'plex-1') return null
  const s = (servers || []).find(x => x.id === serverId)
  const t = s?.type || serverId.split('-')[0]
  if (t === 'jellyfin' || t === 'emby') return 'thumb'
  if (t === 'silo' && s?.thumbArtAsBackdrop) return 'backdrop'
  return null
}

/** v2.2.0-beta.12: the artwork these servers can take besides posters, logos and
 *  backdrops. Square art is Plex only; thumb art is Jellyfin and Emby (and Silo,
 *  when it takes it as its backdrop). Used to hide choices no server here has. */
export function extraArtFor(serverIds: Iterable<string>, servers: MediaServer[] | undefined): { squareArt: boolean; thumbArt: boolean } {
  const ids = Array.from(serverIds)
  return { squareArt: ids.includes('plex-1'), thumbArt: ids.some(id => thumbSlot(id, servers) !== null) }
}

/** The servers of a library: its group's members, or just its own server. */
export function libraryServerIds(
  groups: { members?: { serverId: string; libraryId: string }[] }[] | undefined, serverId: string, libraryId: string): string[] {
  const group = (groups || []).find(g => (g.members || []).some(m => m.serverId === serverId && String(m.libraryId) === String(libraryId)))
  return group ? (group.members || []).map(m => m.serverId) : [serverId]
}
