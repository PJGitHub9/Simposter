<script setup lang="ts">
// One section of Settings: built when first opened, then kept. It updates on its
// own, so an error in one section can't stop the others from switching.
import { computed, inject, ref, watch } from 'vue'
import { SECTIONS_KEY } from './rows'

const props = defineProps<{ id: string }>()
const page = inject(SECTIONS_KEY)!
const root = ref<HTMLElement | null>(null)
const on = computed(() => page.active.value === props.id)
const built = computed(() => page.built(props.id))
// Set straight on the element too: it still hides when its own update failed.
watch(on, v => { if (root.value) root.value.style.display = v ? '' : 'none' }, { flush: 'sync' })
</script>

<template>
  <div v-if="built" ref="root" v-columns v-show="on" :data-section="id"><slot /></div>
</template>
