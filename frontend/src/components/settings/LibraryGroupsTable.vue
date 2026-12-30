<script setup lang="ts">
// Settings, Library groups: one row per group, one column per media server, so it
// shows which library on each server belong together. A row opens its settings.
import { computed } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import { useSettingsStore, type LibraryGroup, type LibraryGroupMember } from '@/stores/settings'
import { defaultArtPlan } from '@/services/artPlanEdit'
import { libraryArrId } from '@/services/arrWebhook'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { bucketKey, memberKey, proposeGroups, splitGroups, type LibCandidate } from '@/components/onboarding/groupProposals'

const props = defineProps<{
  groups: LibraryGroup[]
  presets: { id: string; name: string }[]
  dirty: string[]
  discovered: { serverId: string; libraryId: string; libraryName: string; mediaType: string }[]
  plexLibraries: { title: string; key: string; type: string }[]
}>()
const emit = defineEmits<{
  select: [id: string]
  'new-group': [mediaType: 'movie' | 'tv']
  create: [group: LibraryGroup]
  add: [group: LibraryGroup, libs: LibraryGroupMember[]]
  join: [from: LibraryGroup, into: LibraryGroup]
}>()

const settings = useSettingsStore()
const serverName = (id: string) => mediaServerLabel(id, settings.mediaServers.value)

// Servers in use, plus any a group still points at.
const servers = computed(() => {
  const ids = settings.mediaServers.value
    .filter(s => s.enabled !== false && (s.id !== 'plex-1' || settings.plexActive.value)).map(s => s.id)
  if (settings.plexActive.value && !ids.includes('plex-1')) ids.unshift('plex-1')
  for (const g of props.groups) for (const m of g.members) if (!ids.includes(m.serverId)) ids.push(m.serverId)
  return ids.map(id => ({ id, name: serverName(id) }))
})
const kinds = computed(() => [
  { type: 'movie' as const, label: 'Movies', add: '+ New movie group', groups: props.groups.filter(g => g.mediaType === 'movie') },
  { type: 'tv' as const, label: 'TV shows', add: '+ New TV group', groups: props.groups.filter(g => g.mediaType === 'tv') },
])

const libraryName = (m: LibraryGroupMember) =>
  (m.serverId === 'plex-1' && props.plexLibraries.find(p => p.key === m.libraryId)?.title) || m.libraryName || m.libraryId
const inCell = (g: LibraryGroup, serverId: string) => g.members.filter(m => m.serverId === serverId)

const free = computed<LibCandidate[]>(() => {
  const used = new Set(props.groups.flatMap(g => g.members.map(memberKey)))
  return [
    ...props.plexLibraries.filter(p => p.type === 'movie' || p.type === 'show')
      .map(p => ({ serverId: 'plex-1', libraryId: p.key, libraryName: p.title, mediaType: p.type === 'movie' ? 'movie' as const : 'tv' as const })),
    ...props.discovered.filter(d => d.mediaType === 'movie' || d.mediaType === 'tv').map(d => ({
      serverId: d.serverId, libraryId: d.libraryId, libraryName: d.libraryName, mediaType: d.mediaType as 'movie' | 'tv',
    })),
  ].filter(c => !used.has(memberKey(c)))
})
const freeFor = (g: LibraryGroup, serverId: string) => free.value.filter(c => c.serverId === serverId && c.mediaType === g.mediaType)
const asMember = (c: LibCandidate): LibraryGroupMember => ({ serverId: c.serverId, libraryId: c.libraryId, libraryName: c.libraryName })

function pick(g: LibraryGroup, serverId: string, e: Event) {
  const select = e.target as HTMLSelectElement
  const c = freeFor(g, serverId).find(x => x.libraryId === select.value)
  select.value = ''
  if (c) emit('add', g, [asMember(c)])
}

const arrName = (g: LibraryGroup) => {
  const list = settings.arrInstances.value
  const i = list.find(x => x.id === libraryArrId(g, list))
  return i ? i.name || (i.type === 'sonarr' ? 'Sonarr' : 'Radarr') : ''
}
const ruleTotal = (g: LibraryGroup) => (g.posterModeRules || []).length
// Step 3 in one line: the poster, then what else goes out by itself.
function artText(g: LibraryGroup): string {
  const p = g.artPlan || defaultArtPlan()
  const po = p.poster
  const id = po.presetId?.includes(':') ? po.presetId : `${po.templateId || 'uniformlogo'}:${po.presetId}`
  const design = po.presetId ? props.presets.find(x => x.id === id)?.name || po.presetId : ''
  const poster = po.source === 'mediux' ? `MediUX${po.overlays ? ' + overlays' : ''}`
    : po.source === 'server' ? `Server's own${po.overlays ? ' + overlays' : ''}`
    : `${design || 'No design'}${po.auto === false ? ' (by hand)' : ''}`
  const more = [
    g.mediaType === 'tv' && (p.titlecard.source === 'mediux' && po.source === 'mediux' || p.titlecard.auto) && p.titlecard.source !== 'server' ? 'title cards' : '',
    p.backdrop.auto && p.backdrop.source !== 'server' ? 'backdrops' : '',
    p.thumb.auto && p.thumb.source !== 'server' ? 'thumb art' : '',
  ].filter(Boolean)
  return [poster, ...more].join(', ')
}

const splits = computed(() => splitGroups(props.groups))
// A free library that fits a group with nothing from its server yet, else a new group.
const fits = computed(() => free.value.flatMap(c => {
  const into = props.groups.find(g => g.mediaType === c.mediaType && !g.members.some(m => m.serverId === c.serverId)
    && g.members.some(m => bucketKey({ libraryName: libraryName(m), libraryId: m.libraryId, mediaType: g.mediaType }) === bucketKey(c)))
  return into ? [{ lib: c, into }] : []
}))
const fresh = computed(() => {
  const fitting = new Set(fits.value.map(f => memberKey(f.lib)))
  return proposeGroups(free.value.filter(c => !fitting.has(memberKey(c))), props.groups)
})
const onServers = (g: LibraryGroup) => g.members.map(m => serverName(m.serverId)).join(', ')
</script>

<template>
  <div class="lgt-scroll">
    <table class="lgt">
      <thead>
        <tr><th>Group</th><th v-for="s in servers" :key="s.id">{{ s.name }}</th><th>Radarr / Sonarr</th><th>Artwork</th><th>Tag rules</th><th></th></tr>
      </thead>
      <tbody v-for="kind in kinds" :key="kind.type">
        <tr class="lgt-kind"><th :colspan="servers.length + 5">{{ kind.label }} <UiButton size="sm" variant="ghost" @click="emit('new-group', kind.type)">{{ kind.add }}</UiButton></th></tr>
        <tr v-for="g in kind.groups" :key="g.id" class="lgt-row" @click="emit('select', g.id)">
          <td class="lgt-name">
            <button type="button" :title="`Settings for ${g.name || 'this group'}`" @click.stop="emit('select', g.id)">{{ g.name || 'New group' }}</button>
            <span v-if="dirty.includes(g.id)" class="lgt-dot" title="Not saved yet">●</span>
          </td>
          <td v-for="s in servers" :key="s.id" :data-server="s.name" :class="{ 'lgt-empty': !inCell(g, s.id).length && !freeFor(g, s.id).length }">
            <span v-for="m in inCell(g, s.id)" :key="m.libraryId" class="lgt-lib">{{ libraryName(m) }}</span>
            <template v-if="!inCell(g, s.id).length">
              <select v-if="freeFor(g, s.id).length" class="lgt-add" :aria-label="`Add a ${s.name} library to ${g.name || 'this group'}`" @click.stop @change="pick(g, s.id, $event)">
                <option value="">+ Add</option>
                <option v-for="c in freeFor(g, s.id)" :key="c.libraryId" :value="c.libraryId">{{ c.libraryName }}</option>
              </select>
              <span v-else class="lgt-none" :title="`No ${s.name} library in this group`">–</span>
            </template>
          </td>
          <td data-server="Radarr / Sonarr"><span :class="arrName(g) ? 'lgt-lib' : 'lgt-none'">{{ arrName(g) || 'None' }}</span></td>
          <td data-server="Artwork"><span class="lgt-lib">{{ artText(g) }}</span></td>
          <td data-server="Tag rules"><span :class="ruleTotal(g) ? 'lgt-lib' : 'lgt-none'">{{ ruleTotal(g) || 'None' }}</span></td>
          <td class="lgt-go" aria-hidden="true">›</td>
        </tr>
        <tr v-if="!kind.groups.length"><td :colspan="servers.length + 5" class="lgt-none">None yet.</td></tr>
      </tbody>
    </table>
  </div>

  <div v-if="splits.length || fits.length" class="lgt-tips">
    <h4>Same library?</h4>
    <p v-for="x in splits" :key="x.from.id">
      <span><b>{{ x.from.name }}</b> ({{ onServers(x.from) }}) looks like <b>{{ x.into.name }}</b> ({{ onServers(x.into) }})</span>
      <UiButton size="sm" @click="emit('join', x.from, x.into)">Put together</UiButton>
    </p>
    <p v-for="f in fits" :key="memberKey(f.lib)">
      <span><b>{{ f.lib.libraryName }}</b> on {{ serverName(f.lib.serverId) }} looks like <b>{{ f.into.name }}</b></span>
      <UiButton size="sm" @click="emit('add', f.into, [asMember(f.lib)])">Add to group</UiButton>
    </p>
  </div>
  <div v-if="fresh.length" class="lgt-tips">
    <h4>On your servers, not in a group</h4>
    <div class="lgt-fresh">
      <UiButton v-for="g in fresh" :key="g.id" size="sm" :title="`Make the group ${g.name}`" @click="emit('create', g)">+ {{ g.name }} ({{ onServers(g) }})</UiButton>
    </div>
  </div>
</template>

<style scoped>
.lgt-scroll { overflow-x: auto; }
.lgt { width: 100%; border-collapse: collapse; font-size: var(--fs-body); }
.lgt th { text-align: left; font-weight: 500; font-size: var(--fs-small); color: var(--text-tertiary); padding: 6px 12px; }
.lgt td { padding: 9px 12px; border-top: 1px solid var(--border); }
.lgt-kind th { padding-top: var(--space-4); color: var(--text-secondary); font-weight: 600; }
.lgt-row { cursor: pointer; }
.lgt-row:hover { background: color-mix(in srgb, var(--text-primary) 4%, transparent); }
.lgt-name button { padding: 0; border: 0; background: none; color: var(--text-primary); font: inherit; font-weight: 600; cursor: pointer; text-align: left; }
.lgt-dot { margin-left: 6px; color: var(--warning); }
.lgt-lib { color: var(--text-secondary); }
.lgt-lib + .lgt-lib::before { content: ', '; }
.lgt-go { width: 24px; color: var(--text-tertiary); text-align: right; }
.lgt-none { color: var(--text-tertiary); }
.lgt-add { width: auto; max-width: 180px; padding: 3px 8px; font-size: var(--fs-small); }
.lgt-tips { margin-top: var(--space-4); padding: var(--space-3); border: 1px solid var(--border); border-radius: var(--radius-md, 8px); }
.lgt-tips h4 { margin: 0 0 var(--space-2); font-size: var(--fs-body); }
.lgt-tips p { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); margin: 0; padding: 6px 0; font-size: var(--fs-small); color: var(--text-secondary); }
.lgt-tips b { color: var(--text-primary); font-weight: 600; }
.lgt-fresh { display: flex; flex-wrap: wrap; gap: var(--space-2); }
/* Phones: a group is a block, with one line per server. */
@media (max-width: 700px) {
  .lgt, .lgt tbody, .lgt tr, .lgt td, .lgt-kind th { display: block; }
  .lgt thead, .lgt .lgt-go { display: none; }
  .lgt-row { padding: 8px 10px; border-top: 1px solid var(--border); }
  .lgt td { padding: 3px 0; border: 0; }
  .lgt td.lgt-empty { display: none; }
  .lgt td[data-server]:not(.lgt-empty) { display: flex; gap: 8px; font-size: var(--fs-small); }
  .lgt td[data-server]::before { content: attr(data-server); flex: 0 0 110px; color: var(--text-tertiary); }
}
</style>
