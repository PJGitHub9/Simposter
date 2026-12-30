/** "Dune (2021)". A title that already ends in its year ("Dig (2026)" on Plex) isn't given it twice. */
export function titleYear(title: unknown, year?: unknown): string {
  const t = String(title ?? '')
  const y = String(year ?? '').trim()
  return !y || t.trim().endsWith(`(${y})`) ? t : `${t} (${y})`
}
