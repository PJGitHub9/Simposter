<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import PageHeader from '@/components/ui/PageHeader.vue'
import StarterOverlaysModal from '@/components/overlay/StarterOverlaysModal.vue'
import StarterDesigns from '@/components/designs/StarterDesigns.vue'

// The Overlays and Designs pages each open their own half; an old link shows both.
const route = useRoute()
const half = computed(() => String(route.query.for || ''))
const about = computed(() => ({
  overlays: 'Overlays to begin with. Adding one sends nothing.',
  designs: 'Designs to begin with. Adding one sends nothing.',
}[half.value] || 'Ready-made overlays and designs to begin with. Adding one sends nothing.'))
</script>

<template>
  <div class="starters">
    <PageHeader flush title="Ready-made" :subtitle="about" />
    <StarterOverlaysModal v-if="half !== 'designs'" inline />
    <StarterDesigns v-if="half !== 'overlays'" />
  </div>
</template>

<style scoped>
.starters { display: flex; flex-direction: column; gap: var(--space-4); min-width: 0; }
</style>
