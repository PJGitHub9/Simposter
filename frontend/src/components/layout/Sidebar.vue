<script setup lang="ts">
// The main menu: one short list. Libraries are switched on the library pages.
import { computed, onBeforeUnmount, ref } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

export type MenuItem = { key: string; label: string; icon: string; to: RouteLocationRaw; active: boolean; bottom?: boolean }

const props = withDefaults(defineProps<{ items: MenuItem[]; mobileOpen?: boolean; collapsed?: boolean }>(), { mobileOpen: false, collapsed: false })
const emit = defineEmits<{ (e: 'navigate'): void; (e: 'toggleCollapse'): void }>()

const ICONS: Record<string, string> = {
  home: 'M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z',
  movie: 'M3 5h18v14H3zM7 5v14M17 5v14M3 9.5h4M3 14.5h4M17 9.5h4M17 14.5h4',
  tv: 'M3 7h18v12H3zM8 3l4 4 4-4',
  designs: 'M5 3h14v18H5zM5 16h14M9 19h6M8.5 12.5l2.5-3 2 2 2.500-3.500',
  overlays: 'M12 3l9 5-9 5-9-5zM3 13l9 5 9-5',
  history: 'M3 12a9 9 0 1 0 3-6.700L3 8M3 3v5h5M12 7v5l3.500 2',
  system: 'M3 4h18v12H3zM8 20h8M12 16v4',
  logs: 'M5 3h10l4 4v14H5zM9 11h6M9 15h6M9 7h3',
  settings: 'M4 7h10M18 7h2M4 17h4M12 17h8M14 5v4M8 15v4',
  help: 'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9zM9.500 9.500a2.500 2.500 0 1 1 3.500 2.300c-.6.3-1 .9-1 1.600V14M12 17.500v.5',
  api: 'M9 3v5M15 3v5M6 8h12v4a6 6 0 0 1-12 0zM12 18v3',
}

// Phones and narrow windows (the slide-in menu): always the full menu with
// labels, even when the desktop menu is collapsed to icons (v1.9.97).
const narrowQuery = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(max-width: 900px)') : null
const narrow = ref(!!narrowQuery?.matches)
const onNarrow = (e: MediaQueryListEvent) => { narrow.value = e.matches }
narrowQuery?.addEventListener?.('change', onNarrow)
onBeforeUnmount(() => narrowQuery?.removeEventListener?.('change', onNarrow))
// What you use every day on top; the app's own pages at the bottom.
const parts = computed(() => [props.items.filter(i => !i.bottom), props.items.filter(i => i.bottom)].filter(p => p.length))
const iconOnly = computed(() => props.collapsed && !narrow.value)
</script>

<template>
  <aside :class="['sidebar', 'glass', { 'mobile-open': mobileOpen, 'collapsed': iconOnly }]">
    <div class="sidebar__header">
      <div v-if="!iconOnly" class="sidebar__brand">
        <svg class="sidebar__logo-icon" width="28" height="28" viewBox="0 0 256 256" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <g transform="translate(128,140)">
            <g transform="rotate(-16)">
              <rect x="-95" y="-85" width="100" height="150" rx="10" fill="#334155"/>
            </g>
            <g transform="rotate(16)">
              <rect x="-5" y="-85" width="100" height="150" rx="10" fill="#334155"/>
            </g>
            <g transform="rotate(-8)">
              <rect x="-80" y="-90" width="100" height="150" rx="10" fill="#64748B"/>
            </g>
            <g transform="rotate(8)">
              <rect x="-20" y="-90" width="100" height="150" rx="10" fill="#64748B"/>
            </g>
            <rect x="-52" y="-98" width="104" height="150" rx="10" fill="#3B82F6"/>
            <g clip-path="url(#sidebarLogoClip)">
              <rect x="-42" y="-88" width="84" height="76" fill="#60A5FA"/>
              <circle cx="18" cy="-64" r="14" fill="#EFF6FF" opacity="0.9"/>
              <path d="M-42 -12 L-20 -44 L-4 -26 L14 -56 L42 -12 Z" fill="#1D4ED8"/>
            </g>
            <clipPath id="sidebarLogoClip">
              <rect x="-42" y="-88" width="84" height="76" rx="3"/>
            </clipPath>
            <rect x="-42" y="-4" width="60" height="7" rx="3.5" fill="#F8FAFC"/>
            <rect x="-42" y="10" width="78" height="5" rx="2.5" fill="#F8FAFC" opacity="0.6"/>
            <rect x="-42" y="22" width="48" height="4" rx="2" fill="#F8FAFC" opacity="0.4"/>
            <!-- Sparkle sits outside the colored cards, directly on the surrounding nav
                 background -- unlike the text bars/circle above (which are always on the
                 blue card, so a fixed near-white is safe), this needs to track the theme's
                 own text color or it goes invisible against a light theme's light background. -->
            <g fill="var(--text-primary, #F8FAFC)">
              <path d="M96 -95 L102 -80 L117 -74 L102 -68 L96 -53 L90 -68 L75 -74 L90 -80 Z"/>
            </g>
          </g>
        </svg>
        <span class="sidebar__title">Sim<span class="sidebar__title-accent">poster</span></span>
      </div>
    </div>

    <nav aria-label="Main">
      <div v-for="(part, n) in parts" :key="n" class="nav-part">
      <router-link
        v-for="item in part"
        :key="item.key"
        :to="item.to"
        :class="['nav-btn', { 'icon-btn': iconOnly, active: item.active }]"
        :aria-current="item.active ? 'page' : undefined"
        :aria-label="iconOnly ? item.label : undefined"
        :title="iconOnly ? item.label : undefined"
        @click="emit('navigate')"
      >
        <svg class="nav-svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="ICONS[item.icon]" /></svg>
        <span v-if="!iconOnly">{{ item.label }}</span>
      </router-link>
      </div>
    </nav>
    <div class="nav-bottom">
      <button class="collapse-btn" :aria-label="iconOnly ? 'Expand menu' : 'Collapse menu'" :title="iconOnly ? 'Expand menu' : 'Collapse menu'" @click="emit('toggleCollapse')">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <polyline v-if="iconOnly" points="9 18 15 12 9 6" />
          <polyline v-else points="15 18 9 12 15 6" />
        </svg>
      </button>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 100%;
  padding: 20px 12px 12px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  background: var(--surface-strong);
  border-right: 1px solid var(--border);
  height: 100%;
  overflow: hidden;
  transition: padding 0.2s ease;
}

.sidebar.collapsed {
  padding: 20px 6px 12px;
  align-items: center;
}

.sidebar__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
  min-height: 32px;
}

.sidebar.collapsed .sidebar__header {
  justify-content: center;
}

.sidebar__brand {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  overflow: hidden;
}

.sidebar__logo-icon {
  flex-shrink: 0;
  border-radius: 6px;
}

.sidebar__title {
  font-weight: 700;
  font-size: var(--fs-lead);
  letter-spacing: 0.2px;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sidebar__title-accent {
  color: var(--accent);
}

nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  flex: 1;
  min-height: 0;
}

.nav-item {
  display: flex;
  flex-direction: column;
}

.nav-btn {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 6px;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: var(--fs-body);
  font-weight: 500;
  transition: background-color 0.12s, color 0.12s;
  width: 100%;
  text-align: left;
  white-space: nowrap;
  text-decoration: none;
}

.nav-btn.icon-btn {
  justify-content: center;
  padding: 10px;
  width: 40px;
  height: 40px;
}

.nav-icon {
  font-size: var(--fs-title);
  line-height: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}

.nav-svg { flex-shrink: 0; opacity: 0.8; }


.nav-btn.active {
  background: rgba(255, 255, 255, 0.05);
  color: var(--text-primary);
  font-weight: 600;
}

.nav-btn.active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 8px;
  bottom: 8px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--accent);
}



.nav-btn.active .nav-svg { color: var(--accent); opacity: 1; }

.nav-btn:hover:not(.active) {
  color: var(--text-primary);
}

.nav-btn:focus-visible, .collapse-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

/* Collapse toggle button */
.collapse-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border-radius: 7px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  background: transparent;
  color: rgba(255, 255, 255, 0.35);
  cursor: pointer;
  transition: color 0.2s, background 0.2s, border-color 0.2s;
}

.collapse-btn:hover {
  color: var(--accent);
  background: rgba(61, 214, 183, 0.08);
  border-color: rgba(61, 214, 183, 0.2);
}

/* Mobile responsive styles */
@media (max-width: 900px) {
  .sidebar {
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    width: 280px;
    max-width: 85vw;
    z-index: 100;
    transform: translateX(-100%);
    transition: transform 0.3s ease;
    padding-top: 16px;
    box-shadow: 4px 0 24px rgba(0, 0, 0, 0.4);
    overflow-y: auto;
  }

  .sidebar.mobile-open {
    transform: translateX(0);
  }

  /* Hide collapse toggle on mobile — sidebar is already overlay */
  .collapse-btn {
    display: none;
  }

  .sidebar__header {
    padding: 0 16px 16px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 8px;
  }

  .sidebar__title {
    font-size: var(--fs-heading);
  }

  nav {
    padding: 0 8px;
  }

  .nav-btn {
    padding: 14px 16px;
    font-size: var(--fs-body);
  }

    }

@media (max-width: 600px) {
  .sidebar {
    width: 260px;
    padding: 12px 8px;
  }

  .sidebar__title {
    font-size: var(--fs-title);
    padding: 0 12px 12px;
  }

  .nav-btn {
    padding: 12px 14px;
    font-size: var(--fs-body);
    border-radius: 8px;
  }

  }

/* The top bar already shows the name; on desktop the sidebar has no header. */
@media (min-width: 901px) {
  .sidebar__header { display: none; }
  /* Stays in view while the page scrolls, so Settings/Logs are always at hand. */
  .sidebar { position: sticky; top: 0; height: calc(100vh - 63px); align-self: start; }
}

nav { overflow-y: auto; }
.nav-part { display: flex; flex-direction: column; gap: 4px; }
.nav-part + .nav-part { margin-top: auto; padding-top: 10px; border-top: 1px solid var(--border); }

.nav-bottom {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
}

.nav-bottom .collapse-btn { margin-top: 6px; align-self: flex-start; }
.sidebar.collapsed .nav-bottom .collapse-btn { align-self: center; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .sidebar__title-accent { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .nav-btn.active .nav-svg { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .collapse-btn { color: var(--text-secondary); }
:root[data-theme='light'] .collapse-btn:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
