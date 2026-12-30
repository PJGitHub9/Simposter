// First-run setup (full screen, four steps): what the steps share. A new
// install saves as it goes (servers, libraries, keys), as the old wizard did;
// a re-run (Settings, Run Startup Wizard) writes nothing until the end, so
// Cancel changes nothing.
import { computed, reactive, ref, type Ref } from 'vue'
import { useSettingsStore, type LibraryGroup, type MediaServerEntry } from '@/stores/settings'
import { mediaServerId } from '@/services/mediaServerId'
import { keyNeedsReentry, sameOrigin } from '@/services/serverOrigin'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { getApiBase } from '@/services/apiBase'
import { proposeGroups, finalizeGroups, groupsChanged, memberKey, type LibCandidate } from './groupProposals'

export type ServerType = 'plex' | 'jellyfin' | 'emby' | 'silo'
export type Section = { key: string; title: string; type: string }
export interface ServerForm {
  type: ServerType
  wanted: boolean
  url: string
  key: string
  pin: string
  testing: boolean
  ok: boolean
  error: string
  sections: Section[]
  saved: { id: string; url: string } | null
}
export const SERVER_NAMES: Record<ServerType, string> = { plex: 'Plex', jellyfin: 'Jellyfin', emby: 'Emby', silo: 'Silo' }
const WIZARD_GROUPS_KEY = 'simposter-onboarding-groups'

export function useSetupState() {
  const settings = useSettingsStore()
  const apiBase = getApiBase()
  // True only when the setup is opened again on an install that finished it.
  const isRerun = settings.onboardingCompleted.value

  const form = (type: ServerType): ServerForm => ({
    type, wanted: false, url: '', key: '', pin: '', testing: false, ok: false, error: '', sections: [], saved: null,
  })
  const servers = reactive<Record<ServerType, ServerForm>>({
    plex: form('plex'), jellyfin: form('jellyfin'), emby: form('emby'), silo: form('silo'),
  })
  const noServer = ref(false)
  const siloThumbAsBackdrop = ref(false)

  // Start from what's saved. Saved keys come back masked; a test sends the
  // saved server's id so Simposter uses the stored key.
  const plex = settings.plex.value
  servers.plex.url = plex.url || ''
  servers.plex.key = plex.token || ''
  servers.plex.wanted = !!plex.url || (!isRerun && !settings.mediaServers.value.length)
  for (const type of ['jellyfin', 'emby', 'silo'] as const) {
    const s = settings.mediaServers.value.find(x => x.type === type)
    if (!s) continue
    Object.assign(servers[type], { wanted: true, url: s.url, key: s.apiKey || '', pin: s.pin || '', saved: { id: s.id, url: s.url } })
    if (type === 'silo') siloThumbAsBackdrop.value = !!s.thumbArtAsBackdrop
  }

  const serverIdOf = (f: ServerForm) => f.type === 'plex' ? 'plex-1'
    : f.saved && sameOrigin(f.url, f.saved.url) ? f.saved.id : mediaServerId(f.type, f.url)

  const onUrlInput = (f: ServerForm) => {
    f.ok = false
    if (f.saved && keyNeedsReentry(f.url, f.key, f.saved.url)) f.key = ''
    if (f.saved && f.pin && keyNeedsReentry(f.url, f.pin, f.saved.url)) f.pin = ''
  }

  const testServer = async (f: ServerForm) => {
    f.testing = true
    f.error = ''
    f.ok = false
    f.sections = []
    try {
      let data: any
      if (f.type === 'plex') {
        const q = new URLSearchParams({ plex_url: f.url, plex_token: f.key })
        data = await (await fetch(`${apiBase}/api/test-plex-connection?${q}`)).json()
        data.connected = data.status === 'ok'
      } else {
        const same = !!f.saved && sameOrigin(f.url, f.saved.url)
        const res = await fetch(`${apiBase}/api/media-server/test-connection`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ type: f.type, url: f.url.trim(), apiKey: f.key.trim(), pin: f.pin.trim() || undefined, server_id: same ? f.saved!.id : undefined }),
        })
        data = await res.json()
      }
      if (data.connected) {
        f.ok = true
        f.sections = (data.sections || []).map((s: Section) => ({ ...s, key: String(s.key) }))
      } else {
        f.error = data.error === 'Connection Error' ? "Couldn't reach it. Check the address and port, and that the server is running."
          : data.error || data.message || "Couldn't connect. Check the address and key."
      }
    } catch (e) {
      f.error = e instanceof Error ? e.message : "Couldn't connect"
    } finally {
      f.testing = false
    }
  }

  const connected = computed(() => (Object.values(servers) as ServerForm[]).filter(f => f.wanted && f.ok))
  const untested = () => (Object.values(servers) as ServerForm[])
    .filter(f => f.wanted && !f.ok && f.url.trim() && f.key.trim())
  const serverName = (id: string) => mediaServerLabel(id, settings.mediaServers.value)

  const serverEntry = (f: ServerForm): MediaServerEntry => {
    const e: MediaServerEntry = { id: serverIdOf(f), type: f.type as MediaServerEntry['type'], url: f.url.trim(), apiKey: f.key.trim(), enabled: true }
    if (f.pin.trim()) e.pin = f.pin.trim()
    if (f.type === 'silo') e.thumbArtAsBackdrop = siloThumbAsBackdrop.value
    return e
  }
  /** Put the tested Jellyfin/Emby/Silo servers into the store (not saved here). */
  const applyMediaServers = (): boolean => {
    const add = connected.value.filter(f => f.type !== 'plex').map(serverEntry)
    if (!add.length) return false
    const before = JSON.stringify(settings.mediaServers.value)
    const next = [...settings.mediaServers.value]
    for (const e of add) {
      const i = next.findIndex(s => s.id === e.id)
      if (i >= 0) next[i] = { ...next[i], ...e }
      else next.push(e)
    }
    settings.mediaServers.value = next
    return JSON.stringify(next) !== before
  }

  // ── Libraries ──
  const selected = ref<Set<string>>(new Set())  // "serverId:libraryId"
  const candidates = computed<(LibCandidate & { server: ServerType })[]>(() => connected.value.flatMap(f =>
    f.sections.filter(s => s.type === 'movie' || s.type === 'show').map(s => ({
      server: f.type, serverId: serverIdOf(f), libraryId: s.key, libraryName: s.title,
      mediaType: (s.type === 'movie' ? 'movie' : 'tv') as 'movie' | 'tv',
    }))))
  const picked = computed(() => candidates.value.filter(c => selected.value.has(memberKey(c))))

  let selectionFor = ''
  const initSelection = () => {
    const key = candidates.value.map(memberKey).sort().join('|')
    if (key === selectionFor) return
    selectionFor = key
    // A re-run starts from the libraries already added, not every one.
    const mapped = new Set([
      ...[...(settings.plex.value.libraryMappings || []), ...(settings.plex.value.tvShowLibraryMappings || [])].map(m => `plex-1:${m.id}`),
      ...settings.libraryGroups.value.flatMap(g => g.members.map(memberKey)),
    ])
    selected.value = new Set(candidates.value.map(memberKey).filter(k => !isRerun || !mapped.size || mapped.has(k)))
  }
  const toggleLibrary = (key: string) => {
    const next = new Set(selected.value)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    selected.value = next
  }

  const withExisting = (m: { id: string; title: string; displayName: string }, existing: any[] | undefined) => {
    const prev = (existing || []).find((e: any) => String(e?.id) === m.id)
    return prev ? { ...prev, ...m, displayName: prev.displayName || m.displayName } : m
  }
  /** Put Plex's address and picked libraries into the store. Only when Plex
   *  was connected: empty lists would wipe the libraries already added. */
  const applyPlex = (): boolean => {
    const f = servers.plex
    if (!f.wanted || !f.ok) return false
    const before = JSON.stringify(settings.plex.value)
    const maps = (type: 'movie' | 'tv') => picked.value.filter(c => c.server === 'plex' && c.mediaType === type)
      .map(c => ({ id: c.libraryId, title: c.libraryName, displayName: c.libraryName }))
    const movie = maps('movie'), tv = maps('tv')
    const old = settings.plex.value
    const movieMaps = movie.map(m => withExisting(m, old.libraryMappings))
    const tvMaps = tv.map(m => withExisting(m, old.tvShowLibraryMappings))
    const ids = (l: any[] | undefined) => (l || []).map(m => String(m.id)).sort().join()
    if (isRerun && f.url === old.url && f.key === old.token
      && ids(movieMaps) === ids(old.libraryMappings) && ids(tvMaps) === ids(old.tvShowLibraryMappings)) return false
    settings.plex.value = {
      ...old, url: f.url, token: f.key,
      movieLibraryName: movie[0]?.title || '', movieLibraryNames: movie.map(m => m.title), libraryMappings: movieMaps,
      tvShowLibraryName: tv[0]?.title || '', tvShowLibraryNames: tv.map(m => m.title), tvShowLibraryMappings: tvMaps,
    }
    return JSON.stringify(settings.plex.value) !== before
  }

  // ── Library groups ──
  // Groups saved by this run stay editable after going Back; kept in the
  // browser until setup is finished so a half-done first run tidies them up.
  const loadWizardGroups = (): Set<string> => {
    if (isRerun) return new Set()
    try {
      const ids = JSON.parse(localStorage.getItem(WIZARD_GROUPS_KEY) || '[]')
      const known = new Set(settings.libraryGroups.value.map(g => g.id))
      return new Set((Array.isArray(ids) ? ids : []).filter((id: unknown) => typeof id === 'string' && known.has(id)))
    } catch { return new Set() }
  }
  let wizardGroupIds = loadWizardGroups()
  const groupDraft = ref<LibraryGroup[]>([])
  const groupExistingIds = ref<string[]>([])
  const groupLockedMembers = ref<string[]>([])
  let groupDraftFor = ''
  const buildGroupDraft = () => {
    const saved = settings.libraryGroups.value.filter(g => !wizardGroupIds.has(g.id))
    const found = picked.value
    const keys = new Set(found.map(memberKey))
    const madeFor = [...keys].sort().join('|')
    if (groupDraft.value.length && groupDraftFor === madeFor) return
    groupDraftFor = madeFor
    const shown = saved.filter(g => isRerun || g.members.some(m => keys.has(memberKey(m))))
    groupExistingIds.value = shown.map(g => g.id)
    groupLockedMembers.value = shown.flatMap(g => g.members.map(memberKey))
    const kept = (JSON.parse(JSON.stringify(settings.libraryGroups.value.filter(g => wizardGroupIds.has(g.id)))) as LibraryGroup[])
      .map(g => ({ ...g, members: g.members.filter(m => keys.has(memberKey(m))) }))
      .filter(g => g.members.length > 0)
    groupDraft.value = [
      ...JSON.parse(JSON.stringify(shown)) as LibraryGroup[],
      ...kept,
      ...proposeGroups(found, [...saved, ...kept]),
    ]
  }
  /** The draft put into the store (not saved here). */
  const applyGroups = (): boolean => {
    const all = settings.libraryGroups.value
    const before = all.filter(g => wizardGroupIds.has(g.id))
    const saved = all.filter(g => !wizardGroupIds.has(g.id))
    const shownIds = new Set(groupExistingIds.value)
    const shown = saved.filter(g => shownIds.has(g.id))
    const final = finalizeGroups(groupDraft.value, shown)
    const created = final.filter(g => !shownIds.has(g.id))
    groupDraftFor = ''
    if (!groupsChanged(final, [...shown, ...before])) return false
    const byId = new Map(final.map(g => [g.id, g]))
    settings.libraryGroups.value = [...saved.map(g => byId.get(g.id) || g), ...created]
    wizardGroupIds = new Set(created.map(g => g.id))
    try {
      if (isRerun || !wizardGroupIds.size) localStorage.removeItem(WIZARD_GROUPS_KEY)
      else localStorage.setItem(WIZARD_GROUPS_KEY, JSON.stringify([...wizardGroupIds]))
    } catch { /* private mode */ }
    return true
  }
  const forgetWizardGroups = () => { try { localStorage.removeItem(WIZARD_GROUPS_KEY) } catch { /* ignore */ } }

  // ── API keys ──
  const keys = reactive({
    tmdb: settings.tmdb.value.apiKey || '',
    tvdb: settings.tvdb.value.apiKey || '',
    fanart: settings.fanart.value.apiKey || '',
  })
  const applyKeys = (): boolean => {
    const changed = keys.tmdb.trim() !== (settings.tmdb.value.apiKey || '')
      || keys.tvdb.trim() !== (settings.tvdb.value.apiKey || '')
      || keys.fanart.trim() !== (settings.fanart.value.apiKey || '')
    if (changed) {
      settings.tmdb.value = { apiKey: keys.tmdb.trim() }
      settings.tvdb.value = { ...settings.tvdb.value, apiKey: keys.tvdb.trim() }
      settings.fanart.value = { apiKey: keys.fanart.trim() }
    }
    return changed
  }

  // ── Initial scans (new install only; queued on the server) ──
  let scansStarted = false
  const startInitialScans = () => {
    if (isRerun || scansStarted || !picked.value.length) return
    scansStarted = true
    const libraries = picked.value.filter(c => c.server !== 'plex')
      .map(c => ({ server_id: c.serverId, library_id: c.libraryId, media_type: c.mediaType, library_name: c.libraryName || c.libraryId }))
    void fetch(`${apiBase}/api/media-server/initial-scans`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ plex: servers.plex.wanted && servers.plex.ok, libraries }),
    }).catch(() => { /* the scheduled scan picks them up */ })
  }

  // ── Starter presets ──
  const presetsImported = ref(false)
  const presetsError = ref('')
  const importPresets = async () => {
    if (presetsImported.value) return
    presetsError.value = ''
    try {
      const res = await fetch(`${apiBase}/api/presets/default-template?refresh=true`)
      if (!res.ok) throw new Error("Couldn't download the starter designs")
      // keep_existing: a re-run doesn't reset starter designs you edited.
      const imp = await fetch(`${apiBase}/api/presets/import?keep_existing=1`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(await res.json()),
      })
      if (!imp.ok) throw new Error("Couldn't import the starter designs")
      presetsImported.value = true
    } catch (e) {
      presetsError.value = e instanceof Error ? e.message : 'Import failed'
    }
  }

  return {
    settings, apiBase, isRerun, servers, noServer, siloThumbAsBackdrop, serverIdOf, onUrlInput, testServer,
    connected, untested, serverName, applyMediaServers, selected, candidates, picked, initSelection, toggleLibrary,
    applyPlex, groupDraft, groupExistingIds, groupLockedMembers, buildGroupDraft, applyGroups, forgetWizardGroups,
    keys, applyKeys, startInitialScans, presetsImported: presetsImported as Ref<boolean>, presetsError, importPresets,
  }
}
export type SetupState = ReturnType<typeof useSetupState>
