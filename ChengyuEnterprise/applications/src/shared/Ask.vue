<script setup lang="ts">
import { ref } from 'vue'
import Modal from './Modal.vue'
import { useAction } from '@/core/notices'
const props = defineProps<{
  title:string
  subtitle?:string
  submit:string
  operation:(memo:string)=>Promise<unknown>
  danger?:boolean
  memo?:string
  hint?:string
  value?:string
}>()
const emit = defineEmits<{close:[];completed:[]}>()
const {perform,working,reason} = useAction()
const note = ref(props.value || '')
function apply() {
  perform(async () => {
    await props.operation(note.value.trim())
    emit('completed')
    emit('close')
  },true)
}
</script>

<template>
  <Modal
    :title="title" :subtitle="subtitle" :submit="submit" size="sm"
    :danger="danger" :pending="working" :error="reason" :disabled="!!memo && !note.trim()"
    @close="$emit('close')" @submit="apply"
  >
    <div class="stack">
      <slot/>
      <label v-if="memo" class="field">
        <span class="required">{{ memo }}</span>
        <textarea v-model="note" :placeholder="hint" rows="3" required autofocus/>
      </label>
    </div>
  </Modal>
</template>
