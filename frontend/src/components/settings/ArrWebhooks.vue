<script setup lang="ts">
// Simposter webhooks inside one Radarr/Sonarr (v1.9.82): list them, add the
// missing ones, remove one. Since v1.9.140 every webhook is for one library;
// since v1.9.156 they follow the libraries ticked on this card (no library or
// preset dropdowns any more): each one is drawn with its library's design
// preset, and saving after a tick or untick adds or moves its webhook (once
// webhooks are in use, SettingsView -> syncLibraryWebhooks). Simposter creates
// and deletes the Webhook connection in Radarr/Sonarr itself, with the saved
// API key; connections that aren't Simposter webhooks are never touched.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useSettingsStore, type ArrInstance } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { addResultText, arrLibraryRows, checkArrWebhook, presetsCopiedText, removeArrWebhooks, type ArrWebhookAdd } from '@/services/arrWebhook'
import { listNames } from '@/services/arrSync'
import { applyCopiedPresets, type CopiedPreset } from '@/services/libraryPresets'
import { confirmDialog } from '@/composables/useConfirm'

type Hook = { id: number; name: string; on_import: boolean; template_id: string; preset_id: string; group_id: string; group: string; library_id: string; address: string }

// saved: the instance is saved (its stored key can be used). unsaved: this
// section has changes not saved yet (a tick, an address), so the webhooks
// still match the last save.
const props = defineProps<{ inst: ArrInstance; type: 'radarr' | 'sonarr'; unsaved: boolean; saved: boolean }>()

const emit = defineEmits<{ changed: [] }>()
const settings = useSettingsStore()
const apiBase = getApiBase()
const label = computed(() => (props.type === 'radarr' ? 'Radarr' : 'Sonarr'))
const app = computed(() => props.inst.name || label.value)

const hooks = ref<Hook[]>([])
const loading = ref(false)
const busy = ref(false)
const adding = ref(false)
const message = ref<{ ok: boolean; text: string } | null>(null)
// Libraries this one serves (as last saved) that have no webhook here yet.
const missing = ref<string[]>([])
// After webhooks are added, the older Simposter webhooks in the same app that
// weren't made for one of its libraries (one preset, every library, or a
// library it no longer serves), offered for removal (v1.9.139).
const older = ref<{ id: number; name: string }[]>([])

const ADDRESS_KEY = 'simposter-webhook-address'
const address = ref(localStorage.getItem(ADDRESS_KEY) || window.location.origin)
// v1.9.157: until the address is typed here, it's the one this Radarr/Sonarr's
// Simposter webhooks already use (as the setup wizard does), not the browser's:
// Radarr often reaches Simposter by container name or another address.
const addressTyped = ref(false)
const onAddressInput = () => {
  addressTyped.value = true
  try { localStorage.setItem(ADDRESS_KEY, address.value.trim()) } catch { /* storage unavailable */ }
}

// The ticked libraries (live, before Save too).
const ticked = computed(() => arrLibraryRows(props.inst, settings.libraryGroups.value, settings.arrInstances.value).filter(r => r.on))
const presets = ref<{ id: string; name?: string }[]>([])

function groupName(h: Hook): string {
  const g = settings.libraryGroups.value.find(x => x.id === h.group_id)
  return g?.name || h.group || (h.library_id ? `library ${h.library_id}` : 'every library (older kind)')
}
// Older webhooks made with one preset keep it; library webhooks use the library's.
function presetName(h: Hook): string {
  if (!h.preset_id) return 'library design'
  return presets.value.find(p => p.id === h.preset_id)?.name || h.preset_id
}

// keepMessage: after an add or remove, keep its result on screen. Reloading the
// list used to clear it at once, so an error flashed by too fast to read.
async function load(keepMessage = false) {
  if (!props.saved) return
  loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/arr/${encodeURIComponent(props.inst.id)}/webhooks`)
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `Failed (${res.status})`)
    hooks.value = data.webhooks || []
    const used = hooks.value.find(h => h.address)?.address
    if (used && !addressTyped.value) address.value = used
    if (data.error) message.value = { ok: false, text: data.error }
    else if (!keepMessage) message.value = null
    const st = await checkArrWebhook(props.inst.id)
    missing.value = (st?.libraries || []).filter(l => !l.has_hook).map(l => l.name)
    if (keepMessage) emit('changed')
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
  } catch { /* names fall back to the preset id */ }
}

const localAddress = computed(() => /^https?:\/\/(localhost|127\.|\[::1\])/i.test(address.value.trim()))
const addressOk = computed(() => /^https?:\/\//i.test(address.value.trim()))
const canAdd = computed(() => props.saved && !props.unsaved && !busy.value && addressOk.value && missing.value.length > 0)

// Adds a webhook for each ticked library that has none yet (v1.9.156: no
// library or preset to pick).
async function add() {
  if (!canAdd.value) return
  busy.value = true
  adding.value = true
  message.value = null
  older.value = []
  try {
    const res = await fetch(`${apiBase}/api/arr/${encodeURIComponent(props.inst.id)}/webhook`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ simposter_url: address.value.trim() }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `Failed (${res.status})`)
    const d = data as ArrWebhookAdd
    applyCopiedPresets(d.presets_copied)
    message.value = { ok: d.status !== 'error', text: addResultText(d) }
    await load(true)
    if (d.status !== 'error') older.value = d.older || []
  } catch (e) {
    message.value = { ok: false, text: e instanceof Error ? e.message : 'Could not add the webhook' }
  } finally {
    busy.value = false
    adding.value = false
  }
}

// v1.9.166: the libraries it drew for keep its preset; say so.
function withPresets(text: string, copied: CopiedPreset[] = []) {
  const more = presetsCopiedText(copied)
  return more ? `${text}. ${more}` : text
}
async function remove(h: Hook) {
  const ok = await confirmDialog({
    title: `Remove "${h.name}" from ${app.value}?`,
    message: `New titles in ${groupName(h)} won't get posters from this webhook any more.`,
    confirmLabel: 'Remove',
    danger: true,
  })
  if (!ok) return
  busy.value = true
  message.value = null
  try {
    const res = await fetch(`${apiBase}/api/arr/${encodeURIComponent(props.inst.id)}/webhooks/${h.id}`, { method: 'DELETE' })
    const data = await res.json().catch(() => ({}))
    if (!res.ok || data.status !== 'removed') throw new Error(data.error || data.detail || `Failed (${res.status})`)
    applyCopiedPresets(data.presets_copied)
    message.value = { ok: true, text: withPresets(`Removed "${h.name}"`, data.presets_copied) }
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
  const copied: CopiedPreset[] = []
  const failed = await removeArrWebhooks(props.inst.id, list, copied)
  busy.value = false
  message.value = failed.length
    ? { ok: false, text: `Couldn't remove ${failed.map(n => `"${n}"`).join(', ')}` }
    : { ok: true, text: withPresets(`Removed ${list.length} older webhook${list.length === 1 ? '' : 's'}`, copied) }
  await load(true)
}

// The webhook sync after a Save runs in the background; read the list again
// when it's done (v1.9.156).
const onSynced = () => { void load(true) }
onMounted(() => { loadPresets(); load(); window.addEventListener('simposter-arr-webhooks-synced', onSynced) })
onBeforeUnmount(() => window.removeEventListener('simposter-arr-webhooks-synced', onSynced))
watch(() => [props.unsaved, props.saved], ([u, s]) => { if (!u && s) load() })
</script>

<template>
  <div class="arr-hooks">
    <div class="arr-hooks-head">
      <strong>Webhooks</strong>
      <span class="scan-hint">{{ app }} tells Simposter when a {{ type === 'radarr' ? 'movie' : 'show' }} is imported, so its poster is made right away. Each ticked library gets its own webhook.</span>
    </div>
    <p v-if="!saved" class="scan-hint">Save Changes first, then add webhooks here.</p>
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

      <label class="arr-hook-address">
        <span class="scan-hint">Simposter address, as {{ app }} sees it (in Docker usually the container name, for example http://simposter:8003)</span>
        <input v-model="address" placeholder="http://simposter:8003" @input="onAddressInput" />
        <span v-if="localAddress" class="scan-hint arr-hook-local">{{ app }} can only reach {{ address.trim() }} if it runs on this same machine, not in its own Docker container. {{ app }} tests the address before it saves.</span>
      </label>
      <p v-if="unsaved" class="scan-hint arr-hook-note">{{ hooks.length ? 'Save Changes first. Then each library you ticked gets its webhook here, and one you unticked loses it.' : 'Save Changes first, then add webhooks for the libraries you ticked.' }}</p>
      <div v-else-if="missing.length" class="arr-hook-add">
        <span class="arr-hook-missing">{{ listNames(missing) }} {{ missing.length === 1 ? 'has' : 'have' }} no webhook yet.</span>
        <button type="button" class="secondary" :disabled="!canAdd" @click="add">{{ busy ? 'Working…' : (missing.length === 1 ? 'Add webhook' : `Add ${missing.length} webhooks`) }}</button>
      </div>
      <p v-else-if="!ticked.length" class="scan-hint">No library uses {{ app }} yet: tick one under Libraries to give it a webhook.</p>
      <div v-if="older.length" class="arr-hook-older">
        <span>{{ app }} still has {{ older.length === 1 ? 'an older Simposter webhook' : `${older.length} older Simposter webhooks` }}:
          {{ older.map(h => `"${h.name}"`).join(', ') }}, not for one of its libraries. With a webhook for each library {{ older.length === 1 ? "it isn't" : "they aren't" }} needed; kept, {{ older.length === 1 ? 'it' : 'they' }} can still make a title's poster with an older design.</span>
        <div class="arr-hook-older-btns">
          <button type="button" class="secondary" :disabled="busy" @click="removeOlder">Remove {{ older.length === 1 ? 'it' : 'them' }}</button>
          <button type="button" class="remove-btn-text keep" :disabled="busy" @click="older = []">Keep</button>
        </div>
      </div>
      <p v-if="adding" class="scan-hint">Waiting for {{ app }}: it tests the Simposter address above before saving. This can take up to two minutes.</p>
      <p class="scan-hint">A library's webhook draws its titles with the library's design (Settings → Library groups), or a rule's design when its tag matches. Once {{ app }} has webhooks, saving after you tick or untick a library adds or removes its webhook.</p>
      <!-- v1.9.155: say why Add webhook is greyed out instead of leaving it to guesswork. -->
      <p v-if="!addressOk && missing.length" class="test-result-inline arr-hook-msg">Type the Simposter address, starting with http:// or https://, to add a webhook.</p>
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
.arr-hook-address input { padding: 7px 9px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-small); }
.arr-hook-missing { flex: 1; min-width: 140px; font-size: var(--fs-small); color: var(--text-primary); }
.arr-hook-address { display: flex; flex-direction: column; gap: 4px; }
.arr-hook-address input { width: 100%; box-sizing: border-box; font-family: var(--font-mono, monospace); }
.arr-hooks .scan-hint { color: var(--text-secondary); font-size: var(--fs-meta); margin: 0; }
.arr-hooks .arr-hook-note { color: #f5a524; }
:root[data-theme='light'] .arr-hooks .arr-hook-note { color: color-mix(in srgb, #f5a524 55%, black); }
.test-result-inline { margin: 0; font-size: var(--fs-small); color: #f05d7b; }
.test-result-inline.ok { color: #3dd6b7; }
button.secondary { padding: 7px 14px; border: 1px solid var(--border); border-radius: 8px; background: rgba(255, 255, 255, 0.06); color: var(--text-primary); font-size: var(--fs-small); cursor: pointer; white-space: nowrap; }
button.secondary:hover:not(:disabled) { background: rgba(255, 255, 255, 0.08); border-color: var(--accent); }
button:disabled { opacity: 0.5; cursor: not-allowed; }
.remove-btn-text { background: none; border: none; padding: 2px 4px; font-size: var(--fs-meta); font-weight: 600; color: #f05d7b; cursor: pointer; }
:root[data-theme='light'] .remove-btn-text, :root[data-theme='light'] .test-result-inline { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] .test-result-inline.ok { color: color-mix(in srgb, #3dd6b7 55%, black); }
</style>
