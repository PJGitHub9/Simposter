<script setup lang="ts">
// Simposter webhooks inside one Radarr/Sonarr (v1.9.82): list them, add one,
// remove one. Since v1.9.140 every webhook is for one library (no webhook for
// every library any more); "Each library" adds one per library at once, with
// no preset, so each title is drawn with its library's design preset. Simposter creates and deletes
// the Webhook connection in Radarr/Sonarr itself, with the saved API key;
// connections that aren't Simposter webhooks are never touched.
import { computed, onMounted, ref, watch } from 'vue'
import { useSettingsStore, type ArrInstance } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { addResultText, checkArrWebhook, libraryArrId, removeArrWebhooks, type ArrWebhookAdd } from '@/services/arrWebhook'

type Hook = { id: number; name: string; on_import: boolean; template_id: string; preset_id: string; group_id: string; group: string; library_id: string; address: string }

const props = defineProps<{ inst: ArrInstance; type: 'radarr' | 'sonarr'; unsaved: boolean }>()

const settings = useSettingsStore()
const apiBase = getApiBase()
const label = computed(() => (props.type === 'radarr' ? 'Radarr' : 'Sonarr'))
const app = computed(() => props.inst.name || label.value)

const hooks = ref<Hook[]>([])
const loading = ref(false)
const busy = ref(false)
const adding = ref(false)
const message = ref<{ ok: boolean; text: string } | null>(null)
// After webhooks are added, the older Simposter webhooks in the same app that
// weren't made for one library (one preset, or every library), offered for
// removal (v1.9.139; found by id since v1.9.140).
const older = ref<{ id: number; name: string }[]>([])

const ADDRESS_KEY = 'simposter-webhook-address'
const address = ref(localStorage.getItem(ADDRESS_KEY) || window.location.origin)
watch(address, v => { try { localStorage.setItem(ADDRESS_KEY, v.trim()) } catch { /* storage unavailable */ } })

// Only the libraries that use this one (v1.9.145): each library has one Radarr/Sonarr.
const groups = computed(() => settings.libraryGroups.value.filter(g => g.mediaType === (props.type === 'radarr' ? 'movie' : 'tv')
  && g.members.length > 0 && libraryArrId(g, settings.arrInstances.value) === props.inst.id))
// EACH: one webhook for each library this app serves (v1.9.140).
const EACH = '__each__'
const groupId = ref(EACH)
watch(groupId, v => { if (v === EACH) presetId.value = '' })
const presets = ref<{ id: string; name?: string }[]>([])
const presetId = ref('')

function groupName(h: Hook): string {
  const g = settings.libraryGroups.value.find(x => x.id === h.group_id)
  return g?.name || h.group || (h.library_id ? `library ${h.library_id}` : 'every library (older kind)')
}
function presetName(h: Hook): string {
  if (!h.preset_id) return 'library design preset'
  return presets.value.find(p => p.id === h.preset_id)?.name || h.preset_id
}

// keepMessage: after an add or remove, keep its result on screen. Reloading the
// list used to clear it at once, so an error flashed by too fast to read.
async function load(keepMessage = false) {
  if (props.unsaved) return
  loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/arr/${encodeURIComponent(props.inst.id)}/webhooks`)
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `Failed (${res.status})`)
    hooks.value = data.webhooks || []
    if (data.error) message.value = { ok: false, text: data.error }
    else if (!keepMessage) message.value = null
  } catch (e) {
    message.value = { ok: false, text: e instanceof Error ? e.message : 'Could not read the webhooks' }
  } finally {
    loading.value = false
  }
}

async function loadPresets() {
  try {
    const data = await (await fetch(`${apiBase}/api/presets`)).json()
    presets.value = data?.uniformlogo?.presets || []
  } catch { /* the select stays empty */ }
}

const addressOk = computed(() => /^https?:\/\//i.test(address.value.trim()))
const canAdd = computed(() => !props.unsaved && !busy.value && addressOk.value)

async function add() {
  if (!canAdd.value) return
  busy.value = true
  adding.value = true
  message.value = null
  older.value = []
  try {
    const each = groupId.value === EACH
    const res = each
      ? await fetch(`${apiBase}/api/arr/${encodeURIComponent(props.inst.id)}/webhook`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ simposter_url: address.value.trim() }),
        })
      : await fetch(`${apiBase}/api/arr/${encodeURIComponent(props.inst.id)}/webhooks`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ simposter_url: address.value.trim(), template_id: presetId.value ? 'uniformlogo' : '', preset_id: presetId.value, group_id: groupId.value }),
        })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `Failed (${res.status})`)
    if (each) {
      const d = data as ArrWebhookAdd
      message.value = { ok: d.status !== 'error', text: addResultText(d) }
    } else if (data.status === 'created') message.value = { ok: true, text: `Added "${data.name}" to ${app.value}` }
    else if (data.status === 'exists') message.value = { ok: true, text: `${app.value} already has this webhook ("${data.name}"), left as is` }
    else message.value = { ok: false, text: data.error || 'Could not add the webhook' }
    await load(true)
    if (data.status !== 'error') {
      older.value = each ? ((data as ArrWebhookAdd).older || []) : ((await checkArrWebhook(props.inst.id))?.older || [])
    }
  } catch (e) {
    message.value = { ok: false, text: e instanceof Error ? e.message : 'Could not add the webhook' }
  } finally {
    busy.value = false
    adding.value = false
  }
}

async function remove(h: Hook) {
  if (!confirm(`Remove "${h.name}" from ${app.value}? New titles in ${groupName(h)} won't get posters from this webhook any more.`)) return
  busy.value = true
  message.value = null
  try {
    const res = await fetch(`${apiBase}/api/arr/${encodeURIComponent(props.inst.id)}/webhooks/${h.id}`, { method: 'DELETE' })
    const data = await res.json().catch(() => ({}))
    if (!res.ok || data.status !== 'removed') throw new Error(data.error || data.detail || `Failed (${res.status})`)
    message.value = { ok: true, text: `Removed "${h.name}"` }
    await load(true)
  } catch (e) {
    message.value = { ok: false, text: e instanceof Error ? e.message : 'Could not remove the webhook' }
  } finally {
    busy.value = false
  }
}

async function removeOlder() {
  const list = older.value
  older.value = []
  busy.value = true
  const failed = await removeArrWebhooks(props.inst.id, list)
  busy.value = false
  message.value = failed.length
    ? { ok: false, text: `Couldn't remove ${failed.map(n => `"${n}"`).join(', ')}` }
    : { ok: true, text: `Removed ${list.length} older webhook${list.length === 1 ? '' : 's'}` }
  await load(true)
}

onMounted(() => { loadPresets(); load() })
watch(() => props.unsaved, u => { if (!u) load() })
</script>

<template>
  <div class="arr-hooks">
    <div class="arr-hooks-head">
      <strong>Webhooks</strong>
      <span class="scan-hint">{{ app }} tells Simposter when a {{ type === 'radarr' ? 'movie' : 'show' }} is imported, so its poster is made right away.</span>
    </div>
    <p v-if="unsaved" class="scan-hint">Save Changes first, then add webhooks here.</p>
    <template v-else>
      <p v-if="loading" class="scan-hint">Reading {{ app }}'s webhooks…</p>
      <ul v-else-if="hooks.length" class="arr-hook-list">
        <li v-for="h in hooks" :key="h.id">
          <span class="arr-hook-name">{{ h.name }}</span>
          <span class="arr-hook-meta">{{ groupName(h) }} · {{ presetName(h) }}{{ h.on_import ? '' : ' · import is off' }}</span>
          <button type="button" class="remove-btn-text" :disabled="busy" @click="remove(h)">Remove</button>
        </li>
      </ul>
      <p v-else class="scan-hint">No Simposter webhook in {{ app }} yet.</p>

      <div class="arr-hook-add">
        <select v-model="groupId" aria-label="Library for the new webhook">
          <option :value="EACH">Each {{ type === 'radarr' ? 'movie' : 'TV' }} library (one webhook each)</option>
          <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
        </select>
        <select v-model="presetId" :disabled="groupId === EACH" aria-label="Poster preset for the new webhook">
          <option value="">Each library's design preset</option>
          <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }} (instead of the library's)</option>
        </select>
        <button type="button" class="secondary" :disabled="!canAdd" @click="add">{{ busy ? 'Working…' : 'Add webhook' }}</button>
      </div>
      <div v-if="older.length" class="arr-hook-older">
        <span>{{ app }} still has {{ older.length === 1 ? 'an older Simposter webhook' : `${older.length} older Simposter webhooks` }}:
          {{ older.map(h => `"${h.name}"`).join(', ') }}, not for one of its libraries. With a webhook for each library {{ older.length === 1 ? "it isn't" : "they aren't" }} needed; kept, {{ older.length === 1 ? 'it' : 'they' }} can still make a title's poster with an older preset.</span>
        <div class="arr-hook-older-btns">
          <button type="button" class="secondary" :disabled="busy" @click="removeOlder">Remove {{ older.length === 1 ? 'it' : 'them' }}</button>
          <button type="button" class="remove-btn-text keep" :disabled="busy" @click="older = []">Keep</button>
        </div>
      </div>
      <p v-if="adding" class="scan-hint">Waiting for {{ app }}: it tests the Simposter address below before saving. This can take up to two minutes.</p>
      <p class="scan-hint">Each library gets its own webhook. Its titles get the library's design preset (Settings → Libraries), or a rule's preset when its tag matches. "Each library" adds one for every {{ type === 'radarr' ? 'movie' : 'TV' }} library that uses {{ app }} (pick a library's {{ type === 'radarr' ? 'Radarr' : 'Sonarr' }} in Settings → Libraries).</p>
      <label class="arr-hook-address">
        <span class="scan-hint">Simposter address, as {{ app }} sees it (in Docker usually the container name, for example http://simposter:8003)</span>
        <input v-model="address" placeholder="http://simposter:8003" />
      </label>
      <!-- v1.9.155: say why Add webhook is greyed out instead of leaving it to guesswork. -->
      <p v-if="!addressOk" class="test-result-inline arr-hook-msg">Type the Simposter address, starting with http:// or https://, to add a webhook.</p>
      <p v-if="!groups.length" class="scan-hint">No {{ type === 'radarr' ? 'movie' : 'TV' }} library uses {{ app }}. Pick it for a library in Settings → Libraries first.</p>
    </template>
    <p v-if="message" class="test-result-inline arr-hook-msg" :class="{ ok: message.ok }">
      <span>{{ message.text }}</span>
      <button type="button" class="remove-btn-text" aria-label="Close message" @click="message = null">Close</button>
    </p>
  </div>
</template>

<style scoped>
.arr-hook-older { display: flex; flex-direction: column; gap: 6px; padding: 8px 10px; border: 1px solid color-mix(in srgb, var(--accent) 40%, transparent); border-radius: 6px; font-size: var(--fs-small); color: var(--text-primary); }
.arr-hook-older-btns { display: flex; gap: 8px; align-items: center; }
.remove-btn-text.keep { color: var(--text-secondary); }
.arr-hook-msg { display: flex; align-items: flex-start; gap: 10px; }
.arr-hook-msg > span { flex: 1 1 auto; }
.arr-hooks { margin-top: 12px; padding-top: 12px; border-top: 1px solid rgba(255, 255, 255, 0.06); display: flex; flex-direction: column; gap: 8px; }
.arr-hooks-head { display: flex; flex-direction: column; gap: 2px; }
.arr-hooks-head strong { font-size: var(--fs-small); color: var(--text-primary); }
.arr-hook-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.arr-hook-list li { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 6px 10px; border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 6px; }
.arr-hook-name { font-weight: 600; font-size: var(--fs-small); }
.arr-hook-meta { flex: 1; font-size: var(--fs-meta); color: var(--text-secondary); }
.arr-hook-add { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.arr-hook-add select, .arr-hook-address input { padding: 7px 9px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-small); }
.arr-hook-add select { flex: 1; min-width: 140px; }
.arr-hook-address { display: flex; flex-direction: column; gap: 4px; }
.arr-hook-address input { width: 100%; box-sizing: border-box; font-family: var(--font-mono, monospace); }
.arr-hooks .scan-hint { color: var(--text-secondary); font-size: var(--fs-meta); margin: 0; }
.test-result-inline { margin: 0; font-size: var(--fs-small); color: #f05d7b; }
.test-result-inline.ok { color: #3dd6b7; }
button.secondary { padding: 7px 14px; border: 1px solid var(--border); border-radius: 8px; background: rgba(255, 255, 255, 0.06); color: var(--text-primary); font-size: var(--fs-small); cursor: pointer; white-space: nowrap; }
button.secondary:hover:not(:disabled) { background: rgba(255, 255, 255, 0.08); border-color: var(--accent); }
button:disabled { opacity: 0.5; cursor: not-allowed; }
.remove-btn-text { background: none; border: none; padding: 2px 4px; font-size: var(--fs-meta); font-weight: 600; color: #f05d7b; cursor: pointer; }
:root[data-theme='light'] .remove-btn-text, :root[data-theme='light'] .test-result-inline { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] .test-result-inline.ok { color: color-mix(in srgb, #3dd6b7 55%, black); }
</style>
