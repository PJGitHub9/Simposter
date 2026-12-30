<script setup lang="ts">
import SettingsCard from '@/components/settings/SettingsCard.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { computed, ref, onMounted } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'

interface LibraryMapping {
  id: string
  title?: string
  displayName?: string
}

const props = defineProps<{
  discordWebhookUrl: string
  discordEnabled: boolean
  discordNotifyLibraries: string[]
  discordNotifyBatch: boolean
  discordNotifyManual: boolean
  discordNotifyWebhook: boolean
  discordNotifyAutoGenerate: boolean
  discordNotifyMediaMirror: boolean
  discordNotifyMediuxFollow: boolean
  discordNotifyAppUpdates: boolean
  discordNotifyOverlayRefresh: boolean
  appriseEnabled: boolean
  appriseUrls: string[]
  appriseNotifyLibraries: string[]
  appriseNotifyBatch: boolean
  appriseNotifyManual: boolean
  appriseNotifyWebhook: boolean
  appriseNotifyAutoGenerate: boolean
  appriseNotifyMediaMirror: boolean
  appriseNotifyMediuxFollow: boolean
  appriseNotifyAppUpdates: boolean
  appriseNotifyOverlayRefresh: boolean
  libraries: LibraryMapping[]
  tvShowLibraries: LibraryMapping[]
  unsavedChanges: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
}>()

const emit = defineEmits<{
  'update:discordWebhookUrl': [value: string]
  'update:discordEnabled': [value: boolean]
  'update:discordNotifyLibraries': [value: string[]]
  'update:discordNotifyBatch': [value: boolean]
  'update:discordNotifyManual': [value: boolean]
  'update:discordNotifyWebhook': [value: boolean]
  'update:discordNotifyAutoGenerate': [value: boolean]
  'update:discordNotifyMediaMirror': [value: boolean]
  'update:discordNotifyMediuxFollow': [value: boolean]
  'update:discordNotifyAppUpdates': [value: boolean]
  'update:discordNotifyOverlayRefresh': [value: boolean]
  'update:appriseEnabled': [value: boolean]
  'update:appriseUrls': [value: string[]]
  'update:appriseNotifyLibraries': [value: string[]]
  'update:appriseNotifyBatch': [value: boolean]
  'update:appriseNotifyManual': [value: boolean]
  'update:appriseNotifyWebhook': [value: boolean]
  'update:appriseNotifyAutoGenerate': [value: boolean]
  'update:appriseNotifyMediaMirror': [value: boolean]
  'update:appriseNotifyMediuxFollow': [value: boolean]
  'update:appriseNotifyAppUpdates': [value: boolean]
  'update:appriseNotifyOverlayRefresh': [value: boolean]
  'save': []
}>()

const apiBase = getApiBase()
const testingWebhook = ref(false)
const testResult = ref<string | null>(null)
const testingApprise = ref(false)
const appriseTestResult = ref<string | null>(null)

const localDiscordWebhookUrl = computed({
  get: () => props.discordWebhookUrl,
  set: (val) => emit('update:discordWebhookUrl', val)
})

const localDiscordEnabled = computed({
  get: () => props.discordEnabled,
  set: (val) => emit('update:discordEnabled', val)
})

const localDiscordNotifyBatch = computed({
  get: () => props.discordNotifyBatch,
  set: (val) => emit('update:discordNotifyBatch', val)
})

const localDiscordNotifyManual = computed({
  get: () => props.discordNotifyManual,
  set: (val) => emit('update:discordNotifyManual', val)
})

const localDiscordNotifyWebhook = computed({
  get: () => props.discordNotifyWebhook,
  set: (val) => emit('update:discordNotifyWebhook', val)
})

const localDiscordNotifyAutoGenerate = computed({
  get: () => props.discordNotifyAutoGenerate,
  set: (val) => emit('update:discordNotifyAutoGenerate', val)
})

const localDiscordNotifyMediaMirror = computed({
  get: () => props.discordNotifyMediaMirror,
  set: (val) => emit('update:discordNotifyMediaMirror', val)
})

const localDiscordNotifyMediuxFollow = computed({
  get: () => props.discordNotifyMediuxFollow,
  set: (val) => emit('update:discordNotifyMediuxFollow', val)
})

const localDiscordNotifyOverlayRefresh = computed({
  get: () => props.discordNotifyOverlayRefresh,
  set: (val) => emit('update:discordNotifyOverlayRefresh', val)
})
const localDiscordNotifyAppUpdates = computed({
  get: () => props.discordNotifyAppUpdates,
  set: (val) => emit('update:discordNotifyAppUpdates', val)
})

const localAppriseEnabled = computed({
  get: () => props.appriseEnabled,
  set: (val) => emit('update:appriseEnabled', val)
})

const localAppriseNotifyBatch = computed({
  get: () => props.appriseNotifyBatch,
  set: (val) => emit('update:appriseNotifyBatch', val)
})

const localAppriseNotifyManual = computed({
  get: () => props.appriseNotifyManual,
  set: (val) => emit('update:appriseNotifyManual', val)
})

const localAppriseNotifyWebhook = computed({
  get: () => props.appriseNotifyWebhook,
  set: (val) => emit('update:appriseNotifyWebhook', val)
})

const localAppriseNotifyAutoGenerate = computed({
  get: () => props.appriseNotifyAutoGenerate,
  set: (val) => emit('update:appriseNotifyAutoGenerate', val)
})

const localAppriseNotifyMediaMirror = computed({
  get: () => props.appriseNotifyMediaMirror,
  set: (val) => emit('update:appriseNotifyMediaMirror', val)
})

const localAppriseNotifyMediuxFollow = computed({
  get: () => props.appriseNotifyMediuxFollow,
  set: (val) => emit('update:appriseNotifyMediuxFollow', val)
})

const localAppriseNotifyOverlayRefresh = computed({
  get: () => props.appriseNotifyOverlayRefresh,
  set: (val) => emit('update:appriseNotifyOverlayRefresh', val)
})
const localAppriseNotifyAppUpdates = computed({
  get: () => props.appriseNotifyAppUpdates,
  set: (val) => emit('update:appriseNotifyAppUpdates', val)
})

const isAppriseLibrarySelected = (id: string) => isPicked(props.appriseNotifyLibraries, id)

const toggleAppriseLibrary = (id: string) => {
  emit('update:appriseNotifyLibraries', togglePick(props.appriseNotifyLibraries, id))
}

const selectAllAppriseLibraries = () => {
  emit('update:appriseNotifyLibraries', allLibraries.value.map(lib => lib.id))
}

const deselectAllAppriseLibraries = () => {
  emit('update:appriseNotifyLibraries', [])
}

const addAppriseUrl = () => {
  emit('update:appriseUrls', [...props.appriseUrls, ''])
}

const removeAppriseUrl = (index: number) => {
  const updated = [...props.appriseUrls]
  updated.splice(index, 1)
  emit('update:appriseUrls', updated)
}

const updateAppriseUrl = (index: number, value: string) => {
  const updated = [...props.appriseUrls]
  updated[index] = value
  emit('update:appriseUrls', updated)
}

const testApprise = async () => {
  const validUrls = props.appriseUrls.filter(u => u.trim())
  if (!validUrls.length) {
    appriseTestResult.value = 'Please add at least one URL'
    return
  }

  testingApprise.value = true
  appriseTestResult.value = null

  try {
    const response = await fetch(`${apiBase}/api/notifications/test-apprise`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ urls: validUrls })
    })

    const data = await response.json()
    if (response.ok && data.success) {
      appriseTestResult.value = 'Test notification sent successfully!'
    } else {
      appriseTestResult.value = data.error || 'Failed to send test notification'
    }
  } catch {
    appriseTestResult.value = 'Failed to connect to server'
  } finally {
    testingApprise.value = false
  }
}

const settingsStore = useSettingsStore()

// One checkbox per library group (Plex, Jellyfin and Emby libraries of the same
// group together), stored as "group:<id>". Older settings stored plain library
// ids; a group counts as picked when any of its libraries is, and toggling it
// replaces those ids with the group entry.
type NotifyOption = { id: string; type: 'movie' | 'tv'; label: string; libraryIds: string[] }

const allLibraries = computed<NotifyOption[]>(() => {
  const options: NotifyOption[] = []
  const grouped = new Set<string>()
  for (const g of settingsStore.libraryGroups.value || []) {
    const members = (g.members || []).filter(m => m.libraryId)
    if (!members.length) continue
    const ids = members.map(m => String(m.libraryId))
    ids.forEach(id => grouped.add(id))
    const servers = [...new Set(members.map(m => mediaServerLabel(m.serverId, settingsStore.mediaServers.value)))]
    const tv = g.mediaType === 'tv'
    const name = g.name || members[0]?.libraryName || ids[0]
    options.push({
      id: `group:${g.id}`,
      type: tv ? 'tv' : 'movie',
      label: `${name} (${servers.join(', ')}${tv ? ', TV' : ''})`,
      libraryIds: ids,
    })
  }
  // A Plex library that isn't in any group yet still gets a checkbox.
  for (const [libs, tv] of [[props.libraries, false], [props.tvShowLibraries, true]] as const) {
    for (const lib of libs) {
      if (!lib.id || grouped.has(String(lib.id))) continue
      options.push({
        id: String(lib.id),
        type: tv ? 'tv' : 'movie',
        label: `${lib.displayName || lib.title || lib.id}${tv ? ' (TV)' : ''}`,
        libraryIds: [String(lib.id)],
      })
    }
  }
  return options
})

const optionFor = (id: string) => allLibraries.value.find(o => o.id === id)

const isPicked = (list: string[], id: string) => {
  if (list.includes(id)) return true
  const ids = optionFor(id)?.libraryIds || []
  return ids.some(libId => list.includes(libId))
}

const togglePick = (list: string[], id: string): string[] => {
  const ids = new Set([id, ...(optionFor(id)?.libraryIds || [])])
  const rest = list.filter(x => !ids.has(x))
  return isPicked(list, id) ? rest : [...rest, id]
}

const isLibrarySelected = (id: string) => isPicked(props.discordNotifyLibraries, id)

const toggleLibrary = (id: string) => {
  emit('update:discordNotifyLibraries', togglePick(props.discordNotifyLibraries, id))
}

const selectAllLibraries = () => {
  const allIds = allLibraries.value.map(lib => lib.id)
  emit('update:discordNotifyLibraries', allIds)
}

const deselectAllLibraries = () => {
  emit('update:discordNotifyLibraries', [])
}

const testWebhook = async () => {
  if (!localDiscordWebhookUrl.value) {
    testResult.value = 'Please enter a webhook URL'
    return
  }

  testingWebhook.value = true
  testResult.value = null

  try {
    const response = await fetch(`${apiBase}/api/notifications/test-discord`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ webhook_url: localDiscordWebhookUrl.value })
    })

    const data = await response.json()
    if (response.ok && data.success) {
      testResult.value = 'Test message sent successfully!'
    } else {
      testResult.value = data.error || 'Failed to send test message'
    }
  } catch (error) {
    testResult.value = 'Failed to connect to server'
  } finally {
    testingWebhook.value = false
  }
}
</script>

<template>
  <div class="tab-content">
    <SettingsCard title="Discord" :unsaved="changed?.discord">
      <SettingsRow label="Send notifications to a Discord channel">
        <template #default="{ id }"><input :id="id" v-model="localDiscordEnabled" type="checkbox" role="switch" /></template>
      </SettingsRow>
      <template v-if="localDiscordEnabled">
        <SettingsRow label="Discord webhook URL" help="In Discord: Server Settings → Integrations → Webhooks → New Webhook.">
          <template #default="{ id }">
            <input :id="id" v-model="localDiscordWebhookUrl" type="password" placeholder="https://discord.com/api/webhooks/..." />
            <UiButton :disabled="!localDiscordWebhookUrl || testingWebhook" @click="testWebhook">{{ testingWebhook ? 'Testing...' : 'Test' }}</UiButton>
          </template>
          <template v-if="testResult" #below>
            <span :class="['test-result', testResult.includes('success') ? 'success' : 'error']">{{ testResult }}</span>
          </template>
        </SettingsRow>
        <SettingsRow label="Discord: library groups to notify for" group wide help="None ticked: all.">
          <div v-if="allLibraries.length > 0" class="checks">
            <label v-for="lib in allLibraries" :key="lib.id" class="check">
              <input type="checkbox" :checked="isLibrarySelected(lib.id)" @change="toggleLibrary(lib.id)" />
              <span>{{ lib.label }}</span>
            </label>
          </div>
          <p v-else class="help-text">No library groups yet. Add libraries in Settings → Library groups first.</p>
          <div v-if="allLibraries.length > 0" class="checks">
            <button type="button" class="link-btn" @click="selectAllLibraries">Select all</button>
            <button type="button" class="link-btn" @click="deselectAllLibraries">Deselect all</button>
          </div>
        </SettingsRow>
        <SettingsRow label="Discord: Batch Edit" help="When batch processing completes">
          <template #default="{ id }"><input :id="id" v-model="localDiscordNotifyBatch" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Discord: Manual Send" help="When manually sending a poster to Plex">
          <template #default="{ id }"><input :id="id" v-model="localDiscordNotifyManual" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Discord: Webhook (Radarr/Sonarr/Tautulli)" help="When webhooks trigger poster generation">
          <template #default="{ id }"><input :id="id" v-model="localDiscordNotifyWebhook" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Discord: Auto-Generate (Library Scan)" help="When library scans generate posters">
          <template #default="{ id }"><input :id="id" v-model="localDiscordNotifyAutoGenerate" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Discord: Media Mirror" help="When a mirror run finishes (scheduled runs only when something changed)">
          <template #default="{ id }"><input :id="id" v-model="localDiscordNotifyMediaMirror" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Discord: MediUX following" help="When followed MediUX sets get the creator's new art, and what MediUX titles got (from MediUX or your design)">
          <template #default="{ id }"><input :id="id" v-model="localDiscordNotifyMediuxFollow" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Discord: Overlay check" help="When an overlay refresh updates posters (scheduled runs only when something changed)">
          <template #default="{ id }"><input :id="id" v-model="localDiscordNotifyOverlayRefresh" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Discord: App updates" help="When a new Simposter version is available on your branch, with what it includes">
          <template #default="{ id }"><input :id="id" v-model="localDiscordNotifyAppUpdates" type="checkbox" role="switch" /></template>
        </SettingsRow>
      </template>
    </SettingsCard>

    <SettingsCard title="Apprise" description="70+ services (Slack, Telegram, Pushover, Gotify, ntfy, email…) through Apprise URLs." :unsaved="changed?.apprise">
      <SettingsRow label="Send notifications through Apprise">
        <template #default="{ id }"><input :id="id" v-model="localAppriseEnabled" type="checkbox" role="switch" /></template>
      </SettingsRow>
      <template v-if="localAppriseEnabled">
        <SettingsRow label="Apprise notification URLs" group wide>
          <template #help>One URL per service. See the <a href="https://github.com/caronc/apprise/wiki" target="_blank" rel="noopener">Apprise wiki</a> for all supported services.</template>
          <template #more>Examples: discord://webhook_id/token, slack://TokenA/TokenB/TokenC/, tgram://bottoken/chatid, ntfy://hostname/topic, gotify://hostname/token</template>
          <div class="url-list">
            <p v-if="appriseUrls.length === 0" class="help-text">No URLs yet.</p>
            <div v-for="(url, index) in appriseUrls" :key="index" class="url-row">
              <input type="text" :value="url" :aria-label="`Apprise URL ${index + 1}`" placeholder="schema://..." @input="updateAppriseUrl(index, ($event.target as HTMLInputElement).value)" />
              <UiButton size="sm" :aria-label="`Remove URL ${index + 1}`" @click="removeAppriseUrl(index)">✕</UiButton>
            </div>
          </div>
          <div class="checks">
            <UiButton @click="addAppriseUrl">Add URL</UiButton>
            <UiButton :disabled="!appriseUrls.some(u => u.trim()) || testingApprise" @click="testApprise">{{ testingApprise ? 'Sending...' : 'Send test notification' }}</UiButton>
            <span v-if="appriseTestResult" :class="['test-result', appriseTestResult.includes('success') ? 'success' : 'error']">{{ appriseTestResult }}</span>
          </div>
        </SettingsRow>
        <SettingsRow label="Apprise: library groups to notify for" group wide help="None ticked: all.">
          <div v-if="allLibraries.length > 0" class="checks">
            <label v-for="lib in allLibraries" :key="lib.id" class="check">
              <input type="checkbox" :checked="isAppriseLibrarySelected(lib.id)" @change="toggleAppriseLibrary(lib.id)" />
              <span>{{ lib.label }}</span>
            </label>
          </div>
          <p v-else class="help-text">No library groups yet. Add libraries in Settings → Library groups first.</p>
          <div v-if="allLibraries.length > 0" class="checks">
            <button type="button" class="link-btn" @click="selectAllAppriseLibraries">Select all</button>
            <button type="button" class="link-btn" @click="deselectAllAppriseLibraries">Deselect all</button>
          </div>
        </SettingsRow>
        <SettingsRow label="Apprise: Batch Edit" help="When batch processing completes">
          <template #default="{ id }"><input :id="id" v-model="localAppriseNotifyBatch" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Apprise: Manual Send" help="When manually sending a poster to Plex">
          <template #default="{ id }"><input :id="id" v-model="localAppriseNotifyManual" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Apprise: Webhook (Radarr/Sonarr/Tautulli)" help="When webhooks trigger poster generation">
          <template #default="{ id }"><input :id="id" v-model="localAppriseNotifyWebhook" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Apprise: Auto-Generate (Library Scan)" help="When library scans generate posters">
          <template #default="{ id }"><input :id="id" v-model="localAppriseNotifyAutoGenerate" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Apprise: Media Mirror" help="When a mirror run finishes (scheduled runs only when something changed)">
          <template #default="{ id }"><input :id="id" v-model="localAppriseNotifyMediaMirror" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Apprise: MediUX following" help="When followed MediUX sets get the creator's new art, and what MediUX titles got (from MediUX or your design)">
          <template #default="{ id }"><input :id="id" v-model="localAppriseNotifyMediuxFollow" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Apprise: Overlay check" help="When an overlay refresh updates posters (scheduled runs only when something changed)">
          <template #default="{ id }"><input :id="id" v-model="localAppriseNotifyOverlayRefresh" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Apprise: App updates" help="When a new Simposter version is available on your branch, with what it includes">
          <template #default="{ id }"><input :id="id" v-model="localAppriseNotifyAppUpdates" type="checkbox" role="switch" /></template>
        </SettingsRow>
      </template>
    </SettingsCard>
  </div>
</template>

<style scoped>
.checks { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-4); }
.check { display: flex; align-items: center; gap: var(--space-2); }
.url-list { display: flex; flex-direction: column; gap: var(--space-2); width: 100%; }
.url-row { display: flex; gap: var(--space-2); }
.url-row input { flex: 1; min-width: 0; }
.test-result { font-size: var(--fs-small); }
.test-result.success { color: var(--success); }
.test-result.error { color: var(--danger); }
</style>
