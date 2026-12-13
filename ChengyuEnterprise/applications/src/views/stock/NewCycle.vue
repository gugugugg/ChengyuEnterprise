<script setup lang="ts">
import { ref, computed } from 'vue'
import { X } from 'lucide-vue-next'
import { today, depot, operator, depotStore } from '@/core/station'
import { entries } from '@/core/labels'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { post } from '@/core/rpc'
import Modal from '@/shared/Modal.vue'
import ProductPicker from './ProductPicker.vue'
import { type Stock, depotForm } from './stock'
import { type Cycle, type CycleScope, cycleTypes, scopeName } from './cycle'

const emit = defineEmits<{close:[];created:[id:string]}>()
const {working,reason,perform} = useAction()
const kind = ref('routine')
const title = ref(depot.value.name+' '+today.value+' 盘点')
const category = ref('')
const bin = ref('')
const nonempty = ref(false)
const since = ref('')
const changes = ref('')
const chosen = ref<Stock[]>([])
const selected = ref(false)
const {data:categories} = useRead<string[]>('categories')
const scope = computed<CycleScope>(() => selected.value ? {
  skus:chosen.value.map(r=>r.sku),
} : {
  ...(category.value && {category:category.value}),
  ...(bin.value && {bin:bin.value}),
  ...(since.value && {since:since.value}),
  ...(changes.value && {changed_after:changes.value}),
  ...(nonempty.value && {non_empty:true}),
})

function add(product:Stock) {
  if (!chosen.value.some(p=>p.sku===product.sku)) chosen.value.push(product)
}
function submit() {
  perform(async () => {
    const result = await post<Cycle>('cycles',{
      ...depotForm(),store_id:depotStore.value.id, title:title.value.trim(),kind:kind.value,scope:scope.value,
    })
    notify('已建立盘点底表',result.summary.count+' 个商品')
    emit('created',result.id)
  },true)
}
</script>

<template>
  <Modal
    title="发起盘点" :subtitle="depot.name+' · '+operator" submit="建立底表"
    :pending="working" :error="reason" :disabled="!title.trim() || (selected && !chosen.length)"
    @submit="submit" @close="$emit('close')"
  >
    <div class="stack-wide">
      <label class="field">
        <span class="required">盘点标题</span><input v-model="title" autofocus required>
      </label>
      <div class="field">
        <span>盘点类型</span>
        <div class="option-group">
          <label class="option" v-for="entry in entries(cycleTypes)" :key="entry.key">
            <input v-model="kind" type="radio" :value="entry.key">{{ entry.label }}
          </label>
        </div>
        <small v-if="kind==='blind'">初盘登记和盲盘表不提供账面数量。</small>
      </div>
      <div class="tabs compact">
        <button type="button" :aria-pressed="!selected" @click="selected=false">按范围盘点</button>
        <button type="button" :aria-pressed="selected" @click="selected=true">指定商品</button>
      </div>
      <template v-if="selected">
        <ProductPicker repeated @choose="add"/>
        <div class="selection">
          <div v-for="(r,i) in chosen" :key="r.sku" class="row">
            <span class="code">{{ r.sku }}</span><span>{{ r.name }}</span><span class="push subtle">{{ r.bin }}</span>
            <button type="button" class="btn-icon small" :aria-label="'移除'+r.sku" @click="chosen.splice(i,1)"><X :size="15"/></button>
          </div>
        </div>
      </template>
      <div class="form-grid" v-else>
        <label class="field">
          <span>商品分类</span>
          <select v-model="category">
            <option value="">全部分类</option>
            <option v-for="name in categories" :key="name">{{ name }}</option>
          </select>
        </label>
        <label class="field"><span>主货位</span><input v-model.trim="bin" placeholder="留空不限"></label>
        <label class="field"><span>上次盘点早于</span><input v-model="since" type="date" :max="today"></label>
        <label class="field"><span>自此日有变动</span><input v-model="changes" type="date" :max="today"></label>
        <label class="option span-all"><input v-model="nonempty" type="checkbox">仅非零库存</label>
      </div>
      <p class="notch">盘点范围　{{ selected?'指定 '+chosen.length+' 个商品':scopeName(scope) }}</p>
    </div>
  </Modal>
</template>

<style scoped>
.selection { max-height: 220px; min-height: 90px; overflow: auto }
.selection .row { border-bottom: 1px solid var(--rule); padding: 6px 0 }
</style>
