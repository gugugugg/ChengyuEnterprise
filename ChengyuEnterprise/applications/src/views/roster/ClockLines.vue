<script setup lang="ts">
import { eventNames, type Clock } from '@/core/roster'
defineProps<{rows:Clock[];earlier?:string[]}>()
</script>

<template>
  <div class="grid-wrap surface">
    <table class="grid-table small">
      <thead><tr><th>动作</th><th>时间</th><th>机号 · 卷号</th><th>记录</th><th>事由</th></tr></thead>
      <tbody><tr v-for="e in rows" :key="e.id">
        <td>{{eventNames[e.event]}}</td><td>{{e.local.replace('T',' ')}}</td>
        <td>{{e.channel}} {{e.token}}</td>
        <td>{{e.id}}<p v-if="earlier&&!earlier.includes(e.id)" class="subtle">制单后增加</p></td>
        <td>{{e.reason||'—'}}</td>
      </tr></tbody>
    </table>
    <p class="tools subtle" v-if="!rows.length">该班次暂无打卡。</p>
  </div>
</template>
