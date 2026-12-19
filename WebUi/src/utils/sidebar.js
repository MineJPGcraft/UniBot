/**
 * 纯函数工具：侧边栏导航项定义与配置归一化
 *
 * 导航项 id 是持久化配置（localStorage）的稳定标识：
 * 顺序调整 / 隐藏只记录 id，新增页面时自动追加到末尾，删除页面时自动丢弃。
 */

/** 侧边栏主导航项（`settings` 固定在底部，不参与编辑） */
export const SIDEBAR_ITEMS = [
  {
    id: 'dashboard',
    path: '/',
    label_key: 'nav.dashboard',
    icon: 'lucide:layout-dashboard',
    admin_only: false,
  },
  {
    id: 'servers',
    path: '/servers',
    label_key: 'layout.sidebar_nav_servers',
    icon: 'lucide:server',
    admin_only: false,
  },
  {
    id: 'statistics',
    path: '/statistics',
    label_key: 'layout.sidebar_nav_statistics',
    icon: 'lucide:chart-column',
    admin_only: false,
  },
  {
    id: 'players',
    path: '/players',
    label_key: 'layout.sidebar_nav_players',
    icon: 'lucide:users',
    admin_only: false,
  },
  {
    id: 'config',
    path: '/config',
    label_key: 'layout.sidebar_nav_config',
    icon: 'lucide:settings-2',
    admin_only: true,
  },
  {
    id: 'logs',
    path: '/logs',
    label_key: 'layout.sidebar_nav_logs',
    icon: 'lucide:scroll-text',
    admin_only: false,
  },
  {
    id: 'plugins',
    path: '/plugins',
    label_key: 'layout.sidebar_nav_plugins',
    icon: 'lucide:puzzle',
    admin_only: false,
  },
  {
    id: 'extensions',
    path: '/extensions',
    label_key: 'layout.sidebar_nav_extensions',
    icon: 'lucide:package',
    admin_only: false,
  },
  {
    id: 'adapters',
    path: '/adapters',
    label_key: 'layout.sidebar_nav_adapters',
    icon: 'lucide:unplug',
    admin_only: false,
  },
  {
    id: 'users',
    path: '/users',
    label_key: 'layout.sidebar_nav_users',
    icon: 'lucide:shield-check',
    admin_only: true,
  },
]

/** 默认配置：按定义顺序展示全部导航项 */
export function default_sidebar_config() {
  return { order: SIDEBAR_ITEMS.map((item) => item.id), hidden: [] }
}

/**
 * 归一化持久化配置：丢弃未知 id 与重复项，并把新增导航项追加到末尾。
 * 损坏或缺少字段的输入一律回落到默认值。
 */
export function normalize_sidebar_config(raw) {
  const known_ids = new Set(SIDEBAR_ITEMS.map((item) => item.id))
  const order = []
  if (Array.isArray(raw?.order)) {
    for (const id of raw.order) {
      if (known_ids.has(id) && !order.includes(id)) order.push(id)
    }
  }
  for (const item of SIDEBAR_ITEMS) {
    if (!order.includes(item.id)) order.push(item.id)
  }

  const hidden = []
  if (Array.isArray(raw?.hidden)) {
    for (const id of raw.hidden) {
      if (known_ids.has(id) && !hidden.includes(id)) hidden.push(id)
    }
  }
  return { order, hidden }
}

/** 按配置顺序展开导航项（配置需先归一化） */
export function ordered_sidebar_items(config) {
  const by_id = new Map(SIDEBAR_ITEMS.map((item) => [item.id, item]))
  return config.order.map((id) => by_id.get(id)).filter(Boolean)
}

/**
 * 拖拽排序：把 `from_id` 移动到 `to_id` 所在的位置并返回新数组。
 * id 不存在或位置未变化时原样返回（引用不变，便于调用方跳过更新）。
 */
export function move_sidebar_item(order, from_id, to_id) {
  const from_index = order.indexOf(from_id)
  const to_index = order.indexOf(to_id)
  if (from_index < 0 || to_index < 0 || from_index === to_index) return order

  const next = [...order]
  const [moved] = next.splice(from_index, 1)
  next.splice(to_index, 0, moved)
  return next
}
