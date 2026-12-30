<script setup lang="ts">
// "What's new in Simposter v2" (v1.9.99): a short walkthrough for installs that
// were set up before v2 (onboarding done, v2TourCompleted not yet set). New
// installs get the same pieces inside the setup wizard, which sets the flag.
// Every step only writes what the user changes on it: skipping through leaves
// every setting as it was.
import { computed, onMounted, reactive, ref } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { APP_VERSION } from '@/version'
import { markVersionSeen } from '@/services/lastSeenVersion'
import { reevaluatePosterModes } from '@/services/posterModes'
import { notifyOnboardingSaved } from '@/composables/useOnboardingLauncher'
import GroupRulesStep from '@/components/onboarding/GroupRulesStep.vue'
import ArrStep from '@/components/onboarding/ArrStep.vue'
import { arrLinksNow, librarySyncOptions, syncLibraryWebhooks, syncNoPresetText, syncSentences, type ArrHooked } from '@/services/arrSync'

const emit = defineEmits<{ (e: 'close', finished: boolean): void }>()

const settings = useSettingsStore()
const apiBase = getApiBase()

const STEPS = ['welcome', 'presets', 'arr', 'libraries', 'more', 'finish'] as const
type Step = typeof STEPS[number]
const step = ref<Step>('welcome')
const hasGroups = computed(() => settings.libraryGroups.value.some(g => g.members.length > 0))
const visibleSteps = computed<Step[]>(() => STEPS.filter(s => s !== 'libraries' || hasGroups.value))
const stepIndex = computed(() => visibleSteps.value.indexOf(step.value))
const busy = ref(false)
const done = reactive({ presets: 0, tags: false, libraries: false, silo: false })
const arrAtStart = settings.arrInstances.value.length

const HIGHLIGHTS = [
  { icon: '🗂️', title: 'An artwork plan per library', text: 'Settings, Library groups: pick where each library\'s posters, season posters, title cards, backdrop and thumb art come from.' },
  { icon: '⭐', title: 'MediUX', text: 'Posters, backdrops and title cards from your ranked MediUX creators, followed and upgraded when a better one appears.' },
  { icon: '🎞️', title: 'Title cards', text: 'Episode title cards from MediUX or your own title card designs, sent to Plex, Jellyfin, Emby and Silo.' },
  { icon: '🖼️', title: 'Thumb art', text: 'A 16:9 thumb designer and a Thumb Art page with a Missing filter. Thumb art is shown by Jellyfin and Emby (and by Silo as its backdrop, if you turn that on); Plex has none.' },
  { icon: '🔔', title: 'A webhook for each library', text: 'Radarr and Sonarr get one Simposter webhook per library, and each title is drawn with its library\'s design. Simposter can also tag the titles it manages.' },
  { icon: '🪟', title: 'Title page and boxsets', text: 'Click a title for its poster plan, why it has this poster, and a MediUX import tab.' },
]

// ── Starter presets ────────────────────────────────────────────────────────
type Starter = { id: string; name: string; preview_url?: string | null; [k: string]: unknown }
type StarterGroup = { templateId: string; label: string; items: Starter[] }
const KIND_LABEL: Record<string, string> = { uniformlogo: 'Posters', titlecard: 'Title cards', thumbart: 'Thumb art', backdrop: 'Backdrops', collection: 'Collections (Simposter)', kometa: 'Collections (Kometa)' }
const ORDER = ['uniformlogo', 'titlecard', 'thumbart', 'backdrop', 'collection', 'kometa']
let bundle: Record<string, any> = {}
const starterGroups = ref<StarterGroup[]>([])
const owned = ref<Set<string>>(new Set())        // "template:preset" already on this install
const picked = ref<Set<string>>(new Set())
const presetsLoading = ref(false)
const presetsError = ref('')
const presetsMessage = ref('')
const key = (t: string, id: string) => `${t}:${id}`

const loadStarters = async () => {
  presetsLoading.value = true
  presetsError.value = ''
  try {
    const [d, mine] = await Promise.all([
      fetch(`${apiBase}/api/presets/default-template?refresh=true`).then(r => { if (!r.ok) throw new Error(); return r.json() }),
      fetch(`${apiBase}/api/presets?include_thumb=1`).then(r => r.json()).catch(() => ({})),
    ])
    bundle = d || {}
    const have = new Set<string>()
    for (const [t, v] of Object.entries(mine || {})) for (const p of ((v as any)?.presets || [])) have.add(key(t, String(p.id)))
    owned.value = have
    const groups: StarterGroup[] = []
    const ids = Object.keys(bundle).filter(k => !k.startsWith('_'))
    ids.sort((a, b) => (ORDER.indexOf(a) + 1 || 99) - (ORDER.indexOf(b) + 1 || 99))
    for (const t of ids) {
      const items = ((bundle[t]?.presets || []) as Starter[]).filter(p => p?.id)
      if (items.length) groups.push({ templateId: t, label: KIND_LABEL[t] || t, items })
    }
    starterGroups.value = groups
    // Presets only add choices, nothing uses them until picked.
    // v1.9.139: only poster presets start ticked; title card, thumb art and
    // collection (Kometa) ones are left for you to pick.
    picked.value = new Set(groups.filter(g => g.templateId === 'uniformlogo')
      .flatMap(g => g.items.map(p => key(g.templateId, p.id)).filter(k => !have.has(k))))
  } catch {
    presetsError.value = "Couldn't load the starter designs. Designs has the same import later."
  } finally {
    presetsLoading.value = false
  }
}
const missingCount = computed(() => starterGroups.value.reduce((n, g) => n + g.items.filter(p => !owned.value.has(key(g.templateId, p.id))).length, 0))
const togglePick = (k: string) => {
  const s = new Set(picked.value)
  if (s.has(k)) s.delete(k); else s.add(k)
  picked.value = s
}

/** Import only the ticked presets this install doesn't have: a preset the user
 *  already has (maybe changed) is never overwritten. */
const importPicked = async (): Promise<boolean> => {
  const payload: Record<string, any> = {}
  for (const k of Object.keys(bundle)) if (k.startsWith('_')) payload[k] = bundle[k]
  let n = 0
  for (const g of starterGroups.value) {
    const list = g.items.filter(p => picked.value.has(key(g.templateId, p.id)) && !owned.value.has(key(g.templateId, p.id)))
      .map(({ preview_url: _p, ...rest }) => rest)
    if (list.length) { payload[g.templateId] = { presets: list }; n += list.length }
  }
  if (!n) return true
  try {
    // keep_existing (v1.9.140): never replaces a preset you already have, even
    // if reading your presets failed above.
    const res = await fetch(`${apiBase}/api/presets/import?keep_existing=1`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    })
    if (!res.ok) throw new Error()
    done.presets += n
    for (const g of starterGroups.value) for (const p of g.items) if (picked.value.has(key(g.templateId, p.id))) owned.value.add(key(g.templateId, p.id))
    owned.value = new Set(owned.value)
    return true
  } catch {
    presetsError.value = 'The import failed. Try again, or skip this step.'
    return false
  }
}

// ── Radarr / Sonarr ────────────────────────────────────────────────────────
// v1.9.157: the same step as the setup wizard's (connections, each one's
// Libraries checkboxes, tags, webhook box with the address the webhooks
// already use). It used to switch to a different view as soon as the first
// Radarr/Sonarr was added, which hid "+ Add Sonarr", and had no library
// checkboxes. The webhook box starts off for installs that already had
// Radarr/Sonarr, so stepping through still changes nothing.
const arrInstances = computed(() => settings.arrInstances.value)
const arrRef = ref<InstanceType<typeof ArrStep> | null>(null)
const arrLinks = ref<Record<string, string>>({})
const arrHooked = ref<ArrHooked>({ types: [], url: '' })
let linksBefore = new Map<string, string>()
const hookText = ref('')
// v1.9.165: libraries whose new webhook has no design preset to draw with.
const noPresetWarning = ref('')
const oldPresets = ref<Record<string, { templateId: string; presetId: string }>>({})
const arrErrors = ref<string[]>([])
const arrWarned = ref(false)
// Adds/moves the library webhooks the Radarr & Sonarr step asked for, once
// the links are saved. false: it failed and that's shown here once.
const syncHooks = async (): Promise<boolean> => {
  const opts = librarySyncOptions(arrHooked.value, settings.libraryGroups.value, settings.arrInstances.value, linksBefore)
  if (!opts) return true
  if (arrWarned.value && arrErrors.value.length) return true  // Next again: go on
  const r = await syncLibraryWebhooks(settings.arrInstances.value, opts)
  hookText.value = syncSentences(r).join(' ')
  noPresetWarning.value = syncNoPresetText(r)
  arrErrors.value = r.errors
  if (!r.errors.length) return true
  arrWarned.value = true
  return false
}

// ── Libraries ──────────────────────────────────────────────────────────────
const groupRulesRef = ref<InstanceType<typeof GroupRulesStep> | null>(null)
const saveLibraries = async () => {
  const r = groupRulesRef.value
  if (!r || !r.changed()) return
  const ruleIds = r.apply()
  await settings.save()
  if (settings.error.value) return
  done.libraries = true
  for (const id of ruleIds) await reevaluatePosterModes(id)
}

// ── A few more things ──────────────────────────────────────────────────────
const siloServers = computed(() => settings.mediaServers.value.filter(s => s.type === 'silo'))
const siloStart = Object.fromEntries(settings.mediaServers.value.filter(s => s.type === 'silo').map(s => [s.id, !!s.thumbArtAsBackdrop]))
const siloDraft = reactive<Record<string, boolean>>({ ...siloStart })
const saveSilo = async () => {
  const changed = siloServers.value.some(s => (siloDraft[s.id] ?? false) !== !!s.thumbArtAsBackdrop)
  if (!changed) return
  settings.mediaServers.value = settings.mediaServers.value.map(s =>
    s.type === 'silo' && s.id in siloDraft ? { ...s, thumbArtAsBackdrop: siloDraft[s.id] } : s)
  await settings.save()
  done.silo = true
}
const MORE = [
  { title: 'Title page', text: 'Click any movie or show: its poster plan, why it has this poster, what each server shows, and MediUX import.' },
  { title: 'MediUX boxsets', text: 'Import from MediUX, at the top of a library: every MediUX boxset your titles are in.' },
  { title: 'Thumb Art page', text: 'Other art, on the library page: every title\'s thumb, with a Missing filter.' },
  { title: 'Activity tray', text: 'A pill at the bottom right while scans, batches and imports run.' },
  { title: 'Help page', text: 'The ? button, top right: the poster setup guide, the page tour and What\'s new, any time.' },
  { title: 'Full database backup', text: 'System, Backups: download or restore everything in one file.' },
]

// ── Navigation ─────────────────────────────────────────────────────────────
const leaveStep = async (): Promise<boolean> => {
  if (step.value === 'presets') return importPicked()
  if (step.value === 'arr') {
    if (arrRef.value) {
      if (!arrRef.value.canContinue()) return false
      arrLinks.value = arrRef.value.links()
      arrHooked.value = arrRef.value.hooked()
      oldPresets.value = arrRef.value.oldPresets()
      if (arrRef.value.tagsChanged()) done.tags = true
    }
    linksBefore = arrLinksNow(settings.libraryGroups.value, settings.arrInstances.value)
    arrWarned.value = false
    // No libraries step to write the links: add the webhooks now.
    if (!hasGroups.value) return syncHooks()
  }
  if (step.value === 'libraries') {
    await saveLibraries()
    return syncHooks()
  }
  if (step.value === 'more') await saveSilo()
  return true
}
const goNext = async () => {
  busy.value = true
  try {
    if (!(await leaveStep())) return
    const next = visibleSteps.value[stepIndex.value + 1]
    if (next) step.value = next
    if (next === 'presets' && !starterGroups.value.length) void loadStarters()
  } finally {
    busy.value = false
  }
}
const goBack = () => {
  const prev = visibleSteps.value[stepIndex.value - 1]
  if (prev) step.value = prev
}

/** Finished or skipped: never shown again on this install (Settings → Advanced
 *  can open it again). What's New for this version is covered by the tour. */
const finish = async (finished: boolean) => {
  busy.value = true
  try {
    // Reload first: the store may be older than what other pages saved since.
    await settings.load()
    // v1.9.140: mark this version seen before the tour is marked done, which
    // closes it: What's new would otherwise open straight after.
    await markVersionSeen(APP_VERSION)
    settings.v2TourCompleted.value = true
    await settings.save()
    notifyOnboardingSaved()
  } catch { /* shown again next time */ }
  busy.value = false
  emit('close', finished)
}
/** Not now: hidden until the next visit (this browser tab session). */
const later = () => {
  try { sessionStorage.setItem('simposter-v2-tour-later', '1') } catch { /* ignore */ }
  emit('close', false)
}

onMounted(() => { if (!settings.loaded.value) void settings.load() })
</script>

<template>
  <Teleport to="body">
    <div class="modal-overlay ob-backdrop">
      <div class="ob-modal" :class="{ wide: step === 'libraries' || step === 'arr' }">
        <div class="ob-dots">
          <span v-for="(s, i) in visibleSteps" :key="s" class="ob-dot" :class="{ active: i === stepIndex, done: i < stepIndex }" />
        </div>

        <!-- ── Welcome ── -->
        <template v-if="step === 'welcome'">
          <div class="ob-icon">✨</div>
          <h2 class="ob-title">Welcome to Simposter v2</h2>
          <p class="ob-sub">A lot is new since your last update. This short tour shows the big parts and lets you turn on what you want. Your settings, libraries and posters carried over, and the tour only changes what you change here.</p>
          <p class="ob-hint-text tour-changed">Two things work differently: when Settings → General and security → Timezone is set (to anything but UTC), scheduled jobs run on that time instead of the container's clock, and in a cron schedule's weekday field 0 now means Sunday, as in standard cron.</p>
          <div class="tour-cards">
            <div v-for="h in HIGHLIGHTS" :key="h.title" class="tour-card">
              <span class="tour-card-icon">{{ h.icon }}</span>
              <div>
                <div class="tour-card-title">{{ h.title }}</div>
                <div class="tour-card-text">{{ h.text }}</div>
              </div>
            </div>
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" :disabled="busy" @click="finish(false)">Don't show again</button>
            <button class="ob-btn-ghost" @click="later">Remind me later</button>
            <button class="ob-btn-primary" @click="goNext">Start the tour</button>
          </div>
        </template>

        <!-- ── Starter presets ── -->
        <template v-else-if="step === 'presets'">
          <div class="ob-icon">🎨</div>
          <h2 class="ob-title">New starter designs</h2>
          <p class="ob-sub">
            Simposter v2 comes with designs for posters, title cards and thumb art. Tick the ones to add.
            Designs you already have are never changed.
          </p>
          <div v-if="presetsLoading" class="ob-sub"><span class="ob-spinner" /> Loading…</div>
          <p v-else-if="!missingCount && !presetsError" class="ob-sub">You already have every starter design.</p>
          <div v-for="g in starterGroups" :key="g.templateId" class="tour-preset-group">
            <div class="tour-sub-head">{{ g.label }}</div>
            <label
              v-for="p in g.items" :key="p.id"
              class="ob-lib-row" :class="{ selected: picked.has(key(g.templateId, p.id)) || owned.has(key(g.templateId, p.id)), disabled: owned.has(key(g.templateId, p.id)) }"
              @click.prevent="!owned.has(key(g.templateId, p.id)) && togglePick(key(g.templateId, p.id))"
            >
              <span class="ob-checkbox" :class="{ checked: picked.has(key(g.templateId, p.id)) || owned.has(key(g.templateId, p.id)) }"><svg v-if="picked.has(key(g.templateId, p.id)) || owned.has(key(g.templateId, p.id))" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
              <img v-if="p.preview_url" :src="p.preview_url" class="tour-preview" :class="{ wide: g.templateId === 'titlecard' || g.templateId === 'thumbart' }" alt="" loading="lazy" />
              <span class="ob-row-body"><span class="ob-row-title">{{ p.name }}</span></span>
              <span v-if="owned.has(key(g.templateId, p.id))" class="ob-row-status ok">Added</span>
            </label>
          </div>
          <p v-if="presetsError" class="ob-key-status error">{{ presetsError }}</p>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="busy || presetsLoading" @click="goNext">
              <span v-if="busy" class="ob-spinner" />
              {{ [...picked].some(k => !owned.has(k)) ? 'Add and continue' : 'Next' }}
            </button>
          </div>
        </template>

        <!-- ── Radarr / Sonarr ── -->
        <template v-else-if="step === 'arr'">
          <div class="ob-icon">🔔</div>
          <h2 class="ob-title">Radarr and Sonarr</h2>
          <p class="ob-sub">
            Each library now gets its own webhook in Radarr or Sonarr, and each new title is drawn with its
            library's design. Simposter can also tag the titles it manages.
          </p>
          <ArrStep ref="arrRef" preset-id="" preset-free :hooks-default="arrAtStart === 0" />
          <div v-if="arrWarned && arrErrors.length && !hasGroups" class="ob-key-status error">
            Some webhooks weren't added. {{ arrErrors.join(' ') }} Change the address above, or press Next to carry on without them.
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="busy" @click="goNext"><span v-if="busy" class="ob-spinner" /> Next</button>
          </div>
        </template>

        <!-- ── Libraries ── -->
        <template v-else-if="step === 'libraries'">
          <div class="ob-icon">🗂️</div>
          <h2 class="ob-title">Your libraries' artwork plan</h2>
          <p class="ob-sub">
            Each library now has one plan for every piece. This shows what each library does today;
            change any of it, or press Next to keep it.
          </p>
          <GroupRulesStep ref="groupRulesRef" :links="arrLinks" :old-presets="oldPresets" keep-links />
          <div v-if="arrWarned && arrErrors.length" class="ob-key-status error">
            Some Radarr/Sonarr webhooks weren't added. {{ arrErrors.join(' ') }} Go Back to the Radarr and Sonarr step to change the Simposter address, or press Next to carry on without them.
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="busy" @click="goNext"><span v-if="busy" class="ob-spinner" /> Next</button>
          </div>
        </template>

        <!-- ── More ── -->
        <template v-else-if="step === 'more'">
          <div class="ob-icon">🧭</div>
          <h2 class="ob-title">A few more things</h2>
          <div v-if="siloServers.length" class="ob-server-form">
            <div class="ob-server-heading" style="cursor: default;">Silo</div>
            <label v-for="s in siloServers" :key="s.id" class="ob-lib-row" :class="{ selected: siloDraft[s.id] }" @click.prevent="siloDraft[s.id] = !siloDraft[s.id]">
              <span class="ob-checkbox" :class="{ checked: siloDraft[s.id] }"><svg v-if="siloDraft[s.id]" width="12" height="12" viewBox="0 0 12 12" fill="none"><polyline points="2,6 5,9 10,3" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
              <span class="ob-row-body">
                <span class="ob-row-title">Send thumb art as the backdrop{{ siloServers.length > 1 ? ` (${s.name || s.url})` : '' }}</span>
                <span class="ob-row-desc" style="display: block;">Silo shows the backdrop as the thumb, so thumb art goes there.</span>
              </span>
            </label>
          </div>
          <div class="tour-cards">
            <div v-for="m in MORE" :key="m.title" class="tour-card">
              <div>
                <div class="tour-card-title">{{ m.title }}</div>
                <div class="tour-card-text">{{ m.text }}</div>
              </div>
            </div>
          </div>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="busy" @click="goNext"><span v-if="busy" class="ob-spinner" /> Next</button>
          </div>
        </template>

        <!-- ── Finish ── -->
        <template v-else>
          <div class="ob-icon">✅</div>
          <h2 class="ob-title">You're all set</h2>
          <ul class="tour-summary">
            <li v-if="done.presets">Added {{ done.presets }} starter design{{ done.presets === 1 ? '' : 's' }}.</li>
            <li v-if="arrInstances.length > arrAtStart">Added {{ arrInstances.length - arrAtStart === 1 ? 'a Radarr or Sonarr connection' : `${arrInstances.length - arrAtStart} Radarr and Sonarr connections` }}.</li>
            <li v-if="done.tags">Saved the Radarr and Sonarr tag choices.</li>
            <li v-if="hookText">{{ hookText }}</li>
            <li v-if="noPresetWarning" class="tour-warn">{{ noPresetWarning }}</li>
            <li v-if="arrErrors.length">Some Radarr/Sonarr webhooks weren't added. Settings → Connections → Webhooks can add them.</li>
            <li v-if="done.libraries">Saved the libraries' artwork plans.</li>
            <li v-if="done.silo">Saved the Silo thumb art choice.</li>
            <li v-if="!done.presets && !done.tags && !done.libraries && !done.silo && !hookText && !arrErrors.length && arrInstances.length <= arrAtStart">Nothing was changed.</li>
          </ul>
          <p class="ob-sub">You can open this tour again from Settings → General and security, and the full list of changes from What's new on the Help page.</p>
          <div class="ob-actions">
            <button class="ob-btn-ghost" @click="goBack">Back</button>
            <button class="ob-btn-primary" :disabled="busy" @click="finish(true)">Done</button>
          </div>
        </template>
      </div>
    </div>
  </Teleport>
</template>

<style scoped src="./onboarding/onboardingForm.css"></style>
<style scoped>
.tour-changed { margin-top: 0; }
.ob-backdrop {
  position: fixed; inset: 0; z-index: 9000;
  background: rgba(0, 0, 0, 0.75); backdrop-filter: blur(6px);
  display: flex; align-items: center; justify-content: center; padding: 16px;
}
.ob-modal {
  background: var(--surface); border: 1px solid color-mix(in srgb, var(--text-primary) 10%, transparent); border-radius: 16px;
  padding: 32px 28px 24px; width: 100%; max-width: 620px; max-height: 90vh; overflow-y: auto;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.6); display: flex; flex-direction: column; gap: 16px;
}
.ob-modal.wide { max-width: 860px; }
.ob-dots { display: flex; gap: 6px; justify-content: center; }
.ob-dot { width: 8px; height: 8px; border-radius: 50%; background: color-mix(in srgb, var(--text-primary) 15%, transparent); transition: background-color 0.2s; }
.ob-dot.active { background: var(--accent); width: 20px; border-radius: 4px; }
.ob-dot.done { background: color-mix(in srgb, var(--accent) 40%, transparent); }
.ob-icon { font-size: 34px; text-align: center; line-height: 1; }
.ob-title { margin: 0; font-size: var(--fs-heading); font-weight: 700; color: var(--text-primary); text-align: center; }
.ob-sub { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); text-align: center; line-height: 1.5; }
.ob-actions {
  display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap;
  margin-top: 4px; padding-top: 8px; border-top: 1px solid color-mix(in srgb, var(--text-primary) 6%, transparent);
}
.ob-btn-primary {
  padding: 9px 22px; background: var(--accent); color: var(--accent-contrast); border: none; border-radius: 8px;
  font-size: var(--fs-body); font-weight: 700; cursor: pointer; display: flex; align-items: center; gap: 8px;
}
.ob-btn-primary:disabled { opacity: 0.45; cursor: not-allowed; }
.ob-btn-ghost {
  padding: 9px 14px; background: transparent; color: var(--text-secondary); border: none; border-radius: 8px;
  font-size: var(--fs-body); cursor: pointer;
}
.ob-btn-ghost:hover { color: var(--text-primary); }
.ob-spinner {
  display: inline-block; width: 14px; height: 14px; border: 2px solid color-mix(in srgb, var(--text-primary) 25%, transparent);
  border-top-color: currentColor; border-radius: 50%; animation: ob-spin 0.8s linear infinite;
}
@keyframes ob-spin { to { transform: rotate(360deg); } }

.tour-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(250px, 100%), 1fr)); gap: 10px; }
.tour-card {
  display: flex; gap: 10px; padding: 12px; border-radius: 10px;
  background: color-mix(in srgb, var(--text-primary) 3%, transparent); border: 1px solid color-mix(in srgb, var(--text-primary) 7%, transparent);
}
.tour-card-icon { font-size: 20px; line-height: 1.2; }
.tour-card-title { font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
.tour-card-text { font-size: var(--fs-meta); color: var(--text-secondary); line-height: 1.45; margin-top: 2px; }
.tour-sub-head { margin: 6px 0 4px; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-secondary); }
.tour-preset-group { display: flex; flex-direction: column; gap: 6px; }
.tour-preview { width: 34px; height: 51px; object-fit: cover; border-radius: 4px; flex-shrink: 0; }
.tour-preview.wide { width: 72px; height: 40.5px; }
.tour-hooks :deep(select) { max-width: 100%; }
.tour-warn { color: #f5a524; }
:root[data-theme='light'] .tour-warn { color: color-mix(in srgb, #f5a524 55%, black); }
.tour-summary { margin: 0; padding-left: 20px; color: var(--text-primary); font-size: var(--fs-body); line-height: 1.6; }

@media (max-width: 520px) {
  .ob-modal { padding: 22px 16px 18px; }
  .ob-title { font-size: var(--fs-title); }
}

:root[data-theme='light'] .ob-modal { background: var(--surface-soft); }
:root[data-theme='light'] .ob-title,
:root[data-theme='light'] .tour-card-title,
:root[data-theme='light'] .tour-summary { color: var(--text-primary); }
:root[data-theme='light'] .ob-sub,
:root[data-theme='light'] .tour-card-text,
:root[data-theme='light'] .ob-btn-ghost { color: var(--text-secondary); }
</style>
