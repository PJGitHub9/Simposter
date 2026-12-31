<script setup lang="ts">
// The setup: a full-screen, four-step flow. With a media server: connect,
// libraries, poster plan, try it. Without one: connect (none), API key,
// design, Poster API. Nothing is sent before step 4's confirm; everything
// else the old wizard asked is on Home's "Finish setup" checklist.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import UiButton from '@/components/ui/UiButton.vue'
import { useOperationStatus } from '@/stores/operationStatus'
import { confirmDialog } from '@/composables/useConfirm'
import { markFinishSetup } from '@/components/onboarding/finishSetupFlag'
import ConnectStep from './onboarding/ConnectStep.vue'
import LibrariesStep from './onboarding/LibrariesStep.vue'
import ApiKeyFields from './onboarding/ApiKeyFields.vue'
import PlanStep from './onboarding/PlanStep.vue'
import TryStep from './onboarding/TryStep.vue'
import PosterApiStep from './onboarding/PosterApiStep.vue'
import { useSetupState } from './onboarding/setupState'
import { applyCardOverlays, applyPlan, currentPlan, loadTitles, planTouchesExisting, saveCardOverlays, sendTitle, type PlanState, type SetupTitle } from './onboarding/planModel'

const emit = defineEmits<{ (e: 'done', info?: { cancelled?: boolean }): void }>()
const router = useRouter()
const s = useSetupState()
const { settings, apiBase, isRerun, noServer } = s

const step = ref(0)
const busy = ref(false)
const busyText = ref('')
const error = ref('')
const labels = computed(() => noServer.value
  ? ['Connect servers', 'API key', 'Choose a design', 'Poster API']
  : ['Connect servers', 'Libraries and groups', 'Choose a poster plan', 'Try it'])
const headings = computed(() => noServer.value
  ? ['Connect your media servers', 'Add your TMDb key', 'How should your posters look?', 'Share posters with other apps']
  : ['Connect your media servers', 'Pick your libraries and group them', 'How should your posters look?', 'Try it on a few titles'])

const subtitle = computed(() => [
  'Plex, Jellyfin, Emby and Silo work together.',
  noServer.value ? 'Posters and logos come from TMDb.' : 'The same library on several servers becomes one group. Artwork, Radarr or Sonarr and tag rules are set per group.',
  noServer.value ? 'Other apps get posters in this design.' : 'This becomes the artwork of every library group. You can change one group, a tag, or a single title later.',
  noServer.value ? 'Apps ask for a poster by TMDb id.' : 'Pick up to 3 titles and see the result, or skip.',
][step.value])

const sentNote = computed(() => {
  if (noServer.value) return 'There is no media server, so nothing is sent.'
  const later = isRerun ? ' Nothing is saved until you finish.' : ''
  if (step.value === 0) return `Nothing is sent. Testing a connection only reads from your server.${later}`
  if (step.value === 1) return isRerun ? 'Nothing is saved or sent until you finish.'
    : 'Nothing is sent. Next saves your servers, libraries and keys, downloads the starter designs and reads your libraries.'
  if (step.value === 2) return planTouchesExisting(st.plan) || st.auraLabel
    ? 'Nothing is sent now. On the next step only the titles you pick are sent. The rest change after setup, once you confirm.'
    : 'Nothing is sent until the next step, and then only to the titles you pick.'
  return sentAny.value ? 'Only the titles listed as sent were changed.' : 'Nothing is sent until you press Send and confirm.'
})

// ── Plan ──
const initialPreset = isRerun ? String(([
  ...(settings.plex.value.libraryMappings || []), ...(settings.plex.value.tvShowLibraryMappings || []),
  ...settings.libraryGroups.value,
] as any[]).find(x => x?.autoGeneratePresetId)?.autoGeneratePresetId || '') : ''
const initialPlan = isRerun ? currentPlan(settings.libraryGroups.value) : 'design'
const mediuxWasOn = !!settings.mediux.value?.enabled
const st = reactive<PlanState>({
  plan: initialPlan, initialPlan, presetId: initialPreset, initialPresetId: initialPreset,
  overlayIds: [], cardOverlayIds: [], creators: [...(settings.mediux.value?.creatorRanking || [])], auraLabel: '',
})
// On a re-run with no preset in use, showing the first one isn't a change.
let presetSeen = !!initialPreset
watch(() => st.presetId, id => {
  if (!presetSeen && id) { presetSeen = true; st.initialPresetId = id }
}, { flush: 'sync' })

// ── Titles (the libraries may still be being read on a new install) ──
const titles = ref<SetupTitle[]>([])
const reading = ref(false)
let poll: number | undefined
let steady = 0
const readTitles = async () => {
  window.clearTimeout(poll)
  const before = titles.value.length
  reading.value = true
  titles.value = await loadTitles(s)
  steady = titles.value.length === before ? steady + 1 : 0
  if (step.value >= 2 && (!titles.value.length || (!isRerun && steady < 3))) poll = window.setTimeout(readTitles, 6000)
  reading.value = !titles.value.length
}

// ── Step 4 ──
const picked = ref<SetupTitle[]>([])
const backup = ref(!isRerun)
const backupTitleCards = ref(true)
const results = ref<Record<string, { ok: boolean; message: string }>>({})
const committed = ref(false)
const tryRef = ref<InstanceType<typeof TryStep> | null>(null)
const posterApiRef = ref<InstanceType<typeof PosterApiStep> | null>(null)
const rid = (t: SetupTitle) => `${t.groupId}:${t.key}`
const unsent = computed(() => picked.value.filter(t => !results.value[rid(t)]?.ok))
const sendable = computed(() => unsent.value.filter(t => {
  const p = tryRef.value?.previews[rid(t)]
  return p && p.how !== 'none'
}))
const sentAny = computed(() => Object.values(results.value).some(r => r.ok))

const serverNames = () => s.connected.value.map(f => s.serverName(s.serverIdOf(f)))

/** What the plan does to titles already there, in words; '' when nothing. */
const laterText = () => {
  if (!planTouchesExisting(st.plan) && !st.auraLabel) return ''
  if (st.plan === 'keep_current' || (isRerun && st.plan === st.initialPlan && !st.auraLabel)) return ''
  const n = planTouchesExisting(st.plan)
    ? titles.value.filter(t => !t.ownMode).length
    : titles.value.filter(t => t.labels.some(l => l.toLowerCase() === st.auraLabel.toLowerCase())).length
  const count = reading.value || (!isRerun && steady < 3) ? `at least ${n}` : String(n)
  return planTouchesExisting(st.plan)
    ? `This plan is for your whole library. After setup, Simposter also sends new posters to the titles you already have (${count} so far) on ${serverNames().join(', ')}, starting with the scan running now.`
    : `The label rule is saved. The ${count} titles labelled ${st.auraLabel} get your overlays at the next library scan, including one running now.`
}

// ── Saving ──
const saveStore = async () => {
  await settings.save()
  if (settings.error.value) throw new Error(`Couldn't save: ${settings.error.value}`)
}

/** Defaults a new install gets; the same values the old wizard wrote untouched. */
const applyNewInstallDefaults = () => {
  if (isRerun) return
  const usesPlex = s.servers.plex.wanted && s.servers.plex.ok
  settings.performance.value = { ...settings.performance.value, concurrentRenders: 2 }
  settings.imageQuality.value = { ...settings.imageQuality.value, outputFormat: 'jpg', jpgQuality: 95, webpQuality: 90 }
  settings.timezone.value = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  settings.plex.value = { ...settings.plex.value, sendLogosToPlex: false }
  settings.automation.value = {
    ...settings.automation.value,
    existingContentMode: 'resend', webhookAutoSend: true,
    webhookAlwaysRegenerateSeason: false, retryUntilTemplateMet: true,
    ...(usesPlex ? { labelToAdd: 'Simposter', kometaCompatibility: false } : {}),
  }
  settings.scheduler.value = { ...settings.scheduler.value, enabled: true, cronExpression: '0 1 * * *', libraryIds: [] }
  if (usesPlex) {
    const lists: Record<string, string[]> = { ...(settings.defaultLabelsToRemove.value as any) }
    for (const c of s.picked.value) if (c.server === 'plex') lists[c.libraryId] = []
    settings.defaultLabelsToRemove.value = lists as any
  }
}

const installStarters = async () => {
  for (const id of [...st.overlayIds, ...st.cardOverlayIds]) {
    // Already there: left as it is (the backend doesn't replace it unasked).
    await fetch(`${apiBase}/api/overlay-starters/${encodeURIComponent(id)}/install`, { method: 'POST' }).catch(() => null)
  }
}
const addOverlays = async () => {
  if (!st.overlayIds.length || !st.presetId) return
  const res = await fetch(`${apiBase}/api/presets/add-overlays`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ template_id: 'uniformlogo', preset_id: st.presetId, config_ids: st.overlayIds }),
  })
  if (!res.ok) error.value = "The overlays couldn't be added to the design. Tick them in Designs."
}

/** Write the plan (and, on a re-run, everything else) once. */
const commit = async () => {
  if (committed.value) return
  if (isRerun) {
    await s.importPresets()
    s.applyMediaServers()
    s.applyPlex()
    s.applyGroups()
    s.applyKeys()
    await installStarters()
  }
  applyNewInstallDefaults()
  if (!noServer.value) {
    applyPlan(s, st)
    // The design first: the libraries point at it.
    await saveCardOverlays(st, applyCardOverlays(s, st))
  }
  // MediUX was switched on only for the preview.
  if (!isRerun && !mediuxWasOn && st.plan !== 'mediux' && st.plan !== 'mediux_overlay') {
    settings.mediux.value = { ...settings.mediux.value, enabled: false }
  }
  await saveStore()
  await addOverlays()
  committed.value = true
}

/** The artwork backup. `wait`: don't go on until it's done. */
const runBackup = async (wait: boolean) => {
  if (!backup.value || backupStarted) return
  const res = await fetch(`${apiBase}/api/backup/full-copy/start`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title_cards: backupTitleCards.value, kind: isRerun ? 'manual' : 'setup' }),
  })
  const d = await res.json().catch(() => ({}))
  if (res.status !== 409 && (!res.ok || !d.copy_id)) throw new Error(`The artwork backup didn't start: ${typeof d.detail === 'string' ? d.detail : `Simposter answered ${res.status}`}`)
  ;(window as any).startBackupPolling?.()
  while (wait) {
    const p = operation.progress.value
    const step = operation.currentStep.value || (p.total ? `${p.processed} of ${p.total} titles` : '')
    busyText.value = `Backing up your artwork first. ${step ? `${step.replace(/[….]+$/, '')}. ` : ''}Keep this page open.`
    waiting.value = true
    await new Promise(r => setTimeout(r, 2000))
    if (!waiting.value) throw new Error('You stopped waiting. The backup goes on by itself, and the Activity list shows when it is done')
    const state = await (await fetch(`${apiBase}/api/backup/full-copy/status`)).json()
    if (state.state === 'error') throw new Error(`The artwork backup stopped: ${state.error || 'see Logs'}`)
    if (state.state !== 'running') break
  }
  waiting.value = false
  backupStarted = true
}
let backupStarted = false
// True while a send waits for the backup; the button under the note turns it off.
const waiting = ref(false)
const operation = useOperationStatus()

const send = async () => {
  // The copy read latest knows about copies on servers scanned since it was picked.
  const list = sendable.value.map(t => titles.value.find(x => rid(x) === rid(t)) || t)
  if (!list.length) return
  const later = laterText()
  const targets = [...new Set(list.flatMap(t => [t.serverId, ...t.others.map(o => o.server_id)]))].map(s.serverName)
  const linked = list.flatMap(t => s.settings.libraryGroups.value.find(g => g.id === t.groupId)?.members || []).map(m => s.serverName(m.serverId))
  const notScanned = [...new Set(linked)].filter(n => !targets.includes(n))
  const seasonsToo = list.some(t => t.isTv && tryRef.value?.previews[rid(t)]?.how === 'mediux')
  const ok = await confirmDialog({
    title: `Send ${list.length} ${list.length === 1 ? 'poster' : 'posters'}?`,
    message: [
      list.map(t => t.title).join(', '),
      backup.value ? 'The artwork backup runs first.' : 'No artwork backup is made first.',
      notScanned.length ? `${notScanned.join(' and ')}: sent as soon as that library has been read, if the title is there.` : '',
      seasonsToo ? "For shows, the set's season posters are sent too." : '',
      later,
    ].filter(Boolean).join('\n\n'),
    confirmLabel: 'Send',
    impact: { titles: list.length, servers: targets },
  })
  if (!ok) return
  busy.value = true
  error.value = ''
  try {
    await runBackup(true)
    busyText.value = 'Saving your plan'
    await commit()
    for (const t of list) {
      busyText.value = `Sending ${t.title}`
      const preview = tryRef.value?.previews[rid(t)]
      if (!preview) continue
      try {
        const waiting = await sendTitle(s, st, t, preview)
        const next = waiting.length ? ` ${waiting.map(s.serverName).join(' and ')} next, once that library has been read.` : ''
        results.value = { ...results.value, [rid(t)]: { ok: true, message: `On your server now.${next}` } }
      } catch (e) {
        const why = (e instanceof Error ? e.message : 'The send failed').replace(/\bplex-1\b/g, 'Plex')
        results.value = { ...results.value, [rid(t)]: { ok: false, message: `${why.slice(0, 240)}. Its artwork stays as it was. You can send it later from the title's page.` } }
      }
    }
  } catch (e) {
    error.value = `${e instanceof Error ? e.message : 'Something went wrong'}. Nothing was sent.`
  } finally {
    waiting.value = false
    busy.value = false
    busyText.value = ''
  }
}

// ── Finishing ──
const close = async () => {
  settings.onboardingCompleted.value = true
  settings.v2TourCompleted.value = true  // this setup already covered it
  await saveStore()
  s.forgetWizardGroups()
  if (!isRerun) markFinishSetup()
  await settings.load()
  emit('done')
}

const finish = async () => {
  const later = committed.value ? '' : laterText()
  if (later) {
    const ok = await confirmDialog({
      title: planTouchesExisting(st.plan) ? 'Change the posters you already have?' : 'Save this plan?', message: later, confirmLabel: 'Save plan',
      impact: { servers: serverNames() },
    })
    if (!ok) return
  }
  busy.value = true
  error.value = ''
  try {
    if (!committed.value) await runBackup(!!later)
    busyText.value = 'Saving'
    await commit()
    await close()
    ;(window as any).startScanPolling?.()
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Couldn't finish"
  } finally {
    busy.value = false
    busyText.value = ''
  }
}

const finishServerless = async () => {
  busy.value = true
  error.value = ''
  try {
    if (isRerun) {
      await s.importPresets()
      await installStarters()
    }
    if (!(await posterApiRef.value?.save())) return
    await addOverlays()
    await close()
    router.push('/poster-api')
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Couldn't finish"
  } finally {
    busy.value = false
  }
}

const skip = async () => {
  if (!settings.plexActive.value && !settings.mediaServers.value.length && !(await confirmDialog({
    title: 'Skip without a media server?',
    message: 'Simposter then only makes posters for other apps (the Poster API), so Home, Movies and TV shows stay hidden until you add a server in Settings, Connections.',
    confirmLabel: 'Skip setup',
  }))) return
  busy.value = true
  error.value = ''
  try {
    await s.importPresets()  // Skip still gets the starter designs
    if (!mediuxWasOn) settings.mediux.value = { ...settings.mediux.value, enabled: false }
    await close()
    s.startInitialScans()
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Couldn't skip"
  } finally {
    busy.value = false
  }
}
const cancel = () => emit('done', { cancelled: true })

// ── Steps ──
const canNext = computed(() => {
  if (step.value === 0) return noServer.value || s.connected.value.length > 0 || s.untested().length > 0
  if (step.value === 1) return !!s.keys.tmdb.trim()
  return true
})

// Why Next can't be pressed, beside it: the box to fill in can be further up or down.
const nextNeeds = computed(() => {
  if (step.value >= 3 || busy.value || canNext.value) return null
  if (step.value === 0) return { text: 'Fill in a server first', target: '.ob-main input.ob-input, .ob-main input[type="text"], .ob-main input[type="url"]' }
  return { text: 'Add your TMDb key first', target: '#key-tmdb' }
})
const showNeed = () => {
  const el = nextNeeds.value && rootRef.value?.querySelector<HTMLElement>(nextNeeds.value.target)
  el?.scrollIntoView({ block: 'center' })
  el?.focus({ preventScroll: true })
}

const next = async () => {
  busy.value = true
  error.value = ''
  try {
    if (step.value === 0 && !noServer.value) {
      const todo = s.untested()
      await Promise.all(todo.map(s.testServer))
      if (todo.some(f => !f.ok) || !s.connected.value.length) return
      s.initSelection()
    }
    if (step.value === 1) {
      // A re-run writes nothing until the end.
      if (!isRerun) {
        busyText.value = 'Saving and getting the starter designs'
        if (!noServer.value) {
          s.applyMediaServers()
          s.applyPlex()
          s.applyGroups()
        }
        s.applyKeys()
        await saveStore()
        await s.importPresets()
        if (!noServer.value) s.startInitialScans()
      }
    }
    if (step.value === 2 && noServer.value && !isRerun) await installStarters()
    step.value++
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Something went wrong'
  } finally {
    busy.value = false
    busyText.value = ''
  }
}
const back = () => { error.value = ''; step.value-- }

const rootRef = ref<HTMLElement | null>(null)
const headingRef = ref<HTMLElement | null>(null)
watch(step, async v => {
  window.clearTimeout(poll)
  if (v >= 2 && !noServer.value) { steady = 0; void readTitles() }
  await nextTick()
  headingRef.value?.focus()
  rootRef.value?.querySelector('.ob-main')?.scrollTo(0, 0)
})

// Keep the page behind out of reach of the keyboard (dialogs sit on <body>).
let hidden: HTMLElement[] = []
onMounted(() => {
  const root = rootRef.value
  hidden = Array.from(root?.parentElement?.children || []).filter((el): el is HTMLElement => el !== root && el instanceof HTMLElement && !el.inert)
  hidden.forEach(el => { el.inert = true })
  headingRef.value?.focus()
  // The list of ready-made overlays takes a few seconds the first time; have it ready for step 3.
  void fetch(`${apiBase}/api/overlay-starters`).catch(() => null)
})
onBeforeUnmount(() => {
  window.clearTimeout(poll)
  hidden.forEach(el => { el.inert = false })
})
</script>

<template>
  <div ref="rootRef" class="ob" role="dialog" aria-modal="true" aria-label="Set up Simposter">
    <nav class="ob-rail" aria-label="Setup steps">
      <div class="ob-brand">Set up Simposter</div>
      <div class="ob-compact">Step {{ step + 1 }} of 4</div>
      <ol>
        <li v-for="(l, i) in labels" :key="i" :class="{ current: i === step, done: i < step }" :aria-current="i === step ? 'step' : undefined">
          <span class="ob-num">{{ i + 1 }}</span>{{ l }}
        </li>
      </ol>
      <div class="ob-leave">
        <UiButton v-if="isRerun && !committed" variant="ghost" size="sm" :disabled="busy" @click="cancel">Cancel</UiButton>
        <UiButton v-else-if="!isRerun && !committed" variant="ghost" size="sm" :disabled="busy" @click="skip">Skip setup</UiButton>
      </div>
    </nav>

    <div class="ob-main">
      <div class="ob-content" :class="{ wide: step >= 2 }">
        <header>
          <h1 ref="headingRef" tabindex="-1">{{ headings[step] }}</h1>
          <p>{{ subtitle }}</p>
        </header>

        <ConnectStep v-if="step === 0" :s="s" />
        <LibrariesStep v-else-if="step === 1 && !noServer" :s="s" />
        <ApiKeyFields v-else-if="step === 1" :s="s" />
        <PlanStep v-else-if="step === 2" :s="s" :st="st" :titles="titles" :reading="reading" :mediux-was-on="mediuxWasOn" :design-only="noServer" />
        <PosterApiStep v-else-if="noServer" ref="posterApiRef" :s="s" :preset-id="st.presetId" />
        <TryStep v-else ref="tryRef" v-model:picked="picked" v-model:backup="backup" v-model:backup-title-cards="backupTitleCards"
          :s="s" :st="st" :titles="titles" :reading="reading" :results="results" :locked="committed" />

        <p v-if="error" class="ob-fail" role="alert">{{ error }}</p>
      </div>

      <footer class="ob-foot" :class="{ wide: step >= 2 }">
        <p class="ob-note" role="status">{{ busyText || sentNote }}<template v-if="step === 3 && !noServer && !busyText"> Everything else waits on a checklist on Home.</template></p>
        <div class="ob-buttons">
          <UiButton v-if="waiting" @click="waiting = false">Don't wait, send nothing</UiButton>
          <UiButton v-if="step > 0 && !committed" :disabled="busy" @click="back">Back</UiButton>
          <span class="ob-grow"></span>
          <button v-if="nextNeeds" type="button" class="ob-need" @click="showNeed">{{ nextNeeds.text }}</button>
          <UiButton v-if="step < 3" variant="primary" :busy="busy" :disabled="!canNext" @click="next">{{ step === 2 && !noServer ? 'Next: try it' : 'Next' }}</UiButton>
          <UiButton v-else-if="noServer" variant="primary" :busy="busy" @click="finishServerless">Finish</UiButton>
          <template v-else>
            <UiButton :variant="sendable.length ? 'secondary' : 'primary'" :disabled="busy" @click="finish">{{ committed ? 'Finish' : (laterText() ? 'Skip the test' : 'Finish without sending') }}</UiButton>
            <UiButton v-if="sendable.length" variant="primary" :busy="busy" @click="send">
              {{ committed && Object.keys(results).length ? `Try again (${sendable.length})` : `Send ${sendable.length} ${sendable.length === 1 ? 'poster' : 'posters'}` }}
            </UiButton>
          </template>
        </div>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.ob { position: fixed; inset: 0; z-index: 9000; display: flex; background: var(--bg); color: var(--text-primary); }
.ob-rail { width: 240px; flex-shrink: 0; display: flex; flex-direction: column; gap: var(--space-4); padding: var(--space-6) var(--space-4); border-right: 1px solid var(--border); background: var(--surface); }
.ob-brand { font-weight: 700; font-size: var(--fs-lead); }
.ob-compact { display: none; }
.ob-rail ol { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-1); }
.ob-rail li { display: flex; align-items: center; gap: var(--space-3); padding: var(--space-2) var(--space-3); border-radius: var(--radius-md); font-size: var(--fs-small); color: var(--text-secondary); }
.ob-rail li.current { background: color-mix(in srgb, var(--accent) 12%, transparent); color: var(--text-primary); font-weight: 600; }
.ob-num { width: 22px; height: 22px; border-radius: 50%; border: 1px solid var(--border); display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; font-size: var(--fs-caption); }
.ob-rail li.current .ob-num, .ob-rail li.done .ob-num { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); }
.ob-leave { margin-top: auto; }
.ob-main { flex: 1; min-width: 0; overflow-y: auto; display: flex; flex-direction: column; }
.ob-content, .ob-foot { width: 100%; max-width: 640px; margin: 0 auto; box-sizing: border-box; padding-left: var(--space-4); padding-right: var(--space-4); }
.ob-content.wide, .ob-foot.wide { max-width: 980px; }
.ob-content { flex: 1 0 auto; padding-top: var(--space-6); padding-bottom: var(--space-6); display: flex; flex-direction: column; gap: var(--space-4); }
.ob-content header h1 { margin: 0; font-size: var(--fs-title, 1.5rem); }
.ob-content header h1:focus { outline: none; }
.ob-content header p { margin: var(--space-1) 0 0; color: var(--text-secondary); font-size: var(--fs-body); }
.ob-fail { margin: 0; color: var(--danger); font-size: var(--fs-small); }
.ob-foot { position: sticky; bottom: 0; background: var(--bg); border-top: 1px solid var(--border); padding-top: var(--space-3); padding-bottom: var(--space-4); }
.ob-note { margin: 0 0 var(--space-2); font-size: var(--fs-small); color: var(--text-secondary); }
.ob-need { align-self: center; padding: 6px 4px; border: 0; background: none; color: var(--warning, #e0b040); font: inherit; font-size: var(--fs-small); text-decoration: underline; cursor: pointer; }
.ob-buttons { display: flex; gap: var(--space-2); flex-wrap: wrap; }
.ob-grow { flex: 1; }
@media (max-width: 720px) {
  .ob { flex-direction: column; }
  .ob-rail { width: auto; flex-direction: row; align-items: center; justify-content: space-between; padding: var(--space-2) var(--space-4); border-right: 0; border-bottom: 1px solid var(--border); }
  .ob-rail ol, .ob-brand { display: none; }
  .ob-compact { display: block; font-size: var(--fs-small); color: var(--text-secondary); }
  .ob-leave { margin: 0 0 0 auto; }
  .ob-content { padding-top: var(--space-4); }
}
</style>
