<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, useId } from 'vue'
import { X, LoaderCircle } from 'lucide-vue-next'

const props = withDefaults(defineProps<{
  title: string
  subtitle?: string
  size?: 'sm' | 'md' | 'lg' | 'xl'
  drawer?: boolean
  submit?: string
  cancel?: string
  pending?: boolean
  disabled?: boolean
  danger?: boolean
  error?: string
  staticBackdrop?: boolean
}>(), {size: 'md'})

const emit = defineEmits<{close: []; submit: []}>()
const label = useId()
const dialog = ref<HTMLDialogElement>()
const content = ref<HTMLElement>()
let outerPress = false

function close() {
  if (!props.pending) emit('close')
}

function press(e: PointerEvent) {
  outerPress = e.target === dialog.value
}

function backdrop(e: MouseEvent) {
  if (!props.staticBackdrop && outerPress && e.target === dialog.value) close()
}

onMounted(async () => {
  await nextTick()
  dialog.value?.showModal()
  const first = content.value?.querySelector<HTMLElement>('[autofocus]')
  if (first) first.focus()
})
onBeforeUnmount(() => dialog.value?.close())
defineExpose({content})
</script>

<template>
  <Teleport to="body">
    <dialog
      ref="dialog"
      class="modal"
      :class="[size, {drawer}]"
      :aria-labelledby="label"
      @cancel.prevent="close"
      @pointerdown="press"
      @click="backdrop"
    >
      <div class="layer">
        <header>
          <div class="shrink">
            <h2 :id="label">{{ title }}</h2>
            <p v-if="subtitle">{{ subtitle }}</p>
          </div>
          <div class="actions">
            <slot name="extra" />
            <button type="button" class="btn-icon" aria-label="关闭" :disabled="pending" @click="close">
              <X :size="19" />
            </button>
          </div>
        </header>
        <form v-if="submit" class="inner" @submit.prevent="!pending && !disabled && emit('submit')">
          <section ref="content" class="body">
            <slot />
          </section>
          <div v-if="error" role="alert" class="form-error">{{ error }}</div>
          <footer>
            <slot name="leading" />
            <span class="grow" />
            <button type="button" class="btn" :disabled="pending" @click="close">{{ cancel || '取消' }}</button>
            <button type="submit" :class="danger ? 'btn-danger' : 'btn-primary'" :disabled="pending || disabled">
              <LoaderCircle v-if="pending" class="busy" :size="16" />
              {{ submit }}
            </button>
          </footer>
        </form>
        <template v-else>
          <section ref="content" class="body">
            <slot />
          </section>
          <div v-if="error" role="alert" class="form-error">{{ error }}</div>
          <footer v-if="$slots.actions"><slot name="actions" /></footer>
        </template>
      </div>
    </dialog>
  </Teleport>
</template>

<style scoped>
.modal {
  margin: auto;
  padding: 0;
  border: 0;
  inset: 0;
  color: var(--ink);
  border-radius: 14px;
  width: min(var(--w), 96vw);
  max-width: calc(100vw - 24px);
  max-height: calc(100dvh - 36px);
  overflow: hidden;
  background: white;
  box-shadow: 0 20px 70px rgb(15 44 58 / 24%);
}
.sm { --w: 430px }
.md { --w: 580px }
.lg { --w: 820px }
.xl { --w: 1100px }
.modal::backdrop { background: rgb(11 33 45 / 36%) }
.modal[open] { animation: pop .16s ease-out }
.layer, .inner {
  display: flex;
  flex-direction: column;
  min-height: 0;
  max-height: inherit;
}
.modal.drawer {
  width: min(var(--w), 100vw);
  max-width: 100vw;
  inset: 0 0 0 auto;
  margin: 0;
  border-radius: 0;
  max-height: 100dvh;
  height: 100dvh;
}
.modal.drawer[open] { animation: slide .19s ease-out }
.drawer .layer { height: 100% }
.drawer .inner { flex: 1 }
header, footer {
  padding: 17px 23px;
  display: flex;
  align-items: center;
  gap: 9px;
  background: white;
}
header {
  justify-content: space-between;
  border-bottom: 1px solid var(--rule);
  padding-right: 15px;
}
header h2 { overflow-wrap: anywhere }
header p {
  margin-top: 4px;
  font-size: 13px;
  color: var(--quiet);
}
footer {
  border-top: 1px solid var(--line);
  justify-content: flex-end;
  flex-wrap: wrap;
}
.body {
  padding: var(--space);
  overflow-y: auto;
  overscroll-behavior: contain;
}
.drawer .body { flex: 1 }
.form-error {
  margin: 0 var(--space) 12px;
}
@keyframes pop {
  from { opacity: .5; transform: translateY(5px) }
}
@keyframes slide {
  from { transform: translateX(25px); opacity: .6 }
}
@media(max-width:560px) {
  .modal { border-radius: 10px }
  .modal.drawer { border-radius: 0 }
  header,footer { padding: 12px 14px }
}
</style>
