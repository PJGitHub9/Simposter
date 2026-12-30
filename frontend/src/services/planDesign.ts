import { getApiBase } from '@/services/apiBase'
import type { MovieInput } from '@/services/types'

export type PlanDesign = { template_id: string; preset_id: string }

/** The poster design the title's plan uses (GET /api/poster-plan), so the
 *  designer opens with the one its page names. null when it has none. */
export async function planDesign(m: MovieInput, isTv: boolean): Promise<PlanDesign | null> {
  if (m.apiMode || m.mediaType === 'collection') return null
  const p = new URLSearchParams({ server_id: m.server_id || 'plex-1', rating_key: m.key, library_id: m.library_id != null ? String(m.library_id) : '', media_type: isTv ? 'tv' : 'movie' })
  if (m.tmdb_id) p.set('tmdb_id', String(m.tmdb_id))
  if (m.tvdb_id) p.set('tvdb_id', String(m.tvdb_id))
  try {
    const res = await fetch(`${getApiBase()}/api/poster-plan?${p}`)
    const d = res.ok ? (await res.json())?.design_preset : null
    return d?.template_id && d?.preset_id ? { template_id: d.template_id, preset_id: d.preset_id } : null
  } catch { return null }
}
