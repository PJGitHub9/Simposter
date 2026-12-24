<script setup lang="ts">
// Setup wizard step: connect Radarr/Sonarr. v1.9.156: each one lists the
// libraries of its kind as checkboxes, as on its card in Settings → Media
// Servers; ticking one that's on another moves it (each library uses one),
// unticking leaves it with none. The Group settings step after this one shows
// the link and writes it, and the webhooks are added after that, one per
// library, so this step has no webhook buttons or "use for all" choice.
// A connection is saved as soon as it tests fine (like Settings → Media
// Servers), so the webhook calls after the next step can use the stored key.
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useSettingsStore, type ArrInstance } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { mediaServerId } from '@/services/mediaServerId'
import { arrHost, arrLibraryRows, arrLinkAfterTick, checkArrWebhook, existingWebhookText, libraryArrId, wrongAppWebhookText } from '@/services/arrWebhook'
import { normalizeAddress } from '@/services/arrSync'

type ArrType = 'radarr' | 'sonarr'
type Result = { ok: boolean; message: string }

// presetFree (v1.9.99): no preset needed; each library's webhook draws its
// titles with that library's design preset.
// hooksDefault (v1.9.157): the webhook box starts ticked unless false (the
// Simposter v2 tour leaves it off for installs that already had Radarr/Sonarr,
// so stepping through changes nothing).
// duringSetup (v1.9.165): a new install's wizard; says a download that lands
// before Finish may already get a poster.
const props = withDefaults(defineProps<{ presetId: string; presetFree?: boolean; hooksDefault?: boolean; duringSetup?: boolean }>(), { presetFree: false, hooksDefault: true, duringSetup: false })

const settings = useSettingsStore()
const apiBase = getApiBase()
const TYPES: ArrType[] = ['radarr', 'sonarr']
const label = (t: ArrType) => (t === 'radarr' ? 'Radarr' : 'Sonarr')
const forType = (t: ArrType) => settings.arrInstances.value.filter(i => i.type === t)

const simposterUrl = ref(window.location.origin)
// Edited by the person: then every webhook uses it. Until then it shows the
// address the existing webhooks use, which they keep (v1.9.146).
const urlEdited = ref(false)
// Add a webhook for each library after the next step (on by default).
const addHooks = ref(props.hooksDefault)
const drafts = reactive<Record<ArrType, { name: string; url: string; apiKey: string; open: boolean; testing: boolean; result: Result | null }>>({
  radarr: { name: '', url: '', apiKey: '', open: false, testing: false, result: null },
  sonarr: { name: '', url: '', apiKey: '', open: false, testing: false, result: null },
})
const testResults = reactive<Record<string, Result>>({})
const testing = reactive<Record<string, boolean>>({})
// A webhook pointing at the wrong app, shown under that one.
const problems = reactive<Record<string, string>>({})
// Older Simposter webhooks (one preset, or every library): removed after the
// new per-library ones are in, when ticked.
const older = reactive<Record<string, { id: number; name: string }[]>>({})
const dropOlder = reactive<Record<string, boolean>>({})
const anyOlder = computed(() => settings.arrInstances.value.some(i => i.enabled !== false && (older[i.id]?.length || 0) > 0))
const checkHook = async (inst: ArrInstance) => {
  const r = await checkArrWebhook(inst.id)
  if (r?.status === 'wrong_app') problems[inst.id] = wrongAppWebhookText(r, label(inst.type as ArrType))
  // "On Import" switched off in Radarr/Sonarr: its webhooks never fire.
  else if (r && r.status !== 'error' && r.name && !r.on_import) problems[inst.id] = existingWebhookText(r, label(inst.type as ArrType))
  else delete problems[inst.id]
  older[inst.id] = r?.older || []
  try {
    const d = await (await fetch(`${apiBase}/api/arr/${encodeURIComponent(inst.id)}/webhooks`)).json()
    const hooks = (d.webhooks || []) as { address?: string; template_id?: string; preset_id?: string; group_id?: string; group?: string; library_id?: string }[]
    hookAddr[inst.id] = hooks.find(w => w.address)?.address || ''
    const old = hooks.find(w => w.preset_id && !w.group_id && !w.group && !w.library_id)
    if (old) oldPresets[inst.id] = { templateId: old.template_id || 'uniformlogo', presetId: old.preset_id! }
    else delete oldPresets[inst.id]
  } catch { hookAddr[inst.id] = '' }
}
// The address each one's Simposter webhooks use. The field shows the first
// one's in list order (not whichever answered last), v1.9.148.
const hookAddr = reactive<Record<string, string>>({})
// The preset in each one's older all-libraries webhook (v1.9.165): libraries
// with no design preset take it over, shown on the next step.
const oldPresets = reactive<Record<string, { templateId: string; presetId: string }>>({})
const shownAddr = computed(() => settings.arrInstances.value.map(i => hookAddr[i.id]).find(Boolean) || '')
const mixedAddr = computed(() => new Set(Object.values(hookAddr).filter(Boolean).map(a => a.replace(/\/+$/, ''))).size > 1)
watch(shownAddr, a => { if (a && !urlEdited.value) simposterUrl.value = a })
// An edited address that isn't one (http:// is added when it's missing).
const urlProblem = computed(() => urlEdited.value && simposterUrl.value.trim() && !normalizeAddress(simposterUrl.value)
  ? "That isn't an address yet. Type it like http://192.168.1.5:8003." : '')
onMounted(() => { for (const i of settings.arrInstances.value) void checkHook(i) })
// v1.9.155: the box ticked with no address to give Radarr/Sonarr (nothing
// typed and no webhook to copy one from) added nothing without a word. Next
// now stops here with this message until there's an address or the box is off.
const triedNext = ref(false)
const addressMissing = computed(() => addHooks.value
  && settings.arrInstances.value.some(i => i.enabled !== false)
  && !normalizeAddress(simposterUrl.value)
  && (!!simposterUrl.value.trim() || !Object.values(hookAddr).some(Boolean)))
const missingText = computed(() => triedNext.value && addressMissing.value && !urlProblem.value
  ? 'Type the Simposter address so Radarr and Sonarr can reach it, or untick the box to skip webhooks.' : '')
// Set when an instance is added here.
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
  try { await settings.save() } catch { /* the page-wide save at Finish sends it too */ }
  void checkHook(entry)
  testResults[id] = d.result
  touched.value = true
  Object.assign(d, { name: '', url: '', apiKey: '', open: false, result: null })
}

// Simposter's own tags in Radarr/Sonarr (v1.9.70), saved right away like the connection.
const OUR_TAGS: Record<ArrType, string> = {
  radarr: 'simposter, simposter-overlay',
  sonarr: 'simposter-series, simposter-season, simposter-titlecards, simposter-overlays',
}
const tagsTouched = ref(false)
const setTagTitles = async (inst: ArrInstance, on: boolean) => {
  tagsTouched.value = true
  settings.arrInstances.value = settings.arrInstances.value.map(i => (i.id === inst.id ? { ...i, tagTitles: on } : i))
  try { await settings.save() } catch { /* the save at Finish sends it too */ }
}

// Libraries ticked or unticked here (v1.9.156), by library id: a Radarr/Sonarr
// id, or "none". The rest keep their link (or the first enabled one).
const overrides = reactive<Record<string, string>>({})
const libGroups = computed(() => settings.libraryGroups.value
  .filter(g => g.members.length > 0)
  .map(g => (g.id in overrides ? { ...g, arrInstanceId: overrides[g.id] } : g)))
const rowsFor = (inst: ArrInstance) => arrLibraryRows(inst, libGroups.value, settings.arrInstances.value)
const setLibrary = (inst: ArrInstance, groupId: string, ticked: boolean) => {
  overrides[groupId] = arrLinkAfterTick(inst.id, ticked)
}
const mediaWord = (t: ArrType) => (t === 'radarr' ? 'movie' : 'TV')

/** Each library's link after this step: the Radarr/Sonarr ticked for it, or
 *  "none". A library with nothing of its kind to use is left out. */
const links = (): Record<string, string> => {
  const out: Record<string, string> = {}
  for (const g of libGroups.value) {
    const kind = g.mediaType === 'tv' ? 'sonarr' : 'radarr'
    if (!settings.arrInstances.value.some(i => i.type === kind)) continue
    out[g.id] = g.arrInstanceId === 'none' ? 'none' : (libraryArrId(g, settings.arrInstances.value) || 'none')
  }
  return out
}

defineExpose({
  links,
  touched: () => touched.value,
  /** The older webhooks' presets, by Radarr/Sonarr id. */
  oldPresets: () => ({ ...oldPresets }),
  /** A "Tag the titles" box was changed here (saved right away). */
  tagsChanged: () => tagsTouched.value,
  /** false (and the message shown) while the webhook box is ticked with no usable address. */
  canContinue: () => { triedNext.value = true; return !addressMissing.value },
  // Kinds to add webhooks for after the next step, the address, and the
  // older webhooks to remove once the new ones are in.
  hooked: () => ({
    types: addHooks.value ? TYPES.filter(t => forType(t).some(i => i.enabled !== false)) : [],
    url: normalizeAddress(simposterUrl.value) || simposterUrl.value.trim(),
    urlEdited: urlEdited.value,
    removeOlder: addHooks.value ? Object.fromEntries(Object.entries(older).filter(([id, l]) => dropOlder[id] && l.length)) : {},
  }),
})
</script>

<template>
  <div class="ob-form">
    <div v-for="t in TYPES" :key="t" class="ob-server-form">
      <div class="ob-server-heading">{{ label(t) }} <span class="ob-optional">optional</span></div>

      <div v-for="inst in forType(t)" :key="inst.id" class="arr-card" :class="{ off: inst.enabled === false }">
        <div class="arr-row">
          <span class="arr-name">{{ inst.name || label(t) }}</span>
          <span class="arr-host" :title="inst.url">{{ arrHost(inst.url) }}</span>
          <span v-if="inst.enabled === false" class="arr-off">Switched off</span>
          <button class="ob-small-btn" :disabled="testing[inst.id]" @click="testExisting(inst)">
            <span v-if="testing[inst.id]" class="ob-spinner" /> Test
          </button>
        </div>
        <div v-if="testResults[inst.id]" class="ob-key-status" :class="testResults[inst.id]!.ok ? 'ok' : 'error'">
          {{ testResults[inst.id]!.ok ? '✓' : '✗' }} {{ testResults[inst.id]!.message }}
        </div>
        <div v-if="problems[inst.id]" class="ob-key-status error">✗ {{ problems[inst.id] }}</div>
        <div v-if="rowsFor(inst).length" class="arr-libs">
          <span class="arr-libs-title">Libraries</span>
          <label v-for="row in rowsFor(inst)" :key="row.id" class="arr-opt">
            <input type="checkbox" :checked="row.on" @change="setLibrary(inst, row.id, ($event.target as HTMLInputElement).checked)" />
            {{ row.name }}
            <span v-if="row.other" class="arr-lib-where">on {{ row.other }}</span>
            <span v-else-if="!row.on" class="arr-lib-where">no {{ label(t) }}</span>
          </label>
        </div>
        <div v-else class="ob-hint-text">No {{ mediaWord(t) }} library to tick yet.</div>
        <div class="arr-opts">
          <label class="arr-opt" :title="`Adds ${OUR_TAGS[t]}, and takes them off when Simposter stops. Your other tags are never changed.`">
            <input type="checkbox" :checked="!!inst.tagTitles" @change="setTagTitles(inst, ($event.target as HTMLInputElement).checked)" />
            Tag the titles Simposter manages
          </label>
          <label v-if="addHooks && older[inst.id]?.length && inst.enabled !== false" class="arr-opt" :title="older[inst.id]!.map(h => h.name).join(', ')">
            <input v-model="dropOlder[inst.id]" type="checkbox" />
            Remove its {{ older[inst.id]!.length === 1 ? 'older Simposter webhook' : `${older[inst.id]!.length} older Simposter webhooks` }} once the new ones are in
          </label>
        </div>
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

    <div v-if="settings.arrInstances.value.length" class="ob-server-form">
      <label class="arr-opt arr-opt-main">
        <input v-model="addHooks" type="checkbox" />
        Add a webhook for each library, so new downloads get their artwork right away
      </label>
      <template v-if="addHooks">
        <label class="ob-label">Simposter address, as Radarr and Sonarr see it</label>
        <input v-model="simposterUrl" class="ob-input ob-input-mono" placeholder="http://simposter:8003" @input="urlEdited = true" />
        <div v-if="urlProblem" class="ob-key-status error">✗ {{ urlProblem }}</div>
        <div v-else-if="missingText" class="ob-key-status error">✗ {{ missingText }}</div>
        <p v-if="anyOlder" class="ob-hint-text">An older webhook made for one preset still works and keeps its preset. Tick "Remove its older Simposter webhook" to switch that Radarr/Sonarr to one webhook per library, each drawn with its library's design preset. A library with no design preset keeps the older webhook's.</p>
        <p v-if="urlEdited && !urlProblem && Object.values(hookAddr).some(Boolean)" class="ob-hint-text">Your existing Simposter webhooks will be changed to this address too.</p>
        <p v-else-if="!urlEdited && mixedAddr" class="ob-hint-text">Your Radarr/Sonarr webhooks use different addresses. Each keeps its own unless you change this one, which then applies to all.</p>
        <p class="ob-hint-text">In Docker this is usually the container name, like <code>http://simposter:8003</code>. Each ticked library gets its own webhook.</p>
        <p v-if="duringSetup" class="ob-hint-text">The webhooks work as soon as they're added. A movie or episode that Radarr or Sonarr downloads before you press Finish may already get a poster.</p>
      </template>
    </div>
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
.ob-input-mono { font-family: var(--font-mono); }
.arr-card { display: flex; flex-direction: column; gap: 6px; padding: 10px 12px; border: 1px solid var(--border); border-radius: 8px; }
.arr-card.off { opacity: 0.65; }
.arr-row { display: flex; align-items: center; gap: 10px; min-width: 0; }
.arr-name { font-weight: 600; }
.arr-host { font-family: var(--font-mono); font-size: var(--fs-small); padding: 1px 6px; border-radius: 4px; background: color-mix(in srgb, var(--accent) 12%, transparent); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.arr-off { font-size: var(--fs-small); opacity: 0.8; }
.arr-row .ob-small-btn { margin-left: auto; }
.arr-opts { display: flex; flex-wrap: wrap; gap: 4px 16px; }
.arr-opt { display: inline-flex; align-items: center; gap: 6px; font-size: var(--fs-small); cursor: pointer; }
.arr-opt-main { font-size: inherit; font-weight: 500; }
.arr-libs { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; }
.arr-libs-title { font-size: var(--fs-small); font-weight: 600; }
.arr-lib-where { font-size: var(--fs-small); opacity: 0.7; }
</style>
