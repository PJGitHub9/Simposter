<script setup lang="ts">
// The poster-art keys, asked where they're first needed. TMDb is required;
// TVDb and Fanart.tv are optional and folded away.
import { reactive } from 'vue'
import { getApiBase } from '@/services/apiBase'
import UiButton from '@/components/ui/UiButton.vue'
import type { SetupState } from './setupState'

const props = defineProps<{ s: SetupState }>()
const keys = props.s.keys

type Id = 'tmdb' | 'tvdb' | 'fanart'
const INFO: Record<Id, { label: string; url: string; hint: string }> = {
  tmdb: { label: 'TMDb API key (required)', url: 'https://www.themoviedb.org/settings/api', hint: 'Posters and logos come from here. The key is free.' },
  tvdb: { label: 'TVDb API key (optional)', url: 'https://thetvdb.com/api-information', hint: "Adds TheTVDB's artwork for shows. TMDb covers shows without it." },
  fanart: { label: 'Fanart.tv API key (optional)', url: 'https://fanart.tv/get-an-api-key/', hint: 'The only source of collection logos.' },
}
const state = reactive<Record<Id, { busy: boolean; ok: boolean; msg: string }>>({
  tmdb: { busy: false, ok: false, msg: '' }, tvdb: { busy: false, ok: false, msg: '' }, fanart: { busy: false, ok: false, msg: '' },
})
const test = async (id: Id) => {
  const s = state[id]
  s.busy = true
  s.msg = ''
  try {
    const res = await fetch(`${getApiBase()}/api/test-${id}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ api_key: keys[id].trim() }),
    })
    const d = await res.json()
    s.ok = d.status === 'ok'
    s.msg = s.ok ? 'Key works' : d.error || 'Invalid key'
  } catch {
    s.ok = false
    s.msg = 'Test failed'
  }
  s.busy = false
}
</script>

<template>
  <div class="ob-form">
    <template v-for="id in (['tmdb'] as Id[])" :key="id">
      <div class="ob-key-row">
        <div class="ob-key-header">
          <label class="ob-label" :for="`key-${id}`">{{ INFO[id].label }}</label>
          <a class="ob-key-link" :href="INFO[id].url" target="_blank" rel="noopener">Get a key</a>
        </div>
        <div class="ob-key-input-row">
          <input :id="`key-${id}`" v-model="keys[id]" class="ob-input" type="password" autocomplete="off" @input="state[id].msg = ''" />
          <UiButton :busy="state[id].busy" :disabled="!keys[id].trim()" @click="test(id)">Test</UiButton>
        </div>
        <div v-if="state[id].msg" class="ob-key-status" :class="state[id].ok ? 'ok' : 'error'" role="status">{{ state[id].msg }}</div>
        <div v-else class="ob-hint-text">{{ INFO[id].hint }}</div>
      </div>
    </template>
    <details class="ob-fold" :open="!!(keys.tvdb || keys.fanart)">
      <summary>Optional keys: TVDb, Fanart.tv</summary>
      <div class="ob-form">
        <div v-for="id in (['tvdb', 'fanart'] as Id[])" :key="id" class="ob-key-row">
          <div class="ob-key-header">
            <label class="ob-label" :for="`key-${id}`">{{ INFO[id].label }}</label>
            <a class="ob-key-link" :href="INFO[id].url" target="_blank" rel="noopener">Get a key</a>
          </div>
          <div class="ob-key-input-row">
            <input :id="`key-${id}`" v-model="keys[id]" class="ob-input" type="password" autocomplete="off" @input="state[id].msg = ''" />
            <UiButton :busy="state[id].busy" :disabled="!keys[id].trim()" @click="test(id)">Test</UiButton>
          </div>
          <div v-if="state[id].msg" class="ob-key-status" :class="state[id].ok ? 'ok' : 'error'" role="status">{{ state[id].msg }}</div>
          <div v-else class="ob-hint-text">{{ INFO[id].hint }}</div>
        </div>
      </div>
    </details>
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
