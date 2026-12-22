<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { candidateThumb } from '@/services/mediuxImage'
import { getApiBase } from '@/services/apiBase'
import SendToServerModal from '@/components/editor/SendToServerModal.vue'
import { useAssetServerSend } from '@/composables/useAssetServerSend'

type BackdropSource = {
  url: string
  thumb?: string
  source?: string
  language?: string
  likes?: number
  type?: string
}

type BackdropItem = {
  key: string
  title: string
  year?: number | string
  art_url?: string | null
  tmdb_id?: number | null
  is_tv?: boolean
  server_id?: string | null
  library_id?: string | number | null
  other_servers?: { server_id: string; rating_key: string }[] | null
}

const props = defineProps<{ item: BackdropItem }>()
const emit = defineEmits<{
  close: []
  updated: [artUrl: string | null]
}>()

const apiBase = getApiBase()
const availableBackdrops = ref<BackdropSource[]>([])
// Same fallback pattern used by the logo picker (LogoEditorModal.vue) -- TMDb's
// resized w300 thumbnail variant can 404 even when the original loads fine.
const failedThumbs = ref(new Set<string>())
const thumbSrc = (b: BackdropSource) => ((failedThumbs.value.has(b.url) && b.source !== 'mediux') ? b.url : candidateThumb(b))
const onThumbError = (b: BackdropSource) => {
  if (b.thumb && b.thumb !== b.url && !failedThumbs.value.has(b.url)) {
    failedThumbs.value = new Set(failedThumbs.value).add(b.url)
  }
}
const currentBackdropFailed = ref(false)
// `item` is a prop -- a snapshot taken when the modal opened, not the same object
// instance the parent grid holds in its own `items` array. A successful send only
// ever updates the GRID's copy (via the `updated` emit below), never this modal's
// own `props.item`, so without this override the "Current Backdrop" section kept
// showing the pre-send image until the modal was closed and reopened. Same fix
// shape as SquareArtModal.vue's `sentSquareArtUrl`.
const sentArtUrl = ref<string | null>(null)
const currentBackdropSrc = computed(() => sentArtUrl.value || props.item.art_url)
const selectedUrl = ref<string | null>(null)
const uploadedData = ref<string | null>(null)
const uploadedName = ref<string | null>(null)
const loadingBackdrops = ref(false)
const sending = ref(false)
const error = ref<string | null>(null)
const success = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const dragOver = ref(false)

const hasSelection = computed(() => !!(selectedUrl.value || uploadedData.value))
// See EditorPane.vue's identical computed (Quirk #65/#67/#68).
// Every server this item lives on (its own plus linked copies). With more than
// one, Send opens a picker; Plex targets use /api/plex/send-backdrop,
// Jellyfin/Emby targets /api/media-server/send-backdrop.
const { linkedServers, ownServerId, serverOptions, labelFor, sendTo } = useAssetServerSend(() => props.item, 'backdrop')
const showSendModal = ref(false)
const sentLabels = ref('')
const sendButtonLabel = computed(() => {
  if (linkedServers.value.length > 1) return 'Send…'
  return ownServerId.value === 'plex-1' ? 'Send to Plex' : `Send to ${labelFor(ownServerId.value)}`
})

async function fetchAvailableBackdrops() {
  loadingBackdrops.value = true
  try {
    // Always resolve tmdb_id live — the list cache may not have it populated
    let tmdbId = props.item.tmdb_id
    if (!tmdbId) {
      const lookupEndpoint = props.item.is_tv
        ? `${apiBase}/api/tv-show/${props.item.key}/tmdb`
        : `${apiBase}/api/movie/${props.item.key}/tmdb`
      const lookupRes = await fetch(lookupEndpoint)
      if (lookupRes.ok) {
        const data = await lookupRes.json()
        tmdbId = data.tmdb_id || null
      }
    }
    if (!tmdbId) return

    const endpoint = props.item.is_tv
      ? `${apiBase}/api/tmdb/tv/${tmdbId}/images`
      : `${apiBase}/api/tmdb/${tmdbId}/images`
    const res = await fetch(endpoint)
    if (res.ok) {
      const data = await res.json()
      availableBackdrops.value = data.backdrops || []
    }
  } catch {
    // silent
  } finally {
    loadingBackdrops.value = false
  }
}

function selectBackdrop(url: string) {
  selectedUrl.value = url
  uploadedData.value = null
  uploadedName.value = null
}

function clearUpload() {
  uploadedData.value = null
  uploadedName.value = null
  if (fileInput.value) fileInput.value.value = ''
}

function handleFileSelect(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (file) loadFile(file)
}

function handleDrop(e: DragEvent) {
  dragOver.value = false
  const file = e.dataTransfer?.files?.[0]
  if (file) loadFile(file)
}

function loadFile(file: File) {
  if (!file.type.startsWith('image/')) {
    error.value = 'Please select an image file.'
    return
  }
  const reader = new FileReader()
  reader.onload = (ev) => {
    uploadedData.value = ev.target?.result as string
    uploadedName.value = file.name
    selectedUrl.value = null
  }
  reader.readAsDataURL(file)
}

function onSendClick() {
  if (!hasSelection.value) return
  if (linkedServers.value.length > 1) showSendModal.value = true
  else sendBackdrop([ownServerId.value])
}

function onSendModalConfirm(serverIds: string[]) {
  showSendModal.value = false
  sendBackdrop(serverIds)
}

async function sendBackdrop(serverIds: string[]) {
  if (!hasSelection.value || !serverIds.length) return
  sending.value = true
  error.value = null
  success.value = false
  try {
    const result = await sendTo(serverIds, { data: uploadedData.value, url: selectedUrl.value })
    if (result.failed.length) {
      error.value = result.failed.map(f => `${f.label}: ${f.message}`).join('; ')
    }
    if (!result.sent.length) return
    sentLabels.value = result.sent.map(s => labelFor(s.serverId)).join(', ')
    success.value = true
    // The grid card shows the item's own server, so only that server's copy
    // updates it (and this modal's "Current Backdrop").
    const own = result.sent.find(s => s.serverId === ownServerId.value)
    if (own) {
      const newArtUrl = own.url || selectedUrl.value
      sentArtUrl.value = newArtUrl
      currentBackdropFailed.value = false
      emit('updated', newArtUrl)
    }
    if (!result.failed.length) setTimeout(() => emit('close'), 1200)
  } catch (e: any) {
    error.value = e.message || 'Failed to send backdrop.'
  } finally {
    sending.value = false
  }
}
onMounted(fetchAvailableBackdrops)
</script>

<template>
  <Teleport to="body">
  <div class="modal-overlay" @click.self="emit('close')">
    <div class="modal-panel">
      <!-- Header -->
      <div class="modal-header">
        <div class="modal-title">
          <span>{{ item.title }}</span>
          <span v-if="item.year" class="modal-year">{{ item.year }}</span>
        </div>
        <button class="btn-close" @click="emit('close')">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
          </svg>
        </button>
      </div>

      <div class="modal-body">
        <!-- Current backdrop -->
        <div class="section">
          <div class="section-label">Current Backdrop</div>
          <div class="current-backdrop-area">
            <img v-if="currentBackdropSrc && !currentBackdropFailed" :src="currentBackdropSrc" :alt="item.title" class="current-backdrop-img" @error="currentBackdropFailed = true" />
            <div v-else class="no-current">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" opacity="0.4">
                <rect x="3" y="3" width="18" height="18" rx="2"/>
                <path d="M3 9l4-4 4 4 4-4 4 4"/>
              </svg>
              <span>No backdrop cached yet</span>
            </div>
          </div>
        </div>

        <!-- Available backdrops from TMDb / Fanart -->
        <div class="section">
          <div class="section-label">
            Select Backdrop
            <span v-if="!item.tmdb_id" class="section-note">(no TMDb ID — upload only)</span>
          </div>

          <div v-if="loadingBackdrops" class="backdrop-loading">Loading backdrops…</div>

          <div v-else-if="availableBackdrops.length" class="backdrop-grid">
            <div
              v-for="backdrop in availableBackdrops"
              :key="backdrop.url"
              class="backdrop-thumb"
              :class="{ active: selectedUrl === backdrop.url }"
              @click="selectBackdrop(backdrop.url)"
            >
              <img :src="thumbSrc(backdrop)" :alt="backdrop.source" @error="onThumbError(backdrop)" />
              <div class="source-badge">{{ (backdrop.source || 'tmdb').toUpperCase() }}</div>
            </div>
          </div>

          <div v-else-if="item.tmdb_id" class="section-empty">No backdrops found from external sources.</div>
        </div>

        <!-- Upload -->
        <div class="section">
          <div class="section-label">Upload Custom Backdrop</div>
          <div
            class="upload-area"
            :class="{ 'drag-over': dragOver, 'has-file': !!uploadedData }"
            @dragover.prevent="dragOver = true"
            @dragleave="dragOver = false"
            @drop.prevent="handleDrop"
            @click="fileInput?.click()"
          >
            <template v-if="uploadedData">
              <img :src="uploadedData" class="upload-preview" :alt="uploadedName || ''" />
              <div class="upload-filename">{{ uploadedName }}</div>
              <button class="btn-clear-upload" @click.stop="clearUpload()">Remove</button>
            </template>
            <template v-else>
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" opacity="0.45">
                <polyline points="16 16 12 12 8 16"/><line x1="12" y1="12" x2="12" y2="21"/>
                <path d="M20.39 18.39A5 5 0 0 0 18 9h-1.26A8 8 0 1 0 3 16.3"/>
              </svg>
              <span>Drop an image here or <u>click to browse</u></span>
            </template>
            <input ref="fileInput" type="file" accept="image/*" style="display:none" @change="handleFileSelect" />
          </div>
        </div>

        <!-- Error / Success -->
        <div v-if="error" class="feedback error">{{ error }}</div>
        <div v-if="success" class="feedback success">Backdrop sent to {{ sentLabels }}.</div>
      </div>

      <!-- Footer -->
      <div class="modal-footer">
        <button class="btn-cancel" @click="emit('close')" :disabled="sending">Cancel</button>
        <button
          class="btn-send"
          :disabled="!hasSelection || sending"
          @click="onSendClick"
        >
          <svg v-if="sending" class="spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <path d="M21 12a9 9 0 11-6.219-8.56"/>
          </svg>
          {{ sending ? 'Sending…' : sendButtonLabel }}
        </button>
      </div>
    </div>
  </div>
  </Teleport>
  <SendToServerModal
    v-if="showSendModal"
    :options="serverOptions"
    hint="Choose which server(s) to send this backdrop to."
    @close="showSendModal = false"
    @send="onSendModalConfirm"
  />
</template>

<style scoped>
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.65);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: 20px;
}

.modal-panel {
  background: var(--surface);
  border: 1px solid color-mix(in srgb, var(--text-primary) 10%, transparent);
  border-radius: 14px;
  width: 100%;
  max-width: 680px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.6);
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid color-mix(in srgb, var(--text-primary) 7%, transparent);
  flex-shrink: 0;
}

.modal-title {
  font-size: var(--fs-body);
  font-weight: 600;
  color: var(--text-primary);
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.modal-year {
  font-size: var(--fs-small);
  color: #6b7a99;
  font-weight: 400;
}

.btn-close {
  background: none;
  border: none;
  color: #6b7a99;
  cursor: pointer;
  padding: 4px;
  border-radius: 6px;
  display: flex;
  transition: color 0.15s;
}
.btn-close:hover { color: var(--text-primary); }

.modal-body {
  padding: 18px 20px;
  overflow-y: auto;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.section {}

.section-label {
  font-size: var(--fs-caption);
  font-weight: 600;
  color: #6b7a99;
  margin-bottom: 10px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.section-note {
  text-transform: none;
  letter-spacing: 0;
  font-weight: 400;
  color: #4a5568;
}

.current-backdrop-area {
  background: var(--surface-strong);
  border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 7%, transparent);
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  aspect-ratio: 16 / 9;
}

.current-backdrop-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.no-current {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: color-mix(in srgb, var(--text-primary) 25%, transparent);
  font-size: var(--fs-meta);
}

.backdrop-loading {
  color: #6b7a99;
  font-size: var(--fs-small);
  padding: 8px 0;
}

.backdrop-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.backdrop-thumb {
  position: relative;
  background: var(--surface-strong);
  border: 1px solid color-mix(in srgb, var(--text-primary) 8%, transparent);
  border-radius: 8px;
  padding: 4px;
  cursor: pointer;
  transition: border-color 0.15s, transform 0.1s;
  width: 140px;
  aspect-ratio: 16 / 9;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.backdrop-thumb:hover {
  border-color: color-mix(in srgb, var(--accent) 35%, transparent);
  transform: translateY(-1px);
}

.backdrop-thumb.active {
  border-color: var(--accent, var(--accent));
  box-shadow: 0 0 0 1px var(--accent, var(--accent));
}

.backdrop-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.source-badge {
  position: absolute;
  top: 4px;
  right: 5px;
  font-size: 8px;
  font-weight: 700;
  color: color-mix(in srgb, var(--text-primary) 85%, transparent);
  letter-spacing: 0.05em;
  background: rgba(0, 0, 0, 0.55);
  padding: 1px 4px;
  border-radius: 3px;
}

.section-empty {
  color: #4a5568;
  font-size: var(--fs-small);
  padding: 4px 0;
}

.upload-area {
  border: 1.5px dashed color-mix(in srgb, var(--text-primary) 15%, transparent);
  border-radius: 10px;
  padding: 24px 20px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  color: #6b7a99;
  font-size: var(--fs-small);
  transition: border-color 0.15s, background 0.15s;
  text-align: center;
}

.upload-area:hover, .upload-area.drag-over {
  border-color: color-mix(in srgb, var(--accent) 50%, transparent);
  background: color-mix(in srgb, var(--accent) 3%, transparent);
  color: var(--text-primary);
}

.upload-area.has-file {
  border-style: solid;
  border-color: color-mix(in srgb, var(--accent) 30%, transparent);
  background: color-mix(in srgb, var(--accent) 4%, transparent);
}

.upload-preview {
  max-height: 70px;
  max-width: 100%;
  object-fit: contain;
  background: var(--surface-strong);
  border-radius: 6px;
  padding: 6px 12px;
}

.upload-filename {
  font-size: var(--fs-caption);
  color: var(--text-secondary);
  word-break: break-all;
}

.btn-clear-upload {
  background: none;
  border: 1px solid rgba(255, 100, 100, 0.4);
  color: rgba(255, 100, 100, 0.8);
  border-radius: 6px;
  padding: 3px 10px;
  font-size: var(--fs-caption);
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}
.btn-clear-upload:hover {
  background: rgba(255, 100, 100, 0.1);
  color: #ff6464;
}

.feedback {
  font-size: var(--fs-small);
  padding: 10px 14px;
  border-radius: 8px;
}
.feedback.error {
  background: rgba(255, 80, 80, 0.1);
  border: 1px solid rgba(255, 80, 80, 0.25);
  color: #ff8080;
}
.feedback.success {
  background: color-mix(in srgb, var(--accent) 10%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent) 25%, transparent);
  color: var(--accent);
}

.modal-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  padding: 14px 20px;
  border-top: 1px solid color-mix(in srgb, var(--text-primary) 7%, transparent);
  flex-shrink: 0;
}

.btn-cancel {
  background: none;
  border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent);
  color: var(--text-secondary);
  border-radius: 8px;
  padding: 7px 16px;
  font-size: var(--fs-small);
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
}
.btn-cancel:hover:not(:disabled) { color: var(--text-primary); border-color: color-mix(in srgb, var(--text-primary) 20%, transparent); }
.btn-cancel:disabled { opacity: 0.5; cursor: default; }

.btn-send {
  display: flex;
  align-items: center;
  gap: 6px;
  background: var(--accent, var(--accent));
  border: none;
  color: #0a0b12;
  font-weight: 600;
  border-radius: 8px;
  padding: 7px 18px;
  font-size: var(--fs-small);
  cursor: pointer;
  transition: opacity 0.15s;
}
.btn-send:disabled { opacity: 0.45; cursor: default; }
.btn-send:hover:not(:disabled) { opacity: 0.88; }

.spin {
  animation: spin 0.9s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .modal-year { color: var(--text-secondary); }
:root[data-theme='light'] .btn-close { color: var(--text-secondary); }
:root[data-theme='light'] .section-label { color: var(--text-secondary); }
:root[data-theme='light'] .backdrop-loading { color: var(--text-secondary); }
:root[data-theme='light'] .upload-area { color: var(--text-secondary); }
:root[data-theme='light'] .btn-clear-upload { color: color-mix(in srgb, rgba(255, 100, 100, 0.8) 55%, black); }
:root[data-theme='light'] .btn-clear-upload:hover { color: color-mix(in srgb, #ff6464 55%, black); }
:root[data-theme='light'] .feedback.error { color: color-mix(in srgb, #ff8080 55%, black); }
</style>
