/**
 * 侧边栏配置 Store：导航顺序与隐藏状态
 *
 * 配置持久化在 localStorage（key：`unibot_sidebar`），
 * 仅保存导航项 id，页面定义变化时由 `normalize_sidebar_config` 自动对齐。
 */
import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  default_sidebar_config,
  normalize_sidebar_config,
  ordered_sidebar_items,
} from '@/utils/sidebar'

export const SIDEBAR_STORAGE_KEY = 'unibot_sidebar'

function load_config() {
  try {
    const saved = localStorage.getItem(SIDEBAR_STORAGE_KEY)
    return saved ? normalize_sidebar_config(JSON.parse(saved)) : default_sidebar_config()
  } catch {
    return default_sidebar_config()
  }
}

export const useSidebarStore = defineStore('sidebar', () => {
  const config = ref(load_config())

  /** 全部导航项（按配置顺序） */
  const items = computed(() => ordered_sidebar_items(config.value))

  /** 未隐藏的导航项（按配置顺序） */
  const visible_items = computed(() =>
    items.value.filter((item) => !config.value.hidden.includes(item.id)),
  )

  function persist() {
    localStorage.setItem(SIDEBAR_STORAGE_KEY, JSON.stringify(config.value))
  }

  /** 应用一份完整配置（顺序 + 隐藏列表），归一化后持久化 */
  function apply_config(next) {
    config.value = normalize_sidebar_config(next)
    persist()
  }

  /** 相对当前位置移动一项（offset 为 -1 上移 / 1 下移），越界忽略 */
  function move(id, offset) {
    const order = [...config.value.order]
    const index = order.indexOf(id)
    const target = index + offset
    if (index < 0 || target < 0 || target >= order.length) return
    ;[order[index], order[target]] = [order[target], order[index]]
    apply_config({ order, hidden: config.value.hidden })
  }

  /** 显示 / 隐藏某一项 */
  function set_visible(id, visible) {
    const hidden = config.value.hidden.filter((item_id) => item_id !== id)
    if (!visible) hidden.push(id)
    apply_config({ order: config.value.order, hidden })
  }

  /** 恢复默认顺序并显示全部导航项 */
  function reset() {
    config.value = default_sidebar_config()
    persist()
  }

  return { config, items, visible_items, apply_config, move, set_visible, reset }
})
