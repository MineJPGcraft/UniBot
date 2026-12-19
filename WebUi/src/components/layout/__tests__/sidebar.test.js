import { beforeEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import i18n from '@/i18n'
import Sidebar from '@/components/layout/Sidebar.vue'
import { useAuthStore } from '@/stores/auth'
import { useSidebarStore } from '@/stores/sidebar'

const RouterLinkStub = {
  props: ['to'],
  template: '<a :href="to"><slot /></a>',
}

function mount_sidebar() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth_store = useAuthStore()
  auth_store.user = { role: 'admin' }
  const wrapper = mount(Sidebar, {
    global: {
      plugins: [pinia, i18n],
      stubs: { RouterLink: RouterLinkStub, Icon: true },
    },
  })
  return { wrapper, sidebar_store: useSidebarStore() }
}

function nav_paths(wrapper) {
  return wrapper.findAll('.sidebar-nav .nav-item').map((item) => item.attributes('href'))
}

describe('Sidebar 导航配置', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('按保存的顺序渲染导航项', async () => {
    const { wrapper, sidebar_store } = mount_sidebar()
    sidebar_store.apply_config({ order: ['logs', 'dashboard'], hidden: [] })
    await nextTick()

    expect(nav_paths(wrapper).slice(0, 4)).toEqual(['/logs', '/', '/servers', '/statistics'])
  })

  it('隐藏项不出现在侧边栏中', async () => {
    const { wrapper, sidebar_store } = mount_sidebar()
    sidebar_store.set_visible('plugins', false)
    await nextTick()

    expect(nav_paths(wrapper)).not.toContain('/plugins')
  })
})
