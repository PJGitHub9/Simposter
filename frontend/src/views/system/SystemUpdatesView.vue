<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import ChangelogModal from '@/components/ChangelogModal.vue'
import { APP_VERSION } from '@/version'
import { releaseNotes } from '@/releaseNotes'
import { getApiBase } from '@/services/apiBase'

interface VersionInfo {
  version: string
  branch: string | null
  docker_tag: string | null
  display_version: string
  update_available: boolean
  latest_version: string | null
  update_url: string | null
  branch_status?: string
  branch_move_to?: string | null
  branch_message?: string | null
}

// The same tags TopNav treats as maintained.
const MAINTAINED_TAGS = ['latest', 'webui-overhaul-dev']

const info = ref<VersionInfo | null>(null)
const failed = ref(false)
const changelog = ref(false)
const latestNotes = releaseNotes[0]

onMounted(async () => {
  try {
    const res = await fetch(`${getApiBase()}/api/version-info`)
    if (!res.ok) throw new Error()
    info.value = await res.json()
  } catch {
    failed.value = true
  }
})

const branchNotice = computed(() => {
  const v = info.value
  if (!v || !['merged', 'retired', 'missing'].includes(v.branch_status || '')) return null
  const target = v.branch_move_to || 'main'
  const why = v.branch_status === 'merged' ? `"${v.branch}" has been merged into "${target}".`
    : v.branch_status === 'retired' ? `"${v.branch}" is no longer maintained.`
      : `"${v.branch}" no longer exists on GitHub.`
  return { target, text: `${why}${v.branch_message ? ` ${v.branch_message}` : ''} Switch to "${target}" to keep getting updates.` }
})
const oldTag = computed(() => !!info.value?.docker_tag && !MAINTAINED_TAGS.includes(info.value.docker_tag))
</script>

<template>
  <div class="page">
    <PageHeader title="Updates" subtitle="The version you run and what changed." flush />

    <SectionCard title="This install">
      <dl>
        <div><dt>Version</dt><dd>{{ info?.display_version || APP_VERSION }}</dd></div>
        <div v-if="info?.branch"><dt>Branch</dt><dd>{{ info.branch }}</dd></div>
        <div v-if="info?.docker_tag"><dt>Docker tag</dt><dd>{{ info.docker_tag }}</dd></div>
        <div>
          <dt>Update</dt>
          <dd aria-live="polite">
            <template v-if="info?.update_available">
              <StatusBadge tone="warning">{{ info.latest_version }} available</StatusBadge>
              <span>{{ info.docker_tag ? `Pull the "${info.docker_tag}" image to update.` : 'Pull the latest code to update.' }}</span>
            </template>
            <StatusBadge v-else-if="info?.latest_version && !branchNotice" tone="success">Up to date</StatusBadge>
            <span v-else-if="failed || (info && !info.latest_version)">Couldn't check for a newer version</span>
            <span v-else-if="!info">Checking…</span>
          </dd>
        </div>
      </dl>
      <p v-if="branchNotice" class="notice">{{ branchNotice.text }}</p>
      <p v-if="oldTag" class="notice">The Docker tag "{{ info?.docker_tag }}" is no longer maintained. Switch to "latest" or "webui-overhaul-dev".</p>
      <p v-if="info?.update_url"><a :href="info.update_url" target="_blank" rel="noopener">Open on GitHub</a></p>
    </SectionCard>

    <SectionCard title="Changelog">
      <template #actions><UiButton size="sm" @click="changelog = true">Show recent releases</UiButton></template>
      <template v-if="latestNotes">
        <p class="release">{{ latestNotes.version }} · {{ latestNotes.date }}</p>
        <div v-for="section in latestNotes.sections" :key="section.title">
          <h3>{{ section.title }}</h3>
          <ul><li v-for="item in section.items" :key="item">{{ item }}</li></ul>
        </div>
      </template>
    </SectionCard>

    <ChangelogModal :visible="changelog" @close="changelog = false" />
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: var(--space-4); }
dl { margin: 0; }
dl div { display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-4); padding: var(--space-2) 0; }
dl div + div { border-top: 1px solid var(--border); }
dt { width: 110px; flex-shrink: 0; font-size: var(--fs-small); color: var(--text-secondary); }
dd { margin: 0; display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); min-width: 0; font-size: var(--fs-body); color: var(--text-primary); overflow-wrap: anywhere; }
p { margin: var(--space-2) 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.notice { color: var(--warning); }
a { color: var(--accent); }
a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.release { margin: 0; }
h3 { margin: var(--space-3) 0 var(--space-1); font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
ul { margin: 0; padding-left: var(--space-5); max-width: 80ch; font-size: var(--fs-small); line-height: 1.5; color: var(--text-secondary); }
</style>
