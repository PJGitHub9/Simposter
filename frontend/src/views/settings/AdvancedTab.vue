<script setup lang="ts">
import SettingsCard from '@/components/settings/SettingsCard.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { launchOnboarding, launchV2Tour } from '@/composables/useOnboardingLauncher'
import OtherPagesSettings from '@/components/settings/OtherPagesSettings.vue'
import { confirmDialog } from '@/composables/useConfirm'

const props = defineProps<{
  unsavedChanges: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
}>()

// The wizard and the tour save settings themselves and this page then reloads
// them, so unsaved edits on this page would be lost without a word.
const confirmLeaveUnsaved = async () =>
  !props.unsavedChanges || await confirmDialog({
    title: 'Discard unsaved changes?',
    message: 'You have unsaved changes on this page. They will be lost.',
    confirmLabel: 'Continue',
    danger: true,
  })
const openWizard = async () => { if (await confirmLeaveUnsaved()) launchOnboarding() }
const openV2Tour = async () => { if (await confirmLeaveUnsaved()) launchV2Tour() }
</script>

<template>
  <div class="tab-content">
      <SettingsCard title="Guides">
        <SettingsRow label="Setup wizard" group help="Step through servers, libraries, keys and starter designs again. Nothing is cleared.">
          <UiButton @click="openWizard">Run setup wizard</UiButton>
        </SettingsRow>
        <SettingsRow label="Simposter v2 tour" group help="What's new in v2: starter designs, Radarr and Sonarr webhooks and tags, and each library's artwork plan.">
          <UiButton @click="openV2Tour">Run the v2 tour</UiButton>
        </SettingsRow>
        <div data-setting="Settings on other pages" data-help="Media Mirror, Overlay check, rating refresh, Live Kometa files, Poster API, poster drift"><OtherPagesSettings /></div>
      </SettingsCard>
  </div>
</template>
