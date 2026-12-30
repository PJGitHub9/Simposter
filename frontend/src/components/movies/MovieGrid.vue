<script setup lang="ts">
import { onMounted } from 'vue'
import MovieCard from './MovieCard.vue'
import { useDriftKeys } from '@/composables/useDriftKeys'

type Entry = {
  title: string
  year?: number | string
  addedAt?: number
  status?: string
  poster?: string | null
  key: string
  edition?: string | null
  server_id?: string | null
  also_on?: string[] | null
  other_servers?: { server_id: string; rating_key: string }[] | null
  poster_mode?: string | null
  poster_mode_reason?: string | null
  poster_following?: { creator: string; overlays: boolean } | null
  poster_mode_warning?: string | null
}

const props = defineProps<{
  // Left out where the page's own title already says it.
  heading?: string
  items: Entry[]
  cachedKeys?: Set<string>
  isTV?: boolean
  // All titles, when `items` is one page of them.
  total?: number
  // The page's header already counts the titles.
  hideHeading?: boolean
  // Select mode: a click ticks the card instead of opening it.
  selecting?: boolean
  picked?: Set<string>
}>()

// A card's own `.key` is whichever server currently "wins" the merged-grid
// dedup (Quirk #67/#74/#84 -- the preferred-server toggle changes which
// server's rating_key a merged item displays under). A resend cache entry
// is written per rating_key, not per tmdb_id -- so a poster rendered/sent
// back when the item only had a Plex rating_key still only has a cache
// entry under THAT rating_key, even after linking a Jellyfin server and
// switching "Show posters from" to prefer it. Checking only `item.key`
// against `cachedKeys` then misses a genuinely resendable render sitting
// under a sibling server's rating_key (`item.other_servers`) -- exactly
// what the multi-server resend picker (Quirk #76) already lets you target.
// User-reported directly: the resend arrow disappeared switching a merged
// library's preferred server from Plex to Jellyfin, even for items already
// sent to Plex.
//
// Resolves to the ACTUAL rating_key the cached bytes live under (home key,
// or whichever sibling's), not just whether one exists -- MovieCard needs
// this real key, not a boolean, because /api/render-cache/{rating_key}/resend
// and /preview both look the cache up by URL-path rating_key. Passing the
// currently-displayed (possibly cache-less) key there would 404 even though
// a cache genuinely exists under a sibling server's key.
function cacheSourceKey(item: Entry): string | null {
  if (!props.cachedKeys) return null
  if (props.cachedKeys.has(item.key)) return item.key
  const match = (item.other_servers || []).find(s => props.cachedKeys!.has(s.rating_key))
  return match ? match.rating_key : null
}

// Poster changed outside Simposter on any of the item's servers.
const drift = useDriftKeys()
onMounted(() => { drift.load() })
const posterChanged = (item: Entry) => drift.changed([item.key, ...(item.other_servers || []).map(s => s.rating_key)])

const emit = defineEmits<{
  (e: 'select', movie: Entry): void
  (e: 'refresh', key: string): void
  (e: 'resend-done', key: string): void
  (e: 'toggle', key: string, shift: boolean): void
}>()
</script>

<template>
  <section class="grid-block">
    <div v-if="!hideHeading" class="heading-row">
      <h2 v-if="heading">{{ heading }}</h2>
      <p class="count">{{ total ?? items.length }} items</p>
    </div>
    <div class="grid">
      <MovieCard
        v-for="item in items"
        :key="item.key"
        :title="item.title"
        :year="item.year"
        :addedAt="item.addedAt"
        :poster="item.poster"
        :status="item.status"
        :ratingKey="item.key"
        :cacheRatingKey="cacheSourceKey(item)"
        :edition="item.edition"
        :hasCachedPoster="!!cacheSourceKey(item)"
        :posterChanged="posterChanged(item)"
        :isTV="isTV"
        :serverId="item.server_id"
        :alsoOn="item.also_on"
        :otherServers="item.other_servers"
        :posterMode="item.poster_mode"
        :posterModeReason="item.poster_mode_reason"
        :posterFollowing="item.poster_following"
        :posterModeWarning="item.poster_mode_warning"
        :selecting="selecting"
        :selected="picked?.has(item.key)"
        @select="(e) => selecting ? emit('toggle', item.key, e.shiftKey) : emit('select', item)"
        @refresh="emit('refresh', item.key)"
        @resend-done="emit('resend-done', item.key)"
      />
    </div>
  </section>
</template>

<style scoped>
.grid-block {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.heading-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: #d8e3ff;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--border);
}

.heading-row h2 {
  font-size: var(--fs-heading);
  font-weight: 700;
  letter-spacing: 0.3px;
}

.count {
  font-size: var(--fs-small);
  color: var(--muted);
  font-weight: 500;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(var(--tile, 160px), 1fr));
  gap: 14px;
}

/* Mobile responsive styles */
@media (max-width: 900px) {
  .grid-block {
    gap: 12px;
  }

  .heading-row h2 {
    font-size: var(--fs-title);
  }

  .count {
    font-size: var(--fs-meta);
  }

  .grid {
    grid-template-columns: repeat(auto-fill, minmax(min(var(--tile, 130px), 45%), 1fr));
    gap: 10px;
  }
}

@media (max-width: 600px) {
  .grid-block {
    gap: 10px;
  }

  .heading-row {
    padding-bottom: 6px;
  }

  .heading-row h2 {
    font-size: var(--fs-lead);
  }

  .count {
    font-size: var(--fs-caption);
  }

  .grid {
    grid-template-columns: repeat(auto-fill, minmax(calc(var(--tile, 160px) * 0.62), 1fr));
    gap: 8px;
  }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .heading-row { color: var(--text-primary); }
</style>
