<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRight, Check } from 'lucide-vue-next'
import { qty, milli, quantityInput } from '@/core/format'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { doc, post } from '@/core/rpc'
import { depot } from '@/core/station'
import Lookup from '@/shared/Lookup.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import { type Lot, depotForm, depotQuery } from './stock'
import { type BinInfo, binAvailable, binName, binNotes, temperature } from './quality'

type Space = Pick<BinInfo,'code'|'section'|'temperature'> & {space_milli:number}
const props = defineProps<{lot:Lot}>()
const emit = defineEmits<{saved:[destination:Lot];close:[]}>()
const {working,perform,reason} = useAction()
const {data,loading,error,refresh} = useRead<Space[]>(doc('stock/lots',props.lot.id,'options'))
const assigned = ref<BinInfo>()
const choice = ref<Space>()
const destination = computed(() => assigned.value?.code || choice.value?.code)
const quantity = ref(quantityInput(props.lot.qty_milli))
const split = computed(() => milli(quantity.value) < props.lot.qty_milli)
function save() {
  perform(async () => {
    const result = await post<Lot>(doc('stock/lots',props.lot.id,'relocate'),{
      ...depotForm(), bin:destination.value, qty_milli:milli(quantity.value),
    })
    notify('已移至 '+result.bin, result.name+' · '+qty(result.qty_milli)+result.unit)
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal
    title="批次移库" :subtitle="depot.name+' · '+lot.name+' · '+lot.batch"
    :submit="split?'拆分并移库':'整批移库'" :pending="working" :error="reason"
    :disabled="!destination || lot.bin===destination"
    @submit="save" @close="$emit('close')"
  >
    <div class="stack-wide">
      <div class="row-between">
        <div class="row"><code>{{ lot.bin }}</code><ArrowRight :size="15"/><b>{{ destination || '选择目标货位' }}</b></div>
        <span class="subtle">批次剩余 {{ qty(lot.qty_milli) }} {{ lot.unit }}</span>
      </div>
      <label class="field">
        <span class="required">本次移出</span>
        <span class="unit-input">
          <input v-model="quantity" type="number" min="0.001" step="0.001" :max="quantityInput(lot.qty_milli)" required>
          <span>{{ lot.unit }}</span>
        </span>
        <small v-if="split">原位保留 {{ qty(lot.qty_milli-milli(quantity)) }} {{ lot.unit }}，目标位另立批次记录。</small>
      </label>
      <div class="field">
        <span>指定货位</span>
        <Lookup
          v-model="assigned" path="bins" :filters="depotQuery()" placeholder="搜索货位编码或库区"
          row-key="code" :name="binName" :detail="binNotes" :right="binAvailable"
          @select="choice=undefined"
        />
      </div>
      <div class="stack">
        <h3>推荐货位</h3>
        <AsyncState :loading="loading" :error="error" :empty="!data?.length" inline label="没有整批可用的推荐货位" @retry="refresh">
          <div class="choices">
            <button
              v-for="r in data" :key="r.code" type="button"
              :aria-pressed="choice?.code===r.code"
              @click="assigned=undefined;choice=r"
            >
              <code>{{ r.code }}</code>
              <span>{{ temperature(r.temperature) }}</span>
              <Check v-if="choice?.code===r.code" :size="16" class="push"/>
              <small>空余 {{ qty(r.space_milli) }}</small>
            </button>
          </div>
        </AsyncState>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.choices { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 8px }
.choices button {
  padding: 10px 13px;
  border: 1px solid var(--line);
  border-radius: 7px;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: center;
  color: var(--quiet);
  text-align: left;
  font-size: 13px;
}
.choices code { color: var(--ink); font-weight: var(--strong); font-size: 14px }
.choices button:hover { background: var(--light) }
.choices button[aria-pressed=true] { background: var(--mist); color: var(--port); border-color: var(--sea) }
.choices small { flex-basis: 100% }
</style>
