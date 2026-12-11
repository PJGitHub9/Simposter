// Read only: is a Simposter webhook already in this Radarr/Sonarr? (GET /api/arr/{id}/webhook)
import { getApiBase } from './apiBase'

export interface ArrWebhookStatus { status: 'exists' | 'missing' | 'error'; name: string; on_import: boolean; error: string }

export async function checkArrWebhook(instanceId: string): Promise<ArrWebhookStatus | null> {
  try {
    const res = await fetch(`${getApiBase()}/api/arr/${encodeURIComponent(instanceId)}/webhook`)
    if (!res.ok) return null
    return (await res.json()) as ArrWebhookStatus
  } catch {
    return null
  }
}

/** The line shown under an instance whose webhook is already there. */
export function existingWebhookText(s: ArrWebhookStatus, app: string): string {
  const name = s.name ? ` ("${s.name}")` : ''
  return s.on_import
    ? `Already set up${name}`
    : `Already set up${name}, but "On Import" is off in ${app}, so new titles won't reach Simposter`
}
