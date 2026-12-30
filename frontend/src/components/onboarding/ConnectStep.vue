<script setup lang="ts">
// Step 1: pick the media servers, enter their details and test them. Or none.
import PlexSignIn from '@/components/PlexSignIn.vue'
import UiButton from '@/components/ui/UiButton.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { SERVER_NAMES, type ServerForm, type ServerType, type SetupState } from './setupState'

const props = defineProps<{ s: SetupState }>()
const { servers, noServer, siloThumbAsBackdrop, testServer, onUrlInput } = props.s

const TYPES: ServerType[] = ['plex', 'jellyfin', 'emby', 'silo']
const URLS: Record<ServerType, string> = { plex: 'http://192.168.1.100:32400', jellyfin: 'http://192.168.1.100:8096', emby: 'http://192.168.1.100:8096', silo: 'http://192.168.1.100:8090' }
const KEY_HINT: Record<ServerType, string> = { plex: 'Plex Web, Account, Authorized devices', jellyfin: 'Dashboard, API keys', emby: 'Dashboard, API keys', silo: 'Silo admin, API keys' }

const count = (f: ServerForm, type: string) => f.sections.filter(x => x.type === type).length
const found = (f: ServerForm) => `${count(f, 'movie')} movie and ${count(f, 'show')} TV libraries`
const signedIn = (v: { url: string; token: string }) => {
  servers.plex.url = v.url
  servers.plex.key = v.token
  testServer(servers.plex)
}
</script>

<template>
  <div class="ob-form">
    <fieldset class="cs-set">
      <legend class="ob-label">Which servers do you use? Pick as many as you like.</legend>
      <div class="cs-types">
        <label v-for="t in TYPES" :key="t" class="ob-choice" :class="{ selected: !noServer && servers[t].wanted }">
          <input type="checkbox" v-model="servers[t].wanted" :disabled="noServer" />
          <img class="ob-server-icon" :src="`/icons/${t}.svg`" alt="" />
          {{ SERVER_NAMES[t] }}
        </label>
      </div>
      <label class="ob-choice" :class="{ selected: noServer }">
        <input type="checkbox" v-model="noServer" />
        <span>I have no media server
          <span class="ob-choice-desc">Simposter serves posters by TMDb id to other apps (the Poster API). Servers you already connected stay as they are.</span>
        </span>
      </label>
    </fieldset>

    <template v-if="!noServer">
      <section v-for="t in TYPES.filter(x => servers[x].wanted)" :key="t" class="ob-server-form" :aria-label="SERVER_NAMES[t]">
        <div class="cs-head">
          <img class="ob-server-icon" :src="`/icons/${t}.svg`" alt="" />
          <h2>{{ SERVER_NAMES[t] }}</h2>
          <StatusBadge v-if="servers[t].ok" tone="success">Connected</StatusBadge>
        </div>
        <PlexSignIn v-if="t === 'plex'" @connected="signedIn" />
        <label class="ob-label" :for="`url-${t}`">Server address</label>
        <input :id="`url-${t}`" v-model="servers[t].url" class="ob-input" type="url" :placeholder="URLS[t]" @input="onUrlInput(servers[t])" @keyup.enter="testServer(servers[t])" />
        <label class="ob-label" :for="`token-${t}`">{{ t === 'plex' ? 'Token' : 'API key' }}</label>
        <input :id="`token-${t}`" v-model="servers[t].key" class="ob-input" type="password" autocomplete="off" :placeholder="KEY_HINT[t]" @input="servers[t].ok = false" @keyup.enter="testServer(servers[t])" />
        <template v-if="t === 'silo'">
          <p class="ob-hint-text">Create the key on an admin account and leave every permission unticked (a key with permissions ticked can't upload images). Don't tie it to a profile.</p>
          <label class="ob-label" for="silo-pin">Profile PIN (optional)</label>
          <input id="silo-pin" v-model="servers.silo.pin" class="ob-input" type="password" autocomplete="off" placeholder="Only if Silo's main profile has a PIN" @input="servers.silo.ok = false" />
          <label class="ob-choice" :class="{ selected: siloThumbAsBackdrop }">
            <input type="checkbox" v-model="siloThumbAsBackdrop" />
            <span>Send thumb art as the backdrop
              <span class="ob-choice-desc">Silo shows the backdrop where Jellyfin and Emby show thumb art, so thumb art goes there.</span>
            </span>
          </label>
        </template>
        <div v-if="servers[t].error" class="ob-error" role="alert">{{ servers[t].error }}</div>
        <div v-else-if="servers[t].ok" class="ob-success" role="status">Found {{ found(servers[t]) }}.</div>
        <div>
          <UiButton :busy="servers[t].testing" :disabled="!servers[t].url || !servers[t].key" @click="testServer(servers[t])">Test connection</UiButton>
        </div>
      </section>
      <p class="ob-hint-text">Connect at least one. A picked server you leave empty is skipped; add it later in Settings, Media servers.</p>
    </template>
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
.cs-set { border: 0; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-2); }
.cs-types { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: var(--space-2); }
.cs-types .ob-choice { align-items: center; }
.cs-types input { margin: 0; }
.cs-head { display: flex; align-items: center; gap: var(--space-2); }
.cs-head h2 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary); flex: 1; }
</style>
