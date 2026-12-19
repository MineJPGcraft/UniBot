<script setup>
import { onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { Icon } from '@iconify/vue'
import GroupServersDetails from '@/components/config/group_servers/GroupServersDetails.vue'
import GroupServersGraph from '@/components/config/group_servers/GroupServersGraph.vue'
import GroupServersOverview from '@/components/config/group_servers/GroupServersOverview.vue'
import { use_group_server_topology } from '@/components/config/group_servers/use_group_server_topology'
import Button from '@/components/ui/Button.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import Spinner from '@/components/ui/Spinner.vue'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()
const {
  topology,
  groups,
  servers,
  links,
  group_index,
  server_index,
  selected_node,
  selected_link,
  overview_open,
  picking,
  draft,
  entries,
  fields_by_node,
  current_fields,
  has_draft,
  loading,
  saving,
  read_only,
  association_options,
  associated_ids,
  defaults,
  has_nodes,
  details_title,
  refresh,
  select_graph_node,
  select_graph_link,
  change_association,
  toggle_association,
  set_rule,
  toggle_picking,
  reset_draft,
  save_node,
  inspect_node,
  open_overview,
  restore_defaults,
} = use_group_server_topology()

onMounted(refresh)
</script>

<template>
  <section class="config-tab-panel group-server-panel">
    <p v-if="topology?.load_failed" role="alert" class="load-warning">
      <Icon icon="lucide:triangle-alert" width="16" />
      {{ t('group_servers.load_failed') }}
    </p>
    <div v-if="!topology" class="card">
      <div v-if="loading" class="loading-block" role="status">
        <Spinner :size="18" />
        {{ t('common.loading') }}
      </div>
      <EmptyState v-else icon="lucide:network" :title="t('group_servers.fetch_failed')">
        <Button variant="secondary" size="sm" @click="refresh">
          {{ t('common.retry') }}
        </Button>
      </EmptyState>
    </div>
    <div v-else-if="!has_nodes" class="card">
      <EmptyState icon="lucide:network" :title="t('group_servers.empty')" />
    </div>
    <GroupServersOverview
      v-else-if="overview_open"
      :entries="entries"
      :groups="group_index"
      :servers="server_index"
      :revision="topology?.revision ?? 0"
      :can-reset="auth.is_admin"
      :read-only="read_only"
      :saving="saving"
      @back="overview_open = false"
      @inspect="inspect_node"
      @reset-all="restore_defaults"
    />
    <div v-if="has_nodes" v-show="!overview_open" class="graph-workspace">
      <GroupServersGraph
        :fields-by-node="fields_by_node"
        :groups="groups"
        :servers="servers"
        :links="links"
        :selected-node="selected_node"
        :picking="picking"
        :associated-ids="associated_ids"
        @select-node="select_graph_node"
        @select-link="select_graph_link"
      >
        <template #actions>
          <Button variant="secondary" size="sm" @click="open_overview">
            <Icon icon="lucide:list-tree" width="16" />
            {{ t('group_servers.overview_button', { count: entries.length }) }}
          </Button>
        </template>
      </GroupServersGraph>
      <GroupServersDetails
        :title="details_title"
        :selected-node="selected_node"
        :selected-link="selected_link"
        :association-options="association_options"
        :associated-ids="associated_ids"
        :defaults="defaults"
        :fields="current_fields"
        :has-draft="has_draft"
        :draft="draft"
        :picking="picking"
        :read-only="read_only"
        :can-save="auth.is_admin"
        :saving="saving"
        @association-change="change_association"
        @association-toggle="toggle_association"
        @picking-toggle="toggle_picking"
        @rule-change="set_rule"
        @reset="reset_draft"
        @save="save_node"
      />
    </div>
  </section>
</template>

<style scoped>
.group-server-panel {
  container: group-server-panel / inline-size;
  gap: var(--space-3);
}
.graph-workspace {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-auto-rows: max-content;
  align-content: start;
  gap: var(--space-4);
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  scrollbar-gutter: stable;
}
.load-warning {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-4);
  overflow-wrap: anywhere;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--warning-soft);
  color: var(--text);
  font-size: var(--text-sm);
}
.load-warning :deep(svg) {
  flex-shrink: 0;
  margin-block-start: 0.125em;
  color: var(--warning);
}
@container group-server-panel (min-width: 48rem) {
  .graph-workspace {
    grid-template-columns: minmax(0, 1fr) minmax(20rem, 24rem);
    grid-template-rows: minmax(24rem, 1fr);
    scrollbar-gutter: auto;
  }
}
</style>
