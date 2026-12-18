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
