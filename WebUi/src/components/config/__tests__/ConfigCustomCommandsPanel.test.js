import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import ConfigCustomCommandsPanel from '@/components/config/ConfigCustomCommandsPanel.vue'
import { http } from '@/utils/http'

vi.mock('@/utils/http', () => ({ http: { get: vi.fn(), post: vi.fn(), put: vi.fn() } }))
vi.mock('@/composables/use_toast', () => ({ use_toast: () => ({ success: vi.fn() }) }))
vi.mock('vue-i18n', () => ({ useI18n: () => ({ t: (key) => key }) }))

function find_button(wrapper, text) {
  return wrapper.findAll('button').find((button) => button.text().includes(text))
}

beforeEach(() => {
  vi.clearAllMocks()
})

it('以指令列表和编辑卡片管理指令，插入占位符并保存配置', async () => {
  http.get.mockResolvedValue({
    revision: 2,
    load_failed: false,
    commands: [],
    server_ids: ['survival'],
  })
  const wrapper = mount(ConfigCustomCommandsPanel, { global: { stubs: { Icon: true } } })
  await flushPromises()
  expect(wrapper.text()).toContain('custom_commands.empty')

  await find_button(wrapper, 'custom_commands.add').trigger('click')
  expect(wrapper.get('datalist option').element.value).toBe('survival')
  expect(wrapper.get('.command-list').exists()).toBe(true)
  expect(wrapper.findAll('[role=switch]').map((item) => item.attributes('aria-checked'))).toEqual([
    'true',
    'true',
    'false',
  ])

  await wrapper.get('input[id$="-name"]').setValue('online')
  await wrapper.get('input[id$="-description"]').setValue('Show online players')
  await wrapper.get('input[id$="-server"]').setValue('survival')
  await wrapper.get('input[id$="-command"]').setValue('list')
  const surface = wrapper.get('.value-surface')
  expect(surface.findAll('[data-placeholder]').map((item) => item.text())).toEqual(['{response}'])
  expect(surface.get('[data-placeholder="response"]').attributes('draggable')).toBe('true')
  const palette = wrapper.findAll('.ph-tag--palette')
  expect(palette.map((item) => item.attributes('draggable'))).toEqual(['true', 'true'])

  const transfer = {
    setData: vi.fn(),
    setDragImage: vi.fn(),
    effectAllowed: '',
    dropEffect: '',
  }
  const drag_source = palette.find((item) => item.text().includes('{server}'))
  const drag_start = new Event('dragstart', { bubbles: true, cancelable: true })
  Object.defineProperty(drag_start, 'dataTransfer', { value: transfer })
  drag_source.element.dispatchEvent(drag_start)
  document.caretPositionFromPoint = vi.fn(() => ({
    offsetNode: surface.element,
    offset: 1,
  }))
  const drop = new Event('drop', { bubbles: true, cancelable: true })
  Object.defineProperty(drop, 'clientX', { value: 0 })
  Object.defineProperty(drop, 'clientY', { value: 0 })
  Object.defineProperty(drop, 'dataTransfer', { value: transfer })
  surface.element.dispatchEvent(drop)
  delete document.caretPositionFromPoint
  await flushPromises()
  expect(surface.text()).toBe('{response}{server}')
  await wrapper.findAll('[role=switch]')[1].trigger('click')
  await flushPromises()

  const commands = [
    {
      name: 'online',
      description: 'Show online players',
      enabled: true,
      admin_only: false,
      action: {
        type: 'minecraft_command',
        server: 'survival',
        command: 'list',
        reply: '{response}{server}',
      },
    },
  ]
  http.put.mockResolvedValue({ revision: 3, load_failed: false, commands })
  await find_button(wrapper, 'config_view.save_changes').trigger('click')
  await flushPromises()
  expect(http.put).toHaveBeenCalledWith('/api/config/custom-commands', {
    revision: 2,
    commands,
  })
  expect(find_button(wrapper, 'config_view.save_changes').element.disabled).toBe(true)

  await wrapper.get('button[title="custom_commands.remove_command"]').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('custom_commands.empty')
  wrapper.unmount()
})

it('可切换为向全部服务器发送指令', async () => {
  const initial = [
    {
      name: 'online',
      enabled: true,
      admin_only: true,
      action: {
        type: 'minecraft_command',
        server: 'survival',
        command: 'list',
        reply: '{response}',
      },
    },
  ]
  http.get.mockResolvedValue({
    revision: 2,
    load_failed: false,
    commands: initial,
    server_ids: ['survival'],
  })
  const wrapper = mount(ConfigCustomCommandsPanel, { global: { stubs: { Icon: true } } })
  await flushPromises()
  expect(wrapper.get('.command-item-server').text()).toBe('survival')
  const all_servers_switch = wrapper.findAll('[role=switch]')[2]
  expect(all_servers_switch.attributes('aria-checked')).toBe('false')

  await all_servers_switch.trigger('click')
  await flushPromises()
  expect(wrapper.find('input[id$="-server"]').exists()).toBe(false)
  expect(wrapper.get('.command-item-server').text()).toBe('custom_commands.all_servers')
  expect(wrapper.get('.command-heading .form-hint').text()).toBe('custom_commands.all_servers')

  const commands = [{ ...initial[0], action: { ...initial[0].action, server: '*' } }]
  http.put.mockResolvedValue({ revision: 3, load_failed: false, commands })
  await find_button(wrapper, 'config_view.save_changes').trigger('click')
  await flushPromises()
  expect(http.put).toHaveBeenCalledWith('/api/config/custom-commands', {
    revision: 2,
    commands,
  })
  wrapper.unmount()
})

it('校验失败时显示字段错误信息', async () => {
  http.get.mockResolvedValue({
    revision: 2,
    load_failed: false,
    commands: [],
    server_ids: ['survival'],
  })
  const wrapper = mount(ConfigCustomCommandsPanel, { global: { stubs: { Icon: true } } })
  await flushPromises()
  await find_button(wrapper, 'custom_commands.add').trigger('click')
  await wrapper.get('input[id$="-name"]').setValue('online')
  await wrapper.get('input[id$="-server"]').setValue('survival')
  await wrapper.get('input[id$="-command"]').setValue('list')
  const error = Object.assign(
    new Error('[{"loc":["body","commands",0,"action","reply"],"msg":"bad"}]'),
    {
      code: 422,
    },
  )
  http.put.mockRejectedValue(error)
  await find_button(wrapper, 'config_view.save_changes').trigger('click')
  await flushPromises()
  expect(wrapper.get('[role=alert]').text()).toBe('custom_commands.invalid_field')
  wrapper.unmount()
})
