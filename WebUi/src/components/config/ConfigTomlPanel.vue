<script setup>
/**
 * 配置中心：Config.toml 面板。
 *
 * 自包含「分组导航 + 分组表单 + 门控锁定遮罩 + 撤销/保存 + 保存前 diff 预览」，
 * 保存后按改动字段决定是否询问重启，并在图片模式由关转开时引导下载依赖扩展。
 * 草稿与提交由 config store 承担；字段语义由 utils/schema_form.js 判定。
 */
import { computed, ref } from 'vue'
import { Icon } from '@iconify/vue'
import { useI18n } from 'vue-i18n'
import { storeToRefs } from 'pinia'
import { useConfigStore } from '@/stores/config'
import { use_restart } from '@/composables/use_restart'
import { use_toast } from '@/composables/use_toast'
import Button from '@/components/ui/Button.vue'
import Spinner from '@/components/ui/Spinner.vue'
import SchemaForm from '@/components/ui/SchemaForm.vue'
import DiffPreviewDialog from '@/components/config/DiffPreviewDialog.vue'
import ConfigCardList from '@/components/config/ConfigCardList.vue'
import ConfigTabActions from '@/components/config/ConfigTabActions.vue'
import ConfigImageDepsDialog from '@/components/config/ConfigImageDepsDialog.vue'
import { get_nested } from '@/utils/format'

/** 改动这些字段后需要重启才生效 */
const RESTART_DEPENDENT_KEYS = ['image.mode']

const emit = defineEmits(['edit-source'])

const { t } = useI18n()
const config_store = useConfigStore()
const toast = use_toast()
const { ask_restart } = use_restart()
const { schema, groups, config_data, draft, loading, saving, changes, has_changes } =
  storeToRefs(config_store)

const active_group = defineModel({ type: String, default: '' })
const diff_open = ref(false)
const form_version = ref(0)
const image_deps_ref = ref(null)

/** 已变更字段 key 集合（Set 查找，避免模板里嵌套 some 的 O(n²) 比较） */
const changed_keys = computed(() => new Set(changes.value.map((change) => change.key)))

const locked_groups = computed(
  () =>
    new Set(
      groups.value
        .filter((group) => group.gated_by && !get_nested(draft.value, group.gated_by))
        .map((group) => group.id),
    ),
)

/** 门控开关的显示名，用于锁定遮罩提示 */
function gate_label(gate_key) {
  return schema.value?.properties?.[gate_key]?.title || gate_key
}

/** 表单草稿同步（字段级，避免整表重建） */
function handle_update(key, value) {
  config_store.update_field(key, value)
}

/** 撤销改动：清空 store 草稿并重建表单内部草稿 */
function revert_changes() {
  config_store.reset_draft()
  form_version.value += 1
}

/** diff 确认后提交：图片模式新开启时先引导依赖，再按需询问重启 */
async function confirm_save() {
  try {
    const changed_keys_list = changes.value.map((change) => change.key)
    const image_mode_turned_on = changes.value.some(
      (change) => change.key === 'image.mode' && change.new_value === true,
    )
    await config_store.save_changes()
    form_version.value += 1
    toast.success(t('config_view.toast_saved_hot_reload'))
    diff_open.value = false
    if (image_mode_turned_on) {
      const prompted = await image_deps_ref.value?.prompt()
      if (prompted) return // 依赖下载流程内部处理重启提示
    }
    if (changed_keys_list.some((key) => RESTART_DEPENDENT_KEYS.includes(key))) {
      ask_restart(t('config_view.restart_image_ai'))
    }
  } catch (error) {
    toast.error(error.message || t('config_view.save_failed'))
  }
}
</script>

<template>
  <div class="config-tab-panel">
    <ConfigTabActions
      :change-count="has_changes ? changes.length : 0"
      :saving="saving"
      @revert="revert_changes"
      @save="diff_open = true"
    >
      <template #left>
        <Button variant="secondary" @click="emit('edit-source')">
          <Icon icon="lucide:file-code" width="15" />
          {{ t('config_view.edit_source') }}
        </Button>
      </template>
    </ConfigTabActions>

    <div v-if="loading && !draft" class="card">
      <div class="loading-block">
        <Spinner :size="18" /> {{ t('config_view.tab_basic_loading') }}
      </div>
    </div>

    <ConfigCardList v-else v-model="active_group" :items="groups" :changed-keys="changed_keys">
      <template #default="{ item: group }">
        <section class="card config-panel">
          <div class="card-header">
            <h3 class="card-title">{{ group.name }}</h3>
          </div>
          <div class="field-list">
            <SchemaForm
              :key="form_version"
              :schema="schema"
              :fields="group.keys"
              :values="config_data"
              :nested="true"
              :show-actions="false"
              :keep-draft-on-schema-change="true"
              :locked-keys="locked_groups.has(group.id) ? [group.gated_by] : []"
              @update="({ key, value }) => handle_update(key, value)"
            />
            <div v-if="locked_groups.has(group.id)" class="field-lock-overlay" role="presentation">
              <Icon icon="lucide:lock" width="18" />
              <p class="field-lock-text">
                {{ t('config_view.tab_basic_lock_hint', { name: gate_label(group.gated_by) }) }}
              </p>
            </div>
          </div>
        </section>
      </template>
    </ConfigCardList>

    <!-- 保存前 diff 预览 -->
    <DiffPreviewDialog
      :open="diff_open"
      :title="t('config_view.diff_toml_title')"
      :description="t('config_view.diff_toml_desc', { count: changes.length })"
      :changes="changes"
      :loading="saving"
      @update:open="(value) => (diff_open = value)"
      @confirm="confirm_save"
    />

    <!-- 图片模式依赖扩展自动下载引导 -->
    <ConfigImageDepsDialog ref="image_deps_ref" />
  </div>
</template>

<style scoped>
/* 字段列表容器（字段行样式由 SchemaForm 提供） */
.field-list {
  padding: var(--space-2) var(--space-4);
  position: relative;
}

/* 门控锁定遮罩：门控开关关闭时盖住不可编辑的字段 */
.field-lock-overlay {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  color: var(--text-muted);
  background: color-mix(in srgb, var(--surface) 82%, transparent);
  backdrop-filter: blur(2px);
  border-radius: var(--radius);
  text-align: center;
}

.field-lock-text {
  font-size: var(--text-sm);
  font-weight: 500;
}
</style>
