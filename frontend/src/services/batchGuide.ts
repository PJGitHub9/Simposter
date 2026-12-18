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
  fillName: (v: string, piece: 'poster' | 'backdrop' | 'card') => string
  posterOverlayName: string  // "" when none
  cardOverlayName: string    // name of the title card overlay preset, if one
}

const cap = (s: string) => s[0]!.toUpperCase() + s.slice(1)

/** The choices in plain sentences: the walkthrough's last step and the form's summary. */
export function describeChoices(c: BatchChoices, x: DescribeContext): string[] {
  const out: string[] = []
  const k = x.isTv ? 'shows' : 'movies'
  const has = (p: ApplyPiece) => c.pieces.includes(p)
  const fillPieces = has('poster') || has('backdrop') || (x.isTv && has('title_card'))
  const fills: string[] = []
  if (has('poster')) fills.push(`${x.isTv ? 'posters' : 'the poster'}: ${x.fillName(c.fillPoster, 'poster')}`)
  if (has('backdrop')) fills.push(`backdrop: ${x.fillName(c.fillBackdrop, 'backdrop')}`)
  if (x.isTv && has('title_card')) fills.push(`title cards: ${x.fillName(c.fillCards, 'card')}`)
  const fillText = fills.join('; ')
  const count = x.titleCount ? `Each of the ${x.titleCount} ${k}` : `Each selected ${k.slice(0, -1)}`
  if (c.source === 'ranking') {
    out.push(`${count} gets the set from your best-ranked creator that has a piece you ticked (${x.ranking.join(', ')})${c.fallbackPopular ? ', or else its most popular set' : '; if none of them has one, it\'s treated as having no set'}.`)
  } else if (c.source === 'creator') {
    out.push(`${count} gets ${c.creator.trim() || 'the creator'}'s set, if they have one for it. These count as sets you picked yourself.`)
  } else {
    out.push(`${count} gets its most popular set.`)
  }
  out.push(`Pieces: ${x.pieceNames || 'none ticked'}. Each title follows its set, so the creator's changes come in on their own.`)
  if (c.source === 'ranking' && c.fillOthers) out.push('A piece the set lacks comes from your next creator that has it first.')
  out.push(c.fillFound && fillPieces ? `What a set still lacks is filled for now (${fillText}), and the creator's piece replaces it once they add it.`
    : 'What a set lacks stays as the server has it.')
  out.push(c.fillNoSet && fillPieces ? `${cap(k)} with no set get ${fillText} now, and Simposter looks for a set each day.`
    : `${cap(k)} with no set are skipped.`)
  if (c.before === 'startover' && (c.fillFound || c.fillNoSet)) out.push('Start over: every title gets these choices as if nothing was sent before. Only title cards you picked by hand in a title\'s window are kept.')
  else {
    out.push(c.before === 'replace' ? `${cap(k)} that already follow a set get the new set's pieces where it has them.`
      : `${cap(k)} that already follow a set are left as they are.`)
    out.push('Pieces you stopped or replaced by hand stay as they are.')
  }
  out.push(c.includeAutoPick ? `${cap(k)} on MediUX (auto pick) follow this set from now on.`
    : `${cap(k)} on MediUX (auto pick) are left alone.`)
  if (has('poster')) {
    out.push(x.posterOverlayName ? `Posters get ${x.posterOverlayName}'s overlays.` : 'Posters are sent as the creator made them, with no overlays.')
  }
  if (x.isTv && has('title_card')) {
    out.push(c.cardOverlay === 'show' ? 'Title cards get each show\'s own overlay choice.'
      : c.cardOverlay ? `Title cards get ${x.cardOverlayName || 'that preset'}'s overlays.` : 'Title cards get no overlays.')
  }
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
