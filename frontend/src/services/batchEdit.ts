// v2.1.12: what Batch Edit keeps after a run. The run used to clear the
// template too, and the template is only set when the page loads (there is
// no template picker), so Make posters stayed greyed out until you left the
// page and came back. The template now stays, and titles that failed stay
// ticked with their preset so you can run them again straight away.

export interface BatchRunResult {
  rating_key?: string | number | null
  status?: string
  // A show's own posters (series and seasons).
  results?: { status?: string }[] | null
}

/** v2.2.0-beta.12: a show counts as failed when any of its posters failed,
 *  like Batch Results counts it, not only when the whole show did. */
export function runFailed(r: BatchRunResult | null | undefined): boolean {
  return !!r && (r.status === 'error' || (r.results || []).some((s) => s?.status === 'error'))
}

/** The message after a run: green only when nothing failed. */
export function batchOutcome(results: BatchRunResult[] | null | undefined): { kind: 'success' | 'info' | 'error'; message: string } {
  const list = results || []
  const failed = list.filter(runFailed).length
  const ok = list.filter((r) => r.status === 'ok' && !runFailed(r)).length
  if (!failed) return { kind: ok ? 'success' : 'info', message: `Batch complete: ${ok} succeeded` }
  if (!ok) return { kind: 'error', message: `Batch failed: ${failed} failed. See Batch Results.` }
  return { kind: 'info', message: `Batch complete: ${ok} succeeded, ${failed} failed. See Batch Results.` }
}

/** Keys of the selected titles whose run failed, in selection order. */
export function failedKeysToKeep(results: BatchRunResult[] | null | undefined, selected: Iterable<string>): string[] {
  const failed = new Set(
    (results || [])
      .filter((r) => runFailed(r) && r.rating_key != null && r.rating_key !== '')
      .map((r) => String(r.rating_key)),
  )
  return Array.from(selected).filter((key) => failed.has(String(key)))
}

/** The selection and preset to leave on the page after a run. */
export function afterBatchRun(
  results: BatchRunResult[] | null | undefined,
  selected: Iterable<string>,
  preset: string,
): { keep: string[]; preset: string } {
  const keep = failedKeysToKeep(results, selected)
  return { keep, preset: keep.length ? preset : '' }
}

// v2.1.12: Batch Edit showed a ticked Plex box on a Jellyfin-only server.
// Plex is a place to send only when this library's group has a Plex library,
// or, with no group, when the page is browsing Plex itself.
export function plexIsSendTarget(groupServerIds: string[] | null | undefined, currentServer: string, plexSetUp = true): boolean {
  if (!plexSetUp) return false
  if (groupServerIds && groupServerIds.length) return groupServerIds.includes('plex-1')
  return (currentServer || 'plex-1') === 'plex-1'
}

// v2.1.14: a one-time id for each Make posters / Import / Title cards press.
// A browser that slept through a long batch can send the same request again
// when it wakes; the server runs a request id once and answers a repeat with
// the first run's result (backend/request_once.py). crypto.randomUUID needs a
// secure page (https or localhost), and Simposter is often opened over plain
// http on the LAN, so the id is built from crypto.getRandomValues instead.
export function newRequestId(): string {
  const bytes = new Uint8Array(16)
  const c = (globalThis as { crypto?: Crypto }).crypto
  if (c && typeof c.getRandomValues === 'function') {
    c.getRandomValues(bytes)
  } else {
    for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256)
  }
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

/** What a batch answer that repeated an earlier press means for the page. */
export function repeatState(data: { repeat?: boolean; still_running?: boolean } | null | undefined):
  'new' | 'repeat_done' | 'still_running' {
  if (!data || !data.repeat) return 'new'
  return data.still_running ? 'still_running' : 'repeat_done'
}
