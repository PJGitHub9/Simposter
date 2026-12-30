<script setup lang="ts">
import { templateLabel } from '@/services/templateNames'
import { ref } from 'vue'
import { usePresetService } from '../../services/presets'
import type { PresetOptions } from '../../services/types'
import { useNotification } from '@/composables/useNotification'

const { templates, presets, loading, error, selectedTemplate, selectedPreset, load, savePreset } = usePresetService()

const optionsJson = ref('')
const { error: notifyError } = useNotification()

const handleSave = async () => {
  let parsed: PresetOptions | undefined
  if (optionsJson.value.trim()) {
    try {
      parsed = JSON.parse(optionsJson.value)
    } catch {
      notifyError('Invalid JSON')
      return
    }
  }
  await savePreset(parsed)
}

load()
</script>

<template>
  <div class="panel glass">
    <div class="panel__title">Template & design</div>
    <div v-if="error" class="callout error">{{ error }}</div>
    <div v-else>
      <label class="field">
        <span>Template</span>
        <select v-model="selectedTemplate">
          <option v-for="tpl in templates" :key="tpl" :value="tpl">{{ templateLabel(tpl) }}</option>
        </select>
      </label>
      <label class="field">
        <span>Design</span>
        <select v-model="selectedPreset">
          <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
      </label>
      <label class="field">
        <span>Options (JSON, optional when saving)</span>
        <textarea v-model="optionsJson" rows="4" placeholder='{"poster_zoom":0.9}'></textarea>
      </label>
      <div class="actions">
        <button :disabled="loading" @click="savePreset()">Save Current</button>
        <button :disabled="loading" class="ghost" @click="handleSave">Save with JSON</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.panel__title {
  font-weight: 700;
  margin-bottom: 8px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 8px;
}

select,
textarea {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 8px;
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
}

.actions {
  display: flex;
  gap: 8px;
}

button {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 8px 12px;
  background: color-mix(in srgb, var(--text-primary) 5%, transparent);
  color: var(--text-primary);
  cursor: pointer;
}

button.ghost {
  background: transparent;
}

.callout.error {
  border: 1px solid rgba(255, 126, 126, 0.4);
  padding: 8px;
  border-radius: 8px;
}
</style>
