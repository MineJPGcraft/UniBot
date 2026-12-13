<script setup>
/**
 * 配置中心：.env 面板。
 *
 * 自包含「分组导航 + 表单 + 撤销/保存 + 保存前 diff 预览」。.env 改动一律需要重启
 * 才生效，保存成功后询问重启。当前分组经 `v-model` 由父级持有，便于同步 URL query
 * 与深链定位。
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

const emit = defineEmits(['edit-source'])

/** 当前选中的环境变量分组 id */
const active_group = defineModel({ type: String, default: '' })

const { t } = useI18n()
const config_store = useConfigStore()
const toast = use_toast()
const { ask_restart } = use_restart()
const {
  env_schema,
  env_groups,
  env_values,
  env_loading,
  env_saving,
  env_changes,
  has_env_changes,
} = storeToRefs(config_store)

const diff_open = ref(false)
const form_version = ref(0)

/** 已变更字段 key 集合（Set 查找，避免模板里嵌套 some 的 O(n²) 比较） */
const changed_keys = computed(() => new Set(env_changes.value.map((change) => change.key)))

/** 表单草稿同步（字段级，避免整表重建） */
function handle_update(key, value) {
  config_store.update_env_field(key, value)
}

/** 撤销改动：清空 store 草稿并重建表单内部草稿 */
function revert_changes() {
  config_store.reset_env_draft()
  form_version.value += 1
}

/** diff 确认后提交，.env 改动需重启生效 */
async function confirm_save() {
  try {
    await config_store.save_env_changes()
    form_version.value += 1
    toast.success(t('config_view.toast_env_saved_needs_restart'))
    diff_open.value = false
    ask_restart(t('config_view.restart_env_changed'))
  } catch (error) {
    toast.error(error.message || t('config_view.save_failed'))
  }
}
</script>

<template>
  <div class="config-tab-panel">
    <ConfigTabActions
      :change-count="has_env_changes ? env_changes.length : 0"
      :saving="env_saving"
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

    <div v-if="env_loading && !env_groups.length" class="card">
      <div class="loading-block"><Spinner :size="18" /> {{ t('config_view.tab_env_loading') }}</div>
    </div>

    <ConfigCardList v-else v-model="active_group" :items="env_groups" :changed-keys="changed_keys">
      <template #default="{ item: group }">
        <section class="card config-panel">
          <div class="card-header">
            <h3 class="card-title">{{ group.name }}</h3>
            <span class="text-xs text-muted">{{ t('config_view.tab_env_restart_hint') }}</span>
          </div>
          <div class="field-list">
            <SchemaForm
              :key="form_version"
              :schema="env_schema"
              :fields="group.keys"
              :values="env_values"
              :show-actions="false"
              :keep-draft-on-schema-change="true"
              @update="({ key, value }) => handle_update(key, value)"
            />
          </div>
        </section>
      </template>
    </ConfigCardList>

    <!-- 保存前 diff 预览 -->
    <DiffPreviewDialog
      :open="diff_open"
      :title="t('config_view.diff_env_title')"
      :description="t('config_view.diff_env_desc', { count: env_changes.length })"
      :changes="env_changes"
      :loading="env_saving"
      @update:open="(value) => (diff_open = value)"
      @confirm="confirm_save"
    />
  </div>
</template>

<style scoped>
/* 字段列表容器（字段行样式由 SchemaForm 提供） */
.field-list {
  padding: var(--space-2) var(--space-4);
}
</style>
