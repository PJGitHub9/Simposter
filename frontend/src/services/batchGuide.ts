// pr-116 edits: the choices Batch Edit's Import from MediUX walkthrough fills in.
import type { ApplyPiece } from '@/services/titleWindow'

export interface BatchChoices {
  source: 'ranking' | 'creator' | 'popular'
  creator: string
  fallbackPopular: boolean
  pieces: ApplyPiece[]
  fillOthers: boolean
  fillFound: boolean
  fillNoSet: boolean
  fillPoster: string
  fillBackdrop: string
  fillCards: string
  fillThumb: string
  before: 'skip' | 'replace' | 'startover'
  includeAutoPick: boolean
  posterOverlay: string  // "" none, else "template:preset"
  cardOverlay: string    // "show", "" none, else a title card preset id
}

// pj's starting choices (v1.9.131): your creator order only, every piece,
// gaps filled for now, titles with no set filled and watched, the rule's or
// library's choice as the filler, and start over.
export function defaultChoices(pieces: ApplyPiece[], hasRanking: boolean): BatchChoices {
  return {
    source: hasRanking ? 'ranking' : 'popular',
    creator: '',
    fallbackPopular: false,
    pieces: [...pieces],
    fillOthers: false,
    fillFound: true,
    fillNoSet: true,
    fillPoster: 'library',
    fillBackdrop: 'library',
    fillCards: 'library',
    fillThumb: 'library',
    before: 'startover',
    includeAutoPick: false,
    posterOverlay: '',
    cardOverlay: 'show',
  }
}

export interface DescribeContext {
  isTv: boolean
  titleCount: number
  ranking: string[]
  pieceNames: string        // "poster and season posters, logo, ..."
  fillName: (v: string, piece: 'poster' | 'backdrop' | 'card' | 'thumb') => string
  posterOverlayName: string  // "" when none
  cardOverlayName: string    // name of the title card overlay preset, if one
}

/** The choices in a few short lines: the walkthrough's last step and the form's summary (v1.9.138). */
export function describeChoices(c: BatchChoices, x: DescribeContext): string[] {
  const out: string[] = []
  const has = (p: ApplyPiece) => c.pieces.includes(p)
  const cards = x.isTv && has('title_card')
  const fills: string[] = []
  if (has('poster')) fills.push(`${x.isTv ? 'posters' : 'poster'}: ${x.fillName(c.fillPoster, 'poster')}`)
  if (has('backdrop')) fills.push(`backdrop: ${x.fillName(c.fillBackdrop, 'backdrop')}`)
  if (has('thumb')) fills.push(`thumb art: ${x.fillName(c.fillThumb, 'thumb')}`)
  if (cards) fills.push(`title cards: ${x.fillName(c.fillCards, 'card')}`)
  const fillOn = fills.length > 0 && (c.fillFound || c.fillNoSet)

  const names = x.ranking.length > 3 ? `${x.ranking.slice(0, 3).join(', ')}…` : x.ranking.join(', ')
  out.push(c.source === 'ranking' ? `Sets: your creator order${names ? ` (${names})` : ''}${c.fallbackPopular ? ', then the most popular' : ''}.`
    : c.source === 'creator' ? `Sets: ${c.creator.trim() || 'one creator'}'s only.` : 'Sets: the most popular one.')
  out.push(`Pieces: ${x.pieceNames || 'none ticked'}.`)

  const found = c.fillFound && fills.length ? `filled${c.source === 'ranking' && c.fillOthers ? ' (your next creator first)' : ''} until the creator adds them` : 'left as they are'
  const noSet = c.fillNoSet && fills.length ? 'filled, checked again daily' : 'skipped'
  out.push(`Missing pieces: ${found}. No set: ${noSet}.`)
  if (fillOn) out.push(`Fill with ${fills.join(' · ')}.`)

  const auto = c.includeAutoPick ? ' Auto pick titles too.' : ''
  out.push(c.before === 'startover' && fillOn ? `Already done: start over (hand-picked title cards stay).${auto}`
    : c.before === 'replace' ? `Already following a set: new pieces replace old ones.${auto}`
    : `Already following a set: left alone.${auto}`)

  const ov: string[] = []
  if (has('poster')) ov.push(`posters ${x.posterOverlayName || 'none'}`)
  if (cards) ov.push(`title cards ${c.cardOverlay === 'show' ? "each show's own" : c.cardOverlay ? (x.cardOverlayName || 'a preset') : 'none'}`)
  if (ov.length) out.push(`Overlays: ${ov.join(', ')}.`)
  return out
}

/** One short line for the bar at the bottom of Batch Edit. */
export function shortChoices(c: BatchChoices, allPieces: number, creatorName = ''): string {
  const who = c.source === 'ranking' ? (c.fallbackPopular ? 'Your creator order, then most popular' : 'Your creator order only')
    : c.source === 'creator' ? `${creatorName || c.creator.trim() || 'One creator'}'s sets` : 'Most popular sets'
  const pieces = c.pieces.length === allPieces ? 'all pieces' : `${c.pieces.length} piece${c.pieces.length === 1 ? '' : 's'}`
  const gaps = c.fillFound && c.fillNoSet ? 'gaps filled' : c.fillFound ? 'gaps filled, no-set skipped'
    : c.fillNoSet ? 'only no-set filled' : 'no fill'
  const before = c.before === 'startover' && (c.fillFound || c.fillNoSet) ? 'start over' : c.before === 'replace' ? 'replace followed' : 'skip followed'
  return `${who} · ${pieces} · ${gaps} · ${before}`
}
