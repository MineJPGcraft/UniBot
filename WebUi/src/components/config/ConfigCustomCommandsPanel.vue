<script setup>
/**
 * 配置中心：自定义指令面板。
 *
 * 左侧为指令列表、右侧为选中指令的编辑卡片；标签页顶部提供
 * 改动计数、撤销与保存。
 */
import { computed, onMounted, ref, useId } from 'vue'
import { Icon } from '@iconify/vue'
import { useI18n } from 'vue-i18n'
import Button from '@/components/ui/Button.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import Spinner from '@/components/ui/Spinner.vue'
import ConfigTabActions from '@/components/config/ConfigTabActions.vue'
import CustomCommandFields from '@/components/config/CustomCommandFields.vue'
import CustomCommandList from '@/components/config/CustomCommandList.vue'
import { use_custom_commands } from '@/components/config/use_custom_commands'
import { use_list_keys } from '@/composables/use_list_keys'

const { t } = useI18n()
const field_id = useId()
const { key_for, remove: remove_key } = use_list_keys()
const item_keys = ref([])
const {
  commands,
  saved_commands,
  server_ids,
  loading,
  saving,
  configuration_loaded,
  load_failed,
  selected_index,
  selected_command,
  error_message,
  changed_count,
  enabled_count,
  load_commands,
  select_command,
  add_command: add_draft_command,
  remove_command: remove_draft_command,
  revert_changes,
  save_commands,
} = use_custom_commands()

const busy = computed(() => saving.value)

function sync_item_keys() {
  item_keys.value = commands.value.map((_, index) => key_for(index))
}

async function handle_load() {
  await load_commands()
  sync_item_keys()
}

function handle_add() {
  add_draft_command()
  sync_item_keys()
}

function handle_remove(index) {
  remove_key(index)
  remove_draft_command(index)
  sync_item_keys()
}

onMounted(handle_load)
</script>

<template>
  <section class="config-tab-panel custom-commands-panel">
    <ConfigTabActions
      :change-count="changed_count"
      :saving="saving"
      @revert="revert_changes"
      @save="save_commands"
    >
      <template #left>
        <span class="commands-summary">
          {{
            t('custom_commands.summary', {
              total: commands.length,
              enabled: enabled_count,
            })
          }}
        </span>
      </template>
    </ConfigTabActions>

    <p v-if="error_message" :id="field_id + '-error'" class="command-error" role="alert">
      <Icon icon="lucide:circle-alert" width="15" />
      <span>{{ error_message }}</span>
    </p>

    <div class="commands-content config-scroll">
      <div v-if="loading" class="card">
        <div class="loading-block" role="status">
          <Spinner :size="18" />
          {{ t('common.loading') }}
        </div>
      </div>

      <div v-else-if="!configuration_loaded" class="card">
        <EmptyState icon="lucide:square-terminal" :title="t('custom_commands.fetch_failed')">
          <Button variant="secondary" size="sm" @click="handle_load">
            {{ t('common.retry') }}
          </Button>
        </EmptyState>
      </div>

      <p v-else-if="load_failed" class="load-warning" role="alert">
        <Icon icon="lucide:triangle-alert" width="16" />
        <span>{{ t('custom_commands.load_failed') }}</span>
      </p>

      <div v-else-if="!commands.length" class="card">
        <EmptyState
          icon="lucide:square-terminal"
          :title="t('custom_commands.empty')"
          :description="t('custom_commands.empty_hint')"
        >
          <Button variant="primary" size="sm" @click="handle_add">
            <Icon icon="lucide:plus" width="15" />
            {{ t('custom_commands.add') }}
          </Button>
        </EmptyState>
      </div>

      <div v-else class="commands-layout">
        <datalist :id="field_id + '-servers'">
          <option v-for="server_id in server_ids" :key="server_id" :value="server_id" />
        </datalist>
        <CustomCommandList
          :commands="commands"
          :item-keys="item_keys"
          :saved-commands="saved_commands"
          :selected-index="selected_index"
          :can-add="commands.length < 100"
          :disabled="busy"
          @select="select_command"
          @add="handle_add"
        />
        <CustomCommandFields
          v-if="selected_command"
          v-model="commands[selected_index]"
          :server-options="field_id + '-servers'"
          :disabled="busy"
          @remove="handle_remove(selected_index)"
        />
      </div>
    </div>
  </section>
</template>

<style scoped>
.custom-commands-panel {
  container: custom-commands-panel / inline-size;
}

.commands-summary {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.command-error,
.load-warning {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  margin-bottom: var(--space-3);
  padding: var(--space-3) var(--space-4);
  overflow-wrap: anywhere;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  color: var(--text);
  font-size: var(--text-sm);
}

.command-error {
  background: var(--danger-soft);
}

.command-error :deep(svg) {
  flex-shrink: 0;
  margin-block-start: 0.125em;
  color: var(--danger);
}

.load-warning {
  background: var(--warning-soft);
}

.load-warning :deep(svg) {
  flex-shrink: 0;
  margin-block-start: 0.125em;
  color: var(--warning);
}

.commands-content {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.commands-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
  align-items: start;
}

@container custom-commands-panel (min-width: 52rem) {
  .commands-layout {
    grid-template-columns: minmax(13rem, 16rem) minmax(0, 1fr);
  }
}
</style>
