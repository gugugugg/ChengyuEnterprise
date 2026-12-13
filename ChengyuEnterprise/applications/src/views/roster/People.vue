<script setup lang="ts">
import { current } from '@/core/district'
import { useList } from '@/core/lists'
import type { Worker } from '@/core/roster'

defineProps<{empty?:string;required?:boolean}>()
const code=defineModel<string>({required:true})
const people=useList<Worker>('roster/staff',current(),{size:120})
</script>

<template>
  <select v-model="code" :required="required" aria-label="工号">
    <option value="">{{empty||'请选择员工'}}</option>
    <option v-for="r in people.items.value" :key="r.code" :value="r.code">{{r.code}} · {{r.name}} / {{r.role}}</option>
  </select>
</template>
