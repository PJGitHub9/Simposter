<script setup lang="ts">
// Title behind the subject (v2.1.0-beta.4): install or remove the opt-in
// cut-out add-on (ONNX Runtime + one model, kept in the config folder).
// GET/POST /api/subject-cutout*, backend/subject_cutout.py.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { checkCutout } from '@/services/subjectCutout'
import { confirmDialog } from '@/composables/useConfirm'

interface Progress { state: 'idle' | 'installing' | 'error'; step: string; percent: number; message: string; error: string }
interface Status {
  installed: boolean
  model: string | null
  runtime_version: string | null
  size_bytes: number
  note: string
  progress: Progress
  models: Record<string, { label: string; size: number }>
}

const apiBase = getApiBase()
const st = ref<Status | null>(null)
const model = ref('isnet')
const busy = ref(false)
const failed = ref('')
let timer: ReturnType<typeof setTimeout> | null = null

const installing = computed(() => st.value?.progress.state === 'installing')
const mb = (n: number) => `${Math.round(n / 1e6)} MB`

async function load() {
  try {
    const res = await fetch(`${apiBase}/api/subject-cutout`)
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    st.value = await res.json()
    if (st.value?.model) model.value = st.value.model
  } catch (e) {
    failed.value = `Couldn't read the add-on's status: ${e}`
  }
  if (timer) clearTimeout(timer)
  if (installing.value) timer = setTimeout(load, 1000)
  else checkCutout(true)
}

async function post(path: string, body?: unknown) {
  busy.value = true
  failed.value = ''
  try {
    const res = await fetch(`${apiBase}/api/subject-cutout/${path}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    st.value = data
  } catch (e) {
    failed.value = String(e instanceof Error ? e.message : e)
  } finally {
    busy.value = false
    load()
  }
}

const install = () => post('install', { model: model.value })
async function remove() {
  const ok = await confirmDialog({
    title: 'Remove the subject cut-out add-on?',
    message: 'Presets with "behind the subject" on render as usual until you install it again.',
    confirmLabel: 'Remove',
    danger: true,
  })
  if (!ok) return
  post('remove')
}

onMounted(load)
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })
</script>

<template>
  <div class="section">
    <h3>Title behind the subject</h3>
    <p class="section-description">
      An add-on that finds the main subject of the art (a person, a car) and draws it in front of the logo or text,
      for presets with "Behind the subject" on. It isn't in the Docker image: installing puts ONNX Runtime and one model
      in your config folder, so it stays through container updates. It needs pypi.org and github.com once.
    </p>

    <template v-if="st">
      <div v-if="st.installed" class="sc-row">
        <span class="sc-ok">Installed</span>
        <span>{{ st.models[st.model || '']?.label }} · ONNX Runtime {{ st.runtime_version }} · {{ mb(st.size_bytes) }} on disk</span>
      </div>
      <div v-else-if="st.note" class="sc-warn">{{ st.note }}</div>

      <label class="sc-label" for="sc-model">Model</label>
      <select id="sc-model" v-model="model" :disabled="installing || busy">
        <option v-for="(m, key) in st.models" :key="key" :value="key">{{ m.label }}</option>
      </select>

      <div class="sc-actions">
        <button :disabled="installing || busy || (st.installed && st.model === model)" @click="install">
          {{ st.installed ? (st.model === model ? 'Installed' : 'Switch model') : 'Install' }}
        </button>
        <button v-if="st.installed || st.size_bytes" class="secondary" :disabled="installing || busy" @click="remove">Remove</button>
      </div>

      <div v-if="installing" class="sc-progress">
        <div class="sc-bar"><div class="sc-fill" :style="{ width: `${st.progress.percent}%` }" /></div>
        <span>{{ st.progress.step }} · {{ st.progress.percent }}%</span>
      </div>
      <div v-else-if="st.progress.state === 'error'" class="sc-warn">Install failed: {{ st.progress.error }}</div>
      <div v-else-if="st.progress.message" class="field-hint">{{ st.progress.message }}</div>
    </template>
    <div v-if="failed" class="sc-warn">{{ failed }}</div>
  </div>
</template>

<style scoped>
.sc-row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }
.sc-ok { color: var(--success, #3fb950); font-weight: 600; }
.sc-warn { color: var(--warning, #d29922); margin: 8px 0; }
.sc-label { display: block; margin: 8px 0 4px; }
.sc-actions { display: flex; gap: 8px; margin-top: 10px; }
.sc-progress { display: flex; flex-direction: column; gap: 6px; margin-top: 10px; }
.sc-bar { height: 6px; border-radius: 3px; background: rgba(127, 127, 127, 0.25); overflow: hidden; }
.sc-fill { height: 100%; background: var(--accent, #58a6ff); transition: width 0.4s; }
</style>
