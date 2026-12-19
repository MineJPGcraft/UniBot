<script setup>
import { computed, useId } from 'vue'
import { Icon } from '@iconify/vue'
import { useI18n } from 'vue-i18n'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import Input from '@/components/ui/Input.vue'
import Switch from '@/components/ui/Switch.vue'
import MessageValueEditor from '@/components/config/MessageValueEditor.vue'
import { ALL_SERVERS } from '@/components/config/use_custom_commands'

const PLACEHOLDERS = ['server', 'response']

const command = defineModel({ type: Object, required: true })
defineProps({
  serverOptions: { type: String, required: true },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['remove'])

const { t } = useI18n()
const field_id = useId()

const is_all_servers = computed({
  get: () => command.value.action.server === ALL_SERVERS,
  set: (enabled) => {
    if (enabled) {
      command.value.action.server = ALL_SERVERS
    } else if (command.value.action.server === ALL_SERVERS) {
      command.value.action.server = ''
    }
  },
})

const remove_label = computed(() =>
  t('custom_commands.remove_command', {
    name: command.value.name || t('custom_commands.new_command'),
  }),
)

const server_label = computed(() => {
  if (is_all_servers.value) return t('custom_commands.all_servers')
  return command.value.action.server || t('custom_commands.missing_server')
})
</script>

<template>
  <section class="card command-card" :aria-label="command.name || t('custom_commands.new_command')">
    <header class="card-header command-header">
      <div class="command-heading">
        <h2 class="card-title">{{ command.name || t('custom_commands.new_command') }}</h2>
        <span class="form-hint">{{ server_label }}</span>
      </div>
      <div class="command-header-actions">
        <Badge :variant="command.enabled ? 'success' : 'neutral'">
          {{ t(command.enabled ? 'common.enabled' : 'common.disabled') }}
        </Badge>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          icon-only
          class="remove-command"
          :disabled="disabled"
          :aria-label="remove_label"
          :title="remove_label"
          @click="emit('remove')"
        >
          <Icon icon="lucide:trash-2" width="16" />
        </Button>
      </div>
    </header>

    <div class="card-body command-body">
      <div class="command-section">
        <h3 class="section-title">{{ t('custom_commands.trigger_section') }}</h3>
        <div class="form-row">
          <label class="form-label" :for="field_id + '-name'">
            {{ t('custom_commands.name') }}
          </label>
          <Input
            :id="field_id + '-name'"
            v-model="command.name"
            placeholder="online"
            pattern="[a-z0-9_]{1,40}"
            :title="t('custom_commands.name_hint')"
            :disabled="disabled"
            :aria-describedby="field_id + '-name-hint'"
            required
          />
          <p :id="field_id + '-name-hint'" class="form-hint">
            {{ t('custom_commands.name_hint') }}
          </p>
        </div>
        <div class="form-row">
          <label class="form-label" :for="field_id + '-description'">
            {{ t('custom_commands.command_description') }}
          </label>
          <Input
            :id="field_id + '-description'"
            v-model="command.description"
            maxlength="200"
            :disabled="disabled"
            :aria-describedby="field_id + '-description-hint'"
          />
          <p :id="field_id + '-description-hint'" class="form-hint">
            {{ t('custom_commands.command_description_hint') }}
          </p>
        </div>
        <div class="switch-grid">
          <div class="switch-row">
            <Switch
              :id="field_id + '-enabled'"
              v-model="command.enabled"
              :disabled="disabled"
              :aria-describedby="field_id + '-enabled-hint'"
            />
            <div class="switch-text">
              <label class="form-label switch-label" :for="field_id + '-enabled'">
                {{ t('custom_commands.enabled') }}
              </label>
              <p :id="field_id + '-enabled-hint'" class="form-hint">
                {{ t('custom_commands.enabled_hint') }}
              </p>
            </div>
          </div>
          <div class="switch-row">
            <Switch
              :id="field_id + '-admin'"
              v-model="command.admin_only"
              :disabled="disabled"
              :aria-describedby="field_id + '-admin-hint'"
            />
            <div class="switch-text">
              <label class="form-label switch-label" :for="field_id + '-admin'">
                {{ t('custom_commands.admin_only') }}
              </label>
              <p :id="field_id + '-admin-hint'" class="form-hint">
                {{ t('custom_commands.admin_only_hint') }}
              </p>
            </div>
          </div>
        </div>
      </div>

      <hr class="section-divider" />

      <div class="command-section">
        <h3 class="section-title">{{ t('custom_commands.action_section') }}</h3>
        <div class="switch-row">
          <Switch
            :id="field_id + '-all-servers'"
            v-model="is_all_servers"
            :disabled="disabled"
            :aria-describedby="field_id + '-all-servers-hint'"
          />
          <div class="switch-text">
            <label class="form-label switch-label" :for="field_id + '-all-servers'">
              {{ t('custom_commands.all_servers') }}
            </label>
            <p :id="field_id + '-all-servers-hint'" class="form-hint">
              {{ t('custom_commands.all_servers_hint') }}
            </p>
          </div>
        </div>
        <div class="field-grid" :class="{ 'field-grid--single': is_all_servers }">
          <div v-if="!is_all_servers" class="form-row">
            <label class="form-label" :for="field_id + '-server'">
              {{ t('custom_commands.server') }}
            </label>
            <Input
              :id="field_id + '-server'"
              v-model="command.action.server"
              :list="serverOptions"
              placeholder="survival"
              :disabled="disabled"
              :aria-describedby="field_id + '-server-hint'"
              required
            />
            <p :id="field_id + '-server-hint'" class="form-hint">
              {{ t('custom_commands.server_hint') }}
            </p>
          </div>
          <div class="form-row">
            <label class="form-label" :for="field_id + '-command'">
              {{ t('custom_commands.command') }}
            </label>
            <Input
              :id="field_id + '-command'"
              v-model="command.action.command"
              class="mono-input"
              placeholder="list"
              :disabled="disabled"
              :aria-describedby="field_id + '-command-hint'"
              required
            />
            <p :id="field_id + '-command-hint'" class="form-hint">
              {{ t('custom_commands.command_hint') }}
            </p>
          </div>
        </div>
      </div>

      <hr class="section-divider" />

      <div class="command-section">
        <label class="form-label" :for="field_id + '-reply'">
          {{ t('custom_commands.reply') }}
        </label>
        <MessageValueEditor
          v-model="command.action.reply"
          class="reply-editor"
          :editor-id="field_id + '-reply'"
          :placeholders="PLACEHOLDERS"
          :placeholder-hint="t('custom_commands.reply_hint')"
          :disabled="disabled"
          :follow-raw-mode="false"
        />
      </div>
    </div>
  </section>
</template>

<style scoped>
.command-card {
  min-width: 0;
}

.command-header {
  flex-wrap: wrap;
  padding: var(--space-3) var(--space-4);
}

.command-heading {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.command-heading .card-title {
  overflow: hidden;
  font-size: var(--text-md);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.command-header-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.remove-command:hover:not(:disabled) {
  background: var(--danger-soft);
  color: var(--danger);
}

.command-body,
.command-section {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  min-width: 0;
}

.command-body {
  gap: var(--space-4);
}

.section-title {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
}

.section-divider {
  margin: 0;
  border: 0;
  border-top: 1px solid var(--border);
}

.switch-grid,
.field-grid {
  display: grid;
  gap: var(--space-3);
}

.switch-row {
  display: flex;
  align-items: flex-start;
  gap: var(--space-3);
  padding: var(--space-3);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface-sunken);
}

.switch-row :deep(.ui-switch) {
  margin-top: 2px;
}

.switch-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.switch-label {
  cursor: pointer;
}

.mono-input {
  font-family: var(--font-mono);
}

.reply-editor :deep(.value-surface) {
  min-height: 76px;
}

@media (min-width: 720px) {
  .switch-grid,
  .field-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .field-grid--single {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
