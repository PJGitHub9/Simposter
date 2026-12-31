<script setup lang="ts">
// Where finished posters are kept, and how to put them on another share.
import { onMounted, ref } from 'vue'
import SettingsCard from '@/components/settings/SettingsCard.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { call } from '@/components/system/taskActions'

const info = ref<{ path: string | null; ok: boolean; error: string; waiting: number } | null>(null)
const failed = ref(false)
const busy = ref(false)
async function load() {
  busy.value = true
  try {
    info.value = await call('/api/system/posters-folder', undefined, 'GET')
    failed.value = false
  } catch { failed.value = true } finally { busy.value = false }
}
onMounted(load)
</script>

<template>
  <SettingsCard title="Finished posters" description="Simposter keeps every poster it sends, so it can send it again. They can be on another share.">
    <div class="pf">
      <p v-if="failed" role="alert">Couldn't check the folder. <UiButton size="sm" @click="load">Try again</UiButton></p>
      <p v-else-if="!info" class="quiet">Checking…</p>
      <template v-else-if="info.path">
        <p class="now"><StatusBadge :tone="info.ok ? 'success' : 'warning'">{{ info.ok ? 'Own folder' : 'Not reachable' }}</StatusBadge> <code>{{ info.path }}</code></p>
        <p v-if="!info.ok">{{ info.error }} New ones are kept in the config folder and moved over once it works. Sending goes on as normal.</p>
        <p v-else-if="info.waiting">{{ info.waiting.toLocaleString() }} still to move from the config folder. This happens by itself.</p>
        <UiButton v-if="!info.ok" size="sm" :busy="busy" @click="load">Check again</UiButton>
      </template>
      <template v-else>
        <p class="now"><StatusBadge>In the config folder</StatusBadge></p>
        <p>To move them to another share, add a folder to Simposter's container and restart it. The ones you have move by themselves.</p>
        <dl>
          <dt>Container path</dt><dd><code>/config/posters</code></dd>
          <dt>Host path</dt><dd>any folder, like <code>/mnt/user/media/simposter-posters</code></dd>
        </dl>
      </template>
    </div>
  </SettingsCard>
</template>

<style scoped>
.pf { display: flex; flex-direction: column; align-items: flex-start; gap: var(--space-2); padding: var(--space-3) 0; }
p { margin: 0; font-size: var(--fs-body); color: var(--text-secondary); }
.now { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); color: var(--text-primary); }
dl { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 4px var(--space-3); margin: 0; font-size: var(--fs-body); }
dt { color: var(--text-tertiary); }
dd { margin: 0; color: var(--text-primary); overflow-wrap: anywhere; }
</style>
