// v1.9.139: the last version whose What's new was seen, kept on the server so
// every browser agrees (it used to be per browser, in localStorage only).
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { APP_VERSION } from '@/version'

export const LAST_SEEN_KEY = 'simposter-last-seen-version'

/** v1.2.3 or v2.1.0-beta.1 as [major, minor, patch, release?, pre-release number]:
 *  a pre-release sorts before its release (v2.1.0-beta.3 < v2.1.0). */
function versionParts(v: string): number[] {
  const [core, ...rest] = String(v || '').trim().replace(/^v/i, '').split('-')
  const nums = (core || '').split('.').map((n) => parseInt(n, 10) || 0)
  while (nums.length < 3) nums.push(0)
  const pre = rest.join('-')
  if (!pre) return [...nums.slice(0, 3), 1, 0]
  const m = pre.match(/(\d+)$/)
  return [...nums.slice(0, 3), 0, m ? Number(m[1]) : 0]
}

export function compareVersions(a: string, b: string): number {
  const [pa, pb] = [versionParts(a), versionParts(b)]
  for (let i = 0; i < pa.length; i++) {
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
  // A seen version newer than the app itself is left from a build that was taken
  // back (the 2.1.0 betas on webui-overhaul-dev, v2.0.3), so it may move down.
  if (!cur || compareVersions(cur, version) < 0 || compareVersions(cur, APP_VERSION) > 0) {
    settings.lastSeenVersion.value = version
  }
  try {
    await fetch(`${getApiBase()}/api/ui-settings/last-seen-version`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ version }),
    })
  } catch { /* this browser still remembers it */ }
}
