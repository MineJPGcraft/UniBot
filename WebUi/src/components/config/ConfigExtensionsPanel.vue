<script setup>
/**
 * 配置中心：扩展配置面板。
 *
 * 自包含「扩展条目导航 + 扩展配置表单 + 撤销/保存」。与 Config.toml 面板的差别：
 * 扩展配置没有本地基准值副本，草稿完全由 SchemaForm 内部维护，改动数经 `change`
 * 事件同步，保存经 `save` 事件回传序列化后的整表值。挂载时按需拉取可配置扩展清单。
 */
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { storeToRefs } from 'pinia'
import { useExtensionStore } from '@/stores/extension'
import { use_toast } from '@/composables/use_toast'
import { use_extension_labels } from '@/composables/use_extension_labels'
import Badge from '@/components/ui/Badge.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import Spinner from '@/components/ui/Spinner.vue'
import SchemaForm from '@/components/ui/SchemaForm.vue'
import ConfigCardList from '@/components/config/ConfigCardList.vue'
import ConfigTabActions from '@/components/config/ConfigTabActions.vue'

/** 当前选中的扩展 id（父级持有以同步 URL query） */
const active_extension_id = defineModel({ type: String, default: '' })

const { t } = useI18n()
const extension_store = useExtensionStore()
const toast = use_toast()
// 类型 / 状态显示名与徽标变体由公共 composable 提供，避免与扩展管理页各写一份映射
const { type_label, state_label, state_variant } = use_extension_labels()
const { config_items, config_items_loading, saving_config_item } = storeToRefs(extension_store)

/** 扩展配置是否已尝试加载（避免首帧误显示空状态） */
const extensions_loaded = ref(false)
const changes_by_id = reactive(new Map())
const changes_count = computed(() => changes_by_id.get(active_extension_id.value) || 0)
const changed_ids = computed(
  () =>
    new Set(
      config_items.value.filter((item) => changes_by_id.get(item.id) > 0).map((item) => item.id),
    ),
)
const forms = new Map()

function set_form(id, form) {
  if (form) forms.set(id, form)
  else {
    forms.delete(id)
    changes_by_id.delete(id)
  }
}

onMounted(async () => {
  try {
    if (!config_items.value.length) await extension_store.fetch_config_items()
  } catch (error) {
    toast.error(error.message || t('config_view.toast_load_extensions_failed'))
  } finally {
    extensions_loaded.value = true
  }
})

async function save_item(item, values) {
  if (saving_config_item.value) return
  try {
    await extension_store.save_config_item(item.id, values)
    toast.success(t('extensions.config_save_success', { name: item.name }))
    // store 刷新后 values 已是新值，等一次渲染再重建草稿清除改动计数
    await nextTick()
    forms.get(item.id)?.reset_draft()
  } catch (error) {
    toast.error(error.message || t('extensions.config_save_failed'))
  }
}

function revert_changes() {
  forms.get(active_extension_id.value)?.reset_draft()
}
</script>

<template>
  <div class="config-tab-panel">
    <ConfigTabActions
      :change-count="changes_count"
      :saving="Boolean(saving_config_item)"
      @revert="revert_changes"
      @save="forms.get(active_extension_id)?.confirm_save()"
    >
      <template #left>
        <span class="text-xs text-muted">{{ t('config_view.tab_extensions_hint') }}</span>
      </template>
    </ConfigTabActions>

    <div v-if="!config_items.length && (config_items_loading || !extensions_loaded)" class="card">
      <div class="loading-block">
        <Spinner :size="18" /> {{ t('config_view.tab_extensions_loading') }}
      </div>
    </div>

    <EmptyState
      v-else-if="config_items.length === 0"
      icon="lucide:puzzle"
      :title="t('config_view.tab_extensions_empty_title')"
      :description="t('config_view.tab_extensions_empty_description')"
    />

    <ConfigCardList
      v-else
      v-model="active_extension_id"
      :items="config_items"
      :changed-ids="changed_ids"
    >
      <template #default="{ item }">
        <section class="card config-panel">
          <div class="card-header extension-panel-header">
            <div class="extension-panel-title">
              <div class="extension-panel-title-line">
                <h3 class="card-title">{{ item.name }}</h3>
                <span class="mono text-muted">{{ item.id }}</span>
              </div>
              <p v-if="item.description" class="extension-panel-desc">
                {{ item.description }}
              </p>
            </div>
            <div class="extension-panel-badges">
              <Badge v-for="type in item.types || []" :key="type" variant="accent">
                {{ type_label(type) }}
              </Badge>
              <Badge :variant="state_variant(item.state)">
                {{ state_label(item.state) }}
              </Badge>
            </div>
          </div>
          <div class="extension-panel-form">
            <SchemaForm
              :ref="(form) => set_form(item.id, form)"
              :schema="item.schema"
              :values="item.values"
              :saving="saving_config_item === item.id"
              :show-actions="false"
              :keep-draft-on-schema-change="true"
              @change="(count) => changes_by_id.set(item.id, count)"
              @save="(values) => save_item(item, values)"
            />
          </div>
        </section>
      </template>
    </ConfigCardList>
  </div>
</template>

<style scoped>
/* 扩展配置面板头部 */
.extension-panel-header {
  align-items: flex-start;
  gap: var(--space-3);
}

/* 标题区：名称 / ID 一行，描述紧随其下（均位于头部左侧栏） */
.extension-panel-title {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  min-width: 0;
}

.extension-panel-title-line {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  min-width: 0;
}

.extension-panel-title .card-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.extension-panel-badges {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--space-1);
}

.extension-panel-desc {
  font-size: var(--text-xs);
  color: var(--text-muted);
  line-height: 1.5;
}

.extension-panel-form {
  padding: var(--space-2) var(--space-4) var(--space-5);
}
</style>
