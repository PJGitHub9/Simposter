<script setup lang="ts">
import { computed, ref } from 'vue'
import { launchOnboarding, launchV2Tour } from '@/composables/useOnboardingLauncher'
import OtherPagesSettings from '@/components/settings/OtherPagesSettings.vue'
import FullDbBackup from '@/components/settings/FullDbBackup.vue'
import { useSettingsStore } from '@/stores/settings'

interface APISource {
  id: string
  name: string
}

const props = defineProps<{
  dbExporting: boolean
  dbImporting: boolean
  showDbImportModal: boolean
  dbImportText: string
  apiOrder: string[]
  unsavedChanges: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
  dbExportIncludeSecrets: boolean
  uiAnimations?: boolean
}>()

// The wizard and the tour save settings themselves and this page then reloads
// them, so unsaved edits on this page would be lost without a word.
const confirmLeaveUnsaved = () =>
  !props.unsavedChanges || window.confirm('You have unsaved changes on this page. They will be lost. Continue?')
const openWizard = () => { if (confirmLeaveUnsaved()) launchOnboarding() }
const openV2Tour = () => { if (confirmLeaveUnsaved()) launchV2Tour() }

const emit = defineEmits<{
  'update:showDbImportModal': [value: boolean]
  'update:dbImportText': [value: string]
  'update:apiOrder': [value: string[]]
  'update:dbExportIncludeSecrets': [value: boolean]
  'update:uiAnimations': [value: boolean]
  'export-db': []
  'import-db': []
  'save': []
}>()

const localDbExportIncludeSecrets = computed({
  get: () => props.dbExportIncludeSecrets,
  set: (val) => emit('update:dbExportIncludeSecrets', val)
})

const localUiAnimations = computed({
  get: () => !!props.uiAnimations,
  set: (val) => emit('update:uiAnimations', val)
})

const localShowDbImportModal = computed({
  get: () => props.showDbImportModal,
  set: (val) => emit('update:showDbImportModal', val)
})

const localDbImportText = computed({
  get: () => props.dbImportText,
  set: (val) => emit('update:dbImportText', val)
})

// Backup file picked in the import modal
const dbImportFileName = ref('')
const dbImportFileError = ref('')
const dbImportSummary = computed(() => {
  if (!localDbImportText.value.trim()) return ''
  try {
    const d = JSON.parse(localDbImportText.value)
    if (!d || typeof d !== 'object' || !d.settings || !Array.isArray(d.presets)) return ''
    const parts = [
      `${Object.keys(d.settings).length} settings`,
      `${d.presets.length} presets`
    ]
    if (d.overlays) {
      parts.push(`${(d.overlays.configs || []).length} overlays`)
      parts.push(`${(d.overlays.assets || []).length} overlay images`)
    }
    const when = d.exported_at ? ` from ${new Date(d.exported_at).toLocaleString()}` : ''
    const version = d.app_version ? ` (${d.app_version})` : ''
    const keys = d.secrets_included ? '' : '. No API keys in this file; your current ones are kept.'
    return `Backup${when}${version}: ${parts.join(', ')}${keys}`
  } catch {
    return ''
  }
})

const onDbImportFile = async (e: Event) => {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  dbImportFileError.value = ''
  if (!file) return
  dbImportFileName.value = file.name
  try {
    const text = await file.text()
    let d: unknown
    try {
      d = JSON.parse(text)
    } catch {
      throw new Error('Could not read this file as JSON')
    }
    const obj = d as { settings?: unknown; presets?: unknown }
    if (!obj || typeof obj !== 'object' || !obj.settings || !Array.isArray(obj.presets)) {
      throw new Error('This file is not a Simposter database backup')
    }
    localDbImportText.value = text
  } catch (err) {
    localDbImportText.value = ''
    dbImportFileError.value = err instanceof Error ? err.message : 'Could not read this file'
  } finally {
    input.value = ''
  }
}

const closeDbImport = () => {
  localShowDbImportModal.value = false
  localDbImportText.value = ''
  dbImportFileName.value = ''
  dbImportFileError.value = ''
}

const localApiOrder = computed({
  get: () => props.apiOrder,
  set: (val) => emit('update:apiOrder', val)
})

const apiOrderLocked = ref(true)
const draggedApi = ref<string | null>(null)

const availableAPIs: APISource[] = [
  { id: 'tmdb', name: 'TMDb' },
  { id: 'tvdb', name: 'TVDB' },
  { id: 'fanart', name: 'Fanart.tv' },
  { id: 'mediux', name: 'MediUX' }
]

const settingsStore = useSettingsStore()
// MediUX is skipped until it's switched on (Settings → Sources).
const mediuxNeedsKey = computed(() => !settingsStore.mediux.value.enabled)

const startDrag = (api: string) => {
  draggedApi.value = api
}

const onDrop = (targetApi: string) => {
  if (!draggedApi.value || draggedApi.value === targetApi || apiOrderLocked.value) return

  const draggedIndex = localApiOrder.value.indexOf(draggedApi.value)
  const targetIndex = localApiOrder.value.indexOf(targetApi)

  if (draggedIndex > -1 && targetIndex > -1) {
    const newOrder = [...localApiOrder.value]
    const temp = newOrder[draggedIndex]
    newOrder[draggedIndex] = newOrder[targetIndex]!
    newOrder[targetIndex] = temp!
    localApiOrder.value = newOrder
  }

  draggedApi.value = null
}

const moveApiUp = (api: string) => {
  if (apiOrderLocked.value) return
  const index = localApiOrder.value.indexOf(api)
  if (index > 0) {
    const newOrder = [...localApiOrder.value]
    const temp = newOrder[index]
    newOrder[index] = newOrder[index - 1]!
    newOrder[index - 1] = temp!
    localApiOrder.value = newOrder
  }
}

const moveApiDown = (api: string) => {
  if (apiOrderLocked.value) return
  const index = localApiOrder.value.indexOf(api)
  if (index < localApiOrder.value.length - 1) {
    const newOrder = [...localApiOrder.value]
    const temp = newOrder[index]
    newOrder[index] = newOrder[index + 1]!
    newOrder[index + 1] = temp!
    localApiOrder.value = newOrder
  }
}
</script>

<template>
  <div class="tab-content">
    <h2>Advanced</h2>


    <!-- API Source Priority -->
    <div :class="['section', { 'section-unsaved': changed?.apiKeys }]">
      <h3>API Source Priority</h3>
      <p class="section-description">The order every poster pick tries (editor, Batch Edit, webhooks, automation). Logos keep their own.</p>

      <div class="api-order-header">
        <span>Order</span>
        <button
          @click="apiOrderLocked = !apiOrderLocked"
          class="lock-btn"
          :class="{ locked: apiOrderLocked }"
          type="button"
        >
          {{ apiOrderLocked ? 'Unlock to reorder' : 'Done' }}
        </button>
      </div>

      <div class="api-order-list">
        <div
          v-for="(apiId, index) in localApiOrder"
          :key="apiId"
          class="api-order-item"
          :class="{ disabled: apiOrderLocked, dragging: draggedApi === apiId, 'no-key': apiId === 'mediux' && mediuxNeedsKey }"
          draggable="true"
          @dragstart="startDrag(apiId)"
          @dragover.prevent
          @drop="onDrop(apiId)"
        >
          <span class="api-index">{{ index + 1 }}</span>
          <span class="api-name">{{ availableAPIs.find(a => a.id === apiId)?.name || apiId }}</span>
          <span v-if="apiId === 'mediux' && mediuxNeedsKey" class="api-needs-key">off</span>
          <div class="api-controls" v-if="!apiOrderLocked">
            <button
              @click="moveApiUp(apiId)"
              :disabled="index === 0"
              class="arrow-btn"
              type="button"
            >
              ↑
            </button>
            <button
              @click="moveApiDown(apiId)"
              :disabled="index === localApiOrder.length - 1"
              class="arrow-btn"
              type="button"
            >
              ↓
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="section">
      <h3>Settings backup</h3>
      <p class="section-description" title="Not included: poster and logo caches, History and the retry queue. Scan your libraries after restoring to rebuild the caches.">Settings, presets and overlays (with their badge images) in one JSON file. Caches and History aren't included.</p>

      <div class="preset-actions">
        <div class="preset-action-item">
          <div class="preset-info">
            <label class="checkbox-label">
              <input type="checkbox" v-model="localDbExportIncludeSecrets" />
              <span>Include API keys and tokens</span>
            </label>
            <p class="help-text">{{ localDbExportIncludeSecrets ? 'They are saved in plain text: keep the file safe.' : 'Restoring here keeps your current keys; a new install needs them entered again.' }}</p>
          </div>
          <button
            @click="emit('export-db')"
            :disabled="dbExporting"
            class="secondary"
          >
            {{ dbExporting ? 'Exporting...' : 'Export backup' }}
          </button>
        </div>

        <div class="preset-action-item">
          <div class="preset-info">
            <p>Replaces your current settings, presets and overlays with a backup.</p>
          </div>
          <button
            @click="localShowDbImportModal = true"
            class="secondary"
          >
            Restore backup
          </button>
        </div>
      </div>
    </div>

    <FullDbBackup />

    <div :class="['section', { 'section-unsaved': changed?.animations }]">
      <h3>Animations</h3>
      <div class="preset-action-item">
        <div class="preset-info">
          <label class="checkbox-label">
            <input type="checkbox" v-model="localUiAnimations" />
            <span>UI animations</span>
          </label>
          <p class="help-text">Pages slide in, posters fade in one after another and lift when you point at them, windows grow into place. Things that change show it: a poster that was just replaced glows, a poster plan badge pops when it changes, a new editor preview fades in, and the Try a title table lights up the rows your ticks changed. Background jobs slide in and out of the activity tray, which pulses when one finishes (red if it failed). Messages slide away when they go and show how long they'll stay. Libraries show placeholder posters while they load. Applies to every browser once you save. Stays off if your computer is set to reduce motion.</p>
        </div>
      </div>
    </div>

    <div class="section">
      <div class="preset-action-item">
        <div class="preset-info">
          <strong>Setup wizard</strong>
          <p>Step through servers, libraries, keys and starter presets again. Nothing is cleared.</p>
        </div>
        <button @click="openWizard" class="secondary">Run setup wizard</button>
      </div>
      <div class="preset-action-item">
        <div class="preset-info">
          <strong>Simposter 2 tour</strong>
          <p>What's new in v2: starter presets, Radarr and Sonarr webhooks and tags, and each library's artwork plan.</p>
        </div>
        <button @click="openV2Tour" class="secondary">Run the v2 tour</button>
      </div>
    </div>

    <OtherPagesSettings />

    <!-- Import Modal -->
    <div v-if="localShowDbImportModal" class="modal-overlay" @click.self="!dbImporting && closeDbImport()">
      <div class="modal">
        <div class="modal-header">
          <h3>Import Database</h3>
          <button class="close-btn" :disabled="dbImporting" @click="closeDbImport">×</button>
        </div>

        <div class="modal-body">
          <p class="modal-description">
            ⚠️ <strong>Warning:</strong> This replaces your current settings, presets and overlays. Export a backup first if you might want them back.
          </p>

          <label class="file-pick">
            <input type="file" accept=".json,application/json" @change="onDbImportFile" />
            <span class="file-pick-btn">Choose backup file…</span>
            <span class="file-pick-name">{{ dbImportFileName || 'No file selected' }}</span>
          </label>
          <p v-if="dbImportFileError" class="file-error">{{ dbImportFileError }}</p>
          <p v-else-if="dbImportSummary" class="file-summary">{{ dbImportSummary }}</p>
        </div>

        <div class="modal-actions">
          <button
            @click="closeDbImport"
            class="secondary"
            :disabled="dbImporting"
          >
            Cancel
          </button>
          <button
            @click="emit('import-db')"
            class="primary"
            :disabled="dbImporting || !dbImportSummary"
          >
            {{ dbImporting ? 'Importing...' : 'Import Database' }}
          </button>
        </div>
      </div>
    </div>

    <div class="actions">
      <button @click="emit('save')" class="primary" :disabled="!unsavedChanges">
        {{ unsavedChanges ? 'Save Changes' : 'No Changes' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.tab-content {
  padding: 20px;
  max-width: 1600px;
}

h2 {
  margin-top: 0;
  margin-bottom: 24px;
  color: var(--text-primary);
  font-size: var(--fs-page);
}

h3 {
  margin-top: 0;
  margin-bottom: 16px;
  color: var(--text-secondary);
  font-size: var(--fs-title);
}

.section {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 20px;
}

.section-description {
  color: var(--text-muted);
  font-size: var(--fs-body);
  margin-bottom: 20px;
  line-height: 1.5;
}

.info-section {
  background: rgba(100, 200, 255, 0.03);
  border-color: rgba(100, 200, 255, 0.2);
}

.preset-actions {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.preset-action-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 8px;
}

.preset-info {
  flex: 1;
}

.preset-action-item { gap: 12px; }
.checkbox-label { display: flex; flex-direction: row; align-items: center; gap: 8px; }
.checkbox-label input { width: auto; margin: 0; }

@media (max-width: 600px) {
  .preset-action-item { flex-direction: column; align-items: stretch; }
}

.preset-info strong {
  display: block;
  color: var(--text-primary);
  font-size: var(--fs-body);
  margin-bottom: 4px;
}

.preset-info p {
  color: var(--text-muted);
  font-size: var(--fs-small);
  margin: 0;
}

.included-list {
  margin: 0;
  padding-left: 20px;
  color: var(--text-muted);
  font-size: var(--fs-body);
  line-height: 1.8;
}

.included-list li {
  margin-bottom: 8px;
}

.included-list strong {
  color: var(--text-primary);
}

.note {
  margin-top: 16px;
  padding: 12px;
  background: rgba(255, 200, 0, 0.1);
  border: 1px solid rgba(255, 200, 0, 0.3);
  border-radius: 8px;
  font-size: var(--fs-body);
  color: var(--text-muted);
  line-height: 1.6;
}

.note strong {
  color: #ffb000;
}

.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.8);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: 20px;
}

.modal {
  background: var(--bg-secondary, #1a1a1a);
  border: 1px solid var(--border);
  border-radius: 12px;
  width: 100%;
  max-width: 700px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px;
  border-bottom: 1px solid var(--border);
}

.modal-header h3 {
  margin: 0;
  color: var(--text-primary);
  font-size: var(--fs-title);
}

.close-btn {
  background: none;
  border: none;
  color: var(--text-muted);
  font-size: 32px;
  line-height: 1;
  cursor: pointer;
  padding: 0;
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.close-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  color: var(--text-primary);
}

.modal-body {
  padding: 20px;
  overflow-y: auto;
  flex: 1;
}

.file-pick {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 12px 0 6px;
  cursor: pointer;
}

.file-pick input[type='file'] {
  display: none;
}

.file-pick-btn {
  flex-shrink: 0;
  padding: 8px 14px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.06);
  color: var(--text-primary, #eef2ff);
  font-size: var(--fs-small);
  font-weight: 600;
}

.file-pick:hover .file-pick-btn {
  border-color: rgba(61, 214, 183, 0.5);
}

.file-pick-name {
  min-width: 0;
  color: var(--muted);
  font-size: var(--fs-small);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-summary {
  margin: 6px 0 0;
  font-size: var(--fs-small);
  color: #3dd6b7;
}

.file-error {
  margin: 6px 0 0;
  font-size: var(--fs-small);
  color: #ff6b6b;
}

.modal-description {
  color: var(--text-muted);
  font-size: var(--fs-body);
  margin-bottom: 16px;
  line-height: 1.5;
}



.modal-actions {
  display: flex;
  gap: 12px;
  padding: 20px;
  border-top: 1px solid var(--border);
  justify-content: flex-end;
}

.actions {
  display: flex;
  gap: 12px;
  padding-top: 20px;
  border-top: 1px solid var(--border);
}

button {
  padding: 10px 20px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-body);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  white-space: nowrap;
}

button:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.08);
  border-color: var(--accent);
}

button.primary {
  background: var(--accent);
  border-color: var(--accent);
  color: white;
}

button.primary:hover:not(:disabled) {
  opacity: 0.9;
}

button.secondary {
  background: rgba(255, 255, 255, 0.06);
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* API Order Styles */
.api-order-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--border);
}

.lock-btn {
  padding: 6px 12px;
  font-size: var(--fs-meta);
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--text-primary);
  cursor: pointer;
}

.lock-btn.locked {
  background: rgba(255, 193, 7, 0.1);
  border-color: rgba(255, 193, 7, 0.3);
}

.api-order-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.api-order-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 7px 12px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 8px;
  cursor: grab;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.api-order-item:hover:not(.disabled) {
  background: rgba(255, 255, 255, 0.04);
  border-color: var(--accent);
}

.api-order-item.dragging {
  opacity: 0.5;
}

.api-order-item.disabled {
  cursor: default;
  opacity: 0.7;
}

.api-index {
  font-weight: bold;
  color: var(--accent);
  min-width: 24px;
  text-align: center;
}

.api-order-item.no-key .api-name {
  opacity: 0.55;
}

.api-needs-key {
  font-size: var(--fs-meta);
  color: var(--text-secondary, #888);
  margin-right: 8px;
}

.api-name {
  flex: 1;
  color: var(--text-primary);
  font-weight: 500;
}

.api-controls {
  display: flex;
  gap: 4px;
}

.arrow-btn {
  padding: 4px 8px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text-primary);
  cursor: pointer;
  font-size: var(--fs-meta);
  max-width: 32px;
}

.arrow-btn:hover:not(:disabled) {
  background: var(--accent);
  border-color: var(--accent);
}

.arrow-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

/* Yellow highlight for a section with unsaved changes (flags from SettingsView.vue). */
.section.section-unsaved {
  background: rgba(255, 200, 0, 0.08);
  border-color: rgba(255, 200, 0, 0.4);
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .note strong { color: color-mix(in srgb, #ffb000 55%, black); }
:root[data-theme='light'] .file-summary { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .file-error { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .api-index { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
