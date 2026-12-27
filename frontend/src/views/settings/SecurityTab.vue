<script setup lang="ts">
// v2.2.0: the optional login. Saved on its own (not with the page's Save button),
// because changing it asks for your current password.
import { computed, onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { useNotification } from '@/composables/useNotification'

interface AuthSettings {
  enabled: boolean
  active: boolean
  env_override_off: boolean
  method: 'form' | 'proxy'
  username: string
  has_password: boolean
  session_days: number
  local_bypass: boolean
  proxy_header: string
  trusted_proxies: string[]
  has_api_key: boolean
  api_key_hint: string
  min_password_length: number
  webhook_secret_set: boolean
}
interface SessionRow { username: string; created: number; last_seen: number; expires: number; ip: string; user_agent: string }

const { success, error } = useNotification()
const loaded = ref(false)
const saving = ref(false)
const saved = ref<AuthSettings | null>(null)

const enabled = ref(false)
const method = ref<'form' | 'proxy'>('form')
const username = ref('')
const newPassword = ref('')
const newPassword2 = ref('')
const currentPassword = ref('')
const sessionDays = ref(30)
const localBypass = ref(false)
const proxyHeader = ref('Remote-User')
const trustedProxies = ref('')
const newApiKey = ref('')
const sessions = ref<SessionRow[]>([])

const minLen = computed(() => saved.value?.min_password_length || 10)
const mismatch = computed(() => !!newPassword.value && newPassword.value !== newPassword2.value)
const tooShort = computed(() => !!newPassword.value && newPassword.value.length < minLen.value)
const needsCurrent = computed(() => !!saved.value?.has_password)
const proxyList = computed(() => trustedProxies.value.split(/[\s,]+/).map(s => s.trim()).filter(Boolean))
const dirty = computed(() => {
  const s = saved.value
  if (!s) return false
  if (!enabled.value) return enabled.value !== s.enabled
  return enabled.value !== s.enabled || method.value !== s.method || username.value !== s.username
    || !!newPassword.value || sessionDays.value !== s.session_days || localBypass.value !== s.local_bypass
    || proxyHeader.value !== s.proxy_header || proxyList.value.join(',') !== s.trusted_proxies.join(',')
})
const canSave = computed(() => dirty.value && (!enabled.value || (!mismatch.value && !tooShort.value)) && !saving.value
  && (!needsCurrent.value || !!currentPassword.value)
  && (!enabled.value || (!!username.value.trim() && (saved.value?.has_password || !!newPassword.value)))
  && (!enabled.value || method.value !== 'proxy' || proxyList.value.length > 0))

function apply(s: AuthSettings) {
  saved.value = s
  enabled.value = s.enabled
  method.value = s.method
  username.value = s.username
  sessionDays.value = s.session_days
  localBypass.value = s.local_bypass
  proxyHeader.value = s.proxy_header
  trustedProxies.value = s.trusted_proxies.join('\n')
  newPassword.value = ''
  newPassword2.value = ''
  currentPassword.value = ''
}

async function load() {
  try {
    const r = await fetch(`${getApiBase()}/api/auth/settings`)
    if (r.ok) apply(await r.json())
    if (r.ok && (saved.value?.active)) await loadSessions()
  } finally {
    loaded.value = true
  }
}

async function loadSessions() {
  try {
    const r = await fetch(`${getApiBase()}/api/auth/sessions`)
    if (r.ok) sessions.value = (await r.json()).sessions || []
  } catch { /* the list is extra */ }
}

async function save() {
  saving.value = true
  try {
    const r = await fetch(`${getApiBase()}/api/auth/settings`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      // With the login unticked, only the switch changes; the rest stays as saved.
      body: JSON.stringify(enabled.value ? {
        enabled: true,
        method: method.value,
        username: username.value.trim(),
        new_password: newPassword.value || null,
        current_password: currentPassword.value || null,
        session_days: sessionDays.value,
        local_bypass: localBypass.value,
        proxy_header: proxyHeader.value,
        trusted_proxies: proxyList.value,
      } : {
        enabled: false,
        method: saved.value?.method || 'form',
        username: saved.value?.username || '',
        new_password: null,
        current_password: currentPassword.value || null,
        session_days: saved.value?.session_days || 30,
        local_bypass: !!saved.value?.local_bypass,
        proxy_header: saved.value?.proxy_header || 'Remote-User',
        trusted_proxies: saved.value?.trusted_proxies || [],
      }),
    })
    const data = await r.json().catch(() => ({}))
    if (!r.ok) {
      error(data.detail || 'Couldn\'t save the security settings.')
      return
    }
    apply(data.settings)
    success(enabled.value ? 'Saved. The login is on, and this browser stays logged in.' : 'Saved.')
    if (saved.value?.active) await loadSessions()
  } catch {
    error('Couldn\'t reach Simposter.')
  } finally {
    saving.value = false
  }
}

function passwordBody() {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ current_password: currentPassword.value || null }) }
}

async function makeApiKey() {
  if (needsCurrent.value && !currentPassword.value) { error('Enter your current password above first.'); return }
  if (saved.value?.has_api_key && !confirm('Make a new API key? The old one stops working.')) return
  const r = await fetch(`${getApiBase()}/api/auth/api-key`, passwordBody())
  const data = await r.json().catch(() => ({}))
  if (!r.ok) { error(data.detail || 'Couldn\'t make an API key.'); return }
  newApiKey.value = data.api_key
  if (saved.value) { saved.value.has_api_key = true; saved.value.api_key_hint = data.hint }
}

async function removeApiKey() {
  if (needsCurrent.value && !currentPassword.value) { error('Enter your current password above first.'); return }
  if (!confirm('Remove the API key? Scripts that use it stop working.')) return
  const r = await fetch(`${getApiBase()}/api/auth/api-key/remove`, passwordBody())
  if (r.ok && saved.value) { saved.value.has_api_key = false; saved.value.api_key_hint = ''; newApiKey.value = '' }
}

async function endOthers() {
  const r = await fetch(`${getApiBase()}/api/auth/sessions/end-others`, { method: 'POST' })
  if (r.ok) { success('Every other browser has to log in again.'); await loadSessions() }
}

async function logout() {
  await fetch(`${getApiBase()}/api/auth/logout`, { method: 'POST' })
  window.location.assign('/login')
}

async function copyKey() {
  try { await navigator.clipboard.writeText(newApiKey.value); success('Copied.') } catch { /* select it by hand */ }
}

const when = (t: number) => new Date(t * 1000).toLocaleString()

onMounted(load)
</script>

<template>
  <div class="tab-content">
    <h2>Security</h2>
    <p v-if="!loaded" class="section-description">Loading…</p>
    <template v-else>
      <div v-if="saved?.env_override_off" class="warn-box">
        The login is turned off by <code>SIMPOSTER_AUTH=off</code> on the container. Remove it and restart to use the login below.
      </div>

      <div :class="['section', { 'unsaved-changes': dirty }]">
        <h3>Login</h3>
        <p class="section-description">
          Off by default: anyone who can reach Simposter can use it, which is fine on a home network.
          Turn it on before you open Simposter to the internet, or use your reverse proxy's own login with the proxy option.
        </p>

        <label class="checkbox-label">
          <input type="checkbox" v-model="enabled" />
          <span>Ask for a login</span>
        </label>
        <span class="help-text checkbox-help">Webhooks (Radarr, Sonarr, Tautulli, Jellyfin) and the Poster API don't log in: webhooks need the webhook secret from Settings → Automation, and the Poster API uses its own key.</span>
        <div v-if="enabled && saved && !saved.webhook_secret_set" class="warn-box">
          No webhook secret is set. While the login is on, Simposter refuses webhooks without one, so Radarr, Sonarr,
          Tautulli and Jellyfin calls stop working. Set a secret in Settings → Automation and add it to those webhooks.
        </div>

        <!-- v2.2.0-beta.5: the login's own settings only show once "Ask for a login" is ticked. -->
        <template v-if="enabled">
        <div class="method-row" role="radiogroup" aria-label="How people log in">
          <label class="radio-label">
            <input type="radio" value="form" v-model="method" />
            <span><strong>Simposter's login page</strong><br /><small>A user name and password.</small></span>
          </label>
          <label class="radio-label">
            <input type="radio" value="proxy" v-model="method" />
            <span><strong>My reverse proxy logs people in</strong><br /><small>Authelia, Authentik, oauth2-proxy and the like pass the user name in a header.</small></span>
          </label>
        </div>

        <div class="grid">
          <label>
            <span class="label-text">User name</span>
            <input type="text" v-model="username" autocomplete="username" autocapitalize="none" spellcheck="false" />
          </label>
          <label>
            <span class="label-text">Stay logged in for (days)</span>
            <input type="number" v-model.number="sessionDays" min="1" max="365" />
          </label>
          <label>
            <span class="label-text">{{ saved?.has_password ? 'New password (leave blank to keep it)' : 'Password' }}</span>
            <input type="password" v-model="newPassword" autocomplete="new-password" />
            <span v-if="tooShort" class="help-text bad">At least {{ minLen }} characters.</span>
          </label>
          <label>
            <span class="label-text">New password again</span>
            <input type="password" v-model="newPassword2" autocomplete="new-password" />
            <span v-if="mismatch" class="help-text bad">The two don't match.</span>
          </label>
        </div>
        <span v-if="method === 'proxy'" class="help-text">With the proxy option the password is still used if someone reaches Simposter without the proxy.</span>

        <template v-if="method === 'proxy'">
          <div class="grid">
            <label>
              <span class="label-text">Header with the user name</span>
              <input type="text" v-model="proxyHeader" placeholder="Remote-User" />
            </label>
            <label>
              <span class="label-text">Your reverse proxy's address</span>
              <textarea v-model="trustedProxies" rows="2" class="ta" placeholder="172.18.0.5&#10;172.18.0.0/16"></textarea>
              <span class="help-text">The header is only believed from these addresses (the proxy as Simposter sees it, often its Docker network address).</span>
            </label>
          </div>
        </template>

        <label class="checkbox-label">
          <input type="checkbox" v-model="localBypass" />
          <span>Don't ask on my local network</span>
        </label>
        <span class="help-text checkbox-help">
          A browser that connects straight to Simposter from a private address (192.168.x.x, 10.x.x.x…) gets in without a login.
          Anything that comes through a reverse proxy always needs one. With this on, web pages you visit can again reach Simposter
          through your browser, as with the login off.
        </span>
        </template>

        <label v-if="needsCurrent" class="current">
          <span class="label-text">Current password (needed to save)</span>
          <input type="password" v-model="currentPassword" autocomplete="current-password" />
        </label>

        <div class="actions">
          <button class="primary" :disabled="!canSave" @click="save">{{ saving ? 'Saving…' : 'Save security settings' }}</button>
          <button v-if="saved?.active" class="secondary" @click="logout">Log out</button>
        </div>
        <p class="help-text">Locked out? Start the container with <code>SIMPOSTER_AUTH=off</code>, or delete <code>settings/auth.json</code> in your config folder.</p>
      </div>

      <div v-if="saved?.enabled" class="section">
        <h3>API key</h3>
        <p class="section-description">Optional. Only for your own scripts or tools (curl, Home Assistant…) that call Simposter's settings and library API while the login is on: send it in an <code>X-Api-Key</code> header. Webhooks use the webhook secret and the Poster API uses its own key, so they don't need this. Simposter only keeps a fingerprint of it, so it is shown once. Making or removing a key asks for your current password (in the Login box above).</p>
        <p v-if="saved?.has_api_key && !newApiKey" class="help-text">A key is set ({{ saved?.api_key_hint }}).</p>
        <div v-if="newApiKey" class="key-box">
          <code>{{ newApiKey }}</code>
          <button class="secondary" @click="copyKey">Copy</button>
        </div>
        <div class="actions">
          <button class="secondary" @click="makeApiKey">{{ saved?.has_api_key ? 'Make a new key' : 'Make a key' }}</button>
          <button v-if="saved?.has_api_key" class="danger" @click="removeApiKey">Remove</button>
        </div>
      </div>

      <div v-if="saved?.active" class="section">
        <h3>Logged-in browsers</h3>
        <table v-if="sessions.length" class="sessions">
          <thead><tr><th>Since</th><th>Last seen</th><th>Address</th><th>Browser</th></tr></thead>
          <tbody>
            <tr v-for="(s, i) in sessions" :key="i">
              <td>{{ when(s.created) }}</td><td>{{ when(s.last_seen) }}</td><td>{{ s.ip }}</td><td class="ua">{{ s.user_agent }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="help-text">None besides proxy logins.</p>
        <div class="actions"><button class="secondary" @click="endOthers">Log out every other browser</button></div>
      </div>

      <div class="section">
        <h3>Addresses</h3>
        <p class="section-description">
          With the login off, Simposter only answers to home-network addresses: an IP address, a name with no dot
          (like <code>unraid</code>), or names ending in .local, .lan, .home, .home.arpa, .internal or .ts.net.
          This stops a web page from reaching it through your browser by pointing its own name at Simposter.
          If you use your own domain (like <code>simposter.example.com</code>) without the login, add it to the
          <code>ALLOWED_HOSTS</code> environment variable and restart.
        </p>
      </div>
    </template>
  </div>
</template>

<style scoped>
.tab-content { padding: 20px; max-width: 1600px; }
h2 { margin-top: 0; margin-bottom: 24px; color: var(--text-primary); font-size: var(--fs-page); }
h3 { margin-top: 0; margin-bottom: 16px; color: var(--text-secondary); font-size: var(--fs-title); }
.section { background: rgba(255, 255, 255, 0.02); border: 1px solid var(--border); border-radius: 12px; padding: 20px; margin-bottom: 20px; }
.section.unsaved-changes { background: rgba(255, 200, 0, 0.08); border-color: rgba(255, 200, 0, 0.4); }
.section-description { color: var(--text-muted); font-size: var(--fs-small); margin: -8px 0 16px 0; line-height: 1.5; }
label { display: flex; flex-direction: column; gap: 8px; margin-bottom: 16px; }
.label-text { font-weight: 500; color: var(--text-primary); font-size: var(--fs-body); }
.help-text { font-size: var(--fs-meta); color: var(--text-muted); margin-top: -4px; line-height: 1.45; }
.help-text.bad { color: #ff8a8a; }
.checkbox-label, .radio-label { flex-direction: row; align-items: flex-start; gap: 8px; margin-bottom: 4px; cursor: pointer; }
.checkbox-label input, .radio-label input { width: auto; margin-top: 3px; }
.checkbox-label span { font-weight: 500; color: var(--text-primary); }
.checkbox-help { display: block; margin-left: 24px; margin-top: 0; margin-bottom: 16px; }
.method-row { display: flex; flex-wrap: wrap; gap: 12px 28px; margin: 8px 0 16px; }
.radio-label small { color: var(--text-muted); }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 0 20px; max-width: 900px; }
input[type="text"], input[type="password"], input[type="number"], .ta {
  width: 100%; max-width: 400px; padding: 10px; border: 1px solid var(--border); border-radius: 8px;
  background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-body); font-family: inherit;
}
input:focus, .ta:focus { outline: none; border-color: var(--accent); background: rgba(255, 255, 255, 0.06); }
.current { margin-top: 12px; }
.actions { display: flex; gap: 10px; flex-wrap: wrap; margin: 8px 0 12px; }
.warn-box { border: 1px solid rgba(255, 176, 0, 0.5); background: rgba(255, 176, 0, 0.1); border-radius: 10px; padding: 12px 14px; margin-bottom: 16px; color: var(--text-primary); }
.key-box { display: flex; gap: 10px; align-items: center; margin-bottom: 12px; flex-wrap: wrap; }
.key-box code { padding: 8px 10px; border-radius: 8px; background: rgba(255, 255, 255, 0.06); user-select: all; word-break: break-all; }
.sessions { width: 100%; border-collapse: collapse; font-size: var(--fs-small); margin-bottom: 12px; }
.sessions th, .sessions td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--border); }
.sessions .ua { max-width: 360px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
code { font-size: 0.92em; }
</style>
