<script setup lang="ts">
import { computed, ref } from 'vue'
import { Printer,Scale,ScanBarcode,CreditCard,Settings2,RefreshCw } from 'lucide-vue-next'
import { shop,today } from '@/core/station'
import { storeQuery } from '@/core/catalog'
import { deviceStates,equipmentNames,operations,type Device,type Operation,type Summary } from '@/core/equipment'
import { stamp } from '@/core/format'
import { useRead,useList } from '@/core/lists'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import DeviceEditor from './DeviceEditor.vue'
import PrintStation from './PrintStation.vue'
import ScaleStation from './ScaleStation.vue'
import ScanStation from './ScanStation.vue'
import PaymentStation from './PaymentStation.vue'

const icons={printer:Printer,scale:Scale,scanner:ScanBarcode,terminal:CreditCard}
const {data,error,loading,refresh}=useRead<Summary>('devices/summary',storeQuery)
const selected=ref('printer')
const device=computed(()=>data.value?.items.find(r=>r.kind===selected.value))
const changing=ref<Device>()
const evidence=ref<Operation>()
const date=ref(today.value)
const kind=ref('')
const refCode=ref('')
const logs=useList<Operation>('devices/log',()=>({
  ...storeQuery(),date:date.value,kind:kind.value,request_ref:refCode.value.trim(),
}),{enabled:()=>selected.value==='log'})
function sync() {
  refresh()
  if(selected.value==='log') logs.refresh()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>门店设备</h1><p>{{ shop.name }}　·　{{ today }} 使用情况</p></div>
      <div class="actions">
        <RouterLink to="/pos/settings" class="btn">柜台设置</RouterLink>
        <button class="btn" @click="sync"><RefreshCw :size="15"/>刷新</button>
      </div>
    </header>
    <AsyncState :loading="loading&&!data" :error="error" @retry="refresh">
      <div class="equipment-grid">
        <button v-for="r in data?.items" :key="r.id" class="surface terminal-unit" :class="{active:selected===r.kind}" @click="selected=r.kind">
          <div class="row-between"><component :is="icons[r.kind]" :size="23"/><StateTag :value="r.status" :terms="deviceStates" dot/></div>
          <h2>{{ r.name }}</h2>
          <small class="subtle">{{ r.model }}　·　{{ r.count }} 次操作</small>
        </button>
      </div>
      <section class="surface" v-if="data">
        <div class="tabs">
          <button v-for="r in data.items" :key="r.id" :aria-pressed="r.kind===selected" @click="selected=r.kind">{{ equipmentNames[r.kind] }}</button>
          <button :aria-pressed="selected==='log'" @click="selected='log'">操作流水</button>
        </div>
        <template v-if="device">
          <div class="tools line">
            <span class="mono">{{ device.serial }}</span>
            <span class="subtle">端口 {{ device.port }}　·　配置 {{ device.revision }}</span>
            <span class="grow"/>
            <button class="btn btn-small" @click="changing=device"><Settings2 :size="15"/>管理设备</button>
          </div>
          <PrintStation v-if="device.kind==='printer'" @changed="refresh"/>
          <ScaleStation v-else-if="device.kind==='scale'" :unit="device" @changed="refresh"/>
          <ScanStation v-else-if="device.kind==='scanner'" @changed="refresh"/>
          <PaymentStation v-else :unit="device" @changed="refresh"/>
        </template>
        <template v-else>
          <div class="tools">
            <input type="date" v-model="date" aria-label="操作日期">
            <select v-model="kind" aria-label="设备">
              <option value="">全部设备</option><option v-for="r in data.items" :key="r.id" :value="r.kind">{{ r.name }}</option>
            </select>
            <input v-model="refCode" type="search" placeholder="关联单据或货号">
          </div>
          <RecordSet :source="logs" v-slot="{items}">
            <table class="grid-table">
              <thead><tr><th>时间</th><th>设备</th><th>操作</th><th>关联单据</th><th>操作人</th><th>结果</th><th></th></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td class="timestamp">{{ stamp(r.happened) }}</td><td>{{ equipmentNames[r.kind] }}</td>
                <td>{{ operations[r.operation]||r.operation }}</td><td class="mono">{{ r.request_ref||'—' }}</td>
                <td>{{ r.operator }}</td><td><StateTag :value="r.result" :terms="deviceStates"/></td>
                <td class="num"><button v-if="r.detail" class="btn-link" @click="evidence=r">详情</button></td>
              </tr></tbody>
            </table>
          </RecordSet>
        </template>
      </section>
    </AsyncState>
    <DeviceEditor v-if="changing" :device="changing" @close="changing=undefined" @changed="sync"/>
    <Modal v-if="evidence" :title="operations[evidence.operation]||evidence.operation" :subtitle="evidence.device_id" @close="evidence=undefined">
      <dl class="detail-grid">
        <div><dt>时间</dt><dd>{{ stamp(evidence.happened) }}</dd></div>
        <div><dt>执行人</dt><dd>{{ evidence.operator }}</dd></div>
        <div class="span-all"><dt>设备返回</dt><dd>{{ evidence.detail }}</dd></div>
      </dl>
    </Modal>
  </main>
</template>

<style scoped>
.equipment-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px }
.terminal-unit { text-align:left; padding:16px 20px; transition:background .15s,color .15s }
.terminal-unit.active { background:var(--mist); border-color:var(--sea); box-shadow:inset 0 0 0 1px var(--sea) }
.terminal-unit:hover { border-color:var(--sea) }
.terminal-unit svg { color:var(--sea) }
.terminal-unit h2 { margin:12px 0 3px }
@media(max-width:850px){
  .equipment-grid {grid-template-columns:repeat(2,minmax(0,1fr))}
  .terminal-unit {padding:12px}
}
</style>
