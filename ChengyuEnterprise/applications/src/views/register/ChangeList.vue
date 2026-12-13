<script setup lang="ts">
import { columns, fieldText, type Delta } from '@/core/register'
import { currency } from '@/core/station'

withDefaults(defineProps<{changes?:Delta; left?:string; right?:string}>(),{left:'主档',right:'拟交'})
</script>

<template>
  <div class="grid-wrap line" v-if="changes && Object.keys(changes).length">
    <table class="grid-table small delta">
      <thead><tr><th>栏目</th><th>{{left}}</th><th>{{right}}</th></tr></thead>
      <tbody>
        <tr v-for="(pair,field) in changes" :key="field">
          <td>{{columns[field]||field}}</td>
          <td>{{fieldText(field,pair.old,currency)}}</td>
          <td><strong>{{fieldText(field,pair.new,currency)}}</strong></td>
        </tr>
      </tbody>
    </table>
  </div>
  <p v-else class="gloss">没有不同的栏目。</p>
</template>

<style scoped>
.delta td:not(:first-child){white-space:normal;overflow-wrap:anywhere;width:42%}
</style>
