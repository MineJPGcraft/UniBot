<script setup>
import { Icon } from '@iconify/vue'
import { useI18n } from 'vue-i18n'
import { ALL_SERVERS } from '@/components/config/use_custom_commands'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'

const props = defineProps({
  commands: { type: Array, required: true },
  itemKeys: { type: Array, required: true },
  savedCommands: { type: Array, required: true },
  selectedIndex: { type: Number, required: true },
  canAdd: { type: Boolean, default: true },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['select', 'add'])
const { t } = useI18n()

function item_changed(index) {
  return JSON.stringify(props.commands[index]) !== JSON.stringify(props.savedCommands[index])
}

function server_label(command) {
  const server = command.action?.server
  if (server === ALL_SERVERS) return t('custom_commands.all_servers')
  return server || t('custom_commands.missing_server')
}
</script>

<template>
  <aside class="card command-list" :aria-label="t('custom_commands.list_title')">
    <header class="card-header command-list-header">
      <h2 class="card-title">{{ t('custom_commands.list_title') }}</h2>
      <Badge variant="neutral">{{ commands.length }}</Badge>
    </header>
    <nav class="command-nav">
      <button
        v-for="(command, index) in commands"
        :key="itemKeys[index]"
        type="button"
        class="command-item"
        :class="{
          'command-item--active': selectedIndex === index,
          'command-item--disabled': !command.enabled,
        }"
        :aria-current="selectedIndex === index ? 'location' : undefined"
        :disabled="disabled"
        @click="emit('select', index)"
      >
        <span class="command-item-body">
          <span class="command-item-name">
            {{ command.name || t('custom_commands.unnamed') }}
          </span>
          <span class="command-item-meta">
            <Icon
              v-if="command.admin_only"
              icon="lucide:shield-check"
              width="12"
              :aria-label="t('custom_commands.admin_only')"
            />
            <span class="command-item-server">{{ server_label(command) }}</span>
          </span>
        </span>
        <span
          v-if="item_changed(index)"
          class="command-dot"
          :title="t('custom_commands.unsaved')"
          :aria-label="t('custom_commands.unsaved')"
        />
      </button>
    </nav>
    <footer class="command-list-footer">
      <Button variant="secondary" size="sm" :disabled="!canAdd || disabled" @click="emit('add')">
        <Icon icon="lucide:plus" width="15" />
        {{ t('custom_commands.add') }}
      </Button>
    </footer>
  </aside>
</template>

<style scoped>
.command-list {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.command-list-header {
  padding: var(--space-3) var(--space-4);
}

.command-list-header .card-title {
  font-size: var(--text-sm);
}

.command-nav {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  flex: 1;
  min-height: 0;
  max-height: 28rem;
  padding: var(--space-2);
  overflow-y: auto;
  scrollbar-width: thin;
}

.command-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  width: 100%;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius);
  color: var(--text-muted);
  text-align: left;
  transition:
    background-color var(--transition),
    color var(--transition);
}

.command-item:hover:not(:disabled) {
  background: var(--hover);
  color: var(--text);
}

.command-item--active {
  background: var(--accent-soft);
  color: var(--accent);
}

.command-item--disabled .command-item-name {
  text-decoration: line-through;
  opacity: 0.7;
}

.command-item-body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.command-item-name {
  overflow: hidden;
  font-size: var(--text-sm);
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.command-item-meta {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  min-width: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.command-item-server {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.command-dot {
  flex-shrink: 0;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--warning);
}

.command-list-footer {
  padding: var(--space-2) var(--space-3) var(--space-3);
  border-top: 1px solid var(--border);
}

.command-list-footer :deep(.ui-button) {
  width: 100%;
}

@media (max-width: 760px) {
  .command-nav {
    flex-direction: row;
    max-height: none;
    overflow-x: auto;
    overflow-y: hidden;
  }

  .command-item {
    flex: 0 0 auto;
    width: auto;
    min-width: 10rem;
  }
}
</style>
