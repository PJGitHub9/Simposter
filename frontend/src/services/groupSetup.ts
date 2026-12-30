// What a library group still needs, and what each kind of art comes from, in a
// word or two: the same answer on the group's page and in the list.
import type { LibraryGroup, ArtPlan } from '@/stores/settings'
import { defaultArtPlan, joinPreset } from './artPlanEdit'

type Named = { id: string; name?: string }
export type Designs = { posters: Named[]; cards: Named[]; thumbs: Named[]; backdrops: Named[] }
export type ArtCell = { text: string; note?: string; off?: boolean; missing?: boolean }

export const planOf = (g: LibraryGroup): ArtPlan => g.artPlan || defaultArtPlan()

/** A Simposter poster made by itself needs a design. MediUX, the server's own
 *  poster and "Don't touch" don't, nor does a group you only do by hand. */
export function needsDesign(g: LibraryGroup, posters: Named[]): boolean {
  const po = planOf(g).poster
  if (po.source !== 'design' || po.auto === false) return false
  // A design that was deleted counts as none (once the list is loaded).
  return !po.presetId || (posters.length > 0 && !posters.some(p => p.id === posterId(po)))
}
const posterId = (po: { templateId?: string | null; presetId?: string | null }) =>
  po.presetId?.includes(':') ? po.presetId : joinPreset(po.templateId, po.presetId)

export function groupMissing(g: LibraryGroup, posters: Named[]): 'library' | 'design' | '' {
  return !g.members.length ? 'library' : needsDesign(g, posters) ? 'design' : ''
}

const nameOf = (list: Named[], id: string | null | undefined, none: string) =>
  id ? list.find(p => p.id === id || p.id.endsWith(`:${id}`))?.name || id.split(':').pop()! : none
const SOURCES: Record<string, string> = { mediux: 'MediUX', tmdb: 'TMDb' }
const OFF: ArtCell = { text: 'Not sent', off: true }

export function posterCell(g: LibraryGroup, d: Designs): ArtCell {
  const { poster: po, season } = planOf(g)
  if (needsDesign(g, d.posters)) return { text: 'Pick a design', missing: true }
  const plus = po.overlays ? ' + overlays' : ''
  const text = po.source === 'design' ? nameOf(d.posters, posterId(po), 'Only when you send one')
    : po.source === 'server' ? (po.overlays ? "Server's poster + overlays" : "Don't touch")
    : `${SOURCES[po.source] || po.source}${plus}`
  const notes = [
    po.source === 'design' && po.presetId && po.auto === false ? 'only when you send it' : '',
    g.mediaType === 'tv' && season.source === 'design' ? `seasons: ${nameOf(d.posters, posterId(season), 'Simposter design')}` : '',
    g.mediaType === 'tv' && season.source === 'server' ? "seasons: server's" : '',
  ].filter(Boolean)
  return { text, note: notes.join(', ') }
}
export function cardCell(g: LibraryGroup, d: Designs): ArtCell {
  const { titlecard: tc, poster: po } = planOf(g)
  // MediUX posters bring their title cards along.
  if (tc.source === 'server' || !(tc.auto || (tc.source === 'mediux' && po.source === 'mediux'))) return OFF
  return { text: tc.source === 'mediux' ? 'MediUX' : nameOf(d.cards, tc.presetId, 'Simposter design') }
}
export function backdropCell(g: LibraryGroup, d: Designs): ArtCell {
  const b = planOf(g).backdrop
  if (!b.auto || b.source === 'server') return OFF
  return { text: SOURCES[b.source] || nameOf(d.backdrops, b.presetId, 'Simposter design') }
}
export function thumbCell(g: LibraryGroup, d: Designs): ArtCell {
  const t = planOf(g).thumb
  if (!t.auto || t.source === 'server') return OFF
  return { text: SOURCES[t.source] || nameOf(d.thumbs, t.presetId, 'Poster design') }
}
