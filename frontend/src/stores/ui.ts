import { ref } from 'vue'

// Allow dynamic tab keys (per library)
export type TabKey = string
export type MediaType = 'movie' | 'tv-show' | 'collection'
export type CreatorMode = 'simposter' | 'kometa'
type SelectedMovie = { key: string; title: string; year?: number | string; poster?: string | null; mediaType?: MediaType; creatorMode?: CreatorMode } | null

const selectedMovie = ref<SelectedMovie>(null)

/** A title whose page the open library page should show (App.vue sets it from ?title=). */
export const titleToOpen = ref<(Record<string, unknown> & { key: string; mediaType: 'movie' | 'tv-show' }) | null>(null)

export function useUiStore() {
  return {
    selectedMovie,
    setSelectedMovie: (movie: SelectedMovie) => (selectedMovie.value = movie)
  }
}
