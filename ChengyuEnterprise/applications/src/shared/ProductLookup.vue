<script setup lang="ts">
import Lookup from './Lookup.vue'
import { storeQuery, productName, productDescription, productPrice, type Product } from '@/core/catalog'

const value=defineModel<Product>()
defineProps<{autofocus?:boolean;placeholder?:string;all?:boolean;repeated?:boolean;weighted?:boolean}>()
defineEmits<{select:[item:Product]}>()
</script>

<template>
  <Lookup
    v-model="value" path="products"
    :filters="{...storeQuery(), active:all?undefined:1,weighted:weighted||undefined}"
    :name="productName" :detail="productDescription" :right="productPrice"
    :autofocus="autofocus" :reset-on-select="repeated" :placeholder="placeholder||'货号、条码、品名或品牌'"
    @select="$emit('select',$event)"
  />
</template>
