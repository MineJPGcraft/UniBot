<script setup>
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Icon } from '@iconify/vue'
import Dialog from '@/components/ui/Dialog.vue'
import Button from '@/components/ui/Button.vue'
import Switch from '@/components/ui/Switch.vue'
import { useSidebarStore } from '@/stores/sidebar'
import { default_sidebar_config, move_sidebar_item } from '@/utils/sidebar'

const props = defineProps({
  /** 当前角色可编辑的导航项（管理员专属项不对普通用户展示） */
  items: { type: Array, required: true },
})

const { t } = useI18n()
const sidebar_store = useSidebarStore()

const open = defineModel({ type: Boolean, default: false })

const draft_order = ref([])
const draft_hidden = ref([])

// 每次打开都从已保存配置重新生成草稿，取消时丢弃改动
watch(open, (value) => {
  if (!value) return
  draft_order.value = [...sidebar_store.config.order]
  draft_hidden.value = [...sidebar_store.config.hidden]
})

const draft_items = computed(() => {
  const by_id = new Map(props.items.map((item) => [item.id, item]))
  return draft_order.value.map((id) => by_id.get(id)).filter(Boolean)
})

function is_hidden(id) {
  return draft_hidden.value.includes(id)
}

function set_hidden(id, visible) {
  draft_hidden.value = draft_hidden.value.filter((item_id) => item_id !== id)
  if (!visible) draft_hidden.value.push(id)
}

function move(id, offset) {
  const editable_ids = new Set(props.items.map((item) => item.id))
  const order = draft_order.value
  const current = order.indexOf(id)
  if (current < 0) return

  // 跳过当前角色不可见的项，保证上移 / 下移对使用者总是可见的位移
  let target = current + offset
  while (target >= 0 && target < order.length && !editable_ids.has(order[target])) {
    target += offset
  }
  if (target < 0 || target >= order.length) return

  const [moved] = order.splice(current, 1)
  order.splice(target, 0, moved)
}

const dragging_id = ref(null)
const drag_over_id = ref(null)

function start_drag(event, id) {
  dragging_id.value = id
  drag_over_id.value = null
  // Firefox 必须写入 dataTransfer 才会触发拖拽
  event.dataTransfer?.setData('text/plain', id)
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
}

function hover_drag(id) {
  if (!dragging_id.value || dragging_id.value === id) return
  drag_over_id.value = id
}

function leave_drag(event, id) {
  // 在行内子元素间移动也会触发 dragleave，需确认指针真正离开整行
  if (event.currentTarget.contains(event.relatedTarget)) return
  if (drag_over_id.value === id) drag_over_id.value = null
}

function drop_drag(to_id) {
  const from_id = dragging_id.value
  reset_drag()
  if (!from_id || from_id === to_id) return
  const next = move_sidebar_item(draft_order.value, from_id, to_id)
  if (next !== draft_order.value) draft_order.value = next
}

function reset_drag() {
  dragging_id.value = null
  drag_over_id.value = null
}

function reset_draft() {
  const defaults = default_sidebar_config()
  draft_order.value = defaults.order
  draft_hidden.value = defaults.hidden
}

function save() {
  sidebar_store.apply_config({ order: draft_order.value, hidden: draft_hidden.value })
  open.value = false
}
</script>

<template>
  <Dialog
    v-model="open"
    :title="t('layout.sidebar_edit_title')"
    :description="t('layout.sidebar_edit_description')"
    :confirm-text="t('layout.sidebar_edit_save')"
    :cancel-text="t('common.cancel')"
    @confirm="save"
  >
    <div class="edit-toolbar">
      <span class="edit-hint">{{ t('layout.sidebar_edit_hint') }}</span>
      <Button variant="ghost" size="sm" @click="reset_draft">
        <Icon icon="lucide:rotate-ccw" width="13" />
        {{ t('layout.sidebar_edit_reset') }}
      </Button>
    </div>

    <ul class="edit-list">
      <li
        v-for="(item, index) in draft_items"
        :key="item.id"
        class="edit-item"
        :class="{
          'edit-item--hidden': is_hidden(item.id),
          'edit-item--dragging': dragging_id === item.id,
          'edit-item--drag-over': drag_over_id === item.id,
        }"
        @dragover.prevent="hover_drag(item.id)"
        @dragleave="leave_drag($event, item.id)"
        @drop.prevent="drop_drag(item.id)"
      >
        <span
          class="drag-handle"
          draggable="true"
          :title="t('layout.sidebar_edit_drag')"
          :aria-label="t('layout.sidebar_edit_drag')"
          @dragstart="start_drag($event, item.id)"
          @dragend="reset_drag"
        >
          <Icon icon="lucide:grip-vertical" width="15" />
        </span>
        <span class="edit-item-icon"><Icon :icon="item.icon" width="16" /></span>
        <span class="edit-item-label">{{ t(item.label_key) }}</span>
        <div class="edit-item-actions">
          <button
            class="icon-button"
            type="button"
            :title="t('layout.sidebar_edit_move_up')"
            :aria-label="t('layout.sidebar_edit_move_up')"
            :disabled="index === 0"
            @click="move(item.id, -1)"
          >
            <Icon icon="lucide:chevron-up" width="15" />
          </button>
          <button
            class="icon-button"
            type="button"
            :title="t('layout.sidebar_edit_move_down')"
            :aria-label="t('layout.sidebar_edit_move_down')"
            :disabled="index === draft_items.length - 1"
            @click="move(item.id, 1)"
          >
            <Icon icon="lucide:chevron-down" width="15" />
          </button>
          <Switch
            :model-value="!is_hidden(item.id)"
            :aria-label="
              is_hidden(item.id)
                ? t('layout.sidebar_edit_show', { name: t(item.label_key) })
                : t('layout.sidebar_edit_hide', { name: t(item.label_key) })
            "
            @update:model-value="(value) => set_hidden(item.id, value)"
          />
        </div>
      </li>
    </ul>
  </Dialog>
</template>

<style scoped>
.edit-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.edit-hint {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.edit-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  margin: 0;
  padding: 0;
  list-style: none;
}

.edit-item {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-2) var(--space-2) var(--space-3);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
}

.edit-item--hidden {
  background: var(--surface-sunken);
}

.edit-item--dragging {
  opacity: 0.45;
}

.edit-item--drag-over {
  border-color: var(--accent);
  box-shadow: inset 0 0 0 1px var(--accent);
}

.edit-item--hidden .edit-item-icon,
.edit-item--hidden .edit-item-label {
  opacity: 0.5;
}

.drag-handle {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 24px;
  margin-left: calc(var(--space-1) * -1);
  color: var(--text-muted);
  cursor: grab;
  flex-shrink: 0;
  touch-action: none;
}

.drag-handle:active {
  cursor: grabbing;
}

.drag-handle:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
  border-radius: var(--radius);
}

.edit-item-icon {
  display: flex;
  align-items: center;
  color: var(--text-muted);
  flex-shrink: 0;
}

.edit-item-label {
  flex: 1;
  min-width: 0;
  font-size: var(--text-sm);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.edit-item-actions {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  flex-shrink: 0;
}

.icon-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 0;
  border-radius: var(--radius);
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  transition:
    background-color var(--transition),
    color var(--transition);
}

.icon-button:hover:not(:disabled) {
  background: var(--hover);
  color: var(--text);
}

.icon-button:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

.icon-button:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
</style>
