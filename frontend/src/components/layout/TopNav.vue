<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted, watch } from 'vue'
import { isShortcut } from '@/composables/useLibraryKeys'
import { APP_VERSION } from '@/version'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { activityOpen, useActivity } from '@/stores/activity'
import { startHealth, useHealth } from '@/composables/useHealth'
import { useServerless } from '@/composables/useServerless'
import { openApiEditor } from '@/composables/useApiEditorLauncher'
// Aliased to avoid colliding with this file's own local `mediaServerLabel`
// function below (a different signature, for the /api/media-server/status
// per-server badges) -- see CLAUDE.md Quirk #79 on why a same-named local
// binding silently shadows an import in <script setup>.
import { mediaServerLabel as sharedMediaServerLabel } from '@/services/mediaServerLabel'

type Movie = { key: string; title: string; year?: number | string; poster?: string | null; mediaType?: 'movie' | 'tv-show' }
type GroupedMovies = { libraryName: string; mediaType?: string; movies: Movie[] }[]
type GroupedShows = { libraryName: string; mediaType?: string; shows: Movie[] }[]
type GroupedContent = (
  | { libraryName: string; mediaType?: string; movies: Movie[] }
  | { libraryName: string; mediaType?: string; shows: Movie[] }
)[]

interface VersionInfo {
  version: string
  branch: string | null
  docker_tag: string | null
  display_version: string
  update_available: boolean
  latest_version: string | null
  update_url: string | null
  /** active | merged | retired | missing | unknown (from GitHub, see backend/api/version_info.py) */
  branch_status?: string
  branch_move_to?: string | null
  branch_message?: string | null
}

const MAINTAINED_TAGS = ['latest', 'webui-overhaul-dev']

const props = defineProps<{
  search?: string
  showBack?: boolean
  movies?: Movie[] | GroupedMovies | GroupedShows | GroupedContent
}>()

const emit = defineEmits<{
  (e: 'update:search', value: string): void
  (e: 'back'): void
  (e: 'selectMovie', movie: Movie): void
  (e: 'showChangelog'): void
}>()

const { running } = useActivity()
const { count: healthCount, hasError: healthError } = useHealth()

const searchFocused = ref(false)
const posterCache = ref<Record<string, string | null>>({})
const versionInfo = ref<VersionInfo | null>(null)
const apiBase = getApiBase()

type PlexStatus = 'unknown' | 'up' | 'down' | 'unconfigured'
const plexStatus = ref<PlexStatus>('unknown')

const checkPlexStatus = async () => {
  if (serverless.value) return
  try {
    const res = await fetch(`${apiBase}/api/plex-status`)
    if (res.ok) {
      const data = await res.json()
      plexStatus.value = (data.status as PlexStatus) || 'down'
    } else {
      plexStatus.value = 'down'
    }
  } catch {
    plexStatus.value = 'down'
  }
}

const settingsStore = useSettingsStore()
const { serverless } = useServerless()
// Honors a custom name set on the primary Plex entry (Quirk #81's Name field),
// same as every other place a server gets labeled -- previously hardcoded
// "Plex" here regardless of what was configured.
// The saved name: the Settings page edits mediaServers as you type.
const plexServerLabel = computed(() => sharedMediaServerLabel('plex-1', settingsStore.savedMediaServers.value))

const plexStatusTitle = computed(() => {
  if (plexStatus.value === 'up') return 'Plex server is online'
  if (plexStatus.value === 'down') return 'Plex server is unreachable — check that it\'s running and PLEX_URL is correct'
  if (plexStatus.value === 'unconfigured') return 'Plex URL not configured yet'
  return 'Checking Plex server status...'
})

// Per-server badges for any configured Jellyfin/Emby servers, alongside the
// existing Plex badge above. Stays an empty array (renders nothing) for any
// install with no non-Plex server configured -- purely additive.
interface MediaServerStatus {
  server_id: string
  type: string
  name?: string | null
  status: 'up' | 'down'
}
const mediaServerStatuses = ref<MediaServerStatus[]>([])

const checkMediaServerStatus = async () => {
  if (serverless.value) {
    mediaServerStatuses.value = []
    return
  }
  try {
    const res = await fetch(`${apiBase}/api/media-server/status`)
    if (res.ok) {
      const data = await res.json()
      mediaServerStatuses.value = data.servers || []
    }
  } catch {
    // Leave the last-known statuses in place on a transient fetch failure,
    // matching checkPlexStatus's own "down" fallback intent but without
    // flashing every badge to down on a single missed poll.
  }
}

// Saved name first (updates as soon as Save succeeds, like the Plex pill);
// the status endpoint's name only refreshes on its next 30s poll.
const mediaServerLabel = (s: MediaServerStatus) => {
  const saved = settingsStore.savedMediaServers.value.find(m => m.id === s.server_id)
  if (saved?.name && saved.name.trim()) return saved.name.trim()
  if (s.name && s.name.trim()) return s.name.trim()
  return s.type === 'jellyfin' ? 'Jellyfin' : s.type === 'emby' ? 'Emby' : s.type === 'silo' ? 'Silo' : s.type
}

const mediaServerTitle = (s: MediaServerStatus) => {
  const label = mediaServerLabel(s)
  return s.status === 'up' ? `${label} server is online` : `${label} server is unreachable`
}

// One unified list (Plex first, then every other configured server) rendered
// through a SINGLE template loop below -- previously Plex had its own
// hand-written <div> and the others came from a separate v-for over
// mediaServerStatuses, two independently-maintained blocks of markup that
// could (and did -- user-reported: "the status pills arent the same")
// silently drift apart from each other over time. One shared shape/loop
// makes that structurally impossible instead of relying on remembering to
// keep two copies in sync.
interface ServerStatusEntry {
  key: string
  label: string
  status: PlexStatus | MediaServerStatus['status']
  title: string
}
const allServerStatuses = computed<ServerStatusEntry[]>(() => serverless.value ? [] : [
  // 'unconfigured' means Plex was never set up at all (a genuinely Jellyfin/
  // Emby-only install, Phase 8a) -- not the same as 'down' (configured but
  // currently unreachable, which SHOULD still show a red pill). Omitting the
  // whole entry for 'unconfigured' avoids showing a permanent, meaningless
  // "Plex" pill for a server the user never set up in the first place.
  ...(plexStatus.value === 'unconfigured' ? [] : [
    { key: 'plex-1', label: plexServerLabel.value, status: plexStatus.value, title: plexStatusTitle.value },
  ]),
  ...mediaServerStatuses.value.map(s => ({
    key: s.server_id,
    label: mediaServerLabel(s),
    status: s.status,
    title: mediaServerTitle(s),
  })),
])

const normalizePoster = (url: string | null | undefined) => {
  if (!url) return null
  return url.startsWith('http') ? url : `${apiBase}${url}`
}

const getPosterFor = (movie: Movie) => {
  const direct = normalizePoster(movie.poster)
  if (direct) return direct
  const cached = posterCache.value[movie.key]
  return normalizePoster(cached)
}

const loadPosterCache = () => {
  if (typeof sessionStorage === 'undefined') return
  try {
    const raw = sessionStorage.getItem('simposter-poster-cache')
    if (!raw) return
    posterCache.value = JSON.parse(raw) || {}
  } catch {
    /* ignore */
  }
}

// Server-less mode has no library to search -- search TMDb instead (movies + TV) and
// open the picked title in the editor's API mode. With a media server: unchanged.
type TmdbHit = { tmdb_id: number; title: string; year?: string | number | null; poster_path?: string | null }
type TmdbSearchItem = Movie & { tmdbType: 'movie' | 'tv'; tmdbId: number }
const tmdbHits = ref<{ movie: TmdbHit[]; tv: TmdbHit[] }>({ movie: [], tv: [] })
let tmdbSearchTimer: ReturnType<typeof setTimeout> | null = null
let tmdbSearchSeq = 0
const fetchTmdbHits = async (term: string) => {
  const seq = ++tmdbSearchSeq
  const get = async (type: 'movie' | 'tv'): Promise<TmdbHit[]> => {
    try {
      const res = await fetch(`${apiBase}/api/tmdb/search?type=${type}&q=${encodeURIComponent(term)}`)
      if (!res.ok) return []
      const data = await res.json()
      return Array.isArray(data) ? data : []
    } catch {
      return []
    }
  }
  const [movie, tv] = await Promise.all([get('movie'), get('tv')])
  if (seq === tmdbSearchSeq) tmdbHits.value = { movie, tv }
}
watch(() => props.search, (value) => {
  if (!serverless.value) return
  if (tmdbSearchTimer) clearTimeout(tmdbSearchTimer)
  const term = (value || '').trim()
  if (term.length < 2) {
    tmdbSearchSeq++
    tmdbHits.value = { movie: [], tv: [] }
    return
  }
  tmdbSearchTimer = setTimeout(() => fetchTmdbHits(term), 300)
})
const toSearchItem = (h: TmdbHit, type: 'movie' | 'tv'): TmdbSearchItem => ({
  key: `tmdb-${type}-${h.tmdb_id}`,
  title: h.title,
  year: h.year || undefined,
  poster: h.poster_path ? `https://image.tmdb.org/t/p/w92${h.poster_path}` : null,
  mediaType: type === 'tv' ? 'tv-show' : 'movie',
  tmdbType: type,
  tmdbId: h.tmdb_id,
})
const tmdbSearchResults = computed(() => {
  const results: (TmdbSearchItem | { separator: string })[] = []
  const movies = tmdbHits.value.movie.slice(0, 6)
  const shows = tmdbHits.value.tv.slice(0, 6)
  if (movies.length) results.push({ separator: 'Movies (TMDb)' }, ...movies.map(h => toSearchItem(h, 'movie')))
  if (shows.length) results.push({ separator: 'TV Shows (TMDb)' }, ...shows.map(h => toSearchItem(h, 'tv')))
  return results
})

const searchResults = computed(() => {
  if (serverless.value) return props.search?.trim() ? tmdbSearchResults.value : []
  if (!props.search || !props.movies) return []
  const term = props.search.trim().toLowerCase()
  if (!term) return []

  // Check if movies is already grouped format
  const isGrouped = Array.isArray(props.movies) && props.movies.length > 0 && 
    ('libraryName' in (props.movies[0] || {}) && ('movies' in (props.movies[0] || {}) || 'shows' in (props.movies[0] || {})))

  if (isGrouped) {
    // Handle grouped format (mix of movies and TV shows)
    const grouped = props.movies as GroupedContent
    const results: (Movie & { libraryName: string } | { separator: string })[] = []
    
    for (const group of grouped) {
      // Get items from either movies or shows property
      const items: Movie[] = 'movies' in group ? group.movies : ('shows' in group ? group.shows : [])
      const matching = items.filter((m) => m.title.toLowerCase().includes(term))
      if (matching.length > 0) {
        // Add library separator
        results.push({ separator: group.libraryName })
        // Add up to 3 results per library, include mediaType from group
        results.push(
          ...matching
            .slice(0, 3)
            .map((m) => ({ 
              ...m, 
              libraryName: group.libraryName,
              mediaType: (group.mediaType as 'movie' | 'tv-show') || 'movie'
            }))
        )
      }
    }
    
    return results.slice(0, 12)
  } else {
    // Handle flat format (backward compatibility)
    return (props.movies as Movie[])
      .filter((m) => m.title.toLowerCase().includes(term))
      .slice(0, 8)
  }
})

const showDropdown = computed(() => searchFocused.value && searchResults.value.length > 0)

const handleSelectMovie = (movie: Movie) => {
  const hit = movie as Partial<TmdbSearchItem>
  if (serverless.value && hit.tmdbType && hit.tmdbId) {
    openApiEditor({ tmdb_id: hit.tmdbId, mediaType: hit.tmdbType, title: movie.title, year: movie.year })
    emit('update:search', '')
    searchFocused.value = false
    return
  }
  emit('selectMovie', movie)
  emit('update:search', '')
  searchFocused.value = false
}

const handleBlur = () => {
  setTimeout(() => {
    searchFocused.value = false
  }, 200)
}

const fetchVersionInfo = async () => {
  try {
    const response = await fetch(`${apiBase}/api/version-info`)
    if (response.ok) {
      versionInfo.value = await response.json()
    }
  } catch (error) {
    console.debug('Failed to fetch version info:', error)
  }
}

const displayVersion = computed(() => {
  if (versionInfo.value?.display_version) {
    return versionInfo.value.display_version
  }
  return APP_VERSION
})

// The whole version, then the image it runs: the Docker tag, which is the branch's name ("main" is "latest").
const shortVersion = computed(() => versionInfo.value?.version || APP_VERSION)
const runningTag = computed(() => {
  const v = versionInfo.value
  return v?.docker_tag || (v?.branch && v.branch !== 'main' ? v.branch : '')
})

const versionTitle = computed(() => {
  const v = versionInfo.value
  if (v?.update_available) {
    const where = v.branch ? ` on ${v.branch}` : ''
    const how = v.docker_tag ? `Pull the "${v.docker_tag}" image to update.` : 'Pull the latest code to update.'
    return `Update available${where}: ${v.latest_version}\n${how}\nClick to view changelog`
  }
  return `Simposter ${displayVersion.value}\nClick for the changelog`
})

/** The running branch was merged, retired or deleted on GitHub: say where to go instead. */
const branchNotice = computed(() => {
  const v = versionInfo.value
  if (!v || !['merged', 'retired', 'missing'].includes(v.branch_status || '')) return null
  const target = v.branch_move_to || 'main'
  const why = v.branch_status === 'merged'
    ? `"${v.branch}" has been merged into "${target}".`
    : v.branch_status === 'retired'
      ? `"${v.branch}" is no longer maintained.`
      : `"${v.branch}" no longer exists on GitHub.`
  const latest = v.latest_version ? ` "${target}" is at ${v.latest_version}.` : ''
  return {
    label: `Move to ${target}`,
    url: v.update_url || '',
    title: `${why}${v.branch_message ? ' ' + v.branch_message : ''}${latest}\nSwitch to "${target}" to keep getting updates.`,
  }
})

const isUnsupportedTag = computed(() => {
  const tag = versionInfo.value?.docker_tag
  if (!tag) return false
  return !MAINTAINED_TAGS.includes(tag)
})

const unsupportedTagTitle = computed(() => {
  const tag = versionInfo.value?.docker_tag
  return `You are running an unmaintained Docker tag: "${tag}"\nSwitch to "latest" or "webui-overhaul-dev" for supported builds.`
})

let posterCacheInterval: number | null = null
let plexStatusInterval: number | null = null
let mediaServerStatusInterval: number | null = null

// "/" goes to the search box from any page.
const searchInput = ref<HTMLInputElement | null>(null)
const onSlash = (e: KeyboardEvent) => { if (e.key === '/' && isShortcut(e)) { e.preventDefault(); searchInput.value?.focus() } }
onMounted(() => window.addEventListener('keydown', onSlash))
onUnmounted(() => window.removeEventListener('keydown', onSlash))
onMounted(() => {
  startHealth()
  loadPosterCache()
  fetchVersionInfo()
  checkPlexStatus()
  checkMediaServerStatus()
  // Watch for changes to the poster cache in sessionStorage every 500ms
  posterCacheInterval = window.setInterval(() => {
    loadPosterCache()
  }, 500)
  // Poll Plex reachability every 30s so a downed server shows up quickly
  plexStatusInterval = window.setInterval(() => {
    checkPlexStatus()
  }, 30000)
  mediaServerStatusInterval = window.setInterval(() => {
    checkMediaServerStatus()
  }, 30000)
})

onUnmounted(() => {
  if (posterCacheInterval !== null) {
    clearInterval(posterCacheInterval)
  }
  if (plexStatusInterval !== null) {
    clearInterval(plexStatusInterval)
  }
  if (mediaServerStatusInterval !== null) {
    clearInterval(mediaServerStatusInterval)
  }
})

</script>

<template>
  <header class="top-nav glass">
    <div class="nav-left">
      <!-- Mobile hamburger menu slot -->
      <slot name="menu-toggle"></slot>
      <button v-if="showBack" class="back-btn" @click="emit('back')">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M19 12H5M12 19l-7-7 7-7" />
        </svg>
      </button>
      <div class="logo">
        <svg class="logo-icon" width="24" height="24" viewBox="0 0 256 256" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <g transform="translate(128,140)">
            <g transform="rotate(-16)">
              <rect x="-95" y="-85" width="100" height="150" rx="10" fill="#334155"/>
            </g>
            <g transform="rotate(16)">
              <rect x="-5" y="-85" width="100" height="150" rx="10" fill="#334155"/>
            </g>
            <g transform="rotate(-8)">
              <rect x="-80" y="-90" width="100" height="150" rx="10" fill="#64748B"/>
            </g>
            <g transform="rotate(8)">
              <rect x="-20" y="-90" width="100" height="150" rx="10" fill="#64748B"/>
            </g>
            <rect x="-52" y="-98" width="104" height="150" rx="10" fill="#3B82F6"/>
            <g clip-path="url(#topNavLogoClip)">
              <rect x="-42" y="-88" width="84" height="76" fill="#60A5FA"/>
              <circle cx="18" cy="-64" r="14" fill="#EFF6FF" opacity="0.9"/>
              <path d="M-42 -12 L-20 -44 L-4 -26 L14 -56 L42 -12 Z" fill="#1D4ED8"/>
            </g>
            <clipPath id="topNavLogoClip">
              <rect x="-42" y="-88" width="84" height="76" rx="3"/>
            </clipPath>
            <rect x="-42" y="-4" width="60" height="7" rx="3.5" fill="#F8FAFC"/>
            <rect x="-42" y="10" width="78" height="5" rx="2.5" fill="#F8FAFC" opacity="0.6"/>
            <rect x="-42" y="22" width="48" height="4" rx="2" fill="#F8FAFC" opacity="0.4"/>
            <!-- Sparkle sits outside the colored cards, directly on the surrounding nav
                 background -- unlike the text bars/circle above (which are always on the
                 blue card, so a fixed near-white is safe), this needs to track the theme's
                 own text color or it goes invisible against a light theme's light background. -->
            <g fill="var(--text-primary, #F8FAFC)">
              <path d="M96 -95 L102 -80 L117 -74 L102 -68 L96 -53 L90 -68 L75 -74 L90 -80 Z"/>
            </g>
          </g>
        </svg>
        <span class="logo-text" :class="{ 'logo-warn': isUnsupportedTag }">Simposter</span>
        <div v-if="isUnsupportedTag" class="unsupported-tag-badge" :title="unsupportedTagTitle">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
            <line x1="12" y1="9" x2="12" y2="13"/>
            <line x1="12" y1="17" x2="12.01" y2="17"/>
          </svg>
          <span>{{ versionInfo?.docker_tag }}</span>
        </div>
        <button
          v-else
          class="version-badge"
          :class="{ 'update-available': versionInfo?.update_available }"
          @click="emit('showChangelog')"
          :title="versionTitle"
        >
          {{ shortVersion }}
          <span v-if="runningTag" class="version-tag">{{ runningTag }}</span>
          <span v-if="versionInfo?.update_available" class="update-dot"></span>
        </button>
        <a
          v-if="branchNotice"
          class="branch-notice-badge"
          :href="branchNotice.url || undefined"
          target="_blank"
          rel="noopener"
          :title="branchNotice.title"
        >↪ {{ branchNotice.label }}</a>
      </div>
    </div>
    <div class="search-container">
      <svg class="search-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="11" cy="11" r="8" />
        <path d="m21 21-4.35-4.35" />
      </svg>
      <input
        :value="search"
        @input="emit('update:search', ($event.target as HTMLInputElement).value)"
        @focus="searchFocused = true"
        @blur="handleBlur"
        ref="searchInput"
        type="search"
        title="Press / to search"
        aria-label="Search"
        :placeholder="serverless ? 'Search TMDb for movies or shows...' : 'Search for movies, shows, or collections...'"
        class="search-input"
      />

      <!-- Search Results Dropdown -->
      <div v-if="showDropdown" class="search-dropdown">
        <template v-for="item in searchResults" :key="'separator' in item ? `sep-${(item as any).separator}` : (item as Movie).key">
          <!-- Library Separator -->
          <div v-if="'separator' in item" class="search-separator">
            {{ (item as any).separator }}
          </div>
          <!-- Search Result -->
          <div
            v-else
            class="search-result"
            @click="handleSelectMovie(item as Movie)"
          >
            <div class="result-poster" :style="{ backgroundImage: getPosterFor(item as Movie) ? `url(${getPosterFor(item as Movie)})` : 'none' }">
              <div v-if="!getPosterFor(item as Movie)" class="result-poster-placeholder">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                  <circle cx="8.5" cy="8.5" r="1.5" />
                  <polyline points="21 15 16 10 5 21" />
                </svg>
              </div>
            </div>
            <div class="result-info">
              <p class="result-title">{{ (item as Movie).title }}</p>
              <p v-if="(item as Movie).year" class="result-year">{{ (item as Movie).year }}</p>
            </div>
          </div>
        </template>
      </div>
    </div>
    <div class="nav-right">
      <button v-if="running" type="button" class="nav-chip info" title="Show what is running" @click.stop="activityOpen = !activityOpen">
        <span class="spin" aria-hidden="true"></span>{{ running }} <span class="chip-word">{{ running === 1 ? 'task running' : 'tasks running' }}</span>
      </button>
      <router-link v-if="healthCount" :to="{ name: 'system' }" class="nav-chip" :class="healthError ? 'bad' : 'warn'" title="Open System status">
        {{ healthCount }} <span class="chip-word">{{ healthCount === 1 ? 'warning' : 'warnings' }}</span>
      </router-link>
      <div class="servers" role="group" aria-label="Media servers">
         <div
          v-for="s in allServerStatuses"
          :key="s.key"
          class="plex-status-badge"
          :class="s.status"
          :title="s.title"
        >
          <span class="plex-status-dot"></span>
          <span class="plex-status-label">{{ s.label }}</span>
        </div>
      </div>
    </div>
  </header>
</template>

<style scoped>
.top-nav {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 12px 18px;
  background: rgba(14, 16, 24, 0.85);
  backdrop-filter: blur(12px);
  position: relative;
  z-index: 30;
}

.nav-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.back-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  color: #e6edff;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.back-btn:hover {
  background: rgba(255, 255, 255, 0.08);
  border-color: rgba(255, 255, 255, 0.12);
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
}

.logo-icon {
  flex-shrink: 0;
  border-radius: 5px;
}

.logo-text {
  color: #3dd6b7;
  font-size: var(--fs-title);
  font-weight: 700;
  letter-spacing: 0.3px;
}

.logo-text.logo-warn {
  color: #f59e0b;
}

.unsupported-tag-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: var(--fs-meta);
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(239, 68, 68, 0.15);
  color: #fca5a5;
  border: 1px solid rgba(239, 68, 68, 0.45);
  font-weight: 600;
  cursor: default;
}

@keyframes pulse-warn {
  0%, 100% { border-color: rgba(239, 68, 68, 0.45); }
  50% { border-color: rgba(239, 68, 68, 0.85); }
}

.branch-notice-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: var(--fs-meta);
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(251, 191, 36, 0.15);
  color: #fbbf24;
  border: 1px solid rgba(251, 191, 36, 0.45);
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
}
.branch-notice-badge:hover { background: rgba(251, 191, 36, 0.25); color: #f59e0b; }

.version-badge {
  font-size: var(--fs-meta);
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(61, 214, 183, 0.12);
  color: #a9f0dd;
  border: 1px solid rgba(61, 214, 183, 0.35);
  cursor: pointer;
  transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease, opacity 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
  font-family: inherit;
  font-weight: 500;
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.version-badge { white-space: nowrap; }
.version-tag { padding-left: 6px; border-left: 1px solid currentColor; opacity: 0.8; max-width: 180px; overflow: hidden; text-overflow: ellipsis; }

.version-badge:hover {
  background: rgba(61, 214, 183, 0.25);
  border-color: rgba(61, 214, 183, 0.6);
  color: #3dd6b7;
}

.version-badge.update-available {
  background: rgba(251, 191, 36, 0.15);
  color: #fbbf24;
  border-color: rgba(251, 191, 36, 0.4);
  animation: pulse-update 2s ease-in-out infinite;
}

.version-badge.update-available:hover {
  background: rgba(251, 191, 36, 0.25);
  border-color: rgba(251, 191, 36, 0.6);
  color: #f59e0b;
}

.update-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #fbbf24;
  animation: pulse-dot 2s ease-in-out infinite;
}

@keyframes pulse-update {
  0%, 100% {
    border-color: rgba(251, 191, 36, 0.4);
  }
  50% {
    border-color: rgba(251, 191, 36, 0.8);
  }
}

@keyframes pulse-dot {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.6;
    transform: scale(0.8);
  }
}

.plex-status-badge {
  font-size: var(--fs-meta);
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  color: var(--muted);
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: default;
}

.plex-status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #6b7280;
  flex-shrink: 0;
}

.plex-status-badge.up {
  background: rgba(34, 197, 94, 0.12);
  border-color: rgba(34, 197, 94, 0.35);
  color: #86efac;
}
.plex-status-badge.up .plex-status-dot {
  background: #22c55e;
}

.plex-status-badge.down {
  background: rgba(239, 68, 68, 0.15);
  border-color: rgba(239, 68, 68, 0.45);
  color: #fca5a5;
}
.plex-status-badge.down .plex-status-dot {
  background: #ef4444;
  animation: pulse-dot 1.4s ease-in-out infinite;
}

.plex-status-badge.unconfigured .plex-status-dot,
.plex-status-badge.unknown .plex-status-dot {
  background: #6b7280;
}

.search-container {
  flex: 1;
  max-width: 720px;
  position: relative;
  display: flex;
  align-items: center;
  margin: 0 auto;
  z-index: 20;
}

.search-icon {
  position: absolute;
  left: 14px;
  color: var(--muted);
  pointer-events: none;
}

.search-input {
  width: 100%;
  padding: 10px 14px 10px 42px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: #e6edff;
  font-size: var(--fs-body);
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.search-input:focus {
  outline: 2px solid var(--accent);
  outline-offset: 0;
  border-color: var(--accent);
  background: rgba(255, 255, 255, 0.06);
}

.search-input::placeholder {
  color: var(--muted);
}

.search-dropdown {
  position: absolute;
  top: calc(100% + 8px);
  left: 0;
  right: 0;
  max-height: 400px;
  overflow-y: auto;
  background: rgba(17, 20, 30, 0.98);
  border: 1px solid var(--border);
  border-radius: 10px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.5);
  backdrop-filter: blur(12px);
  z-index: 2000;
}

.search-result {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}

.search-result:last-child {
  border-bottom: none;
}

.search-result:hover {
  background: rgba(61, 214, 183, 0.1);
}

.search-separator {
  padding: 8px 12px;
  font-size: var(--fs-caption);
  font-weight: 700;
  color: rgba(169, 240, 221, 0.7);
  background: rgba(61, 214, 183, 0.08);
  border-bottom: 1px solid rgba(61, 214, 183, 0.2);
  border-top: 1px solid rgba(61, 214, 183, 0.1);
}

.result-poster {
  width: 40px;
  height: 60px;
  border-radius: 6px;
  background-size: cover;
  background-position: center;
  background-color: rgba(255, 255, 255, 0.05);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.result-poster-placeholder {
  color: var(--muted);
  opacity: 0.5;
}

.result-info {
  flex: 1;
  min-width: 0;
}

.result-title {
  font-size: var(--fs-body);
  font-weight: 600;
  color: #eef2ff;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.result-year {
  font-size: var(--fs-meta);
  color: var(--muted);
  margin-top: 2px;
}

/* Mobile responsive styles */
@media (max-width: 900px) {
  .top-nav {
    padding: 10px 12px;
    gap: 10px;
  }

  .logo-text {
    display: none;
  }

  .version-badge {
    display: none;
  }

  .plex-status-label {
    display: none;
  }

  .plex-status-badge {
    padding: 4px;
  }

  .search-container {
    max-width: none;
  }

  .search-input {
    padding: 9px 12px 9px 38px;
    font-size: var(--fs-body);
  }

  .search-input::placeholder {
    font-size: var(--fs-small);
  }
}

@media (max-width: 600px) {
  .top-nav {
    padding: 8px 10px;
    gap: 8px;
  }

  .nav-left {
    gap: 8px;
  }

  .back-btn {
    width: 34px;
    height: 34px;
  }

  .search-input {
    padding: 8px 10px 8px 36px;
    font-size: var(--fs-small);
  }

  .search-icon {
    left: 10px;
    width: 16px;
    height: 16px;
  }

  .search-dropdown {
    max-height: 320px;
  }

  .search-result {
    padding: 8px 10px;
    gap: 10px;
  }

  .result-poster {
    width: 32px;
    height: 48px;
  }

  .result-title {
    font-size: var(--fs-small);
  }

  .result-year {
    font-size: var(--fs-caption);
  }

  .search-separator {
    padding: 6px 10px;
    font-size: var(--fs-caption);
  }
}

.nav-right { display: flex; align-items: center; gap: 8px; margin-left: auto; flex-shrink: 0; }
.servers { display: flex; align-items: center; gap: 6px; }
.nav-chip { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border: 1px solid transparent; border-radius: 999px; font: inherit; font-size: var(--fs-meta); font-weight: 600; text-decoration: none; white-space: nowrap; cursor: pointer; }
.nav-chip.info { color: var(--info); background: color-mix(in srgb, var(--info) 14%, transparent); }
.nav-chip.warn { color: var(--warning); background: color-mix(in srgb, var(--warning) 14%, transparent); }
.nav-chip.bad { color: var(--danger); background: color-mix(in srgb, var(--danger) 14%, transparent); }
.spin { width: 9px; height: 9px; border: 2px solid currentColor; border-right-color: transparent; border-radius: 50%; animation: nav-spin 0.9s linear infinite; }
@keyframes nav-spin { to { transform: rotate(360deg); } }
.nav-chip:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
@media (max-width: 1200px) { .chip-word, .version-tag { display: none; } }
@media (prefers-reduced-motion: reduce) { .spin { animation: none; } }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .back-btn { color: var(--text-primary); }
:root[data-theme='light'] .logo-text { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .logo-text.logo-warn { color: color-mix(in srgb, #f59e0b 55%, black); }
:root[data-theme='light'] .unsupported-tag-badge { color: var(--text-secondary); }
:root[data-theme='light'] .branch-notice-badge { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .branch-notice-badge:hover { color: color-mix(in srgb, #f59e0b 55%, black); }
:root[data-theme='light'] .version-badge { color: var(--text-primary); }
:root[data-theme='light'] .version-badge:hover { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .version-badge.update-available { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .version-badge.update-available:hover { color: color-mix(in srgb, #f59e0b 55%, black); }
:root[data-theme='light'] .plex-status-badge.up { color: var(--text-primary); }
:root[data-theme='light'] .plex-status-badge.down { color: var(--text-secondary); }
:root[data-theme='light'] .search-input { color: var(--text-primary); }
:root[data-theme='light'] .search-dropdown { background: var(--surface-soft); }
:root[data-theme='light'] .search-separator { color: var(--text-secondary); }
:root[data-theme='light'] .result-title { color: var(--text-primary); }
</style>
