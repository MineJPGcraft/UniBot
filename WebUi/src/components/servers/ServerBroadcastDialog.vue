<script setup>
import { computed, ref, useId, watch } from 'vue'
import { Icon } from '@iconify/vue'
import { useI18n } from 'vue-i18n'
import Button from '@/components/ui/Button.vue'
import Checkbox from '@/components/ui/Checkbox.vue'
import Dialog from '@/components/ui/Dialog.vue'
import Textarea from '@/components/ui/Textarea.vue'
import { use_async_action } from '@/composables/use_async_action'
import { use_toast } from '@/composables/use_toast'
import { useServerStore } from '@/stores/server'

const props = defineProps({
  servers: {
    type: /** @type {import('vue').PropType<{ name: string }[]>} */ (Array),
    required: true,
  },
})
const { t } = useI18n()
const toast = use_toast()
const { broadcast_message } = useServerStore()
const { run, busy: broadcasting } = use_async_action()
const message_id = useId()
const open = ref(false)
const message = ref('')
const selected_servers = ref(new Set())
const targets = computed(() =>
  props.servers
    .filter((server) => selected_servers.value.has(server.name))
    .map((server) => server.name),
)

watch(open, (opened) => {
  if (opened) selected_servers.value = new Set(props.servers.map((server) => server.name))
})

function toggle_target(server_name, checked) {
  if (checked) selected_servers.value.add(server_name)
  else selected_servers.value.delete(server_name)
}

async function submit_broadcast() {
  const content = message.value.trim()
  if (!content) {
    toast.error(t('servers.servers_broadcast_empty'))
    return
  }
  if (!targets.value.length) {
    toast.error(t('servers.servers_broadcast_choose_targets'))
    return
  }
  const sent = await run(
    () => broadcast_message(content, targets.value),
    t('servers.servers_broadcast_failed'),
  )
  if (sent) {
    toast.success(t('servers.servers_broadcast_success'))
    message.value = ''
    open.value = false
  }
}
</script>

<template>
  <Dialog
    v-model="open"
    :title="t('servers.servers_broadcast_dialog_title')"
    :description="t('servers.servers_broadcast_dialog_description')"
    :confirm-text="t('servers.servers_broadcast_send')"
    :loading="broadcasting"
    @confirm="submit_broadcast"
  >
    <template #trigger>
      <Button variant="secondary" :disabled="!servers.length">
        <Icon icon="lucide:megaphone" width="15" />
        {{ t('servers.servers_broadcast_button') }}
      </Button>
    </template>

    <div class="broadcast-form">
      <fieldset class="form-row broadcast-field" :disabled="broadcasting">
        <legend class="form-label">{{ t('servers.servers_broadcast_targets') }}</legend>
        <div v-if="servers.length" class="broadcast-targets">
          <label v-for="server in servers" :key="server.name" class="broadcast-target">
            <Checkbox
              :model-value="selected_servers.has(server.name)"
              :disabled="broadcasting"
              @update:model-value="toggle_target(server.name, $event)"
            />
            <span>{{ server.name }}</span>
          </label>
        </div>
        <p v-else class="form-hint">{{ t('servers.servers_broadcast_choose_targets') }}</p>
      </fieldset>
      <div class="form-row">
        <label :for="message_id" class="form-label">
          {{ t('servers.servers_broadcast_message_label') }}
        </label>
        <Textarea
          :id="message_id"
          v-model="message"
          :disabled="broadcasting"
          :placeholder="t('servers.servers_broadcast_message_placeholder')"
          :rows="4"
        />
      </div>
    </div>
  </Dialog>
</template>

<style scoped>
.broadcast-form {
  display: grid;
  gap: var(--space-4);
}
.broadcast-field {
  min-width: 0;
  padding: 0;
  border: 0;
}
.broadcast-field legend {
  margin-bottom: var(--space-2);
  padding: 0;
}
.broadcast-targets {
  display: grid;
  max-height: 12rem;
  overflow-y: auto;
  scrollbar-width: thin;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface-sunken);
}
.broadcast-target {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  color: var(--text-secondary);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}
.broadcast-target + .broadcast-target {
  border-top: 1px solid var(--border);
}
.broadcast-field:enabled .broadcast-target {
  cursor: pointer;
}
.broadcast-field:enabled .broadcast-target:hover,
.broadcast-target:focus-within {
  background: var(--hover);
}
</style>
