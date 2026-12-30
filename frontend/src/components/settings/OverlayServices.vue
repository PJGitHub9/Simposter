<script setup lang="ts">
// Settings, Overlay data: where ratings come from, and one open card per
// service overlays can read. Keys are edited on the store; the page's Save sends them.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch, type Ref } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { useServerless } from '@/composables/useServerless'
import { getApiBase } from '@/services/apiBase'
import { confirmDialog } from '@/composables/useConfirm'
import StatusBadge from '@/components/ui/StatusBadge.vue'

const props = defineProps<{ unsavedChanges: boolean; changed?: boolean }>()
const store = useSettingsStore()
const { serverless } = useServerless()

// ---- Ratings: the media server's own (read during scans, no key), TMDb's user
// score (audience only) or an MDBList source (backend/server_ratings.py).
const serverRatingSources = [
  { value: 'server', label: 'Your media server' },
  { value: 'plex', label: 'Plex' },
  { value: 'jellyfin', label: 'Jellyfin / Emby' },
]
const SERVER_SOURCE_VALUES = new Set(serverRatingSources.map(s => s.value))
const mdblistSources = [
  { value: 'imdb', label: 'IMDb' },
  { value: 'tomatoes', label: 'Rotten Tomatoes (critics)' },
  { value: 'tomatoesaudience', label: 'Rotten Tomatoes (audience)' },
  { value: 'trakt', label: 'Trakt' },
  { value: 'metacritic', label: 'Metacritic' },
  { value: 'metacriticuser', label: 'Metacritic (users)' },
  { value: 'letterboxd', label: 'Letterboxd' },
  { value: 'myanimelist', label: 'MyAnimeList' },
  { value: 'score', label: 'MDBList score' },
]
// Only the servers you have, plus whatever is picked now.
function shownServerSources(picked: string) {
  const kinds = (store.mediaServers.value || []).filter(s => s.enabled).map(s => s.type)
  return serverRatingSources.filter(s => s.value === picked || s.value === 'server'
    || (s.value === 'plex' ? store.plexActive.value : kinds.includes('jellyfin') || kinds.includes('emby')))
}
const hasMdblist = computed(() => !!store.mdblist.value.apiKey)
// With no media server the server choices can't produce anything: show what is
// used instead (server_ratings.MDBLIST_FALLBACK). Opening the page changes nothing.
const audience = computed({
  get: () => {
    const v = store.mdblist.value.audienceRatingSource
    if (!(serverless.value && SERVER_SOURCE_VALUES.has(v))) return v
    return hasMdblist.value ? 'imdb' : 'tmdb'
  },
  set: (v: string) => { touched.ratings = true; store.mdblist.value.audienceRatingSource = v },
})
const criticNone = computed(() => serverless.value && !hasMdblist.value && SERVER_SOURCE_VALUES.has(store.mdblist.value.criticRatingSource))
const critic = computed({
  get: () => {
    const v = store.mdblist.value.criticRatingSource
    return serverless.value && hasMdblist.value && SERVER_SOURCE_VALUES.has(v) ? 'tomatoes' : v
  },
  set: (v: string) => { touched.ratings = true; store.mdblist.value.criticRatingSource = v },
})
const needsKey = (v: string) => !hasMdblist.value && mdblistSources.some(s => s.value === v)
const audienceHelp = computed(() => needsKey(audience.value) ? `Needs an MDBList key. Until then: ${serverless.value ? 'TMDb' : 'your server, then TMDb'}.`
  : SERVER_SOURCE_VALUES.has(audience.value) ? "TMDb's score when no server has one." : '')
const criticHelp = computed(() => criticNone.value ? 'Needs an MDBList key.'
  : needsKey(critic.value) ? `Needs an MDBList key. Until then: ${serverless.value ? 'no critic rating' : 'your server'}.` : '')

// ---- The services
type Id = 'mdblist' | 'omdb' | 'wetrakr' | 'simkl' | 'floppy' | 'maintainerr' | 'seerr'
type Field = {
  label: string; get: () => string; set: (v: string) => void; secret?: boolean; placeholder: string; optional?: boolean
  help?: string; link?: { text: string; url: string }; helpAfter?: string
}
type Service = { id: Id; name: string; what: string; fields: Field[]; more?: string; signIn?: string }

const touched = reactive<Partial<Record<Id | 'ratings', boolean>>>({})
function field<T extends object>(id: Id, model: Ref<T>, key: keyof T, rest: Omit<Field, 'get' | 'set'>): Field {
  return {
    ...rest,
    get: () => String(model.value[key] ?? ''),
    set: v => { touched[id] = true; tests[id] = undefined; model.value[key] = v as T[keyof T] },
  }
}
const GROUPS: { title: string; what: string; services: Service[] }[] = [
  {
    title: 'Ratings and awards', what: 'Scores and awards on posters.',
    services: [
      { id: 'mdblist', name: 'MDBList', what: 'IMDb, Rotten Tomatoes, Trakt and more. Awards and lists too.',
        more: "Kometa overlay files that use mdblist_list need it. The free key has a daily limit; results are stored, and how often they're fetched again is set in System, Tasks.",
        fields: [field('mdblist', store.mdblist, 'apiKey', { label: 'API key', secret: true, placeholder: 'Paste your key', help: 'Free at', link: { text: 'mdblist.com/preferences', url: 'https://mdblist.com/preferences/' } })] },
      { id: 'omdb', name: 'OMDb', what: 'Awards, if you don\'t use MDBList.',
        more: 'With both keys set, MDBList is asked first. 1,000 lookups a day; results are stored.',
        fields: [field('omdb', store.omdb, 'apiKey', { label: 'API key', secret: true, placeholder: 'Paste your key', help: 'Free at', link: { text: 'omdbapi.com', url: 'https://www.omdbapi.com/apikey.aspx' } })] },
    ],
  },
  {
    title: 'Lists', what: 'Show an overlay only on titles in a list.',
    services: [
      { id: 'wetrakr', name: 'WeTrakr', what: 'Public lists, and your own watchlist.', signIn: 'Only for your private and tracking lists.',
        more: "Simposter doesn't need the client secret or the redirect URL (any value works there). Free for personal use.",
        fields: [field('wetrakr', store.wetrakr, 'clientId', { label: 'Client ID', secret: true, placeholder: 'Paste the Client ID (not the secret)', help: 'Create an app at', link: { text: 'wetrakr.com, Settings, API', url: 'https://wetrakr.com/profile/settings/api' } })] },
      { id: 'simkl', name: 'SIMKL', what: 'Your SIMKL lists.', signIn: 'Every SIMKL list needs it.',
        more: "That app type has no secret and supports the code sign-in; Client IDs of older SIMKL apps don't work. Custom lists need SIMKL PRO or VIP.",
        fields: [field('simkl', store.simkl, 'clientId', { label: 'Client ID', secret: true, placeholder: 'Paste the Client ID', help: 'New app at', link: { text: 'simkl.com/settings/developer', url: 'https://simkl.com/settings/developer/' }, helpAfter: ', type "TV, devices & command line".' })] },
      { id: 'floppy', name: 'Floppy', what: 'Lists on your own Floppy server.',
        fields: [
          field('floppy', store.floppy, 'url', { label: 'Address', placeholder: 'http://192.168.1.10:8000', help: 'With the port. Changing it needs the token again.' }),
          field('floppy', store.floppy, 'token', { label: 'App token', secret: true, placeholder: 'flp_...', help: 'Floppy: Settings, Integrations, App tokens. Scope lists:read.' }),
        ] },
    ],
  },
  {
    title: 'Dates and requests', what: 'What your other apps know about a title.',
    services: [
      { id: 'maintainerr', name: 'Maintainerr', what: '"Leaving soon" dates.',
        more: "Values: {leaving}, {leaving_date}, {leaving_day}, {leaving_days}, and \"Show when\" rules on the removal date. Needs Maintainerr 3.20 or newer and a media server. Turn off Maintainerr's own overlays for these items.",
        fields: [
          field('maintainerr', store.maintainerr, 'url', { label: 'Address', placeholder: 'http://192.168.1.10:6246', help: 'With the port. Changing it needs the key again.' }),
          field('maintainerr', store.maintainerr, 'apiKey', { label: 'API key', optional: true, secret: true, placeholder: 'Only if a proxy needs it', help: 'Sent as X-Api-Key.' }),
        ] },
      { id: 'seerr', name: 'Seerr', what: 'Who requested a title. Overseerr and Jellyseerr work too.',
        more: 'Values: {requested_by}, {requested_by_all}, {requested_date}, {request_count}, {days_since_request}, {approved_by}, {seerr_status}, "Show when" rules and the requester\'s avatar. Declined requests are ignored.',
        fields: [
          field('seerr', store.seerr, 'url', { label: 'Address', placeholder: 'http://192.168.1.10:5055', help: 'With the port. Changing it needs the key again.' }),
          field('seerr', store.seerr, 'apiKey', { label: 'API key', secret: true, placeholder: 'Paste your key', help: 'Seerr: Settings, General.' }),
        ] },
    ],
  },
]
const filled = (s: Service) => s.fields.every(f => f.optional || !!f.get())
function badge(s: Service): { text: string; tone: 'success' | 'neutral' | 'warning' } {
  if (signIn.value[s.id]?.connected) return { text: 'Connected', tone: 'success' }
  if (filled(s)) return s.id === 'simkl' ? { text: 'Connect your account', tone: 'warning' } : { text: 'Set up', tone: 'success' }
  return s.fields.some(f => !f.optional && f.get()) ? { text: 'Not finished', tone: 'warning' } : { text: 'Not set', tone: 'neutral' }
}
watch(() => props.changed, on => { if (!on) for (const k of Object.keys(touched) as (keyof typeof touched)[]) delete touched[k] })
const unsaved = (id: keyof typeof touched) => !!props.changed && !!touched[id]

// ---- Test buttons: they use what is typed, saved or not.
type Result = { ok: boolean; message: string }
const tests = reactive<Partial<Record<Id, Result>>>({})
const testing = reactive<Partial<Record<Id, boolean>>>({})
function testCall(id: Id): [string, Record<string, unknown>] {
  switch (id) {
    case 'mdblist': return ['/api/test-mdblist', { api_key: store.mdblist.value.apiKey }]
    case 'omdb': return ['/api/test-omdb', { api_key: store.omdb.value.apiKey }]
    case 'wetrakr': return ['/api/list-sources/wetrakr/test', { client_id: store.wetrakr.value.clientId }]
    case 'simkl': return ['/api/list-sources/simkl/test', { client_id: store.simkl.value.clientId }]
    case 'floppy': return ['/api/list-sources/floppy/test', { url: store.floppy.value.url, token: store.floppy.value.token }]
    case 'maintainerr': return ['/api/maintainerr/test', { url: store.maintainerr.value.url, apiKey: store.maintainerr.value.apiKey }]
    case 'seerr': return ['/api/seerr/test', { url: store.seerr.value.url, apiKey: store.seerr.value.apiKey }]
  }
}
async function test(id: Id) {
  testing[id] = true
  tests[id] = undefined
  const [path, body] = testCall(id)
  try {
    const res = await fetch(`${getApiBase()}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const d = await res.json()
    const ok = d.ok === true || d.status === 'ok'
    tests[id] = { ok, message: d.message || d.error || (ok ? 'It works.' : 'No answer.') }
  } catch {
    tests[id] = { ok: false, message: "Couldn't reach Simposter to run the test." }
  }
  testing[id] = false
}

// ---- "Approve this code" sign-ins (WeTrakr, SIMKL). The tokens stay on the server.
type SignIn = { configured: boolean; connected: boolean; username?: string | null }
type Code = { code: string; url: string; urlComplete?: string | null }
const signIn = ref<Record<string, SignIn>>({})
const codes = reactive<Record<string, Code | null>>({})
const signInError = reactive<Record<string, string>>({})
const timers: Record<string, number> = {}
let gone = false

async function loadSignIns() {
  try {
    const res = await fetch(`${getApiBase()}/api/list-sources/status`)
    if (res.ok) signIn.value = await res.json()
  } catch { /* keep what we have */ }
}
function stopPolling(id: string) {
  window.clearTimeout(timers[id])
  delete timers[id]
}
async function connect(id: Id) {
  signInError[id] = ''
  stopPolling(id)
  let d: { user_code?: string; verification_url?: string; verification_url_complete?: string | null; interval?: number; detail?: string }
  try {
    const res = await fetch(`${getApiBase()}/api/list-sources/${id}/connect`, { method: 'POST' })
    d = await res.json()
    if (!res.ok) { signInError[id] = d.detail || "Couldn't start the sign-in."; return }
  } catch { signInError[id] = "Couldn't reach Simposter."; return }
  codes[id] = { code: d.user_code || '', url: d.verification_url || '', urlComplete: d.verification_url_complete }
  const every = Math.max(Number(d.interval) || 5, 2) * 1000
  const poll = async () => {
    try {
      const r = await (await fetch(`${getApiBase()}/api/list-sources/${id}/connect/poll`, { method: 'POST' })).json()
      // The page closed (or Cancel was pressed) while this check was under way.
      if (gone || !(id in timers)) return
      if (r.status === 'pending') { timers[id] = window.setTimeout(poll, every); return }
      stopPolling(id)
      codes[id] = null
      if (r.status === 'connected') await loadSignIns()
      else signInError[id] = r.error || "The sign-in didn't finish."
    } catch {
      if (!gone && id in timers) timers[id] = window.setTimeout(poll, every)
    }
  }
  timers[id] = window.setTimeout(poll, every)
}
function cancel(id: Id) { stopPolling(id); codes[id] = null }
async function disconnect(id: Id) {
  if (!(await confirmDialog({
    title: 'Disconnect this account?', message: 'Lists that need the sign-in stop updating until you connect again.',
    confirmLabel: 'Disconnect', danger: true,
  }))) return
  await fetch(`${getApiBase()}/api/list-sources/${id}/connect`, { method: 'DELETE' }).catch(() => null)
  await loadSignIns()
}
const canConnect = (id: Id) => !!signIn.value[id]?.configured && !unsaved(id)
onMounted(loadSignIns)
// A key can sign in once it is saved.
watch(() => props.unsavedChanges, (now, before) => { if (before && !now) void loadSignIns() })
onBeforeUnmount(() => { gone = true; Object.keys(timers).forEach(stopPolling) })
</script>

<template>
  <div class="tab-content os">
    <section v-for="(g, gi) in GROUPS" :key="g.title" class="os-group" :aria-label="g.title">
      <header class="os-group-head">
        <h2>{{ g.title }}</h2>
        <p>{{ g.what }}</p>
      </header>
      <div class="os-grid">
        <article v-if="gi === 0" class="os-card" :class="{ unsaved: unsaved('ratings') }" data-card="Overlay ratings">
          <header class="os-head">
            <span class="os-mark" aria-hidden="true">★</span>
            <div class="os-title"><h3>Overlay ratings</h3><p>Where the two scores on overlays come from.</p></div>
          </header>
          <div class="os-field" data-setting="Audience rating" data-help="Where the audience_rating overlay value comes from">
            <label for="os-audience">Audience rating</label>
            <select id="os-audience" v-model="audience">
              <optgroup label="No key needed">
                <template v-if="!serverless">
                  <option v-for="s in shownServerSources(audience)" :key="s.value" :value="s.value">{{ s.label }}</option>
                </template>
                <option value="tmdb">TMDb (user score)</option>
              </optgroup>
              <optgroup label="With an MDBList key">
                <option v-for="s in mdblistSources" :key="s.value" :value="s.value">{{ s.label }}</option>
              </optgroup>
            </select>
            <p v-if="audienceHelp" class="os-help" :class="{ warn: needsKey(audience) }">{{ audienceHelp }}</p>
          </div>
          <div class="os-field" data-setting="Critic rating" data-help="Where the critic_rating overlay value comes from">
            <label for="os-critic">Critic rating</label>
            <select id="os-critic" v-model="critic">
              <option v-if="criticNone" :value="store.mdblist.value.criticRatingSource">None yet</option>
              <optgroup v-if="!serverless" label="No key needed">
                <option v-for="s in shownServerSources(critic)" :key="s.value" :value="s.value">{{ s.label }}</option>
              </optgroup>
              <optgroup label="With an MDBList key">
                <option v-for="s in mdblistSources" :key="s.value" :value="s.value">{{ s.label }}</option>
              </optgroup>
            </select>
            <p v-if="criticHelp" class="os-help" :class="{ warn: needsKey(critic) }">{{ criticHelp }}</p>
          </div>
          <details class="os-more">
            <summary>More</summary>
            <p>These are the audience_rating and critic_rating values, 0 to 10. "Your media server" is the first one, in Connections order, that has a rating. Plex gives the library's audience rating (as Kometa uses), Jellyfin and Emby the community rating. TMDb has no critic score.</p>
          </details>
        </article>

        <article v-for="s in g.services" :key="s.id" class="os-card" :class="{ unsaved: unsaved(s.id) }" :data-card="s.name">
          <header class="os-head">
            <span class="os-mark" :class="{ on: filled(s) }" aria-hidden="true">{{ s.name[0] }}</span>
            <div class="os-title"><h3>{{ s.name }}</h3><p>{{ s.what }}</p></div>
            <StatusBadge :tone="badge(s).tone">{{ badge(s).text }}</StatusBadge>
          </header>
          <div v-for="(f, i) in s.fields" :key="f.label" class="os-field" :data-setting="`${s.name} ${f.label}`" :data-help="s.what">
            <label :for="`os-${s.id}-${i}`">{{ f.label }}<span v-if="f.optional" class="os-opt"> (optional)</span></label>
            <div class="os-input">
              <input :id="`os-${s.id}-${i}`" :value="f.get()" :type="f.secret ? 'password' : 'text'" :placeholder="f.placeholder"
                autocomplete="off" spellcheck="false" @input="f.set(($event.target as HTMLInputElement).value)" />
              <button v-if="i === s.fields.length - 1" type="button" class="btn" :disabled="!filled(s) || testing[s.id]"
                :aria-label="`Test ${s.name}`" @click="test(s.id)">{{ testing[s.id] ? 'Testing…' : 'Test' }}</button>
            </div>
            <p v-if="f.help" class="os-help">{{ f.help }} <a v-if="f.link" :href="f.link.url" target="_blank" rel="noopener">{{ f.link.text }}</a>{{ f.helpAfter || '' }}</p>
          </div>
          <p v-if="tests[s.id]" class="os-result" :class="tests[s.id]!.ok ? 'ok' : 'bad'" role="status">{{ tests[s.id]!.message }}</p>

          <div v-if="s.signIn" class="os-account">
            <template v-if="codes[s.id]">
              <p>Open <a :href="codes[s.id]!.urlComplete || codes[s.id]!.url" target="_blank" rel="noopener">{{ codes[s.id]!.url }}</a> and enter <strong class="os-code">{{ codes[s.id]!.code }}</strong></p>
              <span class="os-help">Waiting for you to approve it on {{ s.name }}…</span>
              <button type="button" class="btn" @click="cancel(s.id)">Cancel</button>
            </template>
            <template v-else-if="signIn[s.id]?.connected">
              <p class="ok">Connected{{ signIn[s.id]!.username ? ` as ${signIn[s.id]!.username}` : '' }}</p>
              <button type="button" class="btn" @click="disconnect(s.id)">Disconnect</button>
            </template>
            <template v-else>
              <button type="button" class="btn" :disabled="!canConnect(s.id)" @click="connect(s.id)">Connect account</button>
              <span class="os-help">{{ canConnect(s.id) ? s.signIn : 'Save the Client ID first.' }}</span>
            </template>
            <p v-if="signInError[s.id]" class="os-result bad" role="alert">{{ signInError[s.id] }}</p>
          </div>
          <details v-if="s.more" class="os-more"><summary>More</summary><p>{{ s.more }}</p></details>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.os { display: flex; flex-direction: column; gap: var(--space-8, 40px); max-width: 1680px; }
.os-group-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px var(--space-3); margin-bottom: var(--space-4); }
.os-group-head h2 { margin: 0; font-size: var(--fs-title, 18px); font-weight: 600; }
.os-group-head p { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); }
.os-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 420px), 1fr)); gap: var(--space-5, 20px); }
.os-card { display: flex; flex-direction: column; gap: var(--space-4); min-width: 0; padding: var(--space-5, 20px); border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--surface); }
.os-card.unsaved { border-color: color-mix(in srgb, var(--warning) 55%, transparent); }
.os-head { display: flex; align-items: flex-start; gap: var(--space-3); }
.os-title { flex: 1; min-width: 0; }
.os-title h3 { margin: 0; font-size: var(--fs-body); font-weight: 600; }
.os-title p { margin: 2px 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.os-mark { flex: none; display: grid; place-items: center; width: 38px; height: 38px; border-radius: var(--radius-md); font-weight: 700; color: var(--text-secondary); background: color-mix(in srgb, var(--text-primary) 8%, transparent); }
.os-mark.on { color: var(--accent); background: color-mix(in srgb, var(--accent) 15%, transparent); }
.os-field { display: flex; flex-direction: column; gap: 6px; }
.os-field label { font-size: var(--fs-small); font-weight: 500; }
.os-opt { font-weight: 400; color: var(--text-tertiary); }
.os-field select, .os-input input { width: 100%; }
.os-input { display: flex; gap: var(--space-2); }
.os-input input { flex: 1; min-width: 0; }
.os-help { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); overflow-wrap: anywhere; }
.os-help.warn { color: var(--warning); }
.os a { color: var(--accent); }
.os-result { margin: 0; font-size: var(--fs-small); overflow-wrap: anywhere; }
.ok { color: var(--success); }
.bad { color: var(--danger); }
.os-account { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); padding-top: var(--space-4); border-top: 1px solid var(--border); }
.os-account p { margin: 0; font-size: var(--fs-small); }
.os-code { font-family: var(--font-mono, monospace); letter-spacing: 0.08em; }
.os-more { margin-top: auto; font-size: var(--fs-small); color: var(--text-secondary); }
.os-more summary { width: fit-content; cursor: pointer; color: var(--text-tertiary); }
.os-more p { margin: 6px 0 0; line-height: 1.5; }
@media (max-width: 600px) { .os-card { padding: var(--space-4); } }
</style>
