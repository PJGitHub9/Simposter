<script setup lang="ts">
// Artwork sources as one list: what each gives, whether it works, its key, and
// the order they are tried in.
import { computed, reactive } from 'vue'
import SettingsCard from './SettingsCard.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { REVEAL_EVENT } from './rows'

type KeyId = 'tmdb' | 'tvdb' | 'fanart'
const props = defineProps<{
  order: string[]
  keys: Record<KeyId, string>
  mediuxOn: boolean
  mediuxSmall?: boolean
  testing?: Record<string, boolean>
  results?: Record<string, string>
  mediuxTesting: boolean
  mediuxResult: { ok: boolean; message: string } | null
  unsaved?: boolean
}>()
const emit = defineEmits<{
  'update:order': [order: string[]]
  key: [id: KeyId, value: string]
  mediux: [on: boolean]
  'mediux-small': [on: boolean]
  test: [id: KeyId, value: string]
  'test-mediux': []
}>()

const INFO: Record<string, { name: string; gives: string; help: string; site?: string }> = {
  mediux: { name: 'MediUX', gives: 'Finished poster sets, title cards and more, made by its creators', help: 'Use MediUX poster sets. No key needed.' },
  tmdb: { name: 'TMDb', gives: 'Posters, backdrops, logos and title details', help: 'Posters and metadata. Needed for everything else.', site: 'themoviedb.org/settings/api' },
  tvdb: { name: 'TVDB', gives: 'More TV artwork', help: 'TV artwork.', site: 'thetvdb.com/api' },
  fanart: { name: 'Fanart.tv', gives: 'Logos, and the only source of collection logos', help: 'Logos, and the only source of collection logos.', site: 'fanart.tv/api' },
}
// Every source has its row, also one an old settings file left out of the order.
const rows = computed(() => [...props.order.filter(id => INFO[id]), ...Object.keys(INFO).filter(id => !props.order.includes(id))])
const isKey = (id: string): id is KeyId => id === 'tmdb' || id === 'tvdb' || id === 'fanart'
const on = (id: string) => (isKey(id) ? !!props.keys[id] : props.mediuxOn)
const state = (id: string) => isKey(id) ? (props.keys[id] ? 'Key set' : id === 'tmdb' ? 'Key needed' : 'No key') : props.mediuxOn ? 'On' : 'Off'
const open = reactive<Record<string, boolean>>({})

function move(i: number, step: number) {
  const next = [...rows.value]
  const [x] = next.splice(i, 1)
  next.splice(i + step, 0, x!)
  emit('update:order', next)
}
const text = (e: Event) => (e.target as HTMLInputElement).value
</script>

<template>
  <SettingsCard title="Where artwork comes from" description="Tried from the top. The first one that has the art wins. Logos have their own order in each design." :unsaved="unsaved">
    <ol class="src" data-setting="API source priority" data-help="The order every poster pick tries (editor, Batch Edit, webhooks, automation)">
      <li v-for="(id, i) in rows" :key="id" :class="{ off: !on(id) }" :data-setting="isKey(id) ? `${INFO[id]!.name} API key` : 'Use MediUX poster sets'" :data-help="INFO[id]?.help"
        @[REVEAL_EVENT]="open[id] = true">
        <div class="src-row">
          <span class="src-n" aria-hidden="true">{{ i + 1 }}</span>
          <span class="src-main"><strong>{{ INFO[id]?.name || id }}</strong><small>{{ INFO[id]?.gives }}</small></span>
          <span class="src-state" :class="{ ok: on(id), warn: id === 'tmdb' && !on(id) }">{{ state(id) }}</span>
          <span class="src-act">
            <UiButton v-if="isKey(id)" size="sm" :variant="id === 'tmdb' && !on(id) && !open[id] ? 'primary' : undefined" :aria-expanded="!!open[id]" @click="open[id] = !open[id]">{{ open[id] ? 'Close' : on(id) ? 'Change key' : 'Add key' }}</UiButton>
            <template v-else>
              <UiButton v-if="mediuxOn" size="sm" :busy="mediuxTesting" @click="emit('test-mediux')">{{ mediuxTesting ? 'Testing...' : 'Test' }}</UiButton>
              <input type="checkbox" role="switch" aria-label="Use MediUX poster sets" :checked="mediuxOn" @change="emit('mediux', ($event.target as HTMLInputElement).checked)" />
            </template>
          </span>
          <span class="src-move">
            <button type="button" :disabled="i === 0" :aria-label="`Try ${INFO[id]?.name || id} earlier`" title="Try earlier" @click="move(i, -1)">↑</button>
            <button type="button" :disabled="i === rows.length - 1" :aria-label="`Try ${INFO[id]?.name || id} later`" title="Try later" @click="move(i, 1)">↓</button>
          </span>
        </div>
        <div v-if="isKey(id)" v-show="open[id]" class="src-key">
          <input type="password" :value="keys[id]" :aria-label="`${INFO[id]!.name} API key`" :placeholder="`${INFO[id]!.name} API key`" @input="emit('key', id, text($event))" />
          <UiButton :disabled="!keys[id] || testing?.[id]" @click="emit('test', id, keys[id])">{{ testing?.[id] ? 'Testing...' : 'Test' }}</UiButton>
          <a :href="`https://${INFO[id]!.site}`" target="_blank" rel="noopener">Get a key</a>
          <span v-if="results?.[id]" class="src-result" :class="/error/i.test(results[id]!) ? 'bad' : 'ok'" role="status">{{ results[id] }}</span>
        </div>
        <label v-if="!isKey(id) && mediuxOn" class="src-key src-sub" data-setting="Smaller MediUX images" data-help="Optimized instead of original: MediUX's smaller JPGs">
          <span class="src-main"><strong>Smaller images</strong><small>Sends MediUX's optimized JPGs. Title cards become 1280×720, posters up to 1000×1500. Logos and anything with overlays keep the original.</small></span>
          <input type="checkbox" role="switch" :checked="mediuxSmall" @change="emit('mediux-small', ($event.target as HTMLInputElement).checked)" />
        </label>
        <span v-if="!isKey(id) && mediuxResult" class="src-key src-result" :class="mediuxResult.ok ? 'ok' : 'bad'" role="status">{{ mediuxResult.message }}</span>
      </li>
    </ol>
  </SettingsCard>
</template>

<style scoped>
.src { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-2); }
.src li { border: 1px solid var(--border); border-radius: var(--radius-md); background: color-mix(in srgb, var(--text-primary) 3%, transparent); }
.src-row { display: flex; align-items: center; gap: var(--space-3); padding: var(--space-3); }
.src-n { flex: none; width: 26px; height: 26px; display: grid; place-items: center; border-radius: 50%; background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--accent); font-size: var(--fs-small); font-weight: 600; }
.off .src-n { background: color-mix(in srgb, var(--text-primary) 8%, transparent); color: var(--text-tertiary); }
.src-main { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.src-main strong { font-size: var(--fs-body); font-weight: 600; }
.off .src-main strong { color: var(--text-secondary); }
.src-main small { font-size: var(--fs-small); color: var(--text-secondary); }
.src-state { flex: none; font-size: var(--fs-small); color: var(--text-tertiary); }
.src-state.ok { color: var(--success, var(--accent)); }
.src-state.warn { color: var(--warning); }
.src-act { flex: 0 0 116px; display: flex; align-items: center; justify-content: flex-end; gap: var(--space-2); }
.src-move { flex: none; display: flex; gap: 4px; }
.src-move button { width: 30px; height: 30px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: none; color: var(--text-primary); cursor: pointer; }
.src-move button:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
.src-move button:disabled { opacity: 0.3; cursor: default; }
.src-key { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); padding: 0 var(--space-3) var(--space-3) calc(26px + 2 * var(--space-3)); }
.src-key input { flex: 1 1 220px; max-width: 420px; }
.src-sub { flex-wrap: nowrap; justify-content: space-between; cursor: pointer; }
.src-sub strong { font-size: var(--fs-small); }
.src-key input[role='switch'] { flex: none; }
.src-key a { font-size: var(--fs-small); color: var(--accent); }
.src-result { font-size: var(--fs-small); }
.src-result.ok { color: var(--success, var(--accent)); }
.src-result.bad { color: var(--danger); }
@media (max-width: 640px) {
  .src-row { flex-wrap: wrap; row-gap: var(--space-2); }
  .src-main { flex: 1 1 calc(100% - 60px); }
  .src-state { padding-left: calc(26px + var(--space-3)); margin-right: auto; }
  .src-act { flex: none; }
  .src-move button { width: 40px; height: 40px; }
  .src-key { padding-left: var(--space-3); }
}
</style>
