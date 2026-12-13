<script setup lang="ts">
import { ref } from 'vue'
import { ArrowRight, Printer, ScanSearch } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { doc } from '@/core/rpc'
import { warehouseName, depotCurrency } from '@/core/station'
import { qty, money, stamp, shortDate } from '@/core/format'
import { printSheets } from '@/core/paper'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import { movementLabel } from './stock'
import { type LotTrace, condition, qualityTerms } from './quality'
import MovementCard from './MovementCard.vue'
import Relocate from './Relocate.vue'
import LotTreatment from './LotTreatment.vue'
import BatchTrace from './BatchTrace.vue'

const props = defineProps<{id:string}>()
const emit = defineEmits<{close:[];changed:[];open:[id:string]}>()
const {data:item,loading,error,refresh} = useRead<LotTrace>(() => doc('stock/lots',props.id))
const trace = ref(false)
const flow = ref('')
const operation = ref<'relocate'|'dispose'|'condition'>()
const tab = ref('inspect')
const tabs = [['inspect','质量变更'],['movement','进出记录'],['relocation','移库记录']]

function changed() {
  operation.value = undefined
  refresh()
  emit('changed')
}
function paper() {
  const r = item.value!
  printSheets({
    title:'质量跟踪卡',
    meta:[warehouseName(r.warehouse_id)+'　'+r.bin+'　'+r.id,
      r.name+'　'+r.sku+'　批号 '+r.batch,
      '生产 '+shortDate(r.made)+'　到期 '+shortDate(r.expires)+'　供应商 '+(r.supplier_id || '—'),
      '入库 '+stamp(r.received_at)+'　批存 '+qty(r.qty_milli)+r.unit+'　'+condition(r.status)],
    columns:['日期','经办','原状态','现状态','原因'],
    rows:r.conditions.map(r=>[stamp(r.created_at),r.operator,condition(r.previous),condition(r.status),r.reason]),
    after:['检验人　　　　　　　　　复核人'],
  })
}
</script>

<template>
  <Modal drawer size="lg" :title="item?.name || '批次详情'" :subtitle="id" @close="emit('close')">
    <template #extra>
      <button class="btn-icon" title="打印质量跟踪卡" :disabled="!item" @click="paper"><Printer :size="17"/></button>
    </template>
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="item" class="stack-wide">
        <div class="row-between wrap">
          <div class="row">
            <DocRef :code="item.sku" label="货号"/>
            <StateTag :value="item.status" :terms="qualityTerms" />
            <span v-if="!item.qty_milli" class="tag">已出清</span>
          </div>
          <button class="btn-link" @click="trace=true"><ScanSearch :size="15"/>同批次跨仓追溯</button>
        </div>
        <div class="lot">
          <div><span class="aux">批次剩余</span><strong>{{ qty(item.qty_milli) }}</strong> {{ item.unit }}</div>
          <div><span class="aux">生产批号</span><DocRef :code="item.batch" label="批号"/></div>
          <div>
            <span class="aux">当前货位</span>
            <RouterLink class="btn-link code" :to="{path:'/warehouse/bins',query:{code:item.bin}}">{{ item.bin }}</RouterLink>
          </div>
        </div>
        <dl class="detail-grid three">
          <div><dt>仓库</dt><dd>{{ warehouseName(item.warehouse_id) }}</dd></div>
          <div><dt>生产日</dt><dd>{{ shortDate(item.made) }}</dd></div>
          <div><dt>到期日</dt><dd>{{ shortDate(item.expires) }}</dd></div>
          <div><dt>入库时间</dt><dd>{{ stamp(item.received_at) }}</dd></div>
          <div><dt>入库数量</dt><dd>{{ qty(item.start_milli) }} {{ item.unit }}</dd></div>
          <div><dt>单位成本</dt><dd>{{ money(item.cost,depotCurrency,true) }}</dd></div>
          <div><dt>来源单号</dt><dd><DocRef :code="item.receipt==='OPENING'?'期初入库':item.receipt"/></dd></div>
          <div><dt>供应商编号</dt><dd>{{ item.supplier_id || '—' }}</dd></div>
          <div><dt>质量等级</dt><dd>{{ item.grade || '—' }}</dd></div>
        </dl>
        <div class="tabs compact">
          <button v-for="[key,label] in tabs" :key="key" :aria-pressed="tab===key" @click="tab=key">{{ label }}</button>
        </div>
        <template v-if="tab==='inspect'">
          <ul v-if="item.conditions.length" class="timeline">
            <li v-for="r in item.conditions" :key="r.id">
              <div class="row-between wrap">
                <div class="row-tight">
                  <span>{{ condition(r.previous) }}</span>
                  <ArrowRight :size="15"/>
                  <StateTag :value="r.status" :terms="qualityTerms"/>
                </div>
                <span class="gloss">{{ stamp(r.created_at) }} · {{ r.operator }}</span>
              </div>
              <p>{{ r.reason }}</p>
            </li>
          </ul>
          <p v-else class="notch">该批次尚无质量变更。</p>
        </template>
        <template v-else-if="tab==='movement'">
          <div class="grid-wrap line" v-if="item.movements.length">
            <table class="grid-table small">
              <thead><tr><th>时间</th><th>业务</th><th>关联单据</th><th>经办</th><th class="num">数量</th></tr></thead>
              <tbody>
                <tr v-for="r in item.movements" :key="r.id">
                  <td class="timestamp">{{ stamp(r.created_at) }}</td>
                  <td class="nowrap">{{ movementLabel(r.kind) }}</td>
                  <td><DocRef link :code="r.ref" @open="flow=r.id"/></td>
                  <td>{{ r.operator }}</td>
                  <td class="num">{{ qty(r.qty_milli) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="notch">暂无进出记录。</p>
        </template>
        <template v-else>
          <ul v-if="item.relocation.length" class="timeline">
            <li v-for="r in item.relocation" :key="r.id">
              <div class="row-between wrap">
                <div class="row-tight">
                  <code>{{ r.origin }}</code><ArrowRight :size="15"/><code>{{ r.destination }}</code>
                  <b>{{ qty(r.qty_milli) }} {{ item.unit }}</b>
                </div>
                <span class="gloss">{{ stamp(r.created_at) }} · {{ r.operator }}</span>
              </div>
              <p><DocRef :code="r.id" label="移库单据"/></p>
              <button v-if="r.target_lot!==id" class="btn-link" @click="emit('open',r.target_lot)">查看拆分出的批次</button>
              <button v-if="r.lot_id!==id" class="btn-link" @click="emit('open',r.lot_id)">查看原批次</button>
            </li>
          </ul>
          <p v-else class="notch">此批次尚未移库。</p>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="item?.qty_milli">
        <button class="btn-link danger" @click="operation='dispose'">销毁</button>
        <span class="grow"/>
        <button class="btn" @click="operation='relocate'">移库</button>
        <button class="btn-primary" @click="operation='condition'">质检处理</button>
      </template>
      <button v-else class="btn" @click="emit('close')">关闭</button>
    </template>
  </Modal>
  <template v-if="item">
    <Relocate v-if="operation==='relocate'" :lot="item" @saved="changed" @close="operation=undefined"/>
    <LotTreatment v-else-if="operation" :lot="item" :dispose="operation==='dispose'" @saved="changed" @close="operation=undefined"/>
    <BatchTrace v-if="trace" :sku="item.sku" :batch="item.batch" @changed="changed" @close="trace=false"/>
  </template>
  <MovementCard v-if="flow" :id="flow" @close="flow=''"/>
</template>

<style scoped>
.lot {
  background: var(--mist);
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  border-radius: var(--small);
  justify-content: space-between;
  gap: 16px;
  padding: 17px 20px;
}
.lot strong { color: var(--sea); font: var(--medium) 26px/1.2 var(--font-number) }
.lot .aux { margin-bottom: 7px }
</style>
