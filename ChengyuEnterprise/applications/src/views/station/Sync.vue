<script setup lang="ts">
import { ref,reactive } from 'vue'
import { Radio,WifiOff,SlidersHorizontal,RefreshCcw,Inbox } from 'lucide-vue-next'
import { shop,workstation,refreshStatus,type StationSettings } from '@/core/station'
import { storeQuery } from '@/core/catalog'
import { copyOperation,transferModes,type Connection } from '@/core/exchange'
import { stamp,numeric } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Outbox from './Outbox.vue'
import StoreAudit from './StoreAudit.vue'
import CatalogueInbox from './CatalogueInbox.vue'
import StockSnapshot from './StockSnapshot.vue'
import Parcels from './Parcels.vue'
import StationMail from './StationMail.vue'

const {read}=useJump()
const tabs:Record<string,string>={up:'回传队列',inbox:'价格下发',stock:'库存抄送',audit:'账单核对',mail:'门店函件',parcel:'离线交接'}
const tab=ref(read('tab','up'))
const {data:link,loading,error,refresh}=useRead<Connection>('sync',storeQuery)
const setting=useRead<StationSettings>('settings',storeQuery)
const version=ref(0)
const editing=ref(false)
const running=ref(false)
const config=reactive({mode:'direct',online:true})
const batch=reactive({direction:'both',batch_size:500,receipt:'immediate'})
const {reason,working,perform}=useAction()
function edit() {
  config.mode=link.value!.mode
  config.online=link.value!.online
  reason.value=''
  editing.value=true
}
function apply() {
  perform(async()=>{
    link.value=await copyOperation<Connection>('connect',config)
    await refreshStatus()
    editing.value=false
    notify(config.online?'门店已联机':'门店已切换至离线',transferModes[config.mode])
  },true)
}
function run() {
  perform(async()=>{
    const result=await copyOperation<Connection>('run',batch)
    link.value=result
    running.value=false
    version.value++
    notify('交换批次已完成','待回传 '+result.pending+' 项，冲突 '+result.conflicts+' 项',result.conflicts?'notice':'good')
  },true)
}
function collect() {
  perform(async()=>{
    const result=await copyOperation<Connection&{confirmed:number}>('acknowledge')
    link.value=result
    version.value++
    notify('已确认送达 '+result.confirmed+' 项')
  })
}
function reload() {
  refresh()
  version.value++
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>{{ workstation.role==='hq'?'门店同步':'离线与同步' }}</h1><p>{{ shop.name }}　·　{{ shop.id }}</p></div>
      <div class="actions">
        <button class="btn" @click="reload">刷新</button>
        <button class="btn" @click="edit" :disabled="!link"><SlidersHorizontal :size="16"/>连接方式</button>
        <button class="btn" @click="collect" v-if="link?.unconfirmed" :disabled="working||!link.online"><Inbox :size="16"/>收取回执</button>
        <button class="btn-primary" @click="reason='';running=true" :disabled="!link?.online"><RefreshCcw :size="16"/>立即同步</button>
      </div>
    </header>
    <AsyncState :loading="loading&&!link" :error="error" @retry="refresh">
      <section v-if="link" class="surface connection">
        <div class="line-info">
          <div class="signal" :class="{off:!link.online}"><Radio v-if="link.online"/><WifiOff v-else/></div>
          <div>
            <h2>{{ link.online?'联机':'离线' }}　·　{{ transferModes[link.mode] }}</h2>
            <p class="subtle">{{ link.last_sync?'上次同步 '+stamp(link.last_sync):'尚无批次交换记录' }}</p>
          </div>
        </div>
        <dl class="ribbon">
          <div><dt>待回传</dt><dd>{{ numeric(link.pending) }}</dd></div>
          <div><dt>其中待回执</dt><dd>{{ numeric(link.unconfirmed) }}</dd></div>
          <div><dt>待裁决</dt><dd :class="{warning:link.conflicts}">{{ numeric(link.conflicts) }}</dd></div>
          <div><dt>累计送达</dt><dd>{{ numeric(link.sent) }}</dd></div>
          <div><dt>累计接收</dt><dd>{{ numeric(link.received) }}</dd></div>
        </dl>
      </section>
      <section class="surface">
        <div class="tabs"><button v-for="(title,key) in tabs" :key="key" :aria-pressed="tab===key" @click="tab=key">{{ title }}</button></div>
        <div :key="version" class="inner-views">
          <Outbox v-if="tab==='up'" @changed="refresh"/>
          <CatalogueInbox v-else-if="tab==='inbox'" @changed="refresh"/>
          <StockSnapshot v-else-if="tab==='stock'" @changed="refresh"/>
          <StoreAudit v-else-if="tab==='audit'" @changed="refresh"/>
          <StationMail v-else-if="tab==='mail'" @changed="refresh"/>
          <Parcels v-else @changed="refresh"/>
        </div>
      </section>
    </AsyncState>
    <Modal v-if="editing" title="连接方式" :subtitle="shop.name" submit="应用设置" size="sm" :pending="working" :error="reason" @submit="apply" @close="editing=false">
      <div class="stack">
        <div class="row-wide">
          <label class="field-inline"><input type="radio" v-model="config.online" :value="true">联机</label>
          <label class="field-inline"><input type="radio" v-model="config.online" :value="false">离线</label>
        </div>
        <label class="field">联机时的交换方式
          <select v-model="config.mode" aria-label="交换方式"><option v-for="(label,k) in transferModes" :key="k" :value="k">{{ label }}</option></select>
        </label>
        <p v-if="!config.online" class="warning">已产生的待传单据将保存在本店。恢复网络后请进行一次同步。</p>
        <p v-else-if="config.mode==='batch'" class="subtle">由任务中心安排成批回传，柜台提醒间隔 {{ setting.data.value?.sync_interval }} 分钟。</p>
        <p v-else class="subtle">{{ config.mode==='direct'?'新单据随交易发送，存量和价格下发由批次交换处理。':'新单据进入门店队列，需要手动同步。' }}</p>
      </div>
    </Modal>
    <Modal v-if="running" title="立即同步" :subtitle="shop.name" size="sm" submit="开始交换" :pending="working" :error="reason" @submit="run" @close="running=false">
      <div class="stack">
        <label class="field">方向<select v-model="batch.direction" aria-label="同步方向">
          <option value="both">回传单据并接收价格</option><option value="up">仅回传门店单据</option><option value="down">仅接收总部价格</option>
        </select></label>
        <label class="field">单向批量<input type="number" min="1" required v-model.number="batch.batch_size"></label>
        <label v-if="batch.direction!=='down'" class="field">回执
          <select v-model="batch.receipt" aria-label="回执方式"><option value="immediate">发送时确认</option><option value="later">稍后收取</option></select>
        </label>
      </div>
    </Modal>
  </main>
</template>

<style scoped>
.connection { display:flex; align-items:center; padding-inline:var(--space); flex-wrap:wrap; gap:8px }
.line-info { display:flex; align-items:center; gap:14px; padding-block:20px; flex:1 0 270px }
.line-info p { margin-top:4px; font-size:13px }
.signal { width:46px; height:46px; display:grid; place-items:center; border-radius:12px; color:var(--sea); background:var(--foam) }
.signal.off { color:var(--copper); background:var(--peach) }
.connection .ribbon { flex:3 1 500px; min-width:0 }
.inner-views { display:contents }
</style>
