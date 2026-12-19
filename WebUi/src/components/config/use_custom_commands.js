import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { use_toast } from '@/composables/use_toast'
import { http } from '@/utils/http'

export const ALL_SERVERS = '*'
const ENDPOINT = '/api/config/custom-commands'

function clone_commands(commands) {
  return JSON.parse(JSON.stringify(commands ?? []))
}

function serialize_item(command) {
  return JSON.stringify(command)
}

function default_command() {
  return {
    name: '',
    description: '',
    enabled: true,
    admin_only: true,
    action: { type: 'minecraft_command', server: '', command: '', reply: '{response}' },
  }
}

/** 自定义指令面板状态：草稿、保存与冲突处理。 */
export function use_custom_commands() {
  const { t } = useI18n()
  const toast = use_toast()
  const commands = ref([])
  const saved_commands = ref([])
  const server_ids = ref([])
  const revision = ref(0)
  const loading = ref(false)
  const saving = ref(false)
  const configuration_loaded = ref(false)
  const load_failed = ref(false)
  const selected_index = ref(0)
  const error_message = ref('')

  const changed_count = computed(() => {
    const total = Math.max(commands.value.length, saved_commands.value.length)
    let count = 0
    for (let index = 0; index < total; index += 1) {
      if (serialize_item(commands.value[index]) !== serialize_item(saved_commands.value[index])) {
        count += 1
      }
    }
    return count
  })
  const enabled_count = computed(() => commands.value.filter((command) => command.enabled).length)
  const selected_command = computed(() => commands.value[selected_index.value] ?? null)

  watch(commands, () => (error_message.value = ''), { deep: true })

  function show_error(error) {
    if (error?.code === 422) {
      try {
        const [field_error] = JSON.parse(error.message)
        const field = field_error.loc.slice(1).join('.')
        error_message.value = t('custom_commands.invalid_field', { field, reason: field_error.msg })
        return
      } catch {
        // 其他 422 响应沿用服务器文案
      }
    }
    error_message.value = error?.message || t('common.operation_failed')
  }

  function sync_selection() {
    if (selected_index.value >= commands.value.length) {
      selected_index.value = Math.max(0, commands.value.length - 1)
    }
  }

  function apply_snapshot(snapshot) {
    saved_commands.value = clone_commands(snapshot.commands)
    commands.value = clone_commands(saved_commands.value)
    revision.value = snapshot.revision
    load_failed.value = Boolean(snapshot.load_failed)
    sync_selection()
  }

  async function load_commands() {
    loading.value = true
    error_message.value = ''
    try {
      const snapshot = await http.get(ENDPOINT)
      server_ids.value = snapshot.server_ids ?? []
      apply_snapshot(snapshot)
      configuration_loaded.value = true
    } catch (error) {
      show_error(error)
    } finally {
      loading.value = false
    }
  }

  function select_command(index) {
    selected_index.value = index
  }

  function add_command() {
    commands.value.push(default_command())
    selected_index.value = commands.value.length - 1
  }

  function remove_command(index) {
    commands.value.splice(index, 1)
    if (selected_index.value > index) selected_index.value -= 1
    sync_selection()
  }

  function revert_changes() {
    commands.value = clone_commands(saved_commands.value)
    sync_selection()
  }

  async function save_commands() {
    if (saving.value || changed_count.value === 0) return
    error_message.value = ''
    saving.value = true
    try {
      apply_snapshot(
        await http.put(ENDPOINT, { revision: revision.value, commands: commands.value }),
      )
      toast.success(t('custom_commands.saved'))
    } catch (error) {
      show_error(error)
    } finally {
      saving.value = false
    }
  }

  return {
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
    add_command,
    remove_command,
    revert_changes,
    save_commands,
  }
}
