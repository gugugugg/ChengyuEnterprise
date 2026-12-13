<script setup lang="ts">
import { ref } from 'vue'
import { Search, X } from 'lucide-vue-next'

const value = defineModel<string>({ required: true })
const emit = defineEmits<{submit: []; clear: []}>()
const field = ref<HTMLInputElement>()
defineProps<{placeholder: string; shortcut?: string; autofocus?: boolean}>()

function clear() {
  value.value = ''
  field.value?.focus()
  emit('clear')
}

function focus() {
  field.value?.focus()
  field.value?.select()
}

defineExpose({focus})
</script>

<template>
  <div class="search-input">
    <Search :size="17" />
    <input
      ref="field"
      v-model="value"
      type="text"
      enterkeyhint="search"
      :aria-label="placeholder"
      :placeholder="placeholder"
      :autofocus="autofocus"
      autocomplete="off"
      @keydown.enter="e => {
        if (!e.isComposing) {
          e.preventDefault()
          emit('submit')
        }
      }"
    />
    <button v-if="value" type="button" class="btn-icon small" aria-label="清空搜索" @click="clear">
      <X :size="15" />
    </button>
    <kbd v-else-if="shortcut">{{ shortcut }}</kbd>
  </div>
</template>

<style scoped>
.search-input {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  padding: 0 9px 0 12px;
  border: 1px solid var(--field);
  color: var(--quiet);
  background: white;
  border-radius: var(--small);
}
.search-input:focus-within {
  border-color: var(--focus);
  color: var(--port);
  box-shadow: 0 0 0 3px rgb(12 119 146 / 12%);
}
.search-input input[type=text] {
  flex: 1;
  min-height: 36px;
  width: 0;
  border: none;
  padding: 6px 0;
  outline: 0;
  box-shadow: none;
  color: var(--ink);
}
.search-input .btn-icon { margin-right: -6px }
.search-input kbd { margin-right: -3px }
.search-input.xl input[type=text] {
  min-height: 45px;
  font-size: 16px;
}
</style>
