<script setup lang="ts">
import { memberName,memberInfo,memberRight,type Member } from '@/core/club'
import { storeQuery } from '@/core/catalog'
import Lookup from './Lookup.vue'

const selected=defineModel<Member>()
defineProps<{autofocus?:boolean;placeholder?:string;disabled?:boolean}>()
defineEmits<{select:[person:Member]}>()
</script>

<template>
  <Lookup
    v-model="selected" path="members" :filters="{...storeQuery(),status:'active'}"
    :placeholder="placeholder || '会员姓名、编号、卡号或手机号'"
    :name="memberName" :detail="memberInfo" :right="memberRight"
    :autofocus="autofocus" :disabled="disabled" @select="$emit('select',$event)"
  />
</template>
