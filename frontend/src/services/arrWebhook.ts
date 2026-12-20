// Read only: is a Simposter webhook already in this Radarr/Sonarr? (GET /api/arr/{id}/webhook)
import { getApiBase } from './apiBase'

// v1.9.140: one webhook per library. "exists" means every library this
// Radarr/Sonarr serves has its own; libraries says which do, older lists the
// webhooks not made for one library (old one-preset or all-libraries ones).
export interface ArrWebhookStatus {
  status: 'exists' | 'missing' | 'wrong_app' | 'error'; name: string; on_import: boolean; error: string
  libraries?: { id: string; name: string; has_hook: boolean }[]
  older?: { id: number; name: string }[]
}

export async function checkArrWebhook(instanceId: string, groupIds?: string[]): Promise<ArrWebhookStatus | null> {
  try {
    const q = groupIds?.length ? `?group_ids=${encodeURIComponent(groupIds.join(','))}` : ''
    const res = await fetch(`${getApiBase()}/api/arr/${encodeURIComponent(instanceId)}/webhook${q}`)
    if (!res.ok) return null
    return (await res.json()) as ArrWebhookStatus
  } catch {
    return null
  }
}

/** The line shown under an instance whose webhooks are already there. */
export function existingWebhookText(s: ArrWebhookStatus, app: string): string {
  const name = s.name ? ` ("${s.name}")` : ''
  return s.on_import
    ? `Already set up${name}`
    : `Already set up${name}, but "On Import" is off in ${app}, so new titles won't reach Simposter`
}

/** A Simposter webhook with the other app's address (v1.9.64): a Sonarr URL in
 *  Radarr, or the reverse. Its events can't be used. */
export function wrongAppWebhookText(s: ArrWebhookStatus, app: string): string {
  const other = app === 'Sonarr' ? 'Radarr' : 'Sonarr'
  const name = s.name ? ` "${s.name}"` : ''
  return `The Simposter webhook${name} in ${app} uses the ${other} address, so it doesn't work. `
    + `Delete it in ${app} and set it up again here, or change its URL to the ${app} one.`
}

/** Result of adding the per-library webhooks (POST /api/arr/{id}/webhook, v1.9.140). */
export interface ArrWebhookAdd {
  status: 'created' | 'exists' | 'partial' | 'error'; name: string
  created: string[]; exists: string[]; errors: string[]; error: string; older: { id: number; name: string }[]
}

/** One line for the result of adding the per-library webhooks. */
export function addResultText(d: ArrWebhookAdd): string {
  const q = (l: string[]) => l.map(n => `"${n}"`).join(', ')
  const parts: string[] = []
  if (d.created?.length) parts.push(`Added ${q(d.created)}`)
  if (d.exists?.length) parts.push(`${q(d.exists)} already there, left as is`)
  if (d.errors?.length) parts.push(`Not added: ${d.errors.join('; ')}`)
  return parts.join('. ') || d.error || 'Failed'
}

/** Remove Simposter webhooks by id; returns the names that couldn't be removed. */
export async function removeArrWebhooks(instanceId: string, hooks: { id: number; name: string }[]): Promise<string[]> {
  const failed: string[] = []
  for (const h of hooks) {
    try {
      const res = await fetch(`${getApiBase()}/api/arr/${encodeURIComponent(instanceId)}/webhooks/${h.id}`, { method: 'DELETE' })
      const data = await res.json().catch(() => ({}))
      if (!res.ok || data.status !== 'removed') failed.push(h.name)
    } catch { failed.push(h.name) }
  }
  return failed
}

type ArrLike = { id: string; type: string; name?: string; url?: string; enabled?: boolean }

/** host:port of a Radarr/Sonarr address, so two of them can be told apart
 *  (v1.9.145), with its path when it has one (behind a reverse proxy, v1.9.146). */
export function arrHost(url?: string): string {
  try {
    if (!url) return ''
    const u = new URL(url)
    const path = u.pathname.replace(/\/+$/, '')
    return u.host + path
  } catch { return url || '' }
}

/** "Radarr 4K (192.168.1.10:7878)": its name and address, as shown in lists (v1.9.145). */
export function arrDisplayName(inst: ArrLike): string {
  const app = inst.type === 'sonarr' ? 'Sonarr' : 'Radarr'
  const host = arrHost(inst.url)
  return `${inst.name || app}${host ? ` (${host})` : ''}${inst.enabled === false ? ', switched off' : ''}`
}

/** A library's arrInstanceId when it's unticked on every Radarr/Sonarr card
 *  (v1.9.156): it uses none. Matches the backend's arr_client.ARR_NONE. */
export const ARR_NONE = 'none'

/** The one Radarr (movie library) or Sonarr (TV library) a library uses
 *  (v1.9.145): its link while that one exists, else the first enabled one of
 *  its kind; "" when it was unticked everywhere (v1.9.156). Matches the
 *  backend's arr_client.library_arr_id. */
export function libraryArrId(group: { mediaType?: string; arrInstanceId?: string | null }, instances: ArrLike[]): string {
  if (group.arrInstanceId === ARR_NONE) return ''
  const want = group.mediaType === 'tv' ? 'sonarr' : 'radarr'
  const list = instances.filter(i => i.type === want)
  if (group.arrInstanceId && list.some(i => i.id === group.arrInstanceId)) return group.arrInstanceId
  return list.find(i => i.enabled !== false)?.id || ''
}

/** One row of a Radarr/Sonarr card's Libraries list (v1.9.156). */
export interface ArrLibraryRow {
  id: string
  name: string
  /** This library uses this Radarr/Sonarr. */
  on: boolean
  /** Name of the other one it uses now, or "". */
  other: string
}

/** The libraries a Radarr/Sonarr card lists as checkboxes (v1.9.156): every
 *  library of its kind (movies for Radarr, TV for Sonarr) that has a server
 *  library in it, ticked when it uses this one. */
export function arrLibraryRows(
  inst: ArrLike,
  groups: { id: string; name: string; mediaType?: string; members: unknown[]; arrInstanceId?: string | null }[],
  instances: ArrLike[],
): ArrLibraryRow[] {
  const media = inst.type === 'sonarr' ? 'tv' : 'movie'
  const app = inst.type === 'sonarr' ? 'Sonarr' : 'Radarr'
  return groups.filter(g => g.mediaType === media && g.members.length > 0).map(g => {
    const uses = libraryArrId(g, instances)
    const other = uses && uses !== inst.id ? instances.find(i => i.id === uses) : undefined
    return { id: String(g.id), name: g.name || String(g.id), on: uses === inst.id, other: other ? (other.name || app) : '' }
  })
}

/** The arrInstanceId a library gets when its box on a card is ticked (that
 *  card's id) or unticked ("none": it uses no Radarr/Sonarr), v1.9.156. */
export function arrLinkAfterTick(instId: string, ticked: boolean): string {
  return ticked ? instId : ARR_NONE
}
