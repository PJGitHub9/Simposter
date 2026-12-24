// v1.9.121: how a library's label and tag rules stack, piece by piece. Mirrors
// the backend (poster_mode._best_rule/_combine for the poster plan,
// piece_plan.stack for the other pieces), for the rules screen's summaries and
// its "Try a title" preview.
import type { PosterModeRule, RulePosterMode } from '@/stores/settings'
import { MODE_LABELS } from '@/services/posterModes'

export type StackPiece = 'poster' | 'season' | 'backdrop' | 'thumb' | 'titlecard'

export const PIECE_LABELS: Record<StackPiece, string> = {
  poster: 'Poster',
  season: 'Season posters',
  backdrop: 'Backdrop',
  thumb: 'Thumb art',
  titlecard: 'Title cards',
}

const RANK: Record<RulePosterMode, number> = { full: 0, overlay_only: 1, mediux: 1, mediux_overlay: 1, leave_alone: 2 }

export function piecesFor(isTv: boolean): StackPiece[] {
  return isTv ? ['poster', 'season', 'backdrop', 'thumb', 'titlecard'] : ['poster', 'backdrop', 'thumb']
}

/** 'plex_label:aura-poster': what a title must have for the rule to match. */
export function ruleKey(r: PosterModeRule): string {
  return `${r.source || 'plex_label'}:${(r.value || '').trim().toLowerCase()}`
}

export function ruleName(r: PosterModeRule, isTv: boolean): string {
  return r.source === 'arr_tag' ? `${isTv ? 'Sonarr' : 'Radarr'} tag "${r.value}"` : `Plex label "${r.value}"`
}

/** What the rule sets this piece to, or null when it's "Same as library". */
export function ruleSets(r: PosterModeRule, piece: StackPiece): string | null {
  if (piece === 'poster') return r.mode && r.mode !== 'library' ? MODE_LABELS[r.mode] || r.mode : null
  const p = r.pieces || {}
  if (piece === 'season') {
    const s = p.season?.source
    return s === 'series' ? 'Same as the poster' : s === 'design' ? 'Simposter design' : s === 'server' ? "Keep the server's" : null
  }
  const v = p[piece]
  if (!v || typeof v.send !== 'boolean') return null
  if (v.send && (v as { source?: string | null }).source === 'mediux') return 'From MediUX'
  if (!v.send) return "Don't send"
  return piece === 'backdrop' ? "Send it (the library's source)" : piece === 'titlecard' ? 'Make them with a preset' : 'Make it with a preset'
}

function handsOff(r: PosterModeRule, piece: StackPiece): number {
  if (piece === 'poster') return r.mode === 'library' ? -1 : RANK[r.mode] ?? 0
  if (piece === 'season') return r.pieces?.season?.source === 'server' ? 1 : 0
  return r.pieces?.[piece]?.send ? 0 : 1
}

export type StackRow = { piece: StackPiece; label: string; text: string; rule: number | null; tie: boolean }

/** Which rule decides each piece for a title with these labels/tags (ruleKey form). */
export function stackFor(rules: PosterModeRule[], have: Set<string>, isTv: boolean): StackRow[] {
  const hit = rules.map((r, i) => ({ r, i })).filter(({ r }) => r.value?.trim() && have.has(ruleKey(r)))
  return piecesFor(isTv).map(piece => {
    const setters = hit.filter(({ r }) => ruleSets(r, piece) !== null)
    type Hit = { r: PosterModeRule; i: number }
    const better = (b: Hit | null, c: Hit): Hit => (!b || handsOff(c.r, piece) > handsOff(b.r, piece) ? c : b)
    let best: Hit | null = null
    if (piece === 'poster') {
      // Best Plex label rule and best tag rule (stronger wins, earlier on a tie);
      // between the two a label wins a tie (poster_mode._combine).
      const pick = (src: string) => setters.filter(({ r }) => (r.source || 'plex_label') === src)
        .reduce<Hit | null>(better, null)
      const lab = pick('plex_label')
      const tag = pick('arr_tag')
      best = lab && tag ? (handsOff(tag.r, piece) > handsOff(lab.r, piece) ? tag : lab) : lab || tag
    } else {
      best = setters.reduce<Hit | null>(better, null)
    }
    const differ = new Set(setters.map(({ r }) => ruleSets(r, piece))).size > 1
    return {
      piece,
      label: PIECE_LABELS[piece],
      text: best ? ruleSets(best.r, piece) || '' : 'Library default',
      rule: best ? best.i : null,
      tie: differ,
    }
  })
}
