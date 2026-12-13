<script setup>
import { ref, watch } from 'vue'
import ConfigGroupNav from '@/components/config/ConfigGroupNav.vue'

const props = defineProps({
  items: { type: Array, required: true },
  changedIds: { type: Set, default: () => new Set() },
  changedKeys: { type: Set, default: () => new Set() },
})
const model = defineModel({ type: String, default: '' })
const scroll_area = ref(null)
const active_id = ref('')

function set_active(id) {
  active_id.value = id
  model.value = id
}

function scroll_content_top() {
  const container = scroll_area.value
  const inset = parseFloat(getComputedStyle(container).paddingTop)
  return container.getBoundingClientRect().top + container.clientTop + inset
}

function jump_to(id) {
  const index = props.items.findIndex((item) => item.id === id)
  const section = scroll_area.value?.children[index]
  if (!section) return
  scroll_area.value.scrollTop += section.getBoundingClientRect().top - scroll_content_top()
  set_active(id)
}

function sync_visible_card() {
  const top = scroll_content_top()
  let visible_id = props.items[0]?.id || ''
  for (const [index, section] of Array.from(scroll_area.value.children).entries()) {
    if (section.getBoundingClientRect().top > top + 1) break
    visible_id = props.items[index].id
  }
  if (visible_id !== active_id.value) set_active(visible_id)
}

watch(
  [scroll_area, model, () => props.items],
  () => {
    if (!scroll_area.value || !props.items.length) return
    const target = props.items.find((item) => item.id === model.value || item.name === model.value)
    const id = target?.id || props.items[0].id
    if (id !== active_id.value || model.value !== id) jump_to(id)
  },
  { flush: 'post' },
)
</script>

<template>
  <div class="config-layout">
    <ConfigGroupNav
      v-if="items.length"
      :items="items"
      :active-id="active_id"
      :changed-ids="changedIds"
      :changed-keys="changedKeys"
      @select="jump_to"
    />
    <div ref="scroll_area" class="config-cards config-scroll" @scroll.passive="sync_visible_card">
      <div v-for="item in items" :key="item.id" class="config-card">
        <slot :item="item" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.config-layout {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr);
  gap: var(--space-5);
  flex: 1;
  min-height: 0;
  align-items: start;
}

.config-cards {
  grid-column: -2;
  align-self: stretch;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.config-card + .config-card {
  margin-top: var(--space-4);
}

/* Allow the final card to scroll to the same position as the other cards. */
.config-card:last-child {
  min-height: 100%;
}

@media (max-width: 900px) {
  .config-layout {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto minmax(0, 1fr);
    gap: var(--space-3);
  }

  .config-cards {
    grid-row: 2;
  }
}
</style>
