<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { libraryInfo } from '@/services/libraryLabel'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import SendToServerModal from '@/components/editor/SendToServerModal.vue'

type LocalAsset = {
  filename: string
  path: string
  full_path: string
  size: number
  modified: string
  folder: string
  library_id?: string
  library_name?: string
  movie_title?: string
  movie_year?: string | number | null
  rating_key?: string
  is_tv?: boolean
}

type ResendResult = {
  path: string
  rating_key?: string
  title?: string
  status: 'ok' | 'skipped' | 'error'
  reason?: string
  sent_to?: string[]
  not_reached?: string[]
}

type DeleteResult = {
  path: string
  status: 'ok' | 'error'
  reason?: string
}

const localAssets = ref<LocalAsset[]>([])
const localAssetsLoading = ref(false)
const localAssetsError = ref<string | null>(null)
const assetSearchQuery = ref('')
const assetFolderFilter = ref('')
const selectedAsset = ref<LocalAsset | null>(null)
const showModal = ref(false)
const deletingAsset = ref(false)
const showMovieTitles = ref(false)

// Multi-select + bulk resend/delete
const selectedPaths = ref<Set<string>>(new Set())
const resending = ref(false)
const resendSummary = ref<string | null>(null)
const bulkDeleting = ref(false)
const bulkDeleteSummary = ref<string | null>(null)

// Thumbnail size (grid column width), remembered per browser.
const THUMB_KEY = 'simposter-local-assets-thumb-size'
const readThumbSize = () => {
  try {
    const v = Number(localStorage.getItem(THUMB_KEY))
    return v >= 120 && v <= 480 ? v : 220
  } catch {
    return 220
  }
}
const thumbSize = ref(readThumbSize())
const onThumbSizeChange = () => {
  try {
    localStorage.setItem(THUMB_KEY, String(thumbSize.value))
  } catch {
    // storage unavailable
  }
}

const route = useRoute()
const apiBase = getApiBase()
const settings = useSettingsStore()

// Local assets functions
const fetchLocalAssets = async () => {
  localAssetsLoading.value = true
  localAssetsError.value = null
  try {
    const res = await fetch(`${apiBase}/api/local-assets`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    localAssets.value = data.assets || []
  } catch (err: unknown) {
    localAssetsError.value = err instanceof Error ? err.message : 'Failed to load local assets'
  } finally {
    localAssetsLoading.value = false
  }
}



// The library ids and names that count as "this library": the library itself,
// plus every library in its library group. A file saved while editing a movie's
// Jellyfin copy carries the Jellyfin library's id, so matching only the page's
// own library id hid it on the group's Plex page (and vice versa).
const libraryScope = (libraryId: string) => {
  const ids = new Set<string>([libraryId])
  const names = new Set<string>()
  const info = libraryInfo(libraryId)
  if (info?.label) names.add(info.label.toLowerCase())
  for (const g of settings.libraryGroups.value || []) {
    const members = g.members || []
    if (!members.some(m => String(m.libraryId) === libraryId)) continue
    if (g.name) names.add(g.name.toLowerCase())
    for (const m of members) {
      ids.add(String(m.libraryId))
      if (m.libraryName) names.add(m.libraryName.toLowerCase())
      const mInfo = libraryInfo(String(m.libraryId))
      if (mInfo?.label) names.add(mInfo.label.toLowerCase())
    }
  }
  return { ids, names }
}

// Checks embedded metadata first, falls back to the folder path for older
// assets saved without metadata.
const assetBelongsToLibrary = (asset: LocalAsset, scope: { ids: Set<string>; names: Set<string> }): boolean => {
  if (asset.library_id) return scope.ids.has(String(asset.library_id))
  if (!asset.folder) return false
  // Match any folder in the path against a library name. The old check looked
  // for "/<name>", so a folder at the start of the path ("Movies/Title") never
  // matched.
  return asset.folder.split(/[\\/]/).some(part => scope.names.has(part.toLowerCase()))
}

const getDisplayName = (asset: LocalAsset): string => {
  const title = asset.movie_title || ''
  const year = asset.movie_year ? ` (${asset.movie_year})` : ''
  if (showMovieTitles.value && title) {
    return `${title}${year}`
  }
  return asset.filename
}

const activeLibraryId = computed(() => {
  const fromRoute = (route.query.library as string) || ''
  if (fromRoute) return String(fromRoute)
  const firstLib = settings.plex.value.libraryMappings && settings.plex.value.libraryMappings[0]
  if (firstLib?.id) return String(firstLib.id)
  return settings.plex.value.movieLibraryName ? String(settings.plex.value.movieLibraryName) : ''
})

// Assets in the current library (before the search/folder filters)
const libraryAssets = computed(() => {
  if (!activeLibraryId.value || !libraryInfo(activeLibraryId.value)) return localAssets.value
  const scope = libraryScope(activeLibraryId.value)
  return localAssets.value.filter(asset => assetBelongsToLibrary(asset, scope))
})

// Folders of the assets in the current library (not every library), so the
// dropdown never offers a folder whose files are all filtered out.
const assetFolders = computed(() => {
  const folders = new Set<string>()
  libraryAssets.value.forEach(asset => {
    if (asset.folder) folders.add(asset.folder)
  })
  return Array.from(folders).sort()
})

// Filter assets by search, folder, and library
const filteredAssets = computed(() => {
  let result = libraryAssets.value

  // Filter by search query
  if (assetSearchQuery.value.trim()) {
    const query = assetSearchQuery.value.toLowerCase()
    result = result.filter(asset =>
      getDisplayName(asset).toLowerCase().includes(query) ||
      asset.filename.toLowerCase().includes(query) ||
      asset.folder.toLowerCase().includes(query)
    )
  }

  // Filter by folder
  if (assetFolderFilter.value) {
    result = result.filter(asset => asset.folder === assetFolderFilter.value)
  }

  return result
})

// --- Multi-select + bulk resend/delete ---
// Selection itself applies to any asset (delete doesn't need a Plex rating key), but
// only assets saved with one (added when the resend feature shipped) can actually be
// resent — older files predate that metadata and have no reliable way to know which
// Plex item they belong to. The resend endpoint already reports those as "skipped"
// individually, so a mixed selection just resends what it can.
const canResend = (asset: LocalAsset) => !!asset.rating_key

const selectedCount = computed(() => selectedPaths.value.size)

const allVisibleSelected = computed(() =>
  filteredAssets.value.length > 0 &&
  filteredAssets.value.every(a => selectedPaths.value.has(a.path))
)

const isSelected = (asset: LocalAsset) => selectedPaths.value.has(asset.path)

const toggleSelect = (asset: LocalAsset) => {
  const next = new Set(selectedPaths.value)
  if (next.has(asset.path)) next.delete(asset.path)
  else next.add(asset.path)
  selectedPaths.value = next
}

const toggleSelectAllVisible = () => {
  if (allVisibleSelected.value) {
    const next = new Set(selectedPaths.value)
    filteredAssets.value.forEach(a => next.delete(a.path))
    selectedPaths.value = next
  } else {
    const next = new Set(selectedPaths.value)
    filteredAssets.value.forEach(a => next.add(a.path))
    selectedPaths.value = next
  }
}

const clearSelection = () => {
  selectedPaths.value = new Set()
}

// Servers a saved poster can be resent to: every server in its library's
// group (or just the library's own server when it isn't grouped).
const serversForAsset = (asset: LocalAsset): string[] => {
  if (!asset.library_id) return []
  const id = String(asset.library_id)
  for (const g of settings.libraryGroups.value || []) {
    const members = g.members || []
    if (members.some(m => String(m.libraryId) === id)) {
      return Array.from(new Set(members.map(m => m.serverId).filter(Boolean)))
    }
  }
  const own = libraryInfo(id)?.serverId
  return own ? [own] : []
}

const resendPaths = ref<string[]>([])
const showResendModal = ref(false)
const resendOptions = computed(() => {
  const ids = new Set<string>()
  for (const path of resendPaths.value) {
    const asset = localAssets.value.find(a => a.path === path)
    if (asset && canResend(asset)) serversForAsset(asset).forEach(sid => ids.add(sid))
  }
  return Array.from(ids).map(sid => ({ server_id: sid, label: mediaServerLabel(sid, settings.mediaServers.value) }))
})

// Opens the server picker when there's a choice to make; with a single
// possible server it sends straight away (after a confirm).
const startResend = (paths: string[]) => {
  if (paths.length === 0) return
  resendPaths.value = paths
  const options = resendOptions.value
  if (options.length > 1) {
    showResendModal.value = true
    return
  }
  const label = options[0]?.label || 'its media server'
  if (!window.confirm(`Resend ${paths.length} poster(s) to ${label}?`)) return
  runResend(paths, options.length ? options.map(o => o.server_id) : null)
}

const onResendModalConfirm = (serverIds: string[]) => {
  showResendModal.value = false
  runResend(resendPaths.value, serverIds)
}

const runResend = async (paths: string[], targets: string[] | null) => {
  resending.value = true
  resendSummary.value = null
  try {
    const res = await fetch(`${apiBase}/api/local-assets/resend`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(targets ? { paths, targets } : { paths })
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    const results: ResendResult[] = data.results || []
    const ok = results.filter(r => r.status === 'ok').length
    const skipped = results.filter(r => r.status === 'skipped').length
    const failed = results.filter(r => r.status === 'error').length
    const partial = results.filter(r => r.status === 'ok' && r.not_reached?.length).length
    const parts = [`${ok} sent`]
    if (partial) parts.push(`${partial} not found on every selected server`)
    if (skipped) parts.push(`${skipped} skipped`)
    if (failed) parts.push(`${failed} failed`)
    resendSummary.value = parts.join(', ')
    if (paths.length > 1) clearSelection()
  } catch (err: unknown) {
    resendSummary.value = `Failed: ${err instanceof Error ? err.message : 'Unknown error'}`
  } finally {
    resending.value = false
    setTimeout(() => { resendSummary.value = null }, 6000)
  }
}

const bulkResend = () => startResend(Array.from(selectedPaths.value))

const bulkDelete = async () => {
  if (selectedPaths.value.size === 0) return
  if (!window.confirm(`Delete ${selectedPaths.value.size} poster(s)? This cannot be undone.`)) return

  const paths = Array.from(selectedPaths.value)
  bulkDeleting.value = true
  bulkDeleteSummary.value = null
  try {
    const res = await fetch(`${apiBase}/api/local-assets/delete-bulk`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ paths })
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    const results: DeleteResult[] = data.results || []
    const deletedPaths = new Set(results.filter(r => r.status === 'ok').map(r => r.path))
    const failed = results.filter(r => r.status === 'error').length

    localAssets.value = localAssets.value.filter(a => !deletedPaths.has(a.path))
    if (selectedAsset.value && deletedPaths.has(selectedAsset.value.path)) closeModal()

    bulkDeleteSummary.value = failed ? `${deletedPaths.size} deleted, ${failed} failed` : `${deletedPaths.size} deleted`
    clearSelection()
  } catch (err: unknown) {
    bulkDeleteSummary.value = `Failed: ${err instanceof Error ? err.message : 'Unknown error'}`
  } finally {
    bulkDeleting.value = false
    setTimeout(() => { bulkDeleteSummary.value = null }, 6000)
  }
}

// Format file size
const formatFileSize = (bytes: number): string => {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

// Format date
const formatDate = (isoDate: string): string => {
  const date = new Date(isoDate)
  return date.toLocaleString()
}

// Modal functions
const openModal = (asset: LocalAsset) => {
  selectedAsset.value = asset
  showModal.value = true
}

const closeModal = () => {
  showModal.value = false
  selectedAsset.value = null
  renaming.value = false
}

// Rename (modal)
const renaming = ref(false)
const renameValue = ref('')
const renameError = ref<string | null>(null)
const renameSaving = ref(false)

const startRename = () => {
  if (!selectedAsset.value) return
  const name = selectedAsset.value.filename
  const dot = name.lastIndexOf('.')
  renameValue.value = dot > 0 ? name.slice(0, dot) : name
  renameError.value = null
  renaming.value = true
}

const saveRename = async () => {
  const asset = selectedAsset.value
  if (!asset || !renameValue.value.trim()) return
  renameSaving.value = true
  renameError.value = null
  try {
    const res = await fetch(`${apiBase}/api/local-assets/rename`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: asset.path, new_name: renameValue.value.trim() })
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `API error ${res.status}`)
    const oldPath = asset.path
    const listed = localAssets.value.find(a => a.path === oldPath)
    for (const target of [asset, listed]) {
      if (!target) continue
      target.path = data.path
      target.filename = data.filename
      if (data.full_path) target.full_path = data.full_path
    }
    if (selectedPaths.value.has(oldPath)) {
      const next = new Set(selectedPaths.value)
      next.delete(oldPath)
      next.add(data.path)
      selectedPaths.value = next
    }
    renaming.value = false
  } catch (err: unknown) {
    renameError.value = err instanceof Error ? err.message : 'Rename failed'
  } finally {
    renameSaving.value = false
  }
}

// Delete asset
const deleteAsset = async (asset: LocalAsset) => {
  if (!window.confirm(`Are you sure you want to delete "${asset.filename}"? This cannot be undone.`)) {
    return
  }

  deletingAsset.value = true
  try {
    const res = await fetch(`${apiBase}/api/local-assets/${asset.path}`, {
      method: 'DELETE'
    })
    if (!res.ok) throw new Error(`Failed to delete: ${res.status}`)

    // Remove from local list
    localAssets.value = localAssets.value.filter(a => a.path !== asset.path)

    // Close modal if this was the selected asset
    if (selectedAsset.value?.path === asset.path) {
      closeModal()
    }
  } catch (err: unknown) {
    alert(`Failed to delete file: ${err instanceof Error ? err.message : 'Unknown error'}`)
  } finally {
    deletingAsset.value = false
  }
}

onMounted(() => {
  fetchLocalAssets()
})
</script>

<template>
  <div class="local-assets-view">
    <div class="header">
      <div>
        <h1 class="page-title">Local Assets</h1>
        <p class="subtitle">Browse and manage saved posters from the output folder</p>
      </div>
      <button class="btn-refresh" @click="fetchLocalAssets" :disabled="localAssetsLoading">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <polyline points="1 4 1 10 7 10"/>
          <path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/>
        </svg>
        Refresh
      </button>
    </div>

    <!-- Filters -->
    <div class="assets-filters">
      <input aria-label="Search assets"
        v-model="assetSearchQuery"
        type="text"
        placeholder="Search assets..."
        class="filter-input"
      />
      <label class="toggle show-titles-toggle">
        <input type="checkbox" v-model="showMovieTitles" />
        <span class="toggle-slider"></span>
        <span class="toggle-label">
          {{ showMovieTitles ? 'Show movie titles' : 'Show filenames' }}
        </span>
      </label>
      <select aria-label="Folder" v-model="assetFolderFilter" class="filter-select">
        <option value="">All Folders</option>
        <option v-for="folder in assetFolders" :key="folder" :value="folder">
          {{ folder }}
        </option>
      </select>
      <label class="thumb-size" title="Thumbnail size">
        <span>Size</span>
        <input type="range" min="120" max="480" step="20" v-model.number="thumbSize" @change="onThumbSizeChange" />
      </label>
      <div class="asset-count">
        {{ filteredAssets.length }} {{ filteredAssets.length === 1 ? 'asset' : 'assets' }}
      </div>
      <label v-if="filteredAssets.length > 0" class="select-all-label">
        <input type="checkbox" :checked="allVisibleSelected" @change="toggleSelectAllVisible" />
        Select all
      </label>
    </div>

    <!-- Bulk selection action bar -->
    <div v-if="selectedCount > 0" class="selection-bar">
      <span>{{ selectedCount }} selected</span>
      <button class="btn-resend-bulk" @click="bulkResend" :disabled="resending || bulkDeleting">
        {{ resending ? 'Resending...' : `Resend ${selectedCount}` }}
      </button>
      <button class="btn-delete-bulk" @click="bulkDelete" :disabled="resending || bulkDeleting">
        {{ bulkDeleting ? 'Deleting...' : `Delete ${selectedCount}` }}
      </button>
      <button class="btn-clear-selection" @click="clearSelection" :disabled="resending || bulkDeleting">Clear</button>
    </div>
    <div v-if="resendSummary" class="resend-summary">{{ resendSummary }}</div>
    <div v-if="bulkDeleteSummary" class="resend-summary">{{ bulkDeleteSummary }}</div>

    <!-- Assets Grid -->
    <div v-if="localAssetsLoading" class="loading">
      <div class="spinner"></div>
      <p>Loading assets...</p>
    </div>
    <div v-else-if="localAssetsError" class="error">
      <p>{{ localAssetsError }}</p>
      <button class="btn-retry" @click="fetchLocalAssets">Retry</button>
    </div>
    <div v-else-if="filteredAssets.length === 0" class="empty-state">
      <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
        <path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/>
        <polyline points="13 2 13 9 20 9"/>
      </svg>
      <p class="empty-title">No local assets found</p>
      <p class="empty-hint">Saved posters will appear here</p>
    </div>
    <div v-else class="assets-grid" :style="{ gridTemplateColumns: `repeat(auto-fill, minmax(${thumbSize}px, 1fr))` }">
      <div
        v-for="asset in filteredAssets"
        :key="asset.path"
        class="asset-card"
        :class="{ selected: isSelected(asset) }"
      >
        <div class="asset-image" @click="openModal(asset)">
          <img
            :src="`${apiBase}/api/local-assets/${asset.path}`"
            :alt="asset.filename"
            loading="lazy"
          />
          <div class="image-overlay">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="11" cy="11" r="8"/>
              <path d="M21 21l-4.35-4.35"/>
              <path d="M11 8v6"/>
              <path d="M8 11h6"/>
            </svg>
          </div>
          <input
            type="checkbox"
            class="asset-select"
            :checked="isSelected(asset)"
            :title="canResend(asset) ? 'Select for bulk resend/delete' : 'Select for bulk delete (no Plex rating key saved — can\'t be resent, saved before that feature was added)'"
            @click.stop="toggleSelect(asset)"
          />
          <button class="btn-delete" @click.stop="deleteAsset(asset)" :disabled="deletingAsset">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M3 6h18"/>
              <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
            </svg>
          </button>
        </div>
        <div class="asset-info">
          <p class="asset-filename" :title="getDisplayName(asset)">{{ getDisplayName(asset) }}</p>
          <p v-if="showMovieTitles && asset.filename" class="asset-subtitle" :title="asset.filename">
            📄 {{ asset.filename }}
          </p>
          <div class="asset-meta">
            <span class="asset-size">{{ formatFileSize(asset.size) }}</span>
            <span class="asset-date">{{ formatDate(asset.modified) }}</span>
          </div>
          <p v-if="asset.library_name" class="asset-library" :title="`Library: ${asset.library_name}`">
            📚 {{ asset.library_name }}
          </p>
          <p v-else-if="asset.folder" class="asset-folder">📁 {{ asset.folder }}</p>
        </div>
      </div>
    </div>

    <!-- Modal -->
    <div v-if="showModal && selectedAsset" class="modal-overlay" @click="closeModal">
      <div class="modal-content" @click.stop>
        <button class="modal-close" @click="closeModal">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M18 6L6 18"/>
            <path d="M6 6l12 12"/>
          </svg>
        </button>
        <img
          :src="`${apiBase}/api/local-assets/${selectedAsset.path}`"
          :alt="selectedAsset.filename"
          class="modal-image"
        />
        <div class="modal-info">
          <h3>{{ getDisplayName(selectedAsset) }}</h3>
          <p v-if="showMovieTitles && selectedAsset.filename" class="modal-subtitle" :title="selectedAsset.filename">
            📄 {{ selectedAsset.filename }}
          </p>
          <p class="modal-path">{{ selectedAsset.full_path }}</p>
          <div class="modal-details">
            <span>{{ formatFileSize(selectedAsset.size) }}</span>
            <span>•</span>
            <span>{{ formatDate(selectedAsset.modified) }}</span>
            <span v-if="selectedAsset.library_name">•</span>
            <span v-if="selectedAsset.library_name">📚 {{ selectedAsset.library_name }}</span>
            <span v-else-if="selectedAsset.folder">•</span>
            <span v-else-if="selectedAsset.folder">📁 {{ selectedAsset.folder }}</span>
          </div>
          <div v-if="renaming" class="rename-row">
            <input
              v-model="renameValue"
              class="rename-input"
              type="text"
              @keyup.enter="saveRename"
              @keyup.esc="renaming = false"
            />
            <button class="btn-modal-action" @click="saveRename" :disabled="renameSaving || !renameValue.trim()">
              {{ renameSaving ? 'Saving...' : 'Save' }}
            </button>
            <button class="btn-modal-action secondary" @click="renaming = false" :disabled="renameSaving">Cancel</button>
          </div>
          <p v-if="renaming" class="rename-hint">The extension is kept. Kometa asset folders and "save to asset folder on send" expect the poster / SeasonNN names.</p>
          <p v-if="renameError" class="rename-error">{{ renameError }}</p>
          <div class="modal-actions">
            <button
              class="btn-modal-action"
              @click="startResend([selectedAsset.path])"
              :disabled="resending || !canResend(selectedAsset)"
              :title="canResend(selectedAsset) ? 'Resend this poster to a media server' : 'Saved before resend support was added (no rating key in the file)'"
            >
              {{ resending ? 'Resending...' : 'Resend' }}
            </button>
            <button v-if="!renaming" class="btn-modal-action secondary" @click="startRename">Rename</button>
          <button class="btn-delete-modal" @click="deleteAsset(selectedAsset)" :disabled="deletingAsset">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M3 6h18"/>
              <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
            </svg>
            Delete
          </button>
          </div>
          <div v-if="resendSummary" class="resend-summary">{{ resendSummary }}</div>
        </div>
      </div>
    </div>

    <SendToServerModal
      v-if="showResendModal"
      :options="resendOptions"
      @close="showResendModal = false"
      @send="onResendModalConfirm"
    />
  </div>
</template>

<style scoped>
.local-assets-view {
  padding: 1.5rem;
  max-width: 100%;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 2rem;
}

.header h1 {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin: 0 0 0.5rem 0;
  color: var(--text-primary, #fff);
  font-size: 2rem;
  font-weight: 700;
}

.header h1 svg {
  color: var(--accent, #3dd6b7);
}

.subtitle {
  margin: 0;
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
}

.assets-filters {
  display: flex;
  gap: 1rem;
  margin-bottom: 1.5rem;
  align-items: center;
  padding: 1rem;
  background: var(--surface, #1a1f2e);
  border-radius: 8px;
  border: 1px solid var(--border, #2a2f3e);
}

.filter-input {
  flex: 1;
  padding: 0.75rem;
  background: var(--input-bg, #242933);
  color: var(--text-primary, #fff);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 4px;
  font-size: var(--fs-body);
}

.filter-input:focus {
  outline: none;
  border-color: var(--accent, #3dd6b7);
}

.filter-select {
  padding: 0.75rem;
  background: var(--input-bg, #242933);
  color: var(--text-primary, #fff);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 4px;
  font-size: var(--fs-body);
  min-width: 200px;
}

.filter-select:focus {
  outline: none;
  border-color: var(--accent, #3dd6b7);
}

.toggle {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.45rem 0.75rem;
  background: var(--input-bg, #242933);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 6px;
  cursor: pointer;
}

.toggle input {
  display: none;
}

.toggle-slider {
  width: 42px;
  height: 22px;
  background: var(--border, #2a2f3e);
  border-radius: 999px;
  position: relative;
  transition: background 0.2s;
}

.toggle-slider::after {
  content: "";
  position: absolute;
  top: 3px;
  left: 3px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #fff;
  transition: transform 0.2s ease;
}

.toggle input:checked + .toggle-slider {
  background: var(--accent, #3dd6b7);
}

.toggle input:checked + .toggle-slider::after {
  transform: translateX(20px);
}

.toggle-label {
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
  white-space: nowrap;
}

.asset-count {
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
  font-weight: 500;
  padding: 0.75rem 1rem;
  background: rgba(61, 214, 183, 0.1);
  border-radius: 4px;
  white-space: nowrap;
}

.select-all-label {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
  white-space: nowrap;
  cursor: pointer;
}

.selection-bar {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.75rem 1rem;
  margin-bottom: 1rem;
  background: rgba(91, 141, 238, 0.12);
  border: 1px solid rgba(91, 141, 238, 0.35);
  border-radius: 8px;
  color: #d7e6ff;
  font-size: var(--fs-body);
  font-weight: 600;
}

.btn-resend-bulk {
  padding: 0.5rem 1rem;
  background: rgba(91, 141, 238, 0.3);
  border: 1px solid rgba(91, 141, 238, 0.6);
  border-radius: 6px;
  color: #8ab4f8;
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease, opacity 0.15s ease, transform 0.15s ease, box-shadow 0.15s ease;
}

.btn-resend-bulk:hover:not(:disabled) {
  background: rgba(91, 141, 238, 0.45);
}

.btn-resend-bulk:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-delete-bulk {
  padding: 0.5rem 1rem;
  background: rgba(255, 107, 107, 0.25);
  border: 1px solid rgba(255, 107, 107, 0.6);
  border-radius: 6px;
  color: #ff8a8a;
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease, opacity 0.15s ease, transform 0.15s ease, box-shadow 0.15s ease;
}

.btn-delete-bulk:hover:not(:disabled) {
  background: rgba(255, 107, 107, 0.4);
}

.btn-delete-bulk:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-clear-selection {
  padding: 0.5rem 1rem;
  background: transparent;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 6px;
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
  cursor: pointer;
}

.btn-clear-selection:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.08);
}

.resend-summary {
  padding: 0.6rem 1rem;
  margin-bottom: 1rem;
  background: rgba(61, 214, 183, 0.1);
  border: 1px solid rgba(61, 214, 183, 0.3);
  border-radius: 8px;
  color: var(--accent, #3dd6b7);
  font-size: var(--fs-body);
  font-weight: 600;
}

.btn-refresh {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem 1.25rem;
  background: var(--accent, #3dd6b7);
  color: #000;
  border: none;
  border-radius: 4px;
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn-refresh:hover:not(:disabled) {
  background: #2bc4a3;
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(61, 214, 183, 0.3);
}

.btn-refresh:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 4rem 2rem;
  color: var(--text-secondary, #aaa);
}

.loading p {
  margin: 1rem 0 0 0;
  font-size: var(--fs-title);
}

.spinner {
  width: 40px;
  height: 40px;
  border: 3px solid rgba(255, 255, 255, 0.2);
  border-top-color: var(--accent, #3dd6b7);
  border-radius: 50%;
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.error {
  text-align: center;
  padding: 4rem 2rem;
  color: #ff6b6b;
}

.error p {
  margin: 0 0 1rem 0;
  font-size: var(--fs-title);
}

.btn-retry {
  padding: 0.75rem 1.5rem;
  background: var(--accent, #3dd6b7);
  color: #000;
  border: none;
  border-radius: 4px;
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn-retry:hover {
  background: #2bc4a3;
  transform: translateY(-2px);
}

.thumb-size {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  color: var(--text-secondary, #9ca3af);
  font-size: var(--fs-body);
}
.thumb-size input { width: 110px; accent-color: var(--accent, #3dd6b7); }

.modal-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  align-items: center;
  margin-top: 1rem;
}
.modal-actions .btn-delete-modal { margin-top: 0; }
.btn-modal-action {
  padding: 0.6rem 1.1rem;
  background: var(--accent, #3dd6b7);
  color: #0b0f14;
  border: none;
  border-radius: 6px;
  font-weight: 600;
  cursor: pointer;
}
.btn-modal-action.secondary {
  background: transparent;
  color: var(--text-primary, #fff);
  border: 1px solid var(--border, #2a2f3e);
}
.btn-modal-action:disabled { opacity: 0.5; cursor: not-allowed; }
.rename-row { display: flex; gap: 0.5rem; margin-top: 1rem; }
.rename-input {
  flex: 1;
  min-width: 0;
  padding: 0.55rem 0.75rem;
  background: var(--input-bg, #242933);
  color: var(--text-primary, #fff);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 6px;
}
.rename-hint { margin: 0.4rem 0 0; font-size: var(--fs-small); color: var(--text-secondary, #9ca3af); }
.rename-error { margin: 0.4rem 0 0; font-size: var(--fs-body); color: #ef4444; }

.assets-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 1.5rem;
}

.asset-card {
  background: var(--surface, #1a1f2e);
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid var(--border, #2a2f3e);
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.asset-card:hover {
  border-color: var(--accent, #3dd6b7);
  transform: translateY(-4px);
  box-shadow: 0 8px 20px rgba(61, 214, 183, 0.2);
}

.asset-card.selected {
  border-color: rgba(91, 141, 238, 0.7);
  box-shadow: 0 0 0 2px rgba(91, 141, 238, 0.4);
}

.asset-select {
  position: absolute;
  top: 8px;
  left: 8px;
  width: 20px;
  height: 20px;
  z-index: 10;
  cursor: pointer;
  accent-color: var(--accent, #3dd6b7);
}

.asset-image {
  position: relative;
  aspect-ratio: 2/3;
  overflow: hidden;
  background: var(--surface-alt, #242933);
  cursor: pointer;
}

.asset-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.3s;
}

.asset-image:hover img {
  transform: scale(1.05);
}

.image-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.6);
  opacity: 0;
  transition: opacity 0.2s;
  pointer-events: none;
}

.image-overlay svg {
  color: #fff;
}

.asset-image:hover .image-overlay {
  opacity: 1;
}

.btn-delete {
  position: absolute;
  top: 8px;
  right: 8px;
  padding: 8px;
  background: rgba(255, 107, 107, 0.9);
  border: none;
  border-radius: 6px;
  color: #fff;
  cursor: pointer;
  opacity: 0;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  z-index: 10;
}

.btn-delete:hover:not(:disabled) {
  background: rgba(255, 0, 0, 1);
  transform: scale(1.1);
}

.btn-delete:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.asset-image:hover .btn-delete {
  opacity: 1;
}

.asset-info {
  padding: 1rem;
}

.asset-filename {
  margin: 0 0 0.75rem 0;
  color: var(--text-primary, #fff);
  font-size: var(--fs-body);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.asset-subtitle {
  margin: -0.25rem 0 0.5rem 0;
  color: var(--text-secondary, #9aa4b5);
  font-size: var(--fs-small);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.asset-meta {
  display: flex;
  justify-content: space-between;
  gap: 0.5rem;
  margin-bottom: 0.75rem;
}

.asset-size,
.asset-date {
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-small);
}

.asset-library {
  margin: 0;
  padding: 0.4rem 0.6rem;
  background: rgba(138, 102, 255, 0.15);
  border-radius: 4px;
  color: #a78bfa;
  font-size: var(--fs-small);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.asset-folder {
  margin: 0;
  padding: 0.4rem 0.6rem;
  background: rgba(61, 214, 183, 0.15);
  border-radius: 4px;
  color: var(--accent, #3dd6b7);
  font-size: var(--fs-small);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.empty-state {
  text-align: center;
  padding: 4rem 2rem;
  color: var(--text-secondary, #aaa);
}

.empty-state svg {
  opacity: 0.3;
  margin-bottom: 1.5rem;
}

.empty-title {
  margin: 0 0 0.5rem 0;
  font-size: var(--fs-heading);
  font-weight: 600;
  color: var(--text-primary, #fff);
}

.empty-hint {
  margin: 0;
  font-size: var(--fs-body);
  opacity: 0.7;
}

/* Modal */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.9);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: 2rem;
  animation: fadeIn 0.2s ease-in;
}

.modal-content {
  position: relative;
  max-width: 90vw;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  background: var(--surface, #1a1f2e);
  border-radius: 12px;
  padding: 1.5rem;
  animation: scaleIn 0.2s ease-out;
}

.modal-close {
  position: absolute;
  top: 1rem;
  right: 1rem;
  padding: 0.5rem;
  background: rgba(255, 255, 255, 0.1);
  border: none;
  border-radius: 6px;
  color: #fff;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  z-index: 10;
}

.modal-close:hover {
  background: rgba(255, 255, 255, 0.2);
  transform: rotate(90deg);
}

.modal-image {
  max-width: 100%;
  max-height: 70vh;
  object-fit: contain;
  border-radius: 8px;
}

.modal-info {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.modal-info h3 {
  margin: 0;
  color: var(--text-primary, #fff);
  font-size: var(--fs-heading);
  font-weight: 600;
}

.modal-subtitle {
  margin: 0;
  color: var(--text-secondary, #9aa4b5);
  font-size: var(--fs-body);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.modal-path {
  margin: 0.5rem 0 0 0;
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
  font-family: var(--font-mono);
  word-break: break-all;
}

.modal-details {
  display: flex;
  gap: 0.75rem;
  align-items: center;
  color: var(--text-secondary, #aaa);
  font-size: var(--fs-body);
}

.btn-delete-modal {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem 1.25rem;
  background: rgba(255, 107, 107, 0.2);
  border: 1px solid rgba(255, 107, 107, 0.4);
  border-radius: 6px;
  color: #ff6b6b;
  font-size: var(--fs-body);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  align-self: flex-start;
}

.btn-delete-modal:hover:not(:disabled) {
  background: rgba(255, 107, 107, 0.3);
  border-color: rgba(255, 107, 107, 0.6);
  transform: translateY(-2px);
}

.btn-delete-modal:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

@keyframes scaleIn {
  from {
    transform: scale(0.9);
    opacity: 0;
  }
  to {
    transform: scale(1);
    opacity: 1;
  }
}

/* Phones: wrap the filter row instead of running off the screen */
@media (max-width: 600px) {
  .local-assets-view { padding: 0.25rem; }
  .header { margin-bottom: 1rem; gap: 10px; }
  .header h1 { font-size: var(--fs-page); }
  .assets-filters { flex-wrap: wrap; gap: 0.6rem; padding: 0.75rem; }
  .assets-filters .filter-input { flex: 1 1 100%; }
  .assets-filters .filter-select { flex: 1 1 auto; min-width: 0; max-width: 100%; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .header h1 svg { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .selection-bar { color: var(--text-primary); }
:root[data-theme='light'] .btn-resend-bulk { color: var(--text-secondary); }
:root[data-theme='light'] .btn-delete-bulk { color: color-mix(in srgb, #ff8a8a 55%, black); }
:root[data-theme='light'] .resend-summary { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .error { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .rename-error { color: color-mix(in srgb, #ef4444 55%, black); }
:root[data-theme='light'] .image-overlay svg { color: var(--text-primary); }
:root[data-theme='light'] .asset-library { color: var(--text-secondary); }
:root[data-theme='light'] .asset-folder { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .modal-overlay { background: var(--surface-soft); }
:root[data-theme='light'] .modal-close { color: var(--text-primary); }
:root[data-theme='light'] .btn-delete-modal { color: color-mix(in srgb, #ff6b6b 55%, black); }
</style>
