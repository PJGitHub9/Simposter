<script setup lang="ts">
import { useNotification } from '../composables/useNotification'

const { notifications, remove } = useNotification()

// With UI animations on (v1.9.122), a toast that goes slides out and the
// others close up. Pin its size and place first, so it can leave the flow
// (the leave class makes it absolute) without jumping.
function pinBeforeLeave(el: Element) {
  const e = el as HTMLElement
  e.style.width = `${e.offsetWidth}px`
  e.style.top = `${e.offsetTop}px`
}
</script>

<template>
  <TransitionGroup tag="div" name="toast" class="notification-container" @before-leave="pinBeforeLeave">
    <div
      v-for="notification in notifications"
      :key="notification.id"
      :class="['notification', notification.type]"
      @click="remove(notification.id)"
    >
      <div class="notification-icon">
        <svg v-if="notification.type === 'success'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
          <polyline class="sp-tick" points="22 4 12 14.01 9 11.01" />
        </svg>
        <svg v-else-if="notification.type === 'error'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <circle cx="12" cy="12" r="10" />
          <line class="sp-x" x1="15" y1="9" x2="9" y2="15" />
          <line class="sp-x" x1="9" y1="9" x2="15" y2="15" />
        </svg>
        <svg v-else width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <circle cx="12" cy="12" r="10" />
          <line x1="12" y1="16" x2="12" y2="12" />
          <line x1="12" y1="8" x2="12.01" y2="8" />
        </svg>
      </div>
      <p class="notification-message">{{ notification.message }}</p>
      <span v-if="notification.duration > 0" class="toast-timer" aria-hidden="true"
            :style="{ animationDuration: `${notification.duration}ms` }"></span>
    </div>
  </TransitionGroup>
</template>

<style scoped>
.notification-container {
  position: fixed;
  top: 80px;
  right: 20px;
  z-index: 9999;
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-width: 400px;
}

.notification {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  border-radius: 10px;
  background: rgba(17, 20, 30, 0.95);
  border: 1px solid var(--border);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
  backdrop-filter: blur(12px);
  cursor: pointer;
  animation: slideIn 0.3s ease;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.notification:hover {
  transform: translateX(-4px);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.5);
}

@keyframes slideIn {
  from {
    transform: translateX(400px);
    opacity: 0;
  }
  to {
    transform: translateX(0);
    opacity: 1;
  }
}

.notification-icon {
  flex-shrink: 0;
}

.notification.success {
  border-color: rgba(61, 214, 183, 0.4);
}

.notification.success .notification-icon {
  color: #3dd6b7;
}

.notification.error {
  border-color: rgba(255, 107, 107, 0.4);
}

.notification.error .notification-icon {
  color: #ff6b6b;
}

.notification.info {
  border-color: rgba(91, 141, 238, 0.4);
}

.notification.info .notification-icon {
  color: #5b8dee;
}

.notification-message {
  font-size: var(--fs-body);
  color: #eef2ff;
  font-weight: 500;
}

/* Time-left bar: only with UI animations on (v1.9.122). */
.toast-timer { display: none; }
/* The slide-in animation mustn't hold a toast on screen after it's dismissed. */
.toast-leave-active { animation: none; }

@media (prefers-reduced-motion: no-preference) {
  :root[data-motion='on'] .notification { position: relative; overflow: hidden; }
  :root[data-motion='on'] .toast-timer {
    display: block;
    position: absolute;
    left: 0; right: 0; bottom: 0;
    height: 2px;
    background: currentColor;
    color: var(--accent);
    opacity: 0.55;
    transform-origin: left center;
    animation: toast-timer linear forwards;
  }
  :root[data-motion='on'] .notification.error .toast-timer { color: #ff6b6b; }
  :root[data-motion='on'] .notification.info .toast-timer { color: #5b8dee; }

  /* A toast that goes slides out; the others close up behind it. */
  :root[data-motion='on'] .notification-container > .toast-leave-active { animation: none; }
  :root[data-motion='on'] .toast-leave-active { position: absolute; right: 0; transition: opacity 0.2s ease, transform 0.2s ease; }
  :root[data-motion='on'] .toast-leave-to { opacity: 0; transform: translateX(32px); }
  :root[data-motion='on'] .toast-move { transition: transform 0.24s cubic-bezier(0.2, 0.8, 0.2, 1); }
}
@keyframes toast-timer { from { transform: scaleX(1); } to { transform: scaleX(0); } }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .notification { background: var(--surface-soft); }
:root[data-theme='light'] .notification.success .notification-icon { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .notification.error .notification-icon { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .notification.info .notification-icon { color: color-mix(in srgb, #5b8dee 55%, black); }
:root[data-theme='light'] .notification-message { color: var(--text-primary); }
</style>
