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
