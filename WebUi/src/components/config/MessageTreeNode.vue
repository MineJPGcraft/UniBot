<script setup>
/**
 * 消息**命名空间树**的单个节点（递归组件）。
 *
 * - 顶层命名空间复用全局 `.card`，与其它配置面板卡片一致；
 * - 子命名空间以缩进 + chevron 呈现，搜索时（`query` 非空）自动展开；
 * - 展开后先渲染本层叶子消息（MessageTreeRow），再递归渲染子命名空间。
 */
import { computed } from 'vue'
import { Icon } from '@iconify/vue'
import MessageTreeRow from '@/components/config/MessageTreeRow.vue'

const props = defineProps({
  /** 命名空间节点：{ name, path, label, count, modified_count, children, items } */
  node: { type: Object, required: true },
  /** 草稿：键 → 草稿值 */
  draft: { type: Object, default: () => ({}) },
  /** 各命名空间子树内的未保存改动数：`{ path: count }` */
  pendingCounts: { type: Object, default: () => ({}) },
  /** 树的当前层数（根为 0，用于缩进） */
  depth: { type: Number, default: 0 },
  /** 已展开的命名空间路径映射 `{ path: true }` */
  expanded: { type: Object, required: true },
  /** 当前搜索词（非空时强制展开） */
  query: { type: String, default: '' },
})

const emit = defineEmits(['update', 'toggle'])

function is_expanded() {
  return props.query !== '' || props.node.path in props.expanded
}

/** 名称与展示标签相同时省去路径（避免 "list core.commands.list" 这类重复） */
const show_path = computed(() => props.depth === 0 || props.node.label !== props.node.name)

function on_update(key, value) {
  emit('update', key, value)
}
</script>

<template>
  <component
    :is="depth === 0 ? 'section' : 'div'"
    class="tree-node"
    :class="{
      'tree-node--root': depth === 0,
      card: depth === 0,
      'tree-node--expanded': is_expanded(),
    }"
  >
    <button
      type="button"
      class="node-head"
      :style="{ '--depth': depth }"
      :aria-expanded="is_expanded()"
      @click="emit('toggle', node.path)"
    >
      <Icon
        :icon="is_expanded() ? 'lucide:chevron-down' : 'lucide:chevron-right'"
        width="14"
        class="node-chevron"
      />
      <span class="node-label">{{ node.label }}</span>
      <code v-if="show_path" class="node-path">{{ node.path }}</code>
      <span v-if="pendingCounts[node.path]" class="node-dot" />
      <span class="node-count">{{ node.count }}</span>
    </button>

    <template v-if="is_expanded()">
      <div v-if="node.items.length" class="node-items" :style="{ '--depth': depth + 1 }">
        <MessageTreeRow
          v-for="item in node.items"
          :key="item.key"
          :item="item"
          :draft="draft"
          @update="on_update"
        />
      </div>

      <MessageTreeNode
        v-for="child in node.children"
        :key="child.path"
        :node="child"
        :draft="draft"
        :pending-counts="pendingCounts"
        :depth="depth + 1"
        :expanded="expanded"
        :query="query"
        @update="on_update"
        @toggle="emit('toggle', $event)"
      />
    </template>
  </component>
</template>

<style scoped>
.tree-node {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

/* 顶层命名空间复用全局 .card，仅追加裁切使头部悬停底色贴合圆角 */
.tree-node--root {
  overflow: clip;
}

.node-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  width: 100%;
  padding: var(--space-2) var(--space-5) var(--space-2)
    calc(var(--space-5) + var(--depth) * var(--space-3));
  border-radius: var(--radius);
  text-align: left;
  cursor: pointer;
  transition: background-color var(--transition);
}

.node-head:hover {
  background: var(--hover);
}

.tree-node--root > .node-head {
  padding: var(--space-4) var(--space-5);
  border-radius: 0;
}

.tree-node--root.tree-node--expanded > .node-head {
  border-bottom: 1px solid var(--border);
}

.node-chevron {
  flex-shrink: 0;
  color: var(--text-muted);
}

.node-label {
  flex-shrink: 0;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
}

.tree-node--root > .node-head .node-label {
  font-size: var(--text-md);
}

.node-path {
  min-width: 0;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.node-dot {
  flex-shrink: 0;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--warning);
}

.node-count {
  flex-shrink: 0;
  margin-left: auto;
  font-size: var(--text-xs);
  font-variant-numeric: tabular-nums;
  color: var(--text-muted);
}

.node-items {
  display: flex;
  flex-direction: column;
  padding-left: calc(var(--space-5) + var(--depth) * var(--space-3));
  padding-right: var(--space-5);
  padding-bottom: var(--space-2);
}
</style>
