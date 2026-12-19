<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Icon } from '@iconify/vue'
import GroupServersLinkDetails from '@/components/config/group_servers/GroupServersLinkDetails.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import Checkbox from '@/components/ui/Checkbox.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import Select from '@/components/ui/Select.vue'

/** @typedef {import('@/components/config/group_servers/types').TopologyNode} TopologyNode */
/** @typedef {import('@/components/config/group_servers/types').SettingChange} SettingChange */

const props = defineProps({
  title: { type: String, required: true },
  selectedNode: { type: Object, default: null },
  selectedLink: { type: Object, default: null },
  associationOptions: {
    type: /** @type {import('vue').PropType<TopologyNode[]>} */ (Array),
    required: true,
  },
  associatedIds: {
    type: /** @type {import('vue').PropType<string[]>} */ (Array),
    default: undefined,
  },
  defaults: { type: Object, required: true },
  fields: { type: /** @type {import('vue').PropType<SettingChange[]>} */ (Array), required: true },
  hasDraft: { type: Boolean, default: false },
  draft: { type: Object, required: true },
  picking: { type: Boolean, default: false },
  readOnly: { type: Boolean, default: false },
  canSave: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
})
const emit = defineEmits([
  'association-change',
  'association-toggle',
  'picking-toggle',
  'rule-change',
  'reset',
  'save',
])
const { t } = useI18n()
const field_status = computed(
  () => new Map(props.fields.map(({ field, changed }) => [field, changed])),
)
const association_field = computed(() =>
  props.selectedNode?.kind === 'group' ? 'server_ids' : 'group_ids',
)
const can_restore = computed(() => Object.values(props.draft).some((value) => value !== undefined))
const association_mode = computed(() =>
  props.associatedIds === undefined ? 'inherit' : 'selected',
)
const association_modes = computed(() => [
  { value: 'inherit', label: t('group_servers.inherit_association') },
  { value: 'selected', label: t('group_servers.selected_association') },
])
const rule_options = computed(() => {
  const enabled = t('group_servers.enabled')
  const disabled = t('group_servers.disabled')
  return Object.entries(props.defaults).map(([field, value]) => ({
    field,
    options: [
      {
        value: 'inherit',
        label: t('group_servers.inherit', { value: value ? enabled : disabled }),
      },
      { value: 'true', label: enabled },
      { value: 'false', label: disabled },
    ],
  }))
})
function node_status(kind, node) {
  if (kind === 'server') {
    return t(node.online ? 'group_servers.online' : 'group_servers.offline')
  }
  const roles = []
  if (node.messages) roles.push(t('group_servers.message_group'))
  if (node.commands) roles.push(t('group_servers.command_group'))
  return roles.join(' · ') || t('group_servers.unauthorized')
}
</script>

<template>
  <aside class="card details-panel" :aria-label="t('group_servers.details')">
    <header class="card-header details-header">
      <div>
        <h2 class="card-title">{{ title || t('group_servers.details') }}</h2>
        <p v-if="selectedNode && selectedNode.node.id !== title" class="form-hint">
          {{ selectedNode.node.id }}
        </p>
      </div>
      <Badge
        v-if="selectedNode"
        :variant="
          selectedNode.kind === 'server' && selectedNode.node.online ? 'success' : 'neutral'
        "
      >
        {{ node_status(selectedNode.kind, selectedNode.node) }}
      </Badge>
    </header>
    <div class="card-body details-body">
      <div v-if="selectedNode">
        <fieldset class="settings-section" :disabled="readOnly">
          <legend class="form-label">
            {{ t('group_servers.association') }}
            <Badge
              v-if="field_status.has(association_field)"
              :variant="field_status.get(association_field) ? 'warning' : 'accent'"
            >
              {{
                t(
                  field_status.get(association_field)
                    ? 'group_servers.unsaved_change'
                    : 'group_servers.saved_override',
                )
              }}
            </Badge>
          </legend>
          <div class="association-actions">
            <Select
              :aria-label="t('group_servers.association')"
              :model-value="association_mode"
              :options="association_modes"
              :disabled="readOnly"
              @update:model-value="emit('association-change', $event)"
            />
            <Button
              v-if="canSave && associationOptions.length"
              variant="secondary"
              size="sm"
              :aria-pressed="picking"
              :disabled="readOnly"
              @click="emit('picking-toggle')"
            >
              <Icon :icon="picking ? 'lucide:check' : 'lucide:mouse-pointer-2'" width="14" />
              {{ t(picking ? 'group_servers.finish_picking' : 'group_servers.pick_on_graph') }}
            </Button>
          </div>
          <div v-if="association_mode === 'selected'" class="association-options">
            <label v-for="node in associationOptions" :key="node.id" class="association-option">
              <Checkbox
                :model-value="associatedIds.includes(node.id)"
                :disabled="readOnly"
                @update:model-value="emit('association-toggle', node.id, $event)"
              />
              <span>
                {{ node.name }}
                <small class="form-hint">
                  {{ node_status(selectedNode.kind === 'group' ? 'server' : 'group', node) }}
                </small>
              </span>
            </label>
            <p v-if="!associationOptions.length" class="form-hint">
              {{ t('group_servers.no_association_options') }}
            </p>
          </div>
        </fieldset>
        <hr class="section-divider" />
        <fieldset class="settings-section" :disabled="readOnly">
          <legend class="form-label">{{ t('group_servers.routing') }}</legend>
          <div v-for="{ field, options } in rule_options" :key="field" class="route-setting">
            <span class="form-label rule-label">
              {{ t(`group_servers.fields.${field}`) }}
              <Badge
                v-if="field_status.has(field)"
                :variant="field_status.get(field) ? 'warning' : 'accent'"
              >
                {{
                  t(
                    field_status.get(field)
                      ? 'group_servers.unsaved_change'
                      : 'group_servers.saved_override',
                  )
                }}
              </Badge>
            </span>
            <div class="rule-control">
              <Select
                :aria-label="t(`group_servers.fields.${field}`)"
                :model-value="String(draft[field] ?? 'inherit')"
                :options="options"
                :disabled="readOnly"
                @update:model-value="emit('rule-change', field, $event)"
              />
            </div>
          </div>
        </fieldset>
      </div>
      <GroupServersLinkDetails v-else-if="selectedLink" :routes="selectedLink.routes" />
      <EmptyState v-else icon="lucide:mouse-pointer-2" :title="t('group_servers.details_empty')" />
    </div>
    <footer v-if="selectedNode && canSave" class="details-actions">
      <Button variant="ghost" :disabled="readOnly || !can_restore" @click="emit('reset')">
        {{ t('group_servers.reset') }}
      </Button>
      <Button
        variant="primary"
        :disabled="readOnly || !hasDraft"
        :loading="saving"
        @click="emit('save')"
      >
        <Icon icon="lucide:save" width="15" />
        {{ t('config_view.save_changes') }}
      </Button>
    </footer>
  </aside>
</template>

<style scoped>
.details-panel {
  display: flex;
  flex-direction: column;
  container: group-server-details / inline-size;
  min-width: 0;
  min-height: 0;
}
.details-header {
  flex-wrap: wrap;
  overflow-wrap: anywhere;
}
.details-body {
  flex: 1;
  overflow-y: auto;
  scrollbar-gutter: stable;
  scrollbar-width: thin;
}
.settings-section {
  min-width: 0;
  padding: 0;
  border: 0;
}
.section-divider {
  margin: var(--space-4) 0;
  border: 0;
  border-top: 1px solid var(--border);
}
.settings-section legend {
  margin-bottom: var(--space-3);
  padding: 0;
  font-weight: 600;
}
.association-actions,
.details-actions,
.rule-label {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.association-actions {
  flex-direction: column;
  align-items: stretch;
}
.association-actions > *,
.association-actions :deep(.ui-select-trigger) {
  width: 100%;
}
.association-options {
  max-height: 12rem;
  margin-top: var(--space-2);
  overflow-y: auto;
  scrollbar-width: thin;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface-sunken);
}
.association-option {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  color: var(--text-secondary);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}
.settings-section:enabled .association-option {
  cursor: pointer;
}
.settings-section:enabled .association-option:hover,
.association-option:focus-within {
  background: var(--hover);
}
.association-option small {
  display: block;
}
.association-options > .form-hint {
  padding: var(--space-2) var(--space-3);
}
.route-setting {
  display: grid;
  align-items: center;
  gap: var(--space-2);
  padding-block: var(--space-2);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}
.details-body :deep(.ui-select-trigger) {
  min-width: 0;
}
.rule-control :deep(.ui-select-trigger) {
  width: 100%;
}
.details-actions {
  justify-content: flex-end;
  padding: var(--space-3) var(--space-5);
  border-top: 1px solid var(--border);
}
@container group-server-details (min-width: 21rem) {
  .route-setting {
    grid-template-columns: minmax(0, 1fr) minmax(10.75rem, 48%);
  }
}
@container group-server-details (max-width: 20rem) {
  .details-header,
  .details-body,
  .details-actions {
    padding-inline: var(--space-3);
  }
}
</style>
