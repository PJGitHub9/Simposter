<script setup lang="ts">
import EditorCard from './EditorCard.vue'

const props = defineProps<{
  enabled: boolean
  customText: string
  fontFamily: string
  fontSize: number
  fontWeight: string
  textColor: string
  textAlign: string
  textTransform: string
  letterSpacing: number
  lineHeight: number
  positionY: number
  shadowEnabled: boolean
  shadowBlur: number
  shadowOffsetX: number
  shadowOffsetY: number
  shadowColor: string
  shadowOpacity: number
  strokeEnabled: boolean
  strokeWidth: number
  strokeColor: string
  availableFonts: string[]
  // Uniform Logo places Custom Text with its own box, so the vertical-position slider doesn't apply.
  hidePosition?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:enabled', value: boolean): void
  (e: 'update:customText', value: string): void
  (e: 'update:fontFamily', value: string): void
  (e: 'update:fontSize', value: number): void
  (e: 'update:fontWeight', value: string): void
  (e: 'update:textColor', value: string): void
  (e: 'update:textAlign', value: string): void
  (e: 'update:textTransform', value: string): void
  (e: 'update:letterSpacing', value: number): void
  (e: 'update:lineHeight', value: number): void
  (e: 'update:positionY', value: number): void
  (e: 'update:shadowEnabled', value: boolean): void
  (e: 'update:shadowBlur', value: number): void
  (e: 'update:shadowOffsetX', value: number): void
  (e: 'update:shadowOffsetY', value: number): void
  (e: 'update:shadowColor', value: string): void
  (e: 'update:shadowOpacity', value: number): void
  (e: 'update:strokeEnabled', value: boolean): void
  (e: 'update:strokeWidth', value: number): void
  (e: 'update:strokeColor', value: string): void
}>()

const fontWeights = ['100', '200', '300', '400', '500', '600', '700', '800', '900']
const textAlignments = ['left', 'center', 'right']
const textTransforms = ['none', 'uppercase', 'lowercase', 'capitalize']
</script>

<template>
  <div class="text-overlay-panel">
    <div class="panel-header">
      <div class="panel-title">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M4 7V4h16v3M9 20h6M12 4v16"/>
        </svg>
        Custom Text Overlay
      </div>
      <label class="toggle-switch">
        <input
          type="checkbox"
          :checked="enabled"
          @change="emit('update:enabled', ($event.target as HTMLInputElement).checked)"
        />
        <span class="toggle-slider"></span>
      </label>
    </div>

    <div v-if="enabled" class="panel-content">
      <!-- Text Input -->
      <div class="field-group">
        <label class="field-label">
          Text Content
          <textarea
            :value="customText"
            @input="emit('update:customText', ($event.target as HTMLTextAreaElement).value)"
            rows="2"
            placeholder="Enter custom text..."
            class="text-input"
          ></textarea>
        </label>
        <div class="field-hint">
          Press Enter for a new line. Use placeholders: {title}, {year}, {season} (Season 1), {season number}, {season name} (the season's own name)
        </div>
      </div>

      <!-- Parent-provided controls (the Text box card) -->
      <slot />

      <!-- Font Settings -->
      <EditorCard title="Font" :default-open="true" :summary="`${fontFamily} · ${fontSize}px`">

        <label class="field-label">
          Font Family
          <select :value="fontFamily" @change="emit('update:fontFamily', ($event.target as HTMLSelectElement).value)">
            <optgroup v-if="availableFonts.length > 0" label="Available Fonts">
              <option v-for="font in availableFonts" :key="font" :value="font">{{ font }}</option>
            </optgroup>
            <optgroup v-else label="Fonts">
              <option value="Arial">Arial</option>
              <option value="Helvetica">Helvetica</option>
              <option value="Times New Roman">Times New Roman</option>
              <option value="Georgia">Georgia</option>
              <option value="Verdana">Verdana</option>
              <option value="Courier New">Courier New</option>
              <option value="Impact">Impact</option>
            </optgroup>
          </select>
        </label>

        <div class="slider">
          <label>Font Size</label>
          <div class="slider-row">
            <input
              :value="fontSize"
              @input="emit('update:fontSize', Number(($event.target as HTMLInputElement).value))"
              type="range"
              min="20"
              max="400"
            />
            <input
              :value="fontSize"
              @input="emit('update:fontSize', Number(($event.target as HTMLInputElement).value))"
              type="number"
              min="20"
              max="400"
              class="slider-num"
            />
          </div>
        </div>

        <label class="field-label">
          Font Weight
          <select :value="fontWeight" @change="emit('update:fontWeight', ($event.target as HTMLSelectElement).value)">
            <option v-for="weight in fontWeights" :key="weight" :value="weight">
              {{ weight === '400' ? 'Normal (400)' : weight === '700' ? 'Bold (700)' : weight }}
            </option>
          </select>
        </label>

        <label class="field-label">
          Text Color
          <input
            :value="textColor"
            @input="emit('update:textColor', ($event.target as HTMLInputElement).value)"
            type="color"
          />
        </label>
      </EditorCard>

      <!-- Text Styling -->
      <EditorCard title="Alignment &amp; spacing" :summary="`${textAlign} · ${textTransform}`">

        <label class="field-label">
          Text Align
          <div class="button-group">
            <button
              v-for="align in textAlignments"
              :key="align"
              :class="['align-btn', { active: textAlign === align }]"
              @click="emit('update:textAlign', align)"
            >
              <svg v-if="align === 'left'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="17" y1="10" x2="3" y2="10"/>
                <line x1="21" y1="6" x2="3" y2="6"/>
                <line x1="21" y1="14" x2="3" y2="14"/>
                <line x1="17" y1="18" x2="3" y2="18"/>
              </svg>
              <svg v-else-if="align === 'center'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="18" y1="10" x2="6" y2="10"/>
                <line x1="21" y1="6" x2="3" y2="6"/>
                <line x1="21" y1="14" x2="3" y2="14"/>
                <line x1="18" y1="18" x2="6" y2="18"/>
              </svg>
              <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="21" y1="10" x2="7" y2="10"/>
                <line x1="21" y1="6" x2="3" y2="6"/>
                <line x1="21" y1="14" x2="3" y2="14"/>
                <line x1="21" y1="18" x2="7" y2="18"/>
              </svg>
            </button>
          </div>
        </label>

        <label class="field-label">
          Text Transform
          <select :value="textTransform" @change="emit('update:textTransform', ($event.target as HTMLSelectElement).value)">
            <option v-for="transform in textTransforms" :key="transform" :value="transform">
              {{ transform.charAt(0).toUpperCase() + transform.slice(1) }}
            </option>
          </select>
        </label>

        <div class="slider">
          <label>Letter Spacing</label>
          <div class="slider-row">
            <input
              :value="letterSpacing"
              @input="emit('update:letterSpacing', Number(($event.target as HTMLInputElement).value))"
              type="range"
              min="-5"
              max="20"
            />
            <input
              :value="letterSpacing"
              @input="emit('update:letterSpacing', Number(($event.target as HTMLInputElement).value))"
              type="number"
              min="-5"
              max="20"
              class="slider-num"
            />
          </div>
        </div>

        <div class="slider">
          <label>Line Height</label>
          <div class="slider-row">
            <input
              :value="lineHeight"
              @input="emit('update:lineHeight', Number(($event.target as HTMLInputElement).value))"
              type="range"
              min="80"
              max="200"
            />
            <input
              :value="lineHeight"
              @input="emit('update:lineHeight', Number(($event.target as HTMLInputElement).value))"
              type="number"
              min="80"
              max="200"
              class="slider-num"
            />
          </div>
        </div>

        <div v-if="!hidePosition" class="slider">
          <label>Vertical Position %</label>
          <div class="slider-row">
            <input
              :value="positionY"
              @input="emit('update:positionY', Number(($event.target as HTMLInputElement).value))"
              type="range"
              min="0"
              max="100"
            />
            <input
              :value="positionY"
              @input="emit('update:positionY', Number(($event.target as HTMLInputElement).value))"
              type="number"
              min="0"
              max="100"
              class="slider-num"
            />
          </div>
        </div>
      </EditorCard>

      <!-- Text Shadow -->
      <EditorCard title="Shadow" :summary="shadowEnabled ? 'On' : 'Off'">
        <label class="checkbox-label">
          <input
            type="checkbox"
            :checked="shadowEnabled"
            @change="emit('update:shadowEnabled', ($event.target as HTMLInputElement).checked)"
          />
          <span>Enable Text Shadow</span>
        </label>

        <div v-if="shadowEnabled" class="shadow-controls">
          <div class="slider">
            <label>Shadow Blur</label>
            <div class="slider-row">
              <input
                :value="shadowBlur"
                @input="emit('update:shadowBlur', Number(($event.target as HTMLInputElement).value))"
                type="range"
                min="0"
                max="50"
              />
              <input
                :value="shadowBlur"
                @input="emit('update:shadowBlur', Number(($event.target as HTMLInputElement).value))"
                type="number"
                min="0"
                max="50"
                class="slider-num"
              />
            </div>
          </div>

          <div class="slider">
            <label>Shadow Offset X</label>
            <div class="slider-row">
              <input
                :value="shadowOffsetX"
                @input="emit('update:shadowOffsetX', Number(($event.target as HTMLInputElement).value))"
                type="range"
                min="-30"
                max="30"
              />
              <input
                :value="shadowOffsetX"
                @input="emit('update:shadowOffsetX', Number(($event.target as HTMLInputElement).value))"
                type="number"
                min="-30"
                max="30"
                class="slider-num"
              />
            </div>
          </div>

          <div class="slider">
            <label>Shadow Offset Y</label>
            <div class="slider-row">
              <input
                :value="shadowOffsetY"
                @input="emit('update:shadowOffsetY', Number(($event.target as HTMLInputElement).value))"
                type="range"
                min="-30"
                max="30"
              />
              <input
                :value="shadowOffsetY"
                @input="emit('update:shadowOffsetY', Number(($event.target as HTMLInputElement).value))"
                type="number"
                min="-30"
                max="30"
                class="slider-num"
              />
            </div>
          </div>

          <label class="field-label">
            Shadow Color
            <input
              :value="shadowColor"
              @input="emit('update:shadowColor', ($event.target as HTMLInputElement).value)"
              type="color"
            />
          </label>

          <div class="slider">
            <label>Shadow Opacity %</label>
            <div class="slider-row">
              <input
                :value="shadowOpacity"
                @input="emit('update:shadowOpacity', Number(($event.target as HTMLInputElement).value))"
                type="range"
                min="0"
                max="100"
              />
              <input
                :value="shadowOpacity"
                @input="emit('update:shadowOpacity', Number(($event.target as HTMLInputElement).value))"
                type="number"
                min="0"
                max="100"
                class="slider-num"
              />
            </div>
          </div>
        </div>
      </EditorCard>

      <!-- Text Stroke -->
      <EditorCard title="Outline" :summary="strokeEnabled ? `${strokeWidth}px` : 'Off'">
        <label class="checkbox-label">
          <input
            type="checkbox"
            :checked="strokeEnabled"
            @change="emit('update:strokeEnabled', ($event.target as HTMLInputElement).checked)"
          />
          <span>Enable Text Outline</span>
        </label>

        <div v-if="strokeEnabled" class="stroke-controls">
          <div class="slider">
            <label>Outline Width</label>
            <div class="slider-row">
              <input
                :value="strokeWidth"
                @input="emit('update:strokeWidth', Number(($event.target as HTMLInputElement).value))"
                type="range"
                min="1"
                max="20"
              />
              <input
                :value="strokeWidth"
                @input="emit('update:strokeWidth', Number(($event.target as HTMLInputElement).value))"
                type="number"
                min="1"
                max="20"
                class="slider-num"
              />
            </div>
          </div>

          <label class="field-label">
            Outline Color
            <input
              :value="strokeColor"
              @input="emit('update:strokeColor', ($event.target as HTMLInputElement).value)"
              type="color"
            />
          </label>
        </div>
      </EditorCard>
    </div>
  </div>
</template>

<style scoped>
.text-overlay-panel {
  background: color-mix(in srgb, var(--accent) 4%, transparent);
  border: 1px solid color-mix(in srgb, var(--accent) 20%, transparent);
  border-radius: 12px;
  overflow: hidden;
  margin-top: 16px;
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  background: color-mix(in srgb, var(--accent) 8%, transparent);
  border-bottom: 1px solid color-mix(in srgb, var(--accent) 15%, transparent);
}

.panel-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--fs-body);
  font-weight: 600;
  color: var(--accent);
}

.panel-title svg {
  flex-shrink: 0;
}

.toggle-switch {
  position: relative;
  display: inline-block;
  width: 44px;
  height: 24px;
  cursor: pointer;
}

.toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.toggle-slider {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: color-mix(in srgb, var(--text-primary) 10%, transparent);
  border: 1px solid var(--border);
  transition: 0.3s;
  border-radius: 24px;
}

.toggle-slider:before {
  position: absolute;
  content: "";
  height: 16px;
  width: 16px;
  left: 3px;
  bottom: 3px;
  background-color: #dce6ff;
  transition: 0.3s;
  border-radius: 50%;
}

input:checked + .toggle-slider {
  background-color: var(--accent);
  border-color: var(--accent);
}

input:checked + .toggle-slider:before {
  transform: translateX(20px);
  background-color: white;
}

.panel-content {
  padding: 14px;
}

.field-group {
  margin-bottom: 12px;
}

.field-label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 10px;
  font-size: var(--fs-meta);
  font-weight: 500;
  color: var(--text-secondary);
}

.field-hint {
  font-size: var(--fs-caption);
  color: color-mix(in srgb, var(--accent) 70%, transparent);
  margin-top: 4px;
  font-style: italic;
}

.text-input,
.field-label select,
.field-label input[type='color'] {
  width: 100%;
  padding: 8px;
  border-radius: 7px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
  font-size: var(--fs-small);
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

textarea.text-input {
  resize: vertical;
  font-family: inherit;
}

.text-input:focus,
.field-label select:focus {
  outline: none;
  border-color: color-mix(in srgb, var(--accent) 50%, transparent);
  background: color-mix(in srgb, var(--text-primary) 6%, transparent);
}

.field-label input[type='color'] {
  height: 38px;
  cursor: pointer;
}

.button-group {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 4px;
}

.align-btn {
  padding: 8px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent);
  border-radius: 6px;
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-secondary);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  display: flex;
  align-items: center;
  justify-content: center;
}

.align-btn:hover {
  background: color-mix(in srgb, var(--text-primary) 8%, transparent);
  border-color: color-mix(in srgb, var(--accent) 30%, transparent);
}

.align-btn.active {
  background: color-mix(in srgb, var(--accent) 15%, transparent);
  border-color: var(--accent);
  color: var(--accent);
}

.slider {
  margin-bottom: 12px;
}

.slider label {
  font-size: var(--fs-meta);
  font-weight: 500;
  color: var(--text-secondary);
  margin-bottom: 6px;
  display: block;
}

.slider-row {
  display: grid;
  grid-template-columns: 1fr 70px;
  gap: 8px;
  align-items: center;
}

.slider-row input[type='range'] {
  width: 100%;
}

/* Compact sliders: label, bar and number on one line */
.slider:has(> .slider-row) {
  display: grid;
  grid-template-columns: minmax(0, 38%) minmax(0, 1fr) 56px;
  align-items: center;
  column-gap: 8px;
  margin-bottom: 8px;
}
.slider:has(> .slider-row) > label {
  margin-bottom: 0;
  font-size: var(--fs-caption);
  line-height: 1.25;
}
.slider:has(> .slider-row) > .slider-row {
  display: contents;
}
.slider:has(> .slider-row) .slider-num {
  padding: 4px;
}

.slider-num {
  width: 100%;
  padding: 6px;
  border-radius: 6px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent);
  background: color-mix(in srgb, var(--text-primary) 4%, transparent);
  color: var(--text-primary);
  font-size: var(--fs-meta);
  text-align: center;
}

.checkbox-label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--fs-small);
  font-weight: 500;
  color: var(--text-primary);
  cursor: pointer;
  margin-bottom: 10px;
}

.checkbox-label input[type='checkbox'] {
  cursor: pointer;
  width: 16px;
  height: 16px;
  accent-color: var(--accent);
}

.shadow-controls,
.stroke-controls {
  margin-top: 10px;
  padding-left: 12px;
  border-left: 2px solid color-mix(in srgb, var(--accent) 20%, transparent);
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .panel-title { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
