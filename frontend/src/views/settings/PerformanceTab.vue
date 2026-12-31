<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = defineProps<{
  concurrentRenders: number
  useOverlayCache: boolean
  unsavedChanges: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
  scanRunning: boolean
  tmdbRateLimit: number
  tvdbRateLimit: number
  memoryLimit: number
  trustedProxies: string
  performanceChanged?: boolean
  uiAnimations?: boolean
}>()

const emit = defineEmits<{
  'update:concurrentRenders': [value: number]
  'update:useOverlayCache': [value: boolean]
  'update:tmdbRateLimit': [value: number]
  'update:tvdbRateLimit': [value: number]
  'update:memoryLimit': [value: number]
  'update:trustedProxies': [value: string]
  'update:uiAnimations': [value: boolean]
  'clear-frontend-cache': []
  'clear-backend-cache': []
  'save': []
}>()

// v2.2.0 release 3: the Advanced fold opens when it holds unsaved changes,
// and stays open after a save.
const advOpen = ref(!!props.performanceChanged || !!props.changed?.rateLimits)
watch(() => !!props.performanceChanged || !!props.changed?.rateLimits, v => { if (v) advOpen.value = true })

const localUiAnimations = computed({
  get: () => !!props.uiAnimations,
  set: (val) => emit('update:uiAnimations', val)
})

const localConcurrentRenders = computed({
  get: () => props.concurrentRenders,
  set: (val) => emit('update:concurrentRenders', val)
})

const localUseOverlayCache = computed({
  get: () => props.useOverlayCache,
  set: (val) => emit('update:useOverlayCache', val)
})

const localTmdbRateLimit = computed({
  get: () => props.tmdbRateLimit,
  set: (val) => emit('update:tmdbRateLimit', val)
})

const localTvdbRateLimit = computed({
  get: () => props.tvdbRateLimit,
  set: (val) => emit('update:tvdbRateLimit', val)
})

const localMemoryLimit = computed({
  get: () => props.memoryLimit,
  set: (val) => emit('update:memoryLimit', val)
})

const localTrustedProxies = computed({
  get: () => props.trustedProxies,
  set: (val) => emit('update:trustedProxies', val)
})
</script>

<template>
  <div class="tab-content">
    <h2>Performance</h2>

    <!-- UI animations (moved here from Advanced in v1.9.136) -->
    <div :class="['section', { 'section-unsaved': changed?.animations }]">
      <h3>Animations</h3>
      <label class="checkbox-label">
        <input type="checkbox" v-model="localUiAnimations" />
        <span>UI animations</span>
      </label>
      <span class="help-text checkbox-help">Pages slide in, posters fade in one after another and lift when you point at them, windows grow into place. Things that change show it: a poster that was just replaced glows, a poster plan badge pops when it changes, a new editor preview fades in, and the Try a title table lights up the rows your ticks changed. Background jobs slide in and out of the activity tray, which pulses when one finishes (red if it failed). Messages slide away when they go and show how long they'll stay. Libraries show placeholder posters while they load. Applies to every browser once you save. Stays off if your computer is set to reduce motion.</span>
    </div>

    <!-- Cache Management -->
    <div class="section">
      <h3>Caches</h3>
      <p class="section-description">Clear them to fix display problems. They rebuild on their own.</p>

      <div class="cache-actions">
        <div class="cache-action-item">
          <div class="cache-info">
            <strong>This browser</strong>
            <p>Lists, posters and labels kept by this browser.</p>
          </div>
          <button
            @click="emit('clear-frontend-cache')"
            :disabled="scanRunning"
            class="secondary"
          >
            Clear Frontend Cache
          </button>
        </div>

        <div class="cache-action-item">
          <div class="cache-info">
            <strong>Server</strong>
            <p>Poster files and the metadata cache on the server.</p>
          </div>
          <button
            @click="emit('clear-backend-cache')"
            :disabled="scanRunning"
            class="danger"
          >
            Clear Backend Cache
          </button>
        </div>
      </div>

      <div v-if="scanRunning" class="warning-message">
        Clearing is off while a library scan runs.
      </div>
    </div>

    <!-- v2.2.0 release 3: the speed knobs fold under Advanced; the defaults suit most setups. -->
    <details class="fold adv-fold" :open="advOpen" @toggle="advOpen = ($event.target as HTMLDetailsElement).open">
      <summary>
        <span class="fold-name">Advanced: rendering and rate limits</span>
        <span class="fold-what">Overlay cache, posters at once, memory, TMDb and TVDB limits, trusted proxies</span>
      </summary>
      <div class="fold-body">
      <!-- Rendering Performance -->
      <div class="section" :class="{ 'unsaved-changes': performanceChanged }">
        <h3>Rendering</h3>

        <label class="checkbox-label">
          <input type="checkbox" v-model="localUseOverlayCache" />
          <span>Use the overlay cache</span>
        </label>
        <span class="help-text checkbox-help">
          Pre-renders each preset's effects (matte, fade, vignette): 3 to 5 times faster batches. Recommended.
        </span>

        <label>
          <span class="label-text">Posters rendered at once: {{ localConcurrentRenders }}</span>
          <input
            type="range"
            v-model.number="localConcurrentRenders"
            min="1"
            max="10"
            step="1"
          />
          <span class="help-text">In batches. Higher is faster but uses more CPU.</span>
        </label>

        <label>
          <span class="label-text">Memory limit: {{ localMemoryLimit }} MB</span>
          <input
            type="range"
            v-model.number="localMemoryLimit"
            min="512"
            max="8192"
            step="256"
          />
          <span class="help-text">For batches.</span>
        </label>
      </div>

      <!-- API rate limits + trusted proxies (merged, v1.9.10) -->
      <div :class="['section', { 'section-unsaved': changed?.rateLimits }]">
        <h3>Rate limits</h3>
        <div class="rate-grid">
        <label>
          <span class="label-text">TMDb: {{ localTmdbRateLimit }} requests per 10 s</span>
          <input
            type="range"
            v-model.number="localTmdbRateLimit"
            min="5"
            max="100"
            step="5"
          />
          <span class="help-text">Default and free tier: 40.</span>
        </label>
        <label>
          <span class="label-text">TVDB: {{ localTvdbRateLimit }} requests per 10 s</span>
          <input
            type="range"
            v-model.number="localTvdbRateLimit"
            min="5"
            max="100"
            step="5"
          />
          <span class="help-text">Default and free tier: 20.</span>
        </label>
        </div>
        <details class="fold">
          <summary>
            <span class="fold-name">Trusted proxies</span>
            <span class="fold-what">Addresses Simposter's own rate limits skip, such as your reverse proxy</span>
            <span :class="['fold-status', { on: !!localTrustedProxies.trim() }]">{{ localTrustedProxies.trim() ? 'Set' : 'None' }}</span>
          </summary>
          <div class="fold-body">
            <label>
              <span class="label-text">Trusted proxy IPs</span>
          <textarea
            v-model="localTrustedProxies"
            rows="3"
            class="trusted-proxies-input"
            placeholder="10.50.49.4
  172.17.0.0/16"
          ></textarea>
              <span class="help-text" title="Simposter sees everyone behind a reverse proxy as one client, so pages that refresh on their own (like Logs) can hit a limit meant for one tab. The rate-limit warnings in the log name the address.">One per line or comma-separated: IPs ("10.50.49.4") or ranges ("172.17.0.0/16"). Blank: limit every client.</span>
            </label>
          </div>
        </details>
      </div>

      </div>
    </details>

    <div class="actions">
      <button @click="emit('save')" class="primary" :disabled="!unsavedChanges">
        {{ unsavedChanges ? 'Save Changes' : 'No Changes' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.adv-fold { margin-top: 4px; }
.tab-content {
  padding: 20px;
  max-width: 1600px;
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

h4 {
  margin-top: 0;
  margin-bottom: 12px;
  color: var(--text-secondary);
  font-size: var(--fs-lead);
}

.section {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 20px;
  transition: background-color 0.3s ease, border-color 0.3s ease;
}

.section.unsaved-changes {
  background: rgba(255, 200, 0, 0.08);
  border-color: rgba(255, 200, 0, 0.4);
}

.section-description {
  color: var(--text-muted);
  font-size: var(--fs-small);
  margin: -8px 0 16px 0;
  line-height: 1.5;
}

label {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 16px;
}

.label-text {
  font-weight: 500;
  color: var(--text-primary);
  font-size: var(--fs-body);
}

.help-text {
  font-size: var(--fs-meta);
  color: var(--text-muted);
  margin-top: -4px;
}

.checkbox-label {
  flex-direction: row;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
  cursor: pointer;
}

.checkbox-label input[type="checkbox"] {
  width: auto;
  cursor: pointer;
}

.checkbox-label span {
  font-weight: 500;
  color: var(--text-primary);
}

.checkbox-help {
  margin-left: 24px;
  margin-top: -12px;
}

.trusted-proxies-input {
  width: 100%;
  max-width: 400px;
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-body);
  font-family: inherit;
  resize: vertical;
}

input[type="range"] {
  width: 100%;
  max-width: 400px;
  height: 6px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 3px;
  outline: none;
}

input[type="range"]::-webkit-slider-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--accent);
  cursor: pointer;
}

input[type="range"]::-moz-range-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--accent);
  cursor: pointer;
  border: none;
}

.cache-actions {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.cache-action-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid var(--border);
  border-radius: 8px;
}

.cache-info {
  flex: 1;
}

.cache-info strong {
  display: block;
  color: var(--text-primary);
  font-size: var(--fs-body);
  margin-bottom: 4px;
}

.cache-info p {
  color: var(--text-muted);
  font-size: var(--fs-small);
  margin: 0;
}

.warning-message {
  padding: 12px;
  background: rgba(255, 200, 0, 0.1);
  border: 1px solid rgba(255, 200, 0, 0.3);
  border-radius: 8px;
  color: #ffb000;
  font-size: var(--fs-body);
  margin-top: 16px;
}

.actions {
  display: flex;
  gap: 12px;
  padding-top: 20px;
  border-top: 1px solid var(--border);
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
  background: rgba(255, 0, 0, 0.1);
  border-color: rgba(255, 0, 0, 0.3);
  color: #ff6b6b;
}

button.danger:hover:not(:disabled) {
  background: rgba(255, 0, 0, 0.2);
  border-color: #ff6b6b;
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Yellow highlight for a section with unsaved changes (flags from SettingsView.vue). */
.section.section-unsaved {
  background: rgba(255, 200, 0, 0.08);
  border-color: rgba(255, 200, 0, 0.4);
}
.rate-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 0 24px; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .warning-message { color: color-mix(in srgb, #ffb000 55%, black); }
:root[data-theme='light'] button.danger { color: color-mix(in srgb, #ff6b6b 55%, black); }
</style>
