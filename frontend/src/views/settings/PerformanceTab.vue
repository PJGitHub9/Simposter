<script setup lang="ts">
import SettingsCard from '@/components/settings/SettingsCard.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { computed } from 'vue'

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
  // Which Settings section this instance is in.
  part: 'general' | 'sources' | 'security'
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
    <template v-if="part === 'general'">
      <SettingsCard title="Animations" :unsaved="changed?.animations">
        <SettingsRow label="UI animations" help="Pages slide in, posters fade in and things that change light up. Applies to every browser once you save."
          more="Posters lift when you point at them, windows grow into place, a poster that was just replaced glows, a poster plan badge pops when it changes, a new editor preview fades in, and the Try a title table lights up the rows your ticks changed. Background jobs slide in and out of the activity tray, which pulses when one finishes (red if it failed). Messages slide away when they go and show how long they'll stay. Libraries show placeholder posters while they load. Stays off if your computer is set to reduce motion.">
          <template #default="{ id }"><input :id="id" v-model="localUiAnimations" type="checkbox" role="switch" /></template>
        </SettingsRow>
      </SettingsCard>

      <SettingsCard title="Advanced" :unsaved="performanceChanged">
        <SettingsRow label="Use the overlay cache" advanced :changed="!useOverlayCache" help="Pre-renders each design's effects (matte, fade, vignette): 3 to 5 times faster batches. Recommended.">
          <template #default="{ id }"><input :id="id" v-model="localUseOverlayCache" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <SettingsRow label="Posters rendered at once" advanced :changed="concurrentRenders !== 2" help="In batches. Higher is faster but uses more CPU.">
          <template #default="{ id }"><input :id="id" v-model.number="localConcurrentRenders" type="range" min="1" max="10" step="1" /><output>{{ localConcurrentRenders }}</output></template>
        </SettingsRow>
        <SettingsRow label="Memory limit" advanced :changed="memoryLimit !== 2048" help="For batches.">
          <template #default="{ id }"><input :id="id" v-model.number="localMemoryLimit" type="range" min="512" max="8192" step="256" /><output>{{ localMemoryLimit }} MB</output></template>
        </SettingsRow>
        <SettingsRow label="Clear this browser's cache" group advanced help="Lists, posters and labels kept by this browser. Clear it to fix display problems; it rebuilds on its own.">
          <UiButton :disabled="scanRunning" @click="emit('clear-frontend-cache')">Clear frontend cache</UiButton>
        </SettingsRow>
        <SettingsRow label="Clear the server cache" group advanced help="Poster files and the metadata cache on the server. Off while a library scan runs.">
          <UiButton variant="danger" :disabled="scanRunning" @click="emit('clear-backend-cache')">Clear backend cache</UiButton>
        </SettingsRow>
      </SettingsCard>
    </template>

    <SettingsCard v-if="part === 'sources'" title="Rate limits" :unsaved="changed?.rateLimits">
      <SettingsRow label="TMDb requests per 10 seconds" advanced :changed="tmdbRateLimit !== 40" help="Default and free tier: 40.">
        <template #default="{ id }"><input :id="id" v-model.number="localTmdbRateLimit" type="range" min="5" max="100" step="5" /><output>{{ localTmdbRateLimit }}</output></template>
      </SettingsRow>
      <SettingsRow label="TVDB requests per 10 seconds" advanced :changed="tvdbRateLimit !== 20" help="Default and free tier: 20.">
        <template #default="{ id }"><input :id="id" v-model.number="localTvdbRateLimit" type="range" min="5" max="100" step="5" /><output>{{ localTvdbRateLimit }}</output></template>
      </SettingsRow>
    </SettingsCard>

    <SettingsCard v-if="part === 'security'" title="Rate limit exceptions" :unsaved="changed?.rateLimits">
      <SettingsRow label="Trusted proxy IPs" advanced :changed="trustedProxies !== '10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8,::1/128'" help="Addresses Simposter's own rate limits skip, such as your reverse proxy. One per line or comma-separated. Blank: limit every client."
        more='IPs ("10.50.49.4") or ranges ("172.17.0.0/16"). Simposter sees everyone behind a reverse proxy as one client, so pages that refresh on their own (like Logs) can hit a limit meant for one tab. The rate-limit warnings in the log name the address. Saved with the Save bar, not with the login.'>
        <template #default="{ id }"><textarea :id="id" v-model="localTrustedProxies" rows="3" placeholder="10.50.49.4"></textarea></template>
      </SettingsRow>
    </SettingsCard>
  </div>
</template>
