<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDriftKeys } from '@/composables/useDriftKeys'
import LogoEditorModal from '@/components/LogoEditorModal.vue'
import { useArtLibraryCache } from '@/composables/useArtLibraryCache'
import { usePagedItems } from '@/composables/usePagedItems'
import { useLibraryGroupPreference } from '@/composables/useLibraryGroupPreference'
import { compareTitles } from '@/services/sortTitle'
import { getApiBase } from '@/services/apiBase'

type LogoItem = {
  key: string
  title: string
  year?: number | string
  logo_url?: string | null
  tmdb_id?: number | null
  is_tv?: boolean
  addedAt?: number | null
  labels?: string[]
}

const route = useRoute()
const { items, loading, fetchItems, updateItem } = useArtLibraryCache<LogoItem>('logos')
const filter = ref<'all' | 'has_logo' | 'missing'>('all')
const sortBy = ref<'title_asc' | 'title_desc' | 'year_desc' | 'year_asc' | 'added_desc' | 'added_asc'>('title_asc')
const filterLabel = ref('')
const search = ref('')
const failedImages = ref<Set<string>>(new Set())
const refreshingKeys = ref<Set<string>>(new Set())
const selectedItem = ref<LogoItem | null>(null)

const isTV = computed(() => route.name === 'tv-logos')
const libraryId = computed(() => (route.query.library as string) || '')
// Phase 8a -- see App.vue's resolveLibraryTarget() for where this comes from.
const serverId = computed(() => (route.query.server as string) || '')

// Same "Show posters from" live-preference control Movies/TV Shows already
// have (Quirk #85) -- this page's `logo_url` comes from the exact same
// merged-grid dedup those two grids use, so which linked server's row wins
// was already being decided by that same setting; this just lets it be
// changed from here too, instead of only from Movies/TV Shows. `mediaType`
// is fixed at this component's own creation (route.name doesn't change
// without a full remount between /movies/logos and /tv-shows/logos).
const libraryGroupPref = useLibraryGroupPreference(isTV.value ? 'tv' : 'movie')
async function onPreferredServerChange(serverId: string) {
  if (!libraryId.value) return
  const ok = await libraryGroupPref.setPreferred(libraryId.value, serverId)
  if (ok) refresh()
}

const withLogo = computed(() => items.value.filter(m => m.logo_url))
const withoutLogo = computed(() => items.value.filter(m => !m.logo_url))

// Labels already come back on every item from GET /api/movies|/api/tv-shows
// (same bulk response Movies/TV Shows themselves use) -- no extra fetch needed.
const allLabels = computed(() => {
  const labels = new Set<string>()
  items.value.forEach(m => (m.labels || []).forEach(l => labels.add(l)))
  return Array.from(labels).sort()
})

const displayItems = computed(() => {
  let list = items.value

  // Filter
  if (filter.value === 'has_logo') list = list.filter(m => m.logo_url && !failedImages.value.has(m.key))
  else if (filter.value === 'missing') list = list.filter(m => !m.logo_url || failedImages.value.has(m.key))

  // Filter by label
  if (filterLabel.value) list = list.filter(m => (m.labels || []).includes(filterLabel.value))

  // Search
  const q = search.value.trim().toLowerCase()
  if (q) list = list.filter(m => m.title.toLowerCase().includes(q))

  // Sort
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
  fetchItems(isTV.value, libraryId.value, undefined, serverId.value)
}

function openEditor(item: LogoItem) {
  selectedItem.value = { ...item, is_tv: isTV.value }
}

function onImgError(key: string) {
  failedImages.value = new Set([...failedImages.value, key])
}

function onLogoUpdated(newLogoUrl: string | null) {
  if (selectedItem.value && newLogoUrl) {
    const key = selectedItem.value.key
    updateItem(key, { logo_url: newLogoUrl } as Partial<LogoItem>)
    failedImages.value = new Set([...failedImages.value].filter(k => k !== key))
  }
}

// Per-card refresh, like the Backdrops page: downloads this one logo again from
// its server (the page-level Refresh only re-reads Simposter's own list).
async function handleRefreshLogo(item: LogoItem) {
  if (refreshingKeys.value.has(item.key)) return
  refreshingKeys.value = new Set(refreshingKeys.value).add(item.key)
  try {
    const apiBase = getApiBase()
    const params = new URLSearchParams({ meta: '1', force_refresh: '1', is_tv: isTV.value ? '1' : '0' })
    const res = await fetch(`${apiBase}/api/logo/${encodeURIComponent(item.key)}?${params.toString()}`)
    if (res.ok) {
      const data = await res.json()
      if (data.url) {
        updateItem(item.key, { logo_url: `${apiBase}${data.url}` } as Partial<LogoItem>)
        failedImages.value = new Set([...failedImages.value].filter(k => k !== item.key))
      }
    }
  } catch {
    /* non-critical -- the card keeps showing what it had */
  } finally {
    const next = new Set(refreshingKeys.value)
    next.delete(item.key)
    refreshingKeys.value = next
  }
}

watch(libraryId, (newLib) => {
  refresh()
  libraryGroupPref.load(newLib || '')
})
// Logo changed on a server after Simposter sent it (poster_drift.py).
const router = useRouter()
const drift = useDriftKeys()
const assetChanged = (item: { key: string; other_servers?: { rating_key: string }[] | null }) =>
  drift.changed([item.key, ...(item.other_servers || []).map(s => s.rating_key)], 'logo')
const openDrift = () => router.push({ name: 'history', query: { tab: 'drift' } })

onMounted(() => {
  drift.load()
  refresh()
  libraryGroupPref.load(libraryId.value)
})
</script>

<template>
  <div class="logos-view">
    <div class="page-header">
      <h2 class="page-title">Logos</h2>
      <div class="header-actions">
        <div class="stats">
          <span class="stat-cached">{{ withLogo.length }} cached</span>
          <span class="stat-sep">/</span>
          <span class="stat-total">{{ items.length }} total</span>
          <span v-if="withoutLogo.length > 0" class="stat-missing">
            ({{ withoutLogo.length }} missing)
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
          <option value="has_logo">Has logo</option>
          <option value="missing">Missing logo</option>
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

    <div v-if="loading" class="state-msg">Loading logos...</div>

    <div v-else-if="displayItems.length === 0" class="state-msg">
      <template v-if="search">No results for "{{ search }}".</template>
      <template v-else-if="filter === 'missing'">No items are missing a logo.</template>
      <template v-else-if="filter === 'has_logo'">No logos cached yet. Run a library scan.</template>
      <template v-else-if="withLogo.length === 0">
        No clearlogos found on your media server for this library. Run a library scan to check for clearlogos.
      </template>
    </div>

    <div v-else class="logo-grid">
      <div
        v-for="item in pagedItems"
        :key="item.key"
        class="logo-card"
        :class="{
          'has-logo': !!item.logo_url && !failedImages.has(item.key),
          'no-logo': !item.logo_url || failedImages.has(item.key),
        }"
        title="Click to edit logo"
        @click="openEditor(item)"
      >
        <div class="logo-area">
          <button
            v-if="assetChanged(item)"
            class="changed-badge"
            title="This logo was changed on the server after Simposter sent it. Click to see it in History."
            @click.stop="openDrift"
          >Changed</button>
          <img
            v-if="item.logo_url && !failedImages.has(item.key)"
            :src="item.logo_url"
            :alt="item.title"
            class="logo-img"
            @error="onImgError(item.key)"
          />
          <div v-else class="no-logo-placeholder">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" opacity="0.35"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9l4-4 4 4 4-4 4 4"/><circle cx="8.5" cy="14.5" r="1.5"/></svg>
            <span>No logo cached</span>
          </div>
          <button
            class="refresh-btn"
            title="Download this logo again from its server"
            :class="{ spinning: refreshingKeys.has(item.key) }"
            @click.stop="handleRefreshLogo(item)"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="23 4 23 10 17 10" />
              <polyline points="1 20 1 14 7 14" />
              <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
            </svg>
          </button>
        </div>
        <div class="logo-meta">
          <span class="logo-title">{{ item.title }}</span>
          <span v-if="item.year" class="logo-year">{{ item.year }}</span>
        </div>
      </div>
    </div>

    <div v-if="!loading && displayItems.length > 0" class="pagination-bar">
      <button class="page-btn" @click="prevPage" :disabled="page === 1">Prev</button>
      <span class="page-indicator">{{ page }} / {{ totalPages }}</span>
      <button class="page-btn" @click="nextPage" :disabled="page === totalPages">Next</button>
    </div>
  </div>

  <LogoEditorModal
    v-if="selectedItem"
    :item="selectedItem"
    @close="selectedItem = null"
    @updated="onLogoUpdated"
  />
</template>

<style scoped>
.logos-view {
  display: flex;
  flex-direction: column;
  gap: 16px;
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

.state-msg {
  padding: 40px 20px;
  text-align: center;
  color: #a8b3cf;
  font-size: var(--fs-body);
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

/* Grid — wider cards for landscape logos */
.logo-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 14px;
}

.logo-card {
  display: flex;
  flex-direction: column;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(14, 16, 24, 0.6);
  transition: border-color 0.15s, transform 0.15s;
  cursor: pointer;
}

.logo-card:hover {
  border-color: rgba(61, 214, 183, 0.4);
  transform: translateY(-2px);
}

.logo-card.no-logo {
  opacity: 0.7;
}

/* Logo display area — 3:1 aspect, dark background */
.logo-area {
  aspect-ratio: 3 / 1;
  background: #0a0b12;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 14px;
  position: relative;
}

.refresh-btn {
  position: absolute;
  top: 6px;
  right: 6px;
  padding: 6px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.45);
  backdrop-filter: blur(8px);
  color: #d7e6ff;
  border: 1px solid rgba(255, 255, 255, 0.12);
  opacity: 0;
  transform: translateY(-6px);
  transition: background-color 0.18s ease, border-color 0.18s ease, color 0.18s ease, opacity 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
  cursor: pointer;
  display: flex;
}

.logo-card:hover .refresh-btn {
  opacity: 1;
  transform: translateY(0);
}

.refresh-btn:hover {
  background: rgba(61, 214, 183, 0.18);
  color: #3dd6b7;
  border-color: rgba(61, 214, 183, 0.5);
}

.refresh-btn.spinning {
  opacity: 1;
}

.refresh-btn.spinning svg {
  animation: spin 0.9s linear infinite;
}

.logo-img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
}

.no-logo-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  color: rgba(255, 255, 255, 0.3);
  font-size: var(--fs-caption);
  text-align: center;
}

/* Title/year row below the logo */
.logo-meta {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.logo-title {
  font-size: var(--fs-meta);
  font-weight: 500;
  color: #c9d1e0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
  min-width: 0;
}

.logo-year {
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

  .logo-grid {
    grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
    gap: 10px;
  }
}

.changed-badge {
  position: absolute;
  top: 6px;
  left: 6px;
  z-index: 2;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid rgba(251, 191, 36, 0.6);
  background: rgba(30, 22, 6, 0.75);
  color: #fbbf24;
  font-size: var(--fs-caption);
  font-weight: 600;
  cursor: pointer;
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
:root[data-theme='light'] .state-msg { color: var(--text-secondary); }
:root[data-theme='light'] .page-btn { color: var(--text-primary); }
:root[data-theme='light'] .page-btn:hover:not(:disabled) { color: var(--text-primary); }
:root[data-theme='light'] .page-indicator { color: var(--text-secondary); }
:root[data-theme='light'] .logo-card { background: var(--surface); }
:root[data-theme='light'] .refresh-btn:hover { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .no-logo-placeholder { color: var(--text-tertiary); }
:root[data-theme='light'] .logo-title { color: var(--text-primary); }
:root[data-theme='light'] .logo-year { color: var(--text-secondary); }
</style>
