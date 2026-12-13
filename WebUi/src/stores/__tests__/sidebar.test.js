import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { SIDEBAR_ITEMS, default_sidebar_config } from '@/utils/sidebar'
import { SIDEBAR_STORAGE_KEY, useSidebarStore } from '@/stores/sidebar'

function stored_config() {
  return JSON.parse(localStorage.getItem(SIDEBAR_STORAGE_KEY))
}

describe('sidebar store 顺序与隐藏配置', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
  })

  it('默认按定义顺序展示全部导航项', () => {
    const store = useSidebarStore()
    expect(store.config).toEqual(default_sidebar_config())
    expect(store.visible_items.map((item) => item.id)).toEqual(SIDEBAR_ITEMS.map((item) => item.id))
  })

  it('上移 / 下移会交换顺序并持久化，越界保持原样', () => {
    const store = useSidebarStore()
    store.move('statistics', -1)
    expect(store.config.order.slice(0, 3)).toEqual(['dashboard', 'statistics', 'servers'])
    expect(stored_config().order.slice(0, 3)).toEqual(['dashboard', 'statistics', 'servers'])

    store.move('dashboard', -1)
    expect(store.config.order[0]).toBe('dashboard')

    store.move('users', 1)
    expect(store.config.order.at(-1)).toBe('users')
  })

  it('隐藏项从可见列表移除，重新显示后恢复原位置', () => {
    const store = useSidebarStore()
    store.move('logs', -1)
    store.set_visible('logs', false)

    expect(store.visible_items.map((item) => item.id)).not.toContain('logs')
    expect(stored_config().hidden).toEqual(['logs'])

    store.set_visible('logs', true)
    expect(store.visible_items.map((item) => item.id)).toContain('logs')
    expect(store.config.order.indexOf('logs')).toBe(4)
    expect(stored_config().hidden).toEqual([])
  })

  it('apply_config 丢弃未知 id 并追加缺失的新导航项', () => {
    const store = useSidebarStore()
    store.apply_config({
      order: ['logs', 'unknown_page', 'dashboard', 'logs'],
      hidden: ['unknown_page', 'players', 'players'],
    })

    expect(store.config.order.slice(0, 2)).toEqual(['logs', 'dashboard'])
    expect(store.config.order).toHaveLength(SIDEBAR_ITEMS.length)
    expect(store.config.order).toContain('extensions')
    expect(store.config.hidden).toEqual(['players'])
  })

  it('reset 恢复默认顺序并显示全部导航项', () => {
    const store = useSidebarStore()
    store.move('adapters', -1)
    store.set_visible('plugins', false)

    store.reset()

    expect(store.config).toEqual(default_sidebar_config())
    expect(store.visible_items).toHaveLength(SIDEBAR_ITEMS.length)
    expect(stored_config()).toEqual(default_sidebar_config())
  })

  it('持久化内容损坏时回落到默认配置', () => {
    localStorage.setItem(SIDEBAR_STORAGE_KEY, '{not json')
    const store = useSidebarStore()
    expect(store.config).toEqual(default_sidebar_config())
  })
})
