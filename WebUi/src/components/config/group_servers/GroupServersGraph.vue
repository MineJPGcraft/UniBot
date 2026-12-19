<script setup>
import { computed, ref, useId } from 'vue'
import { Icon } from '@iconify/vue'
import { useI18n } from 'vue-i18n'
import { use } from 'echarts/core'
import { GraphChart } from 'echarts/charts'
import { CanvasRenderer } from 'echarts/renderers'
import VChart from 'vue-echarts'
import EmptyState from '@/components/ui/EmptyState.vue'
import Switch from '@/components/ui/Switch.vue'
import { useThemeStore } from '@/stores/theme'

use([GraphChart, CanvasRenderer])

/** @typedef {import('@/components/config/group_servers/types').TopologyNode} TopologyNode */
/** @typedef {import('@/components/config/group_servers/types').TopologyLink} TopologyLink */

const props = defineProps({
  fieldsByNode: { type: Map, required: true },
  groups: { type: /** @type {import('vue').PropType<TopologyNode[]>} */ (Array), required: true },
  servers: { type: /** @type {import('vue').PropType<TopologyNode[]>} */ (Array), required: true },
  links: { type: /** @type {import('vue').PropType<TopologyLink[]>} */ (Array), required: true },
  selectedNode: { type: Object, default: null },
  picking: { type: Boolean, default: false },
  associatedIds: {
    type: /** @type {import('vue').PropType<string[]>} */ (Array),
    default: () => [],
  },
})
const emit = defineEmits(['select-node', 'select-link'])
const { t } = useI18n()
const theme = useThemeStore()
const filter_id = useId()
const only_linked_groups = ref(false)
const visible_groups = computed(() => {
  if (!only_linked_groups.value) return props.groups
  const linked_group_ids = new Set(props.links.map((link) => link.group_id))
  return props.groups.filter((group) => linked_group_ids.has(group.id))
})
const associated_ids = computed(() => new Set(props.associatedIds))

/** @type {NonNullable<InstanceType<typeof VChart>['$props']['onClick']>} */
function select_graph_element({ dataType: data_type, data }) {
  if (!data || typeof data !== 'object') return
  if (data_type === 'node' && 'kind' in data && 'node_id' in data) {
    const { kind, node_id } = data
    if ((kind === 'group' || kind === 'server') && typeof node_id === 'string') {
      emit('select-node', kind, node_id)
    }
  }
  if (data_type === 'edge' && 'connection' in data && data.connection) {
    emit('select-link', data.connection)
  }
}

const chart_palette = computed(() =>
  theme.is_dark
    ? {
        surface: '#1a1b20',
        text: '#e7e7ea',
        group: '#3b82f6',
        server: '#22c55e',
        offline: '#9b9ba4',
        connection: '#9b9ba4',
      }
    : {
        surface: '#fafbfc',
        text: '#18181b',
        group: '#2563eb',
        server: '#16a34a',
        offline: '#71717a',
        connection: '#71717a',
      },
)

function node_selection_style(kind, node_id, palette) {
  const source = props.selectedNode
  if (!source) return {}
  if (kind === source.kind && node_id === source.node.id) {
    return { borderColor: palette.text, borderWidth: 1.5 }
  }
  if (!props.picking) return {}
  if (kind === source.kind) return { opacity: 0.35 }
  if (associated_ids.value.has(node_id)) {
    return { borderColor: palette.text, borderWidth: 1 }
  }
  return {}
}

function chart_nodes(nodes, kind, palette) {
  return nodes.map((node) => ({
    id: kind + ':' + node.id,
    node_id: node.id,
    kind,
    name: node.name,
    label: { formatter: props.fieldsByNode.has(kind + ':' + node.id) ? '{b} *' : '{b}' },
    itemStyle: {
      ...node_selection_style(kind, node.id, palette),
      color: kind === 'group' ? palette.group : node.online ? palette.server : palette.offline,
    },
  }))
}

const chart_option = computed(() => {
  const palette = chart_palette.value
  return {
    animation: false,
    series: [
      {
        type: 'graph',
        layout: 'force',
        symbol: 'circle',
        symbolSize: 22,
        roam: true,
        draggable: true,
        scaleLimit: { min: 0.35, max: 2.5 },
        force: {
          repulsion: 640,
          edgeLength: 140,
          gravity: 0.08,
          friction: 0.5,
          layoutAnimation: true,
        },
        data: [
          ...chart_nodes(visible_groups.value, 'group', palette),
          ...chart_nodes(props.servers, 'server', palette),
        ],
        links: props.links.map((link) => ({
          source: 'group:' + link.group_id,
          target: 'server:' + link.server_id,
          connection: link,
          lineStyle: {
            type: Object.values(link.routes).includes('allowed') ? 'solid' : 'dashed',
          },
        })),
        label: {
          show: true,
          position: 'bottom',
          distance: 7,
          color: palette.text,
          textBorderColor: palette.surface,
          textBorderWidth: 1,
          width: 110,
          overflow: 'truncate',
        },
        lineStyle: { color: palette.connection, opacity: 0.65, width: 1 },
        emphasis: { focus: 'adjacency', scale: false, lineStyle: { width: 1.75, opacity: 1 } },
      },
    ],
  }
})
</script>

<template>
  <section class="card graph">
    <header class="card-header graph-header">
      <div class="graph-heading">
        <h2 class="card-title">{{ t('group_servers.graph') }}</h2>
        <ul v-if="visible_groups.length || servers.length" class="graph-legend">
          <li>
            <i class="legend-group" aria-hidden="true" />
            {{ t('group_servers.groups') }}
          </li>
          <li>
            <i class="legend-server" aria-hidden="true" />
            {{ t('group_servers.servers') }}
          </li>
          <li v-if="servers.some((server) => !server.online)">
            <i class="legend-offline" aria-hidden="true" />
            {{ t('group_servers.offline') }}
          </li>
          <li v-if="fieldsByNode.size">* {{ t('group_servers.modified_node') }}</li>
        </ul>
      </div>
      <div class="graph-actions">
        <label class="graph-filter" :for="filter_id">
          <Switch :id="filter_id" v-model="only_linked_groups" />
          <span>{{ t('group_servers.only_linked_groups') }}</span>
        </label>
        <slot name="actions" />
      </div>
    </header>
    <p v-if="picking" class="graph-picking" role="status">
      <Icon icon="lucide:mouse-pointer-2" width="16" />
      {{
        t(
          selectedNode.kind === 'group'
            ? 'group_servers.pick_servers'
            : 'group_servers.pick_groups',
        )
      }}
    </p>
    <div v-if="visible_groups.length || servers.length" class="graph-viewport">
      <VChart
        class="graph-canvas"
        :option="chart_option"
        autoresize
        @click="select_graph_element"
      />
    </div>
    <EmptyState v-else icon="lucide:network" :title="t('group_servers.no_linked_groups')" />
  </section>
</template>

<style scoped>
.graph {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}
.graph-header {
  flex-wrap: wrap;
}
.graph-heading,
.graph-actions,
.graph-filter {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.graph-heading {
  flex-wrap: wrap;
  gap: var(--space-1) var(--space-4);
  min-width: 0;
}
.graph-actions {
  flex-wrap: wrap;
  gap: var(--space-4);
}
.graph-filter {
  color: var(--text-secondary);
  cursor: pointer;
  font-size: var(--text-sm);
}
.graph-legend,
.graph-legend li,
.graph-picking {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}
.graph-legend {
  gap: var(--space-1) var(--space-4);
  color: var(--text-muted);
  font-size: var(--text-xs);
  list-style: none;
}
.graph-legend i {
  flex-shrink: 0;
  width: var(--space-2);
  height: var(--space-2);
  border-radius: 50%;
  background: currentColor;
}
.legend-group {
  color: var(--accent);
}
.legend-server {
  color: var(--success);
}
.legend-offline {
  color: var(--text-muted);
}
.graph-picking {
  flex-wrap: nowrap;
  margin: var(--space-3) var(--space-5) 0;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius);
  background: var(--accent-soft);
  color: var(--text-secondary);
  font-size: var(--text-sm);
}
.graph-picking :deep(svg) {
  flex-shrink: 0;
  color: var(--accent);
}
.graph-viewport {
  position: relative;
  flex: 1 1 auto;
  min-height: 15rem;
  margin: var(--space-4) var(--space-5);
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background-color: var(--surface-sunken);
  /* 画布背景网格：随主题适配的 24px 细线网格 */
  background-image:
    linear-gradient(
      to right,
      color-mix(in srgb, var(--border) 70%, transparent) 1px,
      transparent 1px
    ),
    linear-gradient(
      to bottom,
      color-mix(in srgb, var(--border) 70%, transparent) 1px,
      transparent 1px
    );
  background-size: 24px 24px;
}
.graph-canvas {
  position: absolute;
  inset: 0;
}
@container group-server-panel (max-width: 26rem) {
  .graph-header {
    padding-inline: var(--space-3);
  }
  .graph-viewport,
  .graph-picking {
    margin-inline: var(--space-3);
  }
}
</style>
