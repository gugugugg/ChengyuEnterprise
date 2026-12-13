<script setup lang="ts">
import Lookup from '@/shared/Lookup.vue'
import { type Vendor, vendorName, vendorCaption, vendorTerms } from './purchase'

const selected = defineModel<Vendor>()
defineProps<{all?:boolean;autofocus?:boolean;disabled?:boolean}>()
</script>

<template>
  <Lookup
    v-model="selected" path="suppliers" :filters="all?{}:{status:'active'}"
    :name="vendorName" :detail="vendorCaption" :right="vendorTerms"
    placeholder="供应商名称、编码、联系人或电话" :autofocus="autofocus" :disabled="disabled"
  />
</template>
