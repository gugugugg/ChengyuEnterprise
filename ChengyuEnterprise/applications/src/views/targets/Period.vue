<script setup lang="ts">
import { shortName } from '@/core/district'
import type { Component } from '@/core/targets'
defineProps<{branches:string[];lines:Component[];starts:string;ends:string}>()
const branch=defineModel<string>('branch',{required:true})
const item=defineModel<string>('item',{required:true})
const day=defineModel<string>('day')
</script>

<template>
  <select v-model="branch" aria-label="筛选门店">
    <option value="">全部门店</option>
    <option v-for="s in branches" :key="s" :value="s">{{shortName(s)}}</option>
  </select>
  <select v-model="item" aria-label="筛选目标行">
    <option value="">全部目标行</option>
    <option v-for="r in lines" :key="r.ref" :value="r.ref">{{r.ref}}{{r.department?' · '+r.department:''}}</option>
  </select>
  <label v-if="day!==undefined" class="field-inline">营业日
    <input type="date" v-model="day" :min="starts" :max="ends">
  </label>
</template>
