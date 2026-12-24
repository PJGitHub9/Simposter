/**
 * The list side of Batch Edit, shared by movies and TV: filtering, sorting and paging the
 * library, the label list, poster URLs from the session cache, and the "Template / Preset",
 * "Sent" and "Saved" column text. Split out of BatchEditView.vue and TvBatchEditView.vue,
 * which had the same code twice.
 */
import { computed, type Ref } from 'vue'
import { compareTitles } from '@/services/sortTitle'

export type Template = {
  id: string
  name: string
}

export type Preset = {
  id: string
  name: string
  template_id: string
}

export type PosterStatusEntry = {
  template_id?: string | null
  preset_id?: string | null
  created_at?: string | null
}

export type PosterStatus = {
  sent: PosterStatusEntry | null
  saved: PosterStatusEntry | null
}

/** The fields the list needs from a movie or a TV show. */
export type BatchListItem = {
  key: string
  title: string
  year?: number | string
  addedAt?: number
  poster?: string | null
  poster_mode?: string | null
}

export function useBatchList<T extends BatchListItem>({
  items, selected, currentIndex, searchQuery, filterMode, filterLabel, sentFilter, savedFilter,
  sortBy, sortOrder, posterLimit, currentPage, labelCache, allAvailableLabels, posterCache, posterStatus,
  presets, selectedTemplate,
}: {
  items: Ref<T[]>
  selected: Ref<Set<string>>
  currentIndex: Ref<number>
  searchQuery: Ref<string>
  filterMode: Ref<string>
  filterLabel: Ref<string>
  sentFilter: Ref<'all' | 'sent' | 'unsent'>
  savedFilter: Ref<'all' | 'saved' | 'unsaved'>
  sortBy: Ref<'title' | 'year' | 'addedAt'>
  sortOrder: Ref<'asc' | 'desc'>
  posterLimit: Ref<number>
  currentPage: Ref<number>
  labelCache: Ref<Record<string, string[]>>
  allAvailableLabels: Ref<string[]>
  posterCache: Ref<Record<string, string | null>>
  posterStatus: Ref<Record<string, PosterStatus>>
  presets: Ref<Preset[]>
  selectedTemplate: Ref<string>
}) {
  // Get all unique labels from cache
  const allLabels = computed(() => {
    // Prefer all available labels from library if we have them
    if (allAvailableLabels.value.length > 0) {
      return allAvailableLabels.value
    }
    // Fallback to labels from loaded items
    const labels = new Set<string>()
    Object.values(labelCache.value).forEach(movieLabels => {
      movieLabels.forEach(label => labels.add(label))
    })
    return Array.from(labels).sort()
  })

  const filteredMovies = computed(() => {
    const query = searchQuery.value.toLowerCase().trim()
    let result = items.value

    // Filter by search term
    if (query) {
      result = result.filter(
        m => m.title.toLowerCase().includes(query) || (m.year && m.year.toString().includes(query))
      )
    }

    // Filter by poster mode
    if (filterMode.value) {
      result = result.filter(m => (m.poster_mode || 'full') === filterMode.value)
    }

    // Filter by label
    if (filterLabel.value) {
      result = result.filter(m => {
        const labels = labelCache.value[m.key] || []
        return labels.includes(filterLabel.value)
      })
    }

    // Filter by sent status
    if (sentFilter.value !== 'all') {
      result = result.filter(m => {
        const hasSent = !!posterStatus.value[m.key]?.sent
        return sentFilter.value === 'sent' ? hasSent : !hasSent
      })
    }

    // Filter by saved status
    if (savedFilter.value !== 'all') {
      result = result.filter(m => {
        const hasSaved = !!posterStatus.value[m.key]?.saved
        return savedFilter.value === 'saved' ? hasSaved : !hasSaved
      })
    }

    return result
  })

  const sortedMovies = computed(() => {
    const list = [...filteredMovies.value]
    const multiplier = sortOrder.value === 'asc' ? 1 : -1

    if (sortBy.value === 'title') {
      list.sort((a, b) => multiplier * compareTitles(a.title, b.title))
    } else if (sortBy.value === 'year') {
      list.sort((a, b) => multiplier * ((Number(a.year) || 0) - (Number(b.year) || 0)))
    } else if (sortBy.value === 'addedAt') {
      list.sort((a, b) => multiplier * ((a.addedAt || 0) - (b.addedAt || 0)))
    }

    return list
  })

  const totalPages = computed(() => {
    return Math.ceil(sortedMovies.value.length / posterLimit.value)
  })

  const limitedMovies = computed(() => {
    const start = (currentPage.value - 1) * posterLimit.value
    const end = start + posterLimit.value
    return sortedMovies.value.slice(start, end)
  })

  const nextPage = () => {
    if (currentPage.value < totalPages.value) {
      currentPage.value++
    }
  }

  const prevPage = () => {
    if (currentPage.value > 1) {
      currentPage.value--
    }
  }

  const progressPercent = computed(() => {
    if (selected.value.size === 0) return 0
    return (currentIndex.value / selected.value.size) * 100
  })

  // Computed property to merge cached posters with movie data
  const moviesWithPosters = computed(() => {
    return limitedMovies.value.map(m => ({
      ...m,
      poster: posterCache.value[m.key] ?? m.poster ?? null
    }))
  })

  // Filter presets by selected template
  const filteredPresets = computed(() => {
    if (!selectedTemplate.value) return presets.value
    return presets.value.filter(p => p.template_id === selectedTemplate.value)
  })

  const presetNameMap = computed(() => {
    const map: Record<string, string> = {}
    presets.value.forEach(p => {
      map[p.id] = p.name || p.id
    })
    return map
  })

  const getPresetName = (id?: string | null) => {
    if (!id) return '—'
    return presetNameMap.value[id] || id
  }

  const formatDate = (value?: string | null) => {
    if (!value) return ''
    const d = new Date(value)
    if (Number.isNaN(d.getTime())) return ''
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
  }

  const getTemplatePresetText = (movieKey: string) => {
    const status = posterStatus.value[movieKey]
    const source = status?.sent || status?.saved
    return getPresetName(source?.preset_id)
  }

  const getSentText = (movieKey: string) => {
    const sent = posterStatus.value[movieKey]?.sent
    return formatDate(sent?.created_at)
  }

  const getSavedText = (movieKey: string) => {
    const saved = posterStatus.value[movieKey]?.saved
    return formatDate(saved?.created_at)
  }

  const formatDateTime = (value?: string | null) => {
    if (!value) return ''
    const d = new Date(value)
    if (Number.isNaN(d.getTime())) return ''
    return d.toLocaleString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit'
    })
  }

  const getSentTooltip = (movieKey: string) => {
    const sent = posterStatus.value[movieKey]?.sent
    return sent?.created_at ? `Sent on ${formatDateTime(sent.created_at)}` : 'Not sent'
  }

  const getSavedTooltip = (movieKey: string) => {
    const saved = posterStatus.value[movieKey]?.saved
    return saved?.created_at ? `Saved on ${formatDateTime(saved.created_at)}` : 'Not saved'
  }

  return {
    allLabels,
    filteredMovies,
    sortedMovies,
    totalPages,
    limitedMovies,
    nextPage,
    prevPage,
    progressPercent,
    moviesWithPosters,
    filteredPresets,
    presetNameMap,
    getPresetName,
    formatDate,
    getTemplatePresetText,
    getSentText,
    getSavedText,
    formatDateTime,
    getSentTooltip,
    getSavedTooltip,
  }
}
