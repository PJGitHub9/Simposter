<script setup lang="ts">
import SettingsCard from '@/components/settings/SettingsCard.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { computed, ref } from 'vue'
import { launchOnboarding, launchV2Tour } from '@/composables/useOnboardingLauncher'
import OtherPagesSettings from '@/components/settings/OtherPagesSettings.vue'
import SubjectCutoutSettings from '@/components/settings/SubjectCutoutSettings.vue'
import { useSettingsStore } from '@/stores/settings'
import { confirmDialog } from '@/composables/useConfirm'

interface APISource {
  id: string
  name: string
}

const props = defineProps<{
  apiOrder: string[]
  unsavedChanges: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
  // Which Settings section this instance is in.
  part: 'sources' | 'output' | 'general'
}>()

// The wizard and the tour save settings themselves and this page then reloads
// them, so unsaved edits on this page would be lost without a word.
const confirmLeaveUnsaved = async () =>
  !props.unsavedChanges || await confirmDialog({
    title: 'Discard unsaved changes?',
    message: 'You have unsaved changes on this page. They will be lost.',
    confirmLabel: 'Continue',
    danger: true,
  })
const openWizard = async () => { if (await confirmLeaveUnsaved()) launchOnboarding() }
const openV2Tour = async () => { if (await confirmLeaveUnsaved()) launchV2Tour() }

const emit = defineEmits<{
  'update:apiOrder': [value: string[]]
  'save': []
}>()

const localApiOrder = computed({
  get: () => props.apiOrder,
  set: (val) => emit('update:apiOrder', val)
})

const apiOrderLocked = ref(true)
const draggedApi = ref<string | null>(null)

const availableAPIs: APISource[] = [
  { id: 'tmdb', name: 'TMDb' },
  { id: 'tvdb', name: 'TVDB' },
  { id: 'fanart', name: 'Fanart.tv' },
  { id: 'mediux', name: 'MediUX' }
]

const settingsStore = useSettingsStore()
// MediUX is skipped until it's switched on (Settings → Sources).
const mediuxNeedsKey = computed(() => !settingsStore.mediux.value.enabled)

const startDrag = (api: string) => {
  draggedApi.value = api
}

const onDrop = (targetApi: string) => {
  if (!draggedApi.value || draggedApi.value === targetApi || apiOrderLocked.value) return

  const draggedIndex = localApiOrder.value.indexOf(draggedApi.value)
  const targetIndex = localApiOrder.value.indexOf(targetApi)

  if (draggedIndex > -1 && targetIndex > -1) {
    const newOrder = [...localApiOrder.value]
    const temp = newOrder[draggedIndex]
    newOrder[draggedIndex] = newOrder[targetIndex]!
    newOrder[targetIndex] = temp!
    localApiOrder.value = newOrder
  }

  draggedApi.value = null
}

const moveApiUp = (api: string) => {
  if (apiOrderLocked.value) return
  const index = localApiOrder.value.indexOf(api)
  if (index > 0) {
    const newOrder = [...localApiOrder.value]
    const temp = newOrder[index]
    newOrder[index] = newOrder[index - 1]!
    newOrder[index - 1] = temp!
    localApiOrder.value = newOrder
  }
}

const moveApiDown = (api: string) => {
  if (apiOrderLocked.value) return
  const index = localApiOrder.value.indexOf(api)
  if (index < localApiOrder.value.length - 1) {
    const newOrder = [...localApiOrder.value]
    const temp = newOrder[index]
    newOrder[index] = newOrder[index + 1]!
    newOrder[index + 1] = temp!
    localApiOrder.value = newOrder
  }
}
</script>

<template>
  <div class="tab-content">
    <SettingsCard v-if="part === 'sources'" title="API source priority" :unsaved="changed?.apiKeys">
      <SettingsRow label="API source priority" group wide advanced :changed="apiOrder.join() !== 'tmdb,tvdb,fanart,mediux'"
        help="The order every poster pick tries (editor, Batch Edit, webhooks, automation). Logos keep their own.">
        <div class="api-order">
      <div class="api-order-header">
        <span>Order</span>
        <button
          @click="apiOrderLocked = !apiOrderLocked"
          class="lock-btn"
          :class="{ locked: apiOrderLocked }"
          type="button"
        >
          {{ apiOrderLocked ? 'Unlock to reorder' : 'Done' }}
        </button>
      </div>

      <div class="api-order-list">
        <div
          v-for="(apiId, index) in localApiOrder"
          :key="apiId"
          class="api-order-item"
          :class="{ disabled: apiOrderLocked, dragging: draggedApi === apiId, 'no-key': apiId === 'mediux' && mediuxNeedsKey }"
          draggable="true"
          @dragstart="startDrag(apiId)"
          @dragover.prevent
          @drop="onDrop(apiId)"
        >
          <span class="api-index">{{ index + 1 }}</span>
          <span class="api-name">{{ availableAPIs.find(a => a.id === apiId)?.name || apiId }}</span>
          <span v-if="apiId === 'mediux' && mediuxNeedsKey" class="api-needs-key">off</span>
          <div class="api-controls" v-if="!apiOrderLocked">
            <button
              @click="moveApiUp(apiId)"
              :disabled="index === 0"
              class="arrow-btn"
              type="button"
            >
              ↑
            </button>
            <button
              @click="moveApiDown(apiId)"
              :disabled="index === localApiOrder.length - 1"
              class="arrow-btn"
              type="button"
            >
              ↓
            </button>
          </div>
        </div>
      </div>
        </div>
      </SettingsRow>
    </SettingsCard>

    <SettingsCard v-if="part === 'output'" title="Add-ons">
      <SettingsRow label="Title behind the subject" group wide advanced help="An add-on that finds the main subject of the art (a person, a car) and draws it in front of the logo or text, for presets with 'Behind the subject' on." more="It isn't in the Docker image: installing puts ONNX Runtime and one model in your config folder, so it stays through container updates. It needs pypi.org and github.com once.">
        <SubjectCutoutSettings />
      </SettingsRow>
    </SettingsCard>

    <template v-if="part === 'general'">
      <SettingsCard title="Backup">
        <SettingsRow label="Settings backup and full database" group help="Download or restore your settings, or everything in one file.">
          <RouterLink to="/system/backups">Open System, Backups</RouterLink>
        </SettingsRow>
      </SettingsCard>

      <SettingsCard title="Guides">
        <SettingsRow label="Setup wizard" group help="Step through servers, libraries, keys and starter presets again. Nothing is cleared.">
          <UiButton @click="openWizard">Run setup wizard</UiButton>
        </SettingsRow>
        <SettingsRow label="Simposter v2 tour" group help="What's new in v2: starter presets, Radarr and Sonarr webhooks and tags, and each library's artwork plan.">
          <UiButton @click="openV2Tour">Run the v2 tour</UiButton>
        </SettingsRow>
        <div data-setting="Settings on other pages" data-help="Media Mirror, Overlay Refresh, rating refresh, Live Kometa files, Poster API, poster drift"><OtherPagesSettings /></div>
      </SettingsCard>
    </template>
  </div>
</template>

<style scoped>
.api-order { width: 100%; max-width: 420px; }
h3 {
  margin-top: 0;
  margin-bottom: 16px;
  color: var(--text-secondary);
  font-size: var(--fs-title);
}

/* API Order Styles */
.api-order-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--border);
}

.lock-btn {
  padding: 6px 12px;
  font-size: var(--fs-meta);
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--text-primary);
  cursor: pointer;
}

.lock-btn.locked {
  background: rgba(255, 193, 7, 0.1);
  border-color: rgba(255, 193, 7, 0.3);
}

.api-order-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.api-order-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 7px 12px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 8px;
  cursor: grab;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.api-order-item:hover:not(.disabled) {
  background: rgba(255, 255, 255, 0.04);
  border-color: var(--accent);
}

.api-order-item.dragging {
  opacity: 0.5;
}

.api-order-item.disabled {
  cursor: default;
  opacity: 0.7;
}

.api-index {
  font-weight: bold;
  color: var(--accent);
  min-width: 24px;
  text-align: center;
}

.api-order-item.no-key .api-name {
  opacity: 0.55;
}

.api-needs-key {
  font-size: var(--fs-meta);
  color: var(--text-secondary, #888);
  margin-right: 8px;
}

.api-name {
  flex: 1;
  color: var(--text-primary);
  font-weight: 500;
}

.api-controls {
  display: flex;
  gap: 4px;
}

.arrow-btn {
  padding: 4px 8px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text-primary);
  cursor: pointer;
  font-size: var(--fs-meta);
  max-width: 32px;
}

.arrow-btn:hover:not(:disabled) {
  background: var(--accent);
  border-color: var(--accent);
}

.arrow-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

/* Yellow highlight for a section with unsaved changes (flags from SettingsView.vue). */
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .note strong { color: color-mix(in srgb, #ffb000 55%, black); }
:root[data-theme='light'] .file-summary { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .file-error { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .api-index { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
