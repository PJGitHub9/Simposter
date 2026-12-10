<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import SquareArtModal from '@/components/SquareArtModal.vue'
import { useArtLibraryCache } from '@/composables/useArtLibraryCache'
import { usePagedItems } from '@/composables/usePagedItems'
import { useLibraryGroupPreference } from '@/composables/useLibraryGroupPreference'
import { compareTitles } from '@/services/sortTitle'

type SquareArtItem = {
  key: string
  title: string
  year?: number | string
  poster?: string | null
  logo_url?: string | null
  square_art_url?: string | null
  tmdb_id?: number | null
  library_id?: string | number | null
  addedAt?: number | null
  labels?: string[]
  server_id?: string | null
}

const route = useRoute()
const { items, loading, fetchItems, updateItem } = useArtLibraryCache<SquareArtItem>('square-art')
const filter = ref<'all' | 'has_square_art' | 'missing'>('all')
const search = ref('')
const sortBy = ref<'title_asc' | 'title_desc' | 'year_desc' | 'year_asc' | 'added_desc' | 'added_asc'>('title_asc')
const filterLabel = ref('')
const failedImages = ref<Set<string>>(new Set())
const selectedItem = ref<SquareArtItem | null>(null)

const isTV = computed(() => route.name === 'tv-square-art')
const libraryId = computed(() => (route.query.library as string) || '')
// Phase 8a -- see App.vue's resolveLibraryTarget() for where this comes from.
const serverId = computed(() => (route.query.server as string) || '')

// Same "Show posters from" live-preference control Movies/TV Shows already
// have (Quirk #85). `mediaType` is fixed at this component's own creation
// (route.name doesn't change without a full remount between
// /movies/square-art and /tv-shows/square-art).
const libraryGroupPref = useLibraryGroupPreference(isTV.value ? 'tv' : 'movie')
async function onPreferredServerChange(serverId: string) {
  if (!libraryId.value) return
  const ok = await libraryGroupPref.setPreferred(libraryId.value, serverId)
  if (ok) refresh()
}

// Square Art has no Jellyfin/Emby equivalent at all -- Jellyfin's client
// never populates square_art_url (Quirk #59/#91, per the user's own
// confirmation), so every tile would show as permanently "missing" if the
// preferred server for this library is set to anything but Plex. Rather
// than render a grid that can never show anything real, hide it entirely
// and say so plainly. Excludes '' (the "All" filter option a merge-disabled
// group's dropdown gets, Quirk #121) -- "All" still includes Plex's own
// items, which DO have square art, so it must never trip this guard the
// same way a specific non-Plex server selection does.
const nonPlexSelected = computed(() =>
  libraryGroupPref.hasChoice.value &&
  libraryGroupPref.preferredServerId.value !== 'plex-1' &&
  libraryGroupPref.preferredServerId.value !== ''
)

// Square Art is Plex-only; when the group also has a Jellyfin/Emby library, a
// Plex icon in the header makes that obvious.
const showPlexIcon = computed(() =>
  (libraryGroupPref.group.value?.members || []).some((m: { serverId: string }) => m.serverId !== 'plex-1')
)

const withSquareArt = computed(() => items.value.filter((m) => m.square_art_url))
const withoutSquareArt = computed(() => items.value.filter((m) => !m.square_art_url))

// Labels already come back on every item from GET /api/movies|/api/tv-shows
// (same bulk response Movies/TV Shows themselves use) -- no extra fetch needed.
const allLabels = computed(() => {
  const labels = new Set<string>()
  items.value.forEach(m => (m.labels || []).forEach(l => labels.add(l)))
  return Array.from(labels).sort()
})

const displayItems = computed(() => {
  let list = items.value

  if (filter.value === 'has_square_art') list = list.filter((m) => m.square_art_url && !failedImages.value.has(m.key))
  else if (filter.value === 'missing') list = list.filter((m) => !m.square_art_url || failedImages.value.has(m.key))

  if (filterLabel.value) list = list.filter((m) => (m.labels || []).includes(filterLabel.value))

  const q = search.value.trim().toLowerCase()
  if (q) list = list.filter((m) => m.title.toLowerCase().includes(q))
  list = [...list].sort((a, b) => {
    if (sortBy.value === 'title_asc') return compareTitles(a.title, b.title)
    if (sortBy.value === 'title_desc') return compareTitles(b.title, a.title)
    if (sortBy.value === 'added_desc') return (b.addedAt || 0) - (a.addedAt || 0)
    if (sortBy.value === 'added_asc') return (a.addedAt || 0) - (b.addedAt || 0)
    const ay = Number(a.year) || 0
    const by_ = Number(b.year) || 0
    if (sortBy.value === 'year_desc') return by_ - ay
    return ay - by_
  })
  return list
})

const { page, totalPages, pagedItems, nextPage, prevPage, resetPage } = usePagedItems(displayItems)
watch([filter, search, sortBy, filterLabel], resetPage)

function refresh() {
  failedImages.value = new Set()
  fetchItems(isTV.value, libraryId.value, (m: any) => ({
    key: m.key,
    title: m.title,
    year: m.year,
    poster: m.poster,
    logo_url: m.logo_url,
    square_art_url: m.square_art_url,
    tmdb_id: m.tmdb_id,
    library_id: m.library_id,
    addedAt: m.addedAt,
    labels: m.labels || [],
    server_id: m.server_id,
  }), serverId.value)
}

function openModal(item: SquareArtItem) {
  selectedItem.value = { ...item, ...(isTV.value ? { mediaType: 'tv-show' } : { mediaType: 'movie' }) } as any
}

function onImgError(key: string) {
  failedImages.value = new Set([...failedImages.value, key])
}

// Grid tiles use a small server-generated thumbnail instead of the full-res
// cached file -- once an item has been sent, the cache holds the full
// 2000x2000 Simposter render itself, which is what made this page feel
// sluggish next to Movies/TV Shows. See CLAUDE.md Quirk #49.
function thumbUrl(url: string): string {
  return url.includes('?') ? `${url}&thumb=1` : `${url}?thumb=1`
}

function onSquareArtUpdated(newSquareArtUrl: string | null) {
  if (selectedItem.value && newSquareArtUrl) {
    const key = selectedItem.value.key
    updateItem(key, { square_art_url: newSquareArtUrl } as Partial<SquareArtItem>)
    failedImages.value = new Set([...failedImages.value].filter(k => k !== key))
  }
}

watch(libraryId, (newLib) => {
  refresh()
  libraryGroupPref.load(newLib || '')
})
onMounted(() => {
  refresh()
  libraryGroupPref.load(libraryId.value)
})
</script>

<template>
  <div class="square-art-view">
    <div class="page-header">
      <h2 class="page-title">Square Art<img v-if="showPlexIcon" src="/icons/plex.svg" class="header-server-icon" alt="Plex" title="Square Art is Plex-only" /></h2>
      <div class="header-actions">
        <div class="stats">
          <span class="stat-cached">{{ withSquareArt.length }} in Plex</span>
          <span class="stat-sep">/</span>
          <span class="stat-total">{{ items.length }} total</span>
          <span v-if="withoutSquareArt.length > 0" class="stat-missing">
            ({{ withoutSquareArt.length }} missing)
          </span>
        </div>
        <input aria-label="Search"
          v-model="search"
          class="search-input"
          type="text"
          placeholder="Search..."
        />
        <select aria-label="Which titles" v-model="filter" class="toolbar-select">
          <option value="all">All</option>
          <option value="has_square_art">In Plex</option>
          <option value="missing">Missing</option>
        </select>
        <select aria-label="Label" v-model="filterLabel" class="toolbar-select">
          <option value="">All Labels</option>
          <option v-for="label in allLabels" :key="label" :value="label">{{ label }}</option>
        </select>
        <select aria-label="Sort" v-model="sortBy" class="toolbar-select">
          <option value="title_asc">Title (A–Z)</option>
          <option value="title_desc">Title (Z–A)</option>
          <option value="year_desc">Year (Newest)</option>
          <option value="year_asc">Year (Oldest)</option>
          <option value="added_desc">Date Added (Newest)</option>
          <option value="added_asc">Date Added (Oldest)</option>
        </select>
        <!-- Only shown for a library actually linked to another server via a
             Library Group (Quirk #62/#64) -- same live "prefer" control
             Movies/TV Shows already have (Quirk #85). -->
        <div v-if="libraryGroupPref.hasChoice.value" class="prefer-group">
          <label class="toolbar-label">Show from:</label>
          <select
            :value="libraryGroupPref.preferredServerId.value"
            class="toolbar-select"
            :disabled="libraryGroupPref.saving.value"
            @change="onPreferredServerChange(($event.target as HTMLSelectElement).value)"
          >
            <option v-for="opt in libraryGroupPref.options.value" :key="opt.id" :value="opt.id">{{ opt.label }}</option>
          </select>
        </div>
        <button class="btn-refresh" @click="refresh" :disabled="loading">
          <svg v-if="loading" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" class="spin"><path d="M21 12a9 9 0 11-6.219-8.56"/></svg>
          <svg v-else width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/></svg>
          {{ loading ? 'Loading...' : 'Refresh' }}
        </button>
      </div>
    </div>

    <div v-if="nonPlexSelected" class="state-msg plex-only-note">
      Square art only available in Plex.
    </div>

    <template v-else>
      <div class="section-note">
        Titles with square art already in Plex show it below (populated by library scans, same as
        Logos/Backdrops). Click a title to generate/replace it from your existing template/preset —
        send to Plex's dedicated square art slot, or save a copy to disk.
      </div>

      <div v-if="loading" class="state-msg">Loading...</div>

      <div v-else-if="displayItems.length === 0" class="state-msg">
        <template v-if="search">No results for "{{ search }}".</template>
        <template v-else-if="filter === 'missing'">Every item already has square art in Plex.</template>
        <template v-else-if="filter === 'has_square_art'">No square art found yet. Run a library scan, or generate one below.</template>
        <template v-else>No items found. Run a library scan.</template>
      </div>

      <div v-else class="art-grid">
        <div
          v-for="item in pagedItems"
          :key="item.key"
          class="art-card"
          :class="{ 'has-art': !!item.square_art_url && !failedImages.has(item.key) }"
          title="Click to create/replace square art"
          @click="openModal(item)"
        >
          <div class="art-area">
            <img
              v-if="item.square_art_url && !failedImages.has(item.key)"
              :src="thumbUrl(item.square_art_url)"
              :alt="item.title"
              class="art-img"
              @error="onImgError(item.key)"
            />
            <div v-else class="no-art-placeholder">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" opacity="0.35"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
              <span>No square art in Plex</span>
            </div>
          </div>
          <div class="art-meta">
            <span class="art-title">{{ item.title }}</span>
            <span v-if="item.year" class="art-year">{{ item.year }}</span>
          </div>
        </div>
      </div>

      <div v-if="!loading && displayItems.length > 0" class="pagination-bar">
        <button class="page-btn" @click="prevPage" :disabled="page === 1">Prev</button>
        <span class="page-indicator">{{ page }} / {{ totalPages }}</span>
        <button class="page-btn" @click="nextPage" :disabled="page === totalPages">Next</button>
      </div>
    </template>
  </div>

  <SquareArtModal
    v-if="selectedItem"
    :item="selectedItem"
    @close="selectedItem = null"
    @updated="onSquareArtUpdated"
  />
</template>

<style scoped>
.header-server-icon {
  width: 20px;
  height: 20px;
  margin-left: 8px;
  vertical-align: -3px;
}
.square-art-view {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.page-header h2 {
  margin: 0;
  font-size: var(--fs-heading);
  font-weight: 700;
  color: #eef2ff;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.stats {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: var(--fs-small);
}

.stat-cached {
  color: var(--accent, #3dd6b7);
  font-weight: 600;
}

.stat-sep {
  color: rgba(255, 255, 255, 0.25);
}

.stat-total {
  color: #a8b3cf;
}

.stat-missing {
  color: rgba(255, 180, 100, 0.7);
  font-size: var(--fs-meta);
}

.search-input {
  padding: 5px 10px;
  font-size: var(--fs-small);
  border-radius: 7px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.05);
  color: #c9d1e0;
  outline: none;
  width: 160px;
  transition: border-color 0.15s;
}

.search-input::placeholder {
  color: rgba(255, 255, 255, 0.3);
}

.search-input:focus {
  border-color: rgba(61, 214, 183, 0.4);
}

.toolbar-select {
  padding: 5px 10px;
  font-size: var(--fs-small);
  border-radius: 7px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.05);
  color: #c9d1e0;
  cursor: pointer;
  outline: none;
  transition: border-color 0.15s;
}

.toolbar-select:hover {
  border-color: rgba(61, 214, 183, 0.35);
}

.toolbar-select option {
  background: #1a1d2e;
  color: #c9d1e0;
}

.prefer-group {
  display: flex;
  align-items: center;
  gap: 6px;
}

.toolbar-label {
  font-size: var(--fs-meta);
  color: #a8b3cf;
  white-space: nowrap;
}

.btn-refresh {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 12px;
  font-size: var(--fs-small);
  border-radius: 7px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.05);
  color: #c9d1e0;
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}

.btn-refresh:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.09);
  border-color: rgba(61, 214, 183, 0.35);
  color: #eef2ff;
}

.btn-refresh:disabled {
  opacity: 0.5;
  cursor: default;
}

.spin {
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.section-note {
  font-size: var(--fs-meta);
  color: #6b7a99;
  line-height: 1.5;
}

.state-msg {
  padding: 40px 20px;
  text-align: center;
  color: #a8b3cf;
  font-size: var(--fs-body);
}

.plex-only-note {
  padding: 60px 20px;
  font-size: var(--fs-body);
  font-weight: 500;
  color: #6b7a99;
}

.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 14px;
  padding: 10px 12px;
}

.page-btn {
  padding: 5px 14px;
  font-size: var(--fs-small);
  border-radius: 7px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.05);
  color: #c9d1e0;
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}

.page-btn:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.09);
  border-color: rgba(61, 214, 183, 0.35);
  color: #eef2ff;
}

.page-btn:disabled {
  opacity: 0.4;
  cursor: default;
}

.page-indicator {
  font-size: var(--fs-small);
  color: #a8b3cf;
  min-width: 60px;
  text-align: center;
}

/* Grid — square (1:1) thumbnails, mirroring what square art itself will look like */
.art-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 14px;
}

.art-card {
  display: flex;
  flex-direction: column;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(14, 16, 24, 0.6);
  transition: border-color 0.15s, transform 0.15s;
  cursor: pointer;
}

.art-card:hover {
  border-color: rgba(61, 214, 183, 0.4);
  transform: translateY(-2px);
}

.art-card:not(.has-art) {
  opacity: 0.7;
}

.art-area {
  aspect-ratio: 1 / 1;
  background: #0a0b12;
  display: flex;
  align-items: center;
  justify-content: center;
  position: relative;
  overflow: hidden;
}

.art-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.no-art-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  color: rgba(255, 255, 255, 0.3);
  font-size: var(--fs-caption);
  text-align: center;
}

.art-meta {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.art-title {
  font-size: var(--fs-meta);
  font-weight: 500;
  color: #c9d1e0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
  min-width: 0;
}

.art-year {
  font-size: var(--fs-caption);
  color: #6b7a99;
  flex-shrink: 0;
}

@media (max-width: 700px) {
  .header-actions {
    gap: 8px;
  }

  .search-input {
    width: 120px;
  }

  .art-grid {
    grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
    gap: 10px;
  }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .page-header h2 { color: var(--text-primary); }
:root[data-theme='light'] .stat-cached { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .stat-sep { color: var(--text-tertiary); }
:root[data-theme='light'] .stat-total { color: var(--text-secondary); }
:root[data-theme='light'] .stat-missing { color: color-mix(in srgb, rgba(255, 180, 100, 0.7) 55%, black); }
:root[data-theme='light'] .search-input { color: var(--text-primary); }
:root[data-theme='light'] .search-input::placeholder { color: var(--text-tertiary); }
:root[data-theme='light'] .toolbar-select { color: var(--text-primary); }
:root[data-theme='light'] .toolbar-select option { background: var(--surface-soft); color: var(--text-primary); }
:root[data-theme='light'] .toolbar-label { color: var(--text-secondary); }
:root[data-theme='light'] .btn-refresh { color: var(--text-primary); }
:root[data-theme='light'] .btn-refresh:hover:not(:disabled) { color: var(--text-primary); }
:root[data-theme='light'] .section-note { color: var(--text-secondary); }
:root[data-theme='light'] .state-msg { color: var(--text-secondary); }
:root[data-theme='light'] .plex-only-note { color: var(--text-secondary); }
:root[data-theme='light'] .page-btn { color: var(--text-primary); }
:root[data-theme='light'] .page-btn:hover:not(:disabled) { color: var(--text-primary); }
:root[data-theme='light'] .page-indicator { color: var(--text-secondary); }
:root[data-theme='light'] .art-card { background: var(--surface); }
:root[data-theme='light'] .art-area { background: var(--surface-soft); }
:root[data-theme='light'] .no-art-placeholder { color: var(--text-tertiary); }
:root[data-theme='light'] .art-title { color: var(--text-primary); }
:root[data-theme='light'] .art-year { color: var(--text-secondary); }
</style>
