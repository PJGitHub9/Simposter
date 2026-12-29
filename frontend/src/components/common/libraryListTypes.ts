// A title the library List view shows (components/common/LibraryList.vue).
export type Item = {
  key: string
  title: string
  year?: number | string
  tmdb_id?: number | null
  tvdb_id?: number | null
  poster?: string | null
  // Where the library list says the title lives (used when the page has no library picked).
  server_id?: string | null
  library_id?: string | number | null
}

// The List view's extra filters. In List view they sit in the toolbar's
// Filter menu beside the poster plans, as "list:<value>".
export type ListShowOption = { value: string; label: string; group: 'poster' | 'cards' }
export function listShowOptions(isTv: boolean): ListShowOption[] {
  const out: ListShowOption[] = [
    { value: 'mediux_overlay', label: 'MediUX, with overlays', group: 'poster' },
    { value: 'mediux', label: 'MediUX, no overlays', group: 'poster' },
    { value: 'overlay_only', label: "Keep the server's poster, add overlays", group: 'poster' },
    { value: 'server', label: "Don't touch (server's poster, no overlays)", group: 'poster' },
    { value: 'design', label: 'Simposter design', group: 'poster' },
    { value: 'by_hand', label: 'Sent by hand', group: 'poster' },
    { value: 'following', label: 'Follows a MediUX set (any piece)', group: 'poster' },
    { value: 'manual_plan', label: 'Plan set by hand', group: 'poster' },
  ]
  if (isTv) {
    out.push(
      { value: 'cards_mediux', label: 'From MediUX', group: 'cards' },
      { value: 'cards_simposter', label: 'Made in Simposter', group: 'cards' },
      { value: 'cards_overlays', label: 'With overlays', group: 'cards' },
      { value: 'cards_none', label: 'None sent', group: 'cards' },
    )
  }
  return out
}
