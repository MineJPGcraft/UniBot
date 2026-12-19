<script setup>
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Icon } from '@iconify/vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import Dialog from '@/components/ui/Dialog.vue'
import EmptyState from '@/components/ui/EmptyState.vue'

/** @typedef {import('@/components/config/group_servers/types').TopologyNode} TopologyNode */
/** @typedef {import('@/components/config/group_servers/types').NodeChanges} NodeChanges */

const props = defineProps({
  entries: { type: /** @type {import('vue').PropType<NodeChanges[]>} */ (Array), required: true },
  groups: {
    type: /** @type {import('vue').PropType<Map<string, TopologyNode>>} */ (Map),
    required: true,
  },
  servers: {
    type: /** @type {import('vue').PropType<Map<string, TopologyNode>>} */ (Map),
    required: true,
  },
  revision: { type: Number, required: true },
  canReset: { type: Boolean, default: false },
  readOnly: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
})
const emit = defineEmits(['back', 'inspect', 'reset-all'])
const { t } = useI18n()
const reset_open = ref(false)
const reset_revision = ref(0)

function field_label(field) {
  if (field === 'server_ids' || field === 'group_ids') return t('group_servers.association')
  return t(`group_servers.fields.${field}`)
}

function display_value(field, value) {
  if (field === 'group_ids' || field === 'server_ids') {
    if (value === undefined) return t('group_servers.inherit_association')
    if (!value.length) return t('group_servers.no_associations_selected')
    const nodes = field === 'group_ids' ? props.groups : props.servers
    return value.map((id) => nodes.get(id)?.name ?? id).join(t('group_servers.node_separator'))
  }
  if (value === undefined) return t('group_servers.inherit_default')
  return t(value ? 'group_servers.enabled' : 'group_servers.disabled')
}

function open_reset() {
  reset_revision.value = props.revision
  reset_open.value = true
}

watch(
  () => props.entries.length,
  (count) => {
    if (!count) reset_open.value = false
  },
)
</script>

<template>
  <section class="card overview" :aria-label="t('group_servers.overview')">
    <header class="card-header overview-header">
      <div class="overview-heading">
        <Button
          variant="ghost"
          size="sm"
          icon-only
          :aria-label="t('group_servers.back_to_graph')"
          :title="t('group_servers.back_to_graph')"
          @click="emit('back')"
        >
          <Icon icon="lucide:arrow-left" width="16" />
        </Button>
        <h2 class="card-title">{{ t('group_servers.overview') }}</h2>
      </div>
      <Button
        v-if="canReset"
        variant="danger"
        size="sm"
        :disabled="readOnly || !entries.length"
        @click="open_reset"
      >
        <Icon icon="lucide:rotate-ccw" width="16" />
        {{ t('group_servers.reset_all') }}
      </Button>
    </header>
    <EmptyState
      v-if="!entries.length"
      icon="lucide:list-checks"
      :title="t('group_servers.overview_empty')"
    />
    <ul v-else class="card-body overview-list">
      <li v-for="{ key, node, kind, fields } in entries" :key="key">
        <div class="node-heading">
          <Button
            variant="ghost"
            size="sm"
            :disabled="saving"
            @click="emit('inspect', kind, node.id)"
          >
            <Icon
              :icon="kind === 'group' ? 'lucide:messages-square' : 'lucide:server'"
              width="16"
            />
            <span class="node-name" :title="node.name">{{ node.name }}</span>
          </Button>
          <span class="form-hint">{{ node.id }}</span>
        </div>
        <dl>
          <div
            v-for="{ field, before, after, changed } in fields"
            :key="field"
            class="overview-field"
          >
            <dt>{{ field_label(field) }}</dt>
            <dd>
              <span class="previous-value">{{ display_value(field, before) }}</span>
              <Icon icon="lucide:arrow-right" width="14" aria-hidden="true" />
              <span>{{ display_value(field, after) }}</span>
              <Badge :variant="changed ? 'warning' : 'accent'">
                {{ t(changed ? 'group_servers.unsaved_change' : 'group_servers.saved_override') }}
              </Badge>
            </dd>
          </div>
        </dl>
      </li>
    </ul>
    <Dialog
      v-model="reset_open"
      :title="t('group_servers.reset_all')"
      :description="t('group_servers.reset_all_confirmation')"
      :confirm-text="t('group_servers.reset_all')"
      confirm-variant="danger"
      :loading="saving"
      @confirm="emit('reset-all', reset_revision)"
    />
  </section>
</template>

<style scoped>
.overview {
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.overview-header,
.overview-heading,
.node-heading,
.overview-field dd {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.overview-heading {
  flex-wrap: nowrap;
}
.overview-list {
  overflow-y: auto;
  scrollbar-width: thin;
  list-style: none;
}
.overview-list li {
  padding: var(--space-3);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface-sunken);
}
.overview-list li + li {
  margin-top: var(--space-4);
}
.node-heading {
  margin-bottom: var(--space-2);
  overflow-wrap: anywhere;
}
.node-heading :deep(button) {
  max-width: 100%;
}
.node-heading :deep(svg) {
  flex-shrink: 0;
}
.node-name {
  overflow: hidden;
  text-overflow: ellipsis;
}
.overview-field {
  display: grid;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}
.overview-field + .overview-field {
  border-top: 1px solid var(--border);
}
.overview-field dt {
  color: var(--text-secondary);
}
.previous-value,
.overview-field :deep(svg) {
  color: var(--text-muted);
}
@container (min-width: 36rem) {
  .overview-field {
    grid-template-columns: minmax(0, 12rem) minmax(0, 1fr);
  }
}
</style>
