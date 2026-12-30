// pr-116 edits: the artwork plan's linked choices in one place, so the
// library's Artwork box and its walkthrough change a plan the same way.
import type { ArtPlan, ArtPiece } from '@/stores/settings'

// "template:preset" <-> [templateId, presetId]
export function joinPreset(t?: string | null, p?: string | null): string {
  return p ? `${t || 'uniformlogo'}:${p}` : ''
}
/** The design for titles set to Simposter design in this group, and where it
 *  comes from (the same answer as backend/design_preset.py). */
export function groupDesign(po: ArtPiece): { id: string; from: 'own' | 'missing' | 'overlays' | '' } {
  const own = joinPreset(po.templateId, po.presetId)
  if (own) return { id: own, from: 'own' }
  const missing = po.source === 'mediux' && po.waiting === 'design' ? joinPreset(po.waitingTemplateId, po.waitingPresetId) : ''
  if (missing) return { id: missing, from: 'missing' }
  const overlays = po.source !== 'design' && po.overlays ? joinPreset(po.overlayTemplateId, po.overlayPresetId) : ''
  return overlays ? { id: overlays, from: 'overlays' } : { id: '', from: '' }
}
export function splitPreset(v: string): [string | null, string | null] {
  if (!v) return [null, null]
  const i = v.indexOf(':')
  return i < 0 ? ['uniformlogo', v] : [v.slice(0, i), v.slice(i + 1)]
}

export function withPiece(plan: ArtPlan, key: 'poster' | 'season' | 'thumb' | 'backdrop' | 'titlecard',
  patch: Partial<ArtPiece>): ArtPlan {
  return { ...plan, [key]: { ...plan[key], ...patch } } as ArtPlan
}

// Poster source. MediUX posters bring MediUX title cards; leaving MediUX
// posters keeps MediUX title cards (v1.9.128: they work with any poster).
export function withPosterSource(plan: ArtPlan, v: string): ArtPlan {
  const next: ArtPlan = { ...plan, poster: { ...plan.poster, source: v } }
  if (v === 'design') next.poster.overlays = false
  const tc = plan.titlecard
  if (v === 'mediux' && tc.source !== 'mediux') {
    next.titlecard = { ...tc, source: 'mediux', auto: true, overlays: false, waiting: tc.presetId ? 'design' : 'server' }
  }
  return next
}

export function withCardSource(plan: ArtPlan, v: string): ArtPlan {
  const tc = plan.titlecard
  if (v === 'mediux') {
    return withPiece(plan, 'titlecard', { source: v, overlays: false, auto: true, waiting: tc.presetId ? 'design' : 'server' })
  }
  return withPiece(plan, 'titlecard', v === 'server' ? { source: v } : { source: v, overlays: false })
}

/** The plan a group with none shows. */
export const defaultArtPlan = (): ArtPlan => ({
  scan: false, fillFollowedGaps: false, oneCreator: false,
  poster: { auto: true, source: 'design', templateId: null, presetId: null, overlays: false, waiting: 'server' },
  season: { source: 'series', templateId: null, presetId: null, waiting: 'server', overlays: false },
  thumb: { auto: false, source: 'design', presetId: null, waiting: 'server', overlays: false },
  backdrop: { auto: false, source: 'tmdb', waiting: 'tmdb', overlays: false },
  titlecard: { auto: false, source: 'design', presetId: null, waiting: 'server', overlays: false },
})
