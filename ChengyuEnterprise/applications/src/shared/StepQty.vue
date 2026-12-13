<script setup lang="ts">
import { computed } from 'vue'
import { Minus, Plus } from 'lucide-vue-next'
import { milli, quantityInput } from '@/core/format'

const value = defineModel<number>({required:true})
const props = withDefaults(defineProps<{
  weighted?: boolean
  label?: string
  max?: number
  min?: number
  disabled?: boolean
}>(), {label:'数量'})
const lower = computed(() => props.min ?? (props.weighted ? 1 : 1000))
const step = computed(() => props.weighted ? 100 : 1000)

function apply(next: number) {
  const n = Math.max(lower.value, Math.min(next, props.max ?? Infinity))
  value.value = n
}

function commit(event: Event) {
  const input = event.target as HTMLInputElement
  if (input.value && input.validity.valid) apply(milli(input.value))
  input.value = quantityInput(value.value)
}
</script>

<template>
  <div class="step-entry">
    <button
      type="button" :aria-label="'减少'+label"
      :disabled="disabled || value <= lower"
      @click="apply(value-step)"
    >
      <Minus :size="15" />
    </button>
    <input
      :aria-label="label"
      :value="quantityInput(value)"
      type="number"
      :min="quantityInput(lower)"
      :max="max == null ? undefined : quantityInput(max)"
      :step="weighted ? .001 : 1"
      :disabled="disabled"
      @change="commit"
      @focus="($event.target as HTMLInputElement).select()"
      @keydown.enter.prevent="($event.target as HTMLInputElement).blur()"
    >
    <button
      type="button" :aria-label="'增加'+label"
      :disabled="disabled || (max != null && value >= max)"
      @click="apply(value+step)"
    >
      <Plus :size="15" />
    </button>
  </div>
</template>
