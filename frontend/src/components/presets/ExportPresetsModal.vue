<script setup lang="ts">
// Export presets (v1.9.117): tick presets by kind, download one file.
// Uses the share endpoint (backend/api/preset_share.py): a .json, or a .zip
// when overlay images or fonts go with it. Template Manager > Import opens both.
import { computed, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

type PresetLite = { id: string; name?: string }
const props = defineProps<{
  presets: Record<string, { presets: PresetLite[] }>
  initial?: string[]  // "template::preset" keys to start ticked; none = everything
}>()
const emit = defineEmits<{ close: [] }>()

const KINDS: Array<{ id: string; label: string }> = [
  { id: 'uniformlogo', label: 'Posters' },
  { id: 'kometa', label: 'Collection (Kometa)' },
  { id: 'thumbart', label: 'Thumb art' },
  { id: 'titlecard', label: 'Title cards' },
  { id: 'backdrop', label: 'Backdrops' },
  { id: 'collection', label: 'Collection (Simposter)' },
]
const groups = computed(() => {
  const known = KINDS.map(k => k.id)
  const extra = Object.keys(props.presets || {}).filter(id => !known.includes(id)).map(id => ({ id, label: id }))
  return [...KINDS, ...extra]
    .map(k => ({ ...k, items: [...(props.presets?.[k.id]?.presets || [])].sort((a, b) => (a.name || a.id).localeCompare(b.name || b.id)) }))
    .filter(g => g.items.length)
})
const key = (tpl: string, id: string) => `${tpl}::${id}`
const allKeys = computed(() => groups.value.flatMap(g => g.items.map(p => key(g.id, p.id))))

const picked = ref<Set<string>>(new Set(props.initial?.length ? props.initial : allKeys.value))
const open = ref<Set<string>>(new Set())
const includeOverlays = ref(true)
const downloading = ref(false)
const error = ref('')

const countIn = (g: { id: string; items: PresetLite[] }) => g.items.filter(p => picked.value.has(key(g.id, p.id))).length
function toggle(k: string) {
  const s = new Set(picked.value)
  if (s.has(k)) s.delete(k); else s.add(k)
  picked.value = s
}
function toggleGroup(g: { id: string; items: PresetLite[] }) {
  const s = new Set(picked.value)
  const all = countIn(g) === g.items.length
  for (const p of g.items) { if (all) s.delete(key(g.id, p.id)); else s.add(key(g.id, p.id)) }
  picked.value = s
}
function only(g: { id: string; items: PresetLite[] }) {
  picked.value = new Set(g.items.map(p => key(g.id, p.id)))
}
function toggleOpen(id: string) {
  const s = new Set(open.value)
  if (s.has(id)) s.delete(id); else s.add(id)
  open.value = s
}
const total = computed(() => picked.value.size)

async function download() {
  const keys = [...picked.value].map(k => {
    const [template_id = '', preset_id = ''] = k.split('::')
    return { template_id, preset_id }
  }).filter(k => k.template_id && k.preset_id)
  if (!keys.length) return
  downloading.value = true
  error.value = ''
  try {
    const res = await fetch(`${getApiBase()}/api/presets/share`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ keys, include_overlays: includeOverlays.value, compact: true }),
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const blob = await res.blob()
    const match = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = match?.[1] || 'simposter-presets.json'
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
    <div class="modal-overlay epm-backdrop" @click.self="emit('close')">
      <div class="epm-modal" role="dialog" aria-labelledby="epm-title">
        <div class="epm-head">
          <h3 id="epm-title">Export presets</h3>
          <button class="epm-x" aria-label="Close" @click="emit('close')">✕</button>
        </div>
        <div class="epm-body">
          <p class="hint">Tick what to export. You get one file; open it in Presets with <strong>Open file</strong> to import it.</p>
          <div class="epm-quick">
            <button type="button" class="btn small" @click="picked = new Set(allKeys)">Everything</button>
            <button type="button" class="btn small" @click="picked = new Set()">None</button>
          </div>
          <div class="epm-groups">
            <div v-for="g in groups" :key="g.id" class="epm-group">
              <div class="epm-group-head">
                <label class="epm-check">
                  <input
                    type="checkbox"
                    :checked="countIn(g) === g.items.length"
                    :indeterminate.prop="countIn(g) > 0 && countIn(g) < g.items.length"
                    @change="toggleGroup(g)"
                  />
                  <span class="epm-kind">{{ g.label }}</span>
                </label>
                <span class="epm-count">{{ countIn(g) }} of {{ g.items.length }}</span>
                <button type="button" class="link" @click="only(g)">Only these</button>
                <button type="button" class="link" :aria-expanded="open.has(g.id)" @click="toggleOpen(g.id)">
                  {{ open.has(g.id) ? 'Hide list' : 'Pick some' }}
                </button>
              </div>
              <div v-if="open.has(g.id)" class="epm-list">
                <label v-for="p in g.items" :key="p.id" class="epm-check epm-item">
                  <input type="checkbox" :checked="picked.has(key(g.id, p.id))" @change="toggle(key(g.id, p.id))" />
                  <span>{{ p.name || p.id }}</span>
                </label>
              </div>
            </div>
            <p v-if="!groups.length" class="hint">No presets yet.</p>
          </div>
          <label class="epm-check">
            <input v-model="includeOverlays" type="checkbox" />
            <span>Include the overlays they use <span class="hint">(with their images and fonts; then it may download as a .zip)</span></span>
          </label>
          <p v-if="error" class="warn">{{ error }}</p>
          <div class="epm-foot">
            <button class="btn" @click="emit('close')">Cancel</button>
            <button class="btn primary" :disabled="!total || downloading" @click="download">
              {{ downloading ? 'Preparing…' : `Download ${total} preset${total === 1 ? '' : 's'}` }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.epm-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.6); display: flex; align-items: center; justify-content: center; z-index: 1100; padding: 16px; }
.epm-modal { width: min(560px, 100%); max-height: calc(100vh - 32px); display: flex; flex-direction: column; background: var(--surface, #141824); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5); }
.epm-head { display: flex; align-items: center; justify-content: space-between; padding: 0.9rem 1.1rem; border-bottom: 1px solid var(--border, #2a2f3e); }
.epm-head h3 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary); }
.epm-x { background: none; border: none; color: var(--text-secondary); cursor: pointer; font-size: var(--fs-lead); }
.epm-x:hover { color: var(--text-primary); }
.epm-body { padding: 1rem 1.1rem; display: flex; flex-direction: column; gap: 0.8rem; color: var(--text-primary); font-size: var(--fs-body); min-height: 0; overflow-y: auto; }
.epm-body p { margin: 0; line-height: 1.45; }
.hint { color: var(--text-secondary); }
.warn { color: #ff6b6b; }
.epm-quick { display: flex; gap: 0.5rem; }
.epm-groups { display: flex; flex-direction: column; border: 1px solid var(--border, #2a2f3e); border-radius: 10px; }
.epm-group + .epm-group { border-top: 1px solid var(--border, #2a2f3e); }
.epm-group-head { display: flex; align-items: center; gap: 0.75rem; padding: 0.7rem 0.9rem; flex-wrap: wrap; }
.epm-group-head .epm-check { flex: 1 1 160px; }
.epm-kind { font-weight: 600; }
.epm-count { color: var(--text-secondary); font-size: var(--fs-small); }
.epm-check { display: flex; align-items: flex-start; gap: 0.5rem; cursor: pointer; }
.epm-check input { margin-top: 0.2rem; }
.epm-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 0.35rem 1rem; padding: 0 0.9rem 0.8rem 2.2rem; max-height: 240px; overflow-y: auto; }
.epm-item { font-size: var(--fs-small); }
.link { background: none; border: 0; padding: 0; color: var(--accent); cursor: pointer; font-size: var(--fs-small); }
.link:hover { text-decoration: underline; }
.epm-foot { display: flex; justify-content: flex-end; gap: 0.5rem; padding-top: 0.2rem; }
.btn { padding: 0.5rem 0.95rem; border-radius: 8px; border: 1px solid var(--border, #2a2f3e); background: var(--surface-soft, rgba(255, 255, 255, 0.04)); color: var(--text-primary); cursor: pointer; font-size: var(--fs-body); }
.btn.small { padding: 0.3rem 0.7rem; font-size: var(--fs-small); }
.btn.primary { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
