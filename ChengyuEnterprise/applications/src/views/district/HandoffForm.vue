<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, ChevronRight } from 'lucide-vue-next'
import { operator, shop, today, storeShort, warehouseName } from '@/core/station'
import { books, issue, type Book, type Handoff } from '@/core/district'
import { useAction } from '@/core/notices'
import { shiftDays } from '@/core/format'
import Modal from '@/shared/Modal.vue'

const emit = defineEmits<{ close:[]; saved:[entry:Handoff] }>()
const title=ref(storeShort(shop.value)+'营业交接')
const from=ref(today.value)
const owner=ref(operator.value)
const notes=ref('')
const included=ref<Book[]>(books.map(b=>b.code))
const {perform,working,reason}=useAction()
const previous=computed(()=>shiftDays(today.value.slice(0,7)+'-01',-1).slice(0,7)+'-01')

function save() {
  perform(async()=>{
    const entry=await issue<Handoff>('handoffs',{
      label:title.value, from:from.value, owner:owner.value, books:included.value, notes:notes.value,
    })
    emit('saved',entry)
  },true)
}
</script>

<template>
  <Modal title="登记营业交接" :subtitle="shop.name" size="md" submit="保存登记"
    :pending="working" :disabled="!included.length" :error="reason" @submit="save" @close="emit('close')">
    <div class="form-grid">
      <label class="field">
        <span>本次交接名称</span>
        <input v-model.trim="title" required autofocus>
      </label>
      <label class="field"><span>交接负责人</span><input v-model.trim="owner" required></label>
      <label class="field">
        <span>追溯首日</span><input type="date" v-model="from" :max="today" required>
      </label>
      <div class="actions align-end">
        <button type="button" class="btn btn-small" @click="from=previous">上月起</button>
        <button type="button" class="btn btn-small" @click="from=today.slice(0,7)+'-01'">本月起</button>
        <button type="button" class="btn btn-small" @click="from=today">今日</button>
      </div>
      <div class="stack-tight span-all">
        <div class="row-between">
          <span class="field-label">本次移交的账册</span>
          <span class="gloss">{{ included.length }} / {{ books.length }}</span>
        </div>
        <div class="book-picker">
          <label v-for="book in books" :key="book.code" :class="{checked:included.includes(book.code)}">
            <input type="checkbox" :value="book.code" v-model="included" class="sr-only">
            <component :is="book.icon" :size="21" />
            <div>
              <strong>{{book.name}}</strong>
              <p class="gloss">{{book.sample}}</p>
            </div>
            <Check v-if="included.includes(book.code)" :size="17" />
          </label>
        </div>
      </div>
      <p class="attention-line span-all">
        <span v-if="included.includes('inventory')">库存取自{{warehouseName(shop.warehouse_id)}}。</span>
        <span v-if="included.includes('club')">会员按 {{shop.currency}} 结算区取数。</span>
        登记后请在交接簿开账，余额以开账时点为准。
      </p>
      <label class="field span-all">
        <span>备注</span>
        <textarea v-model.trim="notes" rows="2" placeholder="原件保管地或交班要求" />
      </label>
    </div>
    <template #leading>
      <div class="row-tight gloss"><strong>登记</strong> <ChevronRight :size="13" /> 开账 <ChevronRight :size="13" /> 递送</div>
    </template>
  </Modal>
</template>

<style scoped>
.book-picker { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit,minmax(min(100%,210px),1fr)) }
.book-picker label {
  padding: 15px;
  display: flex;
  gap: 12px;
  align-items: center;
  cursor: pointer;
  border-radius: var(--small);
  border: 1px solid var(--field);
}
.book-picker label div { flex: 1 }
.book-picker .checked { border-color: var(--sea); background: var(--mist); color: var(--sea) }
.book-picker label:focus-within { outline: 3px solid var(--focus); outline-offset: 2px }
</style>
