<script setup lang="ts">
// v2.2.0: the optional login. Saved on its own (not with the page's Save button),
// because changing it asks for your current password.
import SettingsCard from '@/components/settings/SettingsCard.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import UiButton from '@/components/ui/UiButton.vue'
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
  public_hosts: string[]
  min_password_length: number
  webhook_secret_set: boolean
  poster_api_open?: boolean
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
const publicHosts = ref('')
const sessions = ref<SessionRow[]>([])

const minLen = computed(() => saved.value?.min_password_length || 10)
const mismatch = computed(() => !!newPassword.value && newPassword.value !== newPassword2.value)
const tooShort = computed(() => !!newPassword.value && newPassword.value.length < minLen.value)
const needsCurrent = computed(() => !!saved.value?.has_password)
const proxyList = computed(() => trustedProxies.value.split(/[\s,]+/).map(s => s.trim()).filter(Boolean))
const publicList = computed(() => publicHosts.value.split(/[\s,]+/).map(s => s.trim()).filter(Boolean))
const dirty = computed(() => {
  const s = saved.value
  if (!s) return false
  if (!enabled.value) return enabled.value !== s.enabled
  return enabled.value !== s.enabled || method.value !== s.method || username.value !== s.username
    || !!newPassword.value || sessionDays.value !== s.session_days || localBypass.value !== s.local_bypass
    || proxyHeader.value !== s.proxy_header || proxyList.value.join(',') !== s.trusted_proxies.join(',')
    || publicList.value.join(',') !== (s.public_hosts || []).join(',')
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
  publicHosts.value = (s.public_hosts || []).join(', ')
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
        public_hosts: publicList.value,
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
        public_hosts: saved.value?.public_hosts || [],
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

async function endOthers() {
  const r = await fetch(`${getApiBase()}/api/auth/sessions/end-others`, { method: 'POST' })
  if (r.ok) { success('Every other browser has to log in again.'); await loadSessions() }
}

async function logout() {
  await fetch(`${getApiBase()}/api/auth/logout`, { method: 'POST' })
  window.location.assign('/login')
}

const when = (t: number) => new Date(t * 1000).toLocaleString()

onMounted(load)
</script>

<template>
  <div class="tab-content">
    <p v-if="!loaded" class="help-text">Loading…</p>
    <template v-else>
      <div v-if="saved?.env_override_off" class="warn-box">
        The login is turned off by <code>SIMPOSTER_AUTH=off</code> on the container. Remove it and restart to use the login below.
      </div>

      <SettingsCard title="Login" :unsaved="dirty"
        description="Off by default: anyone who can reach Simposter can use it, which is fine on a home network. Turn it on before you open Simposter to the internet, or use your reverse proxy's own login with the proxy option. Saved with its own button.">
        <SettingsRow label="Ask for a login" help="Webhooks and the Poster API don't log in: webhooks need the webhook secret (Settings → Automation), and the Poster API needs its own key from the Poster API page.">
          <template #default="{ id }"><input :id="id" v-model="enabled" type="checkbox" role="switch" /></template>
        </SettingsRow>
        <div v-if="enabled && saved && !saved.webhook_secret_set" class="warn-box">
          No webhook secret is set. While the login is on, Simposter refuses webhooks without one, so Radarr, Sonarr,
          Tautulli and Jellyfin calls stop working. Set a secret in Settings → Automation and add it to those webhooks.
        </div>
        <div v-if="enabled && saved?.poster_api_open" class="warn-box">
          The Poster API is on but has no key. While the login is on, Simposter refuses Poster API requests without one.
          Set a key on the Poster API page and add it to the address in the apps that use it.
        </div>

        <!-- v2.2.0-beta.5: the login's own settings only show once "Ask for a login" is ticked. -->
        <template v-if="enabled">
          <SettingsRow label="How people log in" group help="With the proxy option the password is still used if someone reaches Simposter without the proxy.">
            <template #default="{ id }">
              <select :id="id" v-model="method" aria-label="How people log in">
                <option value="form">Simposter's login page (user name and password)</option>
                <option value="proxy">My reverse proxy logs people in (Authelia, Authentik, oauth2-proxy)</option>
              </select>
            </template>
          </SettingsRow>
          <SettingsRow label="User name">
            <template #default="{ id }"><input :id="id" v-model="username" type="text" autocomplete="username" autocapitalize="none" spellcheck="false" /></template>
          </SettingsRow>
          <SettingsRow label="Stay logged in for (days)">
            <template #default="{ id }"><input :id="id" v-model.number="sessionDays" type="number" min="1" max="365" /></template>
          </SettingsRow>
          <SettingsRow :label="saved?.has_password ? 'New password (leave blank to keep it)' : 'Password'">
            <template #default="{ id }"><input :id="id" v-model="newPassword" type="password" autocomplete="new-password" /></template>
            <template v-if="tooShort" #below><span class="help-text bad">At least {{ minLen }} characters.</span></template>
          </SettingsRow>
          <SettingsRow label="New password again">
            <template #default="{ id }"><input :id="id" v-model="newPassword2" type="password" autocomplete="new-password" /></template>
            <template v-if="mismatch" #below><span class="help-text bad">The two don't match.</span></template>
          </SettingsRow>
          <SettingsRow v-if="method === 'proxy'" label="Header with the user name">
            <template #default="{ id }"><input :id="id" v-model="proxyHeader" type="text" placeholder="Remote-User" /></template>
          </SettingsRow>
          <SettingsRow :label="`Reverse proxy IP (NPM, Traefik…)${method === 'proxy' ? '' : ' (if you use one)'}`"
            help="Your proxy's IP address as Simposter sees it, usually its Docker network IP (like 172.18.0.5). Not your domain: that goes in Public address.">
            <template #more>
              If the proxy uses host networking, it is the server's LAN IP.
              <template v-if="method === 'proxy'">The header is only believed from these addresses. List the proxy's own address as Simposter sees it, not
                a whole network: anything else at a listed address can log in as anyone. Set the proxy to remove this header from what visitors send.</template>
              <template v-else>With it, wrong passwords lock out the visitor who typed them. Without it, every visitor who comes through the proxy
                counts as one address, so a stranger's wrong passwords lock you out too.</template>
            </template>
            <template #default="{ id }"><textarea :id="id" v-model="trustedProxies" rows="2" placeholder="172.18.0.5"></textarea></template>
          </SettingsRow>
          <SettingsRow label="Public address (your domain, if you use one)" help="The name people use to reach Simposter through your proxy. Just the name: no https:// or path."
            more="Simposter answers to it while the login is on, so you don't need the ALLOWED_HOSTS container variable. Separate more than one with commas.">
            <template #default="{ id }"><input :id="id" v-model="publicHosts" type="text" placeholder="simposter.example.com" autocomplete="off" spellcheck="false" /></template>
          </SettingsRow>
          <SettingsRow label="Don't ask on my local network" help="A browser that connects straight to Simposter from a private address gets in without a login."
            more="Private addresses are 192.168.x.x, 10.x.x.x and so on. Anything that comes through a reverse proxy always needs a login. With this on, web pages you visit can again reach Simposter through your browser, as with the login off.">
            <template #default="{ id }"><input :id="id" v-model="localBypass" type="checkbox" role="switch" /></template>
          </SettingsRow>
        </template>

        <SettingsRow v-if="needsCurrent" label="Current password (needed to save)">
          <template #default="{ id }"><input :id="id" v-model="currentPassword" type="password" autocomplete="current-password" /></template>
        </SettingsRow>

        <div class="actions">
          <UiButton variant="primary" :disabled="!canSave" @click="save">{{ saving ? 'Saving…' : 'Save security settings' }}</UiButton>
          <UiButton v-if="saved?.active" @click="logout">Log out</UiButton>
        </div>
        <p class="help-text">Locked out? Start the container with <code>SIMPOSTER_AUTH=off</code>. Forgot the password? Delete <code>settings/auth.json</code> in your config folder and restart.</p>
      </SettingsCard>

      <SettingsCard v-if="saved?.active" title="Logged-in browsers">
        <div v-if="sessions.length" class="table-wrap">
          <table class="sessions">
            <thead><tr><th>Since</th><th>Last seen</th><th>Address</th><th>Browser</th></tr></thead>
            <tbody>
              <tr v-for="(s, i) in sessions" :key="i">
                <td>{{ when(s.created) }}</td><td>{{ when(s.last_seen) }}</td><td>{{ s.ip }}</td><td class="ua">{{ s.user_agent }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="help-text">None besides proxy logins.</p>
        <div class="actions"><UiButton @click="endOthers">Log out every other browser</UiButton></div>
      </SettingsCard>

      <SettingsCard title="Addresses">
        <p class="help-text" data-setting="Addresses Simposter answers to" data-help="ALLOWED_HOSTS">
          With the login off, Simposter only answers to home-network addresses: an IP address, a name with no dot
          (like <code>unraid</code>), or names ending in .local, .lan, .home, .home.arpa, .internal or .ts.net.
          This stops a web page from reaching it through your browser by pointing its own name at Simposter.
          If you use your own domain (like <code>simposter.example.com</code>) without the login, add it to the
          <code>ALLOWED_HOSTS</code> environment variable and restart.
        </p>
      </SettingsCard>
    </template>
  </div>
</template>

<style scoped>
.actions { display: flex; gap: var(--space-2); flex-wrap: wrap; margin: var(--space-3) 0; }
.help-text.bad { color: var(--danger); }
.warn-box { border: 1px solid color-mix(in srgb, var(--warning) 50%, transparent); background: color-mix(in srgb, var(--warning) 10%, transparent); border-radius: var(--radius-md); padding: 12px 14px; margin: var(--space-2) 0; color: var(--text-primary); }
.table-wrap { overflow-x: auto; }
.sessions { width: 100%; border-collapse: collapse; font-size: var(--fs-small); }
.sessions th, .sessions td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--border); }
.sessions .ua { max-width: 360px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
