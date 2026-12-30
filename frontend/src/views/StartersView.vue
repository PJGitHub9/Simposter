<script setup lang="ts">
import PageHeader from '@/components/ui/PageHeader.vue'
import StarterOverlaysModal from '@/components/overlay/StarterOverlaysModal.vue'
import StarterDesigns from '@/components/designs/StarterDesigns.vue'
</script>

<template>
  <div class="starters">
    <PageHeader flush title="Starters" subtitle="Ready-made overlays and designs to begin with. Adding one sends nothing." />
    <StarterOverlaysModal inline />
    <StarterDesigns />
  </div>
</template>

<style scoped>
.starters { display: flex; flex-direction: column; gap: var(--space-4); min-width: 0; }
</style>
