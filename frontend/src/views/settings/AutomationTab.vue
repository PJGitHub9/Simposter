<script setup lang="ts">
import SettingsCard from '@/components/settings/SettingsCard.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import { templateLabel } from '@/services/templateNames'
import { computed, onMounted, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { copyToClipboard } from '@/services/clipboard'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { useServerKinds } from '@/composables/useServerKinds'

interface Preset {
  id: string
  name: string
}

const props = defineProps<{
  webhookAutoSend: boolean
  webhookAutoLabels: string
  webhookAlwaysRegenerateSeason: boolean
  webhookSecret: string
  existingContentMode: 'resend' | 'regenerate'
  retryUntilTemplateMet: boolean
  retryIntervalHours: number
  retryMaxAttempts: number
  reuseCachedPosterDays: number
  unsavedChanges: boolean
  automationChanged?: boolean
}>()

const emit = defineEmits<{
  'update:webhookAutoSend': [value: boolean]
  'update:webhookAutoLabels': [value: string]
  'update:webhookAlwaysRegenerateSeason': [value: boolean]
  'update:webhookSecret': [value: string]
  'update:existingContentMode': [value: 'resend' | 'regenerate']
  'update:reuseCachedPosterDays': [value: number]
  'save': []
}>()

const localWebhookAutoSend = computed({
  get: () => props.webhookAutoSend,
  set: (val) => emit('update:webhookAutoSend', val)
})

const localWebhookAutoLabels = computed({
  get: () => props.webhookAutoLabels,
  set: (val) => emit('update:webhookAutoLabels', val)
})

const localReuseCachedPosterDays = computed({
  get: () => props.reuseCachedPosterDays,
  set: (val) => emit('update:reuseCachedPosterDays', val)
})

const localWebhookAlwaysRegenerateSeason = computed({
  get: () => props.webhookAlwaysRegenerateSeason,
  set: (val) => emit('update:webhookAlwaysRegenerateSeason', val)
})

const localWebhookSecret = computed({
  get: () => props.webhookSecret,
  set: (val) => emit('update:webhookSecret', val)
})

const localExistingContentMode = computed({
  get: () => props.existingContentMode,
  set: (val) => emit('update:existingContentMode', val)
})

// --- Webhook URL Generator ---
// Self-contained: fetches its own preset list, no data from other tabs needed.
const apiBase = getApiBase()
const availablePresets = ref<Record<string, any>>({})

const fetchPresets = async () => {
  try {
    const res = await fetch(`${apiBase}/api/presets`)
    if (res.ok) {
      availablePresets.value = await res.json()
    }
  } catch (e) {
    console.error('Failed to fetch designs:', e)
  }
}

onMounted(() => {
  fetchPresets()
})

const webhookType = ref<'radarr' | 'sonarr' | 'tautulli' | 'jellyfin'>('radarr')
// 'universal' was never a real template_id (backend/templates/universal.py
// is a shared rendering-utility module, not a template -- the two real ids
// are 'uniformlogo' and 'kometa') -- with no option matching this default,
// the Template <select> below rendered permanently blank until the user
// touched it themselves. Defaults to 'uniformlogo' now, the only template
// that ever makes sense here: Radarr/Sonarr/Tautulli webhooks always
// generate movie/TV posters, never collections, so 'kometa' (collections-
// only, per this app's own Testing Checklist precedent for the Retry Queue
// picker) is excluded from webhookTemplates below rather than offered.
const webhookTemplate = ref('uniformlogo')
// '' (v1.9.89): each library's design preset (Settings → Library groups) draws the poster.
const webhookPreset = ref('')
const webhookIncludeSeasons = ref(true)
const webhookEventTypes = ref('added,watched')
const copiedWebhook = ref(false)

// The webhook's target is a Library Group (Settings -> Library groups), not an
// individual server library: a group's whole point is "these libraries are
// the same content", so a webhook for it looks the item up across the
// group's libraries and delivers the poster to every one of them (see
// _resolve_webhook_target()'s group_id handling in webhooks.py). '' = no
// group -- the backend's default lookup (Plex's libraries when Plex is
// configured, otherwise every Jellyfin/Emby library in your groups).
// Tautulli handles both media types in one webhook, so it isn't offered a
// picker here.
const settingsStore = useSettingsStore()
const { hasPlex, hasJellyfin } = useServerKinds()
const webhookGroupId = ref('')

interface WebhookGroupOption {
  id: string
  label: string
  destinations: string[]
}
const webhookGroupOptions = computed((): WebhookGroupOption[] => {
  const mediaType = webhookType.value === 'sonarr' ? 'tv' : 'movie'
  return settingsStore.libraryGroups.value
    .filter(g => g.mediaType === mediaType && g.members.length > 0)
    .map(g => ({
      id: g.id,
      label: g.name || g.members[0]?.libraryName || g.id,
      destinations: g.members.map(m =>
        `${mediaServerLabel(m.serverId, settingsStore.mediaServers.value)}: ${m.libraryName || m.libraryId}`
      ),
    }))
})
const selectedWebhookGroup = computed(() =>
  webhookGroupOptions.value.find(o => o.id === webhookGroupId.value)
)
// A group picked for Radarr doesn't exist under Sonarr (and vice versa).
// v1.9.140: a webhook is for one library, so the first library is picked
// (no "All libraries" choice while there are libraries).
watch([webhookType, webhookGroupOptions], () => {
  if (!webhookGroupOptions.value.some(o => o.id === webhookGroupId.value)) {
    webhookGroupId.value = webhookGroupOptions.value[0]?.id || ''
  }
}, { immediate: true })


const webhookTemplates = computed(() => {
  return Object.keys(availablePresets.value).filter(t => t !== 'kometa')
})
// availablePresets loads asynchronously (onMounted fetch) -- once the real
// list is in, make sure webhookTemplate actually points at something valid
// rather than staying on its initial default if that default ever drifts.
watch(webhookTemplates, (templates) => {
  if (templates.length > 0 && !templates.includes(webhookTemplate.value)) {
    webhookTemplate.value = templates.includes('uniformlogo') ? 'uniformlogo' : templates[0]!
  }
}, { immediate: true })

const webhookPresets = computed((): Preset[] => {
  const templateData = availablePresets.value[webhookTemplate.value]
  if (!templateData) return []
  const presets = (templateData as any).presets
  return Array.isArray(presets) ? presets : []
})

const generatedWebhookUrl = computed(() => {
  const baseUrl = window.location.origin.replace(':5173', ':8003') // Replace frontend port with API port
  // ?group_id=<id> (v1.9.141), the same address Settings -> Connections
  // makes, so Simposter recognises it there and renaming the library keeps it.
  let extraSuffix = ''
  const g = selectedWebhookGroup.value
  if (g) extraSuffix = `group_id=${encodeURIComponent(g.id)}`
  // Radarr/Sonarr webhooks are per library only (v1.9.142): no library, no address.
  if ((webhookType.value === 'radarr' || webhookType.value === 'sonarr') && !g) return ''

  const path = webhookPreset.value ? `/${webhookTemplate.value}/${webhookPreset.value}` : ''
  if (webhookType.value === 'radarr') {
    const base = `${baseUrl}/api/webhook/radarr${path}`
    return extraSuffix ? `${base}?${extraSuffix}` : base
  } else if (webhookType.value === 'sonarr') {
    const base = `${baseUrl}/api/webhook/sonarr${path}?include_seasons=${webhookIncludeSeasons.value}`
    return extraSuffix ? `${base}&${extraSuffix}` : base
  } else if (webhookType.value === 'tautulli') {
    const preset = webhookPreset.value ? `template_id=${webhookTemplate.value}&preset_id=${webhookPreset.value}&` : ''
    return `${baseUrl}/api/webhook/tautulli?${preset}event_types=${webhookEventTypes.value}`
  } else if (webhookType.value === 'jellyfin') {
    // v2.1.0-beta.9: spoiler blur only, so no preset or library.
    return `${baseUrl}/api/webhook/jellyfin`
  }
  return ''
})

const copyWebhookUrl = async () => {
  const ok = await copyToClipboard(generatedWebhookUrl.value)
  if (!ok) return
  copiedWebhook.value = true
  setTimeout(() => {
    copiedWebhook.value = false
  }, 2000)
}

const tautulliHeaders = JSON.stringify({ "Content-Type": "application/json" }, null, 2)

const tautulliJsonData = JSON.stringify({
  event: "{action}",
  media_type: "{media_type}",
  title: "{title}",
  year: "{year}",
  rating_key: "{rating_key}",
  tmdb_id: "{tmdb_id}",
  tvdb_id: "{thetvdb_id}"
}, null, 2)

const webhookInstructions = computed(() => {
  if (webhookType.value === 'radarr') {
    return 'In Radarr: Settings → Connect → Webhook. Set URL above, triggers: "On Import" and "On Upgrade"'
  } else if (webhookType.value === 'sonarr') {
    return 'In Sonarr: Settings → Connect → Webhook. Set URL above, triggers: "On Import Complete"'
  } else if (webhookType.value === 'tautulli') {
    return 'In Tautulli: Settings → Notification Agents → Add Webhook. Trigger: "Recently Added". Use the JSON headers and data below.'
  } else if (webhookType.value === 'jellyfin') {
    return 'For spoiler blur only. In Jellyfin: Dashboard → Plugins → Webhook → Add Generic Destination. Paste the URL above and set it up as below.'
  }
  return ''
})
</script>

<template>
  <div class="tab-content">
    <SettingsCard title="When a title arrives" :unsaved="automationChanged">
      <template #default>
        <p class="card-note">Radarr and Sonarr tell Simposter about it with a webhook. Set that up on each <router-link to="/settings?tab=libraries">library group</router-link>, step 2.</p>
        <SettingsRow label="Send webhook posters to your media servers" help="Off: the poster is only made and saved.">
          <template #default="{ id }"><input :id="id" v-model="localWebhookAutoSend" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Always regenerate season posters" help="Off: seasons that already have a Simposter poster are skipped.">
          <template #default="{ id }"><input :id="id" v-model="localWebhookAlwaysRegenerateSeason" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Webhook secret" advanced :changed="!!localWebhookSecret" help="Optional. Rejects webhook calls that don't carry it."
          more="Add it to each app's webhook URL: ?secret=your-secret, or &amp;secret=your-secret if the URL already has a ?. An X-Webhook-Secret header also works.">
          <template #default="{ id }"><input :id="id" v-model="localWebhookSecret" type="password" placeholder="Blank: accept any request" autocomplete="new-password" /></template>
        </SettingsRow>
        <SettingsRow label="Make a webhook URL by hand" group wide advanced help="For Tautulli, Jellyfin, or a Radarr or Sonarr you set up yourself.">
          <details class="fold">
            <summary><span class="fold-name">Webhook URL builder</span></summary>
            <div class="fold-body">
      <div class="webhook-generator">
        <div class="webhook-config-grid">
          <label>
            <span class="label-text">Webhook Type</span>
            <select v-model="webhookType">
              <option value="radarr">Radarr (Movies)</option>
              <option value="sonarr">Sonarr (TV Shows)</option>
              <option v-if="hasPlex || webhookType === 'tautulli'" value="tautulli">Tautulli (Plex)</option>
              <option v-if="hasJellyfin || webhookType === 'jellyfin'" value="jellyfin">Jellyfin (spoiler blur)</option>
            </select>
          </label>

          <label v-if="webhookPreset && webhookType !== 'jellyfin'">
            <span class="label-text">Template</span>
            <!-- Only ever offered as a real choice once a 2nd non-Kometa
                 template exists -- today there's exactly one (uniformlogo),
                 so a one-item dropdown would just be clutter with nothing
                 to actually choose. -->
            <select v-if="webhookTemplates.length > 1" v-model="webhookTemplate">
              <option v-for="template in webhookTemplates" :key="template" :value="template">
                {{ templateLabel(template) }}
              </option>
            </select>
            <div v-else class="webhook-static-field">{{ templateLabel(webhookTemplate) }}</div>
          </label>

          <label v-if="webhookType !== 'jellyfin'">
            <span class="label-text">Design</span>
            <select v-model="webhookPreset">
              <option value="">Each library's design (recommended)</option>
              <option v-for="preset in webhookPresets" :key="preset.id" :value="preset.id">
                {{ preset.name }} (only for libraries without one)
              </option>
            </select>
            <span class="help-text">Each title is drawn with its library's design (Settings → Library groups), or a rule's design for its label or tag. Make one webhook for each library.</span>
          </label>

          <!-- Radarr/Sonarr only -- Tautulli covers both media types in one
               webhook, so a single group picker doesn't map to it. -->
          <label v-if="webhookType === 'radarr' || webhookType === 'sonarr'">
            <span class="label-text">Library</span>
            <select v-model="webhookGroupId" :disabled="!webhookGroupOptions.length">
              <option v-if="!webhookGroupOptions.length" value="">No {{ webhookType === 'radarr' ? 'movie' : 'TV' }} library yet</option>
              <option v-for="g in webhookGroupOptions" :key="g.id" :value="g.id">{{ g.label }}</option>
            </select>
            <span v-if="webhookGroupOptions.length" class="help-text" title="Libraries are managed in Settings → Library groups.">Posters go to every server in this library.</span>
            <span v-else class="help-text">Add a {{ webhookType === 'radarr' ? 'movie' : 'TV' }} library in Settings → Library groups first. Each webhook is for one library.</span>
          </label>

          <div v-if="(webhookType === 'radarr' || webhookType === 'sonarr') && selectedWebhookGroup" class="webhook-cross-server-note">
            <strong>Delivers to:</strong> {{ selectedWebhookGroup.destinations.join(', ') }}
          </div>

          <!-- Sonarr-specific option -->
          <label v-if="webhookType === 'sonarr'" class="checkbox-label">
            <input type="checkbox" v-model="webhookIncludeSeasons" />
            <span>Generate season posters (not just series)</span>
          </label>

          <!-- Tautulli-specific option -->
          <label v-if="webhookType === 'tautulli'">
            <span class="label-text">Event Types</span>
            <input
              v-model="webhookEventTypes"
              type="text"
              placeholder="added,watched,updated"
            />
            <span class="help-text">Comma-separated: added, watched, updated</span>
          </label>
        </div>

        <div class="webhook-url-output">
          <label>
            <span class="label-text">Generated Webhook URL</span>
            <div class="url-with-copy">
              <input
                :value="generatedWebhookUrl"
                readonly
                class="webhook-url-input"
              />
              <button @click="copyWebhookUrl" class="btn" type="button" :disabled="!generatedWebhookUrl">
                {{ copiedWebhook ? '✓ Copied!' : 'Copy' }}
              </button>
            </div>
          </label>

          <div class="webhook-instructions">
            <strong>Where to paste it:</strong>
            <p>{{ webhookInstructions }}</p>
          </div>

          <!-- Jellyfin Webhook plugin (v2.1.0-beta.9, spoiler blur) -->
          <div v-if="webhookType === 'jellyfin'" class="tautulli-config">
            <div class="config-block">
              <span class="config-label">Notification Type</span>
              <div class="config-value">Playback Stop and User Data Saved</div>
            </div>
            <div class="config-block">
              <span class="config-label">Item Type</span>
              <div class="config-value">Episodes</div>
            </div>
            <div class="config-block">
              <span class="config-label">Send All Properties</span>
              <div class="config-value">On (no template needed)</div>
            </div>
            <div class="config-block">
              <span class="config-label">Webhook Secret</span>
              <div class="config-value">If you set one, add a request header X-Webhook-Secret with it</div>
            </div>
          </div>

          <!-- Tautulli JSON config -->
          <div v-if="webhookType === 'tautulli'" class="tautulli-config">
            <div class="config-block">
              <span class="config-label">Trigger</span>
              <div class="config-value">Recently Added</div>
            </div>
            <div class="config-block">
              <span class="config-label">JSON Headers</span>
              <pre class="config-code">{{ tautulliHeaders }}</pre>
            </div>
            <div class="config-block">
              <span class="config-label">JSON Data</span>
              <pre class="config-code">{{ tautulliJsonData }}</pre>
            </div>
          </div>
        </div>
      </div>
            </div>
          </details>
        </SettingsRow>
      </template>
    </SettingsCard>

    <SettingsCard title="When it already has a poster" :unsaved="automationChanged">
      <SettingsRow label="If Simposter made its poster before" help="For webhooks and scans. Resend keeps a poster you made by hand only if it used the title's current design and that design has no overlays.">
        <template #default="{ id }">
          <select :id="id" v-model="localExistingContentMode">
            <option value="regenerate">Regenerate: make a new one</option>
            <option value="resend">Resend the last one</option>
          </select>
        </template>
      </SettingsRow>
      <SettingsRow label="Reuse a recent poster for (days, 0 = off)" advanced :changed="localReuseCachedPosterDays !== 0"
        help='A "new" title that got a poster this recently gets that poster again, not a fresh one.'
        more="Radarr/Sonarr re-grabbing a file can make the server re-add a title under a new id, which looks like a new item. Manual sends always render fresh.">
        <template #default="{ id }"><input :id="id" v-model.number="localReuseCachedPosterDays" type="number" min="0" max="365" step="1" /></template>
      </SettingsRow>
    </SettingsCard>

    <SettingsCard title="When its art isn't there yet" description="Say a design needs a logo and there is none yet. Those titles are in Activity, Waiting for art.">
      <SettingsRow label="Retry titles waiting for art" group :help="retryUntilTemplateMet ? `On, every ${retryIntervalHours} hour${retryIntervalHours === 1 ? '' : 's'}${retryMaxAttempts ? `, up to ${retryMaxAttempts} times` : ''}.` : 'Off.'" more="Tries again until the design can be made. A manual send stops retries for that title.">
        <router-link to="/system/tasks">Change in Tasks</router-link>
      </SettingsRow>
    </SettingsCard>
  </div>
</template>

<style scoped>
.card-note { margin: 0 0 var(--space-2); font-size: var(--fs-small); color: var(--text-secondary); }
.webhook-static-field {
  width: 100%;
  max-width: 400px;
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.02);
  color: var(--text-muted);
  font-size: var(--fs-body);
  box-sizing: border-box;
}
.webhook-generator {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.webhook-config-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 16px;
}
.webhook-cross-server-note {
  grid-column: 1 / -1;
  font-size: var(--fs-meta);
  color: var(--text-muted);
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 8px 12px;
  line-height: 1.5;
}
.webhook-cross-server-note strong {
  color: var(--text-secondary);
  font-weight: 600;
  margin-right: 6px;
}
.webhook-url-output {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.url-with-copy {
  display: flex;
  gap: 8px;
  align-items: center;
}
.webhook-url-input {
  flex: 1;
  max-width: none;
  font-family: var(--font-mono);
  font-size: var(--fs-small);
  background: rgba(255, 255, 255, 0.02);
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  color: var(--text-primary);
}
.webhook-instructions {
  padding: 12px;
  background: rgba(255, 193, 7, 0.1);
  border: 1px solid rgba(255, 193, 7, 0.3);
  border-radius: 8px;
  font-size: var(--fs-small);
  color: var(--text-secondary);
}
.webhook-instructions strong {
  color: var(--text-primary);
  display: block;
  margin-bottom: 6px;
}
.webhook-instructions p {
  margin: 0;
  line-height: 1.5;
}
.tautulli-config {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.config-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.config-label {
  font-size: var(--fs-meta);
  font-weight: 600;
  color: var(--accent-2);
}
.config-value {
  font-size: var(--fs-small);
  color: var(--text-primary);
  padding: 6px 10px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  border-radius: 6px;
}
.config-code {
  margin: 0;
  padding: 10px 12px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid var(--border);
  border-radius: 6px;
  font-size: var(--fs-meta);
  font-family: var(--font-mono);
  color: #c9d1e3;
  white-space: pre;
  overflow-x: auto;
  line-height: 1.5;
}
.webhook-generator { width: 100%; }
.webhook-generator label { display: flex; flex-direction: column; gap: 4px; }
</style>
