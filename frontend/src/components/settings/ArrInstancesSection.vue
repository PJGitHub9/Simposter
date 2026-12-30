<script setup lang="ts">
// Radarr or Sonarr connections (Settings → Connections). Simposter reads
// tags from them, for poster mode rules on a library group, and (when ticked,
// v1.9.70) adds its own tags to the titles it manages. Bound
// straight to the settings store like the media server list; the page-wide
// Save sends it.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSettingsStore, type ArrInstance } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { mediaServerId } from '@/services/mediaServerId'
import { keyNeedsReentry } from '@/services/serverOrigin'
import ArrWebhooks from './ArrWebhooks.vue'
import { arrLibraryRows, arrLinkAfterTick, checkArrWebhook, libraryArrId, wrongAppWebhookText, type ArrWebhookStatus } from '@/services/arrWebhook'
import { confirmDialog } from '@/composables/useConfirm'

const props = defineProps<{
  type: 'radarr' | 'sonarr'
  changed?: boolean
  // v1.9.85: the page's add bar opens the add form; closing it tells the page.
  adding?: boolean
}>()
const emit = defineEmits<{ 'add-closed': [] }>()

const settings = useSettingsStore()
const apiBase = getApiBase()

const label = computed(() => (props.type === 'radarr' ? 'Radarr' : 'Sonarr'))
const instances = computed(() => settings.arrInstances.value.filter(i => i.type === props.type))

type TestResult = { ok: boolean; message: string }
const testResults = reactive<Record<string, TestResult>>({})
const testing = reactive<Record<string, boolean>>({})

const addOpen = ref(!!props.adding)
watch(() => props.adding, v => { if (v) addOpen.value = true })

// A saved connection starts folded to one line (v1.9.85); a new one starts open.
const cardOpen = reactive<Record<string, boolean>>({})
const isSaved = (id: string) => `arr:${id}` in settings.savedServerUrls.value
const cardIsOpen = (id: string) => cardOpen[id] ?? !isSaved(id)
const toggleCard = (id: string) => { cardOpen[id] = !cardIsOpen(id); if (!cardOpen[id]) hooksOpen[id] = false }
function hostOf(url: string | undefined): string {
  try { return url ? new URL(url).host : '' } catch { return url || '' }
}
const draft = reactive({ name: '', url: '', apiKey: '' })
const draftTesting = ref(false)
const draftResult = ref<TestResult | null>(null)

// Simposter's own tags (v1.9.70).
const OUR_TAGS: Record<'radarr' | 'sonarr', string[]> = {
  radarr: ['simposter', 'simposter-overlay'],
  sonarr: ['simposter-series', 'simposter-season', 'simposter-titlecards', 'simposter-overlays'],
}
const tagBusy = reactive<Record<string, boolean>>({})
const tagResults = reactive<Record<string, TestResult>>({})

function tagSummary(res: { added?: Record<string, number>; removed?: Record<string, number>; titles?: number }): string {
  const parts = [
    ...Object.entries(res.added || {}).map(([t, n]) => `added ${t} to ${n}`),
    ...Object.entries(res.removed || {}).map(([t, n]) => `took ${t} off ${n}`),
  ]
  return `${parts.length ? parts.join(', ') : 'Nothing to change'}. ${res.titles ?? 0} title${res.titles === 1 ? '' : 's'} carry Simposter's tags.`
}

async function syncTags(inst: ArrInstance, remove = false) {
  if (remove && !(await confirmDialog({
    title: `Take Simposter's tags off every title in ${inst.name || label.value}?`,
    message: `Tags removed: ${OUR_TAGS[props.type].join(', ')}. Other tags stay.`,
    confirmLabel: 'Remove tags',
    danger: true,
  }))) return
  tagBusy[inst.id] = true
  delete tagResults[inst.id]
  try {
    const res = await fetch(`${apiBase}/api/arr/${encodeURIComponent(inst.id)}/tags/sync${remove ? '?remove=true' : ''}`, { method: 'POST' })
    const data = await res.json().catch(() => ({}))
    tagResults[inst.id] = res.ok
      ? { ok: true, message: remove ? `Removed. ${tagSummary(data)}` : tagSummary(data) }
      : { ok: false, message: data.detail || `Failed (${res.status})` }
  } catch (e) {
    tagResults[inst.id] = { ok: false, message: e instanceof Error ? e.message : 'Failed' }
  } finally {
    tagBusy[inst.id] = false
  }
}

function patch(id: string, change: Partial<ArrInstance>) {
  settings.arrInstances.value = settings.arrInstances.value.map(i => (i.id === id ? { ...i, ...change } : i))
}

async function runTest(url: string, apiKey: string, instanceId?: string): Promise<TestResult> {
  try {
    const res = await fetch(`${apiBase}/api/arr/test`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: props.type, url, apiKey, instance_id: instanceId }),
    })
    const data = await res.json()
    if (res.ok && data.ok) return { ok: true, message: `✓ Connected to ${data.app} ${data.version}`.trim() }
    return { ok: false, message: `✗ ${data.error || data.detail || 'Could not connect'}` }
  } catch {
    return { ok: false, message: '✗ Could not connect' }
  }
}

async function testInstance(inst: ArrInstance) {
  testing[inst.id] = true
  testResults[inst.id] = await runTest(inst.url, inst.apiKey || '', inst.id)
  testing[inst.id] = false
}

async function testDraft() {
  draftTesting.value = true
  const result = await runTest(draft.url, draft.apiKey)
  draftResult.value = result
  draftTesting.value = false
  // A connection that tests fine is added straight away: a tested-but-not-added
  // form was easy to leave open, and the page Save silently left it out.
  if (result.ok) {
    const id = mediaServerId(props.type, draft.url.trim())
    addInstance()
    testResults[id] = result
  }
}

function cancelAdd() {
  addOpen.value = false
  emit('add-closed')
  draft.name = ''
  draft.url = ''
  draft.apiKey = ''
  draftResult.value = null
}

function addInstance() {
  const url = draft.url.trim()
  if (!url || !draft.apiKey) return
  const id = mediaServerId(props.type, url)
  const entry: ArrInstance = { id, type: props.type, name: draft.name.trim(), url, apiKey: draft.apiKey, enabled: true }
  const others = settings.arrInstances.value.filter(i => i.id !== id)
  settings.arrInstances.value = [...others, entry]
  cancelAdd()
}

function removeInstance(id: string) {
  settings.arrInstances.value = settings.arrInstances.value.filter(i => i.id !== id)
  // A library linked to it moves to the first enabled one left (saving writes it in, v1.9.145).
  if (settings.libraryGroups.value.some(g => g.arrInstanceId === id)) {
    settings.libraryGroups.value = settings.libraryGroups.value.map(g =>
      g.arrInstanceId === id ? { ...g, arrInstanceId: null } : g,
    )
  }
  delete testResults[id]
}

// v1.9.156: a library's Radarr/Sonarr is ticked here, on the card, not picked
// on the library. Ticking moves a library that's on another one (each library
// uses one); unticking leaves it with none. Staged like the rest of the card:
// Save sends it, and then its webhook follows (SettingsView).
const libraryRows = (inst: ArrInstance) => arrLibraryRows(inst, settings.libraryGroups.value, settings.arrInstances.value)
function setLibrary(inst: ArrInstance, groupId: string, ticked: boolean) {
  const link = arrLinkAfterTick(inst.id, ticked)
  settings.libraryGroups.value = settings.libraryGroups.value.map(g => (g.id === groupId ? { ...g, arrInstanceId: link } : g))
}
const mediaWord = computed(() => (props.type === 'radarr' ? 'movie' : 'TV'))

// Edit on a library's Radarr/Sonarr line (Settings → Library groups) opens this tab
// with ?arr=<id>: open that card and scroll to it (v1.9.156).
const route = useRoute()
const router = useRouter()
async function openFromRoute() {
  const id = String(route.query.arr || '')
  if (!id || !instances.value.some(i => i.id === id)) return
  cardOpen[id] = true
  await nextTick()
  document.getElementById(`arr-card-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  const query = { ...route.query }
  delete query.arr
  void router.replace({ query })
}
onMounted(openFromRoute)
watch(() => route.query.arr, openFromRoute)

// Each saved card says whether its webhooks are there (read only): without
// them it looks finished, but new downloads wait for the next library scan.
const hookStatus = reactive<Record<string, ArrWebhookStatus | null>>({})
const hooksOpen = reactive<Record<string, boolean>>({})
async function loadHooks() {
  await Promise.all(instances.value.filter(i => isSaved(i.id) && i.enabled !== false).map(async i => {
    hookStatus[i.id] = await checkArrWebhook(i.id)
  }))
}
onMounted(() => { void loadHooks(); window.addEventListener('simposter-arr-webhooks-synced', loadHooks) })
onBeforeUnmount(() => window.removeEventListener('simposter-arr-webhooks-synced', loadHooks))
watch(() => instances.value.map(i => `${i.id}${isSaved(i.id)}${i.enabled}`).join() + props.changed, () => { if (!props.changed) void loadHooks() })
function hookLine(inst: ArrInstance): { ok: boolean; text: string; button?: string } | null {
  if (!isSaved(inst.id)) return { ok: false, text: 'Save, then add its webhooks so new downloads get a poster right away.' }
  const s = hookStatus[inst.id]
  if (!s || inst.enabled === false) return null
  const app = inst.name || label.value
  if (s.status === 'error') return { ok: false, text: `Couldn't read its webhooks${s.error ? `: ${s.error}` : ''}` }
  if (s.status === 'wrong_app') return { ok: false, text: wrongAppWebhookText(s, label.value), button: 'See webhooks' }
  const libs = s.libraries || []
  const none = libs.filter(l => !l.has_hook)
  if (!libs.length) return null
  if (none.length) {
    return { ok: false, button: `Add ${none.length === 1 ? 'webhook' : `${none.length} webhooks`}`,
      text: `Not finished: ${none.length === libs.length ? 'no webhooks yet' : `no webhook for ${none.map(l => l.name).join(', ')}`}. New downloads wait for the next library scan.` }
  }
  return s.on_import ? { ok: true, text: 'Webhooks ready: new downloads get a poster right away.' }
    : { ok: false, text: `"On Import" is off for its webhook in ${app}, so new downloads don't reach Simposter.`, button: 'See webhooks' }
}
async function openHooks(id: string) {
  cardOpen[id] = true
  hooksOpen[id] = true
  await nextTick()
  document.querySelector(`#arr-card-${CSS.escape(id)} .arr-hook-fold`)?.scrollIntoView({ block: 'center' })
}

function linkedGroups(id: string): string {
  return settings.libraryGroups.value.filter(g => g.members.length && libraryArrId(g, settings.arrInstances.value) === id).map(g => g.name).join(', ')
}
</script>

<template>
  <div :class="['section', { 'section-unsaved': changed }]">
    <h3>{{ label }}</h3>

    <div v-if="instances.length" class="server-list">
      <div v-for="inst in instances" :id="`arr-card-${inst.id}`" :key="inst.id" class="server-card">
        <div class="server-card-summary">
          <span class="server-type-badge" :class="type">{{ label }}</span>
          <span class="server-summary-name">{{ inst.name || label }}</span>
          <span class="server-summary-host">{{ hostOf(inst.url) }}{{ linkedGroups(inst.id) ? ` · for ${linkedGroups(inst.id)}` : '' }}</span>
          <span v-if="inst.enabled === false" class="server-off-chip">Off</span>
          <button type="button" class="card-edit-toggle" @click="toggleCard(inst.id)">{{ cardIsOpen(inst.id) ? 'Done' : 'Edit' }}</button>
        </div>
        <div v-if="hookLine(inst) && !hooksOpen[inst.id]" class="arr-hook-state" :class="{ ok: hookLine(inst)!.ok }">
          <span>{{ hookLine(inst)!.text }}</span>
          <button v-if="hookLine(inst)!.button" type="button" class="card-edit-toggle" @click="openHooks(inst.id)">{{ hookLine(inst)!.button }}</button>
        </div>
        <template v-if="cardIsOpen(inst.id)">
        <div class="server-card-row">
          <input
            :value="inst.name"
            :placeholder="`Name (e.g. ${label} 4K)`"
            class="server-name-input"
            @input="patch(inst.id, { name: ($event.target as HTMLInputElement).value })"
          />
          <label class="enabled-toggle">
            <input type="checkbox" :checked="inst.enabled !== false" @change="patch(inst.id, { enabled: ($event.target as HTMLInputElement).checked })" />
            Enabled
          </label>
        </div>
        <div class="server-card-row">
          <input
            :value="inst.url"
            placeholder="Address (e.g. http://192.168.1.10:7878)"
            class="server-url-input"
            @input="patch(inst.id, { url: ($event.target as HTMLInputElement).value })"
          />
          <input
            :value="inst.apiKey"
            type="password"
            placeholder="API Key"
            class="server-credential-input"
            @input="patch(inst.id, { apiKey: ($event.target as HTMLInputElement).value })"
          />
        </div>
        <p v-if="keyNeedsReentry(inst.url, inst.apiKey, settings.savedServerUrls.value[`arr:${inst.id}`])" class="reentry-hint">
          The address changed, so enter the API key again. A saved key is only ever sent to the address it was saved with.
        </p>
        <div class="server-card-row">
          <button class="secondary" :disabled="testing[inst.id] || !inst.url" @click="testInstance(inst)">
            {{ testing[inst.id] ? 'Testing…' : 'Test Connection' }}
          </button>
          <span v-if="testResults[inst.id]" class="test-result-inline" :class="{ ok: testResults[inst.id]?.ok }">{{ testResults[inst.id]?.message }}</span>
        </div>
        <div class="arr-libs">
          <strong class="arr-libs-title">Libraries</strong>
          <span class="scan-hint">Tick the {{ mediaWord }} libraries this {{ label }} serves. Each library uses one {{ label }}, so ticking one that's on another {{ label }} moves it here. Rules on a library can use its {{ label }}'s tags.</span>
          <label v-for="row in libraryRows(inst)" :key="row.id" class="arr-lib">
            <input type="checkbox" :checked="row.on" @change="setLibrary(inst, row.id, ($event.target as HTMLInputElement).checked)" />
            <span class="arr-lib-name">{{ row.name }}</span>
            <span v-if="row.other" class="arr-lib-where">on {{ row.other }}</span>
            <span v-else-if="!row.on" class="arr-lib-where">no {{ label }}</span>
          </label>
          <p v-if="!libraryRows(inst).length" class="scan-hint">No {{ mediaWord }} library yet. Add one in Settings → Library groups.</p>
        </div>
        <label class="enabled-toggle tag-toggle">
          <input type="checkbox" :checked="!!inst.tagTitles" @change="patch(inst.id, { tagTitles: ($event.target as HTMLInputElement).checked })" />
          Tag the titles Simposter manages
        </label>
        <p class="scan-hint">
          Tags titles in {{ inst.name || label }} with {{ OUR_TAGS[type].join(', ') }} when Simposter manages that piece, after each library scan. Your other tags stay as they are.
        </p>
        <div v-if="inst.tagTitles" class="server-card-row settings-sub">
          <button class="secondary" :disabled="tagBusy[inst.id] || changed" :title="changed ? 'Save Changes first' : ''" @click="syncTags(inst)">
            {{ tagBusy[inst.id] ? 'Working…' : 'Sync tags now' }}
          </button>
          <button class="secondary" :disabled="tagBusy[inst.id] || changed" :title="changed ? 'Save Changes first' : ''" @click="syncTags(inst, true)">
            Remove Simposter's tags
          </button>
          <span v-if="tagResults[inst.id]" class="test-result-inline" :class="{ ok: tagResults[inst.id]?.ok }">{{ tagResults[inst.id]?.message }}</span>
        </div>
        <details class="fold arr-hook-fold" :open="!!hooksOpen[inst.id]" @toggle="hooksOpen[inst.id] = ($event.target as HTMLDetailsElement).open">
          <summary><span class="fold-name">Webhooks</span><span class="fold-what">One for each library group. Also set up on the group's page.</span></summary>
          <div class="fold-body">
        <ArrWebhooks :inst="inst" :type="type" :unsaved="!!changed" :saved="`arr:${inst.id}` in settings.savedServerUrls.value" @changed="loadHooks" />
          </div>
        </details>
        <div class="server-card-footer">
          <button class="remove-btn-text" @click="removeInstance(inst.id)">Remove {{ label }}</button>
        </div>
        </template>
      </div>
    </div>

    <div v-if="addOpen" class="add-server-form">
      <div class="add-server-header">
        <strong class="add-server-title">Add {{ label }}</strong>
        <button type="button" class="icon-btn" title="Cancel" @click="cancelAdd">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      </div>
      <div class="add-server-row">
        <input v-model="draft.name" :placeholder="`Name (e.g. ${label} 4K)`" class="server-name-input" />
        <input v-model="draft.url" :placeholder="`Address (e.g. http://192.168.1.10:${type === 'radarr' ? 7878 : 8989})`" class="server-url-input" />
        <input v-model="draft.apiKey" type="password" placeholder="API Key" class="server-credential-input" />
      </div>
      <div class="add-server-row">
        <button class="secondary" :disabled="draftTesting || !draft.url || !draft.apiKey" @click="testDraft">
          {{ draftTesting ? 'Testing…' : 'Test Connection' }}
        </button>
        <span v-if="draftResult" class="test-result-inline" :class="{ ok: draftResult.ok }">{{ draftResult.message }}</span>
        <button class="primary" :disabled="!draft.url || !draft.apiKey" @click="addInstance">Add {{ label }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tag-toggle {
  margin-top: 8px;
}
/* v1.9.156: the libraries this one serves, ticked on the card */
.arr-libs { display: flex; flex-direction: column; gap: 4px; margin: 10px 0 4px; padding-top: 10px; border-top: 1px solid rgba(255, 255, 255, 0.06); }
.arr-libs-title { font-size: var(--fs-small); color: var(--text-primary); }
.arr-libs .scan-hint { margin: 0 0 4px; }
.arr-lib { display: flex; align-items: center; gap: 8px; font-size: var(--fs-small); color: var(--text-primary); cursor: pointer; }
.arr-lib-where { font-size: var(--fs-meta); color: var(--text-secondary); }
/* v1.9.85: a server folds to one line */
.server-card-summary { display: flex; align-items: center; gap: 10px; min-height: 30px; }
.server-card-summary + * { margin-top: 12px; }
.server-summary-name { font-weight: 600; font-size: var(--fs-small); color: var(--text-primary); white-space: nowrap; }
.server-summary-host { flex: 1; min-width: 0; font-size: var(--fs-meta); color: var(--text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.arr-hook-state { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: var(--fs-small); color: var(--warning, #e0b040); }
.arr-hook-state.ok { color: var(--text-secondary); }
.arr-hook-state span { flex: 1 1 220px; }
.server-off-chip { font-size: var(--fs-caption); font-weight: 600; padding: 2px 7px; border-radius: 6px; background: rgba(255, 255, 255, 0.06); color: var(--text-secondary); }
.card-edit-toggle { margin-left: auto; padding: 4px 12px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-meta); cursor: pointer; }
.card-edit-toggle:hover { border-color: var(--accent); }
.section {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 0;
  transition: border-color 0.2s, background 0.2s;
}

.section-unsaved {
  border-color: rgba(255, 193, 7, 0.5);
  background: rgba(255, 193, 7, 0.05);
}

.section h3 {
  margin-top: 0;
  margin-bottom: 8px;
  color: var(--text-secondary);
  font-size: var(--fs-title);
}

.section-hint {
  margin: 0 0 16px 0;
}

.server-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 20px;
}
.server-list:last-child { margin-bottom: 0; }

.server-card {
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 8px;
  padding: 14px;
  background: rgba(255, 255, 255, 0.02);
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.server-card:hover {
  background: rgba(255, 255, 255, 0.04);
  border-color: rgba(61, 214, 183, 0.3);
}

.server-card-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 8px;
}

.server-type-badge {
  font-size: var(--fs-caption);
  font-weight: 700;
  padding: 3px 8px;
  border-radius: 6px;
}

.server-type-badge.radarr { background: rgba(255, 194, 48, 0.15); color: #ffc230; }
.server-type-badge.sonarr { background: rgba(53, 197, 244, 0.15); color: #35c5f4; }

.server-name-input,
.server-url-input,
.server-credential-input {
  flex: 1;
  min-width: 140px;
  width: auto;
  padding: 8px 10px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-small);
}

.enabled-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  font-size: var(--fs-small);
  color: var(--text-secondary);
}

.test-result-inline {
  font-size: var(--fs-small);
  color: var(--text-secondary);
}

.test-result-inline.ok {
  color: #3dd6b7;
}

.reentry-hint {
  margin: 4px 0 0;
  font-size: var(--fs-meta);
  color: #f5a524;
}

.scan-hint {
  color: var(--text-secondary);
  font-size: var(--fs-meta);
  margin: 4px 0 0 0;
}

.empty-state {
  color: var(--text-muted);
  font-size: var(--fs-small);
  margin: 0;
}

.server-card-footer {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.remove-btn-text {
  background: none;
  border: none;
  padding: 2px 4px;
  font-size: var(--fs-meta);
  font-weight: 600;
  color: #f05d7b;
  cursor: pointer;
}

.remove-btn-text:hover {
  text-decoration: underline;
}

.add-server-toggle {
  width: 100%;
}

.add-server-form {
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 8px;
  padding: 14px;
  background: rgba(255, 255, 255, 0.015);
}

.add-server-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.add-server-title {
  color: var(--text-primary);
  font-size: var(--fs-body);
}

.icon-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 4px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
}

.icon-btn:hover {
  color: #f05d7b;
  background: rgba(255, 255, 255, 0.06);
}

.add-server-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 10px;
}

.add-server-row:last-child {
  margin-bottom: 0;
}

button.secondary,
button.primary {
  padding: 10px 20px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.06);
  color: var(--text-primary);
  font-size: var(--fs-body);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  white-space: nowrap;
}

button.secondary:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.08);
  border-color: var(--accent);
}

button.primary {
  background: var(--accent);
  border-color: var(--accent);
  color: white;
}

button.primary:hover:not(:disabled) {
  opacity: 0.9;
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

button.secondary-small {
  padding: 6px 12px;
  font-size: var(--fs-meta);
  background: rgba(255, 255, 255, 0.05);
  color: var(--text-primary);
  border: 1px solid var(--border);
  border-radius: 6px;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  white-space: nowrap;
}

button.secondary-small:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.1);
  border-color: var(--accent);
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .server-type-badge.radarr { color: color-mix(in srgb, #ffc230 55%, black); }
:root[data-theme='light'] .server-type-badge.sonarr { color: color-mix(in srgb, #35c5f4 55%, black); }
:root[data-theme='light'] .test-result-inline.ok { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .reentry-hint { color: color-mix(in srgb, #f5a524 55%, black); }
:root[data-theme='light'] .remove-btn-text { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] .icon-btn:hover { color: color-mix(in srgb, #f05d7b 55%, black); }
</style>
