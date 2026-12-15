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
