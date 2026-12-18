<script setup lang="ts">
// Setup wizard step: connect Radarr/Sonarr and create Simposter's webhooks in
// them, one per library (v1.9.140). A connection is saved as soon as it tests fine (like Settings →
// Media Servers), so the webhook button can use the stored key. Each library
// is linked to its Radarr/Sonarr on the Group settings step (GroupRulesStep).
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useSettingsStore, type ArrInstance } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { mediaServerId } from '@/services/mediaServerId'
import { checkArrWebhook, existingWebhookText, wrongAppWebhookText, addResultText, removeArrWebhooks, type ArrWebhookAdd } from '@/services/arrWebhook'

type ArrType = 'radarr' | 'sonarr'
type Result = { ok: boolean; message: string }

// presetFree (v1.9.99): no preset needed; each library's webhook draws its
// titles with that library's design preset.
const props = defineProps<{ presetId: string; presetFree?: boolean }>()

const settings = useSettingsStore()
const apiBase = getApiBase()
const TYPES: ArrType[] = ['radarr', 'sonarr']
const label = (t: ArrType) => (t === 'radarr' ? 'Radarr' : 'Sonarr')
const forType = (t: ArrType) => settings.arrInstances.value.filter(i => i.type === t)

const simposterUrl = ref(window.location.origin)
const drafts = reactive<Record<ArrType, { name: string; url: string; apiKey: string; open: boolean; testing: boolean; result: Result | null }>>({
  radarr: { name: '', url: '', apiKey: '', open: false, testing: false, result: null },
  sonarr: { name: '', url: '', apiKey: '', open: false, testing: false, result: null },
})
const testResults = reactive<Record<string, Result>>({})
const testing = reactive<Record<string, boolean>>({})
const hookBusy = reactive<Record<string, boolean>>({})
// The webhook endpoint reads the saved instance, so its button waits for the save.
const saving = reactive<Record<string, boolean>>({})
const hookResults = reactive<Record<string, Result>>({})
// Instances whose libraries all have their Simposter webhook: no button, just a note.
const hookExists = reactive<Record<string, boolean>>({})
// Older Simposter webhooks (one preset, or every library) offered for removal.
const older = reactive<Record<string, { id: number; name: string }[]>>({})
const checkHook = async (inst: ArrInstance) => {
  const ids = libsFor(inst).map(g => g.id)
  const r = await checkArrWebhook(inst.id, ids)
  if (r?.status === 'wrong_app') {
    hookResults[inst.id] = { ok: false, message: wrongAppWebhookText(r, label(inst.type)) }
    return
  }
  older[inst.id] = r?.older || []
  hookExists[inst.id] = r?.status === 'exists'
  if (r?.status === 'exists') hookResults[inst.id] = { ok: r.on_import, message: existingWebhookText(r, label(inst.type)) }
  else {
    const have = (r?.libraries || []).filter(l => l.has_hook).map(l => l.name)
    if (have.length) hookResults[inst.id] = { ok: true, message: `Already set up for ${have.join(', ')}` }
    else delete hookResults[inst.id]
  }
}
onMounted(() => { for (const i of settings.arrInstances.value) void checkHook(i) })
// With several of one type: which one every movie (Radarr) / TV (Sonarr) library uses.
const chosen = reactive<Record<ArrType, string>>({ radarr: '', sonarr: '' })
// Show the instance a library group already uses, else the first one.
const fillChosen = () => {
  for (const t of TYPES) {
    const list = forType(t)
    if (list.some(i => i.id === chosen[t])) continue
    const media = t === 'radarr' ? 'movie' : 'tv'
    const linked = settings.libraryGroups.value.find(g => g.mediaType === media && list.some(i => i.id === g.arrInstanceId))
    chosen[t] = linked?.arrInstanceId || list[0]?.id || ''
  }
}
fillChosen()
watch(() => settings.arrInstances.value.length, fillChosen)
// The library groups an instance gets a webhook for (v1.9.140): those linked
// to it, and the unlinked ones of its kind when it's the one picked for them.
const libsFor = (inst: ArrInstance) => {
  const t = inst.type as ArrType
  const media = t === 'radarr' ? 'movie' : 'tv'
  return settings.libraryGroups.value.filter(g => g.mediaType === media && g.members.length > 0
    && (g.arrInstanceId ? g.arrInstanceId === inst.id : (chosen[t] || forType(t)[0]?.id) === inst.id))
}
watch(() => [chosen.radarr, chosen.sonarr], () => { for (const i of settings.arrInstances.value) void checkHook(i) })
// Set when an instance is added or the "use for all" choice is changed here;
// a wizard re-run only links library groups then.
const touched = ref(false)

const runTest = async (type: ArrType, url: string, apiKey: string, instanceId?: string): Promise<Result> => {
  try {
    const res = await fetch(`${apiBase}/api/arr/test`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type, url, apiKey, instance_id: instanceId }),
    })
    const data = await res.json()
    if (res.ok && data.ok) return { ok: true, message: `Connected to ${data.app} ${data.version}`.trim() }
    return { ok: false, message: data.error || data.detail || 'Could not connect' }
  } catch {
    return { ok: false, message: 'Could not connect' }
  }
}

const testExisting = async (inst: ArrInstance) => {
  testing[inst.id] = true
  testResults[inst.id] = await runTest(inst.type as ArrType, inst.url, inst.apiKey || '', inst.id)
  testing[inst.id] = false
}

const testAndAdd = async (type: ArrType) => {
  const d = drafts[type]
  const url = d.url.trim()
  if (!url || !d.apiKey) return
  d.testing = true
  d.result = await runTest(type, url, d.apiKey)
  d.testing = false
  if (!d.result.ok) return
  const id = mediaServerId(type, url)
  const entry: ArrInstance = { id, type, name: d.name.trim(), url, apiKey: d.apiKey, enabled: true }
  settings.arrInstances.value = [...settings.arrInstances.value.filter(i => i.id !== id), entry]
  saving[id] = true
  try { await settings.save() } catch { /* the page-wide save at Finish sends it too */ }
  saving[id] = false
  void checkHook(entry)
  testResults[id] = d.result
  touched.value = true
  Object.assign(d, { name: '', url: '', apiKey: '', open: false, result: null })
}

// Radarr/Sonarr kinds whose webhooks were set up in this run (v1.9.141): the
// wizard checks them again after the group step, where libraries get linked.
const hookedTypes = new Set<string>()
const setUpWebhook = async (inst: ArrInstance) => {
  hookBusy[inst.id] = true
  try {
    const res = await fetch(`${apiBase}/api/arr/${encodeURIComponent(inst.id)}/webhook`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      // One webhook per library (v1.9.140): each draws its titles with that
      // library's design preset, which the wizard sets to the preset picked here.
      body: JSON.stringify({ simposter_url: simposterUrl.value.trim(), group_ids: libsFor(inst).map(g => g.id) }),
    })
    const data = await res.json().catch(() => ({})) as ArrWebhookAdd & { detail?: string }
    if (!res.ok) hookResults[inst.id] = { ok: false, message: data.detail || `Failed (${res.status})` }
    else {
      hookResults[inst.id] = { ok: data.status !== 'error', message: addResultText(data) }
      if (data.status === 'created' || data.status === 'exists') hookExists[inst.id] = true
      if (data.status !== 'error') hookedTypes.add(inst.type)
      older[inst.id] = data.older || []
    }
  } catch {
    hookResults[inst.id] = { ok: false, message: 'Failed' }
  } finally {
    hookBusy[inst.id] = false
  }
}
const removeOlder = async (inst: ArrInstance) => {
  const list = older[inst.id] || []
  older[inst.id] = []
  hookBusy[inst.id] = true
  const failed = await removeArrWebhooks(inst.id, list)
  hookBusy[inst.id] = false
  hookResults[inst.id] = failed.length
    ? { ok: false, message: `Couldn't remove ${failed.map(n => `"${n}"`).join(', ')}` }
    : { ok: true, message: `Removed ${list.length} older webhook${list.length === 1 ? '' : 's'}` }
}

// v1.9.141: no preset needed; each library's webhook draws with that library's
// design preset, which the group step sets.
const canHook = computed(() => /^https?:\/\//i.test(simposterUrl.value.trim()))

// Simposter's own tags in Radarr/Sonarr (v1.9.70), saved right away like the connection.
const OUR_TAGS: Record<ArrType, string> = {
  radarr: 'simposter, simposter-overlay',
  sonarr: 'simposter-series, simposter-season, simposter-titlecards, simposter-overlays',
}
const setTagTitles = async (inst: ArrInstance, on: boolean) => {
  settings.arrInstances.value = settings.arrInstances.value.map(i => (i.id === inst.id ? { ...i, tagTitles: on } : i))
  try { await settings.save() } catch { /* the save at Finish sends it too */ }
}

/** The instance every movie (radarr) / TV (sonarr) library group should be
 *  linked to at Finish, or null when there is none. */
const defaultLinks = (): Record<ArrType, string | null> => {
  const pick = (t: ArrType) => {
    const list = forType(t).filter(i => i.enabled !== false)
    if (!list.length) return null
    return list.some(i => i.id === chosen[t]) ? chosen[t] : list[0]!.id
  }
  return { radarr: pick('radarr'), sonarr: pick('sonarr') }
}

defineExpose({ defaultLinks, touched: () => touched.value,
  hooked: () => ({ types: [...hookedTypes], url: simposterUrl.value.trim() }) })
</script>

<template>
  <div class="ob-form">
    <div class="ob-key-row">
      <label class="ob-label">Simposter address, as Radarr and Sonarr see it</label>
      <input v-model="simposterUrl" class="ob-input ob-input-mono" placeholder="http://simposter:8003" />
      <p class="ob-hint-text">
        Used for the webhook. In Docker, Radarr usually reaches Simposter by its container name,
        e.g. <code>http://simposter:8003</code>, not the address in your browser.
      </p>
    </div>

    <div v-for="t in TYPES" :key="t" class="ob-server-form">
      <div class="ob-server-heading">{{ label(t) }} <span class="ob-optional">optional</span></div>

      <div v-for="inst in forType(t)" :key="inst.id" class="ob-key-row">
        <div class="ob-lib-row selected" style="cursor: default;">
          <span class="ob-row-body">
            <span class="ob-row-title">{{ inst.name || label(t) }}</span>
            <span class="ob-row-desc" style="display: block;">{{ inst.url }}</span>
          </span>
          <button class="ob-small-btn" :disabled="testing[inst.id]" @click="testExisting(inst)">
            <span v-if="testing[inst.id]" class="ob-spinner" /> Test
          </button>
          <button v-if="!hookExists[inst.id]" class="ob-small-btn" :disabled="!canHook || !libsFor(inst).length || hookBusy[inst.id] || saving[inst.id]" @click="setUpWebhook(inst)">
            <span v-if="hookBusy[inst.id] || saving[inst.id]" class="ob-spinner" /> Set up {{ libsFor(inst).length === 1 ? 'webhook' : 'webhooks' }}
          </button>
        </div>
        <p class="ob-hint-text">
          <template v-if="libsFor(inst).length">One webhook for each {{ t === 'radarr' ? 'movie' : 'TV' }} library it serves: {{ libsFor(inst).map(g => g.name).join(', ') }}.</template>
          <template v-else>No {{ t === 'radarr' ? 'movie' : 'TV' }} library uses {{ inst.name || label(t) }}, so it gets no webhook.</template>
        </p>
        <div v-if="testResults[inst.id]" class="ob-key-status" :class="testResults[inst.id]!.ok ? 'ok' : 'error'">
          {{ testResults[inst.id]!.ok ? '✓' : '✗' }} {{ testResults[inst.id]!.message }}
        </div>
        <div v-if="hookResults[inst.id]" class="ob-key-status" :class="hookResults[inst.id]!.ok ? 'ok' : 'error'">
          {{ hookResults[inst.id]!.ok ? '✓' : '✗' }} {{ hookResults[inst.id]!.message }}
        </div>
        <div v-if="older[inst.id]?.length" class="ob-older-hooks">
          <span>{{ inst.name || label(t) }} also has {{ older[inst.id]!.length === 1 ? 'an older Simposter webhook' : `${older[inst.id]!.length} older Simposter webhooks` }}
            that isn't for one of its libraries: {{ older[inst.id]!.map(h => `"${h.name}"`).join(', ') }}.
            With a webhook for each library, {{ older[inst.id]!.length === 1 ? "it isn't" : "they aren't" }} needed; kept, {{ older[inst.id]!.length === 1 ? 'it' : 'they' }} can still make a title's poster with an older preset.</span>
          <div class="ob-older-btns">
            <button class="ob-small-btn" :disabled="hookBusy[inst.id]" @click="removeOlder(inst)">Remove {{ older[inst.id]!.length === 1 ? 'it' : 'them' }}</button>
            <button class="ob-small-btn" :disabled="hookBusy[inst.id]" @click="older[inst.id] = []">Keep</button>
          </div>
        </div>
        <label class="ob-lib-row" :class="{ selected: !!inst.tagTitles }" @click.prevent="setTagTitles(inst, !inst.tagTitles)">
          <span class="ob-checkbox" :class="{ checked: !!inst.tagTitles }"><svg v-if="!!inst.tagTitles" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
          <span class="ob-row-body">
            <span class="ob-row-title">Tag the titles Simposter manages</span>
            <span class="ob-row-desc" style="display: block;">Adds {{ OUR_TAGS[t] }} in {{ inst.name || label(t) }}, and takes them off when Simposter stops. Your other tags are never changed.</span>
          </span>
        </label>
      </div>

      <div v-if="forType(t).length > 1" class="ob-key-row">
        <label class="ob-label">Use for all {{ t === 'radarr' ? 'movie' : 'TV' }} libraries</label>
        <select v-model="chosen[t]" class="ob-input" @change="touched = true">
          <option v-for="inst in forType(t)" :key="inst.id" :value="inst.id">{{ inst.name || inst.url }}</option>
        </select>
        <p class="ob-hint-text">You can pick a different one per library group on the next step. Webhooks are added here for the libraries listed under each one.</p>
      </div>

      <template v-if="drafts[t].open">
        <input v-model="drafts[t].name" class="ob-input" placeholder="Name (optional)" />
        <input v-model="drafts[t].url" class="ob-input ob-input-mono" :placeholder="t === 'radarr' ? 'http://radarr:7878' : 'http://sonarr:8989'" />
        <div class="ob-key-input-row">
          <input v-model="drafts[t].apiKey" class="ob-input" type="password" placeholder="API key (Settings → General)" />
          <button class="ob-btn-test" :disabled="drafts[t].testing || !drafts[t].url.trim() || !drafts[t].apiKey" @click="testAndAdd(t)">
            <span v-if="drafts[t].testing" class="ob-spinner" /> Test & add
          </button>
        </div>
        <div v-if="drafts[t].result && !drafts[t].result!.ok" class="ob-key-status error">✗ {{ drafts[t].result!.message }}</div>
      </template>
      <button v-else class="ob-small-btn" style="align-self: flex-start;" @click="drafts[t].open = true">+ Add {{ label(t) }}</button>
    </div>

    <p class="ob-hint-text">
      Simposter reads tags from Radarr and Sonarr (for poster mode rules), and each library's webhook tells
      Simposter when a movie or episode is imported so its poster is made right away.
    </p>
    <p v-if="!presetId && !presetFree" class="ob-hint-text">Each library's webhook uses the design preset you give that library on the next step.</p>
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
.ob-input-mono { font-family: var(--font-mono); }
.ob-older-hooks { display: flex; flex-direction: column; gap: 6px; padding: 8px 10px; border: 1px solid color-mix(in srgb, var(--accent) 40%, transparent); border-radius: 6px; font-size: var(--fs-small); }
.ob-older-btns { display: flex; gap: 8px; }
select.ob-input { appearance: auto; }
</style>
