<template>
  <div class="media-servers-tab">
    <h2>Media Servers</h2>

    <p class="hint">Where Simposter reads libraries and sends posters. Any mix can be on at once.</p>

    <!-- One section per server type (Plex / Jellyfin / Emby), each laid out
         identically -- requested directly so the three "look the same in
         terms of UI design, just in their own sections" instead of Jellyfin/
         Emby being nested sub-groups inside one generic "Other Media Servers"
         wrapper. Plex's section additionally carries the always-present,
         can't-be-removed primary connection card at the top.

         Laid out 2-up (matching LibrariesTab.vue's own .libraries-grid
         convention) rather than one full-width column -- at this tab's
         previous 900px single-column width, the page's real 1600px content
         area left a large, genuinely wasted blank strip on the right on any
         normal-width screen (the user's own direct report, with a
         screenshot). A 2-column grid uses that width for a second section
         instead of leaving it empty, without making any individual
         section's own fields stretch uncomfortably wide either. -->
    <!-- v1.9.85: only the server types in use are shown, each server folds to one
         line (Edit opens it), and one "Add a server" bar replaces the empty
         per-type sections and their add buttons. -->
    <div class="ms-block" data-setting="Media servers" data-help="Plex, Jellyfin, Emby and Silo: address, token, API key, PIN, add a server, test connection, enabled">
    <h3 class="ms-block-title">Servers <span class="ms-block-what">Plex, Jellyfin, Emby and Silo</span></h3>
    <p v-if="!visibleGroups.length" class="empty-state">No media server yet. Add one below.</p>
    <div v-else class="server-groups-grid">
    <div
      v-for="group in visibleGroups"
      :key="group.type"
      :class="['section', { 'section-unsaved': group.changed }]"
    >
      <h3>
        {{ group.label }}
        <span v-if="group.type === 'emby'" class="coming-soon-badge testing-badge">Testing required</span>
      </h3>
      <p v-if="group.type === 'silo' && siloSharedNote && siloOpen(group.servers)" class="scan-hint silo-shared-hint">{{ siloSharedNote }}</p>
      <p v-if="group.type === 'silo' && siloOpen(group.servers)" class="scan-hint" title="Silo keeps one poster per title, so libraries sharing a title share its poster. If you use Simposter's overlays, turn off Silo's own card overlays so badges don't show twice.">
        Use an admin API key with no permissions ticked (ticked ones can't upload images) and no profile.
      </p>
      <p v-if="group.type === 'emby'" class="scan-hint">Not yet tested on a real Emby server: please report problems.</p>

      <div v-if="group.servers.length || (group.type === 'plex' && showPrimaryPlexForm)" class="server-list">
        <!-- The main Plex server ('plex-1'). Same card shape and controls as
             every other server, including Enabled. Labelled "Primary" only when
             a second Plex server exists, since only this one can be sent to. -->
        <div v-if="group.type === 'plex' && showPrimaryPlexForm" class="server-card">
          <div class="server-card-summary">
            <span class="server-type-badge plex">Plex</span>
            <span v-if="primaryPlexName && primaryPlexName.trim().toLowerCase() !== 'plex'" class="server-summary-name">{{ primaryPlexName }}</span>
            <span class="server-summary-host">{{ hostOf(localPlexUrl) }}</span>
            <span v-if="hasExtraPlex" class="primary-badge" title="Simposter sends to this Plex server; additional Plex servers can be browsed but not sent to yet">Primary</span>
            <span v-if="!primaryPlexEnabled" class="server-off-chip">Off</span>
            <button type="button" class="card-edit-toggle" @click="toggleCard('plex-1', primaryPlexSaved)">{{ cardIsOpen('plex-1', primaryPlexSaved) ? 'Done' : 'Edit' }}</button>
          </div>
          <template v-if="cardIsOpen('plex-1', primaryPlexSaved)">
          <div class="server-card-row">
            <input v-model="primaryPlexName" placeholder="Name (optional, e.g. Plex)" class="server-name-input" />
            <label class="enabled-toggle">
              <input type="checkbox" v-model="primaryPlexEnabled" /> Enabled
            </label>
          </div>
          <PlexSignIn @connected="onPlexSignedIn" />
          <div class="server-card-row">
            <input v-model="localPlexUrl" placeholder="http://localhost:32400" class="server-url-input" />
            <input v-model="localPlexToken" type="password" placeholder="X-Plex-Token" class="server-credential-input" />
          </div>
          <p v-if="keyNeedsReentry(localPlexUrl, localPlexToken, settingsStore.savedServerUrls.value.plex)" class="reentry-hint">
            The address changed: enter the token again (it's only sent to the address it was saved with).
          </p>
          <div class="server-card-row">
            <button
              class="secondary"
              @click="emit('test-connection')"
              :disabled="testConnectionLoading || !localPlexUrl || !localPlexToken"
            >
              {{ testConnectionLoading ? 'Testing...' : 'Test Connection' }}
            </button>
            <span v-if="testConnection" class="test-result-inline" :class="{ ok: testConnection.startsWith('✓') }">{{ testConnection }}</span>
          </div>
          <p class="scan-hint">Pick its libraries in Settings → Library groups.</p>
          <!-- Removable like any other server. A configured primary connection
               asks for confirmation first, since saving the removal also unlinks
               its libraries from every group and purges its cached data. -->
          <div class="server-card-footer">
            <button class="remove-btn-text" @click="removePrimaryPlex">
              Remove Server
            </button>
          </div>
          </template>
        </div>

        <!-- Every other configured server of this type -->
        <div v-for="server in group.servers" :key="server.id" class="server-card">
          <div class="server-card-summary">
            <span class="server-type-badge" :class="server.type">{{ typeLabel(server.type) }}</span>
            <span v-if="server.name && server.name.trim().toLowerCase() !== typeLabel(server.type).toLowerCase()" class="server-summary-name">{{ server.name }}</span>
            <span class="server-summary-host">{{ hostOf(server.url) }}</span>
            <span v-if="server.enabled === false" class="server-off-chip">Off</span>
            <button type="button" class="card-edit-toggle" @click="toggleCard(server.id, serverSaved(server))">{{ cardIsOpen(server.id, serverSaved(server)) ? 'Done' : 'Edit' }}</button>
          </div>
          <template v-if="cardIsOpen(server.id, serverSaved(server))">
          <div class="server-card-row">
            <input v-model="server.name" :placeholder="`Name (e.g. ${nameExample(server.type)})`" class="server-name-input" />
            <label class="enabled-toggle">
              <input type="checkbox" v-model="server.enabled" /> Enabled
            </label>
          </div>
          <div class="server-card-row">
            <input v-model="server.url" placeholder="Server URL" class="server-url-input" />
            <input
              v-if="server.type === 'plex'"
              v-model="server.token"
              type="password"
              placeholder="Plex Token"
              class="server-credential-input"
            />
            <input
              v-else
              v-model="server.apiKey"
              type="password"
              placeholder="API Key"
              class="server-credential-input"
            />
          </div>
          <div v-if="server.type === 'silo'" class="server-card-row">
            <input v-model="server.pin" type="password" autocomplete="off" placeholder="Profile PIN" class="server-credential-input" />
            <span class="scan-hint pin-hint">Only if Silo's main profile has a PIN. Simposter reads your libraries as that profile.</span>
          </div>
          <div v-if="server.type === 'silo'" class="server-card-row">
            <label class="silo-thumb-toggle">
              <input v-model="server.thumbArtAsBackdrop" type="checkbox" />
              Send thumb art as the backdrop
            </label>
            <span class="scan-hint pin-hint">Silo has no thumb art of its own and shows the backdrop in its place. On: thumb art you send (by hand, Batch Edit or automatically) replaces Silo's backdrop.</span>
          </div>
          <div v-if="server.type === 'jellyfin' || server.type === 'emby'" class="server-card-row">
            <label class="silo-thumb-toggle">
              <input type="checkbox" :checked="server.replaceAllBackdrops !== false" @change="server.replaceAllBackdrops = ($event.target as HTMLInputElement).checked" />
              A new backdrop replaces all old ones
            </label>
            <span class="scan-hint pin-hint">Off: only the first one is replaced; a title's other backdrops stay.</span>
          </div>
          <p
            v-if="keyNeedsReentry(server.url, server.type === 'plex' ? server.token : server.apiKey, settingsStore.savedServerUrls.value[`ms:${server.id}`])"
            class="reentry-hint"
          >
            The address changed: enter the {{ server.type === 'plex' ? 'token' : 'API key' }} again (it's only sent to the address it was saved with).
          </p>
          <div class="server-card-row">
            <button class="secondary" @click="testServerConnection(server)" :disabled="testingId === server.id">
              {{ testingId === server.id ? 'Testing…' : 'Test Connection' }}
            </button>
            <span v-if="testResults[server.id]" class="test-result-inline" :class="{ ok: testResults[server.id]?.ok }">{{ testResults[server.id]?.message }}</span>
          </div>
          <p v-if="server.type === 'plex'" class="scan-hint">
            Browsing only: posters are sent through the primary Plex server.
          </p>
          <p v-else class="scan-hint">Pick its libraries in Settings → Library groups.</p>
          <!-- Moved to its own row at the bottom of the card, as plain text
               rather than an icon-only red ✕ -- the icon sat right next to
               Test Connection and read as ambiguous/alarming (the user's own
               words: "confusing"), easy to misread as part of the connection
               test itself rather than a separate, deliberate delete action. -->
          <div class="server-card-footer">
            <button class="remove-btn-text" @click="removeServer(server.id)">
              Remove Server
            </button>
          </div>
          </template>
        </div>
      </div>

      <div v-if="addFormOpen[group.type]" class="add-server-form">
        <div class="add-server-header">
          <strong class="add-server-title">{{ group.type === 'plex' ? 'Add another Plex server' : `Add ${article(group.label)} ${group.label} server` }}</strong>
          <button type="button" class="icon-btn" title="Cancel" @click="cancelAddServer(group.type)">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>
        <p v-if="group.type === 'plex'" class="scan-hint">
          A second Plex server is for browsing only: posters are sent through the primary one.
        </p>
        <PlexSignIn v-if="group.type === 'plex'" @connected="onNewPlexSignedIn" />
        <div class="add-server-row">
          <input v-model="newServerState[group.type].name" :placeholder="`Name (e.g. ${nameExample(group.type)})`" class="server-name-input" />
          <input v-model="newServerState[group.type].url" placeholder="Server URL" class="server-url-input" />
          <input
            v-model="newServerState[group.type].credential"
            type="password"
            :placeholder="group.type === 'plex' ? 'Plex Token' : 'API Key'"
            class="server-credential-input"
          />
        </div>
        <div v-if="group.type === 'silo'" class="add-server-row">
          <input v-model="newServerState.silo.pin" type="password" autocomplete="off" placeholder="Profile PIN (optional)" class="server-credential-input" />
          <span class="scan-hint pin-hint">Only if Silo's main profile has a PIN.</span>
        </div>
        <div class="add-server-row">
          <button
            class="secondary"
            @click="testNewServer(group.type)"
            :disabled="newServerState[group.type].testing || !newServerState[group.type].url || !newServerState[group.type].credential"
          >
            {{ newServerState[group.type].testing ? 'Testing…' : 'Test Connection' }}
          </button>
          <span v-if="newServerState[group.type].testResult" class="test-result-inline" :class="{ ok: newServerState[group.type].testResult!.ok }">{{ newServerState[group.type].testResult!.message }}</span>
          <button
            class="primary"
            @click="addServer(group.type)"
            :disabled="!newServerState[group.type].url || !newServerState[group.type].credential"
          >
            Add {{ group.label }} Server
          </button>
        </div>
      </div>
    </div>

    </div>
    <div class="add-bar">
      <span class="add-bar-label">Add a server</span>
      <button v-for="t in addChoices" :key="t.type" type="button" class="secondary-small" :disabled="t.open" @click="openAdd(t.type)">+ {{ t.label }}</button>
      <span v-if="siloTaken" class="scan-hint">Only one Silo server can be added.</span>
    </div>
    </div>

    <!-- Radarr / Sonarr: optional (v1.9.82 webhooks, v1.9.70 tags). Same layout as above (v1.9.85). -->
    <div class="ms-block arr-block" data-setting="Radarr and Sonarr" data-help="Connect them for webhooks for new titles and tags for poster plan rules. Webhook address, API key, libraries">
      <h3 class="ms-block-title">Radarr &amp; Sonarr <span class="ms-block-what">Optional: webhooks for new titles, and tags for poster plan rules</span></h3>
      <div v-if="arrVisible.radarr || arrVisible.sonarr" class="server-groups-grid">
        <ArrInstancesSection v-if="arrVisible.radarr" data-arr-type="radarr" type="radarr" :changed="radarrChanged" :adding="arrAdding.radarr" @add-closed="arrAdding.radarr = false" />
        <ArrInstancesSection v-if="arrVisible.sonarr" data-arr-type="sonarr" type="sonarr" :changed="sonarrChanged" :adding="arrAdding.sonarr" @add-closed="arrAdding.sonarr = false" />
      </div>
      <p v-else class="empty-state">None connected.</p>
      <div class="add-bar">
        <span class="add-bar-label">Add</span>
        <button type="button" class="secondary-small" :disabled="arrAdding.radarr" @click="arrAdding.radarr = true">+ Radarr</button>
        <button type="button" class="secondary-small" :disabled="arrAdding.sonarr" @click="arrAdding.sonarr = true">+ Sonarr</button>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PlexSignIn from '@/components/PlexSignIn.vue'
import { siloSharedNotes } from '@/services/siloGroups'
import { useSettingsStore, type MediaServerEntry } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { mediaServerId } from '@/services/mediaServerId'
import { keyNeedsReentry } from '@/services/serverOrigin'
import ArrInstancesSection from '@/components/settings/ArrInstancesSection.vue'
import { confirmDialog } from '@/composables/useConfirm'

// Plex is deliberately threaded through as props/emits (mirroring exactly how
// LibrariesTab.vue received them, since the Plex Connection card moved here
// from that tab) rather than bound straight to the store the way
// mediaServers/automation.preferredPosterServer already are. SettingsView.vue's
// saveSettings() unconditionally rebuilds settings.plex.value from its own
// localPlexUrl/localPlexToken refs on every save (from ANY tab) -- binding
// this card directly to the store instead would let that overwrite silently
// revert a Plex edit made here the next time an unrelated tab's Save runs.
// Jellyfin/Emby entries have no such legacy staging ref, so they stay
// store-bound exactly as before.
const props = defineProps<{
  plexUrl: string
  plexToken: string
  testConnection: string
  testConnectionLoading: boolean
  plexConnectionChanged?: boolean
  // Three granular flags (one per server type) instead of a single combined
  // "mediaServers changed" boolean -- so editing, say, just the Jellyfin
  // section doesn't highlight the untouched Plex/Emby sections yellow too.
  // Computed in SettingsView.vue's checkForChanges() the same way every
  // other per-section flag on this page already is.
  plexServersChanged?: boolean
  jellyfinServersChanged?: boolean
  embyServersChanged?: boolean
  siloServersChanged?: boolean
  radarrChanged?: boolean
  sonarrChanged?: boolean
  posterApiChanged?: boolean
}>()

const emit = defineEmits<{
  'update:plexUrl': [value: string]
  'update:plexToken': [value: string]
  'test-connection': []
  save: []
  // A configured server was removed (staged -- its cache is purged only once
  // the parent's save succeeds).
  'server-removed': [serverId: string]
  // The primary Plex connection specifically was removed -- the parent also
  // owns Plex's own library mappings, so it needs to clear those too.
  'primary-plex-removed': []
}>()

const localPlexUrl = computed({
  get: () => props.plexUrl,
  set: (val) => emit('update:plexUrl', val)
})
const localPlexToken = computed({
  get: () => props.plexToken,
  set: (val) => emit('update:plexToken', val)
})

const apiBase = getApiBase()
const settingsStore = useSettingsStore()

// "Sign in with Plex" filled in a server: put it in the fields (saved with
// the page's Save like a pasted token), name it if unnamed, and test it.
const onPlexSignedIn = async (v: { url: string; token: string; name: string }) => {
  localPlexUrl.value = v.url
  localPlexToken.value = v.token
  if (!primaryPlexName.value && v.name) primaryPlexName.value = v.name
  await nextTick()
  emit('test-connection')
}

// Poster API on/off. Only changes the settings store; the page-wide Save sends
// it (posterApi is part of the /api/ui-settings payload), and SettingsView's
// unsaved-changes check picks it up (posterApiEnabled in both snapshots).
const posterApiEnabled = computed(() => !!settingsStore.posterApi.value.enabled)
function togglePosterApi(enabled: boolean) {
  settingsStore.posterApi.value = { ...settingsStore.posterApi.value, enabled }
}
const servers = settingsStore.mediaServers
const siloSharedNote = computed(() => siloSharedNotes(settingsStore.libraryGroups.value, servers.value))

// The primary Plex connection can be named too, same as any other server --
// stored on its own 'plex-1' entry inside the mediaServers list (not a new
// field on settings.plex), so mediaServerLabel() picks it up everywhere
// else in the app for free. If the entry doesn't exist yet (a fresh,
// not-yet-onboarded install with nothing seeded there yet -- Quirk #57 only
// seeds it once Plex is already configured), typing a name creates a
// minimal stub entry rather than silently doing nothing.
const primaryPlexEntry = computed(() => servers.value.find(s => s.id === 'plex-1'))

// Enabled checkbox for the main Plex server -- stored on its 'plex-1' entry
// like every other server's. Unticked switches Plex off app-wide (the backend
// treats it as not configured) while keeping the saved URL/token.
const primaryPlexEnabled = computed({
  get: () => primaryPlexEntry.value?.enabled !== false,
  set: (val: boolean) => {
    if (primaryPlexEntry.value) {
      servers.value = servers.value.map(s => (s.id === 'plex-1' ? { ...s, enabled: val } : s))
    } else {
      servers.value = [...servers.value, { id: 'plex-1', type: 'plex', url: '', enabled: val }]
    }
  },
})

// "Primary" only means something once a second Plex server exists.
const hasExtraPlex = computed(() => servers.value.some(s => s.type === 'plex' && s.id !== 'plex-1'))

function article(word: string): string {
  return /^[aeiou]/i.test(word) ? 'an' : 'a'
}
const primaryPlexName = computed({
  get: () => primaryPlexEntry.value?.name || '',
  set: (val: string) => {
    const trimmed = val.trim()
    if (primaryPlexEntry.value) {
      servers.value = servers.value.map(s => (s.id === 'plex-1' ? { ...s, name: trimmed || undefined } : s))
    } else {
      servers.value = [...servers.value, { id: 'plex-1', type: 'plex', name: trimmed || undefined, url: '', enabled: true }]
    }
  }
})

// The primary Plex card is shown by default only when Plex already has real
// connection info (existing installs -- zero regression). For an install
// where Plex is genuinely not configured at all (a fresh DB, or one where
// Plex was removed), it starts collapsed behind a "+ Add Plex Server"
// button instead of an always-visible card with empty URL/token fields --
// the user's own report: "it's like a dummy Plex server was added for some
// reason... it should be blank with an 'add plex server' button."
const primaryPlexManuallyOpened = ref(false)
const primaryPlexConfigured = computed(() => !!(props.plexUrl || props.plexToken))
const showPrimaryPlexForm = computed(() => primaryPlexConfigured.value || primaryPlexManuallyOpened.value)

// Backs out of an open-but-still-blank primary Plex card, collapsing it back
// to the "+ Add Plex Server" button. Clears any partially-typed URL/token,
// and drops the 'plex-1' mediaServers entry entirely if all it ever held was
// a Name (typed before any real url/token existed) -- nothing left worth
// keeping once cancelled. Never reachable once the connection is actually
// configured (see the v-if guarding the button itself).
function cancelPrimaryPlex() {
  localPlexUrl.value = ''
  localPlexToken.value = ''
  if (primaryPlexEntry.value) {
    servers.value = servers.value.filter(s => s.id !== 'plex-1')
  }
  primaryPlexManuallyOpened.value = false
}

interface ServerGroupDef {
  type: 'plex' | 'jellyfin' | 'emby' | 'silo'
  label: string
}
const groupDefs: ServerGroupDef[] = [
  { type: 'plex', label: 'Plex' },
  { type: 'jellyfin', label: 'Jellyfin' },
  { type: 'emby', label: 'Emby' },
  { type: 'silo', label: 'Silo' },
]

const serverGroups = computed(() =>
  groupDefs.map(g => ({
    ...g,
    // The primary 'plex-1' entry has its own dedicated card in the template
    // above (always present, can't be removed) -- excluded here so it
    // doesn't also show up a second time in the generic server-card list.
    servers: servers.value.filter(s => s.type === g.type && s.id !== 'plex-1'),
    changed:
      g.type === 'plex' ? !!props.plexServersChanged
      : g.type === 'jellyfin' ? !!props.jellyfinServersChanged
      : g.type === 'silo' ? !!props.siloServersChanged
      : !!props.embyServersChanged,
  }))
)

// v1.9.85 layout: only types in use, one add bar, folded cards.
const visibleGroups = computed(() => serverGroups.value.filter(g =>
  g.servers.length || addFormOpen[g.type] || (g.type === 'plex' && showPrimaryPlexForm.value)))
const siloTaken = computed(() => servers.value.some(s => s.type === 'silo'))
const addChoices = computed(() => groupDefs
  .filter(g => !(g.type === 'silo' && siloTaken.value))
  .map(g => ({
    type: g.type,
    label: g.type === 'emby' ? 'Emby (testing)' : g.label,
    open: g.type === 'plex' ? (!primaryPlexConfigured.value && primaryPlexManuallyOpened.value) || addFormOpen.plex : addFormOpen[g.type],
  })))
function openAdd(type: 'plex' | 'jellyfin' | 'emby' | 'silo') {
  if (type === 'plex' && !showPrimaryPlexForm.value) primaryPlexManuallyOpened.value = true
  else addFormOpen[type] = true
}
const cardOpen = reactive<Record<string, boolean>>({})
// A saved server starts folded; a new one (not saved yet) starts open.
function cardIsOpen(id: string, saved: boolean): boolean {
  return cardOpen[id] ?? !saved
}
function toggleCard(id: string, saved: boolean) {
  cardOpen[id] = !cardIsOpen(id, saved)
}
const siloOpen = (list: MediaServerEntry[]) => addFormOpen.silo || list.some(x => cardIsOpen(x.id, serverSaved(x)))
const primaryPlexSaved = computed(() => !!settingsStore.savedServerUrls.value.plex)
function serverSaved(server: MediaServerEntry): boolean {
  return `ms:${server.id}` in settingsStore.savedServerUrls.value
}
function hostOf(url: string | undefined): string {
  try { return url ? new URL(url).host : '' } catch { return url || '' }
}
const arrAdding = reactive({ radarr: false, sonarr: false })
// A library group with no Radarr or Sonarr to pick links here with ?arr=new-radarr.
const route = useRoute()
const router = useRouter()
watch(() => route.query.arr, async arr => {
  const type = arr === 'new-radarr' ? 'radarr' : arr === 'new-sonarr' ? 'sonarr' : null
  if (!type) return
  arrAdding[type] = true
  const query = { ...route.query }
  delete query.arr
  void router.replace({ query })
  await nextTick()
  document.querySelector(`[data-arr-type="${type}"]`)?.scrollIntoView({ block: 'center' })
}, { immediate: true })
const arrVisible = computed(() => ({
  radarr: arrAdding.radarr || settingsStore.arrInstances.value.some(i => i.type === 'radarr'),
  sonarr: arrAdding.sonarr || settingsStore.arrInstances.value.some(i => i.type === 'sonarr'),
}))

function typeLabel(type: string): string {
  return ({ plex: 'Plex', jellyfin: 'Jellyfin', emby: 'Emby', silo: 'Silo' } as Record<string, string>)[type] || type
}

// Type-appropriate example for the optional "Name" field's placeholder --
// generic, not tied to any one person's real server naming (this field is a
// shared, multi-user app's UI, not a personal config file).
function nameExample(type: string): string {
  return ({ plex: 'plex-secondary', jellyfin: 'jellyfin-main', emby: 'emby-main', silo: 'silo-main' } as Record<string, string>)[type] || `${type}-main`
}

interface ServerSection {
  title: string
  key: string
  type: string  // "movie" | "show"
}

// Same message SettingsView.vue's own testPlexConnection() already builds
// for the primary Plex card (see its own local copy) -- shared here so
// every "Test Connection" button on this tab (additional Plex entries,
// every Jellyfin/Emby entry) reports what it actually found instead of a
// bare "✓ Connected" with no detail, matching the user's own direct ask
// ("when testing jellyfin connection it should have a similar message as
// plex"). Deliberately a small local duplicate rather than a shared import --
// this project doesn't have an established shared-formatting-helper module
// for Settings components, and one function used in exactly two places isn't
// enough to justify starting one.
function buildConnectionMessage(sections: ServerSection[]): string {
  if (!sections.length) return '✓ Connected'
  const movieLibs = sections.filter(s => s.type === 'movie')
  const tvShowLibs = sections.filter(s => s.type === 'show')
  const movieList = movieLibs.map(s => s.title).join(', ')
  const tvList = tvShowLibs.map(s => s.title).join(', ')
  return `✓ Connected! Found ${movieLibs.length} movie libraries: ${movieList}` +
    (tvShowLibs.length > 0 ? ` and ${tvShowLibs.length} TV show libraries: ${tvList}` : '')
}

// server_id lets the backend resolve an already-masked credential (see the
// docstring on /api/media-server/test-connection) back to the real stored
// value -- harmless to always send even for a brand-new, not-yet-saved
// server (no matching id, so nothing to resolve).
async function testConnectionRequest(type: string, url: string, credential: string, serverId?: string, pin?: string): Promise<{ ok: boolean; message: string }> {
  const body: Record<string, string> = { type, url }
  if (type === 'plex') body.token = credential
  else body.apiKey = credential
  if (serverId) body.server_id = serverId
  if (pin) body.pin = pin
  try {
    const res = await fetch(`${apiBase}/api/media-server/test-connection`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    })
    if (!res.ok) return { ok: false, message: '✗ Could not connect' }
    const data = await res.json()
    if (!data.connected) return { ok: false, message: `✗ ${data.error || 'Could not connect'}` }
    const profile = data.profile ? ` Reading Silo as the profile ${data.profile}.` : ''
    return { ok: true, message: buildConnectionMessage(data.sections || []) + profile }
  } catch {
    return { ok: false, message: '✗ Could not connect' }
  }
}

const testingId = ref<string | null>(null)
// Stores the full built message now (not just a boolean) -- see
// buildConnectionMessage() above.
const testResults = reactive<Record<string, { ok: boolean; message: string }>>({})

// Named distinctly from the `testConnection` PROP (the Plex status message
// string) -- <script setup> exposes top-level function declarations to the
// template automatically, same as props, and a same-named local function
// silently shadowed the prop everywhere `testConnection` was referenced bare
// in the template (the Plex status box rendered this function's own
// source text instead of the status message -- a real, visible bug, not a
// style nit).
async function testServerConnection(server: MediaServerEntry) {
  testingId.value = server.id
  try {
    const credential = server.type === 'plex' ? (server.token || '') : (server.apiKey || '')
    testResults[server.id] = await testConnectionRequest(server.type, server.url, credential, server.id, server.pin)
  } catch {
    testResults[server.id] = { ok: false, message: '✗ Could not connect' }
  } finally {
    testingId.value = null
  }
}

interface NewServerState {
  name: string
  url: string
  credential: string
  pin: string
  testing: boolean
  testResult: { ok: boolean; message: string } | null
}
function freshNewServerState(): NewServerState {
  return { name: '', url: '', credential: '', pin: '', testing: false, testResult: null }
}
// One independent add-a-server form per type now, instead of a single shared
// form with a type dropdown -- the type is implied by which section the form
// sits in.
const newServerState = reactive<Record<'plex' | 'jellyfin' | 'emby' | 'silo', NewServerState>>({
  plex: freshNewServerState(),
  jellyfin: freshNewServerState(),
  emby: freshNewServerState(),
  silo: freshNewServerState(),
})

// Whether each type's add-server form is expanded -- collapsed by default
// (a small "+ Add a Server" button instead) so a section with nothing to add
// right now doesn't permanently show three empty text fields.
const addFormOpen = reactive<Record<'plex' | 'jellyfin' | 'emby' | 'silo', boolean>>({
  plex: false,
  jellyfin: false,
  emby: false,
  silo: false,
})

function cancelAddServer(type: 'plex' | 'jellyfin' | 'emby' | 'silo') {
  newServerState[type] = freshNewServerState()
  addFormOpen[type] = false
}

// "Sign in with Plex" in the "Add another Plex server" form: fill it in and test it.
function onNewPlexSignedIn(v: { url: string; token: string; name: string }) {
  const state = newServerState.plex
  state.url = v.url
  state.credential = v.token
  if (!state.name && v.name) state.name = v.name
  testNewServer('plex')
}

async function testNewServer(type: 'plex' | 'jellyfin' | 'emby' | 'silo') {
  const state = newServerState[type]
  state.testing = true
  state.testResult = null
  try {
    state.testResult = await testConnectionRequest(type, state.url, state.credential, undefined, state.pin)
  } catch {
    state.testResult = { ok: false, message: '✗ Could not connect' }
  } finally {
    state.testing = false
  }
  // A server that tests fine is added straight away: a tested-but-not-added
  // form was easy to leave open, and the page Save silently left it out.
  const result = state.testResult
  if (result?.ok && state.url.trim() && state.credential) {
    const id = mediaServerId(type, state.url)
    addServer(type)
    testResults[id] = result
  }
}

// A stable hash of the (normalized) URL, not Date.now() -- `mediaServers[].id`
// is referenced by value elsewhere (movie_cache/tv_cache.server_id,
// LibraryGroupMember.serverId, Quirk #57/#62/#64), so removing and re-adding
// the *same* server must keep producing the *same* id, or every existing
// Library Group link silently orphans (the server_id it points at no longer
// resolves to any configured server, and nothing ever surfaced that as an
// error -- see CLAUDE.md Quirk #70, found live by the user re-adding
// Jellyfin after the earlier data-loss incident, Quirk #64's last bullet).
// FNV-1a is deliberately simple/dependency-free -- this only needs to be a
// stable, short, URL-safe fingerprint, not cryptographically strong.
function addServer(type: 'plex' | 'jellyfin' | 'emby' | 'silo') {
  const state = newServerState[type]
  const id = mediaServerId(type, state.url)
  const entry: MediaServerEntry = {
    id,
    type,
    name: state.name.trim() || undefined,
    url: state.url.trim(),
    enabled: true,
  }
  if (type === 'plex') entry.token = state.credential
  else entry.apiKey = state.credential
  if (type === 'silo' && state.pin) entry.pin = state.pin
  servers.value = [...servers.value, entry]
  newServerState[type] = freshNewServerState()
  addFormOpen[type] = false
}

const REMOVE_WARNING =
  'Its libraries will be unlinked from every library group, and once you click Save ' +
  "Simposter will delete all of this server's cached posters, logos, backdrops and " +
  'scan data. History and your saved poster files are kept.'

// Drop every reference a library group holds to a removed server -- its
// members, a "show posters from" preference pointing at it, and any Media
// Mirror source/target -- so nothing is left pointing at a server that no
// longer exists (which would otherwise surface as broken chips). Store-bound,
// so it's saved by the same Save click as the removal itself.
function stripServerFromGroups(id: string) {
  settingsStore.libraryGroups.value = settingsStore.libraryGroups.value.map(g => {
    const mirror = g.mirror
      ? {
          ...g.mirror,
          targetServerIds: (g.mirror.targetServerIds || []).filter(t => t !== id),
          ...(g.mirror.sourceServerId === id ? { sourceServerId: null, enabled: false } : {}),
        }
      : g.mirror
    return {
      ...g,
      members: g.members.filter(m => m.serverId !== id),
      preferredServerId: g.preferredServerId === id ? null : g.preferredServerId,
      mirror,
    }
  })
}

function confirmRemoveServer(name: string) {
  return confirmDialog({
    title: `Remove ${name}?`,
    message: REMOVE_WARNING,
    confirmLabel: 'Remove',
    danger: true,
  })
}

async function removeServer(id: string) {
  const server = servers.value.find(s => s.id === id)
  const name = server?.name || typeLabel(server?.type || '')
  if (server?.url && !(await confirmRemoveServer(name))) return
  servers.value = servers.value.filter(s => s.id !== id)
  delete testResults[id]
  stripServerFromGroups(id)
  emit('server-removed', id)
}

async function removePrimaryPlex() {
  // A still-blank, never-configured form: just collapse it, nothing to purge.
  if (!primaryPlexConfigured.value) {
    cancelPrimaryPlex()
    return
  }
  const name = primaryPlexEntry.value?.name || 'Plex'
  if (!(await confirmRemoveServer(name))) return
  cancelPrimaryPlex()
  stripServerFromGroups('plex-1')
  emit('primary-plex-removed')
  emit('server-removed', 'plex-1')
}

// Saving now goes through the same shared save() every other Settings tab
// already uses (see the props docstring above for why Plex specifically
// needs this rather than the standalone settingsStore.save() this button
// used before) -- mediaServers/automation.preferredPosterServer are bound
// straight to the store either way, so they're included in this save
// exactly as they were in the old standalone one.
</script>

<style scoped>
/* Matches the established Settings-tab conventions (see CleanupTab.vue/
   LibrariesTab.vue) rather than inventing a new visual language -- plain
   `button` + .primary/.secondary/.danger modifiers, and the same
   rgba(255,255,255,0.04)-background input/select treatment, so this tab
   doesn't look like a different app bolted on. See CLAUDE.md Quirk #60's
   follow-up note. */
.media-servers-tab {
  padding: 20px;
  /* Back to the same 1600px other grid-using Settings tabs (Libraries) use --
     a plain 900px single column (tried first) fixed the "fields stretched
     too wide" complaint but then left a large, genuinely wasted blank strip
     on the right of any normal-width screen (the user's own follow-up
     report, with a screenshot). The 2-column .server-groups-grid below is
     what actually uses this width now, instead of the page container doing
     it by simply being wide. */
  max-width: 1600px;
}

.server-groups-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr));
  gap: 20px;
  margin-bottom: 0;
}
.section .server-list:last-child { margin-bottom: 0; }

.server-groups-grid .section {
  margin-bottom: 0;
}
.area-head {
  margin: 8px 0 12px;
}
.area-head .hint { margin-bottom: 0; }
h3.area-title {
  font-size: var(--fs-meta);
  font-weight: 700;
  color: var(--text-secondary);
  margin: 0 0 4px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.optional-tag {
  font-size: var(--fs-caption);
  letter-spacing: 0.04em;
  text-transform: none;
  font-weight: 600;
  padding: 1px 7px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.07);
  color: var(--text-secondary);
}
@media (max-width: 900px) {
  .server-groups-grid { grid-template-columns: minmax(0, 1fr); }
}

h2 {
  margin-top: 0;
  margin-bottom: 24px;
  color: var(--text-primary);
  font-size: var(--fs-page);
}

h3 {
  margin-top: 0;
  margin-bottom: 16px;
  color: var(--text-secondary);
  font-size: var(--fs-title);
}

.reentry-hint {
  margin: 4px 0 0;
  font-size: var(--fs-meta);
  color: #f5a524;
}

.hint {
  color: var(--text-secondary);
  font-size: var(--fs-small);
  margin-bottom: 16px;
}

.empty-state {
  color: var(--text-secondary);
  font-style: italic;
  margin: 0 0 16px 0;
}

.poster-api-text {
  color: var(--text-muted);
  font-size: var(--fs-body);
  margin: 0 0 12px;
  line-height: 1.5;
}
.poster-api-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.poster-api-link {
  margin-left: 16px;
  color: var(--accent, #3dd6b7);
  font-size: var(--fs-body);
}

.section {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 24px;
  transition: border-color 0.2s, background 0.2s;
}

.section-unsaved {
  border-color: rgba(255, 193, 7, 0.5);
  background: rgba(255, 193, 7, 0.05);
}

.section h3 {
  margin-top: 0;
  margin-bottom: 16px;
  color: var(--text-secondary);
  font-size: var(--fs-title);
}

.server-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 20px;
}

.server-card {
  /* Matches LibrariesTab.vue's .library-card exactly (subtle nested border +
     accent-on-hover) rather than the .section's own full-strength
     var(--border) -- two full-strength borders stacked (section, then card)
     read as visually heavier/boxier than the rest of the app's nested-card
     convention. */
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

.server-card-row:last-child {
  margin-bottom: 0;
}

.server-type-badge {
  font-size: var(--fs-caption);
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 6px;
  white-space: nowrap;
  background: rgba(255, 255, 255, 0.06);
  color: var(--text-primary);
}

.server-type-badge.plex { background: rgba(229, 160, 13, 0.15); color: #e5a00d; }
.server-type-badge.jellyfin { background: rgba(170, 92, 195, 0.15); color: #aa5cc3; }
.server-type-badge.emby { background: rgba(82, 181, 75, 0.15); color: #52b54b; }
.server-type-badge.silo { background: rgba(79, 143, 214, 0.15); color: #4f8fd6; }

.coming-soon-badge {
  margin-left: 8px;
  padding: 2px 8px;
  border-radius: 6px;
  font-size: var(--fs-caption);
  font-weight: 600;
  vertical-align: middle;
  background: rgba(255, 255, 255, 0.08);
  color: var(--text-secondary, #9aa4b2);
}
.testing-badge {
  background: rgba(229, 160, 13, 0.15);
  color: #e5a00d;
}

.primary-badge {
  font-size: var(--fs-caption);
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 6px;
  letter-spacing: 0.5px;
  white-space: nowrap;
  background: rgba(255, 255, 255, 0.06);
  color: var(--text-secondary);
}

.server-name-input,
.server-url-input,
.server-credential-input,
.server-type-select {
  flex: 1;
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

.scan-hint {
  color: var(--text-secondary);
  font-size: var(--fs-meta);
  margin: 4px 0 0 0;
}

.silo-shared-hint { color: #e5a00d; }

.pin-hint {
  margin: 0;
  flex: 1;
  min-width: 180px;
}

/* Bottom row for the "Remove Server" action -- deliberately separated from
   the Test Connection row above (which used to also hold a red ✕ icon
   right next to it, ambiguous and easy to misread as part of testing the
   connection -- the user's own word was "confusing"). A right-aligned
   footer row with a plain text button reads as a distinct, deliberate,
   lower-prominence action instead. */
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

/* Collapsed resting state -- a plain small button, matching LibrariesTab.vue's
   own "+ Add" convention, instead of the form's three text fields always
   sitting open underneath every section regardless of whether the user is
   adding anything right now (the user's own direct ask: "dont add all the
   textboxes, just a plus button that makes those items appear"). */
.add-server-toggle {
  width: 100%;
}

/* Vue's scoped styles don't cross component boundaries -- .secondary-small
   is only ever actually defined in LibrariesTab.vue's own scoped styles
   (see Quirk #86, which fixed this exact gap in LinkedServerLibraries.vue).
   Defined locally here too now that this file uses the class for the first
   time, rather than letting the same silent-failure bug happen a third
   time. */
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

.add-server-form {
  /* Same nested-card shape as .server-card above (a dashed border was the
     one pattern in this app associated with drag-and-drop upload zones
     elsewhere, not "an always-visible form" -- borrowing it here read as a
     different kind of control than it actually is). */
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
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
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

.save-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

button {
  padding: 10px 20px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-body);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  white-space: nowrap;
}

button:hover:not(:disabled) {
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

button.secondary {
  background: rgba(255, 255, 255, 0.06);
}

button.danger {
  background: rgba(240, 93, 123, 0.12);
  border-color: rgba(240, 93, 123, 0.4);
  color: #f05d7b;
}

button.danger:hover:not(:disabled) {
  background: rgba(240, 93, 123, 0.22);
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
/* v1.9.85: a server folds to one line */
.server-card-summary { display: flex; align-items: center; gap: 10px; min-height: 30px; }
.server-card-summary + * { margin-top: 12px; }
.server-summary-name { font-weight: 600; font-size: var(--fs-small); color: var(--text-primary); white-space: nowrap; }
.server-summary-host { flex: 1; min-width: 0; font-size: var(--fs-meta); color: var(--text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.server-off-chip { font-size: var(--fs-caption); font-weight: 600; padding: 2px 7px; border-radius: 6px; background: rgba(255, 255, 255, 0.06); color: var(--text-secondary); }
.card-edit-toggle { margin-left: auto; padding: 4px 12px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-meta); cursor: pointer; }
.card-edit-toggle:hover { border-color: var(--accent); }

.ms-block { margin-top: 20px; }
.ms-block + .ms-block { margin-top: 32px; }
.arr-block { margin-bottom: 24px; }
.ms-block-title { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; margin: 0 0 10px; font-size: var(--fs-title); color: var(--text-primary); }
.ms-block-what { font-size: var(--fs-meta); font-weight: 400; color: var(--text-secondary); }
.add-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 12px; }
.add-bar-label { font-size: var(--fs-small); color: var(--text-secondary); margin-right: 4px; }
.silo-thumb-toggle { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-small); color: var(--text-primary); cursor: pointer; white-space: nowrap; }
.silo-thumb-toggle input { width: auto; margin: 0; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .reentry-hint { color: color-mix(in srgb, #f5a524 55%, black); }
:root[data-theme='light'] .poster-api-link { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .server-type-badge.plex { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .server-type-badge.jellyfin { color: var(--text-secondary); }
:root[data-theme='light'] .server-type-badge.emby { color: var(--text-secondary); }
:root[data-theme='light'] .server-type-badge.silo { color: color-mix(in srgb, #4f8fd6 55%, black); }
:root[data-theme='light'] .testing-badge { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .test-result-inline.ok { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .silo-shared-hint { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .remove-btn-text { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] .icon-btn:hover { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] button.danger { color: color-mix(in srgb, #f05d7b 55%, black); }
</style>
