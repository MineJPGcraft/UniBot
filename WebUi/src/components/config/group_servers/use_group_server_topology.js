import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { use_group_server_settings } from '@/components/config/group_servers/use_group_server_settings'

export function use_group_server_topology() {
  const { t } = useI18n()
  const topology = ref(null)
  const picking = ref(false)
  const selection = ref(null)
  const overview_open = ref(false)

  const groups = computed(() => topology.value?.groups ?? [])
  const servers = computed(() => topology.value?.servers ?? [])
  const links = computed(() => topology.value?.links ?? [])
  const group_index = computed(() => new Map(groups.value.map((group) => [group.id, group])))
  const server_index = computed(() => new Map(servers.value.map((server) => [server.id, server])))
  const selected_node = computed(() => {
    if (!selection.value || selection.value.kind === 'link') return null
    const { kind, node_id } = selection.value
    const node = (kind === 'group' ? group_index.value : server_index.value).get(node_id)
    return node ? { kind, node } : null
  })
  const selected_link = computed(() => {
    if (selection.value?.kind !== 'link') return null
    const { group_id, server_id } = selection.value
    return links.value.find((link) => link.group_id === group_id && link.server_id === server_id)
  })
  watch(selected_node, (node) => {
    if (!node) picking.value = false
  })
  const {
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
  } = use_group_server_settings(topology, groups, servers, selected_node)
  const association_field = computed(() =>
    selected_node.value?.kind === 'group' ? 'server_ids' : 'group_ids',
  )
  const association_options = computed(() =>
    selected_node.value?.kind === 'group' ? servers.value : groups.value,
  )
  const associated_ids = computed(() => draft.value[association_field.value])
  const defaults = computed(() => topology.value?.defaults[selected_node.value?.kind] ?? {})
  const has_nodes = computed(() => groups.value.length + servers.value.length > 0)

  const details_title = computed(() => {
    if (selected_link.value) {
      return t('group_servers.connection', {
        group: group_index.value.get(selected_link.value.group_id)?.name,
        server: server_index.value.get(selected_link.value.server_id)?.name,
      })
    }
    return selected_node.value?.node.name ?? ''
  })

  function open_node(kind, node_id) {
    const node = (kind === 'group' ? group_index.value : server_index.value).get(node_id)
    if (!node) return
    selection.value = { kind, node_id }
    picking.value = false
  }

  function select_graph_node(kind, node_id) {
    if (saving.value) return
    if (!picking.value) {
      open_node(kind, node_id)
      return
    }
    if (
      !read_only.value &&
      kind !== selected_node.value?.kind &&
      association_options.value.some((node) => node.id === node_id)
    ) {
      toggle_association(node_id, !associated_ids.value?.includes(node_id))
    }
  }

  function select_graph_link({ group_id, server_id }) {
    if (saving.value || picking.value) return
    selection.value = { kind: 'link', group_id, server_id }
  }

  function change_association(mode) {
    const field = association_field.value
    if (mode === 'inherit') {
      set_fields({ [field]: undefined })
      picking.value = false
      return
    }
    const selected = selected_node.value
    if (!selected || read_only.value) return
    const { kind, node } = selected
    const own_key = kind === 'group' ? 'group_id' : 'server_id'
    const other_key = kind === 'group' ? 'server_id' : 'group_id'
    const related_ids = links.value
      .filter((link) => link[own_key] === node.id)
      .map((link) => link[other_key])
    set_fields({ [field]: related_ids })
    picking.value = association_options.value.length > 0
  }

  function toggle_association(node_id, checked) {
    const field = association_field.value
    const selected = new Set(draft.value[field])
    if (checked) selected.add(node_id)
    else selected.delete(node_id)
    set_fields({ [field]: [...selected] })
  }

  function set_rule(field, value) {
    const enabled = value === 'true'
    set_fields({
      [field]: value === 'inherit' || enabled === defaults.value[field] ? undefined : enabled,
    })
  }

  function toggle_picking() {
    if (read_only.value) return
    if (associated_ids.value === undefined) {
      change_association('selected')
      return
    }
    picking.value = !picking.value
  }

  function reset_draft() {
    reset_node()
    picking.value = false
  }

  async function save_node() {
    if (await save()) picking.value = false
  }

  function inspect_node(kind, node_id) {
    open_node(kind, node_id)
    overview_open.value = false
  }

  function open_overview() {
    picking.value = false
    overview_open.value = true
  }

  async function restore_defaults(revision) {
    if (await reset_all(revision)) {
      if (selection.value?.kind === 'link') selection.value = null
      picking.value = false
    }
  }

  return {
    topology,
    groups,
    servers,
    links,
    group_index,
    server_index,
    selected_node,
    selected_link,
    overview_open,
    picking,
    draft,
    entries,
    fields_by_node,
    current_fields,
    has_draft,
    loading,
    saving,
    read_only,
    association_options,
    associated_ids,
    defaults,
    has_nodes,
    details_title,
    refresh,
    select_graph_node,
    select_graph_link,
    change_association,
    toggle_association,
    set_rule,
    toggle_picking,
    reset_draft,
    save_node,
    inspect_node,
    open_overview,
    restore_defaults,
  }
}
