<script setup>
import { useI18n } from 'vue-i18n'
import Badge from '@/components/ui/Badge.vue'

defineProps({
  routes: { type: Object, required: true },
})
const { t } = useI18n()
const directions = [
  { label: 'group_servers.group_to_server', routes: ['group_chat', 'group_command'] },
  {
    label: 'group_servers.server_to_group',
    routes: ['game_chat', 'game_command', 'player_broadcast', 'server_broadcast'],
  },
]
const route_variants = {
  allowed: 'success',
  configuration_unavailable: 'danger',
  automatic: 'accent',
}
</script>

<template>
  <div class="link-details">
    <section v-for="direction in directions" :key="direction.label">
      <h3 class="form-label">{{ t(direction.label) }}</h3>
      <dl>
        <div v-for="route in direction.routes" :key="route" class="route">
          <dt>{{ t(`group_servers.routes.${route}`) }}</dt>
          <dd>
            <Badge :variant="route_variants[routes[route]] ?? 'neutral'">
              {{ t(`group_servers.decisions.${routes[route]}`) }}
            </Badge>
          </dd>
        </div>
      </dl>
    </section>
  </div>
</template>

<style scoped>
.link-details {
  display: grid;
  gap: var(--space-4);
}
.link-details section + section {
  padding-top: var(--space-4);
  border-top: 1px solid var(--border);
}
.link-details h3 {
  margin-bottom: var(--space-2);
  font-weight: 600;
}
.route {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: var(--space-2);
  padding-block: var(--space-2);
  color: var(--text-secondary);
  font-size: var(--text-sm);
}
</style>
