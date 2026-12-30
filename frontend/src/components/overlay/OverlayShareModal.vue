<script setup lang="ts">
// Share one or more overlays as a file (backend/api/overlay_share.py).
// A .yml when nothing else is needed, a .zip when uploaded images or fonts go with it.
import { onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

const props = defineProps<{ ids: string[]; title: string }>()
const emit = defineEmits<{ close: [] }>()

interface ShareInfo {
  overlays: Array<{ id: string; name: string }>
  images: number
  fonts: string[]
  zip: boolean
}

const apiBase = getApiBase()
const info = ref<ShareInfo | null>(null)
const loadError = ref('')
const downloading = ref(false)
const error = ref('')

async function errorText(res: Response): Promise<string> {
  try {
    const body = await res.json()
    if (body?.detail) return String(body.detail)
  } catch { /* not JSON */ }
  return `HTTP ${res.status}`
}

onMounted(async () => {
  try {
    const res = await fetch(`${apiBase}/api/overlay-configs/share-info`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids: props.ids }),
    })
    if (!res.ok) throw new Error(await errorText(res))
    info.value = await res.json()
  } catch (e) {
    loadError.value = `Couldn't read the overlay: ${e instanceof Error ? e.message : e}`
  }
})

async function download() {
  downloading.value = true
  error.value = ''
  try {
    const res = await fetch(`${apiBase}/api/overlay-configs/share`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids: props.ids }),
    })
    if (!res.ok) throw new Error(await errorText(res))
    const blob = await res.blob()
    const match = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = match?.[1] || (info.value?.zip ? 'simposter-overlay.zip' : 'simposter-overlay.yml')
    a.click()
    URL.revokeObjectURL(a.href)
    emit('close')
  } catch (e) {
    error.value = `Download failed: ${e instanceof Error ? e.message : e}`
  } finally {
    downloading.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div class="osm-backdrop" @click.self="emit('close')">
      <div class="osm-modal">
        <div class="osm-head">
          <h3>Share {{ title }}</h3>
          <button class="osm-x" title="Close" @click="emit('close')">✕</button>
        </div>
        <div class="osm-body">
          <p v-if="loadError" class="warn">{{ loadError }}</p>
          <p v-else-if="!info" class="hint">Loading…</p>
          <template v-else>
            <p v-if="info.overlays.length > 1">{{ info.overlays.map(o => o.name).join(', ') }}</p>
            <p class="hint">
              <template v-if="info.zip">
                Downloads a <strong>.zip</strong> with the overlay file{{ info.images ? `, ${info.images} image${info.images === 1 ? '' : 's'}` : '' }}{{ info.fonts.length ? ` and these fonts: ${info.fonts.join(', ')}` : '' }}.
              </template>
              <template v-else>Downloads a <strong>.yml</strong> file you can also open in a text editor or paste somewhere.</template>
            </p>
            <p class="hint">The other person opens it with Overlays → <strong>Import overlay</strong>.</p>
          </template>
          <p v-if="error" class="warn">{{ error }}</p>
          <div class="osm-foot">
            <button class="btn" @click="emit('close')">Cancel</button>
            <button class="btn primary" :disabled="!info || downloading" @click="download">
              {{ downloading ? 'Preparing…' : info?.zip ? 'Download .zip' : 'Download .yml' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.osm-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.6); display: flex; align-items: center; justify-content: center; z-index: 1100; padding: 16px; }
.osm-modal { width: min(520px, 100%); background: var(--surface, #141824); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5); }
.osm-head { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; padding: 0.9rem 1.1rem; border-bottom: 1px solid var(--border, #2a2f3e); }
.osm-head h3 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary, #fff); }
.osm-x { background: none; border: none; color: var(--text-secondary, #888); cursor: pointer; font-size: var(--fs-lead); }
.osm-x:hover { color: var(--text-primary, #fff); }
.osm-body { padding: 1rem 1.1rem; display: flex; flex-direction: column; gap: 0.7rem; color: var(--text-primary, #fff); font-size: var(--fs-body); }
.osm-body p { margin: 0; line-height: 1.45; }
.hint { color: var(--text-secondary, #888); font-size: var(--fs-meta); }
.warn { color: #ffa502; font-size: var(--fs-small); }
.osm-foot { display: flex; justify-content: flex-end; gap: 0.5rem; padding-top: 0.25rem; }
.btn { padding: 0.4rem 0.8rem; border-radius: 7px; border: 1px solid var(--border, #2a2f3e); background: rgba(255, 255, 255, 0.04); color: var(--text-primary, #fff); cursor: pointer; font-size: var(--fs-small); }
.btn:hover:not(:disabled) { border-color: var(--accent, #3dd6b7); }
.btn:disabled { opacity: 0.45; cursor: not-allowed; }
.btn.primary { background: var(--accent, #3dd6b7); border-color: var(--accent, #3dd6b7); color: var(--accent-contrast); font-weight: 600; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .warn { color: color-mix(in srgb, #ffa502 55%, black); }
</style>
