// v1.9.139: the last version whose What's new was seen, kept on the server so
// every browser agrees (it used to be per browser, in localStorage only).
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'

export const LAST_SEEN_KEY = 'simposter-last-seen-version'

export function compareVersions(a: string, b: string): number {
  const parts = (v: string) => v.replace(/^v/i, '').split('.').map((n) => parseInt(n, 10) || 0)
  const [pa, pb] = [parts(a), parts(b)]
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const diff = (pa[i] || 0) - (pb[i] || 0)
    if (diff !== 0) return diff
  }
  return 0
}

/** The newer of the server's and this browser's last seen version. */
export function lastSeenVersion(): string | null {
  const settings = useSettingsStore()
  let local: string | null = null
  try { local = localStorage.getItem(LAST_SEEN_KEY) } catch { /* ignore */ }
  const server = settings.lastSeenVersion.value
  if (!server) return local
  if (!local) return server
  return compareVersions(server, local) >= 0 ? server : local
}

/** Remember `version` as seen, here and on the server (never moves backwards). */
export async function markVersionSeen(version: string): Promise<void> {
  try { localStorage.setItem(LAST_SEEN_KEY, version) } catch { /* ignore */ }
  const settings = useSettingsStore()
  const cur = settings.lastSeenVersion.value
  if (!cur || compareVersions(cur, version) < 0) settings.lastSeenVersion.value = version
  try {
    await fetch(`${getApiBase()}/api/ui-settings/last-seen-version`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ version }),
    })
  } catch { /* this browser still remembers it */ }
}
