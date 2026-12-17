// A title the library List view shows (components/common/LibraryList.vue).
export type Item = {
  key: string
  title: string
  year?: number | string
  tmdb_id?: number | null
  tvdb_id?: number | null
  poster?: string | null
}
