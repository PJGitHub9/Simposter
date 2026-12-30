// Silo keeps one poster, logo and backdrop per title for all its libraries
// (CLAUDE.md Quirk #240). When Silo libraries sit in more than one library
// group, a title in two of them shares one image: Settings shows a note.
import type { LibraryGroup, MediaServerEntry } from '@/stores/settings'

export function isSiloServer(serverId: string, servers: MediaServerEntry[]): boolean {
  const s = servers.find(x => x.id === serverId)
  return (s?.type || serverId.split('-')[0]) === 'silo'
}

/** Names of the movie or TV library groups that include a Silo library. A
 *  movie is never in a TV library, so the two are never named together. */
export function siloGroupNames(groups: LibraryGroup[], servers: MediaServerEntry[], mediaType: LibraryGroup['mediaType']): string[] {
  return (groups || [])
    .filter(g => g.mediaType === mediaType && (g.members || []).some(m => isSiloServer(m.serverId, servers)))
    .map(g => g.name || g.id)
}

/** The note for each media type with two or more such groups; '' when nothing is shared. */
export function siloSharedNotes(groups: LibraryGroup[], servers: MediaServerEntry[]): string {
  const sets = (['movie', 'tv'] as const).map(t => siloGroupNames(groups, servers, t)).filter(n => n.length > 1)
  return sets.length ? siloSharedImageNote(sets.map(n => n.join(', ')).join('; or ')) : ''
}

export function siloSharedImageNote(names: string): string {
  return 'Silo keeps one poster, logo and backdrop per title for all its libraries. A title in more than one '
    + `of these groups (${names}) shares one image there; the last send wins.`
}
