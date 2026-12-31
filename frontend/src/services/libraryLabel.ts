// Shared "what should we call this library_id in the UI" helper. A library_id
// is either a Plex section id (short digits, listed in plex.libraryMappings /
// tvShowLibraryMappings) or a Jellyfin/Emby library GUID that only appears as
// a LibraryGroup member. Looking only at the Plex mappings (what several views
// used to do) shows a raw GUID for every Jellyfin/Emby library -- so every
// place that turns a library_id into a name should go through here.
import { ref } from 'vue'
import { useSettingsStore, type LibraryGroup } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'

// v1.9.110: names the servers report for libraries that are in no group yet
// (History showed their raw id). Loaded once, on demand.
const serverLibraryNames = ref<Record<string, string>>({})
let serverNamesLoad: Promise<void> | null = null
export function loadServerLibraryNames(): Promise<void> {
  if (!serverNamesLoad) {
    serverNamesLoad = fetch(`${getApiBase()}/api/media-server/libraries`)
      .then(r => r.json())
      .then(data => {
        const map: Record<string, string> = {}
        for (const l of data.libraries || []) if (l?.libraryId && l?.libraryName) map[String(l.libraryId)] = String(l.libraryName)
        serverLibraryNames.value = map
      })
      .catch(() => { serverNamesLoad = null })
  }
  return serverNamesLoad
}

export type LibraryInfo = {
  label: string
  mediaType: 'movie' | 'tv' | null
  // Which server the library belongs to -- what the sidebar/routes pass as
  // ?server= (Phase 8a). 'plex-1' for a Plex mapping.
  serverId: string | null
}

/** A Plex library's name: its library group's, as everywhere else. A group holding
 *  several Plex libraries keeps their own names, so they can be told apart. */
export function plexLibraryName(lib: { id?: string | number; displayName?: string; title?: string }, mediaType: 'movie' | 'tv', groups: LibraryGroup[]): string {
  const mine = (m: { serverId: string; libraryId: string }) => m.serverId === 'plex-1' && String(m.libraryId) === String(lib.id)
  const group = groups.find(g => g.mediaType === mediaType && (g.members || []).some(mine))
  if (group?.name && group.members.filter(m => m.serverId === 'plex-1').length === 1) return group.name
  return lib.displayName || lib.title || group?.members.find(mine)?.libraryName || group?.name || ''
}

export function libraryInfo(libraryId: string | null | undefined): LibraryInfo | null {
  if (!libraryId) return null
  const settings = useSettingsStore()
  const id = String(libraryId)

  const movieLib = settings.plex.value.libraryMappings?.find(m => String(m.id) === id)
  if (movieLib) return { label: plexLibraryName(movieLib, 'movie', settings.libraryGroups.value || []) || id, mediaType: 'movie', serverId: 'plex-1' }
  const tvLib = settings.plex.value.tvShowLibraryMappings?.find(m => String(m.id) === id)
  if (tvLib) return { label: plexLibraryName(tvLib, 'tv', settings.libraryGroups.value || []) || id, mediaType: 'tv', serverId: 'plex-1' }

  for (const g of settings.libraryGroups.value || []) {
    const member = (g.members || []).find(m => String(m.libraryId) === id)
    if (member) {
      return {
        label: g.name || member.libraryName || id,
        mediaType: g.mediaType === 'tv' ? 'tv' : 'movie',
        serverId: member.serverId || null,
      }
    }
  }
  return null
}

export function libraryLabel(libraryId: string | null | undefined, fallback = '—'): string {
  if (!libraryId) return fallback
  return libraryInfo(libraryId)?.label || serverLibraryNames.value[String(libraryId)] || String(libraryId)
}
