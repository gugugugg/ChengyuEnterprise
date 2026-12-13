<script setup lang="ts">
import { stamp } from '@/core/format'

export interface LogStep {
  what:string
  who:string
  when:string
  note?:string | null
  link?:string | null
  tone?:string
}

defineProps<{ events:LogStep[]; heading?:string; selected?:number }>()
defineEmits<{ open:[item:LogStep] }>()
</script>

<template>
  <section class="step-trace stack">
    <h3 v-if="heading">{{ heading }}</h3>
    <ol v-if="events.length">
      <li v-for="(item,i) of events" :key="i" :class="{highlight:i===(selected??0)}">
        <div class="row-between wrap">
          <strong :class="item.tone">{{ item.what }}</strong>
          <time class="gloss">{{ stamp(item.when) }}</time>
        </div>
        <p class="body-small">{{ item.who }}<span v-if="item.note">　{{ item.note }}</span></p>
        <button v-if="item.link" class="btn-link" type="button" @click="$emit('open', item)">{{ item.link }}</button>
      </li>
    </ol>
    <p v-else class="subtle">暂无经办记录</p>
  </section>
</template>

<style scoped>
.step-trace ol { padding: 0 0 0 6px; list-style: none }
.step-trace li {
  position: relative;
  padding: 0 0 20px 21px;
  border-left: 1px solid var(--line);
  overflow-wrap: anywhere;
}
.step-trace li:last-child { padding-bottom: 0; border-color: transparent }
.step-trace li::before {
  position: absolute;
  content: '';
  top: .42em;
  left: -4.5px;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--field);
  box-shadow: 0 0 0 4px var(--sheet);
}
.step-trace li.highlight::before { background: var(--sea); box-shadow: 0 0 0 4px var(--foam) }
.step-trace li p { margin-top: 4px; color: var(--text) }
.step-trace li button { font: 13px var(--font-ref); margin-top: 3px }
</style>
