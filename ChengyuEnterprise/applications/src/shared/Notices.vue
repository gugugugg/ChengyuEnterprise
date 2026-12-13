<script setup lang="ts">
import { CircleAlert, CircleCheck, Info, X } from 'lucide-vue-next'
import { notices, dismiss } from '@/core/notices'
</script>
<template>
  <div class="notice-stack" aria-live="polite" aria-relevant="additions">
    <div v-for="n in notices" :key="n.key">
      <CircleCheck v-if="n.tone === 'good'" class="success" :size="19" />
      <CircleAlert v-else-if="n.tone === 'error'" class="negative" :size="19" />
      <Info v-else :size="19" />
      <div class="msg">
        <strong>{{ n.text }}</strong>
        <p v-if="n.detail">{{ n.detail }}</p>
      </div>
      <button class="btn-icon small" type="button" aria-label="关闭消息" @click="dismiss(n.key)">
        <X :size="15" />
      </button>
    </div>
  </div>
</template>
