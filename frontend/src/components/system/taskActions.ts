// Running and saving a task, through the same endpoints and settings keys the
// task's own page uses.
import { getApiBase } from '@/services/apiBase'
import { confirmDialog } from '@/composables/useConfirm'
import { useSettingsStore } from '@/stores/settings'
import { useActivity } from '@/stores/activity'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import type { Task } from './schedule'

export async function call(path: string, body?: unknown, method = 'POST'): Promise<any> {
  const res = await fetch(`${getApiBase()}${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((typeof data.detail === 'string' && data.detail) || `Request failed (${res.status})`)
  return data
}

export const taskName = (t: Task) => (t.library ? `${t.task}, ${t.library.name}` : t.task)

export interface RunOptions { scope?: 'all' | 'posters' | 'cards' | 'thumbs'; checkOnly?: boolean; full?: boolean }

function sendMessage(t: Task, o: RunOptions): string {
  switch (t.kind) {
    case 'overlay': {
      const what = o.scope === 'posters' ? 'posters' : o.scope === 'cards' ? 'title cards' : o.scope === 'thumbs' ? 'thumb art' : 'art'
      return `Checks this library's ${what} with overlays. Only titles whose overlays would look different are sent again.`
    }
    case 'sync': return 'Scans for new and removed titles. New titles in libraries with automatic posters on get a poster made and sent.'
    case 'mediux': return 'Looks for new and changed pieces in the MediUX sets you follow, and sends them.'
    case 'mirror': return 'Copies changed artwork from the main server to the other servers.'
    case 'kometa': return 'Reads the file again. If an overlay changed, the posters that use it are sent again.'
    case 'import': return 'Reads the file again and applies new or changed posters, unless the file is set to ask first.'
    default: return ''
  }
}

function serversOf(t: Task): string[] | undefined {
  const members = t.data.members as { serverId: string }[] | undefined
  if (!members?.length) return undefined
  const settings = useSettingsStore()
  return [...new Set(members.map(m => mediaServerLabel(m.serverId, settings.mediaServers.value)))]
}

/** Returns false when cancelled; throws with a plain message when it couldn't start. */
export async function runTask(t: Task, o: RunOptions = {}): Promise<boolean> {
  if (t.sends && !o.checkOnly) {
    const ok = await confirmDialog({
      title: `Run ${taskName(t)} now?`,
      message: sendMessage(t, o),
      confirmLabel: 'Run now',
      impact: { servers: serversOf(t) },
    })
    if (!ok) return false
  }
  const d = t.data
  const activity = useActivity()
  switch (t.kind) {
    case 'sync': {
      // Each request answers when its library is scanned, so don't wait here.
      const calls = d.calls as { server_id: string; library_id: string | null; media_type?: string; library_name?: string }[]
      void (async () => {
        for (const c of calls) {
          const q = new URLSearchParams()
          if (c.library_id) q.set('library_id', c.library_id)
          if (c.server_id === 'plex-1') await call(`/api/scan-library?${q}`)
          else {
            q.set('media_type', c.media_type || 'movie')
            q.set('library_name', c.library_name || c.library_id || '')
            await call(`/api/media-server/${encodeURIComponent(c.server_id)}/scan?${q}`)
          }
        }
      })().catch(e => activity.track('Library sync', Promise.reject(e)).catch(() => {}))
      break
    }
    case 'overlay':
      await call('/api/overlay-refresh/run', { group_id: d.group_id, apply: !o.checkOnly, scope: o.scope || 'all' })
      break
    case 'data': await call('/api/overlay-refresh/data-refresh/now'); break
    case 'mediux': {
      const r = await call(`/api/mediux-follow/check?full=${!!o.full}`)
      if (!r.started) throw new Error(r.reason === 'off' ? 'MediUX is switched off' : 'A check is already running')
      break
    }
    case 'boxsets':
      await call('/api/mediux-boxsets/scan', { server_id: d.server_id, library_id: d.library_id, media_type: d.media_type })
      break
    case 'mirror':
      await call('/api/media-mirror/run', { server_id: d.server_id, library_id: d.library_id, media_type: d.media_type })
      break
    case 'kometa': await call(`/api/live-kometa-files/${encodeURIComponent(d.id)}/sync?force=true`); break
    case 'import': await call(`/api/poster-import/files/${encodeURIComponent(d.id)}/sync?force=false&approve=false`); break
  }
  activity.kick()
  return true
}

/** Change settings that are only saved with all the others (Settings page keys). */
export async function saveSettings(change: (s: ReturnType<typeof useSettingsStore>) => void) {
  const settings = useSettingsStore()
  // Fresh values first, so nothing saved elsewhere is put back.
  await settings.load()
  if (settings.error.value) throw new Error(settings.error.value)
  change(settings)
  await settings.save()
  if (settings.error.value) throw new Error(settings.error.value)
}
