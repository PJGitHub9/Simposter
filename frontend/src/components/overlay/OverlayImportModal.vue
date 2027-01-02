<script setup lang="ts">
// Import overlays shared from another Simposter (backend/api/overlay_share.py):
// a .yml / .zip file, or pasted YAML.
import { computed, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

const emit = defineEmits<{ close: []; imported: [ids: string[]] }>()

interface ImportResult {
  overlays: Array<{ id: string; name: string; outcome: 'imported' | 'reused' | 'copied' | 'replaced' }>
  images_saved: number
  images_reused: number
  images_missing: number
  fonts_saved: number
}

const OUTCOME: Record<string, string> = {
  imported: 'Imported',
  reused: 'Already had it',
  copied: 'Saved as a copy (you have a different overlay with the same id)',
  replaced: 'Replaced your copy',
}

const apiBase = getApiBase()
const file = ref<File | null>(null)
const pasted = ref('')
const replace = ref(false)
const busy = ref(false)
const error = ref('')
const result = ref<ImportResult | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)

const canImport = computed(() => !busy.value && (!!file.value || !!pasted.value.trim()))

function onFile(e: Event) {
  const input = e.target as HTMLInputElement
  file.value = input.files?.[0] || null
  if (file.value) pasted.value = ''
  input.value = ''
}

async function errorText(res: Response): Promise<string> {
  try {
    const body = await res.json()
    if (body?.detail) return String(body.detail)
  } catch { /* not JSON */ }
  return `HTTP ${res.status}`
}

async function runImport() {
  busy.value = true
  error.value = ''
  result.value = null
  try {
    let res: Response
    if (file.value) {
      const form = new FormData()
      form.append('file', file.value)
      form.append('replace', replace.value ? 'true' : 'false')
      res = await fetch(`${apiBase}/api/overlay-configs/import-file`, { method: 'POST', body: form })
    } else {
      res = await fetch(`${apiBase}/api/overlay-configs/import-text`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ yaml: pasted.value, replace: replace.value }),
      })
    }
    if (!res.ok) throw new Error(await errorText(res))
    result.value = await res.json()
    file.value = null
    pasted.value = ''
    emit('imported', result.value!.overlays.map(o => o.id))
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div class="oim-backdrop" @click.self="emit('close')">
      <div class="oim-modal">
        <div class="oim-head">
          <h3>Import overlay</h3>
          <button class="oim-x" title="Close" @click="emit('close')">✕</button>
        </div>
        <div class="oim-body">
          <p class="hint">An overlay shared from another Simposter: a <strong>.yml</strong> or <strong>.zip</strong> file, or paste the YAML below. For Kometa overlay files, use Import Kometa instead.</p>
          <div class="oim-row">
            <button class="btn" @click="fileInput?.click()">Choose file…</button>
            <span v-if="file" class="oim-file">{{ file.name }} <button class="oim-clear" title="Remove" @click="file = null">✕</button></span>
            <input ref="fileInput" type="file" accept=".yml,.yaml,.zip" hidden @change="onFile" />
          </div>
          <textarea
            v-model="pasted"
            class="oim-paste"
            :disabled="!!file"
            placeholder="…or paste the overlay YAML here (it starts with simposter_overlays: 1)"
            spellcheck="false"
          />
          <label class="oim-check">
            <input v-model="replace" type="checkbox" />
            <span>Replace my copy if I already have this overlay <span class="hint">(otherwise a different version is saved as a copy)</span></span>
          </label>
          <p v-if="error" class="warn">{{ error }}</p>
          <div v-if="result" class="oim-result">
            <div v-for="o in result.overlays" :key="o.id" class="oim-line">
              <strong>{{ o.name }}</strong>: {{ OUTCOME[o.outcome] || o.outcome }}
            </div>
            <div class="hint">
              Images: {{ result.images_saved }} saved, {{ result.images_reused }} already here<template v-if="result.images_missing">, {{ result.images_missing }} missing from the file</template>.
              <template v-if="result.fonts_saved">Fonts saved: {{ result.fonts_saved }}.</template>
            </div>
            <div class="hint">Tick it in a design (poster designer → Extras → Overlays) to use it.</div>
          </div>
          <div class="oim-foot">
            <button class="btn" @click="emit('close')">{{ result ? 'Done' : 'Cancel' }}</button>
            <button class="btn primary" :disabled="!canImport" @click="runImport">{{ busy ? 'Importing…' : 'Import' }}</button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.oim-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.6); display: flex; align-items: center; justify-content: center; z-index: 1100; padding: 16px; }
.oim-modal { width: min(580px, 100%); max-height: 92vh; overflow-y: auto; background: var(--surface, #141824); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5); }
.oim-head { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; padding: 0.9rem 1.1rem; border-bottom: 1px solid var(--border, #2a2f3e); }
.oim-head h3 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary, #fff); }
.oim-x { background: none; border: none; color: var(--text-secondary, #888); cursor: pointer; font-size: var(--fs-lead); }
.oim-x:hover { color: var(--text-primary, #fff); }
.oim-body { padding: 1rem 1.1rem; display: flex; flex-direction: column; gap: 0.7rem; color: var(--text-primary, #fff); font-size: var(--fs-body); }
.oim-body p { margin: 0; line-height: 1.45; }
.oim-row { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.oim-file { font-size: var(--fs-small); color: var(--text-primary, #fff); word-break: break-all; }
.oim-clear { background: none; border: none; color: var(--text-secondary, #888); cursor: pointer; }
.oim-paste { width: 100%; box-sizing: border-box; min-height: 140px; resize: vertical; padding: 0.55rem; border-radius: 7px; border: 1px solid var(--border, #2a2f3e); background: rgba(255, 255, 255, 0.04); color: var(--text-primary, #fff); font-family: var(--font-mono); font-size: var(--fs-meta); }
.oim-paste:disabled { opacity: 0.45; }
.oim-check { display: flex; align-items: flex-start; gap: 0.5rem; cursor: pointer; }
.oim-check input { margin-top: 0.2rem; }
.oim-result { display: flex; flex-direction: column; gap: 0.35rem; padding: 0.6rem 0.7rem; border-radius: 8px; border: 1px solid rgba(61, 214, 183, 0.35); background: rgba(61, 214, 183, 0.06); }
.oim-line { font-size: var(--fs-small); }
.hint { color: var(--text-secondary, #888); font-size: var(--fs-meta); }
.warn { color: #ffa502; font-size: var(--fs-small); }
.oim-foot { display: flex; justify-content: flex-end; gap: 0.5rem; padding-top: 0.25rem; }
.btn { padding: 0.4rem 0.8rem; border-radius: 7px; border: 1px solid var(--border, #2a2f3e); background: rgba(255, 255, 255, 0.04); color: var(--text-primary, #fff); cursor: pointer; font-size: var(--fs-small); }
.btn:hover:not(:disabled) { border-color: var(--accent, #3dd6b7); }
.btn:disabled { opacity: 0.45; cursor: not-allowed; }
.btn.primary { background: var(--accent, #3dd6b7); border-color: var(--accent, #3dd6b7); color: var(--accent-contrast); font-weight: 600; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .warn { color: color-mix(in srgb, #ffa502 55%, black); }
</style>
