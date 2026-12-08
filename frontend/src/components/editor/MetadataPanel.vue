<template>
  <div class="panel glass">
    <p class="panel__title">Metadata</p>
    <div class="rows">
      <div class="row">
        <span class="label">Studio</span>
        <span class="value">Warner Bros</span>
      </div>
      <div class="row">
        <span class="label">Language</span>
        <span class="value">EN</span>
      </div>
      <div class="row">
        <span class="label">Status</span>
        <span class="pill success">Ready</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.panel {
  padding: 12px;
}

.panel__title {
  font-weight: 600;
  margin-bottom: 8px;
}

.rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.row {
  display: flex;
  justify-content: space-between;
  padding: 10px;
  border-radius: 10px;
  background: color-mix(in srgb, var(--text-primary) 3%, transparent);
  border: 1px solid var(--border);
}

.label {
  color: var(--muted);
  font-size: var(--fs-small);
}

.value {
  font-weight: 600;
}

.pill {
  padding: 6px 10px;
  border-radius: 999px;
  font-size: var(--fs-meta);
}

.success {
  background: color-mix(in srgb, var(--accent) 15%, transparent);
  color: #b4ffe5;
}
</style>
