// Brings each Radarr/Sonarr's Simposter webhooks in line with which libraries
// use it (one Radarr/Sonarr per library, v1.9.145). Used by the setup wizard
// after its Group settings step, and by Settings after a save that changes a
// library's Radarr/Sonarr (v1.9.146).
//
// Two passes: first every one adds the webhooks for its libraries; only when
// all of those went in are the webhooks of libraries now served by another
// one removed, so a library you move never ends up with none.
import { getApiBase } from './apiBase'
import { checkArrWebhook, removeArrWebhooks } from './arrWebhook'
import type { ArrInstance } from '@/stores/settings'

type Hook = { id: number; name: string }

export interface ArrSyncOptions {
  /** Kinds ('radarr' / 'sonarr') to sync. */
  types: string[]
  /** The Simposter address typed by the person, if any. */
  url?: string
  /** true: use url for every one; false: a Radarr/Sonarr that already has a
   *  Simposter webhook keeps its own address, url only fills the gaps. */
  urlEdited?: boolean
  /** Sync a kind only when one of that kind already has a Simposter webhook
   *  (Settings: never add webhooks nobody asked for). */
  onlyWhereInUse?: boolean
  /** Older webhooks ticked for removal, by instance id. Removed at the end,
   *  only those still listed as older then. */
  removeOlder?: Record<string, Hook[]>
}

export interface ArrSyncResult { added: number; removed: number; errors: string[] }

export async function syncLibraryWebhooks(instances: ArrInstance[], opts: ArrSyncOptions): Promise<ArrSyncResult> {
  const apiBase = getApiBase()
  const enc = (id: string) => encodeURIComponent(id)
  const appName = (inst: ArrInstance) => inst.name || (inst.type === 'radarr' ? 'Radarr' : 'Sonarr')
  const typed = /^https?:\/\//i.test(opts.url || '') ? opts.url!.trim() : ''
  // Switched-off ones are read too (their webhooks give the address), but only
  // enabled ones are changed.
  const all = instances.filter(i => i.url && opts.types.includes(i.type))
  const list = all.filter(i => i.enabled !== false)
  const out: ArrSyncResult = { added: 0, removed: 0, errors: [] }
  if (!list.length) return out

  const own: Record<string, string> = {}
  await Promise.all(all.map(async inst => {
    try {
      const r = await fetch(`${apiBase}/api/arr/${enc(inst.id)}/webhooks`)
      const d = await r.json().catch(() => ({}))
      own[inst.id] = ((d.webhooks || []) as { address?: string }[]).find(w => w.address)?.address || ''
    } catch { own[inst.id] = '' }
  }))
  const inUse = (type: string) => !opts.onlyWhereInUse || all.some(i => i.type === type && own[i.id])
  const baseFor = (inst: ArrInstance) => (opts.urlEdited && typed)
    || own[inst.id] || all.filter(i => i.type === inst.type).map(i => own[i.id]).find(Boolean)
    || Object.values(own).find(Boolean) || typed
  const todo = list.filter(i => inUse(i.type)).map(i => ({ inst: i, base: baseFor(i) })).filter(x => x.base)

  const post = async (inst: ArrInstance, base: string, prune: boolean) => {
    const r = await fetch(`${apiBase}/api/arr/${enc(inst.id)}/webhook`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ simposter_url: base, sync_only: true, prune_moved: prune }),
    })
    const d = await r.json().catch(() => ({}))
    if (!r.ok || d.status === 'error' || d.status === 'partial') {
      throw new Error(`${appName(inst)}: ${d.detail || d.error || `failed (${r.status})`}`)
    }
    return ((d.created || []) as string[]).length
  }
  const added = await Promise.allSettled(todo.map(x => post(x.inst, x.base, false)))
  out.added = added.reduce((n, x) => n + (x.status === 'fulfilled' ? (x.value || 0) : 0), 0)
  const failed = added.flatMap(x => x.status === 'rejected' ? [String((x.reason as Error)?.message || x.reason)] : [])
  if (failed.length) {
    out.errors.push(`Couldn't add the webhooks for the libraries (${failed.join('; ')}), so the old ones were kept. Settings → Media Servers can add them.`)
    return out
  }
  const pruned = await Promise.allSettled(todo.map(x => post(x.inst, x.base, true)))
  const failed2 = pruned.flatMap(x => x.status === 'rejected' ? [String((x.reason as Error)?.message || x.reason)] : [])
  if (failed2.length) out.errors.push(`Couldn't remove the moved webhooks (${failed2.join('; ')}). Settings → Media Servers lists them as older.`)

  // Older webhooks ticked for removal: read again now, since one may have
  // become a library's own webhook after the move (v1.9.146).
  const notRemoved: string[] = []
  for (const [id, ticked] of Object.entries(opts.removeOlder || {})) {
    if (!todo.some(x => x.inst.id === id) || !ticked.length) continue
    const now = new Set(((await checkArrWebhook(id))?.older || []).map(h => h.id))
    const still = ticked.filter(h => now.has(h.id))
    const bad = await removeArrWebhooks(id, still)
    out.removed += still.length - bad.length
    notRemoved.push(...bad)
  }
  if (notRemoved.length) out.errors.push(`Couldn't remove ${notRemoved.map(n => `"${n}"`).join(', ')}. Settings → Media Servers lists ${notRemoved.length === 1 ? 'it' : 'them'} as older.`)
  return out
}

/** One line for a notification after a sync, or "" when nothing changed. */
export function syncResultText(r: ArrSyncResult): string {
  return [r.added ? `Added ${r.added} library webhook${r.added === 1 ? '' : 's'} to Radarr/Sonarr` : '',
    r.removed ? `removed ${r.removed} older one${r.removed === 1 ? '' : 's'}` : ''].filter(Boolean).join(', ')
}
