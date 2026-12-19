import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ConfigGroupServersPanel from '@/components/config/group_servers/ConfigGroupServersPanel.vue'
import Select from '@/components/ui/Select.vue'
import { http } from '@/utils/http'

vi.mock('@/utils/http', () => ({ http: { get: vi.fn(), put: vi.fn(), post: vi.fn() } }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ is_admin: true }) }))
vi.mock('@/stores/theme', () => ({ useThemeStore: () => ({ is_dark: false }) }))
vi.mock('@/composables/use_toast', () => ({
  use_toast: () => ({ success: vi.fn(), error: vi.fn() }),
}))
vi.mock('vue-i18n', async (import_original) => ({
  ...(await import_original()),
  useI18n: () => ({
    t: (key, values) => key + (values?.count === undefined ? '' : ' ' + values.count),
  }),
}))
vi.mock('vue-echarts', () => ({
  default: { name: 'VChart', props: ['option'], emits: ['click'], template: '<div />' },
}))

const topology = {
  revision: 4,
  groups: [
    { id: 'qq_client:123', scope: 'qq_client', name: '生存群', messages: true, settings: {} },
  ],
  servers: [{ id: 'survival', name: '生存服', online: true, settings: {} }],
  defaults: { group: { receive_game_chat: true }, server: { broadcast_player: false } },
  links: [
    {
      group_id: 'qq_client:123',
      server_id: 'survival',
      routes: { player_broadcast: 'source_disabled' },
    },
  ],
}

async function open_panel() {
  const wrapper = mount(ConfigGroupServersPanel, {
    global: {
      stubs: {
        Icon: true,
        Dialog: {
          props: ['modelValue', 'confirmText'],
          emits: ['confirm'],
          template:
            '<div v-if="modelValue" role="dialog"><button @click="$emit(\'confirm\')">{{ confirmText }}</button></div>',
        },
      },
    },
  })
  await flushPromises()
  return wrapper
}

describe('群服配置', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(http.get).mockResolvedValue(topology)
    vi.mocked(http.put).mockResolvedValue(topology)
  })

  it('用力导向布局显示真实节点，并允许拖动和缩放', async () => {
    const wrapper = await open_panel()
    const chart = wrapper.getComponent({ name: 'VChart' })
    const series = chart.props('option').series[0]
    expect(chart.element.parentElement.closest('.graph-workspace')).toBe(
      wrapper.get('aside').element.parentElement,
    )
    expect(wrapper.get('aside h2').text()).toBe('group_servers.details')
    expect(wrapper.find('input[type=search]').exists()).toBe(false)
    expect(wrapper.findComponent(Select).exists()).toBe(false)
    expect(series).toMatchObject({
      layout: 'force',
      draggable: true,
      roam: true,
      force: { layoutAnimation: true },
    })
    expect(series.data.map((node) => node.id)).toEqual(['group:qq_client:123', 'server:survival'])
    wrapper.unmount()
  })

  it('筛选时只隐藏未关联的群聊，关闭后重新显示', async () => {
    const unlinked = { id: 'qq_client:456', name: '未关联群', settings: {} }
    vi.mocked(http.get).mockResolvedValue({ ...topology, groups: [...topology.groups, unlinked] })
    const wrapper = await open_panel()
    const chart = wrapper.getComponent({ name: 'VChart' })
    const filter = wrapper.get('[role="switch"]')
    const node_ids = () => chart.props('option').series[0].data.map((node) => node.id)

    expect(node_ids()).toEqual(['group:qq_client:123', 'group:qq_client:456', 'server:survival'])
    await filter.trigger('click')
    expect(filter.attributes('aria-checked')).toBe('true')
    expect(node_ids()).toEqual(['group:qq_client:123', 'server:survival'])
    expect(chart.props('option').series[0].links).toHaveLength(1)
    await filter.trigger('click')
    expect(node_ids()).toContain('group:qq_client:456')
    wrapper.unmount()
  })

  it('点群聊节点并取消所有关联后保存空列表', async () => {
    const wrapper = await open_panel()
    const chart = wrapper.getComponent({ name: 'VChart' })
    const series = chart.props('option').series[0]
    expect(series.links[0]).toMatchObject({
      source: 'group:qq_client:123',
      target: 'server:survival',
    })
    chart.vm.$emit('click', { dataType: 'node', data: series.data[0] })
    await flushPromises()
    expect(wrapper.get('aside h2').text()).toBe('生存群')
    expect(wrapper.get('aside').text()).toContain('group_servers.fields.receive_game_chat')
    wrapper.getComponent(Select).vm.$emit('update:modelValue', 'selected')
    await flushPromises()
    const checkbox = wrapper.get('aside [role=checkbox]')
    expect(checkbox.attributes('aria-checked')).toBe('true')
    chart.vm.$emit('click', { dataType: 'node', data: series.data[1] })
    await flushPromises()
    expect(checkbox.attributes('aria-checked')).toBe('false')
    const save_button = wrapper
      .findAll('aside button')
      .find((button) => button.text() === 'config_view.save_changes')
    await save_button.trigger('click')
    expect(http.put).toHaveBeenCalledWith('/api/config/group-servers/groups', {
      id: 'qq_client:123',
      revision: 4,
      settings: { server_ids: [] },
    })
    wrapper.unmount()
  })

  it('在画布上添加服务器关联，并在保存后继续显示原节点', async () => {
    const creative = { id: 'creative', name: '创造服', online: true, settings: {} }
    const new_topology = { ...topology, servers: [...topology.servers, creative] }
    vi.mocked(http.get).mockResolvedValue(new_topology)
    vi.mocked(http.put).mockResolvedValue({
      ...new_topology,
      revision: 5,
      groups: [
        {
          ...topology.groups[0],
          settings: { server_ids: ['survival', 'creative'] },
        },
      ],
    })
    const wrapper = await open_panel()
    const chart = wrapper.getComponent({ name: 'VChart' })
    const series = chart.props('option').series[0]
    const [group, , target] = series.data
    chart.vm.$emit('click', { dataType: 'node', data: group })
    await flushPromises()

    const pick_button = wrapper
      .findAll('aside button')
      .find((button) => button.text() === 'group_servers.pick_on_graph')
    await pick_button.trigger('click')
    chart.vm.$emit('click', { dataType: 'edge', data: series.links[0] })
    chart.vm.$emit('click', { dataType: 'node', data: group })
    chart.vm.$emit('click', { dataType: 'node', data: target })
    await flushPromises()

    expect(wrapper.get('aside h2').text()).toBe('生存群')
    expect(
      wrapper
        .findAll('aside [role=checkbox]')
        .map((checkbox) => checkbox.attributes('aria-checked')),
    ).toEqual(['true', 'true'])

    await pick_button.trigger('click')
    const save_button = wrapper
      .findAll('aside button')
      .find((button) => button.text() === 'config_view.save_changes')
    await save_button.trigger('click')
    await flushPromises()
    expect(http.put).toHaveBeenCalledWith('/api/config/group-servers/groups', {
      id: 'qq_client:123',
      revision: 4,
      settings: { server_ids: ['survival', 'creative'] },
    })
    expect(wrapper.get('aside h2').text()).toBe('生存群')
    expect(wrapper.find('aside [aria-pressed="true"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('总览标记已保存和草稿，清除前要求确认且失败时保留修改', async () => {
    vi.mocked(http.get).mockResolvedValue({
      ...topology,
      servers: [{ ...topology.servers[0], settings: { broadcast_player: true } }],
    })
    vi.mocked(http.post)
      .mockRejectedValueOnce(new Error('写入失败'))
      .mockResolvedValueOnce({ ...topology, revision: 5 })
    const wrapper = await open_panel()
    const chart = wrapper.getComponent({ name: 'VChart' })
    const [group, server] = chart.props('option').series[0].data
    chart.vm.$emit('click', { dataType: 'node', data: group })
    await flushPromises()
    wrapper.findAllComponents(Select)[1].vm.$emit('update:modelValue', 'false')
    await flushPromises()
    expect(wrapper.get('aside').text()).toContain('group_servers.unsaved_change')
    expect(
      chart.props('option').series[0].data.every((node) => node.label.formatter.endsWith('*')),
    ).toBe(true)

    chart.vm.$emit('click', { dataType: 'node', data: server })
    await flushPromises()
    expect(wrapper.get('aside').text()).toContain('group_servers.saved_override')

    const button = (text) => wrapper.findAll('button').find((element) => element.text() === text)
    await button('group_servers.overview_button 2').trigger('click')
    const overview = wrapper.get('section[aria-label="group_servers.overview"]')
    expect(overview.findAll('li').map((item) => item.text())).toEqual([
      expect.stringContaining('group_servers.unsaved_change'),
      expect.stringContaining('group_servers.saved_override'),
    ])
    expect(overview.text()).toContain('group_servers.fields.receive_game_chat')
    expect(overview.text()).toContain('group_servers.fields.broadcast_player')
    await button('group_servers.reset_all').trigger('click')
    expect(http.post).not.toHaveBeenCalled()

    const confirm = wrapper.get('[role=dialog] button')
    await confirm.trigger('click')
    await flushPromises()
    expect(overview.findAll('li')).toHaveLength(2)
    await confirm.trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenLastCalledWith('/api/config/group-servers/reset', { revision: 4 })
    expect(overview.text()).toContain('group_servers.overview_empty')
    expect(wrapper.find('[role=dialog]').exists()).toBe(false)
    await wrapper.get('button[aria-label="group_servers.back_to_graph"]').trigger('click')
    expect(
      chart.props('option').series[0].data.every((node) => !node.label.formatter.endsWith('*')),
    ).toBe(true)
    wrapper.unmount()
  })

  it('点服务器节点时显示服务器的独立规则', async () => {
    const wrapper = await open_panel()
    const chart = wrapper.getComponent({ name: 'VChart' })
    const [, server] = chart.props('option').series[0].data
    chart.vm.$emit('click', { dataType: 'node', data: server })
    await flushPromises()
    expect(wrapper.get('aside h2').text()).toBe('生存服')
    expect(wrapper.get('aside').text()).toContain('group_servers.fields.broadcast_player')
    wrapper.unmount()
  })
})
