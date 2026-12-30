<script setup lang="ts">
// Step 2: which libraries, the same library linked across servers, and the
// TMDb key (needed to read the libraries).
import { computed, watch } from 'vue'
import GroupsStep from './GroupsStep.vue'
import ApiKeyFields from './ApiKeyFields.vue'
import { memberKey } from './groupProposals'
import { SERVER_NAMES, type SetupState } from './setupState'

const props = defineProps<{ s: SetupState }>()
const { candidates, selected, picked, toggleLibrary, groupDraft, groupExistingIds, groupLockedMembers, buildGroupDraft } = props.s

const sections = computed(() => [
  { type: 'movie', title: 'Movie libraries', list: candidates.value.filter(c => c.mediaType === 'movie') },
  { type: 'tv', title: 'TV libraries', list: candidates.value.filter(c => c.mediaType === 'tv') },
].filter(x => x.list.length))
const severalServers = computed(() => new Set(candidates.value.map(c => c.serverId)).size > 1)
watch(picked, buildGroupDraft, { immediate: true })
</script>

<template>
  <div class="ob-form">
    <fieldset v-for="sec in sections" :key="sec.type" class="ls-set">
      <legend class="ob-label">{{ sec.title }}</legend>
      <label v-for="c in sec.list" :key="memberKey(c)" class="ob-choice ls-row" :class="{ selected: selected.has(memberKey(c)) }">
        <input type="checkbox" :checked="selected.has(memberKey(c))" @change="toggleLibrary(memberKey(c))" />
        <img class="ob-server-icon" :src="`/icons/${c.server}.svg`" alt="" />
        <span>{{ c.libraryName }} <span class="ls-server">{{ SERVER_NAMES[c.server] }}</span></span>
      </label>
    </fieldset>
    <p v-if="!sections.length" class="ob-hint-text">No movie or TV libraries were found. You can add them later in Settings, Libraries.</p>

    <template v-if="severalServers && groupDraft.length">
      <h2 class="ls-h">The same library on several servers</h2>
      <GroupsStep v-model:groups="groupDraft" :existing-ids="groupExistingIds" :locked-members="groupLockedMembers" />
    </template>

    <h2 class="ls-h">Poster artwork</h2>
    <ApiKeyFields :s="s" />
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
.ls-set { border: 0; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.ls-row { align-items: center; }
.ls-row input { margin: 0; }
.ls-server { color: var(--text-secondary); font-size: var(--fs-small); margin-left: 6px; }
.ls-h { margin: var(--space-3) 0 0; font-size: var(--fs-lead); color: var(--text-primary); }
</style>
