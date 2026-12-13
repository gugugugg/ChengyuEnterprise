<script setup lang="ts">
import { routeNames, type DraftChair } from '@/core/agency'
import type { Currency } from '@/core/format'

const chair=defineModel<DraftChair>({required:true})
defineProps<{unit:Currency}>()
</script>

<template>
  <div class="form-grid">
    <label class="field"><span>承办岗位</span><input v-model.trim="chair.office" required></label>
    <label class="field"><span>经办人</span><input v-model.trim="chair.clerk" required></label>
    <label class="field">
      <span>主办方式</span>
      <select v-model="chair.mode">
        <option v-for="([name],code) in routeNames" :key="code" :value="code">{{name}}</option>
      </select>
    </label>
    <label class="row-tight remote"><input type="checkbox" v-model="chair.accepts_remote">接受异店办理</label>
    <template v-if="chair.book==='sales'">
      <label class="field">
        <span>按笔自办额度 · {{unit}}</span>
        <input type="number" v-model="chair.limit" :step="chair.step" min="0" required>
      </label>
      <label class="field">
        <span>回执有效天数</span>
        <input type="number" v-model.number="chair.validity" min="1" required>
      </label>
    </template>
  </div>
</template>

<style scoped>
.remote { padding-block-start: 19px }
</style>
