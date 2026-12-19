<script setup>
/**
 * 消息树叶片行：显示「消息名 + 命名空间 + 状态徽标 + 恢复默认」与对应的值编辑器。
 *
 * 行样式对齐 SchemaForm 的字段行：平面排列、细分割线、未保存改动行带淡警告底色。
 * 状态徽标分两种：未保存改动（橙色「已修改」）/ 已保存的覆盖（蓝色「已覆盖」）；
 * 值编辑器按类型分流：字符串用 MessageValueEditor（占位符可拖拽），
 * 字符串列表用行内列表编辑；草稿值由父级统一管理。
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Icon } from '@iconify/vue'
import { use_list_keys } from '@/composables/use_list_keys'
import Badge from '@/components/ui/Badge.vue'
import Input from '@/components/ui/Input.vue'
import MessageValueEditor from '@/components/config/MessageValueEditor.vue'
import { message_modified, message_pending, message_value } from '@/utils/message_tree'

const props = defineProps({
  /** 叶子消息项：{ key, value, base_value, is_list, placeholders } */
  item: { type: Object, required: true },
  /** 草稿：键 → 草稿值 */
  draft: { type: Object, default: () => ({}) },
})

const emit = defineEmits(['update'])

const { t } = useI18n()

const list_keys = use_list_keys()

/** 键名拆为末段（消息名）与父命名空间（弱化显示） */
const key_parts = computed(() => {
  const index = props.item.key.lastIndexOf('.')
  if (index === -1) return { namespace: '', leaf: props.item.key }
  return { namespace: props.item.key.slice(0, index), leaf: props.item.key.slice(index + 1) }
})

function current() {
  return message_value(props.item, props.draft)
}

function is_modified() {
  return message_modified(props.item, props.draft)
}

/** 是否有未保存的草稿改动（相对服务端生效值） */
function is_pending() {
  return message_pending(props.item, props.draft)
}

function update(value) {
  emit('update', props.item.key, value)
}

function remove_list_item(index) {
  list_keys.remove(index)
  const list = [...current()]
  list.splice(index, 1)
  update(list)
}

function add_list_item() {
  update([...current(), ''])
}

function update_list_item(index, value) {
  update(current().map((entry, i) => (i === index ? value : entry)))
}
</script>

<template>
  <div class="message-row" :class="{ 'message-row--pending': is_pending() }">
    <div class="message-row-head">
      <span class="message-label">{{ key_parts.leaf }}</span>
      <code v-if="key_parts.namespace" class="message-namespace" :title="item.key">
        {{ key_parts.namespace }}
      </code>
      <Badge v-if="is_pending()" variant="warning">
        {{ t('config_view.messages_modified') }}
      </Badge>
      <Badge v-else-if="is_modified()" variant="accent">
        {{ t('config_view.messages_override') }}
      </Badge>
      <button
        v-if="is_modified()"
        type="button"
        class="message-reset"
        :title="t('config_view.messages_reset')"
        @click="update(item.base_value)"
      >
        <Icon icon="lucide:rotate-ccw" width="13" />
      </button>
    </div>

    <div v-if="item.is_list" class="list-editor">
      <div v-for="(entry, index) in current()" :key="list_keys.key_for(index)" class="list-row">
        <Input :model-value="entry" @update:model-value="(val) => update_list_item(index, val)" />
        <button type="button" class="list-remove" @click="remove_list_item(index)">
          <Icon icon="lucide:minus" width="14" />
        </button>
      </div>
      <button type="button" class="list-add" @click="add_list_item">
        <Icon icon="lucide:plus" width="13" />
        {{ t('config_view.messages_add_item') }}
      </button>
    </div>

    <MessageValueEditor
      v-else
      :model-value="current()"
      :placeholders="item.placeholders"
      :placeholder-hint="t('config_view.messages_placeholder_hint')"
      @update:model-value="update"
    />
  </div>
</template>

<style scoped>
.message-row {
  padding: var(--space-3) 0;
}

.message-row + .message-row {
  border-top: 1px solid var(--border);
}

/* 未保存改动行：与 Config.toml 面板的改动行一致的淡警告底色（不做圆角，避免压到分割线） */
.message-row--pending {
  margin-inline: calc(-1 * var(--space-3));
  padding-inline: var(--space-3);
  background: linear-gradient(to right, var(--warning-soft), transparent 65%);
}

.message-row-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
  margin-bottom: var(--space-2);
}

.message-label {
  min-width: 0;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.message-namespace {
  min-width: 0;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.message-reset {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  margin-left: auto;
  border-radius: var(--radius);
  color: var(--text-muted);
  cursor: pointer;
}

.message-reset:hover {
  background: var(--hover);
  color: var(--text);
}

.list-editor {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.list-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.list-remove {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: var(--radius);
  color: var(--text-muted);
  cursor: pointer;
}

.list-remove:hover {
  background: var(--danger-soft);
  color: var(--danger);
}

.list-add {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  gap: var(--space-1);
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius);
  font-size: var(--text-xs);
  color: var(--accent);
  cursor: pointer;
}

.list-add:hover {
  background: var(--accent-soft);
}
</style>
