<script setup lang="ts">
// Settings, Library groups: one card per group: its libraries, its Radarr or
// Sonarr, what its titles get. Every line opens the group at that step.
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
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
  select: [id: string, step?: number]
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
type Line = ArtCell & { label: string }
const art = (g: LibraryGroup): Line[] => [
  { label: 'Poster', ...posterCell(g, designs.value) },
  ...(g.mediaType === 'tv' ? [{ label: 'Title cards', ...cardCell(g, designs.value) }] : []),
  { label: 'Backdrop', ...backdropCell(g, designs.value) },
  ...(extraArtFor(g.members.map(m => m.serverId), settings.mediaServers.value).thumbArt ? [{ label: 'Thumb art', ...thumbCell(g, designs.value) }] : []),
]
// What is on gets a line; what isn't is one short row of buttons.
const shown = (g: LibraryGroup) => art(g).filter(a => a.label === 'Poster' || !a.off)
const unset = (g: LibraryGroup) => art(g).filter(a => a.label !== 'Poster' && a.off)
const rulesText = (n: number) => `${n} rule${n === 1 ? '' : 's'}`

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
  <section v-for="kind in kinds" :key="kind.type" class="lgt-kind">
    <div class="lgt-head"><h4>{{ kind.label }}</h4><UiButton size="sm" @click="emit('new-group', kind.type)">{{ kind.add }}</UiButton></div>
    <LoadingBlock v-if="!kind.groups.length && !settings.loaded.value" label="Loading your groups" :count="2" />
    <p v-else-if="!kind.groups.length" class="lgt-none">None yet.</p>
    <div v-else class="lgt">
      <article v-for="g in kind.groups" :key="g.id" class="lgt-card" :class="{ warn: groupMissing(g, presets) }">
        <header class="lgt-name">
          <h5><button type="button" @click="emit('select', g.id)">{{ g.name || 'New group' }}</button></h5>
          <span v-if="dirty.includes(g.id)" class="lgt-dot" title="Not saved yet">● Unsaved</span>
          <UiButton size="sm" :aria-label="`Edit ${g.name || 'this group'}`" @click="emit('select', g.id)">Edit</UiButton>
        </header>
        <div class="lgt-libs">
          <span v-for="m in g.members" :key="memberKey(m)" class="lgt-chip">{{ libText(g, m) }}</span>
          <span v-if="!g.members.length" class="lgt-missing">Add a library</span>
          <select v-if="freeFor(g).length" class="lgt-add" :aria-label="`Add a library to ${g.name || 'this group'}`" @change="pick(g, $event)">
            <option value="">+ Add library</option>
            <optgroup v-for="x in freeFor(g)" :key="x.id" :label="x.name">
              <option v-for="c in x.libs" :key="c.libraryId" :value="memberKey(c)">{{ c.libraryName }}</option>
            </optgroup>
          </select>
        </div>
        <button type="button" class="lgt-line" @click="emit('select', g.id, 2)">
          <span class="lgt-label">{{ g.mediaType === 'tv' ? 'Sonarr' : 'Radarr' }}</span>
          <span :class="arrName(g) ? 'lgt-val' : 'lgt-none'">{{ arrName(g) || 'None' }}</span>
        </button>
        <button v-for="a in shown(g)" :key="a.label" type="button" class="lgt-line" @click="emit('select', g.id, 3)">
          <span class="lgt-label">{{ a.label }}</span>
          <span :class="a.missing && groupMissing(g, presets) !== 'library' ? 'lgt-missing' : a.off || a.missing ? 'lgt-none' : 'lgt-val'">{{ a.text }}
            <small v-if="a.note">{{ a.note }}</small></span>
        </button>
        <button v-if="ruleTotal(g)" type="button" class="lgt-line" @click="emit('select', g.id, 4)">
          <span class="lgt-label">Tag rules</span>
          <span class="lgt-val">{{ rulesText(ruleTotal(g)) }}</span>
        </button>
        <div v-if="unset(g).length || !ruleTotal(g)" class="lgt-more">
          <span v-if="unset(g).length" class="lgt-none">Not sent:</span>
          <button v-for="a in unset(g)" :key="a.label" type="button" :aria-label="`Set up ${a.label} for ${g.name || 'this group'}`" @click="emit('select', g.id, 3)">+ {{ a.label }}</button>
          <button v-if="!ruleTotal(g)" type="button" class="lgt-rule" :aria-label="`Add a tag rule to ${g.name || 'this group'}`" @click="emit('select', g.id, 4)">+ Tag rule</button>
        </div>
      </article>
    </div>
  </section>

</template>

<style scoped>
.lgt-kind + .lgt-kind { margin-top: var(--space-5); }
.lgt-head { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); margin-bottom: var(--space-3); }
.lgt-head h4 { margin: 0; font-size: var(--fs-body); font-weight: 600; }
.lgt { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 270px), 1fr)); gap: var(--space-4); align-items: start; }
.lgt-card { display: flex; flex-direction: column; border: 1px solid var(--border); border-radius: var(--radius-lg, 12px); background: color-mix(in srgb, var(--text-primary) 3%, transparent); padding: var(--space-2); min-width: 0; }
.lgt-card.warn { border-color: color-mix(in srgb, var(--warning) 45%, transparent); }
.lgt-name { display: flex; align-items: center; gap: var(--space-2); padding: var(--space-2) var(--space-2) var(--space-2) var(--space-3); }
.lgt-name h5 { margin: 0 auto 0 0; min-width: 0; font-size: 1.05rem; font-weight: 600; }
.lgt-name h5 button { padding: 0; border: 0; background: none; color: inherit; font: inherit; cursor: pointer; text-align: left; overflow-wrap: anywhere; }
.lgt-name h5 button:hover { color: var(--accent); }
.lgt-dot { color: var(--warning); font-size: var(--fs-small); white-space: nowrap; }
.lgt-libs { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 0 var(--space-3) var(--space-3); }
.lgt-chip { padding: 3px 10px; border-radius: 999px; background: color-mix(in srgb, var(--text-primary) 8%, transparent); font-size: var(--fs-small); }
.lgt-add { width: auto; max-width: 140px; min-height: 28px; padding: 2px 8px; border-style: dashed; border-radius: 999px; font-size: var(--fs-small); }
.lgt-line { display: flex; align-items: baseline; gap: var(--space-3); width: 100%; min-height: 36px; padding: 8px var(--space-3); border: 0; border-top: 1px solid var(--border); background: none; color: inherit; font: inherit; font-size: var(--fs-body); text-align: left; cursor: pointer; }
.lgt-line::after { content: '›'; margin-left: auto; color: var(--text-tertiary); }
.lgt-line:hover, .lgt-line:focus-visible { background: color-mix(in srgb, var(--accent) 9%, transparent); }
.lgt-line:hover::after { color: var(--accent); }
.lgt-line small { display: block; font-size: var(--fs-caption); color: var(--text-tertiary); }
.lgt-label { flex: 0 0 92px; font-size: var(--fs-small); color: var(--text-secondary); }
.lgt-val { color: var(--text-primary); min-width: 0; overflow-wrap: anywhere; }
.lgt-none { color: var(--text-tertiary); }
.lgt-missing { color: var(--warning); }
.lgt-more { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 10px var(--space-3) 8px; border-top: 1px solid var(--border); font-size: var(--fs-small); }
.lgt-more button { padding: 4px 10px; border: 1px dashed var(--border-strong, color-mix(in srgb, var(--text-primary) 22%, transparent)); border-radius: 999px; background: none; color: var(--text-secondary); font: inherit; cursor: pointer; }
.lgt-more button:hover, .lgt-more button:focus-visible { color: var(--accent); border-color: var(--accent); }
.lgt-tips { margin-bottom: var(--space-4); padding: var(--space-3); border: 1px solid var(--border); border-radius: var(--radius-md, 8px); }
.lgt-tips h4 { margin: 0 0 var(--space-2); font-size: var(--fs-body); }
.lgt-tips p { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); margin: 0; padding: 6px 0; font-size: var(--fs-small); color: var(--text-secondary); }
.lgt-tips b { color: var(--text-primary); font-weight: 600; }
.lgt-fresh { display: flex; flex-wrap: wrap; gap: var(--space-2); }
@media (max-width: 640px) { .lgt-line { min-height: 44px; } .lgt-add, .lgt-more button { min-height: 40px; } }
</style>
