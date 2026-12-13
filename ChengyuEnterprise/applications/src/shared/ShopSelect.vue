<script setup lang="ts">
import { computed } from 'vue'
import { stores, storeShort } from '@/core/station'
import type { Currency } from '@/core/format'

const props=defineProps<{
  label:string
  empty?:string
  except?:string
  currency?:Currency
  region?:string
  warehouse?:string
  full?:boolean
}>()
const value=defineModel<string>({required:true})
const choices=computed(()=>stores.value.filter(s=>
  s.id!==props.except && (!props.currency||s.currency===props.currency)
  && (!props.region||s.id.startsWith(props.region)) && (!props.warehouse||s.warehouse_id===props.warehouse)
))
</script>

<template>
  <select v-model="value" :aria-label="label">
    <option v-if="empty" value="">{{empty}}</option>
    <option v-for="s in choices" :key="s.id" :value="s.id">{{s.id}} · {{full?s.name:storeShort(s)}}</option>
  </select>
</template>
