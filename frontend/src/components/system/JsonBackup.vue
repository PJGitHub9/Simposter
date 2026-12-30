<script setup lang="ts">
// Settings, presets and overlays as one JSON file.
import { computed, ref } from 'vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { getApiBase } from '@/services/apiBase'
import { confirmDialog } from '@/composables/useConfirm'
import { useNotification } from '@/composables/useNotification'
import { call } from './taskActions'

const { success, error: showError } = useNotification()
const includeSecrets = ref(true)
const busy = ref<'' | 'export' | 'import'>('')
const text = ref('')
const fileError = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

const summary = computed(() => {
  if (!text.value) return ''
  const d = JSON.parse(text.value)
  const parts = [`${Object.keys(d.settings).length} settings`, `${d.presets.length} designs`]
  if (d.overlays) parts.push(`${(d.overlays.configs || []).length} overlays`, `${(d.overlays.assets || []).length} overlay images`)
  const when = d.exported_at ? ` from ${new Date(d.exported_at).toLocaleString()}` : ''
  const version = d.app_version ? ` (${d.app_version})` : ''
  const keys = d.secrets_included ? '' : '. No API keys in this file; your current ones are kept'
  return `Backup${when}${version}: ${parts.join(', ')}${keys}.`
})

async function exportDb() {
  busy.value = 'export'
  try {
    const res = await fetch(`${getApiBase()}/api/database/export?include_secrets=${includeSecrets.value}`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const url = URL.createObjectURL(new Blob([JSON.stringify(await res.json(), null, 2)], { type: 'application/json' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `simposter-db-backup-${new Date().toISOString().replace(/[:.]/g, '-')}.json`
    a.click()
    URL.revokeObjectURL(url)
    success('Backup downloaded')
  } catch (e) {
    showError(`Export failed: ${e instanceof Error ? e.message : 'unknown error'}`)
  } finally {
    busy.value = ''
  }
}

async function pick(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  text.value = ''
  fileError.value = ''
  try {
    const raw = await file.text()
    const d = JSON.parse(raw)
    if (!d || typeof d !== 'object' || !d.settings || !Array.isArray(d.presets)) throw new Error('shape')
    text.value = raw
  } catch {
    fileError.value = 'This file is not a Simposter settings backup.'
  }
}

async function importDb() {
  const backup = text.value
  if (!(await confirmDialog({
    title: 'Import this backup?',
    message: `${summary.value}\n\nThis replaces your current settings, designs and overlays.`,
    confirmLabel: 'Replace',
    danger: true,
  }))) return
  busy.value = 'import'
  try {
    const data = await call('/api/database/import', JSON.parse(backup))
    success(`Restored ${data.presets ?? 0} designs and ${data.overlay_configs ?? 0} overlays. Reloading…`)
    text.value = ''
    setTimeout(() => window.location.reload(), 2000)
  } catch (e) {
    showError(`Import failed: ${e instanceof Error ? e.message : 'unknown error'}`)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <SectionCard title="Settings, designs and overlays" description="One JSON file you can also import on another install.">
    <div class="row">
      <label class="check"><input v-model="includeSecrets" type="checkbox" /><span>Include API keys and server tokens</span></label>
      <p>{{ includeSecrets ? 'They are saved in plain text: keep the file safe.' : 'Restoring here keeps your current keys; a new install needs them entered again.' }}</p>
      <div class="buttons">
        <UiButton :busy="busy === 'export'" @click="exportDb">Export backup</UiButton>
        <input ref="fileInput" type="file" accept=".json,application/json" class="hidden" @change="pick" />
        <UiButton :disabled="!!busy" @click="fileInput?.click()">Choose a backup to import</UiButton>
      </div>
      <p v-if="fileError" class="error" role="alert">{{ fileError }}</p>
      <div v-if="text" class="chosen">
        <p>{{ summary }}</p>
        <div class="buttons">
          <UiButton variant="danger" :busy="busy === 'import'" @click="importDb">Import and replace</UiButton>
          <UiButton variant="ghost" :disabled="!!busy" @click="text = ''">Cancel</UiButton>
        </div>
      </div>
    </div>
  </SectionCard>
</template>

<style scoped>
.row { display: flex; flex-direction: column; gap: var(--space-3); }
p { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); }
.check { display: flex; align-items: center; gap: var(--space-2); font-size: var(--fs-body); color: var(--text-primary); }
.buttons { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.chosen { display: flex; flex-direction: column; gap: var(--space-2); }
.hidden { display: none; }
.error { color: var(--danger); }
</style>
