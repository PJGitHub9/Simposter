<script setup lang="ts">
// The "Finish setup" checklist at the top of Home: what the four-step setup
// didn't ask. Done / not done comes from the real settings. Only installs that
// went through that setup have it (finishSetupFlag); hidden lines are
// remembered in this browser. Renders nothing without open items.
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import SectionCard from '@/components/ui/SectionCard.vue'
import UiButton from '@/components/ui/UiButton.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useSettingsStore } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { onboardingJustSaved } from '@/composables/useOnboardingLauncher'
import { readFinishSetup, writeFinishSetup } from '@/components/onboarding/finishSetupFlag'

const router = useRouter()
const settings = useSettingsStore()
const flag = ref(readFinishSetup())

// What only the server knows. null = not known, so that line is left out.
const hasOverlays = ref<boolean | null>(null)
const hasSent = ref<boolean | null>(null)
const hasBackup = ref<boolean | null>(null)

const get = async (path: string) => {
  const res = await fetch(`${getApiBase()}/api/${path}`)
  if (!res.ok) throw new Error(String(res.status))
  return res.json()
}
const load = () => {
  if (!flag.value || flag.value.off) return
  get('presets').then(d => {
    hasOverlays.value = Object.entries<any>(d || {}).some(([k, t]) => !k.startsWith('_')
      && (t?.presets || []).some((p: any) => p?.options?.overlay_config_ids?.length || p?.options?.overlay_config_ids_below?.length))
  }).catch(() => {})
  get('poster-history?limit=200').then(d => {
    const rows: any[] = d?.records || []
    // Setup itself sends up to three.
    hasSent.value = new Set(rows.filter(r => String(r.action || '').startsWith('sent')).map(r => r.rating_key)).size > 3
  }).catch(() => {})
  get('backup/full-copies').then(d => {
    hasBackup.value = (d?.copies || []).some((c: any) => c.state === 'done')
  }).catch(() => {})
}
onMounted(load)
// Home is already open behind the setup, which writes the flag when it ends.
watch(onboardingJustSaved, () => {
  flag.value = readFinishSetup()
  load()
})

interface Line { id: string; title: string; text: string; done: boolean | null; action: string; to: string }

const lines = computed<Line[]>(() => {
  const groups = settings.libraryGroups.value
  const auto = settings.automation.value
  const notify = settings.notifications.value
  return [
    { id: 'arr', title: 'Connect Radarr and Sonarr', text: 'New downloads get posters right away, and tags can pick a plan.',
      done: settings.arrInstances.value.length > 0, action: 'Connections', to: '/settings?tab=media-servers' },
    { id: 'overlays', title: 'Add overlays to a design', text: 'Resolution, audio, ratings and other badges on your posters.',
      done: hasOverlays.value, action: 'See ready-made ones', to: '/designs/starters?for=overlays' },
    { id: 'existing', title: 'Make posters for titles you already have', text: 'Open a library, press Select, Select all, then Preview and send. Nothing goes out before you confirm.',
      done: hasSent.value, action: 'Open movies', to: '/movies' },
    { id: 'extras', title: 'Title cards, thumb art and backdrops', text: 'What new titles get besides a poster, set for each library.',
      done: groups.some(g => g.autoSendTitleCards || g.autoSendThumbArt || g.autoSendBackdrop
        || g.artPlan?.titlecard?.auto || g.artPlan?.thumb?.auto || g.artPlan?.backdrop?.auto), action: 'Library groups', to: '/settings?tab=libraries' },
    { id: 'ratings', title: 'Ratings and lists', text: 'MDBList ratings and Maintainerr, for overlays that show them.',
      done: !!(settings.mdblist.value.apiKey || settings.maintainerr.value.url), action: 'Overlay data', to: '/settings?tab=overlay-data' },
    { id: 'notifications', title: 'Notifications', text: 'A message on Discord or through Apprise when posters are sent or fail.',
      done: !!(notify.discordEnabled || notify.appriseEnabled), action: 'Notifications', to: '/settings?tab=notifications' },
    { id: 'kometa', title: 'Kometa', text: 'Using Kometa too? Turn on Kometa compatibility. Its overlay files can be imported in Designs.',
      done: !!auto.kometaCompatibility, action: 'Files and Kometa', to: '/settings?tab=output' },
    { id: 'schedules', title: 'Scheduled scan', text: 'Simposter looks for new titles on a schedule. It starts out daily at 1 am.',
      done: !!settings.scheduler.value.enabled, action: 'Tasks', to: '/system/tasks' },
    { id: 'refresh', title: 'Daily overlay check', text: 'Redraws overlays whose ratings or badges changed.',
      done: groups.some(g => g.overlayRefresh?.enabled), action: 'Tasks', to: '/system/tasks' },
    { id: 'labels', title: 'Labels and logos on send', text: settings.plexActive.value ? 'Label sent titles in Plex, and choose whether logos are sent too.' : 'Choose whether logos are sent with posters.',
      done: !!(auto.labelToAdd || settings.plex.value.sendLogosToPlex), action: 'Library groups', to: '/settings?tab=libraries' },
    { id: 'timezone', title: 'Timezone', text: `Schedules and dates use ${settings.timezone.value || 'UTC'}.`,
      done: !!settings.timezone.value, action: 'General', to: '/settings?tab=general' },
    { id: 'backup', title: 'Back up your artwork', text: 'A full copy of what your servers show, so any of it can be put back.',
      done: hasBackup.value, action: 'Backups', to: '/system/backups' },
  ]
})

// The setup sets these itself, so they only show when something is off.
const STARTS_DONE = ['schedules', 'timezone', 'labels', 'refresh', 'extras']
const shown = computed(() => lines.value.filter(l => l.done !== null && !(l.done && STARTS_DONE.includes(l.id)) && (l.id !== 'kometa' || settings.plexActive.value) && !flag.value?.hidden.includes(l.id)))
const open = computed(() => shown.value.filter(l => !l.done).length)
const visible = computed(() => !!flag.value && !flag.value.off && settings.loaded.value && open.value > 0)

const update = (patch: { hidden?: string[]; off?: boolean }) => {
  if (!flag.value) return
  flag.value = { ...flag.value, ...patch }
  writeFinishSetup(flag.value)
}
const notNeeded = (id: string) => update({ hidden: [...(flag.value?.hidden || []), id] })
</script>

<template>
  <SectionCard v-if="visible" title="Finish setup" :description="`${open} left. None of it is required.`">
    <template #actions>
      <UiButton size="sm" variant="ghost" @click="update({ off: true })">Hide all</UiButton>
    </template>
    <ul class="fs">
      <li v-for="l in shown" :key="l.id">
        <StatusBadge :tone="l.done ? 'success' : 'neutral'">{{ l.done ? 'Done' : 'Not done' }}</StatusBadge>
        <div class="fs-text">
          <h3>{{ l.title }}</h3>
          <p>{{ l.text }}</p>
        </div>
        <div class="fs-actions">
          <UiButton size="sm" :aria-label="`${l.action}: ${l.title}`" @click="router.push(l.to)">{{ l.action }}</UiButton>
          <UiButton size="sm" variant="ghost" :aria-label="`Not needed: ${l.title}`" @click="notNeeded(l.id)">Not needed</UiButton>
        </div>
      </li>
    </ul>
  </SectionCard>
</template>

<style scoped>
.fs { list-style: none; margin: 0; padding: 0; }
.fs li { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); padding: var(--space-3) 0; border-top: 1px solid var(--border); }
.fs li :deep(.ui-badge) { min-width: 68px; justify-content: center; }
.fs-text { flex: 1 1 220px; min-width: 0; }
h3 { margin: 0; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
p { margin: 2px 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.fs-actions { display: flex; flex-wrap: wrap; gap: var(--space-2); margin-left: auto; }
</style>
