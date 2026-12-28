import { getApiBase } from './apiBase'

/** The logo a preset's logo choice (Logo style, Logo mode) picks for a title,
 *  the same pick posters, batch thumb art and title cards use (pr-116 edits).
 *  `poster`: the pick for a poster, which has no MediUX logos.
 *  null: no logo (No logo, or no white logo and the fallback is Skip);
 *  undefined: the pick couldn't be read, so keep whatever is shown. */
export async function pickLogo(tmdbId: number, isTv: boolean,
  options: Record<string, unknown>,
  poster?: { template_id?: string; preset_id?: string }): Promise<string | null | undefined> {
  try {
    const r = await fetch(`${getApiBase()}/api/logo-pick`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        tmdb_id: tmdbId, is_tv: isTv, ...(poster ? { poster: true, ...poster } : {}),
        options: { logo_mode: options.logo_mode ?? null, logo_preference: options.logo_preference ?? null },
      }),
    })
    if (!r.ok) return undefined
    const d = await r.json()
    return typeof d?.url === 'string' ? d.url : null
  } catch {
    return undefined
  }
}
