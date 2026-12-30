<script setup lang="ts">
// Settings, Library groups: one row per group: its libraries, its Radarr or
// Sonarr, where each kind of art comes from. A row opens its settings.
import { computed, ref } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import { useSettingsStore, type LibraryGroup, type LibraryGroupMember } from '@/stores/settings'
import { extraArtFor } from '@/services/thumbTargets'
import { backdropCell, cardCell, groupMissing, posterCell, thumbCell, type ArtCell, type Designs } from '@/services/groupSetup'
import { loadBackdropPresets, loadCardPresets, loadThumbPresets, type ThumbPresetRef } from '@/services/thumbPresets'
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
// "Plex" where the library is called like the group, else "Plex: Movies".
const libText = (g: LibraryGroup, m: LibraryGroupMember) =>
  libraryName(m).toLowerCase() === (g.name || '').toLowerCase() ? serverName(m.serverId) : `${serverName(m.serverId)}: ${libraryName(m)}`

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
// Libraries of servers this group has nothing from yet.
const freeFor = (g: LibraryGroup) => servers.value
  .filter(s => !g.members.some(m => m.serverId === s.id))
  .map(s => ({ ...s, libs: free.value.filter(c => c.serverId === s.id && c.mediaType === g.mediaType) }))
  .filter(s => s.libs.length)
const asMember = (c: LibCandidate): LibraryGroupMember => ({ serverId: c.serverId, libraryId: c.libraryId, libraryName: c.libraryName })

function pick(g: LibraryGroup, e: Event) {
  const select = e.target as HTMLSelectElement
  const c = free.value.find(x => memberKey(x) === select.value)
  select.value = ''
  if (c) emit('add', g, [asMember(c)])
}

const arrName = (g: LibraryGroup) => {
  const list = settings.arrInstances.value
  const i = list.find(x => x.id === libraryArrId(g, list))
  return i ? i.name || (i.type === 'sonarr' ? 'Sonarr' : 'Radarr') : ''
}
const ruleTotal = (g: LibraryGroup) => (g.posterModeRules || []).length
// Step 3, one column per kind of art.
const cards = ref<ThumbPresetRef[]>([])
const thumbs = ref<ThumbPresetRef[]>([])
const backdrops = ref<ThumbPresetRef[]>([])
void loadCardPresets().then(x => { cards.value = x })
void loadThumbPresets().then(x => { thumbs.value = x })
void loadBackdropPresets().then(x => { backdrops.value = x })
const designs = computed<Designs>(() => ({ posters: props.presets, cards: cards.value, thumbs: thumbs.value, backdrops: backdrops.value }))
const NONE: ArtCell = { text: '–', off: true }
const art = (g: LibraryGroup) => [
  { label: 'Poster', ...posterCell(g, designs.value) },
  { label: 'Title cards', ...(g.mediaType === 'tv' ? cardCell(g, designs.value) : NONE), title: g.mediaType === 'tv' ? '' : 'Movies have no title cards' },
  { label: 'Backdrop', ...backdropCell(g, designs.value) },
  { label: 'Thumb art', ...(extraArtFor(g.members.map(m => m.serverId), settings.mediaServers.value).thumbArt ? thumbCell(g, designs.value) : NONE), title: 'For Jellyfin and Emby' },
]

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
        <tr><th>Group</th><th>Libraries</th><th>Radarr / Sonarr</th><th>Poster</th><th>Title cards</th><th>Backdrop</th><th>Thumb art</th><th>Tag rules</th><th></th></tr>
      </thead>
      <tbody v-for="kind in kinds" :key="kind.type">
        <tr class="lgt-kind"><th :colspan="9">{{ kind.label }} <UiButton size="sm" variant="ghost" @click="emit('new-group', kind.type)">{{ kind.add }}</UiButton></th></tr>
        <tr v-for="g in kind.groups" :key="g.id" class="lgt-row" @click="emit('select', g.id)">
          <td class="lgt-name">
            <button type="button" :title="`Settings for ${g.name || 'this group'}`" @click.stop="emit('select', g.id)">{{ g.name || 'New group' }}</button>
            <span v-if="dirty.includes(g.id)" class="lgt-dot" title="Not saved yet">●</span>
          </td>
          <td data-server="Libraries" class="lgt-libs">
            <span v-if="g.members.length" class="lgt-lib">{{ g.members.map(m => libText(g, m)).join(', ') }}</span>
            <span v-else class="lgt-missing">Add a library</span>
            <select v-if="freeFor(g).length" class="lgt-add" :aria-label="`Add a library to ${g.name || 'this group'}`" @click.stop @change="pick(g, $event)">
              <option value="">+ Add</option>
              <optgroup v-for="x in freeFor(g)" :key="x.id" :label="x.name">
                <option v-for="c in x.libs" :key="c.libraryId" :value="memberKey(c)">{{ c.libraryName }}</option>
              </optgroup>
            </select>
          </td>
          <td data-server="Radarr / Sonarr"><span :class="arrName(g) ? 'lgt-lib' : 'lgt-none'">{{ arrName(g) || 'None' }}</span></td>
          <td v-for="a in art(g)" :key="a.label" :data-server="a.label" :title="'title' in a ? a.title || undefined : undefined" :class="{ 'lgt-empty': a.text === '–' }">
            <span :class="a.missing && groupMissing(g, presets) !== 'library' ? 'lgt-missing' : a.off || a.missing ? 'lgt-none' : 'lgt-lib'">{{ a.text }}</span>
            <small v-if="a.note" class="lgt-note">{{ a.note }}</small>
          </td>
          <td data-server="Tag rules"><span :class="ruleTotal(g) ? 'lgt-lib' : 'lgt-none'">{{ ruleTotal(g) || 'None' }}</span></td>
          <td class="lgt-go" aria-hidden="true">›</td>
        </tr>
        <tr v-if="!kind.groups.length"><td :colspan="9" class="lgt-none">None yet.</td></tr>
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
.lgt th { white-space: nowrap; text-align: left; font-weight: 500; font-size: var(--fs-small); color: var(--text-tertiary); padding: 6px 10px; }
.lgt td { padding: 9px 10px; border-top: 1px solid var(--border); }
.lgt-kind th { padding-top: var(--space-4); color: var(--text-secondary); font-weight: 600; }
.lgt-row { cursor: pointer; }
.lgt-row:hover { background: color-mix(in srgb, var(--text-primary) 4%, transparent); }
.lgt-name button { padding: 0; border: 0; background: none; color: var(--text-primary); font: inherit; font-weight: 600; cursor: pointer; text-align: left; }
.lgt-dot { margin-left: 6px; color: var(--warning); }
.lgt-lib { color: var(--text-secondary); }
.lgt-go { width: 24px; color: var(--text-tertiary); text-align: right; }
.lgt-none { color: var(--text-tertiary); }
.lgt-row td[data-server='Poster'] .lgt-lib { white-space: nowrap; }
.lgt-missing { color: var(--warning); white-space: nowrap; }
.lgt-note { display: block; font-size: var(--fs-caption); color: var(--text-tertiary); }
.lgt-libs { max-width: 300px; }
.lgt-add { width: auto; max-width: 90px; margin-left: 8px; padding: 3px 8px; font-size: var(--fs-small); }
.lgt-tips { margin-top: var(--space-4); padding: var(--space-3); border: 1px solid var(--border); border-radius: var(--radius-md, 8px); }
.lgt-tips h4 { margin: 0 0 var(--space-2); font-size: var(--fs-body); }
.lgt-tips p { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); margin: 0; padding: 6px 0; font-size: var(--fs-small); color: var(--text-secondary); }
.lgt-tips b { color: var(--text-primary); font-weight: 600; }
.lgt-fresh { display: flex; flex-wrap: wrap; gap: var(--space-2); }
/* Phones: a group is a block, with one line per question. */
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
