<script setup lang="ts">
import { ref } from 'vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{
  title:string
  subtitle?:string
  confirm?:string
  comment?:string
  prompt?:string
  danger?:boolean
  pending?:boolean
  error?:string
}>()
defineEmits<{ close:[]; save:[value:string] }>()
const opinion=ref(props.comment || '')
</script>

<template>
  <Modal size="sm" :title="title" :subtitle="subtitle" :submit="confirm || '确认'"
    :danger="danger" :pending="pending" :error="error"
    @close="$emit('close')" @submit="$emit('save',opinion)">
    <div class="stack">
      <slot />
      <label class="field">
        <span>{{ prompt || '办理意见' }}</span>
        <textarea v-model.trim="opinion" required autofocus rows="3" />
      </label>
    </div>
  </Modal>
</template>
