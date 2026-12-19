import { computed, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { use_async_action } from '@/composables/use_async_action'
import { use_toast } from '@/composables/use_toast'
import { useAuthStore } from '@/stores/auth'
import { http } from '@/utils/http'

const endpoint = '/api/config/group-servers'

function same_value(saved, value) {
  if (!Array.isArray(saved) || !Array.isArray(value)) return saved === value
  const saved_ids = new Set(saved)
  const selected_ids = new Set(value)
  return saved_ids.size === selected_ids.size && value.every((id) => saved_ids.has(id))
}

function describe_fields(saved, draft, defaults) {
  return [...new Set([...Object.keys(saved), ...Object.keys(draft)])].flatMap((field) => {
    const changed = !same_value(saved[field], draft[field])
    if (!changed && saved[field] === undefined) return []
    return [
      {
        field,
        changed,
        before: changed ? saved[field] : defaults[field],
        after: draft[field],
      },
    ]
  })
}

export function use_group_server_settings(topology, groups, servers, selected_node) {
  const edits = reactive(new Map())
  const { t } = useI18n()
  const auth = useAuthStore()
  const toast = use_toast()
  const saving = ref(false)
  const { run, busy: loading } = use_async_action()
  const read_only = computed(
    () =>
      !auth.is_admin ||
      loading.value ||
      saving.value ||
      !topology.value ||
      Boolean(topology.value.load_failed),
  )

  function node_key(kind, node_id) {
    return kind + ':' + node_id
  }

  function node_draft(kind, node) {
    return { ...node.settings, ...edits.get(node_key(kind, node.id)) }
  }

  function node_entries(kind, nodes) {
    const defaults = topology.value?.defaults[kind] ?? {}
    return nodes.flatMap((node) => {
      const fields = describe_fields(node.settings, node_draft(kind, node), defaults)
      if (!fields.length) return []
      return [{ kind, node, fields, key: node_key(kind, node.id) }]
    })
  }

  const draft = computed(() => {
    const selection = selected_node.value
    return selection ? node_draft(selection.kind, selection.node) : {}
  })
  const entries = computed(() => [
    ...node_entries('group', groups.value),
    ...node_entries('server', servers.value),
  ])
  const fields_by_node = computed(
    () => new Map(entries.value.map(({ key, fields }) => [key, fields])),
  )
  const current_fields = computed(() => {
    const selection = selected_node.value
    if (!selection) return []
    return fields_by_node.value.get(node_key(selection.kind, selection.node.id)) ?? []
  })

  function set_fields(fields) {
    const selection = selected_node.value
    if (read_only.value || !selection) return
    const { kind, node } = selection
    const key = node_key(kind, node.id)
    const patch = { ...edits.get(key) }
    for (const [field, value] of Object.entries(fields)) {
      if (same_value(node.settings[field], value)) delete patch[field]
      else patch[field] = value
    }
    if (Object.keys(patch).length) edits.set(key, patch)
    else edits.delete(key)
  }

  function reset_node() {
    set_fields(Object.fromEntries(Object.keys(draft.value).map((field) => [field, undefined])))
  }

  const has_draft = computed(() => current_fields.value.some((field) => field.changed))

  async function refresh() {
    await run(async () => {
      topology.value = await http.get(endpoint)
    }, t('group_servers.fetch_failed'))
  }

  async function save() {
    const selection = selected_node.value
    if (read_only.value || !has_draft.value || !selection) return false
    const { kind, node } = selection
    const resource = kind === 'group' ? '/groups' : '/servers'
    const { revision } = topology.value
    const settings = draft.value
    const saved = await run(
      async () => {
        topology.value = await http.put(endpoint + resource, { id: node.id, revision, settings })
      },
      t('group_servers.save_failed'),
      saving,
    )
    if (saved) {
      edits.delete(node_key(kind, node.id))
      toast.success(t('group_servers.saved'))
    }
    return saved
  }

  async function reset_all(revision) {
    if (read_only.value || !entries.value.length) return false
    const saved = await run(
      async () => {
        topology.value = await http.post(endpoint + '/reset', { revision })
      },
      t('group_servers.save_failed'),
      saving,
    )
    if (saved) {
      edits.clear()
      toast.success(t('group_servers.reset_done'))
    }
    return saved
  }

  return {
    draft,
    entries,
    fields_by_node,
    current_fields,
    has_draft,
    set_fields,
    reset_node,
    loading,
    saving,
    read_only,
    refresh,
    save,
    reset_all,
  }
}
