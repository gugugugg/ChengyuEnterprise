<script setup lang="ts">
import Lookup from '@/shared/Lookup.vue'
import { skuName, skuDetails, skuAvailable, skuCost, depotQuery, type Stock } from './stock'

defineProps<{ repeated?: boolean; focus?: boolean; price?: boolean; placeholder?: string; disabled?: boolean }>()
defineEmits<{ choose: [product: Stock]; remove: [] }>()
</script>

<template>
  <Lookup
    path="stock"
    :filters="depotQuery()"
    row-key="sku"
    :placeholder="placeholder || '搜索货号、品名或扫描条码'"
    :name="skuName"
    :detail="skuDetails"
    :right="price ? skuCost : skuAvailable"
    :reset-on-select="repeated"
    :autofocus="focus"
    :disabled="disabled"
    @select="$emit('choose',$event)"
    @clear="$emit('remove')"
  />
</template>
