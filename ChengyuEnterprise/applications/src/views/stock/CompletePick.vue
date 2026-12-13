<script setup lang="ts">
import { ref, computed } from 'vue'
import { doc, post } from '@/core/rpc'
import { useAction, notify } from '@/core/notices'
import { depot } from '@/core/station'
import { milli, qty, quantityInput } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import Lookup from '@/shared/Lookup.vue'
import { type Hold, holding } from './outbound'
import { lotName, lotQuery, lotAvailable, lotDetail } from './quality'
import { depotForm, type Lot } from './stock'

const props = defineProps<{row:Hold;pick:boolean}>()
const emit = defineEmits<{close:[];saved:[]}>()
const {perform,working,reason} = useAction()
const max = holding(props.row)
const count = ref(quantityInput(max))
const selected = ref<Lot>()
const after = computed(() => max - milli(count.value))
function apply() {
  perform(async () => {
    const key = doc('stock/reservations',props.row.id,props.pick?'pick':'release')
    const result = await post<Hold>(key,{
      ...depotForm(),qty_milli:milli(count.value),lot_id:selected.value?.id,
    })
    notify(props.pick?'拣货出库已登记':'预留已释放',props.row.name+' · 剩余预留 '+qty(holding(result))+props.row.unit)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal
    :title="pick?'拣货出库':'释放预留'" :subtitle="depot.name+' · '+row.ref"
    :submit="pick?'确认出库':'确认释放'" :error="reason" :pending="working"
    @submit="apply" @close="emit('close')"
  >
    <div class="stack-wide">
      <div class="row-between wrap">
        <h3>{{ row.name }}</h3><span>{{ row.sku }} · 待拣 {{ qty(max) }} {{ row.unit }}</span>
      </div>
      <div class="field" v-if="pick">
        <span>指定出库批次</span>
        <Lookup
          v-model="selected" path="stock/lots" :filters="lotQuery(row.sku)"
          placeholder="留空按效期分配" :name="lotName" :right="lotAvailable" :detail="lotDetail"
        />
      </div>
      <label class="field">
        <span class="required">{{ pick?'本次出库':'本次释放' }}</span>
        <span class="unit-input">
          <input
            v-model="count" type="number" step=".001" min=".001"
            :max="quantityInput(Math.min(max,selected?.qty_milli??max))" required autofocus
          >
          <span>{{ row.unit }}</span>
        </span>
      </label>
      <div class="notch">
        剩余预留 {{ qty(after) }} {{ row.unit }}。{{ pick?'确认后扣减库存。':'释放后恢复可用量。' }}
      </div>
    </div>
  </Modal>
</template>
