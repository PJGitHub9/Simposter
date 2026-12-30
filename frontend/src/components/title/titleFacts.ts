// What each server copy of a title got (GET /api/title-facts, local database only).
import { getApiBase } from '@/services/apiBase'

export interface CopyFacts {
  server_id: string
  rating_key: string
  sent: { action: string; source: string; preset: string | null; at: string | null } | null
  failed: { at: string | null; error: string } | null
  tracked: boolean
  changed_at: string | null
  overlays: string | null
  refreshable: boolean
  retry: boolean
  shares_with?: string[]     // Silo: other libraries that show the same art
  sent_via?: string | null   // the last send went through that library
}

export async function getTitleFacts(copies: { server_id: string; rating_key: string }[]): Promise<CopyFacts[]> {
  const q = new URLSearchParams()
  for (const c of copies) q.append('copy', `${c.server_id}:${c.rating_key}`)
  const res = await fetch(`${getApiBase()}/api/title-facts?${q}`)
  if (!res.ok) throw new Error(res.statusText)
  return (await res.json()).copies || []
}
