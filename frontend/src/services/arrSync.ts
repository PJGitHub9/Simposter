// Brings each Radarr/Sonarr's Simposter webhooks in line with which libraries
// use it (one Radarr/Sonarr per library, v1.9.145). Used by the setup wizard
// after its Group settings step, and by Settings after a save that changes a
// library's Radarr/Sonarr (v1.9.146; ticked on the Radarr/Sonarr card since
// v1.9.156). A library unticked everywhere loses its webhook in the prune pass.
//
// Two passes: first every one adds the webhooks for its libraries; the
// webhooks of libraries now served by another one are removed only when every
// one of that kind added its new ones, so a library you move never ends up
// with none. One that fails keeps its older webhooks; the rest switch over
// (v1.9.155).
import { getApiBase } from './apiBase'
import { checkArrWebhook, libraryArrId, listNames, noPresetText, presetsCopiedText, removeArrWebhooks } from './arrWebhook'
import { applyCopiedPresets, type CopiedPreset } from './libraryPresets'
import type { ArrInstance, LibraryGroup } from '@/stores/settings'

type Hook = { id: number; name: string }

/** What a Radarr & Sonarr step (wizard or tour) asked for, from ArrStep.hooked(). */
export interface ArrHooked {
  types: string[]
  url: string
  urlEdited?: boolean
  removeOlder?: Record<string, Hook[]>
}

/** Each library's Radarr/Sonarr right now, by library id (taken before the
 *  step that writes the links saves, to see which libraries moved). */
export function arrLinksNow(groups: LibraryGroup[], instances: ArrInstance[]): Map<string, string> {
  return new Map(groups.filter(g => g.members.length)
    .map(g => [String(g.id), libraryArrId(g, instances)] as [string, string]))
}

/** The sync a Radarr & Sonarr step asked for, once the links are saved
 *  (v1.9.157: shared by the setup wizard and the Simposter v2 tour). With the
 *  webhook box ticked: add every library's webhook. With it off (v1.9.148):
 *  nothing new, but a library moved to another Radarr/Sonarr takes its
 *  existing webhook along. null: nothing to do. */
export function librarySyncOptions(hooked: ArrHooked, groups: LibraryGroup[], instances: ArrInstance[],
  before: Map<string, string>): ArrSyncOptions | null {
  if (hooked.types.length) {
    return { types: hooked.types, url: hooked.url, urlEdited: hooked.urlEdited, removeOlder: hooked.removeOlder }
  }
  const changed = groups.filter(g => g.members.length
    && before.has(String(g.id)) && libraryArrId(g, instances) !== before.get(String(g.id)))
  if (!changed.length) return null
  return {
    types: [...new Set(changed.map(g => (g.mediaType === 'tv' ? 'sonarr' : 'radarr')))],
    onlyWhereInUse: true, groupIds: changed.map(g => String(g.id)),
  }
}

/** One line per reason (v1.9.157): libraries that failed the same way are
 *  named together, so a long reason isn't repeated for every library. */
export function groupReasons(errors: string[]): string {
  const byReason = new Map<string, string[]>()
  for (const e of errors) {
    const i = e.indexOf(': ')
    const [who, why] = i > 0 ? [e.slice(0, i), e.slice(i + 2)] : ['', e]
    const list = byReason.get(why) || []
    if (who) list.push(who)
    byReason.set(why, list)
  }
  return [...byReason].map(([why, who]) => (who.length ? `${listNames(who)}: ${why}` : why)).join('; ')
}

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
  /** Only these libraries (v1.9.148: Settings and the wizard with the tick
   *  off sync just the libraries whose Radarr/Sonarr changed). */
  groupIds?: string[]
}

export interface ArrSyncResult {
  added: number
  /** Older webhooks removed (ticked in the wizard). */
  removed: number
  /** Webhooks removed from a Radarr/Sonarr a library no longer uses. */
  moved: number
  /** Webhooks pointed at the edited address. */
  updated: number
  /** Radarr/Sonarr names where nothing was added because an older webhook for
   *  every library is still there (adding would send each title twice). */
  covered: string[]
  /** Libraries given their older webhook's preset (v1.9.165). */
  presets: CopiedPreset[]
  /** Libraries with a webhook but no design preset to draw with (v1.9.165). */
  noPreset: string[]
  errors: string[]
}

/** The Simposter address as typed, with http:// added when it has no scheme
 *  ("192.168.1.5:8003" works); "" when it isn't an address (v1.9.148). */
export function normalizeAddress(raw: string): string {
  const t = String(raw || '').trim()
  if (!t) return ''
  const withScheme = /^[a-z][a-z0-9+.-]*:\/\//i.test(t) ? t : `http://${t}`
  try {
    const u = new URL(withScheme)
    if (!/^https?:$/.test(u.protocol) || !u.hostname) return ''
    return withScheme.replace(/\/+$/, '')
  } catch { return '' }
}

export async function syncLibraryWebhooks(instances: ArrInstance[], opts: ArrSyncOptions): Promise<ArrSyncResult> {
  const apiBase = getApiBase()
  const enc = (id: string) => encodeURIComponent(id)
  const appName = (inst: ArrInstance) => inst.name || (inst.type === 'radarr' ? 'Radarr' : 'Sonarr')
  const typed = normalizeAddress(opts.url || '')
  // Switched-off ones are read too (their webhooks give the address), but only
  // enabled ones are changed.
  const all = instances.filter(i => i.url && opts.types.includes(i.type))
  const list = all.filter(i => i.enabled !== false)
  const out: ArrSyncResult = { added: 0, removed: 0, moved: 0, updated: 0, covered: [], presets: [], noPreset: [], errors: [] }
  if (!list.length) return out
  if (opts.url?.trim() && !typed) {
    out.errors.push(`"${opts.url.trim()}" isn't a Simposter address (like http://192.168.1.5:8003), so no webhooks were added.`)
    return out
  }

  const own: Record<string, string> = {}
  await Promise.all(all.map(async inst => {
    try {
      const r = await fetch(`${apiBase}/api/arr/${enc(inst.id)}/webhooks`)
      const d = await r.json().catch(() => ({}))
      own[inst.id] = ((d.webhooks || []) as { address?: string }[]).find(w => w.address)?.address || ''
    } catch { own[inst.id] = '' }
  }))
  const inUse = (type: string) => !opts.onlyWhereInUse || all.some(i => i.type === type && own[i.id])
  // Edited: the typed address everywhere. Otherwise its own, then its kind's,
  // then the address shown in the field, then any other one (v1.9.148).
  const baseFor = (inst: ArrInstance) => (opts.urlEdited && typed)
    || own[inst.id] || all.filter(i => i.type === inst.type).map(i => own[i.id]).find(Boolean)
    || typed || Object.values(own).find(Boolean) || ''
  const todo = list.filter(i => inUse(i.type)).map(i => ({ inst: i, base: baseFor(i) })).filter(x => x.base)
  // v1.9.155: no address anywhere (nothing typed, no webhook to copy one
  // from) used to add nothing without a word.
  const noAddress = list.filter(i => inUse(i.type) && !baseFor(i)).map(appName)
  if (noAddress.length) {
    out.errors.push(`No Simposter address to give ${listNames(noAddress)}, so no webhooks were added there. Type the address (like http://simposter:8003) and save again, or add them in Settings → Media Servers.`)
  }

  const post = async (inst: ArrInstance, base: string, prune: boolean) => {
    const r = await fetch(`${apiBase}/api/arr/${enc(inst.id)}/webhook`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        simposter_url: base, sync_only: true, prune_moved: prune,
        ...(opts.groupIds ? { group_ids: opts.groupIds } : {}),
        // Never beside an older all-libraries webhook unless it's being removed.
        replacing_ids: (opts.removeOlder?.[inst.id] || []).map(h => h.id),
        update_address: !prune && !!(opts.urlEdited && typed),
      }),
    })
    const d = await r.json().catch(() => ({}))
    if (d.presets_copied?.length) {
      out.presets.push(...d.presets_copied)
      applyCopiedPresets(d.presets_copied)
    }
    if (!prune && d.no_preset?.length) out.noPreset.push(...d.no_preset)
    if (!r.ok || d.status === 'error' || d.status === 'partial') {
      const why = Array.isArray(d.errors) && d.errors.length ? groupReasons(d.errors as string[]) : (d.detail || d.error || `failed (${r.status})`)
      throw new Error(`${appName(inst)}: ${why}`)
    }
    if (!prune && (d.covered_by || []).length) out.covered.push(appName(inst))
    if (!prune) out.updated += ((d.updated || []) as string[]).length
    return ((prune ? d.moved : d.created) || []).length as number
  }
  const added = await Promise.allSettled(todo.map(x => post(x.inst, x.base, false)))
  out.added = added.reduce((n, x) => n + (x.status === 'fulfilled' ? (x.value || 0) : 0), 0)
  const failed = added.flatMap(x => x.status === 'rejected' ? [String((x.reason as Error)?.message || x.reason)] : [])
  // v1.9.155: one that fails no longer stops the rest. The ones that took
  // their library webhooks still switch over (older ones removed); the one
  // that failed keeps its older webhooks. Webhooks of libraries that moved
  // are only removed when every Radarr (or every Sonarr) took its new ones,
  // so a moved library never ends up with none.
  const okIds = new Set(todo.filter((_, i) => added[i]!.status === 'fulfilled').map(x => x.inst.id))
  const failedNames = todo.filter(x => !okIds.has(x.inst.id)).map(x => appName(x.inst))
  if (failed.length) {
    // v1.9.157: "keeps its older webhooks" only where it has some.
    const hadOwn = todo.filter(x => !okIds.has(x.inst.id) && own[x.inst.id]).map(x => appName(x.inst))
    const kept = hadOwn.length ? ` ${listNames(hadOwn)} ${hadOwn.length === 1 ? 'keeps its' : 'keep their'} older webhooks.` : ''
    out.errors.push(`Couldn't add the library webhooks in ${listNames(failedNames)}. ${failed.map(f => (failedNames.length === 1 && f.startsWith(`${failedNames[0]}: `) ? f.slice(failedNames[0]!.length + 2) : f)).map(f => (/[.!?]$/.test(f) ? f : `${f}.`)).join(' ')}${kept}${okIds.size ? ' The others were switched over.' : ''} Settings → Media Servers can add them.`)
  }
  const typeOk = (type: string) => todo.every(x => x.inst.type !== type || okIds.has(x.inst.id))
  const pruneList = todo.filter(x => okIds.has(x.inst.id) && typeOk(x.inst.type))
  const pruned = await Promise.allSettled(pruneList.map(x => post(x.inst, x.base, true)))
  out.moved = pruned.reduce((n, x) => n + (x.status === 'fulfilled' ? (x.value || 0) : 0), 0)
  const failed2 = pruned.flatMap(x => x.status === 'rejected' ? [String((x.reason as Error)?.message || x.reason)] : [])
  if (failed2.length) out.errors.push(`Couldn't remove the moved webhooks (${failed2.join('; ')}). Settings → Media Servers lists them as older.`)

  // Older webhooks ticked for removal: read again now, since one may have
  // become a library's own webhook after the move (v1.9.146).
  const notRemoved: string[] = []
  for (const [id, ticked] of Object.entries(opts.removeOlder || {})) {
    if (!okIds.has(id) || !ticked.length) continue
    const now = new Set(((await checkArrWebhook(id))?.older || []).map(h => h.id))
    const still = ticked.filter(h => now.has(h.id))
    const bad = await removeArrWebhooks(id, still, out.presets)
    out.removed += still.length - bad.length
    notRemoved.push(...bad)
  }
  if (notRemoved.length) out.errors.push(`Couldn't remove ${notRemoved.map(n => `"${n}"`).join(', ')}. Settings → Media Servers lists ${notRemoved.length === 1 ? 'it' : 'them'} as older.`)
  // v1.9.156: the webhook lists on the Radarr/Sonarr cards read themselves again.
  try { window.dispatchEvent(new CustomEvent('simposter-arr-webhooks-synced')) } catch { /* no window */ }
  return out
}

export { listNames }

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** One line for a notification after a sync, or "" when nothing changed (v1.9.148:
 *  says what happened, added, moved away, updated or removed). */
export function syncResultText(r: ArrSyncResult): string {
  const parts = [
    r.added ? `added ${plural(r.added, 'library webhook', 'library webhooks')}` : '',
    r.moved ? `removed ${plural(r.moved, 'webhook', 'webhooks')} for libraries that moved` : '',
    r.updated ? `pointed ${plural(r.updated, 'webhook', 'webhooks')} at the new address` : '',
    r.removed ? `removed ${plural(r.removed, 'older webhook', 'older webhooks')}` : '',
  ].filter(Boolean)
  if (!parts.length) return ''
  const text = `Radarr/Sonarr: ${parts.join(', ')}`
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** What a sync did, as full sentences: what changed, the webhooks left as they
 *  were, and the presets copied (v1.9.165). */
export function syncSentences(r: ArrSyncResult): string[] {
  const done = syncResultText(r)
  return [done && `${done}.`, coveredText(r), presetsCopiedText(r.presets)].filter(Boolean)
}

/** The warning for libraries whose webhook has no design preset to draw with. */
export function syncNoPresetText(r: ArrSyncResult): string {
  return noPresetText(r.noPreset)
}

/** The note for Radarr/Sonarr that kept an older webhook for every library. */
export function coveredText(r: ArrSyncResult): string {
  if (!r.covered.length) return ''
  // v1.9.157: "A, B and C" and agreement for one or several.
  const names = [...new Set(r.covered)]
  const one = names.length === 1
  return `${listNames(names)} still ${one ? 'has an older webhook' : 'each have an older webhook'} for every library, so no library webhooks were added next to ${one ? 'it' : 'them'} (each title would be sent twice). Settings → Media Servers can replace ${one ? 'it' : 'them'} with one per library.`
}
