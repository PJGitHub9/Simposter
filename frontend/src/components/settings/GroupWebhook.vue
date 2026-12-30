<script setup lang="ts">
// Adds this library group's webhook to its Radarr or Sonarr, from the group's page.
import { onMounted, ref } from 'vue'
import SettingsRow from './SettingsRow.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { getApiBase } from '@/services/apiBase'
import { addResultText, type ArrWebhookAdd } from '@/services/arrWebhook'
import { applyCopiedPresets } from '@/services/libraryPresets'

const props = defineProps<{ arrId: string; app: string; groupId: string }>()
const emit = defineEmits<{ added: [] }>()

// The same address the Radarr/Sonarr card uses: the one its webhooks have, else the last one typed.
const ADDRESS_KEY = 'simposter-webhook-address'
const stored = () => { try { return localStorage.getItem(ADDRESS_KEY) } catch { return null } }
const address = ref(stored() || window.location.origin)
const typed = ref(false)
const busy = ref(false)
const message = ref<{ ok: boolean; text: string } | null>(null)

onMounted(async () => {
  try {
    const res = await fetch(`${getApiBase()}/api/arr/${encodeURIComponent(props.arrId)}/webhooks`)
    const data = await res.json()
    const used = (data.webhooks || []).find((h: { address?: string }) => h.address)?.address
    if (used && !typed.value) address.value = used
  } catch { /* the address can be typed */ }
})

function onInput(e: Event) {
  typed.value = true
  address.value = (e.target as HTMLInputElement).value
  try { localStorage.setItem(ADDRESS_KEY, address.value.trim()) } catch { /* storage unavailable */ }
}

async function add() {
  if (!/^https?:\/\//i.test(address.value.trim())) {
    message.value = { ok: false, text: 'Start the address with http:// or https://' }
    return
  }
  busy.value = true
  message.value = null
  try {
    const res = await fetch(`${getApiBase()}/api/arr/${encodeURIComponent(props.arrId)}/webhook`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ simposter_url: address.value.trim(), group_ids: [props.groupId] }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `Failed (${res.status})`)
    const d = data as ArrWebhookAdd
    applyCopiedPresets(d.presets_copied)
    message.value = { ok: d.status !== 'error', text: addResultText(d) }
    if (d.status === 'created' || d.status === 'exists') emit('added')
  } catch (e) {
    message.value = { ok: false, text: e instanceof Error ? e.message : 'Could not add the webhook' }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <SettingsRow :label="`Set up the ${app} webhook`" group :help="`So ${app} tells Simposter about new titles. Address: Simposter as ${app} sees it, in Docker usually http://simposter:8003.`">
    <input type="text" :value="address" aria-label="Simposter address" placeholder="http://simposter:8003" @input="onInput" />
    <UiButton size="sm" variant="primary" :busy="busy" @click="add">{{ busy ? 'Adding...' : 'Add webhook' }}</UiButton>
    <template v-if="busy || message" #below>
      <span class="help-text" :class="{ warn: message && !message.ok }" role="status">{{ busy ? `Waiting for ${app}: it tests the address first. This can take up to two minutes.` : message?.text }}</span>
    </template>
  </SettingsRow>
</template>

<style scoped>
.warn { color: var(--warning); }
</style>
