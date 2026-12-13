<script setup lang="ts">
import { eventNames, identities, type TimeEntry } from '@/core/roster'
import StateTag from '@/shared/StateTag.vue'
defineProps<{items:TimeEntry[];editable?:boolean}>()
const emit=defineEmits<{claim:[TimeEntry]}>()
</script>

<template>
  <div class="surface grid-wrap marks">
    <table class="grid-table small">
      <thead><tr><th>机号 · 页</th><th>卷 · 流水</th><th>工牌</th><th>机上时印</th>
        <th>校定时间</th><th>动作</th><th>领牌人</th><th>签入</th><th v-if="editable"/></tr></thead>
      <tbody><tr v-for="r in items" :key="r.line">
        <td>{{r.device}} · {{r.page}}</td><td>{{r.token}}</td><td>{{r.badge}}</td>
        <td>{{r.wall.replace('T',' ')}}</td>
        <td>{{r.local.replace('T',' ')}}<p class="subtle">{{r.explanation}}</p></td>
        <td>{{eventNames[r.event]}}</td>
        <td>{{r.name||r.staff||'—'}}<p class="subtle">{{r.duty}}</p></td>
        <td><StateTag :value="r.state" :terms="identities"/><p class="subtle">{{r.record}}</p></td>
        <td v-if="editable">
          <button v-if="!r.record" type="button" class="btn-link" @click="emit('claim',r)">认领</button>
        </td>
      </tr></tbody>
    </table>
    <p v-if="!items.length" class="tools subtle">没有符合条件的时印。</p>
  </div>
</template>

<style scoped>
.marks { max-height:46vh;overflow:auto }
</style>
