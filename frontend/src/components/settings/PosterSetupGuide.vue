<script setup lang="ts">
// Poster setup guide (v1.9.47): a few questions, one screen at a time, that
// set how each library gets its posters. Everything it writes is an ordinary
// setting (auto-generate, the library's "Every title" poster plan, MediUX and
// its creator ranking, a preset's "can't be made" fallback, the Arr webhook),
// so Settings shows the result and it can be run again at any time.
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { checkArrWebhook, existingWebhookText, wrongAppWebhookText } from '@/services/arrWebhook'
import { useSettingsStore, type LibraryGroup, type RulePosterMode } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import { getPosterPresets, type PosterPreset } from '@/services/titleWindow'
import { reevaluatePosterModes } from '@/services/posterModes'

const emit = defineEmits<{ (e: 'close', saved: boolean): void }>()
const settings = useSettingsStore()
const apiBase = getApiBase()

type First = 'design' | 'mediux'
type Fallback = 'continue' | 'template' | 'skip'
type GroupAnswers = { auto: boolean; preset: string; first: First; ovOn: boolean; ovPreset: string; defaultBefore: string }

const groups = computed<LibraryGroup[]>(() => settings.libraryGroups.value.filter(g => (g.members || []).length > 0))
const answers = reactive<Record<string, GroupAnswers>>({})
const presets = ref<PosterPreset[]>([])
const presetOptions = ref<Record<string, any>>({})   // "tpl:preset" -> options
const mediuxOn = ref(false)
const creators = ref<string[]>(['', '', '', '', ''])
const preferMediuxArt = ref(false)
const fallback = reactive<Record<string, { action: Fallback; preset: string }>>({})
const loading = ref(true)

const key = (t?: string | null, p?: string | null) => {
  if (!p) return ''
  return p.includes(':') ? p : `${t || 'uniformlogo'}:${p}`
}
const split = (k: string) => {
  const i = k.indexOf(':')
  return i < 0 ? { template_id: 'uniformlogo', preset_id: k } : { template_id: k.slice(0, i), preset_id: k.slice(i + 1) }
}
// The poster presets, plus a library's current preset when the list leaves it out.
const presetList = computed(() => {
  const keys = new Set(presets.value.map(p => `${p.template_id}:${p.preset_id}`))
  const extra: { key: string; name: string }[] = []
  for (const a of Object.values(answers)) {
    if (a.preset && !keys.has(a.preset)) { keys.add(a.preset); extra.push({ key: a.preset, name: split(a.preset).preset_id }) }
  }
  return [...presets.value.map(p => ({ key: `${p.template_id}:${p.preset_id}`, name: p.preset_name })), ...extra]
})
const nameOf = (k: string) => presets.value.find(p => `${p.template_id}:${p.preset_id}` === k)?.preset_name || split(k).preset_id
const kind = (g: LibraryGroup) => (g.mediaType === 'tv' ? 'shows' : 'movies')
const plexMember = (g: LibraryGroup) => (g.members || []).find(m => m.serverId === 'plex-1')
function mappingFor(g: LibraryGroup): any | null {
  const pm = plexMember(g)
  if (!pm) return null
  const list = g.mediaType === 'tv' ? settings.plex.value.tvShowLibraryMappings : settings.plex.value.libraryMappings
  return (list || []).find((m: any) => String(m.id) === String(pm.libraryId)) || null
}

onMounted(async () => {
  presets.value = await getPosterPresets(true)
  try {
    const res = await fetch(`${apiBase}/api/presets`)
    if (res.ok) {
      const data = await res.json()
      const out: Record<string, any> = {}
      for (const [tpl, v] of Object.entries<any>(data || {})) {
        for (const p of v?.presets || []) out[`${tpl}:${p.id}`] = p.options || {}
      }
      presetOptions.value = out
    }
  } catch { /* fallbacks start on "use a poster with text" */ }
  for (const g of groups.value) {
    const src: any = mappingFor(g) || g
    const d = g.posterModeDefault || ''
    answers[g.id] = {
      auto: !!src.autoGenerateEnabled,
      preset: key(src.autoGenerateTemplateId, src.autoGeneratePresetId) || (presets.value[0] ? `${presets.value[0].template_id}:${presets.value[0].preset_id}` : ''),
      first: d === 'mediux' || d === 'mediux_overlay' ? 'mediux' : 'design',
      ovOn: d === 'mediux_overlay',
      ovPreset: key(g.mediuxOverlayTemplateId, g.mediuxOverlayPresetId),
      defaultBefore: d,
    }
  }
  mediuxOn.value = !!settings.mediux.value.enabled
  const rk = settings.mediux.value.creatorRanking || []
  creators.value = [0, 1, 2, 3, 4].map(i => rk[i] || '')
  preferMediuxArt.value = (settings.apiOrder.value || [])[0] === 'mediux'
  loading.value = false
})

// Presets the design-first libraries use: their "can't be made" question is per preset.
const designPresets = computed(() => {
  const out: string[] = []
  for (const g of groups.value) {
    const a = answers[g.id]
    if (a && a.preset && (a.first === 'design' || !mediuxOn.value) && !out.includes(a.preset)) out.push(a.preset)
  }
  for (const k of out) {
    if (!fallback[k]) {
      const o = presetOptions.value[k] || {}
      const act = (o.fallbackPosterAction || 'continue') as Fallback
      fallback[k] = { action: ['continue', 'template', 'skip'].includes(act) ? act : 'continue',
        preset: key(o.fallbackPosterTemplate, o.fallbackPosterPreset) }
    }
  }
  return out
})
const mediuxGroups = computed(() => groups.value.filter(g => mediuxOn.value && answers[g.id]?.first === 'mediux'))
const anyAuto = computed(() => groups.value.some(g => answers[g.id]?.auto))
const arrs = computed(() => settings.arrInstances.value || [])

type Step = 'intro' | 'new' | 'webhooks' | 'mediux' | 'priority' | 'fallback' | 'overlays' | 'summary'
const steps = computed<Step[]>(() => {
  const s: Step[] = ['intro', 'new']
  s.push('mediux')
  if (mediuxOn.value) s.push('priority')
  if (designPresets.value.length) s.push('fallback')
  if (mediuxGroups.value.length) s.push('overlays')
  // Last, once it's known what new titles get: automatic posters, or MediUX first (a webhook prompts it to look).
  if (anyAuto.value || mediuxGroups.value.length) s.push('webhooks')
  s.push('summary')
  return s
})
const step = ref<Step>('intro')
const idx = computed(() => steps.value.indexOf(step.value))
const next = () => { step.value = steps.value[Math.min(idx.value + 1, steps.value.length - 1)]! }
const back = () => { step.value = steps.value[Math.max(idx.value - 1, 0)]! }

// Webhooks: one button per Radarr/Sonarr, with the preset of the library it serves.
const simposterUrl = ref(window.location.origin)
const hook = reactive<Record<string, { busy: boolean; text: string; ok: boolean; exists?: boolean }>>({})
// On reaching this step, look in each Radarr/Sonarr for a Simposter webhook that's already there.
watch(step, async (s) => {
  if (s !== 'webhooks') return
  for (const i of arrs.value) {
    if (hook[i.id]) continue
    const r = await checkArrWebhook(i.id)
    if (r?.status === 'wrong_app' && !hook[i.id]) {
      hook[i.id] = { busy: false, ok: false, text: wrongAppWebhookText(r, i.type === 'sonarr' ? 'Sonarr' : 'Radarr') }
    }
    if (r?.status === 'exists' && !hook[i.id]) {
      hook[i.id] = { busy: false, ok: r.on_import, exists: true,
        text: existingWebhookText(r, i.type === 'sonarr' ? 'Sonarr' : 'Radarr') }
    }
  }
})
function presetForArr(type: string): string {
  const mt = type === 'sonarr' ? 'tv' : 'movie'
  const g = groups.value.find(x => x.mediaType === mt && answers[x.id]?.auto)
    // MediUX first without automatic posters: the webhook only wakes MediUX first; the preset in its URL isn't drawn.
    || mediuxGroups.value.find(x => x.mediaType === mt)
  return g ? answers[g.id]!.preset : ''
}
async function setUpWebhook(inst: { id: string; type: string }) {
  const p = presetForArr(inst.type)
  hook[inst.id] = { busy: true, text: '', ok: false }
  try {
    const { template_id, preset_id } = split(p)
    const res = await fetch(`${apiBase}/api/arr/${encodeURIComponent(inst.id)}/webhook`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ simposter_url: simposterUrl.value.trim(), template_id, preset_id }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) hook[inst.id] = { busy: false, ok: false, text: data.detail || `Failed (${res.status})` }
    else if (data.status === 'created') hook[inst.id] = { busy: false, ok: true, text: 'Webhook created' }
    else if (data.status === 'exists') hook[inst.id] = { busy: false, ok: true, exists: true, text: `Already set up${data.name ? ` ("${data.name}")` : ''}` }
    else hook[inst.id] = { busy: false, ok: false, text: data.error || 'Failed' }
  } catch {
    hook[inst.id] = { busy: false, ok: false, text: 'Failed' }
  }
}

// What each library ends up doing, in words (the summary screen).
function sentence(g: LibraryGroup): string {
  const a = answers[g.id]
  if (!a) return ''
  const k = kind(g)
  const design = nameOf(a.preset)
  if (mediuxOn.value && a.first === 'mediux') {
    const ov = a.ovOn ? `, with ${a.ovPreset ? nameOf(a.ovPreset) : design}'s overlays` : ''
    const fb = a.auto ? `If none of your ranked creators has one, ${design} is used until one posts.`
      : 'If none of your ranked creators has one, its poster stays as it is (tick automatic posters in the first step to use your preset instead).'
    return `All ${k} get a poster from your best-ranked MediUX creator${ov}. ${fb} Existing ${k} get theirs when you save.`
  }
  const f = fallback[a.preset]
  const fbText = !f || f.action === 'continue' ? 'a poster with text is used'
    : f.action === 'template' ? `${f.preset ? nameOf(f.preset) : 'another preset'} is used until it can`
    : 'the current poster stays until it can'
  const art = mediuxOn.value && preferMediuxArt.value ? ' MediUX artwork from your ranked creators comes first.' : ''
  return a.auto
    ? `New ${k} get a ${design} poster.${art} When ${design} can't be made (no textless poster or logo), ${fbText}. Existing ${k} are left as they are (use Batch Edit for them).`
    : `Nothing is made for new ${k} on its own. You make posters in the editor or Batch Edit.`
}

const saving = ref(false)
const error = ref('')
async function save() {
  saving.value = true
  error.value = ''
  try {
    // Reload first so the save below doesn't send back store values that other
    // pages have changed since this one loaded; the guide's answers go on top.
    await settings.load()
    if (settings.error.value) throw new Error(String(settings.error.value))
    // Per library: auto-generate (Plex libraries keep it on the Plex mapping), plan, MediUX overlays.
    const on = (o: any, a: GroupAnswers) => {
      const { template_id, preset_id } = split(a.preset)
      return { ...o, autoGenerateEnabled: a.auto, autoGeneratePresetId: a.preset ? preset_id : o.autoGeneratePresetId,
        autoGenerateTemplateId: a.preset ? template_id : o.autoGenerateTemplateId }
    }
    const mapUpdate = (list: any[] | undefined, mt: 'movie' | 'tv') => (list || []).map((m: any) => {
      const g = groups.value.find(x => x.mediaType === mt && plexMember(x) && String(plexMember(x)!.libraryId) === String(m.id))
      return g && answers[g.id] ? on(m, answers[g.id]!) : m
    })
    settings.plex.value = {
      ...settings.plex.value,
      libraryMappings: mapUpdate(settings.plex.value.libraryMappings, 'movie'),
      tvShowLibraryMappings: mapUpdate(settings.plex.value.tvShowLibraryMappings, 'tv'),
    }
    const changedDefault: string[] = []
    settings.libraryGroups.value = settings.libraryGroups.value.map(g => {
      const a = answers[g.id]
      if (!a) return g
      let next: LibraryGroup = plexMember(g) ? { ...g } : on(g, a)
      let mode: RulePosterMode | null = null
      if (mediuxOn.value && a.first === 'mediux') mode = a.ovOn ? 'mediux_overlay' : 'mediux'
      // A library already on Keep server poster / Server poster + overlays stays so when it answered Simposter design
      // but kept that default: the guide only switches between design and MediUX.
      else if (a.defaultBefore === 'leave_alone' || a.defaultBefore === 'overlay_only') mode = a.defaultBefore as RulePosterMode
      if ((mode || '') !== (a.defaultBefore || '')) changedDefault.push(g.id)
      const ov = mode === 'mediux_overlay' && a.ovPreset ? split(a.ovPreset) : null
      next = { ...next, posterModeDefault: mode,
        mediuxOverlayTemplateId: ov ? ov.template_id : (next.mediuxOverlayTemplateId ?? null),
        mediuxOverlayPresetId: ov ? ov.preset_id : (next.mediuxOverlayPresetId ?? null) }
      return next
    })
    // MediUX and its ranking; MediUX artwork first in the source order when asked.
    settings.mediux.value = { ...settings.mediux.value, enabled: mediuxOn.value,
      creatorRanking: creators.value.map(c => c.trim()).filter(Boolean).slice(0, 5) }
    if (mediuxOn.value) {
      const order = (settings.apiOrder.value || []).filter(s => s !== 'mediux')
      settings.apiOrder.value = preferMediuxArt.value ? ['mediux', ...order] : [...order, 'mediux']
    }
    // "Can't be made yet" needs the retry queue to switch back when it can.
    if (designPresets.value.some(k => fallback[k]?.action !== 'continue')) {
      settings.automation.value = { ...settings.automation.value, retryUntilTemplateMet: true }
    }
    await settings.save()
    if (settings.error.value) throw new Error(String(settings.error.value))
    // Each design preset's fallback (only the six fallback fields are sent; the rest is kept).
    for (const k of designPresets.value) {
      const f = fallback[k]
      if (!f) continue
      const o = presetOptions.value[k] || {}
      const fb = f.action === 'template' && f.preset ? split(f.preset) : null
      const want = {
        fallbackPosterAction: f.action === 'template' && !fb ? 'continue' : f.action,
        fallbackPosterTemplate: fb ? fb.template_id : null, fallbackPosterPreset: fb ? fb.preset_id : null,
        fallbackLogoAction: fb ? 'template' : (o.fallbackLogoAction || 'continue'),
        fallbackLogoTemplate: fb ? fb.template_id : (o.fallbackLogoTemplate ?? null),
        fallbackLogoPreset: fb ? fb.preset_id : (o.fallbackLogoPreset ?? null),
      }
      if ((o.fallbackPosterAction || 'continue') === want.fallbackPosterAction && (o.fallbackPosterPreset ?? null) === want.fallbackPosterPreset
        && (o.fallbackLogoAction || 'continue') === want.fallbackLogoAction && (o.fallbackLogoPreset ?? null) === want.fallbackLogoPreset) continue
      const { template_id, preset_id } = split(k)
      const res = await fetch(`${apiBase}/api/presets/save`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ template_id, preset_id, name: nameOf(k), options: want }),
      })
      if (!res.ok) throw new Error(`Couldn't save ${nameOf(k)}'s fallback`)
    }
    for (const id of changedDefault) await reevaluatePosterModes(id)
    emit('close', true)
  } catch (e) {
    error.value = (e as Error).message || 'Could not save'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="psg-overlay" @click.self="emit('close', false)">
    <div class="psg" role="dialog" aria-label="Poster setup guide">
      <div class="psg-head">
        <span class="psg-title">Poster setup</span>
        <span class="psg-count">{{ idx + 1 }} of {{ steps.length }}</span>
        <button type="button" class="psg-x" aria-label="Close" @click="emit('close', false)">×</button>
      </div>

      <div v-if="loading" class="psg-body">Loading…</div>
      <div v-else-if="!groups.length" class="psg-body">
        <p>Add a library in Settings → Libraries first. Each library is set up on its own here.</p>
      </div>
      <div v-else class="psg-body">
        <template v-if="step === 'intro'">
          <h3>How should your libraries get posters?</h3>
          <p>A few questions, answered per library ({{ groups.map(g => g.name || kind(g)).join(', ') }}). Movies and shows can work differently.</p>
          <p class="psg-note">Everything here is also in Settings, so you can change it later or run this guide again. A title you set by hand in the editor keeps its own plan.</p>
        </template>

        <template v-else-if="step === 'new'">
          <h3>Make a poster for new titles automatically?</h3>
          <p>When a title is added to your library, Simposter makes its poster with the preset you pick.</p>
          <div v-for="g in groups" :key="g.id" class="psg-row">
            <label class="psg-check"><input v-model="answers[g.id]!.auto" type="checkbox" /> {{ g.name || kind(g) }}</label>
            <select v-model="answers[g.id]!.preset" class="psg-select" :aria-label="`Preset for ${g.name}`">
              <option v-for="p in presetList" :key="p.key" :value="p.key">{{ p.name }}</option>
            </select>
          </div>
          <p class="psg-note">If a library will use MediUX (auto pick), this preset is its fallback when your creators have nothing. That only works with the box ticked.</p>
        </template>

        <template v-else-if="step === 'webhooks'">
          <h3>Posters the moment a title arrives?</h3>
          <p>Radarr and Sonarr can tell Simposter as soon as they import a title, instead of waiting for the next library scan.</p>
          <template v-if="arrs.length">
            <label class="psg-label">Address Radarr and Sonarr use to reach Simposter</label>
            <input v-model="simposterUrl" class="psg-input" placeholder="http://simposter:8003" />
            <div v-for="i in arrs" :key="i.id" class="psg-row">
              <span>{{ i.name || i.type }} ({{ i.type === 'sonarr' ? 'shows' : 'movies' }})</span>
              <button v-if="!hook[i.id]?.exists" type="button" class="psg-btn" :disabled="hook[i.id]?.busy || !presetForArr(i.type)" @click="setUpWebhook(i)">
                {{ hook[i.id]?.busy ? 'Setting up…' : 'Set up webhook' }}
              </button>
              <span v-if="hook[i.id]?.text" :class="hook[i.id]!.ok ? 'psg-ok' : 'psg-err'">{{ hook[i.id]!.text }}</span>
            </div>
            <p class="psg-note">Skip this if you don't want it; library scans still find new titles.</p>
          </template>
          <p v-else class="psg-note">No Radarr or Sonarr is connected. Add them in Settings → Media Servers, then run this guide again. Library scans still find new titles.</p>
        </template>

        <template v-else-if="step === 'mediux'">
          <h3>Use MediUX posters?</h3>
          <p>MediUX has posters made by the community. Simposter can use the creators you like best.</p>
          <div class="psg-choice">
            <label><input v-model="mediuxOn" type="radio" :value="true" /> Yes</label>
            <label><input v-model="mediuxOn" type="radio" :value="false" /> No</label>
          </div>
          <template v-if="mediuxOn">
            <label class="psg-label">Your favourite creators, best first (up to 5, their MediUX user names)</label>
            <div class="psg-creators">
              <input v-for="(_c, i) in creators" :key="i" v-model="creators[i]" class="psg-input" :placeholder="`#${i + 1}`" />
            </div>
            <p class="psg-note">Only these creators are used. A title moves to a better-ranked creator's poster when one posts it.</p>
          </template>
        </template>

        <template v-else-if="step === 'priority'">
          <h3>MediUX (auto pick), or your own design first?</h3>
          <div v-for="g in groups" :key="g.id" class="psg-block">
            <strong>{{ g.name || kind(g) }}</strong>
            <label class="psg-radio"><input v-model="answers[g.id]!.first" type="radio" value="mediux" />
              MediUX (auto pick): your best-ranked creator's poster{{ answers[g.id]!.auto ? `; ${nameOf(answers[g.id]!.preset)} when none of them has it` : '' }}</label>
            <p v-if="answers[g.id]!.first === 'mediux' && !answers[g.id]!.auto" class="psg-warn">
              With automatic posters off, a title none of your creators has keeps its current poster.
              <button type="button" class="psg-link" @click="answers[g.id]!.auto = true">Use {{ nameOf(answers[g.id]!.preset) }} for those</button>
            </p>
            <label class="psg-radio"><input v-model="answers[g.id]!.first" type="radio" value="design" />
              {{ nameOf(answers[g.id]!.preset) }} first</label>
          </div>
          <label v-if="groups.some(g => answers[g.id]?.first === 'design')" class="psg-check psg-gap">
            <input v-model="preferMediuxArt" type="checkbox" />
            For your own design, take the artwork from your MediUX creators first (then TMDb and the others)
          </label>
        </template>

        <template v-else-if="step === 'fallback'">
          <h3>When your preset can't be made yet</h3>
          <p>A preset that needs a textless poster or a logo can't be made until one exists. Meanwhile:</p>
          <div v-for="k in designPresets" :key="k" class="psg-block">
            <strong>{{ nameOf(k) }}</strong>
            <label class="psg-radio"><input v-model="fallback[k]!.action" type="radio" value="continue" /> Use a poster with text</label>
            <label class="psg-radio"><input v-model="fallback[k]!.action" type="radio" value="template" /> Use another preset
              <select v-model="fallback[k]!.preset" class="psg-select" :disabled="fallback[k]!.action !== 'template'" aria-label="Fallback preset">
                <option value="">Pick one</option>
                <option v-for="p in presets.filter(x => `${x.template_id}:${x.preset_id}` !== k)" :key="p.template_id + p.preset_id" :value="`${p.template_id}:${p.preset_id}`">{{ p.preset_name }}</option>
              </select>
            </label>
            <label class="psg-radio"><input v-model="fallback[k]!.action" type="radio" value="skip" /> Leave the current poster</label>
          </div>
          <p class="psg-note">With another preset or Leave, Simposter keeps trying and switches to your preset once it can be made.</p>
        </template>

        <template v-else-if="step === 'overlays'">
          <h3>Overlays on MediUX posters?</h3>
          <div v-for="g in mediuxGroups" :key="g.id" class="psg-row">
            <label class="psg-check"><input v-model="answers[g.id]!.ovOn" type="checkbox" /> {{ g.name || kind(g) }}</label>
            <select v-model="answers[g.id]!.ovPreset" class="psg-select" :disabled="!answers[g.id]!.ovOn" aria-label="Overlays from">
              <option value="">Overlays from {{ nameOf(answers[g.id]!.preset) }}</option>
              <option v-for="p in presets.filter(x => x.has_overlays)" :key="p.template_id + p.preset_id" :value="`${p.template_id}:${p.preset_id}`">Overlays from {{ p.preset_name }}</option>
            </select>
          </div>
          <p class="psg-note">The overlays saved in that preset (ratings, resolution and so on) are drawn on the creator's poster. A title can use other overlays from its editor.</p>
        </template>

        <template v-else-if="step === 'summary'">
          <h3>Here's what will happen</h3>
          <ul class="psg-summary">
            <li v-for="g in groups" :key="g.id"><strong>{{ g.name || kind(g) }}:</strong> {{ sentence(g) }}</li>
          </ul>
          <p class="psg-note">Titles with a plan set by hand, or matched by a label or tag rule, keep theirs.</p>
          <p v-if="error" class="psg-err">{{ error }}</p>
        </template>
      </div>

      <div class="psg-foot">
        <button v-if="idx > 0" type="button" class="psg-btn" :disabled="saving" @click="back">Back</button>
        <span class="psg-spacer" />
        <button v-if="step !== 'summary'" type="button" class="psg-btn psg-primary" :disabled="loading || !groups.length" @click="next">Next</button>
        <button v-else type="button" class="psg-btn psg-primary" :disabled="saving" @click="save">{{ saving ? 'Saving…' : 'Save' }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.psg-overlay { position: fixed; inset: 0; z-index: 1000; display: flex; align-items: center; justify-content: center; background: rgba(0, 0, 0, 0.6); }
.psg { width: min(620px, 94vw); max-height: 88vh; display: flex; flex-direction: column; border-radius: 12px; border: 1px solid var(--border); background: var(--surface, #12161f); color: var(--text-primary); }
.psg-head { display: flex; align-items: center; gap: 10px; padding: 14px 18px; border-bottom: 1px solid var(--border); }
.psg-title { font-weight: 600; }
.psg-count { font-size: var(--fs-caption); color: var(--text-tertiary); }
.psg-x { margin-left: auto; background: none; border: none; color: var(--text-secondary); font-size: 20px; cursor: pointer; }
.psg-body { padding: 16px 18px; overflow: auto; display: flex; flex-direction: column; gap: 10px; font-size: var(--fs-small); }
.psg-body h3 { margin: 0; font-size: 1.05rem; }
.psg-body p { margin: 0; color: var(--text-secondary); line-height: 1.4; }
.psg-note { font-size: var(--fs-caption); color: var(--text-tertiary) !important; }
.psg-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.psg-block { display: flex; flex-direction: column; gap: 6px; padding: 10px; border: 1px solid var(--border); border-radius: 8px; }
.psg-check, .psg-radio { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.psg input[type='radio'], .psg input[type='checkbox'] { width: auto; flex: none; margin: 0; }
.psg-choice label { display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }
.psg-check { min-width: 160px; }
.psg-gap { margin-top: 4px; }
.psg-choice { display: flex; gap: 18px; }
.psg-label { font-size: var(--fs-caption); color: var(--text-secondary); }
.psg-input, .psg-select { padding: 6px 10px; border-radius: 6px; border: 1px solid var(--border); background: var(--input-bg, rgba(255, 255, 255, 0.04)); color: inherit; font-size: var(--fs-small); }
.psg-creators { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 6px; }
.psg-summary { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 8px; line-height: 1.4; }
.psg-ok { color: var(--accent); font-size: var(--fs-caption); }
.psg-err { color: #f87171; font-size: var(--fs-caption); }
.psg-foot { display: flex; align-items: center; gap: 8px; padding: 12px 18px; border-top: 1px solid var(--border); }
.psg-spacer { flex: 1; }
.psg-btn { padding: 7px 14px; border-radius: 8px; border: 1px solid var(--border); background: transparent; color: var(--text-primary); cursor: pointer; font-size: var(--fs-small); }
.psg-btn:disabled { opacity: 0.5; cursor: default; }
.psg-primary { background: var(--accent); border-color: var(--accent); color: #0b1220; font-weight: 600; }
.psg-warn { margin: 4px 0 0 24px; font-size: 0.85em; color: var(--warning, #e0a83b); }
.psg-link { background: none; border: 0; padding: 0; margin-left: 4px; color: var(--accent, #3ddbb0); cursor: pointer; text-decoration: underline; font: inherit; }
</style>
